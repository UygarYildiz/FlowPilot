"""Satın Alma ajanı (ADR-015): çıkarma doğrulaması, karşılaştırma, araçlar ve uçtan uca akış.

Model çağrısı yok: `FakeLLM` kayıtlı cevap döndürür; belge metinleri gerçek seed eklerinden okunur.
"""

import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from flowpilot.bootstrap import DEPARTMENTS
from flowpilot.core.ingestion.extract import extract_text
from flowpilot.core.ingestion.service import ingest
from flowpilot.core.ingestion.types import IncomingAttachment, IncomingEmail
from flowpilot.core.models import (
    Decision,
    EmailStatus,
    Priority,
    ProposalStatus,
    Route,
    User,
    UserRole,
)
from flowpilot.core.proposals import approve, reject, run_agent
from flowpilot.core.registry import DepartmentRegistry
from flowpilot.core.storage import MemoryStorage
from flowpilot.departments import procurement
from flowpilot.departments.procurement.comparison import compare
from flowpilot.departments.procurement.extraction import TASK, QuoteExtraction, build_prompt
from flowpilot.departments.procurement.models import PurchaseDraft, Quote
from flowpilot.departments.procurement.validation import numbers_in, validate
from flowpilot.llm.fake import FakeLLM

ATTACHMENTS = Path(__file__).resolve().parents[1] / "seed" / "atlas" / "attachments"
TODAY = date(2026, 11, 20)
OZKAN_FILE = "teklif-ozkan-rulman-TK-2611-07.pdf"
ANADOLU_FILE = "teklif-anadolu-rulman-AR-26-1184.xlsx"


def text_of(filename: str) -> str:
    result = extract_text(filename, "", (ATTACHMENTS / filename).read_bytes())
    assert result.text
    return result.text


OZKAN: dict[str, Any] = {
    "is_quote": True,
    "supplier": "Özkan Rulman San. ve Tic. Ltd. Şti.",
    "quote_no": "TK-2611-07",
    "request_no": "SAT-2026-031",
    "currency": "TRY",
    "valid_until": "2026-12-01",
    "lines": [
        {
            "product_code": "RLM-6205-2RS",
            "description": "Sabit bilyalı rulman 6205-2RS",
            "quantity": 400,
            "unit": "adet",
            "unit_price": 68.5,
            "line_total": 27400.0,
            "lead_time_days": 10,
        },
        {
            "product_code": "RLM-6308-ZZ",
            "description": "Sabit bilyalı rulman 6308-ZZ",
            "quantity": 150,
            "unit": "adet",
            "unit_price": 214.0,
            "line_total": 32100.0,
            "lead_time_days": 10,
        },
        {
            "product_code": "RLM-32210",
            "description": "Konik makaralı rulman 32210",
            "quantity": 60,
            "unit": "adet",
            "unit_price": 489.9,
            "line_total": 29394.0,
            "lead_time_days": 10,
        },
    ],
    "subtotal": 88894.0,
    "vat": 17778.8,
    "total": 106672.8,
}

ANADOLU: dict[str, Any] = {
    "is_quote": True,
    "supplier": "Anadolu Rulman A.Ş.",
    "quote_no": "AR-26-1184",
    "request_no": "SAT-2026-031",
    "currency": "EUR",
    "valid_until": "2026-11-28",
    "lines": [
        {
            "product_code": "RLM-6205-2RS",
            "description": "Sabit bilyalı rulman 6205-2RS",
            "quantity": 400,
            "unit": "adet",
            "unit_price": 1.62,
            "lead_time_days": 5,
        },
        {
            "product_code": "RLM-6308-ZZ",
            "description": "Sabit bilyalı rulman 6308-ZZ",
            "quantity": 150,
            "unit": "adet",
            "unit_price": 5.35,
            "lead_time_days": 5,
        },
        {
            "product_code": "RLM-32210",
            "description": "Konik makaralı rulman 32210",
            "quantity": 60,
            "unit": "adet",
            "unit_price": 11.8,
            "lead_time_days": 21,
        },
    ],
}


