"""İmzalı webhook kuyruğu, SSRF koruması, yeniden deneme ve olay testleri (ADR-027)."""

import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session, sessionmaker

from flowpilot.bootstrap import get_template_registry
from flowpilot.config import Settings
from flowpilot.core.decision.engine import Classification, decide
from flowpilot.core.decision.prompt import EmailForDecision
from flowpilot.core.decision.schema import ModelRoute
from flowpilot.core.ingestion.service import ingest
from flowpilot.core.ingestion.types import IncomingEmail
from flowpilot.core.models import (
    AgentRun,
    AgentRunStatus,
    Decision,
    Email,
    Proposal,
    ProposalStatus,
    User,
    WebhookDelivery,
    WebhookStatus,
)
from flowpilot.core.proposals import approve
from flowpilot.core.storage import MemoryStorage
from flowpilot.core.users import DEMO_DOMAIN, ensure_demo_users
from flowpilot.core.webhooks import (
    WebhookSecurityError,
    process_webhook_queue,
    sign_webhook_payload,
    validate_webhook_url,
    verify_webhook_signature,
)


def _settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "env": "development",
        "demo_mode": False,
        "webhook_url": "https://hooks.example.com/flowpilot",
        "webhook_secret": "gizli-webhook-anahtari",
        "webhook_max_attempts": 3,
        "public_base_url": "https://panel.atlas.example",
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def test_ssrf_and_scheme_validation() -> None:
    # HTTPS + genel IP → geçerli
    assert (
        validate_webhook_url(
            "https://hooks.example.com/fp",
            allow_localhost=False,
            resolver=lambda h, p: ["93.184.216.34"],
        )
        == "https://hooks.example.com/fp"
    )

    # HTTP dış sunucuya kapalı
    with pytest.raises(WebhookSecurityError):
        validate_webhook_url(
            "http://hooks.example.com/fp",
            allow_localhost=True,
            resolver=lambda h, p: ["93.184.216.34"],
        )

    # Geliştirmede http://localhost izinli, canlıda kapalı
    assert (
        validate_webhook_url(
            "http://localhost:9999/hook",
            allow_localhost=True,
            resolver=lambda h, p: ["127.0.0.1"],
        )
        == "http://localhost:9999/hook"
    )
    with pytest.raises(WebhookSecurityError):
        validate_webhook_url(
            "http://localhost:9999/hook",
            allow_localhost=False,
            resolver=lambda h, p: ["127.0.0.1"],
        )

    # Özel / link-local / loopback IP'ye çözümlenen alan adları engellenir
    private_ips = ("127.0.0.1", "10.0.0.5", "192.168.1.10", "169.254.169.254", "::1", "fc00::1")
    for private_ip in private_ips:
        with pytest.raises(WebhookSecurityError):
            validate_webhook_url(
                "https://evil.example.com/hook",
                allow_localhost=True,
                resolver=lambda h, p, ip=private_ip: [ip],
            )

    # Doğrudan özel IP literali DNS olmadan da engellenir
    with pytest.raises(WebhookSecurityError):
        validate_webhook_url(
            "https://169.254.169.254/latest", allow_localhost=True, resolve_dns=False
        )


def test_signature_verification_and_replay_window() -> None:
    body = b'{"event":"proposal.executed"}'
    secret = "test-secret"
    ts = 1_700_000_000
    sig = sign_webhook_payload(body, secret=secret, timestamp=ts)
    assert sig.startswith("sha256=")
    assert verify_webhook_signature(
        body, secret=secret, timestamp=str(ts), signature=sig, now=ts + 120
    )
    # Yanlış anahtar
    assert not verify_webhook_signature(
        body, secret="yanlis", timestamp=str(ts), signature=sig, now=ts + 10
    )
    # Eski zaman damgası (yeniden oynatma koruması)
    assert not verify_webhook_signature(
        body, secret=secret, timestamp=str(ts), signature=sig, now=ts + 301
    )


def test_demo_mode_disables_webhook() -> None:
    s = _settings(demo_mode=True)
    assert s.effective_webhook_url == ""
    s.validate_webhook_config()

    # URL dolu, secret boş → hata
    with pytest.raises(ValueError, match="FLOWPILOT_WEBHOOK_SECRET"):
        _settings(webhook_secret="").validate_webhook_config()


