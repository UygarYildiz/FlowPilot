"""Posta kutusu yönetimi (panelden IMAP yapılandırma, 1. adım)."""

from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from flowpilot.core import audit
from flowpilot.core.crypto import SecretDecryptError, decrypt_secret, encrypt_secret
from flowpilot.core.ingestion.sources.imap import ImapTestResult, test_connection
from flowpilot.core.models import Mailbox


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


MAILBOX_PRESETS: tuple[MailboxPreset, ...] = (
    MailboxPreset(
        key="gmail",
        label="Gmail",
        host="imap.gmail.com",
        port=993,
        folder="INBOX",
        help_url="https://support.google.com/accounts/answer/185833",
        note="Google Hesabı → Güvenlik → 2 Adımlı Doğrulama → Uygulama Şifreleri",
    ),
    MailboxPreset(
        key="yandex",
        label="Yandex Mail",
        host="imap.yandex.com",
        port=993,
        folder="INBOX",
        help_url="https://yandex.com/support/id/authorization/app-passwords.html",
        note="Yandex ID → Güvenlik → Uygulama Şifreleri",
    ),
    MailboxPreset(
        key="icloud",
        label="iCloud Mail",
        host="imap.mail.me.com",
        port=993,
        folder="INBOX",
        help_url="https://support.apple.com/102654",
        note="Apple Hesabı → Giriş ve Güvenlik → Uygulama Özel Parolaları",
    ),
    MailboxPreset(
        key="other",
        label="Diğer",
        host="",
        port=993,
        folder="INBOX",
        help_url=None,
        note="Özel IMAP sunucunuzun SSL (993) bilgilerini girin.",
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
) -> Mailbox:
    clean_name = name.strip()
    clean_host, clean_user, clean_folder = normalize_fields(host, username, folder)
    if not clean_name or not clean_host or not clean_user:
        raise MailboxValidationError("Ad, sunucu ve kullanıcı adı boş olamaz.")
    if not password.strip():
        raise MailboxValidationError("Uygulama şifresi zorunludur.")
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
    has_new_password = password is not None and bool(password.strip())
    if (
        new_host != mb.host or new_user != mb.username or (port is not None and port != mb.port)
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
