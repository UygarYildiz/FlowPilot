"""Satın Alma salt-okunur kayıt API'si (departman eklentisi; ADR-004, ADR-027).

Çekirdek Satın Alma'yı bilmez; bu yönlendirici `DepartmentPlugin.router_factory` üzerinden
bileşim kökünde (`bootstrap.py` → `main.py`) uygulamaya bağlanır. `flowpilot.api` doğrudan
import edilmez; oturum ve veritabanı bağımlılıkları `PluginApiDeps` ile enjekte edilir.
"""

import csv
import io
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from flowpilot.core.models import Email, OutboundEmail, Proposal, User, UserRole
from flowpilot.core.registry import PluginApiDeps
from flowpilot.departments.procurement.models import (
    PurchaseDraft,
    PurchaseRequest,
    Quote,
    ReplyDraft,
    Supplier,
    SupplierPrice,
)

CSV_MAX_ROWS = 5000


class QuoteLineOut(BaseModel):
    id: UUID
    position: int
    product_code: str | None
    description: str
    quantity: Decimal | None
    unit: str | None
    unit_price: Decimal | None
    line_total: Decimal | None
    lead_time_days: int | None


class QuoteRecordOut(BaseModel):
    id: UUID
    supplier_name: str
    quote_no: str | None
    request_no: str | None
    currency: str | None
    valid_until: date | None
    subtotal: Decimal | None
    vat: Decimal | None
    total: Decimal | None
    source_filename: str | None
    issues: list[dict[str, Any]]
    lines: list[QuoteLineOut]
    source_email_id: UUID | None
    source_email_subject: str | None
    source_email_from: str | None
    approved_by: str | None
    approved_at: datetime | None
    created_at: datetime


class PurchaseDraftRecordOut(BaseModel):
    id: UUID
    request_no: str
    currency: str
    total: Decimal
    selected_suppliers: list[str]
    lines: list[dict[str, Any]]
    reasoning: str
    source_email_id: UUID | None
    source_email_subject: str | None
    source_email_from: str | None
    approved_by: str | None
    approved_at: datetime | None
    created_at: datetime


class PurchaseRequestRecordOut(BaseModel):
    id: UUID
    request_no: str
    requester: str | None
    department: str | None
    cost_center: str | None
    needed_by: date | None
    reason: str
    items: list[dict[str, Any]]
    issues: list[dict[str, Any]]
    source_email_id: UUID | None
    source_email_subject: str | None
    source_email_from: str | None
    approved_by: str | None
    approved_at: datetime | None
    created_at: datetime


class SupplierPriceRecordOut(BaseModel):
    id: UUID
    supplier_name: str
    product_code: str
    description: str
    unit: str | None
    price: Decimal
    currency: str
    valid_from: date | None
    source_email_id: UUID | None
    source_email_subject: str | None
    source_email_from: str | None
    approved_by: str | None
    approved_at: datetime | None
    created_at: datetime


class ReplyOutboundOut(BaseModel):
    id: UUID
    status: str
    mode: str
    actual_recipients: list[str]
    attempts: int
    last_error: str | None
    sent_at: datetime | None


class ReplyRecordOut(BaseModel):
    id: UUID
    kind: str
    to_addr: str
    subject: str
    body: str
    priority: str
    source_email_id: UUID | None
    source_email_subject: str | None
    source_email_from: str | None
    approved_by: str | None
    approved_at: datetime | None
    created_at: datetime
    outbound: ReplyOutboundOut | None


class PagedRecords(BaseModel):
    items: list[Any]
    total: int
    limit: int
    offset: int


def _safe_csv_cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    if text and text[0] in ("=", "@", "\t"):
        return "'" + text
    if text and text[0] in ("+", "-") and not text[1:].replace(".", "", 1).isdigit():
        return "'" + text
    return text


def _csv_response(filename: str, headers: list[str], rows: list[list[object]]) -> Response:
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM: Excel'de Türkçe karakterlerin düzgün açılması için
    writer = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_safe_csv_cell(cell) for cell in row])
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _format_approver(actor: str | None) -> str | None:
    if not actor:
        return None
    return actor.removeprefix("user:")


def _extract_selected_suppliers(lines: list[dict[str, Any]]) -> list[str]:
    seen: list[str] = []
    for line in lines:
        chosen = line.get("chosen")
        raw = chosen.get("supplier") if isinstance(chosen, dict) else line.get("supplier")
        sup = str(raw or "").strip()
        if sup and sup not in seen:
            seen.append(sup)
    return seen


def _load_email_map(session: Session, email_ids: set[UUID]) -> dict[UUID, Email]:
    if not email_ids:
        return {}
    rows = session.scalars(select(Email).where(Email.id.in_(email_ids))).all()
    return {e.id: e for e in rows}


