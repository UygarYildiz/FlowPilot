"""Pilot başvuru API uçları: herkese açık başvuru (yalnızca public_site) ve yönetici yönetimi."""

import threading
import time
from collections import deque
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, status

from flowpilot.api.deps import AdminUser, Db
from flowpilot.api.schemas import (
    PilotApplicationCreateIn,
    PilotApplicationListOut,
    PilotApplicationOut,
    PilotApplicationStatusIn,
    PilotApplicationSubmitOut,
)
from flowpilot.config import get_settings
from flowpilot.core.models import PilotApplication, PilotApplicationStatus
from flowpilot.core.pilot_applications import (
    PilotApplicationDuplicateError,
    PilotApplicationNotFoundError,
    PilotApplicationValidationError,
    create_application,
    delete_application,
    list_applications,
    update_application_status,
)

RATE_LIMIT_MAX_REQUESTS = 5
RATE_LIMIT_WINDOW_SECONDS = 3600.0


class InMemoryRateLimiter:
    """Bellek içi kayan pencere oran sınırlayıcı; istemci IP'si yalnızca bellekte tutulur."""

    def __init__(self, max_requests: int, window_seconds: float) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, *, now: float | None = None) -> bool:
        ts = time.monotonic() if now is None else now
        cutoff = ts - self._window_seconds
        with self._lock:
            bucket = self._hits.get(key)
            if bucket is None:
                bucket = deque()
                self._hits[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self._max_requests:
                return False
            bucket.append(ts)
            # Eski boş anahtarları temizle (bellek büyümesin).
            if len(self._hits) > 2048:
                stale = [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]
                for k in stale:
                    del self._hits[k]
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_rate_limiter = InMemoryRateLimiter(RATE_LIMIT_MAX_REQUESTS, RATE_LIMIT_WINDOW_SECONDS)


def reset_rate_limiter() -> None:
    _rate_limiter.reset()


def _client_key(request: Request) -> str:
    # Sahte X-Forwarded-For başlığıyla sınırı aşmayı önlemek için başlık okunmaz;
    # ters vekilde gerçek IP uvicorn `--proxy-headers` ile `request.client.host`'a yansır.
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _to_out(item: PilotApplication) -> PilotApplicationOut:
    return PilotApplicationOut(
        id=item.id,
        full_name=item.full_name,
        work_email=item.work_email,
        company=item.company,
        role=item.role,
        company_size=item.company_size,
        note=item.note,
        consent_text_version=item.consent_text_version,
        status=item.status,
        created_at=item.created_at,
    )


pilot_applications_router = APIRouter(prefix="/pilot-applications", tags=["pilot-applications"])


@pilot_applications_router.post("", response_model=PilotApplicationSubmitOut)
def submit_pilot_application(
    body: PilotApplicationCreateIn,
    request: Request,
    db: Db,
) -> PilotApplicationSubmitOut:
    if not get_settings().public_site:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")

    # Gizli bal küpü: bot doldurduysa kaydetmeden sessizce 200 dön.
    if body.website and body.website.strip():
        return PilotApplicationSubmitOut(accepted=True)

    if not _rate_limiter.allow(_client_key(request)):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Çok fazla başvuru denemesi yapıldı. Lütfen daha sonra tekrar deneyin.",
        )

    try:
        create_application(
            db,
            full_name=body.full_name,
            work_email=body.work_email,
            company=body.company,
            role=body.role,
            company_size=body.company_size,
            note=body.note,
            consent_accepted=body.consent_accepted,
        )
    except PilotApplicationValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except PilotApplicationDuplicateError:
        # E-posta adresinin daha önce başvurup başvurmadığını sızdırmamak için sessizce 200 dön.
        return PilotApplicationSubmitOut(accepted=True)

    db.commit()
    return PilotApplicationSubmitOut(accepted=True)


@pilot_applications_router.get("", response_model=PilotApplicationListOut)
def get_pilot_applications(
    _admin: AdminUser,
    db: Db,
    status_filter: Annotated[PilotApplicationStatus | None, Query(alias="status")] = None,
) -> PilotApplicationListOut:
    items = list_applications(db, status_filter=status_filter)
    return PilotApplicationListOut(items=[_to_out(i) for i in items], total=len(items))


@pilot_applications_router.patch("/{application_id}", response_model=PilotApplicationOut)
def patch_pilot_application(
    application_id: UUID,
    body: PilotApplicationStatusIn,
    admin: AdminUser,
    db: Db,
) -> PilotApplicationOut:
    try:
        updated = update_application_status(
            db, application_id, body.status, actor=f"user:{admin.email}"
        )
    except PilotApplicationNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    db.commit()
    return _to_out(updated)


@pilot_applications_router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_pilot_application(
    application_id: UUID,
    admin: AdminUser,
    db: Db,
) -> None:
    try:
        delete_application(db, application_id, actor=f"user:{admin.email}")
    except PilotApplicationNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    db.commit()
