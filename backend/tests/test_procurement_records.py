"""Satın Alma kayıt API'si (eklenti yönlendiricisi, yetki, arama, sayfalama, CSV) testleri."""

import uuid
from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from flowpilot.api.deps import get_db, get_storage
from flowpilot.bootstrap import get_template_registry
from flowpilot.config import Settings
from flowpilot.core.ingestion.service import ingest
from flowpilot.core.ingestion.types import IncomingEmail
from flowpilot.core.models import (
    AgentRun,
    AgentRunStatus,
    Decision,
    Email,
    EmailStatus,
    Priority,
    Proposal,
    ProposalStatus,
    Route,
    User,
)
from flowpilot.core.proposals import approve
from flowpilot.core.storage import MemoryStorage
from flowpilot.core.users import DEMO_DOMAIN, ensure_demo_users
from flowpilot.main import create_app

PASSWORD = "test-sifresi"
ADMIN = f"yonetici@{DEMO_DOMAIN}"
PROCUREMENT = f"satinalma@{DEMO_DOMAIN}"
FINANCE = f"finans@{DEMO_DOMAIN}"


def _client(session: Session) -> TestClient:
    app = create_app()

    def _override_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_storage] = lambda: MemoryStorage()
    return TestClient(app)


def _login(client: TestClient, email: str) -> None:
    resp = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200


def _seed_approved_records(session: Session, monkeypatch: pytest.MonkeyPatch) -> Email:
    settings = Settings(
        outbound_mode="test",
        outbound_test_recipient="qa@atlas.example",
        demo_mode=False,
    )
    monkeypatch.setattr("flowpilot.departments.procurement.actions.get_settings", lambda: settings)
    monkeypatch.setattr("flowpilot.core.proposals.get_settings", lambda: settings)

    ensure_demo_users(session, PASSWORD)
    user = session.query(User).filter_by(email=ADMIN).one()
    email = ingest(
        session,
        MemoryStorage(),
        IncomingEmail(
            message_id=f"<proc-rec-{uuid.uuid4().hex}@tedarikci.example>",
            from_addr="satis@anadolu-makina.example",
            subject="SAT-2026-099 Teklif ve Güncelleme — İstanbul Şube",
            body_text="Teklifimiz ektedir.",
        ),
        source="seed",
    ).email
    decision = Decision(
        email=email, model="test", prompt_version="v1", needs_review=False, attempts=1
    )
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

    registry = get_template_registry()

    proposals_data: list[tuple[str, dict[str, object], str]] = [
        (
            "record_quote",
            {
                "supplier": "Anadolu Makina Şti.",
                "quote_no": "AN-2026-77",
                "request_no": "SAT-2026-099",
                "currency": "TRY",
                "valid_until": date(2026, 12, 31).isoformat(),
                "subtotal": "10000.00",
                "vat": "2000.00",
                "total": "12000.00",
                "source_filename": "teklif.pdf",
                "lines": [
                    {
                        "product_code": "MKR-01",
                        "description": "Çelik Konveyör Makarası",
                        "quantity": "10",
                        "unit": "adet",
                        "unit_price": "1000.00",
                        "line_total": "10000.00",
                        "lead_time_days": 7,
                    }
                ],
                "issues": [],
            },
            "Anadolu Makina teklifi",
        ),
        (
            "purchase_draft",
            {
                "request_no": "SAT-2026-099",
                "currency": "TRY",
                "total": str(Decimal("10000.00")),
                "reasoning": "En düşük toplam tutar.",
                "fx_note": "TRY bazlı karşılaştırma.",
                "lines": [
                    {
                        "product_code": "MKR-01",
                        "description": "Çelik Konveyör Makarası",
                        "quantity": "10",
                        "unit": "adet",
                        "chosen": {
                            "supplier": "Anadolu Makina Şti.",
                            "quote_no": "AN-2026-77",
                            "currency": "TRY",
                            "unit_price": "1000.00",
                            "unit_price_try": "1000.00",
                            "lead_time_days": 7,
                        },
                        "line_total_try": "10000.00",
                        "alternatives": [],
                    }
                ],
            },
            "SAT-2026-099 taslağı",
        ),
        (
            "create_purchase_request",
            {
                "requester": "Mehmet Öz",
                "department": "Bakım",
                "cost_center": "MM-304",
                "needed_by": date(2026, 12, 20).isoformat(),
                "reason": "Hat 3 bakım yedek parçası",
                "items": [{"description": "Konveyör makarası", "quantity": "10", "unit": "adet"}],
                "issues": [],
            },
            "İç satın alma talebi",
        ),
        (
            "update_supplier_prices",
            {
                "source_filename": "fiyat-listesi.xlsx",
                "supplier": "Anadolu Makina Şti.",
                "currency": "TRY",
                "valid_from": date(2026, 12, 1).isoformat(),
                "items": [
                    {
                        "product_code": "MKR-01",
                        "description": "Çelik Konveyör Makarası",
                        "unit": "adet",
                        "new_price": "1050.00",
                        "previous_price": "1000.00",
                        "change_pct": 5.0,
                    }
                ],
                "issues": [],
            },
            "Fiyat güncellemesi",
        ),
        (
            "reply_draft",
            {
                "kind": "order_status_inquiry",
                "to": "satis@anadolu-makina.example",
                "subject": "Ynt: SAT-2026-099",
                "body": "Merhaba, teklifiniz alındı ve değerlendiriliyor.",
                "summary": "Teklif alındı yanıtı",
                "priority": "normal",
                "priority_reason": "Rutin bilgilendirme",
            },
            "Tedarikçi yanıtı",
        ),
    ]

    for ptype, payload, summary in proposals_data:
        prop = Proposal(
            agent_run_id=run.id,
            email_id=email.id,
            department="procurement",
            type=ptype,
            payload=payload,
            summary=summary,
            status=ProposalStatus.PENDING,
            idempotency_key=uuid.uuid4().hex,
        )
        session.add(prop)
        session.flush()
        approve(session, prop, user=user, registry=registry, expected_version=1)

    return email


