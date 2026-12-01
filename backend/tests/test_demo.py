"""Demo anlık görüntüsü ve sıfırlama (ADR-022)."""

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_api import ADMIN, PASSWORD, PROCUREMENT, client, data, login  # noqa: F401
from test_proposals import (
    Applier,
    ScriptedAgent,
    make_department,
    make_registry,
    note,
    routed_email,
)

from flowpilot import demo
from flowpilot.api.deps import get_db, get_storage
from flowpilot.config import Settings, get_settings
from flowpilot.core.models import AuditEvent, Email, Proposal, User
from flowpilot.core.proposals import run_agent
from flowpilot.core.storage import MemoryStorage
from flowpilot.core.users import ensure_demo_users
from flowpilot.main import create_app

BACKEND = Path(__file__).resolve().parents[1]


def _with_proposals(session: Session) -> Email:
    registry = make_registry(make_department(ScriptedAgent([note("a"), note("b")]), Applier()))
    route = routed_email(session)
    run_agent(session, route, registry=registry)
    return route.decision.email


def _counts(session: Session) -> tuple[int, int, int]:
    return (
        session.scalar(select(func.count()).select_from(Email)) or 0,
        session.scalar(select(func.count()).select_from(Proposal)) or 0,
        session.scalar(select(func.count()).select_from(AuditEvent)) or 0,
    )


def test_load_order_defers_nullable_cycle() -> None:
    keys = [
        demo.ForeignKey("decision", ("email_id",), "email", nullable=False),
        demo.ForeignKey("email", ("current_decision_id",), "decision", nullable=True),
        demo.ForeignKey("route", ("decision_id",), "decision", nullable=False),
    ]
    assert demo.load_order(["route", "email", "decision"], keys) == ["email", "decision", "route"]
    with pytest.raises(demo.DemoError, match="döngü"):
        demo.load_order(
            ["a", "b"],
            [
                demo.ForeignKey("a", ("b_id",), "b", False),
                demo.ForeignKey("b", ("a_id",), "a", False),
            ],
        )


def test_snapshot_round_trip_restores_exact_rows(session: Session) -> None:
    email = _with_proposals(session)
    session.flush()
    snapshot = json.loads(json.dumps(demo.export_snapshot(session)))  # dosyaya yazılmış gibi
    assert "app_user" not in snapshot["tables"] and "alembic_version" not in snapshot["tables"]
    before = _counts(session)

    _with_proposals(session)  # anlık görüntüden sonra gelen veri silinmeli
    session.flush()
    demo.import_snapshot(session, snapshot)
    session.expire_all()

    assert _counts(session) == before
    restored = session.get_one(Email, email.id)
    assert restored.current_decision_id == email.current_decision_id  # ertelenen FK yazıldı
    assert demo.export_snapshot(session)["tables"] == snapshot["tables"]


def test_reset_shifts_time_syncs_sequences_and_audits(session: Session) -> None:
    ensure_demo_users(session, PASSWORD)
    _with_proposals(session)
    session.flush()
    snapshot = json.loads(json.dumps(demo.export_snapshot(session)))
    snapshot["created_at"] = (datetime.now(UTC) - timedelta(days=30)).isoformat()
    original = max(datetime.fromisoformat(e["received_at"]) for e in snapshot["tables"]["email"])

    report = demo.reset(
        session,
        snapshot=snapshot,
        storage=MemoryStorage(),
        seed_dir=BACKEND / "seed" / "atlas",
        demo_password=PASSWORD,
        actor="test",
    )

    assert report.emails == len(snapshot["tables"]["email"]) and report.proposals == 2
    received = session.scalar(select(func.max(Email.received_at)))
    assert received is not None and received - original > timedelta(days=29)  # taze görünür
    # Dizi eşitlendi: yeni denetim olayı yüklenen kimliklerle çakışmadı.
    event = session.scalars(select(AuditEvent).where(AuditEvent.action == "demo.reset")).one()
    assert event.id > max(e["id"] for e in snapshot["tables"]["audit_event"])
    assert (session.scalar(select(func.count()).select_from(User)) or 0) >= 5  # hesaplar kaldı