def checked(data: dict[str, Any], filename: str):  # noqa: ANN201
    return validate(
        QuoteExtraction.model_validate(data),
        text_of(filename),
        source_filename=filename,
        fallback_supplier="?",
        today=TODAY,
    )


# ---------- Kaynak ve aritmetik kontrolü ----------


def test_numbers_in_reads_turkish_and_english_formats() -> None:
    found = numbers_in("Toplam 27.400,00 TL · birim 1.62 EUR · 1,234.50 USD · 10 gün")
    assert {Decimal("27400"), Decimal("1.62"), Decimal("1234.5"), Decimal("10")} <= found


def test_correct_extraction_passes_without_errors() -> None:
    quote = checked(OZKAN, OZKAN_FILE)
    assert not quote.has_errors(), quote.issues
    assert quote.total == Decimal("106672.8") and quote.lines[0].unit_price == Decimal("68.5")
    assert not checked(ANADOLU, ANADOLU_FILE).has_errors()


def test_number_missing_from_the_document_is_flagged_not_trusted() -> None:
    data = {**OZKAN, "lines": [{**OZKAN["lines"][0], "unit_price": 66.0}, *OZKAN["lines"][1:]]}
    quote = checked(data, OZKAN_FILE)
    assert quote.flagged("lines[0].unit_price")
    messages = {i.message for i in quote.issues if i.field == "lines[0].unit_price"}
    assert "Bu sayı belgede geçmiyor." in messages


def test_number_taken_from_the_wrong_place_fails_arithmetic() -> None:
    # 214,00 belgede geçiyor ama ilk satırın fiyatı değil: aritmetik yakalar.
    data = {**OZKAN, "lines": [{**OZKAN["lines"][0], "unit_price": 214.0}, *OZKAN["lines"][1:]]}
    quote = checked(data, OZKAN_FILE)
    assert not any("geçmiyor" in i.message for i in quote.issues)
    assert quote.flagged("lines[0].unit_price") and quote.flagged("lines[0].line_total")


def test_missing_currency_and_bad_totals_are_flagged() -> None:
    quote = checked({**OZKAN, "currency": None, "total": 88894.0}, OZKAN_FILE)
    assert quote.flagged("currency") and quote.flagged("total")


def test_unknown_product_and_expired_quote_are_warnings() -> None:
    lines = [{**OZKAN["lines"][0], "product_code": "RLM-9999"}]
    quote = validate(
        QuoteExtraction.model_validate({**OZKAN, "lines": lines, "subtotal": None}),
        text_of(OZKAN_FILE) + " RLM-9999",
        source_filename=OZKAN_FILE,
        fallback_supplier="?",
        today=date(2026, 12, 5),
    )
    levels = {(i.field, i.level) for i in quote.issues}
    assert ("lines[0].product_code", "warning") in levels
    assert ("valid_until", "warning") in levels
    assert not quote.has_errors()


# ---------- Karşılaştırma ----------


def test_comparison_converts_currency_and_picks_cheapest_with_reasoning() -> None:
    draft = compare(
        "SAT-2026-031", [checked(OZKAN, OZKAN_FILE), checked(ANADOLU, ANADOLU_FILE)], today=TODAY
    )
    assert draft is not None
    chosen = {line.product_code: line.chosen for line in draft.lines}
    # 1,62 EUR × 37,50 = 60,75 TRY < 68,50 TRY
    assert chosen["RLM-6205-2RS"].supplier == "Anadolu Rulman A.Ş."
    assert chosen["RLM-6205-2RS"].unit_price_try == Decimal("60.75")
    # 11,80 EUR × 37,50 = 442,50 TRY < 489,90 TRY ama teslim 21 gün: gerekçede yazar.
    assert chosen["RLM-32210"].supplier == "Anadolu Rulman A.Ş."
    assert "teslim süresi daha uzun (21 gün" in draft.reasoning
    assert draft.total == Decimal("400") * Decimal("60.75") + Decimal("150") * Decimal(
        "200.63"
    ) + Decimal("60") * Decimal("442.50")
    assert "Gerçek kur değildir" in draft.fx_note


