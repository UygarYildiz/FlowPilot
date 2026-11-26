"""Çoklu posta kutusu işleyicisi, canlı yeniden yükleme ve IMAP UTF-7 klasör testleri."""

from __future__ import annotations

import imaplib
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_decision_engine import ScriptedLLM, _decision, route
from test_proposals import Applier, ScriptedAgent, make_department, make_registry, note
from test_worker import FakeConn, _raw

from flowpilot.core.crypto import encrypt_secret
from flowpilot.core.decision.engine import LLMClassifier
from flowpilot.core.ingestion.sources.imap import (
    ImapMailbox,
    encode_imap_utf7,
    format_imap_folder,
)
from flowpilot.core.ingestion.sources.imap import (
    test_connection as imap_test_connection,
)
from flowpilot.core.models import Email, EmailStatus, Mailbox
from flowpilot.core.storage import MemoryStorage
from flowpilot.worker import (
    EnvMailboxConfig,
    load_mailbox_specs,
    mailbox_source_tag,
    run_multi_worker,
)


class _AuthFailConn(FakeConn):
    def login(self, user: str, password: str) -> tuple[str, list[bytes]]:
        raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")


def _scope(session: Session):
    @contextmanager
    def scope() -> Iterator[Session]:
        with session.begin_nested():
            yield session

    return scope


def _classifier_and_registry() -> tuple[LLMClassifier, Any]:
    registry = make_registry(make_department(ScriptedAgent([note()]), Applier()))
    llm = ScriptedLLM(_decision(route("test_dept", "note_it", 0.95)))
    return LLMClassifier(llm, registry, "m"), registry


# ---------- IMAP değiştirilmiş UTF-7 ve tırnaklama ----------


def test_imap_utf7_and_folder_quoting() -> None:
    assert format_imap_folder("INBOX") == "INBOX"
    assert encode_imap_utf7("Satın Alma") == "Sat&ATE-n Alma"
    assert format_imap_folder("Satın Alma") == '"Sat&ATE-n Alma"'
    assert encode_imap_utf7("[Gmail]/Tüm Postalar") == "[Gmail]/T&APw-m Postalar"
    assert format_imap_folder("[Gmail]/Tüm Postalar") == '"[Gmail]/T&APw-m Postalar"'
    assert format_imap_folder("Arge & Alım") == '"Arge &- Al&ATE-m"'

    conn = FakeConn({1: _raw(1)})
    res = imap_test_connection(
        host="imap.gmail.com",
        username="u@gmail.com",
        password="pw",
        folder="Satın Alma",
        connect=lambda h, p: conn,
    )
    assert res.ok is True
    assert ("SELECT", '"Sat&ATE-n Alma"', True) in conn.commands


# ---------- .env + DB birlikte ve cursor_key tekilleştirme ----------


def test_load_mailbox_specs_deduplicates_and_handles_bad_key(session: Session) -> None:
    scope = _scope(session)
    mb_same = Mailbox(
        name="Panel Gmail",
        host="imap.gmail.com",
        port=993,
        username="ortak@gmail.com",
        password_encrypted=encrypt_secret("panel-pw", encryption_key="k1", secret_key="s1"),
        folder="INBOX",
        enabled=True,
    )
    mb_broken = Mailbox(
        name="Bozuk Anahtarlı",
        host="imap.yandex.com",
        port=993,
        username="bozuk@yandex.com",
        password_encrypted="not-valid-fernet-token",
        folder="INBOX",
        enabled=True,
    )
    mb_disabled = Mailbox(
        name="Kapalı Kutu",
        host="imap.icloud.com",
        port=993,
        username="kapali@icloud.com",
        password_encrypted=encrypt_secret("pw", encryption_key="k1", secret_key="s1"),
        folder="INBOX",
        enabled=False,
    )
    session.add_all([mb_same, mb_broken, mb_disabled])
    session.flush()

    env_cfg = EnvMailboxConfig(
        host="imap.gmail.com",
        port=993,
        username="ortak@gmail.com",
        password="env-pw",
        folder="INBOX",
    )
    specs = load_mailbox_specs(scope, env_mailbox=env_cfg, encryption_key="k1", secret_key="s1")
    # Kapalı kutu yok; ortak@gmail.com tekil (DB öne geçti); bozuk anahtarlı çökertmez.
    assert len(specs) == 2
    by_user = {s.username: s for s in specs}
    assert by_user["ortak@gmail.com"].password == "panel-pw"
    assert "panel-pw" not in repr(by_user["ortak@gmail.com"])
    assert "env-pw" not in repr(env_cfg)
    assert by_user["ortak@gmail.com"].source_name == mailbox_source_tag(mb_same.id)
    assert len(by_user["ortak@gmail.com"].source_name) <= 32
    assert by_user["bozuk@yandex.com"].password is None
    assert by_user["bozuk@yandex.com"].password_error == "Şifre okunamadı, yeniden girin."

    # Kapalı da olsa aynı cursor_key'e sahip DB kutusu .env kutusunu ezer.
    mb_disabled_override = Mailbox(
        name="Kapalı Ezen",
        host="imap.gmail.com",
        port=993,
        username="kapali-env@gmail.com",
        password_encrypted=encrypt_secret("pw", encryption_key="k1", secret_key="s1"),
        folder="INBOX",
        enabled=False,
    )
    session.add(mb_disabled_override)
    session.flush()
    env_overridden = EnvMailboxConfig(
        host="imap.gmail.com",
        port=993,
        username="kapali-env@gmail.com",
        password="env-pw",
        folder="INBOX",
    )
    overridden_specs = load_mailbox_specs(
        scope, env_mailbox=env_overridden, encryption_key="k1", secret_key="s1"
    )
    assert {s.key: s for s in overridden_specs} == {s.key: s for s in specs}

    # Farklı cursor_key → .env + DB ikisi de gelir
    env_other = EnvMailboxConfig(
        host="imap.gmail.com",
        port=993,
        username="env@gmail.com",
        password="env-pw",
        folder="INBOX",
    )
    both = load_mailbox_specs(scope, env_mailbox=env_other, encryption_key="k1", secret_key="s1")
    assert {s.source_name for s in both} == {
        "imap",
        mailbox_source_tag(mb_same.id),
        mailbox_source_tag(mb_broken.id),
    }


