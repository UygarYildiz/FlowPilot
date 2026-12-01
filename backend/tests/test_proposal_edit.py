"""Düzenlenebilir öneriler (PATCH /api/proposals/{id}, denetim, yeniden doğrulama)."""

import uuid
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from flowpilot.api.deps import get_db, get_storage
from flowpilot.core.ingestion.service import ingest
from flowpilot.core.ingestion.types import IncomingEmail
from flowpilot.core.models import (
    AgentRun,
    AgentRunStatus,
    AuditEvent,
    Decision,
    Email,
    EmailStatus,
    Priority,
    Proposal,
    ProposalStatus,
    Route,
)
from flowpilot.core.storage import MemoryStorage
from flowpilot.core.users import DEMO_DOMAIN, ensure_demo_users
from flowpilot.departments.procurement.models import Quote, ReplyDraft
from flowpilot.main import create_app

PASSWORD = "test-sifresi"
ADMIN = f"yonetici@{DEMO_DOMAIN}"
PROCUREMENT = f"satinalma@{DEMO_DOMAIN}"
FINANCE = f"finans@{DEMO_DOMAIN}"


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    storage = MemoryStorage()
    ensure_demo_users(session, PASSWORD)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_storage] = lambda: storage
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, email: str) -> None:
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200


def _make_proposal(
    session: Session,
    *,
    ptype: str,
    payload: dict[str, Any],
    summary: str = "İlk özet",
    intent: str = "order_status_inquiry",
    status: ProposalStatus = ProposalStatus.PENDING,
) -> tuple[Email, Proposal]:
    key = uuid.uuid4().hex[:8]
    incoming = IncomingEmail(
        message_id=f"<{key}@x.example>",
        from_addr="satis@tedarikci.example",
        subject=f"Konu {key}",
        body_text="E-posta metni",
    )
    email = ingest(session, MemoryStorage(), incoming, source="test").email
    decision = Decision(
        email=email, model="test", prompt_version="t", needs_review=False, attempts=1
    )
    route = Route(
        position=0,
        department="procurement",
        intent=intent,
        priority=Priority.NORMAL,
        confidence=0.95,
    )
    decision.routes.append(route)
    session.add(decision)
    email.current_decision = decision
    email.status = EmailStatus.AWAITING_APPROVAL
    session.flush()

    run = AgentRun(
        email_id=email.id,
        route_id=route.id,
        department="procurement",
        status=AgentRunStatus.SUCCEEDED,
    )
    session.add(run)
    session.flush()

    proposal = Proposal(
        agent_run_id=run.id,
        email_id=email.id,
        department="procurement",
        type=ptype,
        summary=summary,
        payload=payload,
        status=status,
        requires_approval=True,
        idempotency_key=uuid.uuid4().hex,
    )
    session.add(proposal)
    session.flush()
    return email, proposal


def _reply_payload(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "kind": "order_status_inquiry",
        "to": "satis@tedarikci.example",
        "subject": "Ynt: PO-2026-0902",
        "body": "Merhaba,\nSiparişinizi kontrol edip dönüş yapacağız.",
        "summary": "Tedarikçi sipariş durumunu soruyor.",
        "priority": "normal",
        "priority_reason": "Rutin takip.",
        "references": ["PO-2026-0902"],
        "records": [],
        "issues": [
            {
                "field": "body",
                "level": "warning",
                "message": "Taslaktaki 99 sayısı e-postada ve kayıtlarda geçmiyor; kontrol et.",
            }
        ],
    }
    base.update(overrides)
    return base


def test_edit_permissions_and_status_conflicts(session: Session, client: TestClient) -> None:
    _, proposal = _make_proposal(session, ptype="reply_draft", payload=_reply_payload())

    # Oturumsuz → 401
    r = client.patch(f"/api/proposals/{proposal.id}", json={"payload": _reply_payload(body="Yeni")})
    assert r.status_code == 401

    # Farklı departman kullanıcısı → 404
    _login(client, FINANCE)
    r = client.patch(f"/api/proposals/{proposal.id}", json={"payload": _reply_payload(body="Yeni")})
    assert r.status_code == 404

    # Satın alma kullanıcısı → 200
    _login(client, PROCUREMENT)
    r = client.patch(
        f"/api/proposals/{proposal.id}",
        json={"payload": _reply_payload(body="Güncellenmiş yanıt gövdesi.")},
    )
    assert r.status_code == 200

    # Onaylanmış/uygulanmış öneride düzenleme → 409
    r_app = client.post(f"/api/proposals/{proposal.id}/approve")
    assert r_app.status_code == 200
    r_after = client.patch(
        f"/api/proposals/{proposal.id}",
        json={"payload": _reply_payload(body="Geç kalındı.")},
    )
    assert r_after.status_code == 409

    # Reddedilmiş öneride düzenleme → 409
    _, rejected_prop = _make_proposal(
        session,
        ptype="reply_draft",
        payload=_reply_payload(),
        status=ProposalStatus.REJECTED,
    )
    r_rej = client.patch(
        f"/api/proposals/{rejected_prop.id}",
        json={"payload": _reply_payload(body="Reddedilmiş.")},
    )
    assert r_rej.status_code == 409


