"""Posta kutusu şifreleme, IMAP sınama ve yönetim API testleri."""

from __future__ import annotations

import imaplib
import logging
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from flowpilot.api.deps import get_db, get_imap_tester
from flowpilot.config import get_settings
from flowpilot.core.crypto import (
    SecretDecryptError,
    decrypt_secret,
    encrypt_secret,
    warn_if_default_encryption_key,
)
from flowpilot.core.ingestion.sources.imap import (
    ImapTestResult,
    cursor_key,
)
from flowpilot.core.ingestion.sources.imap import (
    test_connection as imap_test_connection,
)
from flowpilot.core.models import AuditEvent, Mailbox
from flowpilot.core.users import DEMO_DOMAIN, ensure_demo_users
from flowpilot.main import create_app

PASSWORD = "test-sifresi"
ADMIN = f"yonetici@{DEMO_DOMAIN}"
PROCUREMENT = f"satinalma@{DEMO_DOMAIN}"


class _FakeImapConn:
    def __init__(
        self,
        *,
        login_ok: bool = True,
        select_ok: bool = True,
        message_count: bytes = b"12",
        folders: list[bytes] | None = None,
    ) -> None:
        self.login_ok = login_ok
        self.select_ok = select_ok
        self.message_count = message_count
        self.folders = (
            folders
            if folders is not None
            else [
                b'(\\HasNoChildren) "/" "INBOX"',
                b'(\\HasNoChildren) "/" "FlowPilot"',
            ]
        )
        self.logged_out = False

    def login(self, user: str, password: str) -> tuple[str, list[bytes]]:
        if not self.login_ok:
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")
        return ("OK", [b"Logged in"])

    def list(self) -> tuple[str, list[bytes]]:
        return ("OK", self.folders)

    def select(self, folder: str, readonly: bool = True) -> tuple[str, list[bytes]]:
        assert readonly is True
        if not self.select_ok:
            return ("NO", [b"Mailbox does not exist"])
        return ("OK", [self.message_count])

    def logout(self) -> tuple[str, list[bytes]]:
        self.logged_out = True
        return ("BYE", [b"Logging out"])


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    ensure_demo_users(session, PASSWORD)
    app = create_app()
    app.dependency_overrides[get_db] = lambda: session
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def _login(client: TestClient, email: str) -> None:
    resp = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200


# ---------- Şifreleme ve imleç anahtarı ----------


def test_crypto_round_trip_and_wrong_key() -> None:
    fernet_key = Fernet.generate_key().decode("ascii")
    token = encrypt_secret("uygulama-sifrem", encryption_key=fernet_key, secret_key="s1")
    assert token != "uygulama-sifrem"
    assert decrypt_secret(token, encryption_key=fernet_key, secret_key="s1") == "uygulama-sifrem"

    with pytest.raises(SecretDecryptError, match="Şifre okunamadı"):
        decrypt_secret(token, encryption_key=Fernet.generate_key().decode("ascii"), secret_key="s1")

    # Boş encryption_key → secret_key'den HKDF ile türetir
    fallback_token = encrypt_secret("gizli-2", encryption_key="", secret_key="my-secret")
    assert decrypt_secret(fallback_token, encryption_key="", secret_key="my-secret") == "gizli-2"
    with pytest.raises(SecretDecryptError):
        decrypt_secret(fallback_token, encryption_key="", secret_key="other-secret")


def test_crypto_startup_warning(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="flowpilot.crypto"):
        warn_if_default_encryption_key(env="development", encryption_key="")
        assert not caplog.records
        warn_if_default_encryption_key(env="production", encryption_key="")
        assert len(caplog.records) == 1
        assert "FLOWPILOT_ENCRYPTION_KEY" in caplog.records[0].message


def test_cursor_key_format() -> None:
    assert (
        cursor_key(" IMAP.Gmail.com ", " Kutu@Firma.com ", " ")
        == "Kutu@Firma.com@imap.gmail.com/INBOX"
    )


# ---------- IMAP sınama (sahte IMAP) ----------


