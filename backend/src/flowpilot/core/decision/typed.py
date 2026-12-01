"""Karar modeliyle (Clef / Jev) sınıflandırma.

Generatif yoldan farkı: model yalnızca izinli cevaplara olasılık verir, geçersiz cevap üretemez.
Sorular kayıt defterinden ve şirket profilinden kurulur:
    act.<departman>     noul   — "Bu departmanın bu e-postada yapması gereken bir iş var mı?"
    intent.<departman>  choice — departmanın intent'lerinden hangisi?
    priority            score  — düşük / normal / yüksek / acil
Bir departman p(act) ≥ 0,5 ise rota olur; rotanın güveni p(act)'tır.
typed-v3: act yerine `primary` (choice) + `also.<departman>` (noul); p(act) bunlardan hesaplanır.
İnsan incelemesi: rotası olan bir departmanın güveni eşiğin altındaysa, rotası olmayan bir
departman "belki"yse (p ≥ 1 − eşik) ya da hiçbir departman çıkmadıysa.
"""

from dataclasses import dataclass
from typing import Any

from flowpilot.core.decision.engine import Classification
from flowpilot.core.decision.prompt import EmailForDecision, build_user_prompt, genitive_tr
from flowpilot.core.decision.schema import ModelRoute, PriorityValue
from flowpilot.core.registry import UNKNOWN, CompanyProfile, DepartmentRegistry
from flowpilot.llm import LLMError
from flowpilot.llm.decision_model import DecisionModelClient

PROMPT_VERSION = "typed-v2"
# typed-v3: önce "asıl departman hangisi?" (tek seçim), sonra departman başına "ayrıca iş var mı?".
# P(departman) = P(asıl) + (1 − P(asıl)) · P(ayrıca); sonrası (rota, eşik, inceleme) v2 ile aynı.
PROMPT_VERSIONS = ("typed-v2", "typed-v3")
NO_DEPARTMENT = "none"

_FALLBACK_COMPANY = CompanyProfile(name="Şirket")

ROUTE_CUTOFF = 0.5
PRIORITY_LEVELS: tuple[PriorityValue, ...] = ("low", "normal", "high", "urgent")
PRIORITY_CRITERIA = [
    "Low: informational only, no action needed soon",
    "Normal: routine business work",
    "High: near deadline, complaint, or money at risk",
    "Urgent: needs action today (production stop, urgent delivery)",
]


def _format_domains(domains: tuple[str, ...]) -> str:
    return ", ".join(f"@{d.lstrip('@')}" for d in domains if d.strip())


def build_company_context(company: CompanyProfile) -> str:
    """E-postanın kime geldiğini, şirketin işini ve iç alan adlarını özetleyen bağlam metni."""
    parts = [f"Bu e-postayı {company.name} aldı."]
    if company.description.strip():
        parts.append(company.description.strip())
    domains = _format_domains(company.internal_domains)
    if domains:
        parts.append(
            f"{domains} adresleri {genitive_tr(company.effective_short_name)} kendi çalışanlarıdır."
        )
    return " ".join(parts)


def build_direction_hint(company: CompanyProfile) -> str:
    short = company.effective_short_name
    return (
        f"Remember the direction of trade: a sender who buys from {short} (orders, order changes, "
        f"price or catalogue requests for {short} products) is a CUSTOMER; a sender who sells to "
        f"{short} (quotes, price lists, invoices for what {short} bought) is a SUPPLIER."
    )


def build_sender_roles(company: CompanyProfile) -> dict[str, str]:
    short = company.effective_short_name
    display = company.display_name
    article = "An" if display[:1].lower() in {"a", "e", "i", "o", "u"} else "A"
    domains = _format_domains(company.internal_domains)
    internal = (
        f"{article} {display} employee ({domains})" if domains else f"{article} {display} employee"
    )
    return {
        "supplier": f"A company that sells goods or services to {short}, or wants to",
        "customer": f"A company that buys {short} products, or wants to",
        "carrier": "A shipping, cargo, freight forwarding or customs company",
        "internal": internal,
        "other": "Anyone else: newsletters, ads, banks, job applicants, automated messages",
    }


