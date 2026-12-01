"""Decision Engine.

`classify` saf işlevdir (veritabanı yok): değerlendirme aracı da onu kullanır.
`decide` sonucu `Decision` + `Route` olarak kaydeder; e-postanın durumunu ve
denetim kaydını günceller.
"""

from dataclasses import dataclass, field
from typing import Any, Protocol

from sqlalchemy.orm import Session

from flowpilot.core import audit
from flowpilot.core.decision.prompt import (
    PROMPT_VERSION,
    AttachmentForDecision,
    EmailForDecision,
    build_system_prompt,
    build_user_prompt,
)
from flowpilot.core.decision.schema import ModelDecision, ModelRoute
from flowpilot.core.models import Decision, Email, EmailStatus, Priority, Route
from flowpilot.core.registry import UNKNOWN, DepartmentRegistry
from flowpilot.llm import LLMClient, LLMError

DEFAULT_THRESHOLD = 0.75
MAX_ATTEMPTS = 2  # ilk deneme + bir yeniden deneme
UNPARSED_DECIDER = "system"  # ayrıştırılamayan e-postada kararı model değil sistem verir
TASK = "decision"


@dataclass(frozen=True)
class Classification:
    routes: list[ModelRoute]
    reasoning: str
    needs_review: bool
    review_reason: str | None
    attempts: int
    raw_output: dict[str, Any] | None = None
    errors: list[str] = field(default_factory=list)
    # Kademeli motorda kararı veren alt motor (ADR-013); boşsa sınıflandırıcının kendi adı.
    decided_by: str | None = None

    def departments(self) -> set[str]:
        return {route.department for route in self.routes}


class ClassificationDeferred(Exception):  # noqa: N818 - bir hata değil, "sonra yeniden dene" sinyali
    """Karar şimdi verilmemeli: ikinci görüş geçici olarak alınamadı (ADR-017).

    `fallback`, yeniden denemeler tükenirse kullanılacak karardır (insana giden öneri).
    `LLMUnavailableError`'ın alt sınıfı değildir: o hata "motor yok, kuyruğu durdur" demektir.
    """

    def __init__(self, reason: str, fallback: Classification) -> None:
        super().__init__(reason)
        self.fallback = fallback


def validate(decision: ModelDecision, registry: DepartmentRegistry) -> list[str]:
    """Şemanın ötesindeki kurallar: departman ve intent kayıt defterinde var mı?"""
    problems = []
    for route in decision.routes:
        if route.department == UNKNOWN:
            continue
        department = registry.get(route.department)
        if department is None:
            problems.append(f"bilinmeyen departman: {route.department}")
        elif route.intent not in department.intent_keys():
            problems.append(f"{route.department} için geçersiz intent: {route.intent}")
    return problems


def _merge(routes: list[ModelRoute]) -> list[ModelRoute]:
    """Aynı departman iki kez gelirse güveni yüksek olanı tutar; 'unknown' başka rotayla kalmaz."""
    best: dict[str, ModelRoute] = {}
    for route in routes:
        current = best.get(route.department)
        if current is None or route.confidence > current.confidence:
            best[route.department] = route
    if len(best) > 1:
        best.pop(UNKNOWN, None)
    return sorted(best.values(), key=lambda r: r.confidence, reverse=True)


def classify(
    email: EmailForDecision,
    *,
    llm: LLMClient,
    registry: DepartmentRegistry,
    threshold: float = DEFAULT_THRESHOLD,
) -> Classification:
    system = build_system_prompt(registry)
    prompt = build_user_prompt(email)
    errors: list[str] = []

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            output = llm.generate(task=TASK, system=system, prompt=prompt, schema=ModelDecision)
        except LLMError as exc:
            errors.append(str(exc))
            continue
        if problems := validate(output, registry):
            errors.append("; ".join(problems))
            continue

        routes = _merge(output.routes)
        review_reasons = []
        if any(route.department == UNKNOWN for route in routes):
            review_reasons.append("hiçbir departmanla eşleşmedi")
        if low := [r.department for r in routes if r.confidence < threshold]:
            review_reasons.append(f"güven eşiğin ({threshold}) altında: {', '.join(low)}")
        return Classification(
            routes=routes,
            reasoning=output.reasoning,
            needs_review=bool(review_reasons),
            review_reason="; ".join(review_reasons) or None,
            attempts=attempt,
            raw_output=output.model_dump(mode="json"),
            errors=errors,
        )

    return Classification(
        routes=[],
        reasoning="",
        needs_review=True,
        review_reason=f"model geçerli bir karar üretemedi ({MAX_ATTEMPTS} deneme)",
        attempts=MAX_ATTEMPTS,
        errors=errors,
    )