def _load_proposal_map(session: Session, keys: set[str]) -> dict[str, Proposal]:
    if not keys:
        return {}
    rows = session.scalars(select(Proposal).where(Proposal.idempotency_key.in_(keys))).all()
    return {p.idempotency_key: p for p in rows}


def build_router(deps: PluginApiDeps) -> APIRouter:
    """Satın Alma kayıt uçlarını oluşturan eklenti yönlendirici fabrikası."""

    def require_procurement(user: Annotated[User, Depends(deps.get_current_user)]) -> User:
        if user.role is not UserRole.ADMIN and not user.can_see("procurement"):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Bu kayıtları yalnızca yöneticiler ve Satın Alma kullanıcıları görebilir.",
            )
        return user

    router = APIRouter(
        prefix="/api/procurement",
        tags=["procurement"],
        dependencies=[Depends(require_procurement)],
    )

    @router.get("/quotes", response_model=None)
    def list_quotes(
        db: Annotated[Session, Depends(deps.get_db)],
        q: str = Query(default="", max_length=200),
        limit: int = Query(default=25, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        format: Literal["json", "csv"] = Query(default="json"),
    ) -> PagedRecords | Response:
        stmt = select(Quote).join(Supplier, Supplier.id == Quote.supplier_id)
        term = q.strip()
        if term:
            like = f"%{term}%"
            stmt = stmt.where(
                or_(
                    Supplier.name.ilike(like),
                    Quote.quote_no.ilike(like),
                    Quote.request_no.ilike(like),
                    Quote.source_filename.ilike(like),
                )
            )
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        query_stmt = (
            stmt.options(selectinload(Quote.supplier), selectinload(Quote.lines))
            .order_by(Quote.created_at.desc(), Quote.id.desc())
            .limit(CSV_MAX_ROWS if format == "csv" else limit)
            .offset(0 if format == "csv" else offset)
        )
        rows = db.scalars(query_stmt).all()
        emails = _load_email_map(db, {r.source_email_id for r in rows if r.source_email_id})
        proposals = _load_proposal_map(db, {r.idempotency_key for r in rows})

        items: list[QuoteRecordOut] = []
        for r in rows:
            em = emails.get(r.source_email_id) if r.source_email_id else None
            prop = proposals.get(r.idempotency_key)
            items.append(
                QuoteRecordOut(
                    id=r.id,
                    supplier_name=r.supplier.name,
                    quote_no=r.quote_no,
                    request_no=r.request_no,
                    currency=r.currency,
                    valid_until=r.valid_until,
                    subtotal=r.subtotal,
                    vat=r.vat,
                    total=r.total,
                    source_filename=r.source_filename,
                    issues=list(r.issues or []),
                    lines=[
                        QuoteLineOut(
                            id=ln.id,
                            position=ln.position,
                            product_code=ln.product_code,
                            description=ln.description,
                            quantity=ln.quantity,
                            unit=ln.unit,
                            unit_price=ln.unit_price,
                            line_total=ln.line_total,
                            lead_time_days=ln.lead_time_days,
                        )
                        for ln in r.lines
                    ],
                    source_email_id=r.source_email_id,
                    source_email_subject=em.subject if em else None,
                    source_email_from=em.from_addr if em else None,
                    approved_by=_format_approver(prop.decided_by) if prop else None,
                    approved_at=prop.executed_at or prop.decided_at if prop else None,
                    created_at=r.created_at,
                )
            )

        if format == "csv":
            return _csv_response(
                "satinalma-teklifler.csv",
                [
                    "Tedarikçi",
                    "Teklif No",
                    "Talep No",
                    "Para Birimi",
                    "Ara Toplam",
                    "KDV",
                    "Genel Toplam",
                    "Geçerlilik",
                    "Satır Sayısı",
                    "Kaynak E-posta",
                    "Onaylayan",
                    "Kayıt Tarihi",
                ],
                [
                    [
                        it.supplier_name,
                        it.quote_no,
                        it.request_no,
                        it.currency,
                        it.subtotal,
                        it.vat,
                        it.total,
                        it.valid_until,
                        len(it.lines),
                        it.source_email_subject,
                        it.approved_by,
                        it.created_at,
                    ]
                    for it in items
                ],
            )
        return PagedRecords(items=items, total=total, limit=limit, offset=offset)

    @router.get("/purchase-drafts", response_model=None)
    def list_purchase_drafts(
        db: Annotated[Session, Depends(deps.get_db)],
        q: str = Query(default="", max_length=200),
        limit: int = Query(default=25, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        format: Literal["json", "csv"] = Query(default="json"),
    ) -> PagedRecords | Response:
        stmt = select(PurchaseDraft)
        term = q.strip()
        if term:
            like = f"%{term}%"
            stmt = stmt.where(
                or_(
                    PurchaseDraft.request_no.ilike(like),
                    PurchaseDraft.reasoning.ilike(like),
                    PurchaseDraft.currency.ilike(like),
                )
            )
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = db.scalars(
            stmt.order_by(PurchaseDraft.created_at.desc(), PurchaseDraft.id.desc())
            .limit(CSV_MAX_ROWS if format == "csv" else limit)
            .offset(0 if format == "csv" else offset)
        ).all()
        emails = _load_email_map(db, {r.source_email_id for r in rows if r.source_email_id})
        proposals = _load_proposal_map(db, {r.idempotency_key for r in rows})

        items: list[PurchaseDraftRecordOut] = []
        for r in rows:
            em = emails.get(r.source_email_id) if r.source_email_id else None
            prop = proposals.get(r.idempotency_key)
            lines = list(r.lines or [])
            items.append(
                PurchaseDraftRecordOut(
                    id=r.id,
                    request_no=r.request_no,
                    currency=r.currency,
                    total=r.total,
                    selected_suppliers=_extract_selected_suppliers(lines),
                    lines=lines,
                    reasoning=r.reasoning,
                    source_email_id=r.source_email_id,
                    source_email_subject=em.subject if em else None,
                    source_email_from=em.from_addr if em else None,
                    approved_by=_format_approver(prop.decided_by) if prop else None,
                    approved_at=prop.executed_at or prop.decided_at if prop else None,
                    created_at=r.created_at,
                )
            )

        if format == "csv":
            return _csv_response(
                "satinalma-taslaklar.csv",
                [
                    "Talep No",
                    "Seçilen Tedarikçiler",
                    "Kalem Sayısı",
                    "Toplam",
                    "Para Birimi",
                    "Gerekçe",
                    "Kaynak E-posta",
                    "Onaylayan",
                    "Kayıt Tarihi",
                ],
                [
                    [
                        it.request_no,
                        ", ".join(it.selected_suppliers),
                        len(it.lines),
                        it.total,
                        it.currency,
                        it.reasoning,
                        it.source_email_subject,
                        it.approved_by,
                        it.created_at,
                    ]
                    for it in items
                ],
            )
        return PagedRecords(items=items, total=total, limit=limit, offset=offset)

    @router.get("/purchase-requests", response_model=None)
    def list_purchase_requests(
        db: Annotated[Session, Depends(deps.get_db)],
        q: str = Query(default="", max_length=200),
        limit: int = Query(default=25, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        format: Literal["json", "csv"] = Query(default="json"),
    ) -> PagedRecords | Response:
        stmt = select(PurchaseRequest)
        term = q.strip()
        if term:
            like = f"%{term}%"
            stmt = stmt.where(
                or_(
                    PurchaseRequest.request_no.ilike(like),
                    PurchaseRequest.requester.ilike(like),
                    PurchaseRequest.department.ilike(like),
                    PurchaseRequest.cost_center.ilike(like),
                    PurchaseRequest.reason.ilike(like),
                )
            )
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = db.scalars(
            stmt.order_by(PurchaseRequest.created_at.desc(), PurchaseRequest.id.desc())
            .limit(CSV_MAX_ROWS if format == "csv" else limit)
            .offset(0 if format == "csv" else offset)
        ).all()
        emails = _load_email_map(db, {r.source_email_id for r in rows if r.source_email_id})
        proposals = _load_proposal_map(db, {r.idempotency_key for r in rows})

        items: list[PurchaseRequestRecordOut] = []
        for r in rows:
            em = emails.get(r.source_email_id) if r.source_email_id else None
            prop = proposals.get(r.idempotency_key)
            items.append(
                PurchaseRequestRecordOut(
                    id=r.id,
                    request_no=r.request_no,
                    requester=r.requester,
                    department=r.department,
                    cost_center=r.cost_center,
                    needed_by=r.needed_by,
                    reason=r.reason,
                    items=list(r.items or []),
                    issues=list(r.issues or []),
                    source_email_id=r.source_email_id,
                    source_email_subject=em.subject if em else None,
                    source_email_from=em.from_addr if em else None,
                    approved_by=_format_approver(prop.decided_by) if prop else None,
                    approved_at=prop.executed_at or prop.decided_at if prop else None,
                    created_at=r.created_at,
                )
            )

        if format == "csv":
            return _csv_response(
                "satinalma-talepler.csv",
                [
                    "Talep No",
                    "Talep Eden",
                    "Birim",
                    "Masraf Merkezi",
                    "İstenen Tarih",
                    "Kalem Sayısı",
                    "Gerekçe",
                    "Kaynak E-posta",
                    "Onaylayan",
                    "Kayıt Tarihi",
                ],
                [
                    [
                        it.request_no,
                        it.requester,
                        it.department,
                        it.cost_center,
                        it.needed_by,
                        len(it.items),
                        it.reason,
                        it.source_email_subject,
                        it.approved_by,
                        it.created_at,
                    ]
                    for it in items
                ],
            )
        return PagedRecords(items=items, total=total, limit=limit, offset=offset)

    @router.get("/supplier-prices", response_model=PagedRecords)
    def list_supplier_prices(
        db: Annotated[Session, Depends(deps.get_db)],
        q: str = Query(default="", max_length=200),
        limit: int = Query(default=25, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> PagedRecords:
        stmt = select(SupplierPrice).join(Supplier, Supplier.id == SupplierPrice.supplier_id)
        term = q.strip()
        if term:
            like = f"%{term}%"
            stmt = stmt.where(
                or_(
                    Supplier.name.ilike(like),
                    SupplierPrice.product_code.ilike(like),
                    SupplierPrice.description.ilike(like),
                )
            )
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = db.scalars(
            stmt.options(selectinload(SupplierPrice.supplier))
            .order_by(SupplierPrice.created_at.desc(), SupplierPrice.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        emails = _load_email_map(db, {r.source_email_id for r in rows if r.source_email_id})
        proposals = _load_proposal_map(db, {r.idempotency_key for r in rows})

        items: list[SupplierPriceRecordOut] = []
        for r in rows:
            em = emails.get(r.source_email_id) if r.source_email_id else None
            prop = proposals.get(r.idempotency_key)
            items.append(
                SupplierPriceRecordOut(
                    id=r.id,
                    supplier_name=r.supplier.name,
                    product_code=r.product_code,
                    description=r.description,
                    unit=r.unit,
                    price=r.price,
                    currency=r.currency,
                    valid_from=r.valid_from,
                    source_email_id=r.source_email_id,
                    source_email_subject=em.subject if em else None,
                    source_email_from=em.from_addr if em else None,
                    approved_by=_format_approver(prop.decided_by) if prop else None,
                    approved_at=prop.executed_at or prop.decided_at if prop else None,
                    created_at=r.created_at,
                )
            )
        return PagedRecords(items=items, total=total, limit=limit, offset=offset)

    @router.get("/replies", response_model=PagedRecords)
    def list_replies(
        db: Annotated[Session, Depends(deps.get_db)],
        q: str = Query(default="", max_length=200),
        limit: int = Query(default=25, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> PagedRecords:
        stmt = select(ReplyDraft)
        term = q.strip()
        if term:
            like = f"%{term}%"
            stmt = stmt.where(
                or_(
                    ReplyDraft.to_addr.ilike(like),
                    ReplyDraft.subject.ilike(like),
                    ReplyDraft.body.ilike(like),
                    ReplyDraft.kind.ilike(like),
                )
            )
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = db.scalars(
            stmt.order_by(ReplyDraft.created_at.desc(), ReplyDraft.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        emails = _load_email_map(db, {r.source_email_id for r in rows if r.source_email_id})
        proposals = _load_proposal_map(db, {r.idempotency_key for r in rows})
        proposal_ids = {p.id for p in proposals.values()}
        outbound_by_proposal: dict[UUID, OutboundEmail] = {}
        if proposal_ids:
            out_rows = db.scalars(
                select(OutboundEmail).where(OutboundEmail.proposal_id.in_(proposal_ids))
            ).all()
            outbound_by_proposal = {o.proposal_id: o for o in out_rows}

        items: list[ReplyRecordOut] = []
        for r in rows:
            em = emails.get(r.source_email_id) if r.source_email_id else None
            prop = proposals.get(r.idempotency_key)
            ob = outbound_by_proposal.get(prop.id) if prop else None
            items.append(
                ReplyRecordOut(
                    id=r.id,
                    kind=r.kind,
                    to_addr=r.to_addr,
                    subject=r.subject,
                    body=r.body,
                    priority=r.priority,
                    source_email_id=r.source_email_id,
                    source_email_subject=em.subject if em else None,
                    source_email_from=em.from_addr if em else None,
                    approved_by=_format_approver(prop.decided_by) if prop else None,
                    approved_at=prop.executed_at or prop.decided_at if prop else None,
                    created_at=r.created_at,
                    outbound=(
                        ReplyOutboundOut(
                            id=ob.id,
                            status=ob.status.value,
                            mode=ob.mode,
                            actual_recipients=list(ob.actual_recipients),
                            attempts=ob.attempts,
                            last_error=ob.last_error,
                            sent_at=ob.sent_at,
                        )
                        if ob is not None
                        else None
                    ),
                )
            )
        return PagedRecords(items=items, total=total, limit=limit, offset=offset)

    return router