def test_single_supplier_or_flagged_lines_give_no_draft() -> None:
    assert compare("SAT-2026-031", [checked(OZKAN, OZKAN_FILE)], today=TODAY) is None
    no_currency = checked({**ANADOLU, "currency": None}, ANADOLU_FILE)
    assert compare("SAT-2026-031", [checked(OZKAN, OZKAN_FILE), no_currency], today=TODAY) is None


# ---------- Uçtan uca: ajan → öneri → onay → kayıt; ikinci e-postada araçla karşılaştırma ---


def _email(session: Session, filename: str, sender: str) -> Route:
    incoming = IncomingEmail(
        message_id=f"<{uuid.uuid4()}@x.example>",
        from_addr=sender,
        subject="SAT-2026-031 fiyat teklifimiz",
        body_text=f"Teklifimiz ektedir. (gönderim {uuid.uuid4().hex[:6]})",  # ayrı e-posta
        attachments=[
            IncomingAttachment(
                filename, "application/octet-stream", (ATTACHMENTS / filename).read_bytes()
            )
        ],
    )
    email = ingest(session, MemoryStorage(), incoming, source="test").email
    decision = Decision(email=email, model="m", prompt_version="v", needs_review=False, attempts=1)
    route = Route(
        position=0,
        department="procurement",
        intent="new_quote",
        priority=Priority.NORMAL,
        confidence=0.95,
    )
    decision.routes.append(route)
    session.add(decision)
    email.current_decision = decision
    email.status = EmailStatus.ROUTED
    session.flush()
    return route


@pytest.fixture
def llm() -> FakeLLM:
    fake = FakeLLM()
    for filename, sender, answer in [
        (OZKAN_FILE, "satis@ozkanrulman.example", OZKAN),
        (ANADOLU_FILE, "teklif@anadolurulman.example", ANADOLU),
    ]:
        prompt = build_prompt(
            sender=sender,
            subject="SAT-2026-031 fiyat teklifimiz",
            filename=filename,
            text=text_of(filename),
        )
        fake.add(TASK, prompt, answer)
    return fake


