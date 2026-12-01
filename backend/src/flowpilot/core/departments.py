"""Veritabanından departman kayıt defteri ve şirket profili yükleyici (ADR-025).

Çekirdek departman paketlerini import etmez (MIMARI.md kural 1). Koddan gelen eklentiler
(ajan, öneri tipleri, araçlar) bileşim kökünde (`bootstrap.py`) `DepartmentPlugin` olarak verilir
ve aynı `key`'le eşleşen veritabanı departmanına bağlanır.
"""

import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from flowpilot.core.models import (
    CompanyProfileRecord,
    DepartmentIntentRecord,
    DepartmentRecord,
)
from flowpilot.core.registry import (
    CompanyProfile,
    Department,
    DepartmentPlugin,
    DepartmentRegistry,
    Intent,
)

COMPANY_PROFILE_ID = 1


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