def test_reset_restores_attachment_files_from_seed(tmp_path: Path) -> None:
    seed = tmp_path / "seed"
    (seed / "attachments").mkdir(parents=True)
    content = b"Kod;Fiyat\nA;1\n"
    (seed / "attachments" / "teklif.csv").write_bytes(content)
    from hashlib import sha256

    digest = sha256(content).hexdigest()
    snapshot = {
        "tables": {
            "attachment": [
                {"sha256": digest, "storage_key": f"sha256/{digest[:2]}/{digest}"},
                {"sha256": "0" * 64, "storage_key": "sha256/00/yok"},
            ]
        }
    }
    storage = MemoryStorage()

    assert demo.restore_attachments(snapshot, storage, seed) == (1, 1)
    assert storage.get(f"sha256/{digest[:2]}/{digest}") == content


def test_restore_attachments_handles_lf_crlf_line_endings(tmp_path: Path) -> None:
    seed = tmp_path / "seed"
    (seed / "attachments").mkdir(parents=True)
    lf_bytes = b"kod;fiyat\nMKR-01;100\n"
    crlf_bytes = b"kod;fiyat\r\nMKR-01;100\r\n"
    (seed / "attachments" / "fiyat.csv").write_bytes(lf_bytes)
    crlf_digest = sha256(crlf_bytes).hexdigest()
    snapshot = {
        "tables": {
            "attachment": [
                {"sha256": crlf_digest, "storage_key": f"sha256/{crlf_digest[:2]}/{crlf_digest}"}
            ]
        }
    }
    storage = MemoryStorage()
    assert demo.restore_attachments(snapshot, storage, seed) == (1, 0)
    assert storage.get(f"sha256/{crlf_digest[:2]}/{crlf_digest}") == crlf_bytes


def test_unknown_table_or_version_is_refused(session: Session) -> None:
    with pytest.raises(demo.DemoError, match="sürüm"):
        demo.import_snapshot(session, {"version": 99, "tables": {}})
    with pytest.raises(demo.DemoError, match="olmayan tablolar"):
        demo.import_snapshot(session, {"version": 1, "tables": {"yok_boyle_tablo": []}})


def test_committed_snapshot_loads_into_current_schema(session: Session) -> None:
    """Depodaki anlık görüntü güncel göçlerle uyumlu kalmalı (Neon'un önerisi)."""
    path = BACKEND / get_settings().demo_snapshot
    if not path.exists():
        pytest.skip("demo_snapshot.json henüz üretilmedi (`flowpilot demo build`)")
    snapshot = demo.load_snapshot(path)
    demo.import_snapshot(session, snapshot)
    emails = session.scalar(select(func.count()).select_from(Email))
    assert emails == len(snapshot["tables"]["email"]) and emails


# ---------- API ----------


@pytest.fixture
def demo_client(
    session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    ensure_demo_users(session, PASSWORD)
    _with_proposals(session)
    session.flush()
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(demo.export_snapshot(session)), encoding="utf-8")
    settings = Settings(
        demo_mode=True,
        demo_snapshot=str(path),
        demo_password=PASSWORD,
        seed_dir=str(BACKEND / "seed" / "atlas"),
    )
    monkeypatch.setattr("flowpilot.api.routes.get_settings", lambda: settings)
    app = create_app()

    def db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = db
    app.dependency_overrides[get_storage] = MemoryStorage
    with TestClient(app) as test_client:
        yield test_client


def test_reset_endpoint_requires_admin_and_restores(
    demo_client: TestClient, session: Session
) -> None:
    cfg = demo_client.get("/api/auth/config").json()
    assert cfg["demo_mode"] is True
    assert cfg["demo_accounts"] is True
    login(demo_client, PROCUREMENT)
    assert demo_client.get("/api/auth/me").json()["demo_mode"] is True
    assert demo_client.post("/api/demo/reset").status_code == 403

    login(demo_client, ADMIN)
    _with_proposals(session)
    response = demo_client.post("/api/demo/reset")

    assert response.status_code == 200, response.text
    assert response.json() == {"emails": 1, "proposals": 2}
    assert session.scalar(select(func.count()).select_from(Email)) == 1
    assert (
        demo_client.get("/api/auth/me").status_code == 200
    )  # oturum sıfırlamadan sonra da geçerli


def test_reset_endpoint_is_hidden_outside_demo_mode(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(demo_mode=False, env="production")
    monkeypatch.setattr("flowpilot.api.routes.get_settings", lambda: settings)
    cfg = client.get("/api/auth/config").json()
    assert cfg["demo_mode"] is False
    assert cfg["demo_accounts"] is False
    login(client, ADMIN)
    assert client.get("/api/auth/me").json()["demo_mode"] is False
    assert client.post("/api/demo/reset").status_code == 404
