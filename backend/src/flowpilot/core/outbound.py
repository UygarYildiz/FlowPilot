"""Giden e-posta kuyruğu ve SMTP gönderimi (ADR-027).

Kurallar:
- `reply_draft` onaylandığında `apply` yalnızca `outbound_email` kuyruğuna yazar; SMTP çağrısı
  asla onay işleminin içinde yapılmaz (işlem geri alınırsa gönderilmiş e-posta geri alınamaz).
- `FLOWPILOT_OUTBOUND_MODE=off` (veya `demo_mode=true`) iken kuyruğa yazılmaz ve işleyici
  hiçbir ileti göndermez.
- `test` kipinde tüm iletiler `FLOWPILOT_OUTBOUND_TEST_RECIPIENT` adresine gider; konu ve gövde
  asıl alıcıyı açıkça işaretler.
- İşleyici `FOR UPDATE SKIP LOCKED` ile alır, kısa işlemde `sending` yapar, SMTP gönderimini
  işlem dışında yürütür. Çökme hâlinde en az bir kez teslim (at-least-once) uygulanır;
  `Message-ID` öneri kimliğinden kararlı türetildiği için alıcı tarafı tekrarları ayıklayabilir.
"""

import re
import smtplib
import ssl
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime, parseaddr
from typing import Literal
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from flowpilot.config import Settings
from flowpilot.core import audit
from flowpilot.core.crypto import SecretDecryptError, decrypt_secret
from flowpilot.core.models import Email, Mailbox, OutboundEmail, OutboundStatus, User

SessionScope = Callable[[], AbstractContextManager[Session]]

_HEADER_FORBIDDEN = ("\r", "\n", "\x00")
_EMAIL_RE = re.compile(r"^[^@\s<>\",;]+@[^@\s<>\",;]+\.[^@\s<>\",;]+$")
_RE_PREFIX = re.compile(r"^(?:re|ynt|cvp|aw)\s*:", re.IGNORECASE)
_BASE_BACKOFF_SECONDS = 30
_MAX_BACKOFF_SECONDS = 900


class OutboundError(ValueError):
    """Kullanıcıya gösterilebilecek giden e-posta hatası."""


class PermanentSendError(OutboundError):
    """Yeniden denemeyle düzelmeyecek gönderim hatası (ör. kutu yok, geçersiz adres)."""


@dataclass(frozen=True)
class SmtpConfig:
    host: str
    port: int
    security: Literal["ssl", "starttls", "none"]
    username: str
    password: str
    from_address: str


@dataclass(frozen=True)
class SmtpTestResult:
    ok: bool
    recipient: str | None = None
    error: str | None = None


@dataclass
class OutboundReport:
    sent: int = 0
    failed: int = 0
    requeued: int = 0

    @property
    def did_work(self) -> bool:
        return bool(self.sent or self.failed or self.requeued)


SmtpSenderFn = Callable[[SmtpConfig, EmailMessage, list[str], float], None]


def _now() -> datetime:
    return datetime.now(UTC)


def _ensure_safe_header(value: str, label: str) -> str:
    if any(ch in value for ch in _HEADER_FORBIDDEN):
        raise OutboundError(f"{label} geçersiz satır sonu karakteri içeriyor.")
    return value.strip()


def validate_email_addr(raw: str, *, label: str = "Alıcı adresi") -> str:
    cleaned = _ensure_safe_header(raw, label)
    if not cleaned:
        raise OutboundError(f"{label} boş olamaz.")
    if "," in cleaned or ";" in cleaned:
        raise OutboundError(f"{label} tek bir e-posta adresi olmalıdır.")
    _, addr = parseaddr(cleaned)
    addr = addr.strip()
    if not addr or not _EMAIL_RE.match(addr):
        raise OutboundError(f"Geçersiz e-posta adresi: {cleaned}")
    return addr


