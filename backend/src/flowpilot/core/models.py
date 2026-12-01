"""Çekirdek tabloları (v1 kapsamı, bölüm 5).

Departmanların kendi tabloları kendi paketlerindedir.
"""

import enum
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from flowpilot.core.db import Base


def _now() -> datetime:
    return datetime.now(UTC)


def _enum(cls: type[enum.Enum]) -> Enum:
    # Veritabanına üye adları değil değerleri yazılır; yeni değer için göç yeterli.
    return Enum(cls, native_enum=False, length=32, values_callable=lambda e: [m.value for m in e])


class EmailStatus(enum.StrEnum):
    RECEIVED = "received"
    CLASSIFYING = "classifying"
    ROUTED = "routed"
    NEEDS_REVIEW = "needs_review"
    PROCESSING = "processing"
    AWAITING_APPROVAL = "awaiting_approval"
    DONE = "done"


class ParseStatus(enum.StrEnum):
    OK = "ok"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"


class Priority(enum.StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class RouteOrigin(enum.StrEnum):
    AI = "ai"
    MANUAL = "manual"


class RouteStatus(enum.StrEnum):
    OPEN = "open"
    DONE = "done"


class AgentRunStatus(enum.StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ProposalStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"
    FAILED = "failed"


class UserRole(enum.StrEnum):
    ADMIN = "admin"
    DEPARTMENT_USER = "department_user"


class PilotApplicationStatus(enum.StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    CLOSED = "closed"


class OutboundStatus(enum.StrEnum):
    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    CANCELLED = "cancelled"


class WebhookStatus(enum.StrEnum):
    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"


class Email(Base):
    __tablename__ = "email"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    message_id: Mapped[str] = mapped_column(String(998), unique=True)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    source: Mapped[str] = mapped_column(String(32))
    from_addr: Mapped[str] = mapped_column(String(320))
    to_addrs: Mapped[list[str]] = mapped_column(ARRAY(String(320)), default=list)
    cc_addrs: Mapped[list[str]] = mapped_column(ARRAY(String(320)), default=list)
    subject: Mapped[str] = mapped_column(Text, default="")
    body_text: Mapped[str] = mapped_column(Text, default="")
    # Doluysa e-posta ayrıştırılamadı (ham hâli ekte); karar motoru modeli çağırmaz (ADR-021).
    parse_problem: Mapped[str | None] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    status: Mapped[EmailStatus] = mapped_column(_enum(EmailStatus), default=EmailStatus.RECEIVED)
    # Geçerli karar: en son verilen (AI ya da manuel düzeltme). Eski kararlar geçmiş olarak kalır.
    current_decision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "decision.id", ondelete="SET NULL", use_alter=True, name="fk_email_current_decision"
        )
    )

    attachments: Mapped[list["Attachment"]] = relationship(
        back_populates="email", cascade="all, delete-orphan", order_by="Attachment.position"
    )
    decisions: Mapped[list["Decision"]] = relationship(
        back_populates="email",
        cascade="all, delete-orphan",
        order_by="Decision.created_at",
        foreign_keys="Decision.email_id",
    )
    current_decision: Mapped["Decision | None"] = relationship(
        foreign_keys=[current_decision_id], post_update=True
    )


class Attachment(Base):
    __tablename__ = "attachment"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("email.id", ondelete="CASCADE"))
    position: Mapped[int]
    filename: Mapped[str] = mapped_column(String(255))
    mime: Mapped[str] = mapped_column(String(255))
    size: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(512))
    parse_status: Mapped[ParseStatus] = mapped_column(_enum(ParseStatus))
    parse_error: Mapped[str | None] = mapped_column(Text)
    extracted_text: Mapped[str | None] = mapped_column(Text)

    email: Mapped[Email] = relationship(back_populates="attachments")

    __table_args__ = (Index("ix_attachment_email_id", "email_id"),)


class Decision(Base):
    """Decision Engine'in bir e-posta için kararı. Silinmez; düzeltme yeni rota ekler."""

    __tablename__ = "decision"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("email.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    model: Mapped[str] = mapped_column(String(128))
    prompt_version: Mapped[str] = mapped_column(String(32))
    reasoning: Mapped[str] = mapped_column(Text, default="")
    needs_review: Mapped[bool]
    review_reason: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int]
    raw_output: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    email: Mapped[Email] = relationship(back_populates="decisions", foreign_keys=[email_id])
    routes: Mapped[list["Route"]] = relationship(
        back_populates="decision", cascade="all, delete-orphan", order_by="Route.position"
    )

    __table_args__ = (Index("ix_decision_email_id", "email_id"),)


