"""Departman sözleşmesi ve kayıt defteri (ADR-004, v1 kapsamı 3.3).

Çekirdek departmanları yalnızca bu sözleşme üzerinden tanır; departman paketlerini import etmez
(MIMARI.md kural 1). Departmanlar `flowpilot.bootstrap` içinde kayıt defterine eklenir.

Zorunlu: `key/name/description/intents`. İsteğe bağlı (ADR-014): `agent` ve `proposal_types`;
(ADR-015): `tools`. Ajan veriyi değiştirmez; yalnızca öneri döndürür. Öneriyi onaydan sonra
çekirdekteki tek yürütücü (`core/proposals.execute`) `ProposalType.apply` ile uygular. Araçlar
salt-okunurdur: her çağrı geri alınan bir SAVEPOINT içinde çalışır.
"""

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel
from sqlalchemy.orm import Session

UNKNOWN = "unknown"


# ---------- Ajan sözleşmesi (ADR-014) ----------


@dataclass(frozen=True)
class AttachmentText:
    filename: str
    text: str | None


class Tools(Protocol):
    """Ajanın kendi departmanının salt-okunur araçlarını çağırdığı arayüz (ADR-015)."""

    def call(self, name: str, **kwargs: Any) -> Any: ...


class NoTools:
    def call(self, name: str, **kwargs: Any) -> Any:
        raise KeyError(f"Araç yok: {name}")


@dataclass(frozen=True)
class Tool:
    """Salt-okunur araç: `fn(session, **kwargs)` düz veri döndürür, ORM nesnesi değil."""

    name: str
    description: str
    fn: Callable[..., Any]


@dataclass(frozen=True)
class AgentContext:
    """Ajanın gördüğü her şey: salt veri ve salt-okunur araçlar; doğrudan veritabanı erişimi yok."""

    email_id: str
    from_addr: str
    to_addrs: tuple[str, ...]
    cc_addrs: tuple[str, ...]
    subject: str
    body_text: str
    attachments: tuple[AttachmentText, ...]
    department: str
    intent: str | None
    priority: str
    tools: Tools = field(default_factory=NoTools)
    received_at: str = ""  # ISO 8601; yılsız tarihleri yorumlamak için
    notes: list[str] = field(default_factory=list, compare=False)

    def note(self, text: str) -> None:
        """Çalışma notu: ajanın neden öneri üretmediğini (ya da önemli bir atlamayı) panelde
        açıklar. Çekirdek notları birleştirip `agent_run.note`'a ve `agent.ran` olayına yazar."""
        text = " ".join(text.split())
        if text and text not in self.notes:
            self.notes.append(text)


NOTE_MAX_CHARS = 500


def join_notes(notes: Iterable[str]) -> str | None:
    joined = "; ".join(notes)
    if not joined:
        return None
    return joined if len(joined) <= NOTE_MAX_CHARS else joined[: NOTE_MAX_CHARS - 1] + "…"


@dataclass(frozen=True)
class ProposalDraft:
    """Ajanın önerisi: tip, şemaya uyan veri ve panelde gösterilecek kısa özet."""

    type: str
    payload: dict[str, Any]
    summary: str


class Agent(Protocol):
    def handle(self, context: AgentContext) -> list[ProposalDraft]: ...


@dataclass(frozen=True)
class ApplyContext:
    """`apply`'a yürütücünün verdikleri. Oturum, durum değişikliğiyle aynı işlemdedir."""

    session: Session
    proposal_id: str
    idempotency_key: str
    department: str
    email_id: str
    actor: str


ApplyFn = Callable[[ApplyContext, Any], dict[str, Any] | None]
SummarizeFn = Callable[[Any], str]
OnEditFn = Callable[[Any, Any], Any]


@dataclass(frozen=True)
class ProposalType:
    key: str
    label: str
    schema: type[BaseModel]
    apply: ApplyFn
    requires_approval: bool = True
    description: str = ""
    summarize: SummarizeFn | None = None
    on_edit: OnEditFn | None = None
    external_effect: bool = False


