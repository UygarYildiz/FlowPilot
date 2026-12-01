"""Giden e-posta kuyruğu, SMTP gönderimi, kipler ve güvenlik testleri (ADR-027)."""

import smtplib
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session, sessionmaker

from flowpilot.api.deps import get_db, get_smtp_sender, get_storage
from flowpilot.config import Settings
from flowpilot.core.crypto import encrypt_secret
from flowpilot.core.ingestion.service import ingest
from flowpilot.core.ingestion.types import IncomingEmail
from flowpilot.core.models import (
    AgentRun,
    AgentRunStatus,
    AuditEvent,
    Decision,
    Email,
    EmailStatus,
    Mailbox,
    OutboundEmail,
    OutboundStatus,
    Priority,
    Proposal,
    ProposalStatus,
    Route,
)
from flowpilot.core.outbound import (
    OutboundError,
    SmtpConfig,
    build_email_message,
    mailbox_source_tag,
    normalize_reply_subject,
    process_outbound_queue,
)
from flowpilot.core.storage import MemoryStorage
from flowpilot.core.users import DEMO_DOMAIN, ensure_demo_users
from flowpilot.departments.procurement.models import ReplyDraft
from flowpilot.main import create_app

PASSWORD = "test-sifresi"
ADMIN = f"yonetici@{DEMO_DOMAIN}"
PROCUREMENT = f"satinalma@{DEMO_DOMAIN}"


def _make_reply_proposal(
    session: Session,
    *,
    source: str = "seed",
    message_id: str | None = None,
    to: str = "satis@tedarikci.example",
    subject: str = "PO-2026-0902 durumu",
    body: str = "Merhaba, siparişiniz sevk edildi.",
) -> tuple[Email, Proposal]:
    key = uuid.uuid4().hex[:8]
    mid = message_id or f"<orig-{key}@tedarikci.example>"
    incoming = IncomingEmail(
        message_id=mid,
        from_addr=to,
        subject=subject,
        body_text="Sipariş durumunu öğrenebilir miyim?",
    )
    email = ingest(session, MemoryStorage(), incoming, source=source).email
    decision = Decision(
        email=email, model="test", prompt_version="t", needs_review=False, attempts=1
    )
    route = Route(
        position=0,
        department="procurement",
        intent="order_status_inquiry",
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
        type="reply_draft",
        summary="Yanıt taslağı",
        payload={
            "kind": "order_status_inquiry",
            "to": to,
            "subject": subject,
            "body": body,
            "summary": "Özet",
            "priority": "normal",
            "priority_reason": "Rutin",
            "references": ["PO-2026-0902"],
            "records": [],
            "issues": [],
        },
        status=ProposalStatus.PENDING,
        requires_approval=True,
        idempotency_key=uuid.uuid4().hex,
    )
    session.add(proposal)
    session.flush()
    return email, proposal


def _make_mailbox(
    session: Session, settings: Settings, *, smtp_host: str | None = "smtp.ex.test"
) -> Mailbox:
    tag = uuid.uuid4().hex[:6]
    mb = Mailbox(
        name=f"Satın Alma {tag}",
        host="imap.ex.test",
        port=993,
        username=f"satinalma-{tag}@atlas.example",
        password_encrypted=encrypt_secret(
            "gizli-uygulama-sifresi",
            encryption_key=settings.encryption_key,
            secret_key=settings.secret_key,
        ),
        folder="INBOX",
        smtp_host=smtp_host,
        smtp_port=465,
        smtp_security="ssl",
        from_address="satinalma@atlas.example",
        enabled=True,
    )
    session.add(mb)
    session.flush()
    return mb


def _client_for(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    smtp_sender: Any = None,
) -> TestClient:
    ensure_demo_users(session, PASSWORD)
    for target in (
        "flowpilot.config.get_settings",
        "flowpilot.main.get_settings",
        "flowpilot.api.routes.get_settings",
        "flowpilot.api.deps.get_settings",
        "flowpilot.api.mailboxes.get_settings",
        "flowpilot.core.proposals.get_settings",
        "flowpilot.departments.procurement.actions.get_settings",
    ):
        monkeypatch.setattr(target, lambda: settings)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_storage] = MemoryStorage
    if smtp_sender is not None:
        app.dependency_overrides[get_smtp_sender] = lambda: smtp_sender
    return TestClient(app)