def normalize_reply_subject(subject: str) -> str:
    cleaned = _ensure_safe_header(subject, "Konu")
    if not cleaned:
        raise OutboundError("E-posta konusu boş olamaz.")
    if _RE_PREFIX.match(cleaned):
        return cleaned
    return f"Re: {cleaned}"


def deterministic_message_id(proposal_id: UUID | str, from_address: str | None = None) -> str:
    domain = "flowpilot.local"
    if from_address and "@" in from_address:
        cand = from_address.rsplit("@", 1)[-1].strip().lower()
        if cand and not any(ch in cand for ch in (*_HEADER_FORBIDDEN, " ", ">", "<")):
            domain = cand
    return f"<proposal-{proposal_id}@{domain}>"


def mailbox_source_tag(mailbox_id: UUID) -> str:
    return f"imap:{mailbox_id.hex[:12]}"


def find_mailbox_for_source(session: Session, source: str) -> Mailbox | None:
    """`Email.source` (`imap:<12 hex>`) değerinden veritabanındaki posta kutusunu bulur."""
    if not source.startswith("imap:"):
        return None
    prefix = source.removeprefix("imap:").strip().lower()
    if len(prefix) != 12:
        return None
    rows = session.scalars(select(Mailbox)).all()
    for mb in rows:
        if mb.id.hex[:12] == prefix:
            return mb
    return None


def resolve_smtp_config(
    session: Session,
    *,
    mailbox_id: UUID | None,
    email_source: str,
    settings: Settings,
) -> SmtpConfig:
    """E-postanın geldiği posta kutusunun SMTP yapılandırmasını çözer."""
    mb: Mailbox | None = None
    if mailbox_id is not None:
        mb = session.get(Mailbox, mailbox_id)
    if mb is None and email_source.startswith("imap:"):
        mb = find_mailbox_for_source(session, email_source)

    if mb is not None:
        smtp_host = (mb.smtp_host or "").strip().lower()
        if not smtp_host:
            raise PermanentSendError("Posta kutusu için SMTP sunucusu tanımlı değil.")
        smtp_port = mb.smtp_port or (465 if mb.smtp_security == "ssl" else 587)
        security = mb.smtp_security if mb.smtp_security in ("ssl", "starttls", "none") else "ssl"
        try:
            password = decrypt_secret(
                mb.password_encrypted,
                encryption_key=settings.encryption_key,
                secret_key=settings.secret_key,
            )
        except SecretDecryptError as exc:
            raise PermanentSendError(
                "Posta kutusu şifresi okunamadı; panelden yeniden girin."
            ) from exc
        from_addr = validate_email_addr(mb.from_address or mb.username, label="Gönderen adresi")
        return SmtpConfig(
            host=smtp_host,
            port=smtp_port,
            security=security,  # type: ignore[arg-type]
            username=mb.username,
            password=password,
            from_address=from_addr,
        )

    if email_source == "imap":
        smtp_host = settings.smtp_host.strip().lower()
        if not smtp_host:
            raise PermanentSendError("`.env` posta kutusu için FLOWPILOT_SMTP_HOST tanımlı değil.")
        smtp_user = (settings.smtp_user or settings.imap_user).strip()
        smtp_pass = settings.smtp_password or settings.imap_password
        from_raw = (settings.smtp_from_address or smtp_user).strip()
        from_addr = validate_email_addr(from_raw, label="Gönderen adresi")
        return SmtpConfig(
            host=smtp_host,
            port=settings.smtp_port,
            security=settings.smtp_security,
            username=smtp_user,
            password=smtp_pass,
            from_address=from_addr,
        )

    raise PermanentSendError("Bu e-postanın geldiği posta kutusu tanımlı değil.")


