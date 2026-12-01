"""Posta kutusu API uçları (yalnızca yönetici; demo modunda 404)."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from flowpilot.api.deps import Db, ImapTester, MailboxAdmin, SmtpSender
from flowpilot.api.schemas import (
    MailboxCreateIn,
    MailboxListOut,
    MailboxOut,
    MailboxPresetOut,
    MailboxSmtpTestIn,
    MailboxSmtpTestOut,
    MailboxTestIn,
    MailboxTestOut,
    MailboxUpdateIn,
)
from flowpilot.config import get_settings
from flowpilot.core.ingestion.sources.imap import cursor_key
from flowpilot.core.mailboxes import (
    MAILBOX_PRESETS,
    MailboxDuplicateError,
    MailboxNotFoundError,
    MailboxValidationError,
    create_mailbox,
    delete_mailbox,
    import_env_mailbox,
    list_mailboxes,
    test_mailbox_params,
    test_saved_mailbox,
    test_smtp_params,
    update_mailbox,
)
from flowpilot.core.models import Mailbox

mailboxes_router = APIRouter(prefix="/mailboxes", tags=["mailboxes"])


def _to_out(mb: Mailbox, *, in_env: bool = False) -> MailboxOut:
    return MailboxOut(
        id=mb.id,
        source="db",
        name=mb.name,
        host=mb.host,
        port=mb.port,
        username=mb.username,
        folder=mb.folder,
        smtp_host=mb.smtp_host,
        smtp_port=mb.smtp_port,
        smtp_security=mb.smtp_security,
        from_address=mb.from_address,
        enabled=mb.enabled,
        has_password=bool(mb.password_encrypted),
        in_env=in_env,
        last_checked_at=mb.last_checked_at,
        last_success_at=mb.last_success_at,
        last_error=mb.last_error,
        created_at=mb.created_at,
        updated_at=mb.updated_at,
    )


def _env_mailbox_out() -> MailboxOut | None:
    settings = get_settings()
    if not (settings.imap_host.strip() and settings.imap_user.strip()):
        return None
    return MailboxOut(
        id=None,
        source="env",
        name=f"{settings.imap_user.strip()} (.env)",
        host=settings.imap_host.strip().lower(),
        port=settings.imap_port,
        username=settings.imap_user.strip(),
        folder=settings.imap_folder.strip() or "INBOX",
        smtp_host=settings.smtp_host.strip().lower() or None,
        smtp_port=settings.smtp_port if settings.smtp_host.strip() else None,
        smtp_security=settings.smtp_security,
        from_address=(
            settings.smtp_from_address or settings.smtp_user or settings.imap_user
        ).strip()
        or None,
        enabled=True,
        has_password=bool(settings.imap_password),
        in_env=True,
    )


def _env_key() -> str | None:
    env_item = _env_mailbox_out()
    if env_item is None:
        return None
    return cursor_key(env_item.host, env_item.username, env_item.folder)


@mailboxes_router.get("/presets")
def mailbox_presets(_user: MailboxAdmin) -> list[MailboxPresetOut]:
    return [
        MailboxPresetOut(
            key=p.key,
            label=p.label,
            host=p.host,
            port=p.port,
            folder=p.folder,
            help_url=p.help_url,
            note=p.note,
            smtp_host=p.smtp_host,
            smtp_port=p.smtp_port,
            smtp_security=p.smtp_security,
        )
        for p in MAILBOX_PRESETS
    ]


@mailboxes_router.get("")
def get_mailboxes(_user: MailboxAdmin, db: Db) -> MailboxListOut:
    db_rows = list_mailboxes(db)
    db_keys = {cursor_key(mb.host, mb.username, mb.folder) for mb in db_rows}
    env_item = _env_mailbox_out()
    env_key = _env_key()

    items: list[MailboxOut] = []
    if env_item is not None and env_key not in db_keys:
        items.append(env_item)
    items.extend(
        _to_out(
            mb,
            in_env=(env_key is not None and cursor_key(mb.host, mb.username, mb.folder) == env_key),
        )
        for mb in db_rows
    )
    return MailboxListOut(items=items)


@mailboxes_router.post("/import-env", status_code=status.HTTP_201_CREATED)
def post_import_env_mailbox(user: MailboxAdmin, db: Db) -> MailboxOut:
    settings = get_settings()
    try:
        mb = import_env_mailbox(
            db,
            host=settings.imap_host,
            port=settings.imap_port,
            username=settings.imap_user,
            password=settings.imap_password,
            folder=settings.imap_folder,
            encryption_key=settings.encryption_key,
            secret_key=settings.secret_key,
            actor=f"user:{user.email}",
        )
    except MailboxNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except MailboxDuplicateError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return _to_out(mb, in_env=True)


@mailboxes_router.post("", status_code=status.HTTP_201_CREATED)
def post_mailbox(body: MailboxCreateIn, user: MailboxAdmin, db: Db) -> MailboxOut:
    settings = get_settings()
    try:
        mb = create_mailbox(
            db,
            name=body.name,
            host=body.host,
            port=body.port,
            username=body.username,
            password=body.password,
            folder=body.folder,
            enabled=body.enabled,
            smtp_host=body.smtp_host,
            smtp_port=body.smtp_port,
            smtp_security=body.smtp_security,
            from_address=body.from_address,
            encryption_key=settings.encryption_key,
            secret_key=settings.secret_key,
            actor=f"user:{user.email}",
        )
    except MailboxDuplicateError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except MailboxValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return _to_out(mb)


@mailboxes_router.post("/test")
def test_mailbox_form(
    body: MailboxTestIn, user: MailboxAdmin, db: Db, tester: ImapTester
) -> MailboxTestOut:
    settings = get_settings()
    try:
        result = test_mailbox_params(
            db,
            mailbox_id=body.id,
            host=body.host,
            port=body.port,
            username=body.username,
            password=body.password,
            folder=body.folder,
            encryption_key=settings.encryption_key,
            secret_key=settings.secret_key,
            actor=f"user:{user.email}",
            tester=tester,
        )
    except MailboxNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except MailboxValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return MailboxTestOut(
        ok=result.ok,
        message_count=result.message_count,
        folders=result.folders,
        error=result.error,
    )


@mailboxes_router.post("/test-smtp")
def test_mailbox_smtp_form(
    body: MailboxSmtpTestIn, user: MailboxAdmin, db: Db, smtp_sender: SmtpSender
) -> MailboxSmtpTestOut:
    settings = get_settings()
    try:
        result = test_smtp_params(
            db,
            mailbox_id=body.id,
            smtp_host=body.smtp_host,
            smtp_port=body.smtp_port,
            smtp_security=body.smtp_security,
            username=body.username,
            password=body.password,
            from_address=body.from_address,
            settings=settings,
            actor=f"user:{user.email}",
            smtp_sender=smtp_sender,
        )
    except MailboxNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except MailboxValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return MailboxSmtpTestOut(ok=result.ok, recipient=result.recipient, error=result.error)


@mailboxes_router.patch("/{mailbox_id}")
def patch_mailbox(
    mailbox_id: UUID, body: MailboxUpdateIn, user: MailboxAdmin, db: Db
) -> MailboxOut:
    settings = get_settings()
    try:
        mb = update_mailbox(
            db,
            mailbox_id,
            name=body.name,
            host=body.host,
            port=body.port,
            username=body.username,
            password=body.password,
            folder=body.folder,
            enabled=body.enabled,
            smtp_host=body.smtp_host,
            smtp_port=body.smtp_port,
            smtp_security=body.smtp_security,
            from_address=body.from_address,
            encryption_key=settings.encryption_key,
            secret_key=settings.secret_key,
            actor=f"user:{user.email}",
        )
    except MailboxNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except MailboxDuplicateError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except MailboxValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return _to_out(mb)


@mailboxes_router.delete("/{mailbox_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_mailbox(mailbox_id: UUID, user: MailboxAdmin, db: Db) -> None:
    try:
        delete_mailbox(db, mailbox_id, actor=f"user:{user.email}")
    except MailboxNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@mailboxes_router.post("/{mailbox_id}/test")
def test_mailbox_by_id(
    mailbox_id: UUID, user: MailboxAdmin, db: Db, tester: ImapTester
) -> MailboxTestOut:
    settings = get_settings()
    try:
        result = test_saved_mailbox(
            db,
            mailbox_id,
            encryption_key=settings.encryption_key,
            secret_key=settings.secret_key,
            actor=f"user:{user.email}",
            tester=tester,
        )
    except MailboxNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    return MailboxTestOut(
        ok=result.ok,
        message_count=result.message_count,
        folders=result.folders,
        error=result.error,
    )