class Route(Base):
    __tablename__ = "route"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    decision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("decision.id", ondelete="CASCADE"))
    position: Mapped[int]
    department: Mapped[str] = mapped_column(String(64))
    intent: Mapped[str | None] = mapped_column(String(64))
    priority: Mapped[Priority] = mapped_column(_enum(Priority))
    confidence: Mapped[float] = mapped_column(Float)
    suggested_action: Mapped[str] = mapped_column(Text, default="")
    origin: Mapped[RouteOrigin] = mapped_column(_enum(RouteOrigin), default=RouteOrigin.AI)
    status: Mapped[RouteStatus] = mapped_column(_enum(RouteStatus), default=RouteStatus.OPEN)
    done_by: Mapped[str | None] = mapped_column(String(320))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    decision: Mapped[Decision] = relationship(back_populates="routes")

    __table_args__ = (
        Index("ix_route_decision_id", "decision_id"),
        Index("ix_route_department", "department"),
    )


class AgentRun(Base):
    """Bir departman ajanının bir rota için çalışması (ADR-014). Rota başına bir tane."""

    __tablename__ = "agent_run"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("email.id", ondelete="CASCADE"))
    route_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("route.id", ondelete="CASCADE"), unique=True
    )
    department: Mapped[str] = mapped_column(String(64))
    status: Mapped[AgentRunStatus] = mapped_column(_enum(AgentRunStatus))
    attempts: Mapped[int] = mapped_column(default=1)
    error: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)  # ajanın çalışma notu (ADR-020)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    proposals: Mapped[list["Proposal"]] = relationship(
        back_populates="agent_run", order_by="Proposal.created_at"
    )

    __table_args__ = (Index("ix_agent_run_email_id", "email_id"),)


class Proposal(Base):
    """Ajanın önerisi. Yalnızca `core/proposals.execute` uygular; tam bir kez (ADR-014)."""

    __tablename__ = "proposal"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    agent_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agent_run.id", ondelete="CASCADE"))
    email_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("email.id", ondelete="CASCADE"))
    department: Mapped[str] = mapped_column(String(64))
    type: Mapped[str] = mapped_column(String(64))
    summary: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    original_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    edited_by: Mapped[str | None] = mapped_column(String(320), default=None)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    status: Mapped[ProposalStatus] = mapped_column(_enum(ProposalStatus))
    requires_approval: Mapped[bool] = mapped_column(default=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    decided_by: Mapped[str | None] = mapped_column(String(320))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(Text)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)

    agent_run: Mapped[AgentRun] = relationship(back_populates="proposals")

    __table_args__ = (
        Index("ix_proposal_email_id", "email_id"),
        Index("ix_proposal_status", "status"),
    )


class Correction(Base):
    """Bir kullanıcının yönlendirme düzeltmesi; değerlendirme setine aday örnektir."""

    __tablename__ = "correction"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("email.id", ondelete="CASCADE"))
    from_decision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("decision.id", ondelete="SET NULL")
    )
    to_decision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("decision.id", ondelete="CASCADE"))
    user_email: Mapped[str] = mapped_column(String(320))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (Index("ix_correction_email_id", "email_id"),)


class User(Base):
    __tablename__ = "app_user"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[UserRole] = mapped_column(_enum(UserRole))
    departments: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    def can_see(self, department: str) -> bool:
        return self.role is UserRole.ADMIN or department in self.departments


class AuditEvent(Base):
    """Denetim kaydı: yalnızca eklenir, güncellenmez ve silinmez."""

    __tablename__ = "audit_event"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    actor: Mapped[str] = mapped_column(String(128))
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[str] = mapped_column(String(64))
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    __table_args__ = (Index("ix_audit_event_entity", "entity_type", "entity_id"),)


class MailboxCursor(Base):
    """İşleyicinin posta kutusunda kaldığı yer (ADR-017); yeniden başlayınca buradan devam eder."""

    __tablename__ = "mailbox_cursor"

    key: Mapped[str] = mapped_column(String(512), primary_key=True)  # sunucu/kullanıcı/klasör
    uidvalidity: Mapped[str] = mapped_column(String(64))
    last_uid: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Mailbox(Base):
    """Panelden bağlanan IMAP posta kutusu (3 adımın 1. adımı)."""

    __tablename__ = "mailbox"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    host: Mapped[str] = mapped_column(String(255))
    port: Mapped[int] = mapped_column(default=993)
    username: Mapped[str] = mapped_column(String(320))
    password_encrypted: Mapped[str] = mapped_column(Text)
    folder: Mapped[str] = mapped_column(String(255), default="INBOX")
    smtp_host: Mapped[str | None] = mapped_column(String(255), default=None)
    smtp_port: Mapped[int | None] = mapped_column(default=None)
    smtp_security: Mapped[str] = mapped_column(String(16), default="ssl", server_default="ssl")
    from_address: Mapped[str | None] = mapped_column(String(320), default=None)
    enabled: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("host", "username", "folder", name="uq_mailbox_host_username_folder"),
    )


