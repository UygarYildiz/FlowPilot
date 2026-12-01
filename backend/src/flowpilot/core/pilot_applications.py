"""Pilot programı başvuruları: doğrulama, veri en aza indirme ve KVKK silme hakkı."""

import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from flowpilot.core import audit
from flowpilot.core.models import PilotApplication, PilotApplicationStatus

CONSENT_TEXT_VERSION = "kvkk-v1"
COMPANY_SIZES: tuple[str, ...] = ("1-10", "11-50", "51-250", "250+")
MAX_FULL_NAME = 120
MAX_EMAIL = 255
MAX_COMPANY = 120
MAX_ROLE = 120
MAX_NOTE = 1000
DUPLICATE_WINDOW_HOURS = 24

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class PilotApplicationError(Exception):
    pass


class PilotApplicationValidationError(PilotApplicationError):
    pass


class PilotApplicationDuplicateError(PilotApplicationError):
    pass


class PilotApplicationNotFoundError(PilotApplicationError):
    pass


def _clean_required(value: str, label: str, max_len: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise PilotApplicationValidationError(f"{label} alanı zorunludur.")
    if len(cleaned) > max_len:
        raise PilotApplicationValidationError(f"{label} en fazla {max_len} karakter olabilir.")
    return cleaned


def _clean_optional(value: str | None, label: str, max_len: int) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise PilotApplicationValidationError(f"{label} en fazla {max_len} karakter olabilir.")
    return cleaned


def create_application(
    session: Session,
    *,
    full_name: str,
    work_email: str,
    company: str,
    role: str | None,
    company_size: str,
    note: str | None,
    consent_accepted: bool,
    now: datetime | None = None,
) -> PilotApplication:
    if not consent_accepted:
        raise PilotApplicationValidationError(
            "Başvuru gönderebilmek için aydınlatma metnini onaylamanız gerekir."
        )

    cleaned_name = _clean_required(full_name, "Ad soyad", MAX_FULL_NAME)
    cleaned_email = _clean_required(work_email, "İş e-postası", MAX_EMAIL).lower()
    if not _EMAIL_RE.match(cleaned_email):
        raise PilotApplicationValidationError("Geçerli bir iş e-posta adresi girin.")
    cleaned_company = _clean_required(company, "Şirket", MAX_COMPANY)
    cleaned_role = _clean_optional(role, "Görev", MAX_ROLE)
    cleaned_size = company_size.strip()
    if cleaned_size not in COMPANY_SIZES:
        raise PilotApplicationValidationError("Geçerli bir şirket büyüklüğü seçin.")
    cleaned_note = _clean_optional(note, "Kısa not", MAX_NOTE)

    current_time = now or datetime.now(UTC)
    cutoff = current_time - timedelta(hours=DUPLICATE_WINDOW_HOURS)
    existing = session.scalar(
        select(PilotApplication.id)
        .where(
            PilotApplication.work_email == cleaned_email,
            PilotApplication.created_at >= cutoff,
        )
        .limit(1)
    )
    if existing is not None:
        raise PilotApplicationDuplicateError(
            "Bu e-posta adresiyle son 24 saat içinde zaten bir başvuru alındı."
        )

    application = PilotApplication(
        full_name=cleaned_name,
        work_email=cleaned_email,
        company=cleaned_company,
        role=cleaned_role,
        company_size=cleaned_size,
        note=cleaned_note,
        consent_text_version=CONSENT_TEXT_VERSION,
        status=PilotApplicationStatus.NEW,
        created_at=current_time,
    )
    session.add(application)
    session.flush()
    # Denetim kaydına kişisel veri yazılmaz: yalnızca başvuru kimliği ve durum.
    audit.record(
        session,
        actor="public",
        action="pilot_application.created",
        entity_type="pilot_application",
        entity_id=application.id,
        data={"pilot_application_id": str(application.id), "status": application.status.value},
    )
    return application


def list_applications(
    session: Session,
    *,
    status_filter: PilotApplicationStatus | None = None,
) -> list[PilotApplication]:
    stmt = select(PilotApplication).order_by(PilotApplication.created_at.desc())
    if status_filter is not None:
        stmt = stmt.where(PilotApplication.status == status_filter)
    return list(session.scalars(stmt).all())


def update_application_status(
    session: Session,
    application_id: UUID,
    new_status: PilotApplicationStatus,
    *,
    actor: str,
) -> PilotApplication:
    application = session.get(PilotApplication, application_id)
    if application is None:
        raise PilotApplicationNotFoundError("Başvuru bulunamadı.")
    old_status = application.status
    application.status = new_status
    session.flush()
    audit.record(
        session,
        actor=actor,
        action="pilot_application.status_changed",
        entity_type="pilot_application",
        entity_id=application.id,
        data={
            "pilot_application_id": str(application.id),
            "old_status": old_status.value,
            "new_status": new_status.value,
        },
    )
    return application


def delete_application(
    session: Session,
    application_id: UUID,
    *,
    actor: str,
) -> None:
    application = session.get(PilotApplication, application_id)
    if application is None:
        raise PilotApplicationNotFoundError("Başvuru bulunamadı.")
    session.delete(application)
    session.flush()
    audit.record(
        session,
        actor=actor,
        action="pilot_application.deleted",
        entity_type="pilot_application",
        entity_id=application_id,
        data={"pilot_application_id": str(application_id)},
    )
