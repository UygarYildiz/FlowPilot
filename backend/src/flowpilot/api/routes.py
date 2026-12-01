from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from sqlalchemy import ColumnElement, and_, exists, func, or_, select
from sqlalchemy.orm import selectinload

from flowpilot import demo
from flowpilot.api.departments import departments_router, settings_router
from flowpilot.api.deps import (
    SESSION_USER_KEY,
    AdminUser,
    CurrentUser,
    Db,
    Registry,
    Storage,
)
from flowpilot.api.mailboxes import mailboxes_router
from flowpilot.api.pilot_applications import pilot_applications_router
from flowpilot.api.schemas import (
    AgentRunOut,
    AttachmentOut,
    AuditItem,
    AuditOut,
    AuthConfigOut,
    CorrectionIn,
    CountsOut,
    DecisionOut,
    DemoResetOut,
    DepartmentOut,
    EmailDetail,
    EmailListItem,
    EmailListOut,
    EventOut,
    IntentOut,
    LoginIn,
    OutboundEmailOut,
    ProposalApproveIn,
    ProposalEditIn,
    ProposalOut,
    ReasonIn,
    RouteOut,
    UserOut,
)
from flowpilot.config import get_settings
from flowpilot.core.models import (
    AgentRun,
    Attachment,
    AuditEvent,
    Decision,
    Email,
    EmailStatus,
    OutboundEmail,
    Proposal,
    Route,
    RouteStatus,
    User,
    UserRole,
)
from flowpilot.core.outbound import OutboundError, retry_outbound
from flowpilot.core.proposals import (
    ProposalConflictError,
    ProposalError,
    ProposalValidationError,
    approve,
    edit,
    is_current,
    reject,
    retry,
)
from flowpilot.core.registry import DepartmentRegistry
from flowpilot.core.users import authenticate
from flowpilot.core.workflow import (
    RouteInput,
    WorkflowError,
    correct_routes,
    dismiss,
    mark_route_done,
)

router = APIRouter(prefix="/api")
router.include_router(mailboxes_router)
router.include_router(settings_router)
router.include_router(departments_router)
router.include_router(pilot_applications_router)

TEXT_PREVIEW_CHARS = 6000
SNIPPET_CHARS = 140


# ---------- Giriş ----------


def _user_out(user: User) -> UserOut:
    settings = get_settings()
    mode = settings.effective_outbound_mode
    return UserOut(
        email=user.email,
        name=user.name,
        role=user.role,
        departments=user.departments,
        demo_mode=settings.demo_mode,
        outbound_mode=mode,
        outbound_test_recipient=settings.outbound_test_recipient.strip() if mode == "test" else "",
    )


@router.post("/auth/login")
def login(body: LoginIn, request: Request, db: Db) -> UserOut:
    user = authenticate(db, body.email, body.password)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-posta veya şifre hatalı.")
    request.session.clear()
    request.session[SESSION_USER_KEY] = str(user.id)
    return _user_out(user)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request) -> None:
    request.session.clear()


@router.get("/auth/config")
def auth_config() -> AuthConfigOut:
    """Oturumsuz: giriş ve tanıtım sayfası yapılandırması."""
    settings = get_settings()
    return AuthConfigOut(
        demo_mode=settings.demo_mode,
        demo_accounts=settings.demo_mode or settings.env == "development",
        public_site=settings.public_site,
        repo_url=settings.repo_url.strip(),
        data_controller_name=settings.data_controller_name.strip(),
        contact_email=settings.contact_email.strip(),
    )


@router.get("/auth/me")
def me(user: CurrentUser) -> UserOut:
    return _user_out(user)


# ---------- Görünürlük ----------


def _route_on_current(*conditions: ColumnElement[bool]) -> ColumnElement[bool]:
    return exists(
        select(Route.id).where(Route.decision_id == Email.current_decision_id, *conditions)
    )


def _visible(user: User) -> list[ColumnElement[bool]]:
    """Departman kullanıcısı yalnızca kendi departmanına yönlenmiş, incelemede olmayanları görür."""
    if user.role is UserRole.ADMIN:
        return []
    return [
        Email.status != EmailStatus.NEEDS_REVIEW,
        _route_on_current(Route.department.in_(user.departments)),
    ]


