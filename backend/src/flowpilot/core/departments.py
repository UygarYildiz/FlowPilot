"""Veritabanından departman kayıt defteri, şirket profili yükleyici ve düzenleme servisi (ADR-025).

Çekirdek departman paketlerini import etmez (MIMARI.md kural 1). Koddan gelen eklentiler
(ajan, öneri tipleri, araçlar, kilitli intent'ler) bileşim kökünde (`bootstrap.py`)
`DepartmentPlugin` olarak verilir ve aynı `key`'le eşleşen veritabanı departmanına bağlanır.
"""

import re
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from flowpilot.core import audit
from flowpilot.core.models import (
    CompanyProfileRecord,
    DepartmentIntentRecord,
    DepartmentRecord,
)
from flowpilot.core.registry import (
    UNKNOWN,
    CompanyProfile,
    Department,
    DepartmentPlugin,
    DepartmentRegistry,
    Intent,
)

COMPANY_PROFILE_ID = 1

KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,62}$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
DOMAIN_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)
MIN_DESCRIPTION_CHARS = 20
MAX_NAME_CHARS = 80
MAX_SHORT_NAME_CHARS = 40
MAX_DEPT_DESCRIPTION_CHARS = 800
MAX_INTENT_DESCRIPTION_CHARS = 400
MAX_COMPANY_DESCRIPTION_CHARS = 1200
MAX_EXAMPLES = 5
MAX_EXAMPLE_CHARS = 300
MAX_INTERNAL_DOMAINS = 10
MAX_ACTIVE_DEPARTMENTS = 20
MAX_ACTIVE_INTENTS_PER_DEPT = 15

AGENT_ARCHIVE_WARNING = (
    "Bu departmana bağlı otomatik ajan devre dışı kalır; yeni e-postalarda öneri üretmez. "
    "Departmanı geri açtığınızda ajan yeniden etkinleşir."
)

_TR_SLUG = str.maketrans(
    {
        "ç": "c",
        "Ç": "c",
        "ğ": "g",
        "Ğ": "g",
        "ı": "i",
        "I": "i",
        "İ": "i",
        "ö": "o",
        "Ö": "o",
        "ş": "s",
        "Ş": "s",
        "ü": "u",
        "Ü": "u",
    }
)


class _UnsetType:
    pass


UNSET = _UnsetType()


class DepartmentError(ValueError):
    """Departman ve şirket profili işlemlerindeki iş kuralı hatalarının taban sınıfı."""


class DepartmentNotFoundError(DepartmentError):
    pass


class DepartmentDuplicateError(DepartmentError):
    pass


class DepartmentValidationError(DepartmentError):
    pass


@dataclass(frozen=True)
class IntentInput:
    label: str
    description: str
    examples: Sequence[str] = ()
    key: str | None = None


# ---------- Sürüm ve okuma ----------


def get_config_version(session: Session) -> int:
    """`company_profile.config_version` sürüm sayacını tek satırlık PK sorgusuyla okur."""
    version = session.scalar(
        select(CompanyProfileRecord.config_version).where(
            CompanyProfileRecord.id == COMPANY_PROFILE_ID
        )
    )
    return int(version) if version is not None else 0


def bump_config_version(session: Session) -> int:
    """Yapılandırma değiştiğinde sürüm sayacını artırır; API ve işleyici önbelleğini tazeler."""
    row = session.get(CompanyProfileRecord, COMPANY_PROFILE_ID)
    if row is None:
        row = CompanyProfileRecord(id=COMPANY_PROFILE_ID, name="Şirket", config_version=1)
        session.add(row)
        session.flush()
        return int(row.config_version)
    row.config_version = int(row.config_version) + 1
    row.updated_at = datetime.now(UTC)
    session.flush()
    return int(row.config_version)


def load_company_profile(session: Session) -> CompanyProfile:
    row = session.get(CompanyProfileRecord, COMPANY_PROFILE_ID)
    if row is None:
        return CompanyProfile(name="Şirket")
    return CompanyProfile(
        name=row.name,
        short_name=row.short_name,
        description=row.description,
        internal_domains=tuple(row.internal_domains or ()),
    )


