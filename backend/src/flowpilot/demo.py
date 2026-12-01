"""Canlı demo: anlık görüntüden "demo verisini sıfırla" (ADR-022).

`build`: boş, ayrı bir veritabanında seed e-postalarını uçtan uca işler (sınıflandırma + ajanlar)
ve veri tablolarını JSON anlık görüntüsüne yazar. `reset`: veri tablolarını boşaltıp anlık
görüntüyü yükler; model çağrılmaz. İkisi de tabloları PostgreSQL kataloğundan okur ve satırları
PostgreSQL'in kendi JSON dönüşümüyle taşır: yeni bir departmanın tabloları kendiliğinden girer
(ADR-004), türler (enum, dizi, JSONB, uuid, numeric) Python'da yeniden yazılmaz.
"""

import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from flowpilot.core import audit
from flowpilot.core.storage import AttachmentStorage
from flowpilot.core.users import ensure_demo_users

SNAPSHOT_VERSION = 1
# Anlık görüntüye girmeyenler: göç sürümü, kullanıcılar (hesaplar ve oturumlar sıfırlamada
# kalır), işleyicinin posta kutusu konumu, posta kutuları ve gerçek pilot başvuruları.
EXCLUDED_TABLES = frozenset(
    {"alembic_version", "app_user", "mailbox_cursor", "mailbox", "pilot_application"}
)
# Eşzamanlı iki sıfırlama birbirini beklesin (işlem sonuna kadar tutulan danışma kilidi).
RESET_LOCK_KEY = 0x464C5044  # "FLPD"


class DemoError(RuntimeError):
    pass


class ResetInProgress(DemoError):
    """Başka bir sıfırlama sürüyor."""


@dataclass(frozen=True)
class ForeignKey:
    table: str
    columns: tuple[str, ...]
    parent: str
    nullable: bool


@dataclass(frozen=True)
class ResetReport:
    tables: int
    rows: int
    emails: int
    proposals: int
    attachments_restored: int
    attachments_missing: int


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def data_tables(session: Session) -> list[str]:
    rows = session.execute(
        text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")
    ).scalars()
    return [name for name in rows if name not in EXCLUDED_TABLES]


def _foreign_keys(session: Session) -> list[ForeignKey]:
    rows = session.execute(
        text(
            """
            SELECT c.conrelid::regclass::text AS child,
                   c.confrelid::regclass::text AS parent,
                   array_agg(a.attname ORDER BY k.ord) AS columns,
                   bool_and(NOT a.attnotnull) AS nullable
            FROM pg_constraint c
            CROSS JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS k(attnum, ord)
            JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.attnum
            WHERE c.contype = 'f' AND c.connamespace = 'public'::regnamespace
            GROUP BY c.oid, child, parent
            """
        )
    )
    return [
        ForeignKey(r.child.strip('"'), tuple(r.columns), r.parent.strip('"'), r.nullable)
        for r in rows
    ]


def _primary_key(session: Session, table: str) -> list[str]:
    return list(
        session.execute(
            text(
                """
                SELECT a.attname FROM pg_index i
                JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
                WHERE i.indrelid = CAST(:t AS regclass) AND i.indisprimary
                ORDER BY a.attnum
                """
            ),
            {"t": _quote(table)},
        ).scalars()
    )


def load_order(tables: list[str], keys: list[ForeignKey]) -> list[str]:
    """Yükleme sırası: yalnızca NOT NULL yabancı anahtarlara göre (ebeveyn önce). Boş
    bırakılabilir anahtarlar (döngüler, ör. email ↔ decision) sonradan `UPDATE` ile yazılır."""
    present = set(tables)
    parents: dict[str, set[str]] = {t: set() for t in tables}
    for key in keys:
        internal = key.table in present and key.parent in present and key.parent != key.table
        if internal and not key.nullable:
            parents[key.table].add(key.parent)
    order: list[str] = []
    ready = sorted(t for t, p in parents.items() if not p)
    while ready:
        table = ready.pop(0)
        order.append(table)
        for child, ps in parents.items():
            if table in ps:
                ps.discard(table)
                if not ps and child not in order and child not in ready:
                    ready.append(child)
        ready.sort()
    if len(order) != len(tables):
        stuck = sorted(set(tables) - set(order))
        raise DemoError(f"Zorunlu yabancı anahtarlarda döngü: {', '.join(stuck)}")
    return order