def _get_visible_email(db: Db, email_id: UUID, user: User) -> Email:
    email = db.scalars(select(Email).where(Email.id == email_id, *_visible(user))).first()
    if email is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "E-posta bulunamadı.")
    return email


# ---------- Departmanlar ve sayaçlar ----------


@router.get("/counts")
def counts(user: CurrentUser, db: Db, registry: Registry) -> CountsOut:
    visible = _visible(user)
    total = db.scalar(select(func.count()).select_from(Email).where(*visible)) or 0
    review = 0
    if user.role is UserRole.ADMIN:
        review = (
            db.scalar(
                select(func.count())
                .select_from(Email)
                .where(Email.status == EmailStatus.NEEDS_REVIEW)
            )
            or 0
        )
    open_by_department = dict(
        db.execute(
            select(Route.department, func.count())
            .join(Email, Email.current_decision_id == Route.decision_id)
            .where(Route.status == RouteStatus.OPEN, Email.status != EmailStatus.NEEDS_REVIEW)
            .group_by(Route.department)
        ).all()
    )
    departments = [
        DepartmentOut(
            key=d.key,
            name=d.name,
            description=d.description,
            color=d.color,
            intents=[
                IntentOut(key=i.key, label=i.label or i.key, description=i.description)
                for i in d.intents
            ],
            open_count=open_by_department.get(d.key, 0),
        )
        for d in registry
        if user.can_see(d.key)
    ]
    awaiting = (
        db.scalar(
            select(func.count())
            .select_from(Email)
            .where(*visible, Email.status == EmailStatus.AWAITING_APPROVAL)
        )
        or 0
    )
    return CountsOut(
        all=total, needs_review=review, awaiting_approval=awaiting, departments=departments
    )


# ---------- E-postalar ----------


def _route_out(route: Route, registry: DepartmentRegistry) -> RouteOut:
    dept = registry.get(route.department, include_archived=True)
    return RouteOut(
        id=route.id,
        department=route.department,
        department_name=registry.department_name(route.department),
        department_archived=bool(dept is not None and dept.archived),
        intent=route.intent,
        intent_label=(
            registry.intent_label(route.department, route.intent)
            if route.intent is not None
            else None
        ),
        priority=route.priority,
        confidence=route.confidence,
        suggested_action=route.suggested_action,
        origin=route.origin,
        status=route.status,
        done_by=route.done_by,
        done_at=route.done_at,
    )


def _decision_out(decision: Decision, registry: DepartmentRegistry) -> DecisionOut:
    return DecisionOut(
        id=decision.id,
        created_at=decision.created_at,
        model=decision.model,
        prompt_version=decision.prompt_version,
        reasoning=decision.reasoning,
        needs_review=decision.needs_review,
        review_reason=decision.review_reason,
        routes=[_route_out(r, registry) for r in decision.routes],
    )