def _to_intent(row: DepartmentIntentRecord) -> Intent:
    return Intent(
        key=row.key,
        description=row.description,
        examples=tuple(row.examples or ()),
        label=row.label,
        archived=row.archived_at is not None,
    )


def load_registry(
    session: Session,
    *,
    plugins: Mapping[str, DepartmentPlugin] | None = None,
) -> DepartmentRegistry:
    """Departman, intent ve şirket profilini veritabanından okuyup `DepartmentRegistry` kurar.

    Arşivlenmiş departmanlar (veya hiç etkin intent'i kalmamış departmanlar) sınıflandırmaya
    girmez, ancak geçmiş kayıtların adını/etiketini ve öneri tiplerini çözmek için kayıt defterinin
    arşiv bölümünde tutulur.
    """
    company = load_company_profile(session)
    rows = session.scalars(
        select(DepartmentRecord)
        .options(selectinload(DepartmentRecord.intents))
        .order_by(DepartmentRecord.position, DepartmentRecord.key)
    ).all()

    active: list[Department] = []
    archived: list[Department] = []
    plugin_map = plugins or {}

    for row in rows:
        ordered_intents = sorted(row.intents, key=lambda i: (i.position, i.key))
        active_intents = tuple(_to_intent(i) for i in ordered_intents if i.archived_at is None)
        archived_intents = tuple(
            _to_intent(i) for i in ordered_intents if i.archived_at is not None
        )
        plugin = plugin_map.get(row.key)
        is_archived = row.archived_at is not None
        dept = Department(
            key=row.key,
            name=row.name,
            description=row.description,
            intents=active_intents,
            archived_intents=archived_intents,
            color=row.color,
            archived=is_archived,
            agent=plugin.agent if plugin else None,
            proposal_types=plugin.proposal_types if plugin else (),
            tools=plugin.tools if plugin else (),
        )
        if is_archived or not active_intents:
            archived.append(dept)
        else:
            active.append(dept)

    return DepartmentRegistry(active, archived=archived, company=company)


@dataclass(frozen=True)
class _CacheEntry:
    version: int
    registry: DepartmentRegistry


class RegistryCache:
    """`config_version` kontrollü, iş parçacığı güvenli kayıt defteri önbelleği.

    Her çağrıda tek bir ucuz PK sorgusuyla (`company_profile.config_version`) sürümü kontrol eder;
    sürüm değişmediyse önceki `DepartmentRegistry` örneğini aynen döndürür. Farklı veritabanı
    bağlantıları (dev / test / demo_build) URL'e göre ayrı tutulur.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, _CacheEntry] = {}

    def get(
        self,
        session: Session,
        *,
        plugins_factory: Callable[[], Mapping[str, DepartmentPlugin]] | None = None,
    ) -> DepartmentRegistry:
        bind = session.get_bind()
        bind_key = str(bind.engine.url)
        version = get_config_version(session)
        with self._lock:
            entry = self._entries.get(bind_key)
            if entry is not None and version > 0 and entry.version == version:
                return entry.registry

        plugins = plugins_factory() if plugins_factory is not None else None
        registry = load_registry(session, plugins=plugins)
        with self._lock:
            self._entries[bind_key] = _CacheEntry(version=version, registry=registry)
        return registry

    def invalidate(self) -> None:
        with self._lock:
            self._entries.clear()


# ---------- Doğrulama ve anahtar üretimi ----------


def slugify_key(name: str, existing: set[str], *, prefix: str = "d") -> str:
    """Türkçe harfleri ASCII'ye çevirerek benzersiz bir slug anahtar üretir."""
    ascii_text = name.translate(_TR_SLUG).lower()
    base = re.sub(r"[^a-z0-9]+", "_", ascii_text).strip("_")
    if not base or not base[0].isalpha():
        base = f"{prefix}_{base}" if base else f"{prefix}_item"
    base = base[:63].rstrip("_")
    if len(base) < 2:
        base = f"{base}_1"

    candidate = base
    suffix = 2
    while candidate == UNKNOWN or candidate in existing:
        tail = f"_{suffix}"
        candidate = f"{base[: 63 - len(tail)].rstrip('_')}{tail}"
        suffix += 1
    return candidate