def export_snapshot(session: Session) -> dict[str, Any]:
    tables: dict[str, list[dict[str, Any]]] = {}
    for table in data_tables(session):
        rows = session.execute(
            text(f"SELECT coalesce(json_agg(t), '[]'::json) FROM {_quote(table)} t")
        ).scalar_one()
        tables[table] = rows
    return {
        "version": SNAPSHOT_VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "tables": tables,
    }


def _timestamp_columns(session: Session, table: str) -> list[str]:
    return list(
        session.execute(
            text(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' "
                "AND table_name = :t AND data_type = 'timestamp with time zone' "
                "ORDER BY ordinal_position"
            ),
            {"t": table},
        ).scalars()
    )


def _sync_sequences(session: Session, tables: list[str]) -> None:
    """Yüklenen satırlar kimlik verdiği için diziler en büyük kimliğe eşitlenir; yoksa sıradaki
    `INSERT` (ör. `demo.reset` denetim olayı) aynı kimliği alıp çakışırdı."""
    for table in tables:
        rows = session.execute(
            text(
                "SELECT column_name, pg_get_serial_sequence(CAST(:q AS text), column_name) AS seq "
                "FROM information_schema.columns WHERE table_schema = 'public' AND table_name = :t"
            ),
            {"q": _quote(table), "t": table},
        )
        for column, sequence in rows:
            if sequence is None:
                continue
            session.execute(
                text(
                    f"SELECT setval(CAST(:s AS regclass), "
                    f"coalesce((SELECT max({_quote(column)}) FROM {_quote(table)}), 0) + 1, false)"
                ),
                {"s": sequence},
            )


def shift_timestamps(session: Session, tables: list[str], since: datetime) -> None:
    """Bütün zaman damgalarını `since`'ten şimdiye kaydırır: demo hep taze görünür, aralar korunur.
    JSON içindeki tarihler (ör. teklif geçerliliği) ve `date` sütunları kaymaz."""
    for table in tables:
        columns = _timestamp_columns(session, table)
        if not columns:
            continue
        sets = ", ".join(f"{_quote(c)} = {_quote(c)} + (now() - :since)" for c in columns)
        session.execute(text(f"UPDATE {_quote(table)} SET {sets}"), {"since": since})


def import_snapshot(session: Session, snapshot: dict[str, Any]) -> int:
    """Veri tablolarını boşaltır ve anlık görüntüyü yükler (çağıranın işleminde)."""
    if snapshot.get("version") != SNAPSHOT_VERSION:
        raise DemoError(f"Desteklenmeyen anlık görüntü sürümü: {snapshot.get('version')}")
    tables = data_tables(session)
    data: dict[str, list[dict[str, Any]]] = snapshot["tables"]
    if unknown := sorted(set(data) - set(tables)):
        raise DemoError(f"Anlık görüntüde veritabanında olmayan tablolar: {', '.join(unknown)}")
    keys = _foreign_keys(session)

    session.execute(text(f"TRUNCATE {', '.join(_quote(t) for t in tables)} RESTART IDENTITY"))
    deferred = {
        t: [c for k in keys if k.table == t and k.nullable and k.parent in data for c in k.columns]
        for t in tables
    }
    total = 0
    for table in load_order(tables, keys):
        rows = data.get(table, [])
        if not rows:
            continue
        nulls = set(deferred[table])
        first = [{**r, **{c: None for c in nulls}} for r in rows] if nulls else rows
        session.execute(
            text(
                f"INSERT INTO {_quote(table)} "
                f"SELECT * FROM json_populate_recordset(NULL::{_quote(table)}, CAST(:rows AS json))"
            ),
            {"rows": json.dumps(first)},
        )
        total += len(rows)
    for table, columns in deferred.items():
        rows = data.get(table, [])
        if not columns or not rows:
            continue
        pk = _primary_key(session, table)
        if not pk:
            raise DemoError(f"{table}: birincil anahtar yok, ertelenen alanlar yazılamaz")
        sets = ", ".join(f"{_quote(c)} = s.{_quote(c)}" for c in dict.fromkeys(columns))
        match = " AND ".join(f"t.{_quote(c)} = s.{_quote(c)}" for c in pk)
        session.execute(
            text(
                f"UPDATE {_quote(table)} t SET {sets} FROM json_populate_recordset("
                f"NULL::{_quote(table)}, CAST(:rows AS json)) s WHERE {match}"
            ),
            {"rows": json.dumps(rows)},
        )
    _sync_sequences(session, tables)
    return total