def enqueue_reply(
    session: Session,
    *,
    proposal_id: UUID,
    email_id: UUID,
    to_addr: str,
    subject: str,
    body: str,
    actor: str,
    settings: Settings,
    cc_addrs: list[str] | None = None,
) -> OutboundEmail | None:
    """Onaylanan yanıtı giden kutusu kuyruğuna ekler (aynı DB işleminde).

    Gönderim kipi `off` (ya da demo modu) ise `None` döner ve kuyruğa yazmaz.
    """
    mode = settings.effective_outbound_mode
    if mode == "off":
        return None

    clean_to = [validate_email_addr(to_addr, label="Alıcı")]
    clean_cc = [validate_email_addr(a, label="CC") for a in (cc_addrs or []) if a.strip()]
    clean_subject = normalize_reply_subject(subject)

    if mode == "test":
        test_to = validate_email_addr(settings.outbound_test_recipient, label="Test alıcısı")
        actual_recipients = [test_to]
    else:
        actual_recipients = [*clean_to, *clean_cc]

    email = session.get_one(Email, email_id)
    mb = find_mailbox_for_source(session, email.source)
    from_hint = (
        (mb.from_address or mb.username)
        if mb is not None
        else (settings.smtp_from_address or settings.smtp_user or settings.imap_user)
    )

    in_reply_to: str | None = None
    references: str | None = None
    if email.message_id and not any(ch in email.message_id for ch in _HEADER_FORBIDDEN):
        in_reply_to = email.message_id.strip()
        references = in_reply_to

    row = OutboundEmail(
        proposal_id=proposal_id,
        email_id=email_id,
        mailbox_id=mb.id if mb is not None else None,
        to_addrs=clean_to,
        cc_addrs=clean_cc,
        subject=clean_subject,
        body=body,
        message_id=deterministic_message_id(proposal_id, from_hint),
        in_reply_to=in_reply_to,
        references=references,
        status=OutboundStatus.QUEUED,
        mode=mode,
        actual_recipients=actual_recipients,
    )
    session.add(row)
    session.flush()

    audit.record(
        session,
        actor=actor,
        action="outbound.queued",
        entity_type="email",
        entity_id=email_id,
        data={
            "outbound_id": str(row.id),
            "proposal_id": str(proposal_id),
            "mode": mode,
            "actual_recipients": actual_recipients,
            "message_id": row.message_id,
        },
    )
    return row


def build_email_message(
    *,
    from_address: str,
    to_addrs: list[str],
    cc_addrs: list[str],
    subject: str,
    body: str,
    message_id: str,
    in_reply_to: str | None,
    references: str | None,
    mode: str,
    actual_recipients: list[str],
) -> tuple[EmailMessage, list[str]]:
    """RFC 5322 uyumlu düz metin UTF-8 `EmailMessage` kurar; başlık enjeksiyonunu engeller."""
    clean_from = validate_email_addr(from_address, label="Gönderen adresi")
    clean_to = [validate_email_addr(a, label="Alıcı") for a in to_addrs]
    clean_cc = [validate_email_addr(a, label="CC") for a in cc_addrs]
    clean_actual = [validate_email_addr(a, label="Gerçek alıcı") for a in actual_recipients]
    clean_subject = _ensure_safe_header(subject, "Konu")
    clean_mid = _ensure_safe_header(message_id, "Message-ID")

    msg = EmailMessage()
    msg["From"] = clean_from
    msg["Date"] = format_datetime(_now())
    msg["Message-ID"] = clean_mid

    if in_reply_to:
        msg["In-Reply-To"] = _ensure_safe_header(in_reply_to, "In-Reply-To")
    if references:
        msg["References"] = _ensure_safe_header(references, "References")

    if mode == "test":
        orig = ", ".join(clean_to)
        msg["To"] = ", ".join(clean_actual)
        msg["Subject"] = _ensure_safe_header(f"[TEST → {orig}] {clean_subject}", "Konu")
        cc_note = f" | CC: {', '.join(clean_cc)}" if clean_cc else ""
        full_body = f"[TEST KİPİ — Asıl alıcı: {orig}{cc_note}]\n\n{body}"
    else:
        msg["To"] = ", ".join(clean_to)
        if clean_cc:
            msg["Cc"] = ", ".join(clean_cc)
        msg["Subject"] = clean_subject
        full_body = body

    msg.set_content(full_body, subtype="plain", charset="utf-8")
    return msg, clean_actual