def test_proposal_executed_and_email_routed_webhook_delivery_and_retry(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings()
    monkeypatch.setattr("flowpilot.core.proposals.get_settings", lambda: settings)
    monkeypatch.setattr("flowpilot.config.get_settings", lambda: settings)

    factory = sessionmaker(bind=engine, expire_on_commit=False)

    @contextmanager
    def scope() -> Iterator[Session]:
        with factory() as s, s.begin():
            yield s

    created_email_ids: list[uuid.UUID] = []
    created_delivery_ids: list[uuid.UUID] = []
    secret_body_marker = "COK-GIZLI-EPOSTA-GOVDESI-ASLA-GITMEMELI"

    class _FakeClassifier:
        model_name = "fake"
        prompt_version = "v1"

        def __call__(self, email: EmailForDecision) -> Classification:
            _ = email
            return Classification(
                routes=[
                    ModelRoute(
                        department="procurement",
                        intent="order_status_inquiry",
                        priority="normal",
                        confidence=0.95,
                        suggested_action="",
                    )
                ],
                reasoning="test",
                needs_review=False,
                review_reason=None,
                attempts=1,
            )

    try:
        with scope() as s:
            ensure_demo_users(s, "pw")
            user = s.scalars(select(User).where(User.email == f"yonetici@{DEMO_DOMAIN}")).one()
            incoming = IncomingEmail(
                message_id=f"<wh-{uuid.uuid4().hex}@ex.test>",
                from_addr="satis@tedarikci.example",
                subject="Sipariş durumu",
                body_text=secret_body_marker,
            )
            email = ingest(s, MemoryStorage(), incoming, source="seed").email
            created_email_ids.append(email.id)
            decision = decide(s, email, classifier=_FakeClassifier())

            # email.routed kuyruğa yazıldı
            routed_wh = s.scalars(
                select(WebhookDelivery).where(
                    WebhookDelivery.entity_id == email.id,
                    WebhookDelivery.event == "email.routed",
                )
            ).one()
            created_delivery_ids.append(routed_wh.id)
            assert secret_body_marker not in json.dumps(routed_wh.payload)
            assert routed_wh.payload["department"] == "procurement"
            assert routed_wh.payload["link"] == f"https://panel.atlas.example/eposta/{email.id}"

            # proposal.executed testi
            route = decision.routes[0]
            run = AgentRun(
                email_id=email.id,
                route_id=route.id,
                department="procurement",
                status=AgentRunStatus.SUCCEEDED,
            )
            s.add(run)
            s.flush()
            proposal = Proposal(
                agent_run_id=run.id,
                email_id=email.id,
                department="procurement",
                type="reply_draft",
                payload={
                    "kind": "order_status_inquiry",
                    "to": "satis@tedarikci.example",
                    "subject": "Re: Sipariş durumu",
                    "body": "Siparişiniz sevk edildi.",
                    "summary": "Sipariş durumu yanıtı",
                    "priority": "normal",
                    "priority_reason": "Rutin bilgi talebi",
                },
                summary="Sipariş yanıt taslağı",
                status=ProposalStatus.PENDING,
                idempotency_key=uuid.uuid4().hex,
            )
            s.add(proposal)
            s.flush()

            approve(s, proposal, user=user, registry=get_template_registry(), expected_version=1)
            exec_wh = s.scalars(
                select(WebhookDelivery).where(
                    WebhookDelivery.entity_id == proposal.id,
                    WebhookDelivery.event == "proposal.executed",
                )
            ).one()
            created_delivery_ids.append(exec_wh.id)
            assert secret_body_marker not in json.dumps(exec_wh.payload)
            assert exec_wh.payload["type"] == "reply_draft"
            assert exec_wh.payload["department"] == "procurement"

        # 1. denemede HTTP 500 → yeniden kuyruğa alınır, sonra 200 → sent
        delivered: list[tuple[str, bytes, dict[str, str]]] = []
        fail_once = {"remaining": 1}

        def fake_sender(url: str, body: bytes, headers: dict[str, str], _timeout: float) -> int:
            if fail_once["remaining"] > 0:
                fail_once["remaining"] -= 1
                return 500
            delivered.append((url, body, headers))
            return 200

        t0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
        r1 = process_webhook_queue(
            scope,
            settings=settings,
            sender=fake_sender,
            resolver=lambda h, p: ["93.184.216.34"],
            now_fn=lambda: t0,
        )
        assert r1.requeued == 1
        assert r1.sent == 1

        # 60 sn sonra yeniden denenen de gider
        r2 = process_webhook_queue(
            scope,
            settings=settings,
            sender=fake_sender,
            resolver=lambda h, p: ["93.184.216.34"],
            now_fn=lambda: t0 + timedelta(seconds=60),
        )
        assert r2.sent == 1
        assert len(delivered) == 2

        for url, body, headers in delivered:
            assert url == settings.webhook_url
            assert secret_body_marker.encode() not in body
            assert verify_webhook_signature(
                body,
                secret=settings.webhook_secret,
                timestamp=headers["X-FlowPilot-Timestamp"],
                signature=headers["X-FlowPilot-Signature"],
                now=int((t0 + timedelta(seconds=60)).timestamp()),
            )

        with scope() as s:
            for d_id in created_delivery_ids:
                row = s.get_one(WebhookDelivery, d_id)
                assert row.status is WebhookStatus.SENT
                assert row.last_status_code == 200
                assert row.sent_at is not None
    finally:
        with scope() as s:
            if created_delivery_ids:
                s.execute(
                    delete(WebhookDelivery).where(WebhookDelivery.id.in_(created_delivery_ids))
                )
            if created_email_ids:
                from flowpilot.departments.procurement.models import ReplyDraft

                s.execute(
                    delete(ReplyDraft).where(ReplyDraft.source_email_id.in_(created_email_ids))
                )
                s.execute(delete(Decision).where(Decision.email_id.in_(created_email_ids)))
                s.execute(delete(Email).where(Email.id.in_(created_email_ids)))