@router.get("/emails")
def list_emails(
    user: CurrentUser,
    db: Db,
    registry: Registry,
    view: Literal["all", "review", "approval", "department"] = "all",
    department: str | None = None,
    route_status: Literal["open", "done", "any"] = "open",
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> EmailListOut:
    conditions = _visible(user)
    if view == "review":
        if user.role is not UserRole.ADMIN:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "İnceleme kuyruğu yöneticiler içindir.")
        conditions.append(Email.status == EmailStatus.NEEDS_REVIEW)
    elif view == "approval":
        conditions.append(Email.status == EmailStatus.AWAITING_APPROVAL)
    elif view == "department":
        if not department or not user.can_see(department):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Departman bulunamadı.")
        route_conditions = [Route.department == department]
        if route_status != "any":
            route_conditions.append(Route.status == RouteStatus(route_status))
        conditions += [
            Email.status != EmailStatus.NEEDS_REVIEW,
            _route_on_current(and_(*route_conditions)),
        ]
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(
                Email.subject.ilike(pattern),
                Email.from_addr.ilike(pattern),
                Email.body_text.ilike(pattern),
            )
        )

    total = db.scalar(select(func.count()).select_from(Email).where(*conditions)) or 0
    emails = db.scalars(
        select(Email)
        .where(*conditions)
        .options(
            selectinload(Email.current_decision).selectinload(Decision.routes),
            selectinload(Email.attachments),
        )
        .order_by(Email.received_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        EmailListItem(
            id=e.id,
            from_addr=e.from_addr,
            subject=e.subject,
            snippet=" ".join(e.body_text.split())[:SNIPPET_CHARS],
            received_at=e.received_at,
            status=e.status,
            attachment_count=len(e.attachments),
            routes=[
                _route_out(r, registry)
                for r in (e.current_decision.routes if e.current_decision else [])
            ],
        )
        for e in emails
    ]
    return EmailListOut(items=items, total=total)


def _outbound_out(row: OutboundEmail) -> OutboundEmailOut:
    return OutboundEmailOut(
        id=row.id,
        status=row.status,
        mode=row.mode,
        to_addrs=list(row.to_addrs),
        actual_recipients=list(row.actual_recipients),
        subject=row.subject,
        body=row.body,
        attempts=row.attempts,
        last_error=row.last_error,
        created_at=row.created_at,
        sent_at=row.sent_at,
    )


def _proposal_out(
    db: Db,
    proposal: Proposal,
    registry: DepartmentRegistry,
    outbound: OutboundEmail | None = None,
) -> ProposalOut:
    department = registry.get(proposal.department, include_archived=True)
    ptype = department.proposal_type(proposal.type) if department else None
    return ProposalOut(
        id=proposal.id,
        department=proposal.department,
        type=proposal.type,
        type_label=ptype.label if ptype else proposal.type,
        summary=proposal.summary,
        payload=proposal.payload,
        original_payload=proposal.original_payload,
        version=proposal.version,
        edited_by=proposal.edited_by,
        edited_at=proposal.edited_at,
        status=proposal.status,
        requires_approval=proposal.requires_approval,
        created_at=proposal.created_at,
        decided_by=proposal.decided_by,
        decided_at=proposal.decided_at,
        reason=proposal.reason,
        executed_at=proposal.executed_at,
        attempts=proposal.attempts,
        result=proposal.result,
        error=proposal.error,
        current=is_current(db, proposal),
        outbound=_outbound_out(outbound) if outbound is not None else None,
    )


@router.get("/emails/{email_id}")
def email_detail(email_id: UUID, user: CurrentUser, db: Db, registry: Registry) -> EmailDetail:
    email = _get_visible_email(db, email_id, user)
    runs = db.scalars(
        select(AgentRun).where(AgentRun.email_id == email.id).order_by(AgentRun.started_at)
    ).all()
    proposals = db.scalars(
        select(Proposal)
        .where(Proposal.email_id == email.id)
        .order_by(Proposal.created_at, Proposal.id)
    ).all()
    outbounds = {
        o.proposal_id: o
        for o in db.scalars(select(OutboundEmail).where(OutboundEmail.email_id == email.id)).all()
    }
    events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.entity_type == "email", AuditEvent.entity_id == str(email.id))
        .order_by(AuditEvent.at, AuditEvent.id)
    ).all()
    current = email.current_decision
    return EmailDetail(
        id=email.id,
        message_id=email.message_id,
        source=email.source,
        from_addr=email.from_addr,
        to_addrs=email.to_addrs,
        cc_addrs=email.cc_addrs,
        subject=email.subject,
        body_text=email.body_text,
        parse_problem=email.parse_problem,
        received_at=email.received_at,
        status=email.status,
        attachments=[
            AttachmentOut(
                id=a.id,
                filename=a.filename,
                mime=a.mime,
                size=a.size,
                parse_status=a.parse_status,
                parse_error=a.parse_error,
                text_preview=a.extracted_text[:TEXT_PREVIEW_CHARS] if a.extracted_text else None,
                text_truncated=bool(
                    a.extracted_text and len(a.extracted_text) > TEXT_PREVIEW_CHARS
                ),
            )
            for a in email.attachments
        ],
        current_decision=_decision_out(current, registry) if current else None,
        previous_decisions=[
            _decision_out(d, registry)
            for d in reversed(email.decisions)
            if current is None or d.id != current.id
        ],
        agent_runs=[
            AgentRunOut.model_validate(r, from_attributes=True)
            for r in runs
            if user.can_see(r.department)
        ],
        proposals=[
            _proposal_out(db, p, registry, outbounds.get(p.id))
            for p in proposals
            if user.can_see(p.department)
        ],
        events=[EventOut(at=e.at, actor=e.actor, action=e.action, data=e.data) for e in events],
    )


