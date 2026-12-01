"""Bileşim kökü: departman kayıt defterini veritabanından kurar ve koddaki eklentileri bağlar.

Çekirdek departman paketlerini import etmez (MIMARI.md kural 1); bu dosya çekirdeğin dışındadır.
- Çalışan sistem (API, CLI, işleyici): `get_registry(session)` ile veritabanındaki departmanları
  ve şirket profilini `config_version` kontrollü önbellekle okur; koddaki eklentileri (ajan,
  öneri tipleri, araçlar) aynı `key` üzerinden bağlar (ADR-025).
- Değerlendirme (`flowpilot eval routing`) ve veritabanısız birim testleri:
  `get_template_registry()` koddaki sabit Atlas şablonunu döndürür; veritabanı düzenlemelerinden
  etkilenmez.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager
from functools import lru_cache

from sqlalchemy.orm import Session

from flowpilot.core.departments import RegistryCache
from flowpilot.core.registry import (
    CompanyProfile,
    DepartmentPlugin,
    DepartmentRegistry,
    PluginApiDeps,
)
from flowpilot.departments import finance, logistics, procurement, sales_orders
from flowpilot.llm import LLMClient

DEPARTMENTS = (
    procurement.DEPARTMENT,
    finance.DEPARTMENT,
    sales_orders.DEPARTMENT,
    logistics.DEPARTMENT,
)

ATLAS_COMPANY_PROFILE = CompanyProfile(
    name="Atlas Endüstri A.Ş.",
    short_name="Atlas",
    description=(
        "Atlas Endüstri konveyör makarası, kaplin gibi makine yedek parçaları üretir ve bunları "
        "MÜŞTERİLERİNE SATAR. Hammadde, parça ve hizmetleri ise TEDARİKÇİLERİNDEN SATIN ALIR. "
        "Nakliye/kargo/gümrük firmaları Atlas'ın sevkiyatlarını taşır."
    ),
    internal_domains=("atlas-endustri.example",),
)

_registry_cache = RegistryCache()


def _llm() -> LLMClient:
    from flowpilot.config import get_settings
    from flowpilot.llm.factory import build_llm

    return build_llm(get_settings())[0]


@lru_cache
def get_plugins() -> dict[str, DepartmentPlugin]:
    """Koddan gelen departman eklentileri (ajan, öneri tipleri, araçlar); anahtarla eşleşir."""
    proc = procurement.with_agent(_llm)
    return {
        proc.key: DepartmentPlugin(
            key=proc.key,
            agent=proc.agent,
            proposal_types=proc.proposal_types,
            tools=proc.tools,
            locked_intents=procurement.LOCKED_INTENTS,
            router_factory=procurement.build_router,
        )
    }


def get_plugin_routers(deps: PluginApiDeps) -> list[object]:
    """Kendi HTTP yönlendiricisini bildiren departman eklentilerinin yönlendiricilerini döner."""
    routers: list[object] = []
    for plugin in get_plugins().values():
        if plugin.router_factory is not None:
            routers.append(plugin.router_factory(deps))
    return routers


@lru_cache
def _cached_template_registry(with_agents: bool) -> DepartmentRegistry:
    if not with_agents:
        return DepartmentRegistry(DEPARTMENTS, company=ATLAS_COMPANY_PROFILE)
    return DepartmentRegistry(
        (
            procurement.with_agent(_llm) if d.key == procurement.DEPARTMENT.key else d
            for d in DEPARTMENTS
        ),
        company=ATLAS_COMPANY_PROFILE,
    )


def get_template_registry(*, with_agents: bool = True) -> DepartmentRegistry:
    """Koddaki Atlas şablonundan kayıt defteri (eval routing ve veritabanısız testler için)."""
    return _cached_template_registry(with_agents)


def get_registry(session: Session) -> DepartmentRegistry:
    """Veritabanındaki güncel departman ve şirket profiliyle kayıt defterini döndürür."""
    return _registry_cache.get(session, plugins_factory=get_plugins)


def get_registry_from_scope(
    session_scope: Callable[[], AbstractContextManager[Session]],
) -> DepartmentRegistry:
    """Kısa bir oturum açıp güncel kayıt defterini döndürür (CLI ve işleyici için)."""
    with session_scope() as session:
        return get_registry(session)


def invalidate_registry_cache() -> None:
    """Kayıt defteri önbelleğini temizler (testler ve demo sıfırlama için)."""
    _registry_cache.invalidate()