def build_questions(
    registry: DepartmentRegistry, version: str = PROMPT_VERSION
) -> dict[str, dict[str, Any]]:
    if version not in PROMPT_VERSIONS:
        raise ValueError(f"Bilinmeyen soru sürümü: {version}")
    company = registry.company or _FALLBACK_COMPANY
    display = company.display_name
    direction_hint = build_direction_hint(company)
    questions: dict[str, dict[str, Any]] = {
        "sender_role": {
            "type": "choice",
            "instructions": f"Who is the sender of this email, from {display}'s point of view?",
            "criteria": build_sender_roles(company),
        }
    }
    if version == "typed-v3":
        questions["primary"] = {
            "type": "choice",
            "instructions": (
                f"Which department of {display} is mainly responsible for acting on this "
                f"email? Choose none if no department needs to act. {direction_hint}"
            ),
            "criteria": {
                **{d.key: f"{d.name}: {d.description}" for d in registry},
                NO_DEPARTMENT: "No department needs to act (ads, newsletters, spam, job "
                "applications, misdirected or automated messages)",
            },
        }
    for department in registry:
        if version == "typed-v3":
            questions[f"also.{department.key}"] = {
                "type": "noul",
                "instructions": (
                    f"Besides the email's main department, does the {department.name} department "
                    f"ALSO have its own work to do on this email? {department.name} handles: "
                    f"{department.description} Answer no if {department.name} is itself the main "
                    "department, or would only be informed."
                ),
            }
        else:
            questions[f"act.{department.key}"] = {
                "type": "noul",
                "instructions": (
                    f"Does the {department.name} department of {display} need to take "
                    f"action on this email? {department.name} handles: {department.description} "
                    "Answer yes only if this department must do some work; being copied for "
                    f"information is not enough. {direction_hint}"
                ),
            }
        questions[f"intent.{department.key}"] = {
            "type": "choice",
            "instructions": (
                f"Assuming the {department.name} department handles this email, "
                "what kind of email is it for them?"
            ),
            "criteria": {intent.key: intent.description for intent in department.intents},
        }
    questions["priority"] = {
        "type": "score",
        "instructions": "How urgent is this email for the company?",
        "criteria": PRIORITY_CRITERIA,
    }
    return questions


@dataclass
class DecisionModelClassifier:
    client: DecisionModelClient
    registry: DepartmentRegistry
    model_name: str
    threshold: float = 0.75
    prompt_version: str = PROMPT_VERSION

    def __call__(self, email: EmailForDecision) -> Classification:
        company = self.registry.company or _FALLBACK_COMPANY
        state = f"{build_company_context(company)}\n\n{build_user_prompt(email)}"
        try:
            questions = build_questions(self.registry, self.prompt_version)
            answers = self.client.ask(state=state, questions=questions)
            if self.prompt_version == "typed-v3":
                _, primary = answers.choice("primary")
                act = {}
                for d in self.registry:
                    main = primary.get(d.key, 0.0)
                    act[d.key] = main + (1 - main) * answers.noul(f"also.{d.key}")
            else:
                act = {d.key: answers.noul(f"act.{d.key}") for d in self.registry}
            intents = {d.key: answers.choice(f"intent.{d.key}") for d in self.registry}
            priority_score, _ = answers.score("priority")
        except LLMError as exc:
            # Karar modeli geçersiz cevap üretemez; bu ancak API sözleşmesi bozulursa olur.
            return Classification(
                routes=[],
                reasoning="",
                needs_review=True,
                review_reason=f"karar modeli cevabı okunamadı: {exc}",
                attempts=1,
                errors=[str(exc)],
            )

        priority = PRIORITY_LEVELS[min(max(round(priority_score), 0), len(PRIORITY_LEVELS) - 1)]
        routed = sorted((key for key, p in act.items() if p >= ROUTE_CUTOFF), key=lambda k: -act[k])
        routes = [
            ModelRoute(
                department=key,
                intent=intents[key][0],
                priority=priority,
                confidence=round(act[key], 4),
                suggested_action="",
            )
            for key in routed
        ]

        review = []
        if not routes:
            top = max(act.values(), default=0.0)
            routes = [
                ModelRoute(
                    department=UNKNOWN,
                    intent=None,
                    priority="low",
                    confidence=round(1 - top, 4),
                    suggested_action="",
                )
            ]
            review.append("hiçbir departmanla eşleşmedi")
        if low := [
            r.department
            for r in routes
            if r.department != UNKNOWN and r.confidence < self.threshold
        ]:
            review.append(f"güven eşiğin ({self.threshold}) altında: {', '.join(low)}")
        if maybe := [k for k, p in act.items() if k not in routed and p >= 1 - self.threshold]:
            review.append(f"belirsiz departman: {', '.join(maybe)}")

        names = {d.key: d.name for d in self.registry}
        reasoning = "Departman olasılıkları: " + ", ".join(
            f"{names[k]} %{round(p * 100)}" for k, p in sorted(act.items(), key=lambda kv: -kv[1])
        )
        return Classification(
            routes=routes,
            reasoning=reasoning,
            needs_review=bool(review),
            review_reason="; ".join(review) or None,
            attempts=1,
            raw_output={
                "act": act,
                "intents": {k: {"choice": c, "probabilities": p} for k, (c, p) in intents.items()},
                "priority_score": priority_score,
                "sender_role": answers.choice("sender_role")[0]
                if "sender_role" in answers.answers
                else None,
            },
        )
