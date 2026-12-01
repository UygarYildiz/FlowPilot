"""Şirket profili ve departman/konu türü düzenleme API uçları (ADR-025).

Yalnızca yöneticiye açıktır (`AdminUser`); demo modunda da çalışır (ziyaretçi deneyip
"Demo verisini sıfırla" ile Atlas'a dönebilir).
"""

from collections.abc import Mapping

from fastapi import APIRouter, HTTPException, status

from flowpilot.api.deps import AdminUser, Db
from flowpilot.api.schemas import (
    CompanyProfileOut,
    CompanyProfileUpdateIn,
    DepartmentCreateIn,
    DepartmentIntentCreateIn,
    DepartmentIntentManageOut,
    DepartmentIntentUpdateIn,
    DepartmentListOut,
    DepartmentManageOut,
    DepartmentOrderIn,
    DepartmentUpdateIn,
)
from flowpilot.bootstrap import get_plugins
from flowpilot.core.departments import (
    UNSET,
    DepartmentDuplicateError,
    DepartmentNotFoundError,
    DepartmentValidationError,
    IntentInput,
    archive_department,
    archive_intent,
    create_department,
    create_intent,
    get_company_profile_record,
    get_config_version,
    list_departments,
    reorder_departments,
    restore_department,
    restore_intent,
    update_company_profile,
    update_department,
    update_intent,
)
from flowpilot.core.models import (
    CompanyProfileRecord,
    DepartmentIntentRecord,
    DepartmentRecord,
)
from flowpilot.core.registry import DepartmentPlugin

settings_router = APIRouter(prefix="/settings", tags=["settings"])
departments_router = APIRouter(prefix="/departments", tags=["departments"])


def _company_out(row: CompanyProfileRecord) -> CompanyProfileOut:
    return CompanyProfileOut(
        name=row.name,
        short_name=row.short_name,
        description=row.description,
        internal_domains=list(row.internal_domains or ()),
        config_version=int(row.config_version),
        updated_at=row.updated_at,
    )


def _intent_out(
    row: DepartmentIntentRecord, *, locked_intents: frozenset[str]
) -> DepartmentIntentManageOut:
    return DepartmentIntentManageOut(
        key=row.key,
        label=row.label,
        description=row.description,
        examples=list(row.examples or ()),
        position=row.position,
        archived=row.archived_at is not None,
        archived_at=row.archived_at,
        locked=row.key in locked_intents,
    )


def _dept_out(
    row: DepartmentRecord,
    *,
    plugins: Mapping[str, DepartmentPlugin],
    warning: str | None = None,
) -> DepartmentManageOut:
    plugin = plugins.get(row.key)
    locked = plugin.locked_intents if plugin is not None else frozenset()
    ordered_intents = sorted(row.intents, key=lambda i: (i.position, i.key))
    return DepartmentManageOut(
        key=row.key,
        name=row.name,
        description=row.description,
        color=row.color,
        position=row.position,
        archived=row.archived_at is not None,
        archived_at=row.archived_at,
        has_agent=bool(plugin and plugin.agent is not None),
        intents=[_intent_out(i, locked_intents=locked) for i in ordered_intents],
        warning=warning,
    )


