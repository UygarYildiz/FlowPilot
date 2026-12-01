"""Komut satırı.

    uv run flowpilot ingest seed | imap        e-postaları içeri al
    uv run flowpilot classify [--limit N]      bekleyen e-postaları Decision Engine'den geçir
    uv run flowpilot eval routing [--limit N]  yönlendirme değerlendirmesi (rapor: evals/results/)
    uv run flowpilot users demo                demo panel kullanıcılarını oluştur/güncelle
    uv run flowpilot worker                    posta kutusunu izle, gelen e-postayı uçtan uca işle
    uv run flowpilot latency                   gelişten yönlendirmeye/öneriye süre (kriter 10)
    uv run flowpilot demo build                demo anlık görüntüsünü ayrı bir veritabanında üret
    uv run flowpilot demo reset --yes          veritabanını demo anlık görüntüsüne döndür (siler!)

Sınıflandırma motoru `FLOWPILOT_DECISION_ENGINE` ile seçilir (llm | clef); llm için sağlayıcı
`FLOWPILOT_LLM_PROVIDER` (fake | gemini).
"""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from flowpilot.bootstrap import (
    get_registry_from_scope,
    get_template_registry,
    invalidate_registry_cache,
)
from flowpilot.config import Settings, get_settings
from flowpilot.core.db import session_scope
from flowpilot.core.decision.runner import classify_pending
from flowpilot.core.ingestion.runner import run_source
from flowpilot.core.ingestion.sources.imap import ImapSource
from flowpilot.core.ingestion.sources.seed import SeedSource
from flowpilot.core.ingestion.types import EmailSource
from flowpilot.core.storage import LocalStorage
from flowpilot.core.users import ensure_demo_users
from flowpilot.decision_setup import build_classifier
from flowpilot.evals import routing

EVALS_DIR = Path("evals")


def _ingest(args: argparse.Namespace, settings: Settings, parser: argparse.ArgumentParser) -> int:
    source: EmailSource
    if args.source == "seed":
        source = SeedSource(args.dir or settings.seed_dir)
    else:
        _require_imap(settings, parser)
        source = ImapSource(
            host=settings.imap_host,
            port=settings.imap_port,
            user=settings.imap_user,
            password=settings.imap_password,
            folder=settings.imap_folder,
            since_days=args.since_days,
        )
    report = run_source(source, session_scope, LocalStorage(settings.storage_dir))
    print(
        f"Yeni: {report.created}  Tekrar (atlandı): {report.duplicates}  Hata: {len(report.failed)}"
    )
    for line in report.failed:
        print(f"  ! {line}")
    return 1 if report.failed else 0


def _classify(args: argparse.Namespace, settings: Settings) -> int:
    classifier = build_classifier(settings, get_registry_from_scope(session_scope))
    report = classify_pending(
        session_scope,
        classifier=classifier,
        limit=args.limit,
        max_deferrals=settings.classify_max_deferrals,
    )
    print(
        f"Model: {classifier.model_name}  Yönlendirildi: {report.routed}  "
        f"Manuel inceleme: {report.needs_review}  Ertelendi: {report.deferred}  "
        f"Hata: {len(report.failed)}"
    )
    for line in report.failed:
        print(f"  ! {line}")
    return 1 if report.failed else 0


def _agents(args: argparse.Namespace) -> int:
    from flowpilot.core.agent_runner import run_pending_agents

    report = run_pending_agents(
        session_scope, registry=get_registry_from_scope(session_scope), limit=args.limit
    )
    print(
        f"Ajan çalıştı: {report.succeeded}  Yeni öneri: {report.proposals}  "
        f"Hata: {len(report.failed)}"
    )
    for line in report.failed:
        print(f"  ! {line}")
    return 1 if report.failed else 0


def _eval_extraction(args: argparse.Namespace, settings: Settings) -> int:
    from flowpilot.evals import extraction
    from flowpilot.llm.factory import build_llm

    settings = settings.model_copy(update={"llm_max_wait_seconds": None})  # ölçüm sabırlı bekler
    dataset = Path(args.dataset)
    rows = extraction.load(dataset)[: args.limit]
    llm, model_name = build_llm(settings)

    def progress(index: int, result: extraction.DocResult) -> None:
        wrong = [f.field for f in result.fields if not f.correct]
        mark = "✓" if result.is_quote_correct and not wrong and not result.error else "✗"
        detail = result.error or (", ".join(wrong) if wrong else "")
        print(f"[{index}/{len(rows)}] {mark} {result.id} ({result.layout}) {detail}", flush=True)

    results = extraction.run(rows, dataset.parent / "documents", llm=llm, progress=progress)
    summary = extraction.summarize(results)
    meta = extraction.meta_for(model_name, dataset)
    path = extraction.write_report(EVALS_DIR / "results", summary, results, meta)
    print(extraction.render_markdown(summary, results, meta).split("## Tuzaklı")[0])
    print(f"Rapor: {path}")
    return 0