def _validate_key(key: str) -> str:
    clean = key.strip()
    if clean == UNKNOWN:
        raise DepartmentValidationError(f"'{UNKNOWN}' sistem tarafından ayrılmış bir anahtardır.")
    if not KEY_RE.match(clean):
        raise DepartmentValidationError(
            "Anahtar küçük İngilizce harfle başlamalı, yalnızca a-z, 0-9 ve _ içermeli "
            "(2–63 karakter)."
        )
    return clean


def _validate_name(value: str, *, field_label: str) -> str:
    clean = value.strip()
    if not clean:
        raise DepartmentValidationError(f"{field_label} boş olamaz.")
    if len(clean) > MAX_NAME_CHARS:
        raise DepartmentValidationError(
            f"{field_label} en fazla {MAX_NAME_CHARS} karakter olabilir."
        )
    return clean


def _validate_description(value: str, *, is_intent: bool) -> str:
    clean = value.strip()
    max_len = MAX_INTENT_DESCRIPTION_CHARS if is_intent else MAX_DEPT_DESCRIPTION_CHARS
    if len(clean) < MIN_DESCRIPTION_CHARS:
        if is_intent:
            raise DepartmentValidationError(
                f"Konu türü açıklaması en az {MIN_DESCRIPTION_CHARS} karakter olmalı; "
                "yapay zekâ e-postayı bu açıklamaya göre sınıflandırır."
            )
        raise DepartmentValidationError(
            f"Departman açıklaması en az {MIN_DESCRIPTION_CHARS} karakter olmalı; "
            "yapay zekâ yönlendirmeyi bu açıklamaya göre yapar."
        )
    if len(clean) > max_len:
        label = "Konu türü açıklaması" if is_intent else "Departman açıklaması"
        raise DepartmentValidationError(f"{label} en fazla {max_len} karakter olabilir.")
    return clean


def _validate_color(color: str | None) -> str | None:
    if color is None:
        return None
    clean = color.strip()
    if not clean:
        return None
    if not COLOR_RE.match(clean):
        raise DepartmentValidationError("Renk kodu #RRGGBB biçiminde olmalı (ör. #2563eb).")
    return clean.lower()


def _validate_examples(examples: Sequence[str]) -> list[str]:
    cleaned = [e.strip() for e in examples if e.strip()]
    if len(cleaned) > MAX_EXAMPLES:
        raise DepartmentValidationError(f"En fazla {MAX_EXAMPLES} örnek eklenebilir.")
    for item in cleaned:
        if len(item) > MAX_EXAMPLE_CHARS:
            raise DepartmentValidationError(
                f"Her örnek en fazla {MAX_EXAMPLE_CHARS} karakter olabilir."
            )
    return cleaned