def send_smtp_message(
    config: SmtpConfig,
    message: EmailMessage,
    recipients: list[str],
    timeout: float = 20.0,
) -> None:
    """`smtplib` ile süre sınırlı SMTP gönderimi yapar."""
    ctx = ssl.create_default_context()
    if config.security == "ssl":
        with smtplib.SMTP_SSL(config.host, config.port, timeout=timeout, context=ctx) as server:
            if config.username and config.password:
                server.login(config.username, config.password)
            server.send_message(message, from_addr=config.from_address, to_addrs=recipients)
    elif config.security == "starttls":
        with smtplib.SMTP(config.host, config.port, timeout=timeout) as server:
            server.ehlo()
            server.starttls(context=ctx)
            server.ehlo()
            if config.username and config.password:
                server.login(config.username, config.password)
            server.send_message(message, from_addr=config.from_address, to_addrs=recipients)
    else:
        with smtplib.SMTP(config.host, config.port, timeout=timeout) as server:
            if config.username and config.password:
                server.login(config.username, config.password)
            server.send_message(message, from_addr=config.from_address, to_addrs=recipients)


def _short_smtp_error(exc: Exception, *, secret: str = "") -> str:
    if isinstance(exc, PermanentSendError | OutboundError):
        return str(exc)[:400]
    if isinstance(exc, TimeoutError):
        return "SMTP sunucusu yanıt vermedi (zaman aşımı)."
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return "SMTP kimlik doğrulaması başarısız (kullanıcı adı veya uygulama şifresi hatalı)."
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "SMTP sunucusu alıcı adresini reddetti."
    if isinstance(exc, smtplib.SMTPSenderRefused):
        return "SMTP sunucusu gönderen adresini reddetti."
    if isinstance(exc, OSError):
        return "SMTP sunucusuna ulaşılamadı."
    text = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
    if secret and secret in text:
        text = text.replace(secret, "***")
    return text[:400]


def _reclaim_stuck_sending(
    session_scope: SessionScope, *, now: datetime, stale_after_seconds: float, max_attempts: int
) -> None:
    cutoff = now - timedelta(seconds=stale_after_seconds)
    with session_scope() as session:
        rows = session.scalars(
            select(OutboundEmail)
            .where(
                OutboundEmail.status == OutboundStatus.SENDING,
                or_(
                    OutboundEmail.next_attempt_at.is_(None),
                    OutboundEmail.next_attempt_at <= cutoff,
                ),
            )
            .with_for_update(skip_locked=True)
        ).all()
        for row in rows:
            if row.attempts >= max_attempts:
                row.status = OutboundStatus.FAILED
                row.last_error = "Gönderim tamamlanamadan kesildi (üst deneme sınırına ulaşıldı)."
                row.next_attempt_at = None
                audit.record(
                    session,
                    actor="system",
                    action="outbound.failed",
                    entity_type="email",
                    entity_id=row.email_id,
                    data={
                        "outbound_id": str(row.id),
                        "proposal_id": str(row.proposal_id),
                        "actual_recipients": row.actual_recipients,
                        "attempts": row.attempts,
                        "error": row.last_error,
                    },
                )
            else:
                row.status = OutboundStatus.QUEUED
                row.next_attempt_at = now