def test_imap_test_connection_outcomes() -> None:
    conn = _FakeImapConn()
    res = imap_test_connection(
        host="imap.gmail.com",
        port=993,
        username="a@b.com",
        password="pw",
        folder="INBOX",
        connect=lambda h, p: conn,
    )
    assert res.ok is True
    assert res.message_count == 12
    assert res.folders == ["INBOX", "FlowPilot"]
    assert conn.logged_out is True

    bad_pw = imap_test_connection(
        host="imap.gmail.com",
        username="a@b.com",
        password="wrong",
        connect=lambda h, p: _FakeImapConn(login_ok=False),
    )
    assert bad_pw.ok is False
    assert bad_pw.error and "şifresi hatalı" in bad_pw.error

    no_folder = imap_test_connection(
        host="imap.gmail.com",
        username="a@b.com",
        password="pw",
        folder="Yok",
        connect=lambda h, p: _FakeImapConn(select_ok=False),
    )
    assert no_folder.ok is False
    assert no_folder.error and "Yok" in no_folder.error
    assert no_folder.folders == ["INBOX", "FlowPilot"]

    def raise_oserror(h: str, p: int) -> Any:
        raise OSError("Name or service not known")

    unreachable = imap_test_connection(
        host="yok.example", username="a@b.com", password="pw", connect=raise_oserror
    )
    assert unreachable.ok is False
    assert unreachable.error and "ulaşılamadı" in unreachable.error

    def raise_timeout(h: str, p: int) -> Any:
        raise TimeoutError("timed out")

    timed_out = imap_test_connection(
        host="yavas.example", username="a@b.com", password="pw", connect=raise_timeout
    )
    assert timed_out.ok is False
    assert timed_out.error and "zaman aşımı" in timed_out.error


# ---------- API yetki, demo modu, CRUD ve sınama ----------


