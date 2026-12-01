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
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from flowpilot.core.agent_runner import AgentReport, run_pending_agents
from flowpilot.core.crypto import SecretDecryptError, decrypt_secret
from flowpilot.core.decision.engine import Classifier
from flowpilot.core.decision.runner import ClassifyReport, classify_pending
from flowpilot.core.ingestion.runner import RunReport
from flowpilot.core.ingestion.service import ingest
from flowpilot.core.ingestion.sources.imap import ImapError, ImapMailbox, cursor_key
from flowpilot.core.models import Email, Mailbox, MailboxCursor
from flowpilot.core.outbound import OutboundReport
from flowpilot.core.registry import DepartmentRegistry
from flowpilot.core.storage import AttachmentStorage
from flowpilot.core.webhooks import WebhookReport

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


@dataclass(frozen=True)
class EnvMailboxConfig:
    host: str
    port: int
    username: str
    password: str = field(repr=False)
    folder: str


@dataclass(frozen=True)
class MailboxSpec:
    key: str
    source_name: str
    mailbox_id: UUID | None
    name: str
    host: str
    port: int
    username: str
    password: str | None = field(repr=False)
    password_error: str | None
    folder: str
    signature: tuple[Any, ...] = field(repr=False)


def mailbox_source_tag(mailbox_id: UUID) -> str:
    """`Email.source` (`String(32)`) için posta kutusuna özgü 17 karakterlik etiket."""
    return f"imap:{mailbox_id.hex[:12]}"


def load_mailbox_specs(
    session_scope: SessionScope,
    *,
    env_mailbox: EnvMailboxConfig | None,
    encryption_key: str,
    secret_key: str,
) -> list[MailboxSpec]:
    """Veritabanındaki etkin kutuları ve `.env` kutusunu `cursor_key` ile tekilleştirerek yükler."""
    specs_by_key: dict[str, MailboxSpec] = {}

    if (
        env_mailbox is not None
        and env_mailbox.host.strip()
        and env_mailbox.username.strip()
        and env_mailbox.password
    ):
        env_key = cursor_key(env_mailbox.host, env_mailbox.username, env_mailbox.folder)
        env_folder = env_mailbox.folder.strip() or "INBOX"
        env_host = env_mailbox.host.strip().lower()
        env_user = env_mailbox.username.strip()
        specs_by_key[env_key] = MailboxSpec(
            key=env_key,
            source_name="imap",
            mailbox_id=None,
            name=f"{env_user} (.env)",
            host=env_host,
            port=env_mailbox.port,
            username=env_user,
            password=env_mailbox.password,
            password_error=None,
            folder=env_folder,
            signature=(env_host, env_mailbox.port, env_user, env_mailbox.password, env_folder),
        )

    with session_scope() as session:
        rows = session.scalars(select(Mailbox).order_by(Mailbox.created_at, Mailbox.name)).all()
        for row in rows:
            key = cursor_key(row.host, row.username, row.folder)
            if not row.enabled:
                # Kapalı da olsa aynı cursor_key'e sahip .env kutusunu ezer.
                specs_by_key.pop(key, None)
                continue
            plain_password: str | None
            pw_error: str | None = None
            try:
                plain_password = decrypt_secret(
                    row.password_encrypted,
                    encryption_key=encryption_key,
                    secret_key=secret_key,
                )
            except SecretDecryptError as exc:
                plain_password = None
                pw_error = str(exc)
            # Aynı cursor_key varsa veritabanı (panel) ayarı `.env` ayarının önüne geçer.
            sig: tuple[Any, ...] = (
                (row.host, row.port, row.username, plain_password, row.folder)
                if plain_password is not None
                else (row.host, row.port, row.username, None, row.password_encrypted, row.folder)
            )
            specs_by_key[key] = MailboxSpec(
                key=key,
                source_name=mailbox_source_tag(row.id),
                mailbox_id=row.id,
                name=row.name,
                host=row.host,
                port=row.port,
                username=row.username,
                password=plain_password,
                password_error=pw_error,
                folder=row.folder,
                signature=sig,
            )

    return list(specs_by_key.values())


def _short_imap_error(exc: Exception) -> str:
    if isinstance(exc, TimeoutError):
        return "Sunucu yanıt vermedi (zaman aşımı)."
    if isinstance(exc, OSError) and not isinstance(exc, ImapError):
        return "Sunucuya ulaşılamadı."
    text = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
    if "AUTHENTICATIONFAILED" in text.upper() or "LOGIN" in text.upper():
        return "Kullanıcı adı veya uygulama şifresi hatalı."
    return text[:400]