class Classifier(Protocol):
    """Bir e-postayı sınıflandıran motor: generatif LLM (`LLMClassifier`) ya da karar modeli
    (`typed.DecisionModelClassifier`). `decide` ve değerlendirme aracı yalnızca bunu bilir."""

    @property
    def model_name(self) -> str: ...

    @property
    def prompt_version(self) -> str: ...

    def __call__(self, email: EmailForDecision) -> Classification: ...


@dataclass
class LLMClassifier:
    llm: LLMClient
    registry: DepartmentRegistry
    model_name: str
    threshold: float = DEFAULT_THRESHOLD
    prompt_version: str = PROMPT_VERSION

    def __call__(self, email: EmailForDecision) -> Classification:
        return classify(email, llm=self.llm, registry=self.registry, threshold=self.threshold)


def email_for_decision(email: Email) -> EmailForDecision:
    return EmailForDecision(
        from_addr=email.from_addr,
        subject=email.subject,
        body_text=email.body_text,
        to_addrs=list(email.to_addrs),
        cc_addrs=list(email.cc_addrs),
        attachments=[
            AttachmentForDecision(a.filename, a.extracted_text, a.parse_status.value)
            for a in email.attachments
        ],
    )


def decide(
    session: Session,
    email: Email,
    *,
    classifier: Classifier,
) -> Decision:
    email.status = EmailStatus.CLASSIFYING
    if email.parse_problem:
        # Ayrıştırılamayan e-posta modele gitmez (gerçek posta olabilir, içerik de güvenilmez).
        result = Classification(
            routes=[],
            reasoning="",
            needs_review=True,
            review_reason=f"e-posta ayrıştırılamadı: {email.parse_problem}",
            attempts=0,
            decided_by=UNPARSED_DECIDER,
        )
    else:
        result = classifier(email_for_decision(email))
    model_name = result.decided_by or classifier.model_name

    decision = Decision(
        email=email,
        model=model_name,
        prompt_version=classifier.prompt_version,
        reasoning=result.reasoning,
        needs_review=result.needs_review,
        review_reason=result.review_reason,
        attempts=result.attempts,
        raw_output=result.raw_output,
    )
    for position, route in enumerate(result.routes):
        decision.routes.append(
            Route(
                position=position,
                department=route.department,
                intent=route.intent,
                priority=Priority(route.priority),
                confidence=route.confidence,
                suggested_action=route.suggested_action,
            )
        )
    session.add(decision)
    email.current_decision = decision
    email.status = EmailStatus.NEEDS_REVIEW if result.needs_review else EmailStatus.ROUTED
    session.flush()

    audit.record(
        session,
        actor=f"decision_engine:{model_name}",
        action="email.classified",
        entity_type="email",
        entity_id=email.id,
        data={
            "decision_id": str(decision.id),
            "routes": [
                {"department": r.department, "intent": r.intent, "confidence": r.confidence}
                for r in result.routes
            ],
            "needs_review": result.needs_review,
            "review_reason": result.review_reason,
            "attempts": result.attempts,
            "errors": result.errors,
        },
    )
    if email.status is EmailStatus.ROUTED and decision.routes:
        from flowpilot.config import get_settings
        from flowpilot.core.webhooks import enqueue_email_routed

        enqueue_email_routed(session, email, list(decision.routes), settings=get_settings())
    return decision
