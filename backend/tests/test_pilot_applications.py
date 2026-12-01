"""Pilot başvuru API ve çekirdek servis testleri."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_api import ADMIN, PASSWORD, PROCUREMENT, client, data, login  # noqa: F401

from flowpilot import demo
from flowpilot.api.pilot_applications import reset_rate_limiter
from flowpilot.config import Settings
from flowpilot.core.models import AuditEvent, PilotApplication, PilotApplicationStatus
from flowpilot.core.pilot_applications import CONSENT_TEXT_VERSION, create_application

VALID_PAYLOAD = {
    "full_name": "Ayşe Demir",
    "work_email": "Ayse.Demir@ornek-sirket.example",
    "company": "Örnek Makina A.Ş.",
    "role": "Operasyon Müdürü",
    "company_size": "51-250",
    "note": "Satın alma ve lojistik e-postaları için denemek istiyoruz.",
    "consent_accepted": True,
}


@pytest.fixture(autouse=True)
def _clean_rate_limiter() -> None:
    reset_rate_limiter()


def _enable_public_site(
    monkeypatch: pytest.MonkeyPatch,
    *,
    public_site: bool = True,
    repo_url: str = "",
    data_controller_name: str = "",
    contact_email: str = "",
) -> None:
    settings = Settings(
        public_site=public_site,
        repo_url=repo_url,
        data_controller_name=data_controller_name,
        contact_email=contact_email,
    )
    monkeypatch.setattr("flowpilot.api.routes.get_settings", lambda: settings)
    monkeypatch.setattr("flowpilot.api.pilot_applications.get_settings", lambda: settings)


def test_auth_config_exposes_public_site_fields(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_public_site(
        monkeypatch,
        public_site=True,
        repo_url="https://github.com/example/flowpilot",
        data_controller_name="Örnek Yazılım A.Ş.",
        contact_email="kvkk@ornek.example",
    )
    res = client.get("/api/auth/config")
    assert res.status_code == 200
    body = res.json()
    assert body["public_site"] is True
    assert body["repo_url"] == "https://github.com/example/flowpilot"
    assert body["data_controller_name"] == "Örnek Yazılım A.Ş."
    assert body["contact_email"] == "kvkk@ornek.example"


def test_public_endpoint_returns_404_when_public_site_disabled(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_public_site(monkeypatch, public_site=False)
    res = client.post("/api/pilot-applications", json=VALID_PAYLOAD)
    assert res.status_code == 404


def test_submit_application_saves_and_records_pii_free_audit(
    client: TestClient,  # noqa: F811
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_public_site(monkeypatch, public_site=True)
    res = client.post("/api/pilot-applications", json=VALID_PAYLOAD)
    assert res.status_code == 200
    assert res.json() == {"accepted": True}

    rows = list(session.scalars(select(PilotApplication)).all())
    assert len(rows) == 1
    app_row = rows[0]
    assert app_row.full_name == "Ayşe Demir"
    assert app_row.work_email == "ayse.demir@ornek-sirket.example"
    assert app_row.company == "Örnek Makina A.Ş."
    assert app_row.role == "Operasyon Müdürü"
    assert app_row.company_size == "51-250"
    assert app_row.consent_text_version == CONSENT_TEXT_VERSION
    assert app_row.status == PilotApplicationStatus.NEW

    event = session.scalar(
        select(AuditEvent).where(AuditEvent.action == "pilot_application.created")
    )
    assert event is not None
    assert event.data == {"pilot_application_id": str(app_row.id), "status": "new"}
    # Denetim kaydında kişisel veri bulunmaz.
    serialized = str(event.data)
    assert "Ayşe" not in serialized
    assert "ornek-sirket" not in serialized
    assert "Makina" not in serialized


def test_honeypot_silently_accepts_without_saving(
    client: TestClient,  # noqa: F811
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_public_site(monkeypatch, public_site=True)
    payload = {**VALID_PAYLOAD, "website": "https://bot.example"}
    res = client.post("/api/pilot-applications", json=payload)
    assert res.status_code == 200
    assert res.json() == {"accepted": True}

    assert session.scalars(select(PilotApplication)).all() == []
    assert (
        session.scalar(select(AuditEvent).where(AuditEvent.action == "pilot_application.created"))
        is None
    )


def test_validation_errors(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_public_site(monkeypatch, public_site=True)

    # Onay kutusu zorunlu
    res = client.post("/api/pilot-applications", json={**VALID_PAYLOAD, "consent_accepted": False})
    assert res.status_code == 422

    # Geçersiz e-posta
    res = client.post("/api/pilot-applications", json={**VALID_PAYLOAD, "work_email": "gecersiz"})
    assert res.status_code == 422

    # Geçersiz şirket büyüklüğü
    res = client.post("/api/pilot-applications", json={**VALID_PAYLOAD, "company_size": "999"})
    assert res.status_code == 422

    # 1000 karakterden uzun not
    res = client.post("/api/pilot-applications", json={**VALID_PAYLOAD, "note": "a" * 1001})
    assert res.status_code == 422


def test_duplicate_email_within_24h_silently_ignored_and_allowed_after(
    client: TestClient,  # noqa: F811
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_public_site(monkeypatch, public_site=True)
    res1 = client.post("/api/pilot-applications", json=VALID_PAYLOAD)
    assert res1.status_code == 200
    assert res1.json() == {"accepted": True}

    # Aynı e-posta (farklı harf büyüklüğüyle) 24 saat içinde:
    # varlık sızdırmadan 200 döner, ikinci kayıt açılmaz.
    res2 = client.post(
        "/api/pilot-applications",
        json={**VALID_PAYLOAD, "work_email": "AYSE.DEMIR@ORNEK-SIRKET.EXAMPLE"},
    )
    assert res2.status_code == 200
    assert res2.json() == {"accepted": True}
    assert len(list(session.scalars(select(PilotApplication)).all())) == 1
    assert (
        len(
            list(
                session.scalars(
                    select(AuditEvent).where(AuditEvent.action == "pilot_application.created")
                ).all()
            )
        )
        == 1
    )

    # 25 saat sonra yeni başvuru kabul edilir
    future = datetime.now(UTC) + timedelta(hours=25)
    later = create_application(
        session,
        full_name="Ayşe Demir",
        work_email="ayse.demir@ornek-sirket.example",
        company="Örnek Makina A.Ş.",
        role=None,
        company_size="51-250",
        note=None,
        consent_accepted=True,
        now=future,
    )
    assert later.id is not None


def test_rate_limit_five_per_hour_ignores_spoofed_forwarded_for(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_public_site(monkeypatch, public_site=True)
    for idx in range(5):
        res = client.post(
            "/api/pilot-applications",
            json={**VALID_PAYLOAD, "work_email": f"kisi{idx}@ornek.example"},
            headers={"X-Forwarded-For": f"203.0.113.{10 + idx}"},
        )
        assert res.status_code == 200

    # Farklı X-Forwarded-For yazılsa bile aynı istemciden 6. istek -> 429
    res_limited = client.post(
        "/api/pilot-applications",
        json={**VALID_PAYLOAD, "work_email": "kisi6@ornek.example"},
        headers={"X-Forwarded-For": "198.51.100.99"},
    )
    assert res_limited.status_code == 429


def test_admin_list_update_delete_and_permissions(
    client: TestClient,  # noqa: F811
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_public_site(monkeypatch, public_site=True)
    assert client.post("/api/pilot-applications", json=VALID_PAYLOAD).status_code == 200

    # Oturumsuz -> 401
    assert client.get("/api/pilot-applications").status_code == 401

    # Departman kullanıcısı -> 403
    login(client, PROCUREMENT)
    assert client.get("/api/pilot-applications").status_code == 403

    # Yönetici listeler
    login(client, ADMIN)
    res = client.get("/api/pilot-applications")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 1
    app_id = body["items"][0]["id"]
    assert body["items"][0]["status"] == "new"

    # Durum güncelleme + PII'siz denetim
    patch_res = client.patch(
        f"/api/pilot-applications/{app_id}",
        json={"status": "contacted"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "contacted"

    status_ev = session.scalar(
        select(AuditEvent).where(AuditEvent.action == "pilot_application.status_changed")
    )
    assert status_ev is not None
    assert status_ev.data == {
        "pilot_application_id": app_id,
        "old_status": "new",
        "new_status": "contacted",
    }

    # Durum filtresi
    assert client.get("/api/pilot-applications?status=contacted").json()["total"] == 1
    assert client.get("/api/pilot-applications?status=new").json()["total"] == 0

    # Silme (KVKK silme hakkı) + PII'siz denetim
    del_res = client.delete(f"/api/pilot-applications/{app_id}")
    assert del_res.status_code == 204
    assert client.get("/api/pilot-applications").json()["total"] == 0

    del_ev = session.scalar(
        select(AuditEvent).where(AuditEvent.action == "pilot_application.deleted")
    )
    assert del_ev is not None
    assert del_ev.data == {"pilot_application_id": app_id}

    # Olmayan kayıt -> 404
    assert client.delete(f"/api/pilot-applications/{uuid4()}").status_code == 404


def test_pilot_application_excluded_from_demo_reset() -> None:
    assert "pilot_application" in demo.EXCLUDED_TABLES
