"""Posta kutusu yönetimi (panelden IMAP yapılandırma, 1. adım)."""

from dataclasses import dataclass
from typing import Any, Literal, Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from flowpilot.config import Settings
from flowpilot.core import audit
from flowpilot.core.crypto import SecretDecryptError, decrypt_secret, encrypt_secret
from flowpilot.core.ingestion.sources.imap import ImapTestResult, test_connection
from flowpilot.core.models import Mailbox
from flowpilot.core.outbound import (
    OutboundError,
    SmtpConfig,
    SmtpSenderFn,
    SmtpTestResult,
    send_smtp_message,
    send_test_email,
    validate_email_addr,
)


class ImapTesterFn(Protocol):
    def __call__(
        self,
        *,
        host: str,
        port: int = 993,
        username: str,
        password: str,
        folder: str = "INBOX",
        timeout: float = 10.0,
    ) -> ImapTestResult: ...


@dataclass(frozen=True)
class MailboxPreset:
    key: str
    label: str
    host: str
    port: int
    folder: str
    help_url: str | None
    note: str
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_security: Literal["ssl", "starttls"] = "ssl"


MAILBOX_PRESETS: tuple[MailboxPreset, ...] = (
    MailboxPreset(
        key="gmail",
        label="Gmail",
        host="imap.gmail.com",
        port=993,
        folder="INBOX",
        help_url="https://support.google.com/accounts/answer/185833",
        note="Google Hesabı → Güvenlik → 2 Adımlı Doğrulama → Uygulama Şifreleri",
        smtp_host="smtp.gmail.com",
        smtp_port=465,
        smtp_security="ssl",
    ),
    MailboxPreset(
        key="yandex",
        label="Yandex Mail",
        host="imap.yandex.com",
        port=993,
        folder="INBOX",
        help_url="https://yandex.com/support/id/authorization/app-passwords.html",
        note="Yandex ID → Güvenlik → Uygulama Şifreleri",
        smtp_host="smtp.yandex.com",
        smtp_port=465,
        smtp_security="ssl",
    ),
    MailboxPreset(
        key="icloud",
        label="iCloud Mail",
        host="imap.mail.me.com",
        port=993,
        folder="INBOX",
        help_url="https://support.apple.com/102654",
        note="Apple Hesabı → Giriş ve Güvenlik → Uygulama Özel Parolaları",
        smtp_host="smtp.mail.me.com",
        smtp_port=587,
        smtp_security="starttls",
    ),
    MailboxPreset(
        key="other",
        label="Diğer",
        host="",
        port=993,
        folder="INBOX",
        help_url=None,
        note="Özel IMAP sunucunuzun SSL (993) bilgilerini girin.",
        smtp_host="",
        smtp_port=465,
        smtp_security="ssl",
    ),
)


class MailboxError(Exception):
    pass


class MailboxNotFoundError(MailboxError):
    pass


class MailboxDuplicateError(MailboxError):
    pass


class MailboxValidationError(MailboxError):
    pass


def normalize_fields(host: str, username: str, folder: str) -> tuple[str, str, str]:
    clean_host = host.strip().lower()
    clean_user = username.strip()
    clean_folder = folder.strip() or "INBOX"
    return clean_host, clean_user, clean_folder


def list_mailboxes(session: Session) -> list[Mailbox]:
    return list(session.scalars(select(Mailbox).order_by(Mailbox.created_at, Mailbox.name)).all())


def get_mailbox(session: Session, mailbox_id: UUID) -> Mailbox:
    mb = session.get(Mailbox, mailbox_id)
    if mb is None:
        raise MailboxNotFoundError("Posta kutusu bulunamadı.")
    return mb


def _ensure_unique(
    session: Session,
    *,
    host: str,
    username: str,
    folder: str,
    exclude_id: UUID | None = None,
) -> None:
    stmt = select(Mailbox.id).where(
        Mailbox.host == host, Mailbox.username == username, Mailbox.folder == folder
    )
    if exclude_id is not None:
        stmt = stmt.where(Mailbox.id != exclude_id)
    if session.scalars(stmt.limit(1)).first() is not None:
        raise MailboxDuplicateError(
            "Bu sunucu, kullanıcı ve klasör için zaten bir posta kutusu kayıtlı."
        )