def test_edit_schema_validation_returns_422_with_field_errors(
    session: Session, client: TestClient
) -> None:
    _, proposal = _make_proposal(session, ptype="reply_draft", payload=_reply_payload())
    _login(client, ADMIN)

    r = client.patch(
        f"/api/proposals/{proposal.id}",
        json={"payload": _reply_payload(subject="   ", body="")},
    )
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, list)
    locs = {tuple(err["loc"]) for err in detail}
    assert ("subject",) in locs
    assert ("body",) in locs


def test_edit_reply_preserves_original_audits_diff_and_applies_edited(
    session: Session, client: TestClient
) -> None:
    initial = _reply_payload()
    email, proposal = _make_proposal(session, ptype="reply_draft", payload=initial)
    _login(client, PROCUREMENT)

    # 1. düzenleme
    edited_1 = _reply_payload(
        subject="Ynt: PO-2026-0902 (Acil)",
        body="Merhaba, siparişiniz bugün sevk edilecektir.",
        priority="high",
    )
    r1 = client.patch(f"/api/proposals/{proposal.id}", json={"payload": edited_1})
    assert r1.status_code == 200
    p1 = r1.json()["proposals"][0]
    assert p1["payload"]["subject"] == "Ynt: PO-2026-0902 (Acil)"
    assert p1["payload"]["issues"] == []  # eski AI body uyarısı temizlendi
    assert "öncelik: yüksek" in p1["summary"]
    assert p1["original_payload"]["subject"] == initial["subject"]
    assert p1["edited_by"] == f"user:{PROCUREMENT}"
    assert p1["edited_at"] is not None

    # 2. düzenleme: original_payload ilk hâlini korur
    edited_2 = {**p1["payload"], "body": "Merhaba, siparişiniz yarın sabah sevk edilecektir."}
    r2 = client.patch(f"/api/proposals/{proposal.id}", json={"payload": edited_2})
    assert r2.status_code == 200
    p2 = r2.json()["proposals"][0]
    assert p2["original_payload"]["body"] == initial["body"]
    assert p2["payload"]["body"] == "Merhaba, siparişiniz yarın sabah sevk edilecektir."

    # Denetim kaydı kontrolü
    events = session.scalars(
        select(AuditEvent)
        .where(AuditEvent.entity_id == str(email.id), AuditEvent.action == "proposal.edited")
        .order_by(AuditEvent.id)
    ).all()
    assert len(events) == 2
    assert "subject" in events[0].data["changed_fields"]
    assert events[0].data["changes"]["subject"]["before"] == initial["subject"]
    assert events[0].data["changes"]["subject"]["after"] == "Ynt: PO-2026-0902 (Acil)"
    assert events[1].data["changed_fields"] == ["body"]

    # Onayla → veritabanına düzenlenmiş hâl yazılır
    r_app = client.post(f"/api/proposals/{proposal.id}/approve")
    assert r_app.status_code == 200
    saved = session.scalars(select(ReplyDraft).where(ReplyDraft.source_email_id == email.id)).one()
    assert saved.subject == "Ynt: PO-2026-0902 (Acil)"
    assert saved.body == "Merhaba, siparişiniz yarın sabah sevk edilecektir."
    assert saved.priority == "high"