def _validate_domains(domains: Sequence[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw in domains:
        domain = raw.strip().lstrip("@").lower()
        if not domain:
            continue
        if len(domain) > 253 or not DOMAIN_RE.match(domain):
            raise DepartmentValidationError(f"Geçersiz alan adı: {raw}")
        if domain not in seen:
            seen.add(domain)
            result.append(domain)
    if len(result) > MAX_INTERNAL_DOMAINS:
        raise DepartmentValidationError(
            f"En fazla {MAX_INTERNAL_DOMAINS} iç alan adı tanımlanabilir."
        )
    return result


# ---------- Denetim özetleri ----------


def _company_snapshot(row: CompanyProfileRecord) -> dict[str, Any]:
    return {
        "name": row.name,
        "short_name": row.short_name,
        "description": row.description,
        "internal_domains": list(row.internal_domains or ()),
    }


def _dept_snapshot(row: DepartmentRecord) -> dict[str, Any]:
    return {
        "key": row.key,
        "name": row.name,
        "description": row.description,
        "color": row.color,
        "position": row.position,
        "archived": row.archived_at is not None,
    }


def _intent_snapshot(row: DepartmentIntentRecord) -> dict[str, Any]:
    return {
        "department_key": row.department_key,
        "key": row.key,
        "label": row.label,
        "description": row.description,
        "examples": list(row.examples or ()),
        "position": row.position,
        "archived": row.archived_at is not None,
    }


# ---------- Şirket profili ----------


def get_company_profile_record(session: Session) -> CompanyProfileRecord:
    row = session.get(CompanyProfileRecord, COMPANY_PROFILE_ID)
    if row is None:
        row = CompanyProfileRecord(id=COMPANY_PROFILE_ID, name="Şirket", config_version=1)
        session.add(row)
        session.flush()
    return row


def update_company_profile(
    session: Session,
    *,
    name: str | _UnsetType = UNSET,
    short_name: str | None | _UnsetType = UNSET,
    description: str | _UnsetType = UNSET,
    internal_domains: Sequence[str] | _UnsetType = UNSET,
    actor: str,
) -> CompanyProfileRecord:
    row = get_company_profile_record(session)
    before = _company_snapshot(row)

    if not isinstance(name, _UnsetType):
        row.name = _validate_name(name, field_label="Şirket adı")
    if not isinstance(short_name, _UnsetType):
        if short_name is None or not short_name.strip():
            row.short_name = None
        else:
            clean_short = short_name.strip()
            if len(clean_short) > MAX_SHORT_NAME_CHARS:
                raise DepartmentValidationError(
                    f"Kısa ad en fazla {MAX_SHORT_NAME_CHARS} karakter olabilir."
                )
            row.short_name = clean_short
    if not isinstance(description, _UnsetType):
        clean_desc = description.strip()
        if len(clean_desc) > MAX_COMPANY_DESCRIPTION_CHARS:
            raise DepartmentValidationError(
                f"Şirket açıklaması en fazla {MAX_COMPANY_DESCRIPTION_CHARS} karakter olabilir."
            )
        row.description = clean_desc
    if not isinstance(internal_domains, _UnsetType):
        row.internal_domains = _validate_domains(internal_domains)

    after = _company_snapshot(row)
    if after != before:
        bump_config_version(session)
        audit.record(
            session,
            actor=actor,
            action="company.updated",
            entity_type="company_profile",
            entity_id=str(COMPANY_PROFILE_ID),
            data={"before": before, "after": after},
        )
    return row


# ---------- Departman CRUD ----------


def list_departments(session: Session) -> list[DepartmentRecord]:
    return list(
        session.scalars(
            select(DepartmentRecord)
            .options(selectinload(DepartmentRecord.intents))
            .order_by(DepartmentRecord.position, DepartmentRecord.key)
        ).all()
    )


def _get_department(session: Session, key: str) -> DepartmentRecord:
    row = session.scalars(
        select(DepartmentRecord)
        .options(selectinload(DepartmentRecord.intents))
        .where(DepartmentRecord.key == key)
    ).first()
    if row is None:
        raise DepartmentNotFoundError(f"Departman bulunamadı: {key}")
    return row


def _active_department_count(session: Session) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(DepartmentRecord)
            .where(DepartmentRecord.archived_at.is_(None))
        )
        or 0
    )