@router.get("/emails/{email_id}/attachments/{attachment_id}")
def download_attachment(
    email_id: UUID, attachment_id: UUID, user: CurrentUser, db: Db, storage: Storage
) -> Response:
    email = _get_visible_email(db, email_id, user)
    attachment = next((a for a in email.attachments if a.id == attachment_id), None)
    if attachment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ek bulunamadı.")
    return _file_response(attachment, storage.get(attachment.storage_key))


def _file_response(attachment: Attachment, data: bytes) -> Response:
    from urllib.parse import quote

    return Response(
        content=data,
        media_type=attachment.mime or "application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(attachment.filename)}",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/emails/{email_id}/correction")
def correct(
    email_id: UUID, body: CorrectionIn, user: CurrentUser, db: Db, registry: Registry
) -> EmailDetail:
    email = _get_visible_email(db, email_id, user)
    try:
        correct_routes(
            db,
            email,
            [
                RouteInput(r.department, r.intent, r.priority, r.suggested_action)
                for r in body.routes
            ],
            reason=body.reason,
            user=user,
            registry=registry,
        )
    except WorkflowError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.flush()
    db.expire(email)
    return email_detail(email_id, user, db, registry)


@router.post("/emails/{email_id}/dismiss")
def dismiss_email(
    email_id: UUID, body: ReasonIn, user: AdminUser, db: Db, registry: Registry
) -> EmailDetail:
    email = _get_visible_email(db, email_id, user)
    try:
        dismiss(db, email, reason=body.reason, user=user)
    except WorkflowError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.flush()
    return email_detail(email_id, user, db, registry)


@router.post("/routes/{route_id}/done")
def route_done(
    route_id: UUID, body: ReasonIn, user: CurrentUser, db: Db, registry: Registry
) -> EmailDetail:
    route = db.get(Route, route_id)
    if route is None or not user.can_see(route.department):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rota bulunamadı.")
    try:
        mark_route_done(db, route, user=user, note=body.reason)
    except WorkflowError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    db.flush()
    return email_detail(route.decision.email_id, user, db, registry)


# ---------- Öneriler (ADR-014) ----------


def _get_proposal(db: Db, proposal_id: UUID, user: User) -> Proposal:
    proposal = db.get(Proposal, proposal_id)
    if proposal is None or not user.can_see(proposal.department):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Öneri bulunamadı.")
    return proposal


def _after(db: Db, email_id: UUID, user: User, registry: DepartmentRegistry) -> EmailDetail:
    db.flush()
    db.expire_all()
    return email_detail(email_id, user, db, registry)


@router.patch("/proposals/{proposal_id}")
def edit_proposal(
    proposal_id: UUID, body: ProposalEditIn, user: CurrentUser, db: Db, registry: Registry
) -> EmailDetail:
    proposal = _get_proposal(db, proposal_id, user)
    try:
        edit(
            db,
            proposal,
            payload=body.payload,
            user=user,
            registry=registry,
            expected_version=body.expected_version,
        )
    except ProposalConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ProposalValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, exc.errors) from exc
    except ProposalError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return _after(db, proposal.email_id, user, registry)