def _normalize_smtp(
    smtp_host: str | None,
    smtp_port: int | None,
    smtp_security: str | None,
    from_address: str | None,
) -> tuple[str | None, int | None, str, str | None]:
    clean_smtp_host = (smtp_host or "").strip().lower() or None
    sec = (smtp_security or "ssl").strip().lower()
    if sec not in ("ssl", "starttls", "none"):
        raise MailboxValidationError("SMTP güvenlik türü ssl veya starttls olmalıdır.")
    clean_port = smtp_port if clean_smtp_host else None
    if clean_smtp_host and clean_port is None:
        clean_port = 465 if sec == "ssl" else 587
    clean_from = (from_address or "").strip() or None
    if clean_from is not None:
        try:
            clean_from = validate_email_addr(clean_from, label="Gönderen adresi")
        except OutboundError as exc:
            raise MailboxValidationError(str(exc)) from exc
    return clean_smtp_host, clean_port, sec, clean_from


def create_mailbox(
    session: Session,
    *,
    name: str,
    host: str,
    port: int,
    username: str,
    password: str,
    folder: str,
    enabled: bool,
    encryption_key: str,
    secret_key: str,
    actor: str,
    smtp_host: str | None = None,
    smtp_port: int | None = None,
    smtp_security: str = "ssl",
    from_address: str | None = None,
) -> Mailbox:
    clean_name = name.strip()
    clean_host, clean_user, clean_folder = normalize_fields(host, username, folder)
    if not clean_name or not clean_host or not clean_user:
        raise MailboxValidationError("Ad, sunucu ve kullanıcı adı boş olamaz.")
    if not password.strip():
        raise MailboxValidationError("Uygulama şifresi zorunludur.")
    clean_smtp_host, clean_smtp_port, clean_sec, clean_from = _normalize_smtp(
        smtp_host, smtp_port, smtp_security, from_address
    )
    _ensure_unique(session, host=clean_host, username=clean_user, folder=clean_folder)
    mb = Mailbox(
        name=clean_name,
        host=clean_host,
        port=port,
        username=clean_user,
        password_encrypted=encrypt_secret(
            password, encryption_key=encryption_key, secret_key=secret_key
        ),
        folder=clean_folder,
        smtp_host=clean_smtp_host,
        smtp_port=clean_smtp_port,
        smtp_security=clean_sec,
        from_address=clean_from,
        enabled=enabled,
    )
    session.add(mb)
    session.flush()
    audit.record(
        session,
        actor=actor,
        action="mailbox.created",
        entity_type="mailbox",
        entity_id=str(mb.id),
        data={
            "name": mb.name,
            "host": mb.host,
            "port": mb.port,
            "username": mb.username,
            "folder": mb.folder,
            "enabled": mb.enabled,
        },
    )
    return mb


def update_mailbox(
    session: Session,
    mailbox_id: UUID,
    *,
    name: str | None = None,
    host: str | None = None,
    port: int | None = None,
    username: str | None = None,
    password: str | None = None,
    folder: str | None = None,
    enabled: bool | None = None,
    smtp_host: str | None = None,
    smtp_port: int | None = None,
    smtp_security: str | None = None,
    from_address: str | None = None,
    encryption_key: str,
    secret_key: str,
    actor: str,
) -> Mailbox:
    mb = get_mailbox(session, mailbox_id)
    changed: list[str] = []

    if name is not None:
        clean_name = name.strip()
        if not clean_name:
            raise MailboxValidationError("Görünen ad boş olamaz.")
        if clean_name != mb.name:
            mb.name = clean_name
            changed.append("name")

    new_host, new_user, new_folder = normalize_fields(
        host if host is not None else mb.host,
        username if username is not None else mb.username,
        folder if folder is not None else mb.folder,
    )
    if not new_host or not new_user:
        raise MailboxValidationError("Sunucu ve kullanıcı adı boş olamaz.")

    new_smtp_host, new_smtp_port, new_smtp_sec, new_from = _normalize_smtp(
        smtp_host if smtp_host is not None else mb.smtp_host,
        smtp_port if smtp_port is not None else mb.smtp_port,
        smtp_security if smtp_security is not None else mb.smtp_security,
        from_address if from_address is not None else mb.from_address,
    )

    has_new_password = password is not None and bool(password.strip())
    smtp_target_changed = (
        new_smtp_host is not None and new_smtp_host != (mb.smtp_host or None)
    ) or (
        new_smtp_host is not None
        and new_smtp_port is not None
        and mb.smtp_port is not None
        and new_smtp_port != mb.smtp_port
    )
    if (
        new_host != mb.host
        or new_user != mb.username
        or (port is not None and port != mb.port)
        or smtp_target_changed
    ) and not has_new_password:
        raise MailboxValidationError(
            "Sunucu ya da kullanıcı adı değişti: uygulama şifresini yeniden girin."
        )
    if (new_host, new_user, new_folder) != (mb.host, mb.username, mb.folder):
        _ensure_unique(
            session, host=new_host, username=new_user, folder=new_folder, exclude_id=mb.id
        )
        if new_host != mb.host:
            mb.host = new_host
            changed.append("host")
        if new_user != mb.username:
            mb.username = new_user
            changed.append("username")
        if new_folder != mb.folder:
            mb.folder = new_folder
            changed.append("folder")

    if port is not None and port != mb.port:
        mb.port = port
        changed.append("port")

    if new_smtp_host != mb.smtp_host:
        mb.smtp_host = new_smtp_host
        changed.append("smtp_host")
    if new_smtp_port != mb.smtp_port:
        mb.smtp_port = new_smtp_port
        changed.append("smtp_port")
    if new_smtp_sec != mb.smtp_security:
        mb.smtp_security = new_smtp_sec
        changed.append("smtp_security")
    if new_from != mb.from_address:
        mb.from_address = new_from
        changed.append("from_address")

    if password is not None and password.strip():
        mb.password_encrypted = encrypt_secret(
            password, encryption_key=encryption_key, secret_key=secret_key
        )
        changed.append("password")

    if enabled is not None and enabled != mb.enabled:
        mb.enabled = enabled
        changed.append("enabled")

    session.flush()
    audit.record(
        session,
        actor=actor,
        action="mailbox.updated",
        entity_type="mailbox",
        entity_id=str(mb.id),
        data={"changed": changed},
    )
    return mb