def test_edit_quote_revalidates_issues_and_updates_summary(
    session: Session, client: TestClient
) -> None:
    future = (date.today() + timedelta(days=30)).isoformat()
    initial_quote: dict[str, Any] = {
        "source_filename": "teklif.pdf",
        "supplier": "Özkan Rulman",
        "quote_no": "TK-100",
        "request_no": "SAT-2026-031",
        "currency": "TRY",
        "valid_until": future,
        "lines": [
            {
                "product_code": "RUL-6205",
                "description": "Rulman",
                "quantity": "10",
                "unit": "adet",
                "unit_price": "100.00",
                "line_total": "900.00",
                "lead_time_days": 5,
            }
        ],
        "subtotal": "900.00",
        "vat": "180.00",
        "total": "1080.00",
        "issues": [
            {
                "field": "lines[0].unit_price",
                "level": "error",
                "message": "Bu sayı belgede geçmiyor.",
            },
            {
                "field": "lines[0].line_total",
                "level": "error",
                "message": "Miktar × birim fiyat (1000.00) satır tutarını tutmuyor.",
            },
        ],
    }
    email, proposal = _make_proposal(
        session, ptype="record_quote", payload=initial_quote, intent="new_quote"
    )
    _login(client, ADMIN)

    # İnsan satır tutarını ve toplamları düzeltti → şüpheli hatalar kalkmalı
    fixed = {
        **initial_quote,
        "lines": [{**initial_quote["lines"][0], "line_total": "1000.00"}],
        "subtotal": "1000.00",
        "vat": "200.00",
        "total": "1200.00",
    }
    r = client.patch(f"/api/proposals/{proposal.id}", json={"payload": fixed})
    assert r.status_code == 200
    p = r.json()["proposals"][0]
    assert [i for i in p["payload"]["issues"] if i["level"] == "error"] == []
    assert "1.200,00 TRY" in p["summary"]
    assert "şüpheli" not in p["summary"]

    # Onayda düzenlenmiş tutar kaydedilir
    r_app = client.post(f"/api/proposals/{proposal.id}/approve")
    assert r_app.status_code == 200
    quote = session.scalars(select(Quote).where(Quote.source_email_id == email.id)).one()
    assert quote.total == Decimal("1200.00")
    assert quote.lines[0].line_total == Decimal("1000.00")


def test_edit_purchase_request_prices_and_draft_recompute(
    session: Session, client: TestClient
) -> None:
    _login(client, ADMIN)
    future = (date.today() + timedelta(days=10)).isoformat()

    # 1) create_purchase_request
    req_payload: dict[str, Any] = {
        "requester": "Mert Demir",
        "department": "Bakım",
        "cost_center": "MM-10",
        "needed_by": future,
        "reason": "Hat 3 bakımı",
        "items": [
            {"product_code": "RUL-6205", "description": "Rulman", "quantity": 4, "unit": "adet"}
        ],
        "issues": [
            {
                "field": "items[0].quantity",
                "level": "error",
                "message": "Bu sayı e-postada geçmiyor.",
            }
        ],
    }
    _, req_prop = _make_proposal(
        session, ptype="create_purchase_request", payload=req_payload, intent="purchase_request"
    )
    r_req = client.patch(
        f"/api/proposals/{req_prop.id}",
        json={
            "payload": {
                **req_payload,
                "items": [
                    *req_payload["items"],
                    {
                        "product_code": "FLT-01",
                        "description": "Filtre",
                        "quantity": 2,
                        "unit": "adet",
                    },
                ],
            }
        },
    )
    assert r_req.status_code == 200
    p_req = r_req.json()["proposals"][0]
    assert "2 kalem" in p_req["summary"]
    assert [i for i in p_req["payload"]["issues"] if i["level"] == "error"] == []

    # 2) update_supplier_prices
    price_payload: dict[str, Any] = {
        "source_filename": "fiyat.csv",
        "supplier": "Kaya Hidrolik",
        "currency": "TRY",
        "valid_from": future,
        "items": [
            {
                "product_code": "RUL-6205",
                "description": "Rulman",
                "unit": "adet",
                "new_price": "110.00",
                "previous_price": "100.00",
                "previous_source": "kayıtlı fiyat",
                "change_pct": "10.0",
            }
        ],
        "issues": [],
    }
    _, price_prop = _make_proposal(
        session, ptype="update_supplier_prices", payload=price_payload, intent="price_update"
    )
    r_price = client.patch(
        f"/api/proposals/{price_prop.id}",
        json={
            "payload": {
                **price_payload,
                "items": [{**price_payload["items"][0], "new_price": "120.00"}],
            }
        },
    )
    assert r_price.status_code == 200
    p_price = r_price.json()["proposals"][0]
    assert Decimal(str(p_price["payload"]["items"][0]["change_pct"])) == Decimal("20.0")
    assert "%20,0" in p_price["summary"]

    # 3) purchase_draft: tedarikçi değişimi toplam ve özeti günceller
    offer_a = {
        "supplier": "Anadolu Endüstri",
        "quote_no": "TK-1",
        "currency": "TRY",
        "unit_price": "100.00",
        "unit_price_try": "100.00",
        "lead_time_days": 10,
        "valid_until": future,
    }
    offer_b = {
        "supplier": "Özkan Rulman",
        "quote_no": "TK-2",
        "currency": "TRY",
        "unit_price": "125.00",
        "unit_price_try": "125.00",
        "lead_time_days": 2,
        "valid_until": future,
    }
    draft_payload: dict[str, Any] = {
        "request_no": "SAT-2026-031",
        "currency": "TRY",
        "lines": [
            {
                "product_code": "RUL-6205",
                "description": "Rulman",
                "quantity": "10",
                "unit": "adet",
                "chosen": offer_a,
                "line_total_try": "1000.00",
                "alternatives": [offer_b],
            }
        ],
        "total": "1000.00",
        "reasoning": "Anadolu en ucuz.",
        "fx_note": "Sabit demo kuru.",
    }
    _, draft_prop = _make_proposal(
        session, ptype="purchase_draft", payload=draft_payload, intent="new_quote"
    )
    swapped = {
        **draft_payload,
        "lines": [
            {
                **draft_payload["lines"][0],
                "chosen": offer_b,
                "alternatives": [offer_a],
            }
        ],
    }
    r_draft = client.patch(f"/api/proposals/{draft_prop.id}", json={"payload": swapped})
    assert r_draft.status_code == 200
    p_draft = r_draft.json()["proposals"][0]
    assert Decimal(str(p_draft["payload"]["total"])) == Decimal("1250.00")
    assert Decimal(str(p_draft["payload"]["lines"][0]["line_total_try"])) == Decimal("1250.00")
    assert "Özkan Rulman" in p_draft["summary"]
    assert "1.250,00 TRY" in p_draft["summary"]