def process_outbound_queue(
    session_scope: SessionScope,
    *,
    settings: Settings,
    smtp_sender: SmtpSenderFn = send_smtp_message,
    now_fn: Callable[[], datetime] = _now,
    limit: int = 20,
) -> OutboundReport:
    """Kuyruktaki bekleyen giden e-postaları `FOR UPDATE SKIP LOCKED` ile alır ve gönderir."""
    report = OutboundReport()
    if settings.effective_outbound_mode == "off":
        return report

    max_attempts = max(1, settings.outbound_max_attempts)
    stale_after = max(settings.smtp_timeout_seconds * 3, 120.0)
    _reclaim_stuck_sending(
        session_scope,
        now=now_fn(),
        stale_after_seconds=stale_after,
        max_attempts=max_attempts,
    )

    for _ in range(limit):
        now = now_fn()
        claimed_id: UUID | None = None
        email_source = ""
        mailbox_id: UUID | None = None
        row_snapshot: dict[str, object] = {}

        with session_scope() as session:
            row = session.scalars(
                select(OutboundEmail)
                .where(
                    OutboundEmail.status == OutboundStatus.QUEUED,
                    or_(
                        OutboundEmail.next_attempt_at.is_(None),
                        OutboundEmail.next_attempt_at <= now,
                    ),
                )
                .order_by(OutboundEmail.created_at, OutboundEmail.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            ).first()
            if row is None:
                break
            row.status = OutboundStatus.SENDING
            row.attempts += 1
            row.next_attempt_at = now  # sending başlangıç zamanı (çökme kurtarma için)
            email = session.get_one(Email, row.email_id)
            claimed_id = row.id
            email_source = email.source
            mailbox_id = row.mailbox_id
            row_snapshot = {
                "proposal_id": row.proposal_id,
                "email_id": row.email_id,
                "to_addrs": list(row.to_addrs),
                "cc_addrs": list(row.cc_addrs),
                "subject": row.subject,
                "body": row.body,
                "message_id": row.message_id,
                "in_reply_to": row.in_reply_to,
                "references": row.references,
                "mode": row.mode,
                "actual_recipients": list(row.actual_recipients),
                "attempts": row.attempts,
            }

        assert claimed_id is not None
        smtp_password = ""
        send_error: Exception | None = None
        permanent = False
        try:
            with session_scope() as session:
                config = resolve_smtp_config(
                    session,
                    mailbox_id=mailbox_id,
                    email_source=email_source,
                    settings=settings,
                )
            smtp_password = config.password
            msg, recipients = build_email_message(
                from_address=config.from_address,
                to_addrs=row_snapshot["to_addrs"],  # type: ignore[arg-type]
                cc_addrs=row_snapshot["cc_addrs"],  # type: ignore[arg-type]
                subject=row_snapshot["subject"],  # type: ignore[arg-type]
                body=row_snapshot["body"],  # type: ignore[arg-type]
                message_id=row_snapshot["message_id"],  # type: ignore[arg-type]
                in_reply_to=row_snapshot["in_reply_to"],  # type: ignore[arg-type]
                references=row_snapshot["references"],  # type: ignore[arg-type]
                mode=row_snapshot["mode"],  # type: ignore[arg-type]
                actual_recipients=row_snapshot["actual_recipients"],  # type: ignore[arg-type]
            )
            smtp_sender(config, msg, recipients, settings.smtp_timeout_seconds)
        except PermanentSendError as exc:
            send_error = exc
            permanent = True
        except OutboundError as exc:
            send_error = exc
            permanent = True
        except Exception as exc:
            send_error = exc

        finished_at = now_fn()
        with session_scope() as session:
            row = session.get_one(OutboundEmail, claimed_id)
            if send_error is None:
                row.status = OutboundStatus.SENT
                row.sent_at = finished_at
                row.last_error = None
                row.next_attempt_at = None
                audit.record(
                    session,
                    actor="system",
                    action="outbound.sent",
                    entity_type="email",
                    entity_id=row.email_id,
                    data={
                        "outbound_id": str(row.id),
                        "proposal_id": str(row.proposal_id),
                        "mode": row.mode,
                        "actual_recipients": row.actual_recipients,
                        "message_id": row.message_id,
                        "attempts": row.attempts,
                    },
                )
                report.sent += 1
            else:
                short_err = _short_smtp_error(send_error, secret=smtp_password)
                row.last_error = short_err
                if permanent or row.attempts >= max_attempts:
                    row.status = OutboundStatus.FAILED
                    row.next_attempt_at = None
                    audit.record(
                        session,
                        actor="system",
                        action="outbound.failed",
                        entity_type="email",
                        entity_id=row.email_id,
                        data={
                            "outbound_id": str(row.id),
                            "proposal_id": str(row.proposal_id),
                            "mode": row.mode,
                            "actual_recipients": row.actual_recipients,
                            "attempts": row.attempts,
                            "error": short_err,
                        },
                    )
                    report.failed += 1
                else:
                    delay = min(
                        _BASE_BACKOFF_SECONDS * (2 ** (row.attempts - 1)), _MAX_BACKOFF_SECONDS
                    )
                    next_at = finished_at + timedelta(seconds=delay)
                    row.status = OutboundStatus.QUEUED
                    row.next_attempt_at = next_at
                    audit.record(
                        session,
                        actor="system",
                        action="outbound.retried",
                        entity_type="email",
                        entity_id=row.email_id,
                        data={
                            "outbound_id": str(row.id),
                            "proposal_id": str(row.proposal_id),
                            "actual_recipients": row.actual_recipients,
                            "attempts": row.attempts,
                            "error": short_err,
                            "next_attempt_at": next_at.isoformat(),
                        },
                    )
                    report.requeued += 1

    return report


def retry_outbound(session: Session, outbound: OutboundEmail, *, user: User) -> OutboundEmail:
    """Başarısız (`failed`) giden e-postayı yeniden kuyruğa alır."""
    row = session.execute(
        select(OutboundEmail)
        .where(OutboundEmail.id == outbound.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()
    if row.status is not OutboundStatus.FAILED:
        raise OutboundError("Yalnızca başarısız giden e-postalar yeniden denenebilir.")
    row.status = OutboundStatus.QUEUED
    row.attempts = 0
    row.next_attempt_at = None
    row.last_error = None
    session.flush()
    audit.record(
        session,
        actor=f"user:{user.email}",
        action="outbound.retried",
        entity_type="email",
        entity_id=row.email_id,
        data={
            "outbound_id": str(row.id),
            "proposal_id": str(row.proposal_id),
            "actual_recipients": row.actual_recipients,
            "manual": True,
        },
    )
    return row


def send_test_email(
    config: SmtpConfig,
    *,
    settings: Settings,
    smtp_sender: SmtpSenderFn = send_smtp_message,
) -> SmtpTestResult:
    """Posta kutusu SMTP ayarını kısa bir deneme e-postasıyla sınar."""
    mode = settings.effective_outbound_mode
    if mode == "off":
        raise OutboundError(
            "Gönderim kapalı (FLOWPILOT_OUTBOUND_MODE=off); "
            "sınama için test veya live kipi gerekir."
        )
    recipient = (
        validate_email_addr(settings.outbound_test_recipient, label="Test alıcısı")
        if mode == "test"
        else validate_email_addr(config.from_address, label="Gönderen adresi")
    )
    msg, actual = build_email_message(
        from_address=config.from_address,
        to_addrs=[recipient],
        cc_addrs=[],
        subject="FlowPilot SMTP bağlantı sınaması",
        body="Bu ileti FlowPilot posta kutusu SMTP sınaması için gönderilmiştir.",
        message_id=f"<smtp-test-{uuid.uuid4()}@{config.from_address.rsplit('@', 1)[-1]}>",
        in_reply_to=None,
        references=None,
        mode=mode,
        actual_recipients=[recipient],
    )
    try:
        smtp_sender(config, msg, actual, settings.smtp_timeout_seconds)
    except Exception as exc:
        return SmtpTestResult(
            ok=False,
            recipient=recipient,
            error=_short_smtp_error(exc, secret=config.password),
        )
    return SmtpTestResult(ok=True, recipient=recipient)