def create_department(
    session: Session,
    *,
    name: str,
    description: str,
    color: str | None = None,
    key: str | None = None,
    intents: Sequence[IntentInput],
    actor: str,
) -> DepartmentRecord:
    clean_name = _validate_name(name, field_label="Departman adı")
    clean_desc = _validate_description(description, is_intent=False)
    clean_color = _validate_color(color)
    if not intents:
        raise DepartmentValidationError("Departman en az bir konu türüyle birlikte oluşturulmalı.")
    if len(intents) > MAX_ACTIVE_INTENTS_PER_DEPT:
        raise DepartmentValidationError(
            f"Bir departmanda en fazla {MAX_ACTIVE_INTENTS_PER_DEPT} etkin konu türü olabilir."
        )
    if _active_department_count(session) >= MAX_ACTIVE_DEPARTMENTS:
        raise DepartmentValidationError(
            f"En fazla {MAX_ACTIVE_DEPARTMENTS} etkin departman tanımlanabilir."
        )

    existing_keys = set(session.scalars(select(DepartmentRecord.key)).all())
    if key is not None and key.strip():
        dept_key = _validate_key(key)
        if dept_key in existing_keys:
            raise DepartmentDuplicateError(f"Bu anahtarla bir departman zaten var: {dept_key}")
    else:
        dept_key = slugify_key(clean_name, existing_keys, prefix="d")

    max_pos = session.scalar(select(func.max(DepartmentRecord.position)))
    next_pos = (max_pos + 1) if max_pos is not None else 0

    now = datetime.now(UTC)
    dept = DepartmentRecord(
        key=dept_key,
        name=clean_name,
        description=clean_desc,
        color=clean_color,
        position=next_pos,
        created_at=now,
        updated_at=now,
    )

    used_intent_keys: set[str] = set()
    for pos, item in enumerate(intents):
        i_label = _validate_name(item.label, field_label="Konu türü adı")
        i_desc = _validate_description(item.description, is_intent=True)
        i_examples = _validate_examples(item.examples)
        if item.key is not None and item.key.strip():
            i_key = _validate_key(item.key)
            if i_key in used_intent_keys:
                raise DepartmentValidationError(f"Tekrarlanan konu türü anahtarı: {i_key}")
        else:
            i_key = slugify_key(i_label, used_intent_keys, prefix="i")
        used_intent_keys.add(i_key)
        dept.intents.append(
            DepartmentIntentRecord(
                department_key=dept_key,
                key=i_key,
                label=i_label,
                description=i_desc,
                examples=i_examples,
                position=pos,
                created_at=now,
                updated_at=now,
            )
        )

    session.add(dept)
    session.flush()
    bump_config_version(session)
    audit.record(
        session,
        actor=actor,
        action="department.created",
        entity_type="department",
        entity_id=dept.key,
        data={
            "before": None,
            "after": {
                **_dept_snapshot(dept),
                "intents": [_intent_snapshot(i) for i in dept.intents],
            },
        },
    )
    return dept


def update_department(
    session: Session,
    key: str,
    *,
    name: str | _UnsetType = UNSET,
    description: str | _UnsetType = UNSET,
    color: str | None | _UnsetType = UNSET,
    actor: str,
) -> DepartmentRecord:
    dept = _get_department(session, key)
    before = _dept_snapshot(dept)

    if not isinstance(name, _UnsetType):
        dept.name = _validate_name(name, field_label="Departman adı")
    if not isinstance(description, _UnsetType):
        dept.description = _validate_description(description, is_intent=False)
    if not isinstance(color, _UnsetType):
        dept.color = _validate_color(color)

    after = _dept_snapshot(dept)
    if after != before:
        dept.updated_at = datetime.now(UTC)
        session.flush()
        bump_config_version(session)
        audit.record(
            session,
            actor=actor,
            action="department.updated",
            entity_type="department",
            entity_id=dept.key,
            data={"before": before, "after": after},
        )
    return dept


def archive_department(
    session: Session,
    key: str,
    *,
    plugins: Mapping[str, DepartmentPlugin] | None = None,
    actor: str,
) -> tuple[DepartmentRecord, str | None]:
    dept = _get_department(session, key)
    if dept.archived_at is not None:
        raise DepartmentValidationError("Departman zaten arşivli.")

    active_count = _active_department_count(session)
    if active_count <= 1:
        raise DepartmentValidationError(
            "Son etkin departman arşivlenemez; yönlendirme için en az bir etkin departman gerekir."
        )

    before = _dept_snapshot(dept)
    now = datetime.now(UTC)
    dept.archived_at = now
    dept.updated_at = now
    session.flush()
    bump_config_version(session)

    plugin = (plugins or {}).get(dept.key)
    warning = AGENT_ARCHIVE_WARNING if (plugin and plugin.agent is not None) else None

    audit.record(
        session,
        actor=actor,
        action="department.archived",
        entity_type="department",
        entity_id=dept.key,
        data={"before": before, "after": _dept_snapshot(dept), "warning": warning},
    )
    return dept, warning


