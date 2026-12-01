"""İmzalı webhook kuyruğu ve teslimatı (ADR-027).

Kurallar:
- `FLOWPILOT_WEBHOOK_URL` boşsa veya `demo_mode=true` ise webhook tamamen kapalıdır.
- Olaylar (`proposal.executed`, `email.routed`) aynı veritabanı işleminde `webhook_delivery`
  kuyruğuna yazılır; HTTP gönderimi yalnızca işleyici tarafından, işlem dışında yapılır.
- Gövdede yalnızca kimlik, tür, departman, özet ve bağlantı bulunur; e-posta gövdesi gönderilmez.
- İstek `X-FlowPilot-Timestamp` ve `X-FlowPilot-Signature: sha256=<HMAC>` başlıklarıyla imzalanır.
- SSRF koruması: yalnızca `https://` (geliştirmede `http://localhost` / `127.0.0.1` / `[::1]`),
  özel/yerel/link-local IP aralıklarına çözümlenen hedefler engellenir ve yönlendirmeler izlenmez.
"""

import hashlib
import hmac
import ipaddress
import json
import socket
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import httpx2
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from flowpilot.config import Settings
from flowpilot.core.models import Email, Proposal, Route, WebhookDelivery, WebhookStatus

SessionScope = Callable[[], AbstractContextManager[Session]]

_BASE_BACKOFF_SECONDS = 30
_MAX_BACKOFF_SECONDS = 900
_LOCALHOST_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

ResolveFn = Callable[[str, int], list[str]]
WebhookSenderFn = Callable[[str, bytes, dict[str, str], float], int]


class WebhookError(ValueError):
    """Webhook yapılandırma veya gönderim hatası."""


class WebhookSecurityError(WebhookError):
    """SSRF veya şema güvenlik kuralı ihlali (yeniden denenmez)."""


@dataclass
class WebhookReport:
    sent: int = 0
    failed: int = 0
    requeued: int = 0

    @property
    def did_work(self) -> bool:
        return bool(self.sent or self.failed or self.requeued)


def _now() -> datetime:
    return datetime.now(UTC)


