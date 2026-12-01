from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, sessionmaker

from flowpilot.bootstrap import get_registry
from flowpilot.config import get_settings
from flowpilot.core.db import get_engine
from flowpilot.core.ingestion.sources.imap import test_connection
from flowpilot.core.mailboxes import ImapTesterFn
from flowpilot.core.models import User, UserRole
from flowpilot.core.outbound import SmtpSenderFn, send_smtp_message
from flowpilot.core.registry import DepartmentRegistry
from flowpilot.core.storage import AttachmentStorage, LocalStorage

SESSION_USER_KEY = "user_id"


def get_db() -> Iterator[Session]:
    """İstek başına bir veritabanı işlemi: hata yoksa commit, varsa rollback."""
    factory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    with factory() as session, session.begin():
        yield session


def get_storage() -> AttachmentStorage:
    return LocalStorage(get_settings().storage_dir)


Db = Annotated[Session, Depends(get_db)]
Storage = Annotated[AttachmentStorage, Depends(get_storage)]


def registry(db: Db) -> DepartmentRegistry:
    return get_registry(db)


Registry = Annotated[DepartmentRegistry, Depends(registry)]


def current_user(request: Request, db: Db) -> User:
    raw = request.session.get(SESSION_USER_KEY)
    user = None
    if raw:
        try:
            user = db.get(User, UUID(raw))
        except ValueError:
            user = None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Giriş yapmanız gerekiyor.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def admin_user(user: CurrentUser) -> User:
    if user.role is not UserRole.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bu işlem için yönetici yetkisi gerekiyor.")
    return user


AdminUser = Annotated[User, Depends(admin_user)]


def mailbox_admin(user: CurrentUser) -> User:
    if get_settings().demo_mode:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bulunamadı.")
    if user.role is not UserRole.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bu işlem için yönetici yetkisi gerekiyor.")
    return user


MailboxAdmin = Annotated[User, Depends(mailbox_admin)]


def get_imap_tester() -> ImapTesterFn:
    return test_connection


ImapTester = Annotated[ImapTesterFn, Depends(get_imap_tester)]


def get_smtp_sender() -> SmtpSenderFn:
    return send_smtp_message


SmtpSender = Annotated[SmtpSenderFn, Depends(get_smtp_sender)]