def delete_mailbox(session: Session, mailbox_id: UUID, *, actor: str) -> None:
    mb = get_mailbox(session, mailbox_id)
    data: dict[str, Any] = {
        "name": mb.name,
        "host": mb.host,
        "username": mb.username,
        "folder": mb.folder,
    }
    session.delete(mb)
    session.flush()
    audit.record(
        session,
        actor=actor,
        action="mailbox.deleted",
        entity_type="mailbox",
        entity_id=str(mailbox_id),
        data=data,
    )


def import_env_mailbox(
    session: Session,
    *,
    host: str,
    port: int,
    username: str,
    password: str,
    folder: str,
    encryption_key: str,
    secret_key: str,
    actor: str,
) -> Mailbox:
    """`.env` ayarlarındaki posta kutusunu şifreleyerek veritabanına taşır."""
    if not (host.strip() and username.strip() and password):
        raise MailboxNotFoundError("Ayar dosyasında (.env) tanımlı posta kutusu bulunamadı.")
    clean_host, clean_user, clean_folder = normalize_fields(host, username, folder)
    _ensure_unique(session, host=clean_host, username=clean_user, folder=clean_folder)
    mb = Mailbox(
        name=clean_user,
        host=clean_host,
        port=port,
        username=clean_user,
        password_encrypted=encrypt_secret(
            password, encryption_key=encryption_key, secret_key=secret_key
        ),
        folder=clean_folder,
        enabled=True,
    )
    session.add(mb)
    session.flush()
    audit.record(
        session,
        actor=actor,
        action="mailbox.imported_env",
        entity_type="mailbox",
        entity_id=str(mb.id),
        data={
            "name": mb.name,
            "host": mb.host,
            "port": mb.port,
            "username": mb.username,
            "folder": mb.folder,
        },
    )
    return mb


def test_saved_mailbox(
    session: Session,
    mailbox_id: UUID,
    *,
    encryption_key: str,
    secret_key: str,
    actor: str,
    tester: ImapTesterFn = test_connection,
) -> ImapTestResult:
    mb = get_mailbox(session, mailbox_id)
    try:
        plain_password = decrypt_secret(
            mb.password_encrypted, encryption_key=encryption_key, secret_key=secret_key
        )
    except SecretDecryptError as exc:
        result = ImapTestResult(ok=False, error=str(exc))
    else:
        result = tester(
            host=mb.host,
            port=mb.port,
            username=mb.username,
            password=plain_password,
            folder=mb.folder,
        )
    audit.record(
        session,
        actor=actor,
        action="mailbox.tested",
        entity_type="mailbox",
        entity_id=str(mb.id),
        data={
            "ok": result.ok,
            "message_count": result.message_count,
            "error": result.error,
        },
    )
    return result


