from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from flowpilot.core.models import (
    AgentRunStatus,
    EmailStatus,
    OutboundStatus,
    ParseStatus,
    PilotApplicationStatus,
    Priority,
    ProposalStatus,
    RouteOrigin,
    RouteStatus,
    UserRole,
)


class UserOut(BaseModel):
    email: str
    name: str
    role: UserRole
    departments: list[str]
    demo_mode: bool = False  # panel "demo verisini sıfırla"yı yalnızca bu açıkken gösterir
    outbound_mode: Literal["off", "test", "live"] = "off"
    outbound_test_recipient: str = ""


class AuthConfigOut(BaseModel):
    demo_mode: bool
    demo_accounts: bool  # giriş sayfasında demo hesapları gösterilsin mi
    public_site: bool = False
    repo_url: str = ""
    data_controller_name: str = ""
    contact_email: str = ""


class DemoResetOut(BaseModel):
    emails: int
    proposals: int


class LoginIn(BaseModel):
    email: str
    password: str


class IntentOut(BaseModel):
    key: str
    label: str
    description: str


class DepartmentOut(BaseModel):
    key: str
    name: str
    description: str
    color: str | None = None
    intents: list[IntentOut]
    open_count: int


class CountsOut(BaseModel):
    all: int
    needs_review: int
    awaiting_approval: int
    departments: list[DepartmentOut]


class RouteOut(BaseModel):
    id: UUID
    department: str
    department_name: str = ""
    department_archived: bool = False
    intent: str | None
    intent_label: str | None = None
    priority: Priority
    confidence: float
    suggested_action: str
    origin: RouteOrigin
    status: RouteStatus
    done_by: str | None
    done_at: datetime | None


class EmailListItem(BaseModel):
    id: UUID
    from_addr: str
    subject: str
    snippet: str
    received_at: datetime
    status: EmailStatus
    attachment_count: int
    routes: list[RouteOut]


class EmailListOut(BaseModel):
    items: list[EmailListItem]
    total: int


class AttachmentOut(BaseModel):
    id: UUID
    filename: str
    mime: str
    size: int
    parse_status: ParseStatus
    parse_error: str | None
    text_preview: str | None
    text_truncated: bool


class DecisionOut(BaseModel):
    id: UUID
    created_at: datetime
    model: str
    prompt_version: str
    reasoning: str
    needs_review: bool
    review_reason: str | None
    routes: list[RouteOut]


class EventOut(BaseModel):
    at: datetime
    actor: str
    action: str
    data: dict[str, Any]


class OutboundEmailOut(BaseModel):
    id: UUID
    status: OutboundStatus
    mode: str
    to_addrs: list[str]
    actual_recipients: list[str]
    subject: str
    body: str
    attempts: int
    last_error: str | None = None
    created_at: datetime
    sent_at: datetime | None = None


class ProposalOut(BaseModel):
    id: UUID
    department: str
    type: str
    type_label: str
    summary: str
    payload: dict[str, Any]
    original_payload: dict[str, Any] | None = None
    version: int = 1
    edited_by: str | None = None
    edited_at: datetime | None = None
    status: ProposalStatus
    requires_approval: bool
    created_at: datetime
    decided_by: str | None
    decided_at: datetime | None
    reason: str | None
    executed_at: datetime | None
    attempts: int
    result: dict[str, Any] | None
    error: str | None
    current: bool
    outbound: OutboundEmailOut | None = None


class ProposalEditIn(BaseModel):
    payload: dict[str, Any]
    expected_version: int | None = Field(default=None, ge=1)


class ProposalApproveIn(BaseModel):
    expected_version: int | None = Field(default=None, ge=1)


class AgentRunOut(BaseModel):
    id: UUID
    department: str
    status: AgentRunStatus
    attempts: int
    error: str | None
    note: str | None = None
    started_at: datetime
    finished_at: datetime | None


class EmailDetail(BaseModel):
    id: UUID
    message_id: str
    source: str
    from_addr: str
    to_addrs: list[str]
    cc_addrs: list[str]
    subject: str
    body_text: str
    parse_problem: str | None = None
    received_at: datetime
    status: EmailStatus
    attachments: list[AttachmentOut]
    current_decision: DecisionOut | None
    previous_decisions: list[DecisionOut]
    agent_runs: list[AgentRunOut]
    proposals: list[ProposalOut]
    events: list[EventOut]


class RouteIn(BaseModel):
    department: str
    intent: str
    priority: Priority = Priority.NORMAL
    suggested_action: str = ""


class CorrectionIn(BaseModel):
    routes: list[RouteIn] = Field(min_length=1)
    reason: str


class ReasonIn(BaseModel):
    reason: str = ""


class AuditItem(BaseModel):
    id: int
    at: datetime
    actor: str
    action: str
    entity_type: str
    entity_id: str
    email_subject: str | None
    data: dict[str, Any]


class AuditOut(BaseModel):
    items: list[AuditItem]
    total: int


# ---------- Posta kutuları ----------


