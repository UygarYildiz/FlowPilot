"""Sürekli çalışan işleyici (ADR-017): posta kutusunu izler, gelen e-postayı uçtan uca işler.

Her turda: yeni e-postaları içeri al → bekleyenleri sınıflandır → açık rotalarda ajanları çalıştır.
Sonra posta kutusunda yeni e-posta bekler (IDLE; yoksa yoklama). Bekleme süresi dolunca da bir tur
atılır: model geçici olarak erişilemediği için `received` kalan e-postalar böylece yeniden denenir.
Posta kutusu ya da veritabanı bağlantısı koparsa artan aralıklarla yeniden dener; kaldığı yer
veritabanında saklandığı için yeniden başlatılınca kapalıyken gelen e-postaları da işler.
"""

import imaplib
import logging
import time
from collections.abc import Callable
from contextlib import AbstractContextManager, closing
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from flowpilot.core.agent_runner import AgentReport, run_pending_agents
from flowpilot.core.decision.engine import Classifier
from flowpilot.core.decision.runner import ClassifyReport, classify_pending
from flowpilot.core.ingestion.runner import RunReport
from flowpilot.core.ingestion.service import ingest
from flowpilot.core.ingestion.sources.imap import ImapError, ImapMailbox
from flowpilot.core.models import Email, MailboxCursor
from flowpilot.core.registry import DepartmentRegistry
from flowpilot.core.storage import AttachmentStorage

log = logging.getLogger("flowpilot.worker")

SessionScope = Callable[[], AbstractContextManager[Session]]


@dataclass
class CycleReport:
    ingest: RunReport
    classify: ClassifyReport
    agents: AgentReport
    seconds: float

    @property
    def needs_retry(self) -> bool:
        """Model erişilemediği için bekleyen iş var: uzun IDLE yerine kısa aralıkla yeniden dene."""
        return bool(self.classify.deferred or self.classify.unavailable or self.agents.unavailable)

    @property
    def did_work(self) -> bool:
        c = self.classify
        return bool(
            self.ingest.created
            or c.routed
            or c.needs_review
            or c.deferred
            or self.agents.succeeded
            or self.ingest.failed
            or c.failed
            or self.agents.failed
        )


def known_message_ids(session_scope: SessionScope) -> Callable[[str], bool]:
    def is_known(message_id: str) -> bool:
        with session_scope() as session:
            query = select(Email.id).where(Email.message_id == message_id).limit(1)
            return session.scalars(query).first() is not None

    return is_known


def cursor_store(
    session_scope: SessionScope, key: str
) -> tuple[Callable[[], tuple[str, int] | None], Callable[[str, int], None]]:
    """Posta kutusunda kalınan yeri `mailbox_cursor` tablosunda saklar."""

    def load() -> tuple[str, int] | None:
        with session_scope() as session:
            row = session.get(MailboxCursor, key)
            return (row.uidvalidity, row.last_uid) if row else None

    def save(uidvalidity: str, last_uid: int) -> None:
        with session_scope() as session:
            row = session.get(MailboxCursor, key)
            if row is None:
                row = MailboxCursor(key=key, uidvalidity=uidvalidity, last_uid=last_uid)
                session.add(row)
            row.uidvalidity, row.last_uid, row.updated_at = uidvalidity, last_uid, datetime.now(UTC)

    return load, save


def ingest_new(
    mailbox: ImapMailbox, session_scope: SessionScope, storage: AttachmentStorage
) -> RunReport:
    """Yeni e-postaları kaydeder. Veritabanı erişilemezse durur; o e-posta sonraki turda gelir."""
    report = RunReport()
    with closing(mailbox.fetch()) as emails:
        for incoming in emails:
            try:
                with session_scope() as session:
                    result = ingest(session, storage, incoming, source=mailbox.name)
            except OperationalError:
                raise
            except Exception as exc:  # bozuk e-posta: kaydet ve geç, diğerlerini engellemesin
                report.failed.append(f"{incoming.message_id or incoming.subject}: {exc}")
                continue
            if result.created:
                report.created += 1
            else:
                report.duplicates += 1
    report.failed.extend(mailbox.skipped)
    return report


def run_cycle(
    mailbox: ImapMailbox,
    *,
    session_scope: SessionScope,
    storage: AttachmentStorage,
    classifier: Classifier,
    registry: DepartmentRegistry,
    max_deferrals: int = 3,
) -> CycleReport:
    started = time.monotonic()
    ingested = ingest_new(mailbox, session_scope, storage)
    classify = classify_pending(session_scope, classifier=classifier, max_deferrals=max_deferrals)
    agents = run_pending_agents(session_scope, registry=registry)
    return CycleReport(ingested, classify, agents, time.monotonic() - started)


def _log_cycle(report: CycleReport) -> None:
    if not report.did_work:
        log.debug("Yeni iş yok")
        return
    c, a = report.classify, report.agents
    log.info(
        "Yeni e-posta: %d · yönlendirildi: %d · insan baksın: %d · ertelendi: %d · "
        "ajan: %d (öneri %d) · %.1f sn",
        report.ingest.created,
        c.routed,
        c.needs_review,
        c.deferred,
        a.succeeded,
        a.proposals,
        report.seconds,
    )
    for line in [*report.ingest.failed, *c.failed, *a.failed]:
        log.warning("  ! %s", line)


def run_worker(
    mailbox: ImapMailbox,
    *,
    session_scope: SessionScope,
    storage: AttachmentStorage,
    classifier: Classifier,
    registry: DepartmentRegistry,
    idle_seconds: float = 300.0,
    poll_seconds: float = 60.0,
    retry_seconds: float = 60.0,
    max_deferrals: int = 3,
    should_stop: Callable[[], bool] = lambda: False,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    backoff = 5.0
    while not should_stop():
        try:
            if not mailbox.is_open:
                mailbox.open()
                mode = (
                    "IDLE (anında)" if mailbox.supports_idle else f"yoklama ({poll_seconds:.0f} sn)"
                )
                log.info("Posta kutusuna bağlanıldı · bekleme: %s", mode)
            report = run_cycle(
                mailbox,
                session_scope=session_scope,
                storage=storage,
                classifier=classifier,
                registry=registry,
                max_deferrals=max_deferrals,
            )
            _log_cycle(report)
            backoff = 5.0
            if should_stop():
                break
            timeout = idle_seconds
            if report.needs_retry:
                timeout = min(idle_seconds, retry_seconds)
                log.info("Model erişilemedi; %.0f sn sonra yeniden denenecek", timeout)
            if mailbox.wait(timeout, poll_seconds=min(poll_seconds, timeout)):
                log.info("Yeni e-posta geldi")
        except OperationalError as exc:
            reason = str(exc.orig or exc).splitlines()[0]
            log.warning(
                "Veritabanına ulaşılamıyor: %s · %.0f sn sonra yeniden denenecek", reason, backoff
            )
            mailbox.close()
            sleep(backoff)
            backoff = min(backoff * 2, 300.0)
        except (ImapError, imaplib.IMAP4.error, OSError) as exc:
            log.warning(
                "Posta kutusu bağlantısı: %s · %.0f sn sonra yeniden denenecek", exc, backoff
            )
            mailbox.close()
            sleep(backoff)
            backoff = min(backoff * 2, 300.0)
    mailbox.close()