@router.post("/proposals/{proposal_id}/approve")
def approve_proposal(
    proposal_id: UUID,
    user: CurrentUser,
    db: Db,
    registry: Registry,
    body: ProposalApproveIn | None = None,
) -> EmailDetail:
    proposal = _get_proposal(db, proposal_id, user)
    try:
        approve(
            db,
            proposal,
            user=user,
            registry=registry,
            expected_version=body.expected_version if body else None,
        )
    except ProposalConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ProposalError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return _after(db, proposal.email_id, user, registry)


@router.post("/proposals/{proposal_id}/reject")
def reject_proposal(
    proposal_id: UUID, body: ReasonIn, user: CurrentUser, db: Db, registry: Registry
) -> EmailDetail:
    proposal = _get_proposal(db, proposal_id, user)
    try:
        reject(db, proposal, user=user, reason=body.reason)
    except ProposalError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return _after(db, proposal.email_id, user, registry)


@router.post("/proposals/{proposal_id}/retry")
def retry_proposal(proposal_id: UUID, user: CurrentUser, db: Db, registry: Registry) -> EmailDetail:
    proposal = _get_proposal(db, proposal_id, user)
    try:
        retry(db, proposal, user=user, registry=registry)
    except ProposalError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return _after(db, proposal.email_id, user, registry)


@router.post("/outbound/{outbound_id}/retry")
def retry_outbound_email(
    outbound_id: UUID, user: CurrentUser, db: Db, registry: Registry
) -> EmailDetail:
    outbound = db.get(OutboundEmail, outbound_id)
    if outbound is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Giden e-posta bulunamadı.")
    proposal = db.get(Proposal, outbound.proposal_id)
    if proposal is None or not user.can_see(proposal.department):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Giden e-posta bulunamadı.")
    try:
        retry_outbound(db, outbound, user=user)
    except OutboundError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return _after(db, outbound.email_id, user, registry)


# ---------- Denetim kaydı ----------


def _email_uuid(event: AuditEvent) -> UUID | None:
    if event.entity_type != "email":
        return None
    try:
        return UUID(event.entity_id)
    except ValueError:
        return None


@router.get("/audit")
def audit_log(
    user: AdminUser,
    db: Db,
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AuditOut:
    """Tüm sistemin denetim kaydı, en yeni üstte (yalnızca yönetici)."""
    conditions = []
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(or_(AuditEvent.actor.ilike(pattern), AuditEvent.action.ilike(pattern)))
    total = db.scalar(select(func.count()).select_from(AuditEvent).where(*conditions)) or 0
    events = db.scalars(
        select(AuditEvent)
        .where(*conditions)
        .order_by(AuditEvent.at.desc(), AuditEvent.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    email_ids = [i for i in (_email_uuid(e) for e in events) if i is not None]
    subjects = dict(
        db.execute(select(Email.id, Email.subject).where(Email.id.in_(email_ids))).all()
    )
    return AuditOut(
        items=[
            AuditItem(
                id=e.id,
                at=e.at,
                actor=e.actor,
                action=e.action,
                entity_type=e.entity_type,
                entity_id=e.entity_id,
                email_subject=subjects.get(_email_uuid(e)),  # type: ignore[arg-type]
                data=e.data,
            )
            for e in events
        ],
        total=total,
    )


# ---------- Canlı demo (ADR-022) ----------


@router.post("/demo/reset")
def reset_demo(user: CurrentUser, db: Db, storage: Storage) -> DemoResetOut:
    """Demo verisini anlık görüntüye döndürür. Yalnızca demo modunda ve yöneticiye açık."""
    settings = get_settings()
    if not settings.demo_mode:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bulunamadı.")
    if user.role is not UserRole.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bu işlem için yönetici yetkisi gerekiyor.")
    try:
        snapshot = demo.load_snapshot(Path(settings.demo_snapshot))
        report = demo.reset(
            db,
            snapshot=snapshot,
            storage=storage,
            seed_dir=Path(settings.seed_dir),
            demo_password=settings.demo_password,
            actor=f"user:{user.email}",
        )
    except demo.ResetInProgress as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except demo.DemoError as exc:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, str(exc)) from exc
    from flowpilot.bootstrap import invalidate_registry_cache

    invalidate_registry_cache()
    return DemoResetOut(emails=report.emails, proposals=report.proposals)