# ---------- Çoklu kutu: biri hatalıyken diğeri çalışır ve durum alanları yazılır ----------


def test_multi_worker_isolates_failure_and_updates_status(
    session: Session, monkeypatch: Any
) -> None:
    scope = _scope(session)
    mb_bad = Mailbox(
        name="Hatalı Kutu",
        host="bad.example",
        port=993,
        username="bad@example",
        password_encrypted=encrypt_secret("yanlis", encryption_key="k1", secret_key="s1"),
        folder="INBOX",
        enabled=True,
    )
    mb_good = Mailbox(
        name="İyi Kutu",
        host="good.example",
        port=993,
        username="good@example",
        password_encrypted=encrypt_secret("dogru", encryption_key="k1", secret_key="s1"),
        folder="Satın Alma",
        enabled=True,
    )
    session.add_all([mb_bad, mb_good])
    session.flush()

    good_conn = FakeConn({1: _raw(1)}, idle=False)
    bad_conn = _AuthFailConn({})

    def connect(host: str, port: int) -> Any:
        return bad_conn if host == "bad.example" else good_conn

    classifier, registry = _classifier_and_registry()
    cycles = 0

    def stop() -> bool:
        return cycles >= 1

    def fake_sleep(seconds: float) -> None:
        nonlocal cycles
        cycles += 1

    monkeypatch.setattr("flowpilot.core.ingestion.sources.imap.time.sleep", fake_sleep)

    run_multi_worker(
        load_specs=lambda: load_mailbox_specs(
            scope, env_mailbox=None, encryption_key="k1", secret_key="s1"
        ),
        session_scope=scope,
        storage=MemoryStorage(),
        classifier=classifier,
        registry=registry,
        since_days=7,
        poll_seconds=0.01,
        reload_seconds=30.0,
        connect=connect,
        should_stop=stop,
        sleep=fake_sleep,
    )

    session.refresh(mb_bad)
    session.refresh(mb_good)
    assert mb_bad.last_checked_at is not None
    assert mb_bad.last_success_at is None
    assert mb_bad.last_error == "Kullanıcı adı veya uygulama şifresi hatalı."
    assert "yanlis" not in (mb_bad.last_error or "")

    assert mb_good.last_checked_at is not None
    assert mb_good.last_success_at is not None
    assert mb_good.last_error is None
    assert ("SELECT", '"Sat&ATE-n Alma"', True) in good_conn.commands

    email = session.scalars(select(Email).where(Email.message_id == "<w1@tedarikci.example>")).one()
    assert email.source == mailbox_source_tag(mb_good.id)
    assert email.status is EmailStatus.AWAITING_APPROVAL


# ---------- Canlı yeniden yükleme: 0 kutu → ekle → değiştir → kapat ----------