class MailboxPresetOut(BaseModel):
    key: str
    label: str
    host: str
    port: int
    folder: str
    help_url: str | None = None
    note: str
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_security: Literal["ssl", "starttls"] = "ssl"


class MailboxOut(BaseModel):
    id: UUID | None = None
    source: Literal["db", "env"]
    name: str
    host: str
    port: int
    username: str
    folder: str
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_security: str = "ssl"
    from_address: str | None = None
    enabled: bool
    has_password: bool
    in_env: bool = False
    last_checked_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MailboxListOut(BaseModel):
    items: list[MailboxOut]


class MailboxCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=993, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1)
    folder: str = Field(default="INBOX", max_length=255)
    smtp_host: str | None = Field(default=None, max_length=255)
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_security: Literal["ssl", "starttls", "none"] = "ssl"
    from_address: str | None = Field(default=None, max_length=320)
    enabled: bool = True


class MailboxUpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    host: str | None = Field(default=None, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    username: str | None = Field(default=None, max_length=320)
    password: str | None = None
    folder: str | None = Field(default=None, max_length=255)
    smtp_host: str | None = Field(default=None, max_length=255)
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_security: Literal["ssl", "starttls", "none"] | None = None
    from_address: str | None = Field(default=None, max_length=320)
    enabled: bool | None = None


class MailboxTestIn(BaseModel):
    id: UUID | None = None
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=993, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=320)
    password: str = ""
    folder: str = Field(default="INBOX", max_length=255)


class MailboxTestOut(BaseModel):
    ok: bool
    message_count: int | None = None
    folders: list[str] | None = None
    error: str | None = None


class MailboxSmtpTestIn(BaseModel):
    id: UUID | None = None
    smtp_host: str = Field(min_length=1, max_length=255)
    smtp_port: int = Field(default=465, ge=1, le=65535)
    smtp_security: Literal["ssl", "starttls", "none"] = "ssl"
    username: str = Field(min_length=1, max_length=320)
    password: str = ""
    from_address: str | None = Field(default=None, max_length=320)


class MailboxSmtpTestOut(BaseModel):
    ok: bool
    recipient: str | None = None
    error: str | None = None


# ---------- Şirket profili ve departman yönetimi (ADR-025) ----------


class CompanyProfileOut(BaseModel):
    name: str
    short_name: str | None = None
    description: str
    internal_domains: list[str]
    config_version: int
    updated_at: datetime


class CompanyProfileUpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    short_name: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=1200)
    internal_domains: list[str] | None = Field(default=None, max_length=10)


class DepartmentIntentCreateIn(BaseModel):
    key: str | None = Field(default=None, max_length=63)
    label: str = Field(max_length=80)
    description: str = Field(max_length=400)
    examples: list[str] = Field(default_factory=list, max_length=5)


class DepartmentIntentUpdateIn(BaseModel):
    label: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=400)
    examples: list[str] | None = Field(default=None, max_length=5)


class DepartmentIntentManageOut(BaseModel):
    key: str
    label: str
    description: str
    examples: list[str]
    position: int
    archived: bool
    archived_at: datetime | None = None
    locked: bool = False


class DepartmentCreateIn(BaseModel):
    key: str | None = Field(default=None, max_length=63)
    name: str = Field(max_length=80)
    description: str = Field(max_length=800)
    color: str | None = Field(default=None, max_length=7)
    intents: list[DepartmentIntentCreateIn] = Field(default_factory=list, max_length=15)


class DepartmentUpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=800)
    color: str | None = Field(default=None, max_length=7)


class DepartmentOrderIn(BaseModel):
    keys: list[str] = Field(max_length=100)


class DepartmentManageOut(BaseModel):
    key: str
    name: str
    description: str
    color: str | None = None
    position: int
    archived: bool
    archived_at: datetime | None = None
    has_agent: bool
    intents: list[DepartmentIntentManageOut]
    warning: str | None = None


class DepartmentListOut(BaseModel):
    items: list[DepartmentManageOut]
    config_version: int


class PilotApplicationCreateIn(BaseModel):
    full_name: str = Field(max_length=200)
    work_email: str = Field(max_length=320)
    company: str = Field(max_length=200)
    role: str | None = Field(default=None, max_length=200)
    company_size: str = Field(max_length=64)
    note: str | None = Field(default=None, max_length=2000)
    consent_accepted: bool = False
    # Gizli bal küpü alanı: gerçek kullanıcı boş bırakır, bot doldurursa sessizce 200 döner.
    website: str | None = Field(default=None, max_length=500)


class PilotApplicationSubmitOut(BaseModel):
    accepted: bool = True


class PilotApplicationOut(BaseModel):
    id: UUID
    full_name: str
    work_email: str
    company: str
    role: str | None
    company_size: str
    note: str | None
    consent_text_version: str
    status: PilotApplicationStatus
    created_at: datetime


class PilotApplicationListOut(BaseModel):
    items: list[PilotApplicationOut]
    total: int


class PilotApplicationStatusIn(BaseModel):
    status: PilotApplicationStatus