_LEGAL_SUFFIX_RE = re.compile(
    r"\s+(?:A\.Ş\.|A\.S\.|Ltd\.\s*Şti\.|Ltd\.\s*Sti\.|Ltd\.|Inc\.|LLC|GmbH|Corp\.)$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CompanyProfile:
    """Şirket profili (ADR-025): karar motoru talimatlarını şirket bağlamıyla doldurur."""

    name: str
    description: str = ""
    internal_domains: tuple[str, ...] = ()
    short_name: str | None = None

    @property
    def display_name(self) -> str:
        """Yasal ek (A.Ş., Ltd. vb.) olmadan şirket adı."""
        stripped = _LEGAL_SUFFIX_RE.sub("", self.name.strip()).strip()
        return stripped or self.name.strip()

    @property
    def effective_short_name(self) -> str:
        """Kısa ad verilmişse onu, yoksa yasal eksiz şirket adını döndürür."""
        if self.short_name and self.short_name.strip():
            return self.short_name.strip()
        return self.display_name


@dataclass(frozen=True)
class PluginApiDeps:
    """Bileşim kökünün departman yönlendiricilerine enjekte ettiği API bağımlılıkları.

    Departman paketleri `flowpilot.api`'yi doğrudan import etmez; bu bağımlılıklar üzerinden
    oturum ve veritabanı erişimi alır.
    """

    get_db: Callable[..., Any]
    get_current_user: Callable[..., Any]


RouterFactory = Callable[[PluginApiDeps], Any]


@dataclass(frozen=True)
class DepartmentPlugin:
    """Koddan gelen departman eklentisi: DB'deki aynı `key`'li departmana bağlanır."""

    key: str
    agent: Agent | None = None
    proposal_types: tuple[ProposalType, ...] = field(default_factory=tuple)
    tools: tuple[Tool, ...] = field(default_factory=tuple)
    locked_intents: frozenset[str] = field(default_factory=frozenset)
    router_factory: RouterFactory | None = None


@dataclass(frozen=True)
class Intent:
    key: str
    description: str
    examples: tuple[str, ...] = ()
    label: str = ""  # panelde gösterilen kısa ad; boşsa anahtar gösterilir
    archived: bool = False


@dataclass(frozen=True)
class Department:
    key: str
    name: str
    description: str
    intents: tuple[Intent, ...] = field(default_factory=tuple)
    agent: Agent | None = None
    proposal_types: tuple[ProposalType, ...] = field(default_factory=tuple)
    tools: tuple[Tool, ...] = field(default_factory=tuple)
    color: str | None = None
    archived: bool = False
    archived_intents: tuple[Intent, ...] = field(default_factory=tuple)

    def intent_keys(self) -> set[str]:
        return {intent.key for intent in self.intents}

    def find_intent(self, key: str, *, include_archived: bool = False) -> Intent | None:
        for intent in self.intents:
            if intent.key == key:
                return intent
        if include_archived:
            for intent in self.archived_intents:
                if intent.key == key:
                    return intent
        return None

    def intent_label(self, key: str) -> str:
        intent = self.find_intent(key, include_archived=True)
        if intent is None:
            return key
        return intent.label or intent.key

    def proposal_type(self, key: str) -> ProposalType | None:
        return next((p for p in self.proposal_types if p.key == key), None)


class RegistryError(ValueError):
    pass


class DepartmentRegistry:
    def __init__(
        self,
        departments: Iterable[Department] = (),
        *,
        archived: Iterable[Department] = (),
        company: CompanyProfile | None = None,
    ) -> None:
        self._departments: dict[str, Department] = {}
        self._archived: dict[str, Department] = {}
        self.company: CompanyProfile | None = company
        for department in departments:
            self.register(department)
        for department in archived:
            if department.key == UNKNOWN:
                raise RegistryError(f"'{UNKNOWN}' ayrılmış bir anahtardır")
            if department.key in self._departments or department.key in self._archived:
                raise RegistryError(f"Departman zaten kayıtlı: {department.key}")
            self._archived[department.key] = department

    def register(self, department: Department) -> None:
        if department.key == UNKNOWN:
            raise RegistryError(f"'{UNKNOWN}' ayrılmış bir anahtardır")
        if department.key in self._departments or department.key in self._archived:
            raise RegistryError(f"Departman zaten kayıtlı: {department.key}")
        if not department.intents:
            raise RegistryError(f"Departmanın en az bir intent'i olmalı: {department.key}")
        keys = [intent.key for intent in department.intents]
        if len(keys) != len(set(keys)):
            raise RegistryError(f"Tekrarlanan intent anahtarı: {department.key}")
        if department.agent is not None and not department.proposal_types:
            raise RegistryError(f"Ajanlı departmanın en az bir öneri tipi olmalı: {department.key}")
        type_keys = [p.key for p in department.proposal_types]
        if len(type_keys) != len(set(type_keys)):
            raise RegistryError(f"Tekrarlanan öneri tipi: {department.key}")
        self._departments[department.key] = department

    def unregister(self, key: str) -> None:
        """Departmanı kaldırır (sözleşme sınavı: ekle-kaldır çekirdeğe dokunmadan, kriter 9)."""
        if self._departments.pop(key, None) is None:
            raise RegistryError(f"Departman kayıtlı değil: {key}")

    def get(self, key: str, *, include_archived: bool = False) -> Department | None:
        dept = self._departments.get(key)
        if dept is None and include_archived:
            return self._archived.get(key)
        return dept

    def department_name(self, key: str) -> str:
        """Arşivlenmiş olsa bile departmanın görünen adını çözer; bulunamazsa anahtarını döner."""
        dept = self.get(key, include_archived=True)
        return dept.name if dept is not None else key

    def intent_label(self, department_key: str, intent_key: str) -> str:
        """Arşivlenmiş olsa bile intent etiketini çözer; bulunamazsa anahtarını döner."""
        dept = self.get(department_key, include_archived=True)
        return dept.intent_label(intent_key) if dept is not None else intent_key

    def all_departments(self) -> list[Department]:
        """Etkin ve arşivlenmiş bütün departmanları döndürür."""
        return [*self._departments.values(), *self._archived.values()]

    def keys(self) -> list[str]:
        return list(self._departments)

    def __iter__(self) -> Iterator[Department]:
        return iter(self._departments.values())

    def __len__(self) -> int:
        return len(self._departments)