def _eval_routing(args: argparse.Namespace, settings: Settings) -> int:
    settings = settings.model_copy(update={"llm_max_wait_seconds": None})  # ölçüm sabırlı bekler
    dataset = Path(args.dataset)
    cases = routing.filter_split(routing.load_cases(dataset, Path(settings.seed_dir)), args.split)
    cases = cases[: args.limit]
    # Değerlendirme koddaki Atlas şablonunu kullanır; DB'deki düzenlemelerden etkilenmez.
    classifier = build_classifier(
        settings, get_template_registry(with_agents=False), engine=args.engine
    )

    def progress(index: int, result: routing.CaseResult) -> None:
        mark = "✓" if result.department_correct else "✗"
        review = " (inceleme)" if result.needs_review else ""
        print(f"[{index}/{len(cases)}] {mark} {result.id}: {result.predicted}{review}", flush=True)

    results = routing.run(cases, classifier=classifier, progress=progress)
    summary = routing.summarize(results)
    meta = {
        "model": classifier.model_name,
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "dataset": dataset.as_posix(),
        "prompt_version": classifier.prompt_version,
        "threshold": settings.decision_threshold,
        "split": args.split,
    }
    path = routing.write_report(EVALS_DIR / "results", summary, results, meta)
    print(routing.render_markdown(summary, [], meta).split("## Hatalar")[0])
    print(f"Rapor: {path}")
    return 0


def _require_imap(settings: Settings, parser: argparse.ArgumentParser) -> None:
    if not (settings.imap_host and settings.imap_user and settings.imap_password):
        parser.error("IMAP için FLOWPILOT_IMAP_HOST / _USER / _PASSWORD ayarlanmalı (backend/.env)")


def _worker(args: argparse.Namespace, settings: Settings, parser: argparse.ArgumentParser) -> int:
    import logging

    from flowpilot.core.outbound import process_outbound_queue
    from flowpilot.core.webhooks import process_webhook_queue, validate_webhook_settings
    from flowpilot.worker import EnvMailboxConfig, load_mailbox_specs, run_multi_worker

    if settings.demo_mode:
        # ADR-022: demo verisi sıfırlanırken gerçek posta işlemek yarış ve veri karışması demek.
        print("! Demo modunda (FLOWPILOT_DEMO_MODE=true) işleyici çalıştırılmaz.")
        return 1
    try:
        settings.validate_outbound_config()
        validate_webhook_settings(settings)
    except ValueError as exc:
        print(f"! {exc}")
        return 1
    logging.basicConfig(
        stream=sys.stdout,  # main() stdout'u UTF-8 yapar; stderr Windows'ta Türkçeyi bozar
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(message)s",
        datefmt="%H:%M:%S",
    )
    for noisy in ("httpx", "httpcore", "google_genai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    env_mailbox = (
        EnvMailboxConfig(
            host=settings.imap_host,
            port=settings.imap_port,
            username=settings.imap_user,
            password=settings.imap_password,
            folder=settings.imap_folder,
        )
        if (settings.imap_host and settings.imap_user and settings.imap_password)
        else None
    )
    registry = get_registry_from_scope(session_scope)
    classifier = build_classifier(settings, registry)
    scope = f"son {args.since_days} gün" if args.since_days else "yalnızca bundan sonra gelenler"
    logging.getLogger("flowpilot.worker").info(
        "İşleyici başladı · %s · model %s (durdurmak için Ctrl+C)",
        scope,
        classifier.model_name,
    )
    try:
        run_multi_worker(
            load_specs=lambda: load_mailbox_specs(
                session_scope,
                env_mailbox=env_mailbox,
                encryption_key=settings.encryption_key,
                secret_key=settings.secret_key,
            ),
            session_scope=session_scope,
            storage=LocalStorage(settings.storage_dir),
            classifier=classifier,
            registry=registry,
            refresh_registry=lambda: get_registry_from_scope(session_scope),
            build_classifier=lambda reg: build_classifier(settings, reg),
            process_outbound=lambda: process_outbound_queue(session_scope, settings=settings),
            process_webhooks=lambda: process_webhook_queue(session_scope, settings=settings),
            since_days=args.since_days,
            idle_seconds=settings.imap_idle_seconds,
            poll_seconds=settings.imap_poll_seconds,
            retry_seconds=settings.worker_retry_seconds,
            reload_seconds=settings.worker_reload_seconds,
            imap_timeout_seconds=settings.imap_timeout_seconds,
            max_deferrals=settings.classify_max_deferrals,
        )
    except KeyboardInterrupt:
        print("İşleyici durduruldu.")
    return 0