class CompanyProfileRecord(Base):
    """Şirket profili (tek satır; ADR-025): karar motoru talimatları ve sürüm sayacı."""

    __tablename__ = "company_profile"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False, default=1)
    name: Mapped[str] = mapped_column(String(200))
    short_name: Mapped[str | None] = mapped_column(String(100), default=None)
    description: Mapped[str] = mapped_column(Text, default="")
    internal_domains: Mapped[list[str]] = mapped_column(ARRAY(String(255)), default=list)
    config_version: Mapped[int] = mapped_column(BigInteger, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    __table_args__ = (CheckConstraint("id = 1", name="ck_company_profile_singleton"),)


class DepartmentRecord(Base):
    """Veritabanında yapılandırılan departman tanımı (ADR-025)."""

    __tablename__ = "department"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    color: Mapped[str | None] = mapped_column(String(32), default=None)
    position: Mapped[int] = mapped_column(default=0)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    intents: Mapped[list["DepartmentIntentRecord"]] = relationship(
        back_populates="department",
        cascade="all, delete-orphan",
        order_by=lambda: (DepartmentIntentRecord.position, DepartmentIntentRecord.key),
    )


class DepartmentIntentRecord(Base):
    """Bir departmanın e-posta konu türü (intent) tanımı (ADR-025)."""

    __tablename__ = "department_intent"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    department_key: Mapped[str] = mapped_column(
        String(64), ForeignKey("department.key", ondelete="CASCADE")
    )
    key: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(200), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    examples: Mapped[list[str]] = mapped_column(JSONB, default=list)
    position: Mapped[int] = mapped_column(default=0)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    department: Mapped[DepartmentRecord] = relationship(back_populates="intents")

    __table_args__ = (
        UniqueConstraint("department_key", "key", name="uq_department_intent_dept_key"),
        Index("ix_department_intent_department_key", "department_key"),
    )


class PilotApplication(Base):
    """Tanıtım sayfasından gelen pilot programı başvurusu.

    Veri en aza indirme: IP adresi ve tarayıcı bilgisi saklanmaz.
    """

    __tablename__ = "pilot_application"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(120))
    work_email: Mapped[str] = mapped_column(String(255))
    company: Mapped[str] = mapped_column(String(120))
    role: Mapped[str | None] = mapped_column(String(120), default=None)
    company_size: Mapped[str] = mapped_column(String(32))
    note: Mapped[str | None] = mapped_column(Text, default=None)
    consent_text_version: Mapped[str] = mapped_column(String(32))
    status: Mapped[PilotApplicationStatus] = mapped_column(
        _enum(PilotApplicationStatus), default=PilotApplicationStatus.NEW
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    __table_args__ = (
        Index("ix_pilot_application_work_email_created_at", "work_email", "created_at"),
        Index("ix_pilot_application_created_at", "created_at"),
    )


class OutboundEmail(Base):
    """Onaylanan yanıt taslağının giden e-posta kuyruğu kaydı (ADR-027)."""

    __tablename__ = "outbound_email"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("proposal.id", ondelete="CASCADE"), unique=True
    )
    email_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("email.id", ondelete="CASCADE"))
    mailbox_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mailbox.id", ondelete="SET NULL"), default=None
    )
    to_addrs: Mapped[list[str]] = mapped_column(ARRAY(String(320)), default=list)
    cc_addrs: Mapped[list[str]] = mapped_column(ARRAY(String(320)), default=list)
    subject: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    message_id: Mapped[str] = mapped_column(String(998), unique=True)
    in_reply_to: Mapped[str | None] = mapped_column(String(998), default=None)
    references: Mapped[str | None] = mapped_column(Text, default=None)
    status: Mapped[OutboundStatus] = mapped_column(
        _enum(OutboundStatus), default=OutboundStatus.QUEUED
    )
    mode: Mapped[str] = mapped_column(String(16))
    actual_recipients: Mapped[list[str]] = mapped_column(ARRAY(String(320)), default=list)
    attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    last_error: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    __table_args__ = (
        Index("ix_outbound_email_email_id", "email_id"),
        Index("ix_outbound_email_status_next", "status", "next_attempt_at"),
    )


class WebhookDelivery(Base):
    """İmzalı webhook teslimat kuyruğu (ADR-027)."""

    __tablename__ = "webhook_delivery"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    event: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[uuid.UUID] = mapped_column(index=True)
    url: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[WebhookStatus] = mapped_column(
        _enum(WebhookStatus), default=WebhookStatus.QUEUED
    )
    attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    last_status_code: Mapped[int | None] = mapped_column(default=None)
    last_error: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    __table_args__ = (Index("ix_webhook_delivery_status_next", "status", "next_attempt_at"),)