def test_agent_proposes_quotes_and_draft_after_first_quote_is_recorded(
    session: Session, llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    from flowpilot.departments.procurement import comparison, validation

    real_validate, real_compare = validation.validate, comparison.compare
    monkeypatch.setattr(
        "flowpilot.departments.procurement.agent.validate",
        lambda *a, **k: real_validate(*a, **{**k, "today": TODAY}),
    )
    monkeypatch.setattr(
        "flowpilot.departments.procurement.agent.compare",
        lambda *a, **k: real_compare(*a, **{**k, "today": TODAY}),
    )
    monkeypatch.setattr(
        "flowpilot.departments.procurement.tools.date",
        type("D", (), {"today": staticmethod(lambda: TODAY)}),
    )
    registry = DepartmentRegistry(
        procurement.with_agent(lambda: llm) if d.key == "procurement" else d for d in DEPARTMENTS
    )
    admin = User(
        email="y@atlas.example", name="Y", role=UserRole.ADMIN, departments=[], password_hash="-"
    )
    session.add(admin)

    # 1. e-posta: Özkan teklifi. Henüz başka teklif yok → yalnızca kaydet önerisi.
    run = run_agent(
        session, _email(session, OZKAN_FILE, "satis@ozkanrulman.example"), registry=registry
    )
    assert run is not None and run.status.value == "succeeded", run and run.error
    assert [p.type for p in run.proposals] == ["record_quote"]
    first = run.proposals[0]
    assert (
        first.summary
        == "Özkan Rulman San. ve Tic. Ltd. Şti. teklifini kaydet: 3 kalem, 106.672,80 TRY"
    )
    assert approve(session, first, user=admin, registry=registry).status is ProposalStatus.EXECUTED
    quote = session.scalars(select(Quote)).one()
    assert quote.total == Decimal("106672.8") and len(quote.lines) == 3

    # 2. e-posta: Anadolu teklifi. Araç kayıtlı Özkan teklifini bulur → taslak önerisi de gelir.
    run = run_agent(
        session, _email(session, ANADOLU_FILE, "teklif@anadolurulman.example"), registry=registry
    )
    assert run is not None and [p.type for p in run.proposals] == ["record_quote", "purchase_draft"]
    anadolu_record, draft = run.proposals
    assert draft.summary.startswith("SAT-2026-031 için satın alma taslağı: 3 kalem")
    assert approve(session, draft, user=admin, registry=registry).status is ProposalStatus.EXECUTED
    stored = session.scalars(select(PurchaseDraft)).one()
    assert stored.request_no == "SAT-2026-031" and stored.lines[0]["chosen"]["supplier"]
    # Araçlar hiçbir şey yazmadı: hâlâ tek teklif kayıtlı (Anadolu'nun kaydı onay bekliyor).
    assert session.scalar(select(func.count()).select_from(Quote)) == 1

    # 3. e-posta: Anadolu teklifi aynen tekrar geldi (kaydı onay bekliyor) → tekrar, öneri yok.
    run = run_agent(
        session, _email(session, ANADOLU_FILE, "teklif@anadolurulman.example"), registry=registry
    )
    assert run is not None and run.status.value == "succeeded" and run.proposals == []
    assert run.note is not None and "yeniden önerilmedi" in run.note  # panelde neden (ADR-020)

    # 4. e-posta: Özkan teklifi aynen tekrar geldi (zaten kayıtlı) → tekrar; yeni taslak da yok.
    run = run_agent(
        session, _email(session, OZKAN_FILE, "satis@ozkanrulman.example"), registry=registry
    )
    assert run is not None and run.proposals == []
    assert session.scalar(select(func.count()).select_from(Quote)) == 1

    # 5. Bekleyen Anadolu kaydı reddedildi; teklif yeniden gelirse tekrar sayılmaz, yine önerilir.
    reject(session, anadolu_record, user=admin, reason="yanlış belge sanıldı")
    run = run_agent(
        session, _email(session, ANADOLU_FILE, "teklif@anadolurulman.example"), registry=registry
    )
    assert run is not None and [p.type for p in run.proposals] == ["record_quote", "purchase_draft"]


def test_same_quote_number_with_different_content_is_flagged_as_revision() -> None:
    from types import SimpleNamespace

    from flowpilot.departments.procurement.agent import ProcurementAgent
    from flowpilot.departments.procurement.validation import QuoteData, fingerprint

    quote = QuoteData.model_validate(
        {
            "source_filename": "t.pdf",
            "supplier": "Özkan Rulman",
            "quote_no": "TK-1",
            "currency": "TRY",
            "total": "100.00",
            "lines": [
                {"product_code": "A", "quantity": "1", "unit_price": "100", "line_total": "100"}
            ],
        }
    )
    same_content = quote.model_copy(update={"total": Decimal("100.0")})  # biçim farkı içerik değil
    assert fingerprint(same_content) == fingerprint(quote)

    def ctx(existing: list[dict]) -> SimpleNamespace:
        return SimpleNamespace(tools=SimpleNamespace(call=lambda name, **kw: existing))

    old = {
        "source": "recorded",
        "date": "2026-11-20",
        "total": "90.00",
        "currency": "TRY",
        "same_supplier": True,
    }
    revised = [{**old, "fingerprint": "baska"}]
    assert not ProcurementAgent._is_repeat(ctx(revised), quote)  # type: ignore[arg-type]
    [issue] = quote.issues
    assert (
        issue.level == "warning" and "20.11.2026" in issue.message and "90,00 TRY" in issue.message
    )

    exact = [{**old, "fingerprint": fingerprint(quote)}]
    assert ProcurementAgent._is_repeat(ctx(exact), quote)  # type: ignore[arg-type]

    no_number = quote.model_copy(update={"quote_no": None, "issues": []})
    assert not ProcurementAgent._is_repeat(ctx(exact), no_number)  # type: ignore[arg-type]

    other_supplier = [{**old, "fingerprint": "baska", "same_supplier": False}]
    fresh = quote.model_copy(update={"issues": []})
    assert not ProcurementAgent._is_repeat(ctx(other_supplier), fresh)  # type: ignore[arg-type]
    assert fresh.issues == []  # başka tedarikçinin aynı numarası revizyon değil


def test_normalization_and_fingerprint_rules() -> None:
    from datetime import date

    from flowpilot.departments.procurement.validation import (
        QuoteData,
        fingerprint,
        norm_quote_no,
        norm_supplier,
    )

    assert norm_supplier("Özkan Rulman San. ve Tic. Ltd. Şti.") == norm_supplier("ÖZKAN RULMAN")
    assert norm_supplier("İSTANBUL Hidrolik A.Ş.") == norm_supplier("istanbul hidrolik")
    assert norm_quote_no("TK-2611-07") == norm_quote_no("tk 2611/07") == "tk261107"

    base = QuoteData.model_validate(
        {
            "source_filename": "a.pdf",
            "supplier": "X",
            "quote_no": "1",
            "valid_until": "2026-12-01",
            "lines": [
                {"product_code": "A", "quantity": "1", "unit_price": "5"},
                {"product_code": "B", "quantity": "2", "unit_price": "7"},
            ],
        }
    )
    reordered = base.model_copy(update={"lines": list(reversed(base.lines))})
    assert fingerprint(reordered) == fingerprint(base)  # satır sırası önemsiz
    extended = base.model_copy(update={"valid_until": date(2026, 12, 15)})
    assert fingerprint(extended) != fingerprint(base)  # geçerlilik uzatıldı = revizyon
    with_request = base.model_copy(update={"request_no": "SAT-2026-031"})
    assert fingerprint(with_request) != fingerprint(base)


def test_two_copies_of_the_same_quote_in_one_email_give_one_proposal(
    session: Session, llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    from flowpilot.departments.procurement import validation

    real_validate = validation.validate
    monkeypatch.setattr(
        "flowpilot.departments.procurement.agent.validate",
        lambda *a, **k: real_validate(*a, **{**k, "today": TODAY}),
    )
    copy = "kopya-" + OZKAN_FILE
    sender = "satis@ozkanrulman.example"
    llm.add(
        TASK,
        build_prompt(
            sender=sender,
            subject="SAT-2026-031 fiyat teklifimiz",
            filename=copy,
            text=text_of(OZKAN_FILE),
        ),
        OZKAN,
    )
    content = (ATTACHMENTS / OZKAN_FILE).read_bytes()
    incoming = IncomingEmail(
        message_id=f"<{uuid.uuid4()}@x.example>",
        from_addr=sender,
        subject="SAT-2026-031 fiyat teklifimiz",
        body_text="Teklifimiz ektedir.",
        attachments=[
            IncomingAttachment(OZKAN_FILE, "application/pdf", content),
            IncomingAttachment(copy, "application/pdf", content),
        ],
    )
    email = ingest(session, MemoryStorage(), incoming, source="test").email
    decision = Decision(email=email, model="m", prompt_version="v", needs_review=False, attempts=1)
    route = Route(
        position=0, department="procurement", intent="new_quote", priority=Priority.NORMAL,
        confidence=0.95,
    )  # fmt: skip
    decision.routes.append(route)
    session.add(decision)
    email.current_decision = decision
    email.status = EmailStatus.ROUTED
    session.flush()
    registry = DepartmentRegistry(
        procurement.with_agent(lambda: llm) if d.key == "procurement" else d for d in DEPARTMENTS
    )
    run = run_agent(session, route, registry=registry)
    assert run is not None and [p.type for p in run.proposals] == ["record_quote"]