def restore_department(session: Session, key: str, *, actor: str) -> DepartmentRecord:
    dept = _get_department(session, key)
    if dept.archived_at is None:
        raise DepartmentValidationError("Departman zaten etkin.")
    if not any(i.archived_at is None for i in dept.intents):
        raise DepartmentValidationError(
            "Departmanı geri açmadan önce en az bir konu türünü geri açmalısınız."
        )
    if _active_department_count(session) >= MAX_ACTIVE_DEPARTMENTS:
        raise DepartmentValidationError(
            f"En fazla {MAX_ACTIVE_DEPARTMENTS} etkin departman tanımlanabilir."
        )

    before = _dept_snapshot(dept)
    dept.archived_at = None
    dept.updated_at = datetime.now(UTC)
    session.flush()
    bump_config_version(session)
    audit.record(
        session,
        actor=actor,
        action="department.restored",
        entity_type="department",
        entity_id=dept.key,
        data={"before": before, "after": _dept_snapshot(dept)},
    )
    return dept


def reorder_departments(
    session: Session, keys: Sequence[str], *, actor: str
) -> list[DepartmentRecord]:
    if not keys:
        raise DepartmentValidationError("Sıralama listesi boş olamaz.")
    if len(set(keys)) != len(keys):
        raise DepartmentValidationError("Sıralama listesinde tekrarlanan departman anahtarı var.")

    rows = list_departments(session)
    by_key = {r.key: r for r in rows}
    if unknown := [k for k in keys if k not in by_key]:
        raise DepartmentValidationError(f"Bilinmeyen departman anahtarı: {', '.join(unknown)}")

    before = [r.key for r in rows]
    ordered = [by_key[k] for k in keys] + [r for r in rows if r.key not in set(keys)]
    now = datetime.now(UTC)
    for pos, row in enumerate(ordered):
        if row.position != pos:
            row.position = pos
            row.updated_at = now
    after = [r.key for r in ordered]

    session.flush()
    if after != before:
        bump_config_version(session)
        audit.record(
            session,
            actor=actor,
            action="department.reordered",
            entity_type="department",
            entity_id="order",
            data={"before": before, "after": after},
        )
    return ordered


# ---------- Intent CRUD ----------


def _get_intent(
    session: Session, dept_key: str, intent_key: str
) -> tuple[DepartmentRecord, DepartmentIntentRecord]:
    dept = _get_department(session, dept_key)
    intent = next((i for i in dept.intents if i.key == intent_key), None)
    if intent is None:
        raise DepartmentNotFoundError(f"Konu türü bulunamadı: {dept_key}/{intent_key}")
    return dept, intent


def create_intent(
    session: Session,
    dept_key: str,
    *,
    label: str,
    description: str,
    examples: Sequence[str] = (),
    key: str | None = None,
    actor: str,
) -> DepartmentIntentRecord:
    dept = _get_department(session, dept_key)
    active_intent_count = sum(1 for i in dept.intents if i.archived_at is None)
    if active_intent_count >= MAX_ACTIVE_INTENTS_PER_DEPT:
        raise DepartmentValidationError(
            f"Bir departmanda en fazla {MAX_ACTIVE_INTENTS_PER_DEPT} etkin konu türü olabilir."
        )
    i_label = _validate_name(label, field_label="Konu türü adı")
    i_desc = _validate_description(description, is_intent=True)
    i_examples = _validate_examples(examples)

    existing_keys = {i.key for i in dept.intents}
    if key is not None and key.strip():
        i_key = _validate_key(key)
        if i_key in existing_keys:
            raise DepartmentDuplicateError(
                f"Bu departmanda bu anahtarla bir konu türü zaten var: {i_key}"
            )
    else:
        i_key = slugify_key(i_label, existing_keys, prefix="i")

    next_pos = max((i.position for i in dept.intents), default=-1) + 1
    now = datetime.now(UTC)
    intent = DepartmentIntentRecord(
        department_key=dept.key,
        key=i_key,
        label=i_label,
        description=i_desc,
        examples=i_examples,
        position=next_pos,
        created_at=now,
        updated_at=now,
    )
    dept.intents.append(intent)
    session.flush()
    bump_config_version(session)
    audit.record(
        session,
        actor=actor,
        action="intent.created",
        entity_type="department_intent",
        entity_id=f"{dept.key}:{intent.key}",
        data={"before": None, "after": _intent_snapshot(intent)},
    )
    return intent