def _record_mailbox_status(
    session_scope: SessionScope,
    mailbox_id: UUID | None,
    *,
    checked_at: datetime,
    success_at: datetime | None = None,
    error: str | None = None,
) -> None:
    if mailbox_id is None:
        return
    with session_scope() as session:
        row = session.get(Mailbox, mailbox_id)
        if row is None:
            return
        row.last_checked_at = checked_at
        if success_at is not None:
            row.last_success_at = success_at
            row.last_error = None
        else:
            row.last_error = error


@dataclass
class _ManagedMailbox:
    spec: MailboxSpec
    mailbox: ImapMailbox | None
    backoff: float = 5.0
    next_retry_at: float = 0.0
    reported_decrypt_error: bool = False


def run_multi_worker(
    *,
    load_specs: Callable[[], list[MailboxSpec]],
    session_scope: SessionScope,
    storage: AttachmentStorage,
    classifier: Classifier,
    registry: DepartmentRegistry,
    refresh_registry: Callable[[], DepartmentRegistry] | None = None,
    build_classifier: Callable[[DepartmentRegistry], Classifier] | None = None,
    process_outbound: Callable[[], OutboundReport] | None = None,
    process_webhooks: Callable[[], WebhookReport] | None = None,
    since_days: int | None = None,
    idle_seconds: float = 300.0,
    poll_seconds: float = 60.0,
    retry_seconds: float = 60.0,
    reload_seconds: float = 30.0,
    imap_timeout_seconds: float = 30.0,
    max_deferrals: int = 3,
    connect: Callable[[str, int], Any] | None = None,
    should_stop: Callable[[], bool] = lambda: False,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> None:
    """Birden çok posta kutusunu tek döngüde izler; yapılandırma değişikliklerini canlı alır."""
    managed: dict[str, _ManagedMailbox] = {}
    is_known = known_message_ids(session_scope)
    next_reload_at = 0.0
    db_backoff = 5.0
    logged_empty = False
    current_registry = registry
    current_classifier = classifier

    def close_all() -> None:
        for entry in managed.values():
            if entry.mailbox is not None:
                entry.mailbox.close()

    def build_mailbox(spec: MailboxSpec) -> ImapMailbox | None:
        if spec.password is None:
            return None
        load_cursor, save_cursor = cursor_store(session_scope, spec.key)
        return ImapMailbox(
            host=spec.host,
            port=spec.port,
            user=spec.username,
            password=spec.password,
            folder=spec.folder,
            since_days=since_days,
            timeout=imap_timeout_seconds,
            is_known=is_known,
            load_cursor=None if since_days else load_cursor,
            save_cursor=save_cursor,
            connect=connect,
            source_name=spec.source_name,
        )

    def sync_specs() -> None:
        nonlocal logged_empty
        specs = load_specs()
        wanted = {s.key: s for s in specs}

        for key in list(managed):
            if key not in wanted:
                entry = managed.pop(key)
                if entry.mailbox is not None:
                    entry.mailbox.close()
                log.info("Posta kutusu izlemeden çıkarıldı: %s", entry.spec.name)

        for key, spec in wanted.items():
            current = managed.get(key)
            if current is None:
                managed[key] = _ManagedMailbox(spec=spec, mailbox=build_mailbox(spec))
                log.info("Posta kutusu izlemeye eklendi: %s (%s)", spec.name, spec.folder)
            elif current.spec.signature != spec.signature:
                if current.mailbox is not None:
                    current.mailbox.close()
                managed[key] = _ManagedMailbox(spec=spec, mailbox=build_mailbox(spec))
                log.info("Posta kutusu yeniden bağlanacak: %s", spec.name)
            elif current.spec != spec:
                # Aynı bağlantı bilgileri (ör. .env -> DB taşıması): bağlantıyı kapatmadan güncelle.
                current.spec = spec
                if current.mailbox is not None:
                    current.mailbox.name = spec.source_name

        if not managed:
            if not logged_empty:
                log.info("İzlenecek posta kutusu yok; yeni kutu bekleniyor")
                logged_empty = True
        else:
            logged_empty = False

    try:
        while not should_stop():
            try:
                now_mono = monotonic()
                if now_mono >= next_reload_at:
                    sync_specs()
                    next_reload_at = now_mono + reload_seconds

                if not managed:
                    if process_outbound is not None:
                        out_report = process_outbound()
                        if out_report.did_work:
                            log.info(
                                "Giden kutusu: gönderildi %d · yeniden kuyrukta %d · hatalı %d",
                                out_report.sent,
                                out_report.requeued,
                                out_report.failed,
                            )
                    if process_webhooks is not None:
                        wh_report = process_webhooks()
                        if wh_report.did_work:
                            log.info(
                                "Webhook: gönderildi %d · yeniden kuyrukta %d · hatalı %d",
                                wh_report.sent,
                                wh_report.requeued,
                                wh_report.failed,
                            )
                    db_backoff = 5.0
                    if should_stop():
                        break
                    sleep(min(reload_seconds, poll_seconds))
                    continue

                started = monotonic()
                ingested_total = RunReport()
                for entry in list(managed.values()):
                    if should_stop():
                        break
                    spec = entry.spec
                    if entry.mailbox is None:
                        if not entry.reported_decrypt_error:
                            err = spec.password_error or "Şifre okunamadı, yeniden girin."
                            log.warning("Posta kutusu atlandı (%s): %s", spec.name, err)
                            _record_mailbox_status(
                                session_scope,
                                spec.mailbox_id,
                                checked_at=datetime.now(UTC),
                                error=err,
                            )
                            entry.reported_decrypt_error = True
                        continue

                    if monotonic() < entry.next_retry_at:
                        continue

                    checked_at = datetime.now(UTC)
                    try:
                        if not entry.mailbox.is_open:
                            entry.mailbox.open()
                            mode = (
                                "IDLE (anında)"
                                if entry.mailbox.supports_idle
                                else f"yoklama ({poll_seconds:.0f} sn)"
                            )
                            log.info(
                                "Posta kutusuna bağlanıldı (%s) · bekleme: %s", spec.name, mode
                            )
                        part = ingest_new(entry.mailbox, session_scope, storage)
                        ingested_total.created += part.created
                        ingested_total.duplicates += part.duplicates
                        ingested_total.failed.extend(part.failed)
                        entry.backoff = 5.0
                        entry.next_retry_at = 0.0
                        _record_mailbox_status(
                            session_scope,
                            spec.mailbox_id,
                            checked_at=checked_at,
                            success_at=datetime.now(UTC),
                        )
                    except OperationalError:
                        raise
                    except (ImapError, imaplib.IMAP4.error, OSError) as exc:
                        short_err = _short_imap_error(exc)
                        log.warning(
                            "Posta kutusu bağlantısı (%s): %s · %.0f sn sonra yeniden denenecek",
                            spec.name,
                            short_err,
                            entry.backoff,
                        )
                        entry.mailbox.close()
                        _record_mailbox_status(
                            session_scope,
                            spec.mailbox_id,
                            checked_at=checked_at,
                            error=short_err,
                        )
                        entry.next_retry_at = monotonic() + entry.backoff
                        entry.backoff = min(entry.backoff * 2, 300.0)

                if refresh_registry is not None:
                    latest_registry = refresh_registry()
                    if latest_registry is not current_registry:
                        current_registry = latest_registry
                        if build_classifier is not None:
                            current_classifier = build_classifier(current_registry)
                        log.info(
                            "Departman yapılandırması yenilendi (%d departman)",
                            len(current_registry),
                        )

                classify = classify_pending(
                    session_scope, classifier=current_classifier, max_deferrals=max_deferrals
                )
                agents = run_pending_agents(session_scope, registry=current_registry)
                if process_outbound is not None:
                    out_report = process_outbound()
                    if out_report.did_work:
                        log.info(
                            "Giden kutusu: gönderildi %d · yeniden kuyrukta %d · hatalı %d",
                            out_report.sent,
                            out_report.requeued,
                            out_report.failed,
                        )
                if process_webhooks is not None:
                    wh_report = process_webhooks()
                    if wh_report.did_work:
                        log.info(
                            "Webhook: gönderildi %d · yeniden kuyrukta %d · hatalı %d",
                            wh_report.sent,
                            wh_report.requeued,
                            wh_report.failed,
                        )
                report = CycleReport(ingested_total, classify, agents, monotonic() - started)
                _log_cycle(report)
                db_backoff = 5.0

                if should_stop():
                    break

                timeout = min(idle_seconds, reload_seconds)
                if report.needs_retry:
                    timeout = min(timeout, retry_seconds)
                    log.info("Model erişilemedi; %.0f sn sonra yeniden denenecek", timeout)
                now_mono = monotonic()
                for entry in managed.values():
                    if entry.next_retry_at > now_mono:
                        timeout = min(timeout, entry.next_retry_at - now_mono)
                timeout = max(0.05, timeout)

                open_boxes = [
                    e.mailbox
                    for e in managed.values()
                    if e.mailbox is not None and e.mailbox.is_open
                ]
                if len(open_boxes) == 1:
                    if open_boxes[0].wait(timeout, poll_seconds=min(poll_seconds, timeout)):
                        log.info("Yeni e-posta geldi")
                else:
                    sleep(min(poll_seconds, timeout))
            except OperationalError as exc:
                reason = str(exc.orig or exc).splitlines()[0]
                log.warning(
                    "Veritabanına ulaşılamıyor: %s · %.0f sn sonra yeniden denenecek",
                    reason,
                    db_backoff,
                )
                close_all()
                sleep(db_backoff)
                db_backoff = min(db_backoff * 2, 300.0)
    finally:
        close_all()
