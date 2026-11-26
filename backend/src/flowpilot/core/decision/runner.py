from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from flowpilot.core import audit
from flowpilot.core.decision.engine import (
    Classification,
    ClassificationDeferred,
    Classifier,
    decide,
)
from flowpilot.core.decision.prompt import EmailForDecision
from flowpilot.core.models import AuditEvent, Email, EmailStatus
from flowpilot.llm import LLMUnavailableError

DEFERRED_ACTION = "email.classification_deferred"


@dataclass
class ClassifyReport:
    routed: int = 0
    needs_review: int = 0
    deferred: int = 0
    # Model erişilemediği için kuyruk durdu: kalanlar sonraki çalıştırmada.
    unavailable: bool = False
    failed: list[str] = field(default_factory=list)


@dataclass
class _Fixed:
    """Ertelemeler tükenince önceden hesaplanmış kararı veren sınıflandırıcı."""

    result: Classification
    model_name: str
    prompt_version: str

    def __call__(self, email: EmailForDecision) -> Classification:
        return self.result


def _deferrals(session: Session, email_id: object) -> int:
    query = select(func.count()).where(
        AuditEvent.action == DEFERRED_ACTION,
        AuditEvent.entity_type == "email",
        AuditEvent.entity_id == str(email_id),
    )
    return session.scalar(query) or 0


def classify_pending(
    session_scope: Callable[[], AbstractContextManager[Session]],
    *,
    classifier: Classifier,
    limit: int | None = None,
    max_deferrals: int = 3,
) -> ClassifyReport:
    """`received` durumundaki e-postaları geliş sırasıyla sınıflandırır; her biri ayrı işlemde.

    Hata olursa o e-postanın işlemi geri alınır ve e-posta `received` kalır (sonra yeniden denenir).
    Karar ertelenirse (`ClassificationDeferred`) bir denetim olayı yazılır ve kuyruk sürer;
    `max_deferrals` ertelemeden sonra yedek kararla (insana) karar verilir.
    Veritabanı erişilemezse (`OperationalError`) hata yukarı çıkar: çağıran (işleyici) bekleyip
    yeniden dener; e-posta başına "hata" olarak yutulmaz.
    """
    with session_scope() as session:
        query = select(Email.id).where(Email.status == EmailStatus.RECEIVED)
        ids = list(session.scalars(query.order_by(Email.received_at).limit(limit)))

    report = ClassifyReport()
    for email_id in ids:
        try:
            with session_scope() as session:
                email = session.get_one(Email, email_id)
                decision = decide(session, email, classifier=classifier)
        except ClassificationDeferred as exc:
            # Kararın işlemi geri alındı; ertelemeyi ayrı işlemde kaydet ya da artık insana bırak.
            try:
                with session_scope() as session:
                    email = session.get_one(Email, email_id)
                    count = _deferrals(session, email_id)
                    if count < max_deferrals:
                        audit.record(
                            session,
                            actor="system",
                            action=DEFERRED_ACTION,
                            entity_type="email",
                            entity_id=email_id,
                            data={"attempt": count + 1, "reason": str(exc)},
                        )
                        decision = None
                    else:
                        fixed = _Fixed(
                            exc.fallback, classifier.model_name, classifier.prompt_version
                        )
                        decision = decide(session, email, classifier=fixed)
            except OperationalError:
                raise
            except Exception as inner:
                report.failed.append(f"{email_id}: {inner}")
                continue
            if decision is None:
                report.deferred += 1
                continue
        except LLMUnavailableError as exc:
            # Model erişilemez: kalanları denemenin anlamı yok; hepsi `received` kalır.
            report.unavailable = True
            report.failed.append(f"{email_id}: {exc} — kalan e-postalar sonraki çalıştırmaya kaldı")
            break
        except OperationalError:
            raise
        except Exception as exc:
            report.failed.append(f"{email_id}: {exc}")
            continue
        if decision.needs_review:
            report.needs_review += 1
        else:
            report.routed += 1
    return report