def test_multi_worker_hot_reloads_mailbox_changes(session: Session, monkeypatch: Any) -> None:
    scope = _scope(session)
    classifier, registry = _classifier_and_registry()

    conns: list[FakeConn] = []

    def connect(host: str, port: int) -> FakeConn:
        c = FakeConn({1: _raw(10 + len(conns))}, idle=False)
        conns.append(c)
        return c

    clock = 0.0
    step = 0
    mb_id = None

    def monotonic() -> float:
        return clock

    def advance(seconds: float) -> None:
        nonlocal clock, step, mb_id
        clock += 31.0  # her turda reload_seconds (30 sn) geçsin
        step += 1
        if step == 1:
            # 1. turda 0 kutu vardı; şimdi kutu ekle
            mb = Mailbox(
                name="Dinamik",
                host="dyn.example",
                port=993,
                username="dyn@example",
                password_encrypted=encrypt_secret("pw1", encryption_key="k1", secret_key="s1"),
                folder="INBOX",
                enabled=True,
            )
            session.add(mb)
            session.flush()
            mb_id = mb.id
        elif step == 2:
            # Şifre/klasör değişti → yeniden bağlanmalı
            mb = session.get(Mailbox, mb_id)
            assert mb is not None
            mb.password_encrypted = encrypt_secret("pw2", encryption_key="k1", secret_key="s1")
            mb.folder = "FlowPilot"
            session.flush()
        elif step == 3:
            # Kapatıldı → mevcut bağlantı kapatılmalı
            mb = session.get(Mailbox, mb_id)
            assert mb is not None
            mb.enabled = False
            session.flush()

    monkeypatch.setattr("flowpilot.core.ingestion.sources.imap.time.sleep", advance)

    run_multi_worker(
        load_specs=lambda: load_mailbox_specs(
            scope, env_mailbox=None, encryption_key="k1", secret_key="s1"
        ),
        session_scope=scope,
        storage=MemoryStorage(),
        classifier=classifier,
        registry=registry,
        since_days=7,
        poll_seconds=0.01,
        reload_seconds=30.0,
        connect=connect,
        should_stop=lambda: step >= 4,
        sleep=advance,
        monotonic=monotonic,
    )

    assert len(conns) == 2
    assert conns[0].logged_out is True
    assert conns[1].logged_out is True
    assert ("SELECT", "INBOX", True) in conns[0].commands
    assert ("SELECT", "FlowPilot", True) in conns[1].commands


def test_multi_worker_closes_all_connections_on_keyboard_interrupt(
    session: Session, monkeypatch: Any
) -> None:
    scope = _scope(session)
    classifier, registry = _classifier_and_registry()
    for i in range(2):
        session.add(
            Mailbox(
                name=f"Kutu {i}",
                host=f"h{i}.example",
                port=993,
                username=f"u{i}@example",
                password_encrypted=encrypt_secret("pw", encryption_key="k1", secret_key="s1"),
                folder="INBOX",
                enabled=True,
            )
        )
    session.flush()

    conns: list[FakeConn] = []

    def connect(host: str, port: int) -> FakeConn:
        c = FakeConn({1: _raw(20 + len(conns))}, idle=False)
        conns.append(c)
        return c

    def interrupt(seconds: float) -> None:
        raise KeyboardInterrupt

    with suppress(KeyboardInterrupt):
        run_multi_worker(
            load_specs=lambda: load_mailbox_specs(
                scope, env_mailbox=None, encryption_key="k1", secret_key="s1"
            ),
            session_scope=scope,
            storage=MemoryStorage(),
            classifier=classifier,
            registry=registry,
            since_days=7,
            poll_seconds=0.01,
            reload_seconds=30.0,
            connect=connect,
            sleep=interrupt,
        )

    assert len(conns) == 2
    assert all(c.logged_out for c in conns)


class _TimeoutLoginConn(FakeConn):
    def login(self, user: str, password: str) -> tuple[str, list[bytes]]:
        raise TimeoutError("timed out")