def test_procurement_records_permissions(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    _seed_approved_records(session, monkeypatch)
    client = _client(session)

    # Oturumsuz → 401
    assert client.get("/api/procurement/quotes").status_code == 401

    # Finans kullanıcısı → 403
    _login(client, FINANCE)
    assert client.get("/api/procurement/quotes").status_code == 403
    assert client.get("/api/procurement/replies").status_code == 403

    # Satın Alma kullanıcısı → 200
    _login(client, PROCUREMENT)
    assert client.get("/api/procurement/quotes").status_code == 200
    assert client.get("/api/procurement/purchase-drafts").status_code == 200
    assert client.get("/api/procurement/purchase-requests").status_code == 200
    assert client.get("/api/procurement/supplier-prices").status_code == 200
    assert client.get("/api/procurement/replies").status_code == 200


def test_procurement_records_data_search_and_csv(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    email = _seed_approved_records(session, monkeypatch)
    client = _client(session)
    _login(client, ADMIN)

    # Teklifler + satırlar + kaynak e-posta + onaylayan
    q_resp = client.get("/api/procurement/quotes", params={"q": "Anadolu"})
    assert q_resp.status_code == 200
    q_data = q_resp.json()
    assert q_data["total"] == 1
    quote = q_data["items"][0]
    assert quote["supplier_name"] == "Anadolu Makina Şti."
    assert quote["quote_no"] == "AN-2026-77"
    assert quote["source_email_id"] == str(email.id)
    assert quote["approved_by"] == ADMIN
    assert len(quote["lines"]) == 1
    assert quote["lines"][0]["product_code"] == "MKR-01"

    # Arama eşleşmezse 0
    assert client.get("/api/procurement/quotes", params={"q": "olmayan-firma"}).json()["total"] == 0

    # Satın alma taslakları + seçilen tedarikçiler
    d_resp = client.get("/api/procurement/purchase-drafts")
    assert d_resp.status_code == 200
    draft = d_resp.json()["items"][0]
    assert draft["request_no"] == "SAT-2026-099"
    assert draft["selected_suppliers"] == ["Anadolu Makina Şti."]
    assert draft["approved_by"] == ADMIN

    # Talepler
    r_resp = client.get("/api/procurement/purchase-requests")
    assert r_resp.status_code == 200
    req = r_resp.json()["items"][0]
    assert req["requester"] == "Mehmet Öz"
    assert req["department"] == "Bakım"
    assert req["source_email_id"] == str(email.id)

    # Fiyat listesi
    p_resp = client.get("/api/procurement/supplier-prices", params={"q": "MKR-01"})
    assert p_resp.status_code == 200
    price = p_resp.json()["items"][0]
    assert price["product_code"] == "MKR-01"
    assert price["supplier_name"] == "Anadolu Makina Şti."

    # Yanıtlar + giden kutusu durumu
    rep_resp = client.get("/api/procurement/replies")
    assert rep_resp.status_code == 200
    reply = rep_resp.json()["items"][0]
    assert reply["to_addr"] == "satis@anadolu-makina.example"
    assert reply["outbound"] is not None
    assert reply["outbound"]["status"] == "queued"
    assert reply["outbound"]["mode"] == "test"

    # CSV dışa aktarma: UTF-8 BOM + `;` ayraç + Türkçe karakterler
    for endpoint, expected_word in (
        ("/api/procurement/quotes", "Anadolu Makina Şti."),
        ("/api/procurement/purchase-drafts", "SAT-2026-099"),
        ("/api/procurement/purchase-requests", "Mehmet Öz"),
    ):
        csv_resp = client.get(endpoint, params={"format": "csv"})
        assert csv_resp.status_code == 200
        assert csv_resp.content.startswith(b"\xef\xbb\xbf")
        text = csv_resp.content.decode("utf-8-sig")
        assert ";" in text.splitlines()[0]
        assert expected_word in text