def update_intent(
    session: Session,
    dept_key: str,
    intent_key: str,
    *,
    label: str | _UnsetType = UNSET,
    description: str | _UnsetType = UNSET,
    examples: Sequence[str] | _UnsetType = UNSET,
    actor: str,
) -> DepartmentIntentRecord:
    dept, intent = _get_intent(session, dept_key, intent_key)
    before = _intent_snapshot(intent)

    if not isinstance(label, _UnsetType):
        intent.label = _validate_name(label, field_label="Konu türü adı")
    if not isinstance(description, _UnsetType):
        intent.description = _validate_description(description, is_intent=True)
    if not isinstance(examples, _UnsetType):
        intent.examples = _validate_examples(examples)

    after = _intent_snapshot(intent)
    if after != before:
        intent.updated_at = datetime.now(UTC)
        session.flush()
        bump_config_version(session)
        audit.record(
            session,
            actor=actor,
            action="intent.updated",
            entity_type="department_intent",
            entity_id=f"{dept.key}:{intent.key}",
            data={"before": before, "after": after},
        )
    return intent


def archive_intent(
    session: Session,
    dept_key: str,
    intent_key: str,
    *,
    plugins: Mapping[str, DepartmentPlugin] | None = None,
    actor: str,
) -> DepartmentIntentRecord:
    dept, intent = _get_intent(session, dept_key, intent_key)
    if intent.archived_at is not None:
        raise DepartmentValidationError("Konu türü zaten arşivli.")

    plugin = (plugins or {}).get(dept.key)
    if plugin is not None and intent.key in plugin.locked_intents:
        raise DepartmentValidationError(
            "Bu konu türü departman ajanına bağlı olduğu için arşivlenemez."
        )

    active_intents = [i for i in dept.intents if i.archived_at is None]
    if dept.archived_at is None and len(active_intents) <= 1:
        raise DepartmentValidationError("Etkin bir departmanın son etkin konu türü arşivlenemez.")

    before = _intent_snapshot(intent)
    now = datetime.now(UTC)
    intent.archived_at = now
    intent.updated_at = now
    session.flush()
    bump_config_version(session)
    audit.record(
        session,
        actor=actor,
        action="intent.archived",
        entity_type="department_intent",
        entity_id=f"{dept.key}:{intent.key}",
        data={"before": before, "after": _intent_snapshot(intent)},
    )
    return intent


def restore_intent(
    session: Session, dept_key: str, intent_key: str, *, actor: str
) -> DepartmentIntentRecord:
    dept, intent = _get_intent(session, dept_key, intent_key)
    if intent.archived_at is None:
        raise DepartmentValidationError("Konu türü zaten etkin.")
    active_intent_count = sum(1 for i in dept.intents if i.archived_at is None)
    if active_intent_count >= MAX_ACTIVE_INTENTS_PER_DEPT:
        raise DepartmentValidationError(
            f"Bir departmanda en fazla {MAX_ACTIVE_INTENTS_PER_DEPT} etkin konu türü olabilir."
        )

    before = _intent_snapshot(intent)
    intent.archived_at = None
    intent.updated_at = datetime.now(UTC)
    session.flush()
    bump_config_version(session)
    audit.record(
        session,
        actor=actor,
        action="intent.restored",
        entity_type="department_intent",
        entity_id=f"{dept.key}:{intent.key}",
        data={"before": before, "after": _intent_snapshot(intent)},
    )
    return intent