def _raise_http(exc: Exception) -> None:
    if isinstance(exc, DepartmentNotFoundError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    if isinstance(exc, DepartmentDuplicateError):
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    if isinstance(exc, DepartmentValidationError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    raise exc


# ---------- Şirket profili ----------


@settings_router.get("/company")
def get_company(_user: AdminUser, db: Db) -> CompanyProfileOut:
    return _company_out(get_company_profile_record(db))


@settings_router.patch("/company")
def patch_company(body: CompanyProfileUpdateIn, user: AdminUser, db: Db) -> CompanyProfileOut:
    fields = body.model_fields_set
    try:
        row = update_company_profile(
            db,
            name=(body.name if body.name is not None else "") if "name" in fields else UNSET,
            short_name=body.short_name if "short_name" in fields else UNSET,
            description=(
                (body.description if body.description is not None else "")
                if "description" in fields
                else UNSET
            ),
            internal_domains=(
                (body.internal_domains if body.internal_domains is not None else [])
                if "internal_domains" in fields
                else UNSET
            ),
            actor=f"user:{user.email}",
        )
    except (DepartmentNotFoundError, DepartmentDuplicateError, DepartmentValidationError) as exc:
        _raise_http(exc)
        raise  # pragma: no cover - _raise_http her zaman fırlatır
    return _company_out(row)


# ---------- Departmanlar ----------


@departments_router.get("")
def get_departments(_user: AdminUser, db: Db) -> DepartmentListOut:
    plugins = get_plugins()
    rows = list_departments(db)
    return DepartmentListOut(
        items=[_dept_out(r, plugins=plugins) for r in rows],
        config_version=get_config_version(db),
    )


@departments_router.post("", status_code=status.HTTP_201_CREATED)
def post_department(body: DepartmentCreateIn, user: AdminUser, db: Db) -> DepartmentManageOut:
    plugins = get_plugins()
    try:
        row = create_department(
            db,
            name=body.name,
            description=body.description,
            color=body.color,
            key=body.key,
            intents=[
                IntentInput(
                    key=i.key,
                    label=i.label,
                    description=i.description,
                    examples=i.examples,
                )
                for i in body.intents
            ],
            actor=f"user:{user.email}",
        )
    except (DepartmentNotFoundError, DepartmentDuplicateError, DepartmentValidationError) as exc:
        _raise_http(exc)
        raise  # pragma: no cover
    return _dept_out(row, plugins=plugins)


@departments_router.put("/order")
def put_departments_order(body: DepartmentOrderIn, user: AdminUser, db: Db) -> DepartmentListOut:
    plugins = get_plugins()
    try:
        rows = reorder_departments(db, body.keys, actor=f"user:{user.email}")
    except (DepartmentNotFoundError, DepartmentDuplicateError, DepartmentValidationError) as exc:
        _raise_http(exc)
        raise  # pragma: no cover
    return DepartmentListOut(
        items=[_dept_out(r, plugins=plugins) for r in rows],
        config_version=get_config_version(db),
    )


@departments_router.patch("/{key}")
def patch_department(
    key: str, body: DepartmentUpdateIn, user: AdminUser, db: Db
) -> DepartmentManageOut:
    plugins = get_plugins()
    fields = body.model_fields_set
    try:
        row = update_department(
            db,
            key,
            name=(body.name if body.name is not None else "") if "name" in fields else UNSET,
            description=(
                (body.description if body.description is not None else "")
                if "description" in fields
                else UNSET
            ),
            color=body.color if "color" in fields else UNSET,
            actor=f"user:{user.email}",
        )
    except (DepartmentNotFoundError, DepartmentDuplicateError, DepartmentValidationError) as exc:
        _raise_http(exc)
        raise  # pragma: no cover
    return _dept_out(row, plugins=plugins)


@departments_router.post("/{key}/archive")
def post_archive_department(key: str, user: AdminUser, db: Db) -> DepartmentManageOut:
    plugins = get_plugins()
    try:
        row, warning = archive_department(db, key, plugins=plugins, actor=f"user:{user.email}")
    except (DepartmentNotFoundError, DepartmentDuplicateError, DepartmentValidationError) as exc:
        _raise_http(exc)
        raise  # pragma: no cover
    return _dept_out(row, plugins=plugins, warning=warning)


@departments_router.post("/{key}/restore")
def post_restore_department(key: str, user: AdminUser, db: Db) -> DepartmentManageOut:
    plugins = get_plugins()
    try:
        row = restore_department(db, key, actor=f"user:{user.email}")
    except (DepartmentNotFoundError, DepartmentDuplicateError, DepartmentValidationError) as exc:
        _raise_http(exc)
        raise  # pragma: no cover
    return _dept_out(row, plugins=plugins)


# ---------- Konu türleri (intent) ----------


@departments_router.post("/{key}/intents", status_code=status.HTTP_201_CREATED)
def post_intent(
    key: str, body: DepartmentIntentCreateIn, user: AdminUser, db: Db
) -> DepartmentIntentManageOut:
    plugins = get_plugins()
    try:
        row = create_intent(
            db,
            key,
            label=body.label,
            description=body.description,
            examples=body.examples,
            key=body.key,
            actor=f"user:{user.email}",
        )
    except (DepartmentNotFoundError, DepartmentDuplicateError, DepartmentValidationError) as exc:
        _raise_http(exc)
        raise  # pragma: no cover
    plugin = plugins.get(key)
    locked = plugin.locked_intents if plugin is not None else frozenset()
    return _intent_out(row, locked_intents=locked)


@departments_router.patch("/{key}/intents/{ikey}")
def patch_intent(
    key: str, ikey: str, body: DepartmentIntentUpdateIn, user: AdminUser, db: Db
) -> DepartmentIntentManageOut:
    plugins = get_plugins()
    fields = body.model_fields_set
    try:
        row = update_intent(
            db,
            key,
            ikey,
            label=(body.label if body.label is not None else "") if "label" in fields else UNSET,
            description=(
                (body.description if body.description is not None else "")
                if "description" in fields
                else UNSET
            ),
            examples=(
                (body.examples if body.examples is not None else [])
                if "examples" in fields
                else UNSET
            ),
            actor=f"user:{user.email}",
        )
    except (DepartmentNotFoundError, DepartmentDuplicateError, DepartmentValidationError) as exc:
        _raise_http(exc)
        raise  # pragma: no cover
    plugin = plugins.get(key)
    locked = plugin.locked_intents if plugin is not None else frozenset()
    return _intent_out(row, locked_intents=locked)


@departments_router.post("/{key}/intents/{ikey}/archive")
def post_archive_intent(key: str, ikey: str, user: AdminUser, db: Db) -> DepartmentIntentManageOut:
    plugins = get_plugins()
    try:
        row = archive_intent(db, key, ikey, plugins=plugins, actor=f"user:{user.email}")
    except (DepartmentNotFoundError, DepartmentDuplicateError, DepartmentValidationError) as exc:
        _raise_http(exc)
        raise  # pragma: no cover
    plugin = plugins.get(key)
    locked = plugin.locked_intents if plugin is not None else frozenset()
    return _intent_out(row, locked_intents=locked)


@departments_router.post("/{key}/intents/{ikey}/restore")
def post_restore_intent(key: str, ikey: str, user: AdminUser, db: Db) -> DepartmentIntentManageOut:
    plugins = get_plugins()
    try:
        row = restore_intent(db, key, ikey, actor=f"user:{user.email}")
    except (DepartmentNotFoundError, DepartmentDuplicateError, DepartmentValidationError) as exc:
        _raise_http(exc)
        raise  # pragma: no cover
    plugin = plugins.get(key)
    locked = plugin.locked_intents if plugin is not None else frozenset()
    return _intent_out(row, locked_intents=locked)