def _login(client: TestClient, email: str) -> None:
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200


def test_outbound_config_validation_and_demo_override() -> None:
    bad = Settings(outbound_mode="test", outbound_test_recipient="")
    with pytest.raises(ValueError, match="FLOWPILOT_OUTBOUND_TEST_RECIPIENT"):
        bad.validate_outbound_config()

    demo_live = Settings(demo_mode=True, outbound_mode="live")
    assert demo_live.effective_outbound_mode == "off"
    demo_live.validate_outbound_config()


def test_header_injection_and_invalid_address_rejected() -> None:
    with pytest.raises(OutboundError, match="satır sonu"):
        build_email_message(
            from_address="satinalma@atlas.example",
            to_addrs=["ok@tedarikci.example"],
            cc_addrs=[],
            subject="Konu\r\nBcc: saldirgan@kotu.example",
            body="Merhaba",
            message_id="<p1@atlas.example>",
            in_reply_to=None,
            references=None,
            mode="live",
            actual_recipients=["ok@tedarikci.example"],
        )
    with pytest.raises(OutboundError, match="satır sonu"):
        build_email_message(
            from_address="satinalma@atlas.example",
            to_addrs=["ok@tedarikci.example\nBcc: kotu@x.example"],
            cc_addrs=[],
            subject="Normal konu",
            body="Merhaba",
            message_id="<p1@atlas.example>",
            in_reply_to=None,
            references=None,
            mode="live",
            actual_recipients=["ok@tedarikci.example"],
        )