def test_mailbox_params(
    session: Session,
    *,
    mailbox_id: UUID | None,
    host: str,
    port: int,
    username: str,
    password: str,
    folder: str,
    encryption_key: str,
    secret_key: str,
    actor: str,
    tester: ImapTesterFn = test_connection,
) -> ImapTestResult:
    clean_host, clean_user, clean_folder = normalize_fields(host, username, folder)
    if not clean_host or not clean_user:
        raise MailboxValidationError("Sunucu ve kullanıcı adı boş olamaz.")

    plain_password = password
    if not plain_password.strip():
        if mailbox_id is None:
            raise MailboxValidationError("Sınama için uygulama şifresi girin.")
        mb = get_mailbox(session, mailbox_id)
        if (clean_host, port, clean_user) != (mb.host, mb.port, mb.username):
            raise MailboxValidationError(
                "Sunucu ya da kullanıcı adı değişti: uygulama şifresini yeniden girin."
            )
        try:
            plain_password = decrypt_secret(
                mb.password_encrypted, encryption_key=encryption_key, secret_key=secret_key
            )
        except SecretDecryptError as exc:
            result = ImapTestResult(ok=False, error=str(exc))
            audit.record(
                session,
                actor=actor,
                action="mailbox.tested",
                entity_type="mailbox",
                entity_id=str(mb.id),
                data={"ok": False, "error": result.error},
            )
            return result

    result = tester(
        host=clean_host,
        port=port,
        username=clean_user,
        password=plain_password,
        folder=clean_folder,
    )
    audit.record(
        session,
        actor=actor,
        action="mailbox.tested",
        entity_type="mailbox",
        entity_id=str(mailbox_id) if mailbox_id else f"{clean_user}@{clean_host}/{clean_folder}",
        data={
            "host": clean_host,
            "username": clean_user,
            "folder": clean_folder,
            "ok": result.ok,
            "message_count": result.message_count,
            "error": result.error,
        },
    )
    return result


def test_smtp_params(
    session: Session,
    *,
    mailbox_id: UUID | None,
    smtp_host: str,
    smtp_port: int,
    smtp_security: str,
    username: str,
    password: str,
    from_address: str | None,
    settings: Settings,
    actor: str,
    smtp_sender: SmtpSenderFn = send_smtp_message,
) -> SmtpTestResult:
    """SMTP ayarlarını deneme e-postasıyla sınar (ADR-024: kayıtlı şifre başka sunucuya gitmez)."""
    clean_smtp_host, clean_smtp_port, clean_sec, clean_from = _normalize_smtp(
        smtp_host, smtp_port, smtp_security, from_address
    )
    clean_user = username.strip()
    if not clean_smtp_host or not clean_user:
        raise MailboxValidationError("SMTP sunucusu ve kullanıcı adı boş olamaz.")

    plain_password = password
    if not plain_password.strip():
        if mailbox_id is None:
            raise MailboxValidationError("Sınama için uygulama şifresi girin.")
        mb = get_mailbox(session, mailbox_id)
        if (clean_smtp_host, clean_smtp_port, clean_user) != (
            mb.smtp_host,
            mb.smtp_port,
            mb.username,
        ):
            raise MailboxValidationError(
                "SMTP sunucusu ya da kullanıcı adı değişti: uygulama şifresini yeniden girin."
            )
        try:
            plain_password = decrypt_secret(
                mb.password_encrypted,
                encryption_key=settings.encryption_key,
                secret_key=settings.secret_key,
            )
        except SecretDecryptError as exc:
            return SmtpTestResult(ok=False, error=str(exc))

    try:
        effective_from = validate_email_addr(clean_from or clean_user, label="Gönderen adresi")
        config = SmtpConfig(
            host=clean_smtp_host,
            port=clean_smtp_port or 465,
            security=clean_sec,  # type: ignore[arg-type]
            username=clean_user,
            password=plain_password,
            from_address=effective_from,
        )
        result = send_test_email(config, settings=settings, smtp_sender=smtp_sender)
    except OutboundError as exc:
        raise MailboxValidationError(str(exc)) from exc

    audit.record(
        session,
        actor=actor,
        action="mailbox.smtp_tested",
        entity_type="mailbox",
        entity_id=str(mailbox_id) if mailbox_id else f"{clean_user}@{clean_smtp_host}",
        data={
            "smtp_host": clean_smtp_host,
            "smtp_port": clean_smtp_port,
            "recipient": result.recipient,
            "ok": result.ok,
            "error": result.error,
        },
    )
    return result