def test_mailbox_permissions_and_demo_mode(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Departman kullanıcısı → 403
    _login(client, PROCUREMENT)
    assert client.get("/api/mailboxes").status_code == 403
    assert client.get("/api/mailboxes/presets").status_code == 403
    assert (
        client.post(
            "/api/mailboxes",
            json={
                "name": "Kutu",
                "host": "imap.example.com",
                "username": "a@example.com",
                "password": "pw",
            },
        ).status_code
        == 403
    )

    # Demo modu → yönetici bile 404 alır
    _login(client, ADMIN)
    monkeypatch.setenv("FLOWPILOT_DEMO_MODE", "true")
    get_settings.cache_clear()
    try:
        assert client.get("/api/mailboxes").status_code == 404
        assert client.get("/api/mailboxes/presets").status_code == 404
        assert (
            client.post(
                "/api/mailboxes",
                json={
                    "name": "Kutu",
                    "host": "imap.example.com",
                    "username": "a@example.com",
                    "password": "pw",
                },
            ).status_code
            == 404
        )
        assert client.post(f"/api/mailboxes/{uuid4()}/test").status_code == 404
        assert (
            client.post(
                "/api/mailboxes/test",
                json={"host": "imap.example.com", "username": "a@example.com", "password": "pw"},
            ).status_code
            == 404
        )
    finally:
        get_settings.cache_clear()


def test_mailbox_crud_presets_env_and_audit(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FLOWPILOT_IMAP_HOST", "imap.gmail.com")
    monkeypatch.setenv("FLOWPILOT_IMAP_USER", "envkutu@gmail.com")
    monkeypatch.setenv("FLOWPILOT_IMAP_PASSWORD", "env-gizli-sifre")
    monkeypatch.setenv("FLOWPILOT_IMAP_FOLDER", "FlowPilot")
    get_settings.cache_clear()
    try:
        _login(client, ADMIN)

        # Sağlayıcı şablonları
        presets = client.get("/api/mailboxes/presets")
        assert presets.status_code == 200
        keys = [p["key"] for p in presets.json()]
        assert keys == ["gmail", "yandex", "icloud", "other"]

        # İlk liste: yalnızca .env kutusu (salt-okunur)
        listed = client.get("/api/mailboxes")
        assert listed.status_code == 200
        items = listed.json()["items"]
        assert len(items) == 1
        assert items[0]["source"] == "env"
        assert items[0]["id"] is None
        assert items[0]["has_password"] is True
        assert "env-gizli-sifre" not in listed.text

        # Yeni kutu oluştur
        created = client.post(
            "/api/mailboxes",
            json={
                "name": "Satın Alma",
                "host": "IMAP.Yandex.com",
                "port": 993,
                "username": "satinalma@firma.example",
                "password": "ilk-uygulama-sifresi",
                "folder": "INBOX",
                "enabled": True,
            },
        )
        assert created.status_code == 201
        mb = created.json()
        assert mb["source"] == "db"
        assert mb["host"] == "imap.yandex.com"
        assert mb["has_password"] is True
        assert "ilk-uygulama-sifresi" not in created.text
        assert "password" not in mb
        assert "password_encrypted" not in mb

        # Aynı host+username+folder → 409
        dup = client.post(
            "/api/mailboxes",
            json={
                "name": "Tekrar",
                "host": "imap.yandex.com",
                "username": "satinalma@firma.example",
                "password": "x",
                "folder": "INBOX",
            },
        )
        assert dup.status_code == 409

        # PATCH: şifre boş gönderilirse mevcut şifre korunur
        db_row = session.get(Mailbox, mb["id"])
        assert db_row is not None
        old_encrypted = db_row.password_encrypted

        patched = client.patch(
            f"/api/mailboxes/{mb['id']}",
            json={"name": "Satın Alma Ana", "password": "", "enabled": False},
        )
        assert patched.status_code == 200
        assert patched.json()["name"] == "Satın Alma Ana"
        assert patched.json()["enabled"] is False
        assert db_row.password_encrypted == old_encrypted
        assert "ilk-uygulama-sifresi" not in patched.text

        # Sahte IMAP tester ile kayıtlı kutuyu sına ve form sınama
        seen_passwords: list[str] = []

        def fake_tester(**kwargs: Any) -> ImapTestResult:
            seen_passwords.append(kwargs["password"])
            return ImapTestResult(ok=True, message_count=5, folders=["INBOX"])

        client.app.dependency_overrides[get_imap_tester] = lambda: fake_tester  # type: ignore[attr-defined]

        tested = client.post(f"/api/mailboxes/{mb['id']}/test")
        assert tested.status_code == 200
        assert tested.json() == {
            "ok": True,
            "message_count": 5,
            "folders": ["INBOX"],
            "error": None,
        }
        assert seen_passwords[-1] == "ilk-uygulama-sifresi"

        # Düzenleme sırasında şifre boşken form testi (id ile; klasör değişebilir)
        form_tested = client.post(
            "/api/mailboxes/test",
            json={
                "id": mb["id"],
                "host": "imap.yandex.com",
                "port": 993,
                "username": "satinalma@firma.example",
                "password": "",
                "folder": "FlowPilot",
            },
        )
        assert form_tested.status_code == 200
        assert form_tested.json()["ok"] is True
        assert seen_passwords[-1] == "ilk-uygulama-sifresi"

        # Güvenlik: kayıtlı şifre başka sunucu/port/kullanıcıya gönderilemez (422, tester çağrılmaz)
        calls_before = len(seen_passwords)
        for bad_payload in (
            {"host": "saldirgan.example", "port": 993, "username": "satinalma@firma.example"},
            {"host": "imap.yandex.com", "port": 1993, "username": "satinalma@firma.example"},
            {"host": "imap.yandex.com", "port": 993, "username": "baska@firma.example"},
        ):
            leaked = client.post(
                "/api/mailboxes/test",
                json={"id": mb["id"], "password": "", "folder": "INBOX", **bad_payload},
            )
            assert leaked.status_code == 422
        assert len(seen_passwords) == calls_before

        # Güvenlik: PATCH'te host/port/username değişiyorsa yeni şifre zorunlu (422)
        for bad_patch in (
            {"host": "saldirgan.example"},
            {"port": 1993},
            {"username": "baska@firma.example", "password": ""},
        ):
            blocked = client.patch(f"/api/mailboxes/{mb['id']}", json=bad_patch)
            assert blocked.status_code == 422
        assert db_row.host == "imap.yandex.com"
        assert db_row.port == 993
        assert db_row.username == "satinalma@firma.example"

        # Şifreleme anahtarı değişirse çökmez, anlaşılır hata döner
        monkeypatch.setenv("FLOWPILOT_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
        get_settings.cache_clear()
        broken = client.post(f"/api/mailboxes/{mb['id']}/test")
        assert broken.status_code == 200
        assert broken.json()["ok"] is False
        assert broken.json()["error"] == "Şifre okunamadı, yeniden girin."

        # Silme
        deleted = client.delete(f"/api/mailboxes/{mb['id']}")
        assert deleted.status_code == 204
        assert session.get(Mailbox, mb["id"]) is None

        # Denetim olayları (şifre içermez)
        events = session.scalars(
            select(AuditEvent).where(AuditEvent.entity_type == "mailbox").order_by(AuditEvent.id)
        ).all()
        actions = [e.action for e in events]
        assert actions == [
            "mailbox.created",
            "mailbox.updated",
            "mailbox.tested",
            "mailbox.tested",
            "mailbox.tested",
            "mailbox.deleted",
        ]
        for ev in events:
            assert "ilk-uygulama-sifresi" not in str(ev.data)
    finally:
        get_settings.cache_clear()


def test_import_env_mailbox_and_override_lifecycle(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    # .env'de kutu yoksa 404
    _login(client, ADMIN)
    monkeypatch.setenv("FLOWPILOT_IMAP_HOST", "")
    monkeypatch.setenv("FLOWPILOT_IMAP_USER", "")
    monkeypatch.setenv("FLOWPILOT_IMAP_PASSWORD", "")
    get_settings.cache_clear()
    try:
        assert client.post("/api/mailboxes/import-env").status_code == 404
    finally:
        get_settings.cache_clear()

    # .env'de kutu varken: departman 403, demo 404, yönetici 201
    monkeypatch.setenv("FLOWPILOT_IMAP_HOST", "imap.gmail.com")
    monkeypatch.setenv("FLOWPILOT_IMAP_USER", "tasinacak@gmail.com")
    monkeypatch.setenv("FLOWPILOT_IMAP_PASSWORD", "env-cok-gizli")
    monkeypatch.setenv("FLOWPILOT_IMAP_FOLDER", "INBOX")
    get_settings.cache_clear()
    try:
        _login(client, PROCUREMENT)
        assert client.post("/api/mailboxes/import-env").status_code == 403

        _login(client, ADMIN)
        monkeypatch.setenv("FLOWPILOT_DEMO_MODE", "true")
        get_settings.cache_clear()
        assert client.post("/api/mailboxes/import-env").status_code == 404
        monkeypatch.setenv("FLOWPILOT_DEMO_MODE", "false")
        get_settings.cache_clear()

        imported = client.post("/api/mailboxes/import-env")
        assert imported.status_code == 201
        body = imported.json()
        assert body["source"] == "db"
        assert body["in_env"] is True
        assert body["name"] == "tasinacak@gmail.com"
        assert body["has_password"] is True
        assert "env-cok-gizli" not in imported.text

        row = session.get(Mailbox, body["id"])
        assert row is not None
        assert row.password_encrypted != "env-cok-gizli"

        # Çift içe aktarma -> 409
        assert client.post("/api/mailboxes/import-env").status_code == 409

        # Listede artık .env satırı yok, yalnızca DB satırı var (kapalıyken bile)
        assert (
            client.patch(f"/api/mailboxes/{body['id']}", json={"enabled": False}).status_code == 200
        )
        listed = client.get("/api/mailboxes").json()["items"]
        assert len(listed) == 1
        assert listed[0]["source"] == "db"
        assert listed[0]["enabled"] is False
        assert listed[0]["in_env"] is True

        # Silinince .env satırı listeye geri döner
        assert client.delete(f"/api/mailboxes/{body['id']}").status_code == 204
        listed_after = client.get("/api/mailboxes").json()["items"]
        assert len(listed_after) == 1
        assert listed_after[0]["source"] == "env"

        ev = session.scalars(
            select(AuditEvent).where(AuditEvent.action == "mailbox.imported_env")
        ).one()
        assert "env-cok-gizli" not in str(ev.data)
    finally:
        get_settings.cache_clear()