def _latency(args: argparse.Namespace) -> int:
    from flowpilot.evals import latency

    with session_scope() as session:
        rows = latency.collect(session, source=args.source)
    print(latency.render(rows))
    return 0


def _users_demo(settings: Settings) -> int:
    with session_scope() as session:
        emails = ensure_demo_users(session, settings.demo_password)
    print("Demo kullanıcıları hazır (şifre: FLOWPILOT_DEMO_PASSWORD):")
    for email in emails:
        print(f"  {email}")
    return 0


def _demo_build(settings: Settings) -> int:
    from functools import partial

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, make_url
    from sqlalchemy import text as sql

    from flowpilot import demo
    from flowpilot.core.agent_runner import run_pending_agents
    from flowpilot.core.storage import MemoryStorage

    url = make_url(settings.demo_build_database_url)
    if url.database == make_url(settings.database_url).database:
        print("! demo_build_database_url ana veritabanıyla aynı olamaz (baştan silinir).")
        return 1
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        if not conn.scalar(
            sql("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}
        ):
            conn.execute(sql(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(sql("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    backend = Path(__file__).resolve().parents[2]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False))
    command.upgrade(config, "head")
    scope = partial(session_scope, engine)

    def process() -> None:
        ingested = run_source(SeedSource(settings.seed_dir), scope, MemoryStorage())
        registry = get_registry_from_scope(scope)
        classified = classify_pending(
            scope,
            classifier=build_classifier(settings, registry),
            max_deferrals=settings.classify_max_deferrals,
        )
        agents = run_pending_agents(scope, registry=registry)
        print(
            f"Seed: {ingested.created} e-posta · yönlendirildi {classified.routed}, "
            f"inceleme {classified.needs_review}, ertelendi {classified.deferred} · "
            f"ajan {agents.succeeded}, öneri {agents.proposals}"
        )
        failed = [*ingested.failed, *classified.failed, *agents.failed]
        if failed or classified.deferred:
            raise demo.DemoError("Seed tam işlenemedi: " + "; ".join(failed or ["ertelenen var"]))

    snapshot = demo.build(scope, process=process)
    engine.dispose()
    path = Path(settings.demo_snapshot)
    path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    rows = sum(len(r) for r in snapshot["tables"].values())
    print(f"Anlık görüntü: {path} ({len(snapshot['tables'])} tablo, {rows} satır)")
    return 0


def _demo_reset(args: argparse.Namespace, settings: Settings) -> int:
    from flowpilot import demo

    if not args.yes:
        print("! Bu komut veritabanındaki bütün e-postaları ve kayıtları siler. Onay: --yes")
        return 1
    snapshot = demo.load_snapshot(Path(settings.demo_snapshot))
    with session_scope() as session:
        report = demo.reset(
            session,
            snapshot=snapshot,
            storage=LocalStorage(settings.storage_dir),
            seed_dir=Path(settings.seed_dir),
            demo_password=settings.demo_password,
            actor="cli",
        )
    invalidate_registry_cache()
    print(
        f"Demo sıfırlandı: {report.emails} e-posta, {report.proposals} öneri, "
        f"{report.attachments_restored} ek dosyası ({report.attachments_missing} eksik)"
    )
    return 1 if report.attachments_missing else 0


def _eval_rescore(args: argparse.Namespace) -> int:
    """Kaydedilmiş raporları yeniden çalıştırmadan bir yarıda puanlar ve yan yana gösterir."""
    keys = [
        ("department_accuracy", "Departman doğruluğu"),
        ("auto_routed_error_rate", "Otomatik yönlendirilenlerde hata"),
        ("procurement_intent", "Procurement intent"),
        ("intent_accuracy_all", "Tüm intent"),
        ("multi_department_recall", "Çok departmanlı geri çağırma"),
        ("review_rate", "Manuel inceleme"),
    ]
    rows = []
    for report in args.reports:
        meta, results = routing.load_results(Path(report))
        subset = routing.filter_split(results, args.split)
        summary = routing.summarize(subset)
        rows.append((f"{meta['model']} ({meta['prompt_version']})", len(subset), summary))
    print(f"| Ölçüt ({args.split}) | " + " | ".join(f"{n} [{c}]" for n, c, _ in rows) + " |")
    print("|---|" + "---|" * len(rows))
    for key, label in keys:
        cells = [routing.percent(s[key]) for _, _, s in rows]
        print(f"| {label} | " + " | ".join(cells) + " |")
    medians = [s.get("median_seconds") for _, _, s in rows]
    print("| Ortanca süre | " + " | ".join(f"{m:.2f} sn" if m else "—" for m in medians) + " |")
    return 0


def main(argv: list[str] | None = None) -> int:
    # Windows konsolunda Türkçe karakterler bozulmasın.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    parser = argparse.ArgumentParser(prog="flowpilot")
    commands = parser.add_subparsers(dest="command", required=True)

    ingest = commands.add_parser("ingest", help="E-postaları içeri al")
    sources = ingest.add_subparsers(dest="source", required=True)
    seed = sources.add_parser("seed", help="Kurgusal şirketin e-postaları")
    seed.add_argument("--dir", default=None, help="Seed klasörü (varsayılan: ayarlardaki seed_dir)")
    imap = sources.add_parser("imap", help="IMAP posta kutusu (salt-okunur)")
    imap.add_argument("--since-days", type=int, default=7)

    classify = commands.add_parser("classify", help="Bekleyen e-postaları sınıflandır")
    classify.add_argument("--limit", type=int, default=None)

    agents = commands.add_parser("agents", help="Açık rotalarda departman ajanlarını çalıştır")
    agents.add_argument("--limit", type=int, default=None)

    evaluate = commands.add_parser("eval", help="Değerlendirme çalıştır")
    suites = evaluate.add_subparsers(dest="suite", required=True)
    routing_parser = suites.add_parser("routing", help="Yönlendirme doğruluğu")
    routing_parser.add_argument("--dataset", default=str(EVALS_DIR / "routing" / "dataset.jsonl"))
    routing_parser.add_argument("--limit", type=int, default=None)
    routing_parser.add_argument(
        "--split", choices=["all", "dev", "test"], default="all", help="Geliştirme/test yarısı"
    )
    routing_parser.add_argument(
        "--engine",
        choices=["llm", "clef", "subq", "cascade"],
        default=None,
        help="Varsayılan: ayarlardaki motor",
    )

    extraction_parser = suites.add_parser("extraction", help="Teklif çıkarma doğruluğu")
    extraction_parser.add_argument(
        "--dataset", default=str(EVALS_DIR / "extraction" / "dataset.jsonl")
    )
    extraction_parser.add_argument("--limit", type=int, default=None)

    rescore = suites.add_parser("rescore", help="Kayıtlı raporları bir yarıda karşılaştır")
    rescore.add_argument("reports", nargs="+", help="evals/results/*.json")
    rescore.add_argument("--split", choices=["all", "dev", "test"], default="test")

    users = commands.add_parser("users", help="Panel kullanıcıları")
    users_commands = users.add_subparsers(dest="users_command", required=True)
    users_commands.add_parser("demo", help="Demo kullanıcılarını oluştur/güncelle")

    worker = commands.add_parser("worker", help="Posta kutusunu izle; gelen e-postayı işle")
    worker.add_argument(
        "--since-days",
        type=int,
        default=None,
        help="Kutudaki son N günü de işle (varsayılan: yalnızca bundan sonra gelenler)",
    )
    worker.add_argument("-v", "--verbose", action="store_true")

    latency_parser = commands.add_parser("latency", help="Gelişten öneriye süre (kriter 10)")
    latency_parser.add_argument("--source", default="imap")

    demo_parser = commands.add_parser("demo", help="Canlı demo verisi (ADR-022)")
    demo_commands = demo_parser.add_subparsers(dest="demo_command", required=True)
    demo_commands.add_parser(
        "build", help="Anlık görüntüyü ayrı veritabanında üret (model çağırır)"
    )
    reset_parser = demo_commands.add_parser("reset", help="Veritabanını anlık görüntüye döndür")
    reset_parser.add_argument("--yes", action="store_true", help="Silmeyi onayla")

    args = parser.parse_args(argv)
    settings = get_settings()
    if args.command == "ingest":
        return _ingest(args, settings, parser)
    if args.command == "classify":
        return _classify(args, settings)
    if args.command == "agents":
        return _agents(args)
    if args.command == "worker":
        return _worker(args, settings, parser)
    if args.command == "latency":
        return _latency(args)
    if args.command == "users":
        return _users_demo(settings)
    if args.command == "demo":
        return (
            _demo_build(settings) if args.demo_command == "build" else _demo_reset(args, settings)
        )
    if args.suite == "rescore":
        return _eval_rescore(args)
    if args.suite == "extraction":
        return _eval_extraction(args, settings)
    return _eval_routing(args, settings)


if __name__ == "__main__":
    raise SystemExit(main())