def test_approve_with_stale_version_returns_409_and_does_not_apply(
    session: Session, client: TestClient
) -> None:
    email, proposal = _make_proposal(session, ptype="reply_draft", payload=_reply_payload())
    assert proposal.version == 1
    _login(client, PROCUREMENT)

    # Ayşe metni düzenler → sürüm 2 olur
    r_edit = client.patch(
        f"/api/proposals/{proposal.id}",
        json={"payload": _reply_payload(body="Ayşe'nin güncel yanıtı."), "expected_version": 1},
    )
    assert r_edit.status_code == 200
    assert r_edit.json()["proposals"][0]["version"] == 2

    # Ali eski ekrandan (sürüm 1) onaylar → 409 ve hiçbir şey uygulanmaz
    r_stale = client.post(
        f"/api/proposals/{proposal.id}/approve",
        json={"expected_version": 1},
    )
    assert r_stale.status_code == 409
    assert "değişti" in r_stale.json()["detail"]
    session.expire_all()
    refreshed = session.get_one(Proposal, proposal.id)
    assert refreshed.status is ProposalStatus.PENDING
    assert (
        session.scalars(select(ReplyDraft).where(ReplyDraft.source_email_id == email.id)).first()
        is None
    )

    # Güncel sürümle (2) onay → uygulanır
    r_ok = client.post(
        f"/api/proposals/{proposal.id}/approve",
        json={"expected_version": 2},
    )
    assert r_ok.status_code == 200
    saved = session.scalars(select(ReplyDraft).where(ReplyDraft.source_email_id == email.id)).one()
    assert saved.body == "Ayşe'nin güncel yanıtı."


def test_concurrent_edit_with_stale_version_returns_409(
    session: Session, client: TestClient
) -> None:
    _, proposal = _make_proposal(session, ptype="reply_draft", payload=_reply_payload())
    _login(client, PROCUREMENT)

    r1 = client.patch(
        f"/api/proposals/{proposal.id}",
        json={
            "payload": _reply_payload(body="İlk kullanıcının düzenlemesi."),
            "expected_version": 1,
        },
    )
    assert r1.status_code == 200
    assert r1.json()["proposals"][0]["version"] == 2

    # İkinci kullanıcı eski sürümle (1) kaydetmeye çalışır → 409, ilk düzenleme ezilmez
    r2 = client.patch(
        f"/api/proposals/{proposal.id}",
        json={
            "payload": _reply_payload(body="İkinci kullanıcının eski düzenlemesi."),
            "expected_version": 1,
        },
    )
    assert r2.status_code == 409
    assert "değişti" in r2.json()["detail"]
    session.expire_all()
    refreshed = session.get_one(Proposal, proposal.id)
    assert refreshed.version == 2
    assert refreshed.payload["body"] == "İlk kullanıcının düzenlemesi."