def _seed_files(seed_dir: Path) -> dict[str, bytes]:
    """Seed eklerini SHA-256 ile eşler; metin eklerinde LF/CRLF farkını da kapsar."""
    by_hash: dict[str, bytes] = {}
    for p in sorted(seed_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() == ".json":
            continue
        raw = p.read_bytes()
        by_hash[sha256(raw).hexdigest()] = raw
        if p.suffix.lower() in (".csv", ".txt", ".eml"):
            lf = raw.replace(b"\r\n", b"\n")
            crlf = lf.replace(b"\n", b"\r\n")
            by_hash.setdefault(sha256(lf).hexdigest(), lf)
            by_hash.setdefault(sha256(crlf).hexdigest(), crlf)
    return by_hash


def restore_attachments(
    snapshot: dict[str, Any], storage: AttachmentStorage, seed_dir: Path
) -> tuple[int, int]:
    """Anlık görüntüdeki eklerin dosyalarını seed klasöründen depoya yazar (içerik adresli)."""
    files = _seed_files(seed_dir)
    restored = missing = 0
    for row in snapshot["tables"].get("attachment", []):
        data = files.get(row["sha256"])
        if data is None:
            missing += 1
            continue
        storage.put(row["storage_key"], data)
        restored += 1
    return restored, missing


def load_snapshot(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise DemoError(f"Demo anlık görüntüsü yok: {path} (önce `flowpilot demo build`)")
    return json.loads(path.read_text(encoding="utf-8"))


def reset(
    session: Session,
    *,
    snapshot: dict[str, Any],
    storage: AttachmentStorage,
    seed_dir: Path,
    demo_password: str,
    actor: str,
) -> ResetReport:
    """Demo verisini anlık görüntüye döndürür. Tek işlem: hata olursa hiçbir şey değişmez."""
    locked = session.execute(
        text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": RESET_LOCK_KEY}
    ).scalar_one()
    if not locked:
        raise ResetInProgress("Sıfırlama zaten sürüyor.")
    rows = import_snapshot(session, snapshot)
    if created := snapshot.get("created_at"):
        shift_timestamps(session, list(snapshot["tables"]), datetime.fromisoformat(created))
    restored, missing = restore_attachments(snapshot, storage, seed_dir)
    ensure_demo_users(session, demo_password)
    tables = snapshot["tables"]
    report = ResetReport(
        tables=len(tables),
        rows=rows,
        emails=len(tables.get("email", [])),
        proposals=len(tables.get("proposal", [])),
        attachments_restored=restored,
        attachments_missing=missing,
    )
    audit.record(
        session,
        actor=actor,
        action="demo.reset",
        entity_type="demo",
        entity_id="snapshot",
        data={
            "snapshot_created_at": snapshot.get("created_at"),
            "emails": report.emails,
            "proposals": report.proposals,
            "attachments_missing": missing,
        },
    )
    return report


def build(
    session_scope: Callable[[], AbstractContextManager[Session]],
    *,
    process: Callable[[], None],
) -> dict[str, Any]:
    """`process` boş veritabanında seed'i uçtan uca işler; sonra anlık görüntü alınır."""
    with session_scope() as session:
        if session.execute(text("SELECT count(*) FROM email")).scalar_one():
            raise DemoError("Anlık görüntü yalnızca boş bir veritabanında üretilir")
    process()
    with session_scope() as session:
        return export_snapshot(session)