def test_off_mode_saves_without_queueing(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(outbound_mode="off")
    _, proposal = _make_reply_proposal(session)
    with _client_for(session, monkeypatch, settings) as client:
        _login(client, PROCUREMENT)
        r = client.post(f"/api/proposals/{proposal.id}/approve")
        assert r.status_code == 200
        p = r.json()["proposals"][0]
        assert p["outbound"] is None
        assert p["result"]["outbound_mode"] == "off"
        assert session.scalars(select(OutboundEmail)).first() is None


def test_external_effect_requires_expected_version_when_outbound_enabled(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(outbound_mode="test", outbound_test_recipient="test@atlas.example")
    _, proposal = _make_reply_proposal(session)
    with _client_for(session, monkeypatch, settings) as client:
        _login(client, PROCUREMENT)
        # expected_version olmadan onay → 422, kuyruğa yazılmaz
        r_missing = client.post(f"/api/proposals/{proposal.id}/approve", json={})
        assert r_missing.status_code == 422
        assert session.scalars(select(OutboundEmail)).first() is None

        # Doğru expected_version ile onay → 200 ve kuyruğa yazılır
        r_ok = client.post(f"/api/proposals/{proposal.id}/approve", json={"expected_version": 1})
        assert r_ok.status_code == 200
        out = r_ok.json()["proposals"][0]["outbound"]
        assert out["status"] == "queued"
        assert out["mode"] == "test"
        assert out["actual_recipients"] == ["test@atlas.example"]


def _cleanup_engine(engine: Engine) -> None:
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s, s.begin():
        s.execute(delete(OutboundEmail))
        s.execute(delete(ReplyDraft))
        s.execute(delete(Proposal))
        s.execute(delete(AgentRun))
        s.execute(delete(Route))
        s.execute(delete(Decision))
        s.execute(delete(Email))
        s.execute(delete(Mailbox))
        s.execute(delete(AuditEvent))


def test_queue_to_smtp_delivery_test_and_live_modes_threading_and_audit(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    @contextmanager
    def scope() -> Iterator[Session]:
        with factory() as s, s.begin():
            yield s

    settings = Settings(
        outbound_mode="test",
        outbound_test_recipient="qa@atlas.example",
        outbound_max_attempts=3,
    )
    sent_calls: list[tuple[SmtpConfig, EmailMessage, list[str]]] = []

    def fake_smtp(cfg: SmtpConfig, msg: EmailMessage, recips: list[str], _timeout: float) -> None:
        sent_calls.append((cfg, msg, list(recips)))

    try:
        with scope() as s:
            mb = _make_mailbox(s, settings)
            email, prop = _make_reply_proposal(
                s,
                source=mailbox_source_tag(mb.id),
                message_id="<gelen-123@tedarikci.example>",
                to="satis@tedarikci.example",
                subject="PO-2026-0902",
                body="Çok gizli yanıt içeriği 98765.",
            )
            prop_id, email_id = prop.id, email.id
            with _client_for(s, monkeypatch, settings) as client:
                _login(client, PROCUREMENT)
                r = client.post(f"/api/proposals/{prop_id}/approve", json={"expected_version": 1})
                assert r.status_code == 200, r.text

        report = process_outbound_queue(scope, settings=settings, smtp_sender=fake_smtp)
        assert report.sent == 1 and report.failed == 0
        assert len(sent_calls) == 1
        cfg, msg, recips = sent_calls[0]
        assert cfg.host == "smtp.ex.test"
        assert recips == ["qa@atlas.example"]
        assert msg["To"] == "qa@atlas.example"
        assert msg["Subject"] == "[TEST → satis@tedarikci.example] Re: PO-2026-0902"
        assert msg["In-Reply-To"] == "<gelen-123@tedarikci.example>"
        assert msg["References"] == "<gelen-123@tedarikci.example>"
        assert msg["Message-ID"] == f"<proposal-{prop_id}@atlas.example>"
        assert "[TEST KİPİ — Asıl alıcı: satis@tedarikci.example]" in msg.get_content()

        # Denetim olaylarında e-posta gövdesi sızmamalı
        with scope() as s:
            out = s.scalars(select(OutboundEmail).where(OutboundEmail.proposal_id == prop_id)).one()
            assert out.status is OutboundStatus.SENT and out.sent_at is not None
            events = s.scalars(
                select(AuditEvent).where(
                    AuditEvent.entity_id == str(email_id),
                    AuditEvent.action.in_(["outbound.queued", "outbound.sent"]),
                )
            ).all()
            assert {e.action for e in events} == {"outbound.queued", "outbound.sent"}
            for e in events:
                assert "98765" not in str(e.data)
    finally:
        _cleanup_engine(engine)


def test_transient_retry_backoff_failure_and_manual_retry_plus_missing_mailbox(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    @contextmanager
    def scope() -> Iterator[Session]:
        with factory() as s, s.begin():
            yield s

    settings = Settings(outbound_mode="live", outbound_max_attempts=2)
    t0 = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
    clock = [t0]

    try:
        with scope() as s:
            mb = _make_mailbox(s, settings)
            _, p_ok = _make_reply_proposal(
                s, source=mailbox_source_tag(mb.id), subject="PO-2026-0902 durumu"
            )
            _, p_seed = _make_reply_proposal(s, source="seed", subject="PO-2026-0999 durumu")
            p_ok_id, p_seed_id = p_ok.id, p_seed.id
            with _client_for(s, monkeypatch, settings) as client:
                _login(client, PROCUREMENT)
                r_ok = client.post(
                    f"/api/proposals/{p_ok_id}/approve", json={"expected_version": 1}
                )
                assert r_ok.status_code == 200, r_ok.text
                r_seed = client.post(
                    f"/api/proposals/{p_seed_id}/approve", json={"expected_version": 1}
                )
                assert r_seed.status_code == 200, r_seed.text

        def fail_smtp(
            _cfg: SmtpConfig, _msg: EmailMessage, _recips: list[str], _timeout: float
        ) -> None:
            raise smtplib.SMTPException("geçici hata gizli-uygulama-sifresi")

        # 1. tur: seed kalıcı hata alır, p_ok yeniden kuyruğa alınır
        r1 = process_outbound_queue(
            scope, settings=settings, smtp_sender=fail_smtp, now_fn=lambda: clock[0]
        )
        assert r1.failed == 1 and r1.requeued == 1

        with scope() as s:
            seed_out = s.scalars(
                select(OutboundEmail).where(OutboundEmail.proposal_id == p_seed_id)
            ).one()
            assert seed_out.status is OutboundStatus.FAILED
            assert seed_out.last_error == "Bu e-postanın geldiği posta kutusu tanımlı değil."
            ok_out = s.scalars(
                select(OutboundEmail).where(OutboundEmail.proposal_id == p_ok_id)
            ).one()
            assert ok_out.status is OutboundStatus.QUEUED
            assert (
                ok_out.last_error is not None and "gizli-uygulama-sifresi" not in ok_out.last_error
            )

        # 2. tur (geri çekilme sonrası): max_attempts=2 dolunca p_ok da failed olur
        clock[0] = t0 + timedelta(minutes=2)
        r2 = process_outbound_queue(
            scope, settings=settings, smtp_sender=fail_smtp, now_fn=lambda: clock[0]
        )
        assert r2.failed == 1

        # Panelden manuel yeniden dene → tekrar kuyruğa girer ve başarıyla gönderilir
        with scope() as s:
            ok_out = s.scalars(
                select(OutboundEmail).where(OutboundEmail.proposal_id == p_ok_id)
            ).one()
            assert ok_out.status is OutboundStatus.FAILED
            with _client_for(s, monkeypatch, settings) as client:
                _login(client, PROCUREMENT)
                r_retry = client.post(f"/api/outbound/{ok_out.id}/retry")
                assert r_retry.status_code == 200, r_retry.text

        delivered: list[str] = []
        r3 = process_outbound_queue(
            scope,
            settings=settings,
            smtp_sender=lambda _c, m, _r, _t: delivered.append(m["Message-ID"]),
            now_fn=lambda: clock[0],
        )
        assert r3.sent == 1 and delivered == [f"<proposal-{p_ok_id}@atlas.example>"]
    finally:
        _cleanup_engine(engine)


def test_mailbox_smtp_host_change_requires_password_and_test_smtp(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[list[str]] = []

    def fake_smtp(_cfg: SmtpConfig, _msg: EmailMessage, recips: list[str], _t: float) -> None:
        sent.append(list(recips))

    settings = Settings(outbound_mode="test", outbound_test_recipient="qa@atlas.example")
    mb = _make_mailbox(session, settings)

    with _client_for(session, monkeypatch, settings, smtp_sender=fake_smtp) as client:
        _login(client, ADMIN)
        # smtp_host değişince şifresiz güncelleme reddedilir (ADR-024)
        r_bad = client.patch(
            f"/api/mailboxes/{mb.id}", json={"smtp_host": "smtp.saldirgan.example"}
        )
        assert r_bad.status_code == 422

        # test-smtp kayıtlı şifreyi başka smtp_host'a göndermez
        r_bad_test = client.post(
            "/api/mailboxes/test-smtp",
            json={
                "id": str(mb.id),
                "smtp_host": "smtp.saldirgan.example",
                "smtp_port": 465,
                "smtp_security": "ssl",
                "username": mb.username,
                "password": "",
            },
        )
        assert r_bad_test.status_code == 422

        # Aynı ayarlarla test-smtp → test alıcısına gider
        r_ok = client.post(
            "/api/mailboxes/test-smtp",
            json={
                "id": str(mb.id),
                "smtp_host": "smtp.ex.test",
                "smtp_port": 465,
                "smtp_security": "ssl",
                "username": mb.username,
                "password": "",
            },
        )
        assert r_ok.status_code == 200
        assert r_ok.json() == {"ok": True, "recipient": "qa@atlas.example", "error": None}
        assert sent == [["qa@atlas.example"]]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("PO-2026-0902 durumu", "Re: PO-2026-0902 durumu"),
        ("Re: PO-2026-0902", "Re: PO-2026-0902"),
        ("RE: PO-2026-0902", "RE: PO-2026-0902"),
        ("Ynt: PO-2026-0902", "Ynt: PO-2026-0902"),
        ("YNT: PO-2026-0902", "YNT: PO-2026-0902"),
        ("ynt : PO-2026-0902", "ynt : PO-2026-0902"),
        ("Cvp: PO-2026-0902", "Cvp: PO-2026-0902"),
        ("AW: PO-2026-0902", "AW: PO-2026-0902"),
    ],
)
def test_normalize_reply_subject_respects_turkish_and_outlook_prefixes(
    raw: str, expected: str
) -> None:
    assert normalize_reply_subject(raw) == expected