def _resolve_host_ips(host: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            ip_str = str(sockaddr[0])
            if ip_str not in ips:
                ips.append(ip_str)
    return ips


def _is_forbidden_ip(ip_str: str) -> bool:
    addr = ipaddress.ip_address(ip_str)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_webhook_url(
    url: str,
    *,
    allow_localhost: bool = False,
    resolve_dns: bool = True,
    resolver: ResolveFn = _resolve_host_ips,
) -> str:
    """Webhook hedef adresini şema ve SSRF kurallarına göre doğrular."""
    cleaned = url.strip()
    if not cleaned:
        raise WebhookSecurityError("Webhook adresi boş olamaz.")
    parsed = urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise WebhookSecurityError("Webhook adresinde geçerli bir sunucu adı yok.")
    if parsed.username or parsed.password:
        raise WebhookSecurityError("Webhook adresinde kullanıcı adı veya şifre bulunamaz.")

    is_localhost = host in _LOCALHOST_HOSTS
    if not (scheme == "https" or (scheme == "http" and allow_localhost and is_localhost)):
        raise WebhookSecurityError(
            "Webhook adresi yalnızca https:// olabilir (geliştirmede http://localhost izinli)."
        )

    port = parsed.port or (443 if scheme == "https" else 80)

    # Doğrudan IP literali kontrolü (resolve_dns=False olsa bile)
    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if not (allow_localhost and is_localhost and literal_ip.is_loopback) and _is_forbidden_ip(
            str(literal_ip)
        ):
            raise WebhookSecurityError(
                f"Webhook hedefi özel veya yerel IP adresine gidemez: {host}"
            )
        return cleaned

    if resolve_dns:
        try:
            ips = resolver(host, port)
        except OSError as exc:
            raise WebhookError(f"Webhook sunucu adı çözümlenemedi: {host}") from exc
        if not ips:
            raise WebhookError(f"Webhook sunucu adı için IP bulunamadı: {host}")
        for ip_str in ips:
            try:
                addr = ipaddress.ip_address(ip_str)
            except ValueError as exc:
                raise WebhookSecurityError(f"Geçersiz çözümlenmiş IP: {ip_str}") from exc
            if allow_localhost and is_localhost and addr.is_loopback:
                continue
            if _is_forbidden_ip(ip_str):
                raise WebhookSecurityError(
                    f"Webhook hedefi özel veya yerel IP adresine çözümlendi ({ip_str})."
                )

    return cleaned


def validate_webhook_settings(settings: Settings) -> None:
    """Açılışta webhook ayarlarını (secret + URL şema/SSRF) doğrular."""
    settings.validate_webhook_config()
    url = settings.effective_webhook_url
    if url:
        validate_webhook_url(url, allow_localhost=settings.env != "production", resolve_dns=False)


def canonical_payload_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def sign_webhook_payload(body: bytes, *, secret: str, timestamp: int) -> str:
    """`X-FlowPilot-Signature` değerini üretir: `sha256=<hex>`."""
    msg = f"{timestamp}.".encode() + body
    digest = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_webhook_signature(
    body: bytes,
    *,
    secret: str,
    timestamp: str,
    signature: str,
    now: int | None = None,
    tolerance_seconds: int = 300,
) -> bool:
    """Gelen webhook imzasını ve zaman damgası penceresini doğrular."""
    try:
        ts = int(timestamp)
    except (TypeError, ValueError):
        return False
    current = int(_now().timestamp()) if now is None else now
    if abs(current - ts) > tolerance_seconds:
        return False
    expected = sign_webhook_payload(body, secret=secret, timestamp=ts)
    return hmac.compare_digest(expected, signature)


def _email_link(email_id: UUID, settings: Settings) -> str:
    base = settings.public_base_url.strip().rstrip("/")
    path = f"/eposta/{email_id}"
    return f"{base}{path}" if base else path


def enqueue_proposal_executed(
    session: Session,
    proposal: Proposal,
    *,
    settings: Settings,
) -> WebhookDelivery | None:
    """`proposal.executed` olayını aynı DB işleminde kuyruğa yazar (e-posta gövdesi yok)."""
    url = settings.effective_webhook_url
    if not url or not settings.webhook_secret.strip():
        return None
    delivery_id = uuid.uuid4()
    payload: dict[str, Any] = {
        "event": "proposal.executed",
        "event_id": str(delivery_id),
        "occurred_at": _now().isoformat(),
        "id": str(proposal.id),
        "email_id": str(proposal.email_id),
        "type": proposal.type,
        "department": proposal.department,
        "summary": proposal.summary,
        "link": _email_link(proposal.email_id, settings),
    }
    row = WebhookDelivery(
        id=delivery_id,
        event="proposal.executed",
        entity_id=proposal.id,
        url=url,
        payload=payload,
        status=WebhookStatus.QUEUED,
    )
    session.add(row)
    session.flush()
    return row


def enqueue_email_routed(
    session: Session,
    email: Email,
    routes: list[Route],
    *,
    settings: Settings,
) -> WebhookDelivery | None:
    """`email.routed` olayını aynı DB işleminde kuyruğa yazar (e-posta gövdesi yok)."""
    url = settings.effective_webhook_url
    if not url or not settings.webhook_secret.strip() or not routes:
        return None
    delivery_id = uuid.uuid4()
    primary = routes[0]
    departments = [r.department for r in routes]
    summary = ", ".join(f"{r.department}/{r.intent or '-'}" for r in routes)
    payload: dict[str, Any] = {
        "event": "email.routed",
        "event_id": str(delivery_id),
        "occurred_at": _now().isoformat(),
        "id": str(email.id),
        "type": primary.intent or "routed",
        "department": primary.department,
        "departments": departments,
        "summary": summary,
        "link": _email_link(email.id, settings),
    }
    row = WebhookDelivery(
        id=delivery_id,
        event="email.routed",
        entity_id=email.id,
        url=url,
        payload=payload,
        status=WebhookStatus.QUEUED,
    )
    session.add(row)
    session.flush()
    return row


def send_webhook_request(
    url: str,
    body: bytes,
    headers: dict[str, str],
    timeout: float = 10.0,
) -> int:
    """Yönlendirmeleri takip etmeden süre sınırlı HTTP POST gönderir; HTTP durum kodunu döner."""
    with httpx2.Client(timeout=timeout, follow_redirects=False) as client:
        response = client.post(url, content=body, headers=headers)
        return response.status_code


def _reclaim_stuck_sending(
    session_scope: SessionScope, *, now: datetime, stale_after_seconds: float, max_attempts: int
) -> None:
    cutoff = now - timedelta(seconds=stale_after_seconds)
    with session_scope() as session:
        rows = session.scalars(
            select(WebhookDelivery)
            .where(
                WebhookDelivery.status == WebhookStatus.SENDING,
                or_(
                    WebhookDelivery.next_attempt_at.is_(None),
                    WebhookDelivery.next_attempt_at <= cutoff,
                ),
            )
            .with_for_update(skip_locked=True)
        ).all()
        for row in rows:
            if row.attempts >= max_attempts:
                row.status = WebhookStatus.FAILED
                row.last_error = "Teslimat tamamlanamadan kesildi (üst deneme sınırına ulaşıldı)."
                row.next_attempt_at = None
            else:
                row.status = WebhookStatus.QUEUED
                row.next_attempt_at = now


def process_webhook_queue(
    session_scope: SessionScope,
    *,
    settings: Settings,
    sender: WebhookSenderFn = send_webhook_request,
    resolver: ResolveFn = _resolve_host_ips,
    now_fn: Callable[[], datetime] = _now,
    limit: int = 20,
) -> WebhookReport:
    """Kuyruktaki imzalı webhook teslimatlarını `FOR UPDATE SKIP LOCKED` ile alır ve gönderir."""
    report = WebhookReport()
    if not settings.effective_webhook_url or not settings.webhook_secret.strip():
        return report

    secret = settings.webhook_secret.strip()
    allow_localhost = settings.env != "production"
    max_attempts = max(1, settings.webhook_max_attempts)
    stale_after = max(settings.webhook_timeout_seconds * 3, 60.0)
    _reclaim_stuck_sending(
        session_scope,
        now=now_fn(),
        stale_after_seconds=stale_after,
        max_attempts=max_attempts,
    )

    for _ in range(limit):
        now = now_fn()
        claimed_id: UUID | None = None
        delivery_event = ""
        delivery_url = ""
        delivery_payload: dict[str, Any] = {}

        with session_scope() as session:
            row = session.scalars(
                select(WebhookDelivery)
                .where(
                    WebhookDelivery.status == WebhookStatus.QUEUED,
                    or_(
                        WebhookDelivery.next_attempt_at.is_(None),
                        WebhookDelivery.next_attempt_at <= now,
                    ),
                )
                .order_by(WebhookDelivery.created_at, WebhookDelivery.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            ).first()
            if row is None:
                break
            row.status = WebhookStatus.SENDING
            row.attempts += 1
            row.next_attempt_at = now
            claimed_id = row.id
            delivery_event = row.event
            delivery_url = row.url
            delivery_payload = dict(row.payload)

        assert claimed_id is not None
        status_code: int | None = None
        error_msg: str | None = None
        permanent = False

        try:
            safe_url = validate_webhook_url(
                delivery_url,
                allow_localhost=allow_localhost,
                resolve_dns=True,
                resolver=resolver,
            )
            body = canonical_payload_bytes(delivery_payload)
            ts = int(now_fn().timestamp())
            sig = sign_webhook_payload(body, secret=secret, timestamp=ts)
            headers = {
                "Content-Type": "application/json; charset=utf-8",
                "X-FlowPilot-Event": delivery_event,
                "X-FlowPilot-Delivery": str(claimed_id),
                "X-FlowPilot-Timestamp": str(ts),
                "X-FlowPilot-Signature": sig,
            }
            status_code = sender(safe_url, body, headers, settings.webhook_timeout_seconds)
            if not (200 <= status_code < 300):
                error_msg = f"Alıcı HTTP {status_code} döndü."
        except WebhookSecurityError as exc:
            error_msg = str(exc)[:400]
            permanent = True
        except Exception as exc:
            raw = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
            error_msg = raw.replace(secret, "***")[:400]

        finished_at = now_fn()
        with session_scope() as session:
            row = session.get_one(WebhookDelivery, claimed_id)
            row.last_status_code = status_code
            if error_msg is None:
                row.status = WebhookStatus.SENT
                row.sent_at = finished_at
                row.last_error = None
                row.next_attempt_at = None
                report.sent += 1
            else:
                row.last_error = error_msg
                if permanent or row.attempts >= max_attempts:
                    row.status = WebhookStatus.FAILED
                    row.next_attempt_at = None
                    report.failed += 1
                else:
                    delay = min(
                        _BASE_BACKOFF_SECONDS * (2 ** (row.attempts - 1)),
                        _MAX_BACKOFF_SECONDS,
                    )
                    row.status = WebhookStatus.QUEUED
                    row.next_attempt_at = finished_at + timedelta(seconds=delay)
                    report.requeued += 1

    return report