def test_multi_worker_timeout_does_not_block_other_mailbox(
    session: Session, monkeypatch: Any
) -> None:
    scope = _scope(session)
    mb_slow = Mailbox(
        name="Askıda Kalan",
        host="slow.example",
        port=993,
        username="slow@example",
        password_encrypted=encrypt_secret("pw", encryption_key="k1", secret_key="s1"),
        folder="INBOX",
        enabled=True,
    )
    mb_fast = Mailbox(
        name="Hızlı Kutu",
        host="fast.example",
        port=993,
        username="fast@example",
        password_encrypted=encrypt_secret("pw", encryption_key="k1", secret_key="s1"),
        folder="INBOX",
        enabled=True,
    )
    session.add_all([mb_slow, mb_fast])
    session.flush()

    slow_conn = _TimeoutLoginConn({})
    fast_conn = FakeConn({1: _raw(99)}, idle=False)
    classifier, registry = _classifier_and_registry()
    cycles = 0

    def fake_sleep(seconds: float) -> None:
        nonlocal cycles
        cycles += 1

    monkeypatch.setattr("flowpilot.core.ingestion.sources.imap.time.sleep", fake_sleep)

    run_multi_worker(
        load_specs=lambda: load_mailbox_specs(
            scope, env_mailbox=None, encryption_key="k1", secret_key="s1"
        ),
        session_scope=scope,
        storage=MemoryStorage(),
        classifier=classifier,
        registry=registry,
        since_days=7,
        poll_seconds=0.01,
        reload_seconds=30.0,
        imap_timeout_seconds=12.0,
        connect=lambda h, p: slow_conn if h == "slow.example" else fast_conn,
        should_stop=lambda: cycles >= 1,
        sleep=fake_sleep,
    )

    session.refresh(mb_slow)
    session.refresh(mb_fast)
    assert mb_slow.last_checked_at is not None
    assert mb_slow.last_success_at is None
    assert mb_slow.last_error == "Sunucu yanıt vermedi (zaman aşımı)."
    assert slow_conn.logged_out is True

    assert mb_fast.last_checked_at is not None
    assert mb_fast.last_success_at is not None
    assert mb_fast.last_error is None
    assert session.scalars(select(Email).where(Email.message_id == "<w99@tedarikci.example>")).one()


def test_imap_mailbox_passes_timeout_and_idle_uses_select(monkeypatch: Any) -> None:
    seen_timeouts: list[float | None] = []
    fake_conn = FakeConn({1: _raw(1)}, idle=True)

    def fake_ssl(host: str, port: int, *, timeout: float | None = None) -> FakeConn:
        seen_timeouts.append(timeout)
        return fake_conn

    monkeypatch.setattr("flowpilot.core.ingestion.sources.imap.imaplib.IMAP4_SSL", fake_ssl)
    mb = ImapMailbox(
        host="imap.example",
        user="u",
        password="p",
        timeout=15.0,
        since_days=7,
        readable=lambda sock, left: False,
    )
    mb.open()
    assert seen_timeouts == [15.0]
    # IDLE beklemesi kendi timeout'uyla (ör. 120 sn > 15 sn) select üzerinden çalışır.
    assert mb.wait(120.0) is False
    mb.close()
    assert fake_conn.logged_out is True


def test_multi_worker_env_to_db_transition_keeps_connection_and_cursor(
    session: Session, monkeypatch: Any
) -> None:
    scope = _scope(session)
    classifier, registry = _classifier_and_registry()
    conn = FakeConn({1: _raw(200)}, idle=False)
    conns_created = 0

    def connect(host: str, port: int) -> FakeConn:
        nonlocal conns_created
        conns_created += 1
        return conn

    env_cfg = EnvMailboxConfig(
        host="imap.gmail.com",
        port=993,
        username="gecis@gmail.com",
        password="ayni-sifre",
        folder="INBOX",
    )
    clock = 0.0
    step = 0

    def advance(seconds: float) -> None:
        nonlocal clock, step
        clock += 31.0
        step += 1
        if step == 1:
            # 1. turda .env kutusu olarak başladı; şimdi aynı bilgilerle DB'ye taşındı.
            session.add(
                Mailbox(
                    name="gecis@gmail.com",
                    host="imap.gmail.com",
                    port=993,
                    username="gecis@gmail.com",
                    password_encrypted=encrypt_secret(
                        "ayni-sifre", encryption_key="k1", secret_key="s1"
                    ),
                    folder="INBOX",
                    enabled=True,
                )
            )
            session.flush()
            # İkinci turda yeni e-posta gelsin; kaldığı yerden almalı.
            conn.messages[2] = _raw(201)

    monkeypatch.setattr("flowpilot.core.ingestion.sources.imap.time.sleep", advance)

    run_multi_worker(
        load_specs=lambda: load_mailbox_specs(
            scope, env_mailbox=env_cfg, encryption_key="k1", secret_key="s1"
        ),
        session_scope=scope,
        storage=MemoryStorage(),
        classifier=classifier,
        registry=registry,
        since_days=7,
        poll_seconds=0.01,
        reload_seconds=30.0,
        connect=connect,
        should_stop=lambda: step >= 2,
        sleep=advance,
        monotonic=lambda: clock,
    )

    # Aynı bağlantı kapatılıp açılmadı; iki e-posta da sırayla alındı.
    assert conns_created == 1
    assert session.scalars(
        select(Email).where(Email.message_id == "<w200@tedarikci.example>")
    ).one()
    assert session.scalars(
        select(Email).where(Email.message_id == "<w201@tedarikci.example>")
    ).one()
