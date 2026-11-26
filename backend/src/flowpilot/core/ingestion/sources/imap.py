"""IMAP adaptörü (ADR-007): gerçek bir posta kutusunu salt-okunur okur.

Posta kutusunda hiçbir şeyi değiştirmez (okundu işareti dahil). Son `since_days` günün
e-postalarını getirir; daha önce kaydedilenleri giriş servisinin tekrar önlemesi ayıklar.
"""

import base64
import contextlib
import imaplib
import re
import select
import time
from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.parser import BytesHeaderParser
from typing import Any

from flowpilot.core.ingestion.rfc822 import parse_or_fallback
from flowpilot.core.ingestion.types import IncomingEmail

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def imap_date(value: datetime) -> str:
    """IMAP SEARCH için tarih (ör. 18-Nov-2026); yerel ayardan bağımsız."""
    return f"{value.day:02d}-{_MONTHS[value.month - 1]}-{value.year}"


class ImapError(Exception):
    pass


def cursor_key(host: str, username: str, folder: str) -> str:
    """`mailbox_cursor` tablosu için kanonik anahtar (`kullanici@sunucu/klasor`)."""
    return f"{username.strip()}@{host.strip().lower()}/{folder.strip() or 'INBOX'}"


def encode_imap_utf7(value: str) -> str:
    """RFC 3501 §5.1.3 değiştirilmiş UTF-7 kodlaması (Türkçe/Unicode klasör adları)."""
    out: list[str] = []
    non_ascii: list[str] = []

    def flush_non_ascii() -> None:
        if not non_ascii:
            return
        raw = "".join(non_ascii).encode("utf-16-be")
        b64 = base64.b64encode(raw).decode("ascii").rstrip("=").replace("/", ",")
        out.append(f"&{b64}-")
        non_ascii.clear()

    for ch in value:
        code = ord(ch)
        if 0x20 <= code <= 0x7E:
            flush_non_ascii()
            out.append("&-" if ch == "&" else ch)
        else:
            non_ascii.append(ch)
    flush_non_ascii()
    return "".join(out)


def format_imap_folder(folder: str) -> str:
    """IMAP SELECT için klasör adını değiştirilmiş UTF-7'ye çevirir ve gerekirse tırnaklar."""
    clean = folder.strip() or "INBOX"
    encoded = encode_imap_utf7(clean)
    if any(c in encoded for c in (" ", '"', "\\", "(", ")", "{", "%", "*", "&")):
        escaped = encoded.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return encoded


@dataclass(frozen=True)
class ImapTestResult:
    ok: bool
    message_count: int | None = None
    folders: list[str] | None = None
    error: str | None = None


_LIST_FOLDER_RE = re.compile(r'^\([^)]*\)\s+(?:"[^"]*"|NIL)\s+(.+)$')


def _parse_folder_name(raw_line: bytes | str) -> str | None:
    line = (
        raw_line.decode("utf-8", errors="replace") if isinstance(raw_line, bytes) else str(raw_line)
    )
    match = _LIST_FOLDER_RE.match(line.strip())
    if not match:
        return None
    name = match.group(1).strip()
    if len(name) >= 2 and name.startswith('"') and name.endswith('"'):
        name = name[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return name or None


def test_connection(
    *,
    host: str,
    port: int = 993,
    username: str,
    password: str,
    folder: str = "INBOX",
    timeout: float = 10.0,
    connect: Callable[[str, int], Any] | None = None,
) -> ImapTestResult:
    """IMAP bağlantısını, girişi ve klasör seçimini salt-okunur sınar (ADR-024 adayı)."""
    connect_fn = connect or (lambda h, p: imaplib.IMAP4_SSL(h, p, timeout=timeout))
    stage = "connect"
    conn: Any = None
    folders: list[str] | None = None
    try:
        conn = connect_fn(host, port)
        stage = "login"
        ImapSource._check(conn.login(username, password), "LOGIN")
        stage = "list"
        list_fn = getattr(conn, "list", None)
        if callable(list_fn):
            with contextlib.suppress(Exception):
                list_res: Any = list_fn()
                if isinstance(list_res, tuple) and len(list_res) == 2:
                    status, raw_list = list_res
                    if status == "OK" and isinstance(raw_list, list):
                        parsed = [f for item in raw_list if (f := _parse_folder_name(item))]
                        if parsed:
                            folders = parsed
        stage = "select"
        data = ImapSource._check(conn.select(format_imap_folder(folder), readonly=True), "SELECT")
        message_count: int | None = None
        if data and data[0]:
            raw_count = (
                data[0].decode("ascii", errors="ignore")
                if isinstance(data[0], bytes)
                else str(data[0])
            )
            if raw_count.strip().isdigit():
                message_count = int(raw_count.strip())
        return ImapTestResult(ok=True, message_count=message_count, folders=folders)
    except TimeoutError:
        return ImapTestResult(
            ok=False, error=f"Sunucuya bağlanırken zaman aşımı ({int(timeout)} sn)."
        )
    except OSError:
        return ImapTestResult(
            ok=False, error="Sunucuya ulaşılamadı. Sunucu adresi ve portu kontrol edin."
        )
    except (ImapError, imaplib.IMAP4.error) as exc:
        if stage == "login":
            return ImapTestResult(ok=False, error="Kullanıcı adı veya uygulama şifresi hatalı.")
        if stage == "select":
            return ImapTestResult(
                ok=False, folders=folders, error=f"'{folder}' klasörü bulunamadı veya seçilemedi."
            )
        return ImapTestResult(ok=False, error=f"IMAP hatası: {exc}")
    finally:
        if conn is not None:
            with contextlib.suppress(Exception):
                conn.logout()


class ImapSource:
    name = "imap"

    def __init__(
        self,
        *,
        host: str,
        user: str,
        password: str,
        port: int = 993,
        folder: str = "INBOX",
        since_days: int = 7,
        timeout: float = 30.0,
        connect: Callable[[str, int], Any] | None = None,
        now: datetime | None = None,
    ) -> None:
        self._host, self._port = host, port
        self._user, self._password = user, password
        self._folder = folder
        self._since_days = since_days
        self._connect = connect or (lambda h, p: imaplib.IMAP4_SSL(h, p, timeout=timeout))
        self._now = now or datetime.now(UTC)

    @staticmethod
    def _check(result: tuple[str, Any], what: str) -> Any:
        status, data = result
        if status != "OK":
            raise ImapError(f"IMAP {what} başarısız: {data!r}")
        return data

    def fetch(self) -> Iterator[IncomingEmail]:
        conn = self._connect(self._host, self._port)
        try:
            self._check(conn.login(self._user, self._password), "LOGIN")
            self._check(conn.select(format_imap_folder(self._folder), readonly=True), "SELECT")
            since = imap_date(self._now - timedelta(days=self._since_days))
            data = self._check(conn.uid("SEARCH", "SINCE", since), "SEARCH")
            uids = data[0].split() if data and data[0] else []
            for uid in uids:
                # BODY.PEEK[] e-postayı okundu olarak işaretlemez.
                parts = self._check(conn.uid("FETCH", uid, "(BODY.PEEK[])"), "FETCH")
                raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
                if isinstance(raw, bytes):
                    yield parse_or_fallback(raw)
        finally:
            with contextlib.suppress(Exception):
                conn.logout()


def _uid_list(data: Any) -> list[int]:
    return sorted(int(u) for u in (data[0].split() if data and data[0] else []))


def _payload(parts: Any) -> bytes | None:
    return next((p[1] for p in parts if isinstance(p, tuple) and isinstance(p[1], bytes)), None)


def _select_readable(sock: Any, timeout: float) -> bool:
    """Bağlantıda okunacak veri olana dek bekler (en çok `timeout` sn)."""
    pending = getattr(sock, "pending", None)
    if callable(pending) and pending():
        return True
    readable, _, _ = select.select([sock], [], [], timeout)
    return bool(readable)


class ImapMailbox:
    """Sürekli açık IMAP bağlantısı (ADR-017): yeni e-postaları getirir, gelişlerini bekler.

    Salt-okunur (`readonly` SELECT, `BODY.PEEK`): posta kutusunda hiçbir şey değişmez.
    `since_days` verilirse ilk çağrıda son o kadar günü tarar; daha önce kaydedilmiş e-postaları
    (`is_known`) yalnızca başlığını indirerek atlar. Verilmezse (varsayılan) kutudaki mevcut
    e-postalara dokunmaz, yalnızca bağlandıktan sonra gelenleri işler. Sonra yalnızca son görülen
    UID'den büyükleri getirir. `load_cursor`/`save_cursor` verilirse kaldığı yeri (UIDVALIDITY + son
    UID) saklar; yeniden başlayınca kapalıyken gelenler de işlenir. Bir e-postanın UID'i ancak
    tüketici onu işleyip bir sonrakini isteyince ilerler: işlenirken hata olursa e-posta kaybolmaz.
    Sunucu IDLE destekliyorsa `wait` yeni e-posta gelince hemen döner; yoksa bekleyip yoklar.
    """

    name = "imap"

    def __init__(
        self,
        *,
        host: str,
        user: str,
        password: str,
        port: int = 993,
        folder: str = "INBOX",
        since_days: int | None = None,
        timeout: float = 30.0,
        is_known: Callable[[str], bool] = lambda message_id: False,
        load_cursor: Callable[[], tuple[str, int] | None] | None = None,
        save_cursor: Callable[[str, int], None] | None = None,
        connect: Callable[[str, int], Any] | None = None,
        readable: Callable[[Any, float], bool] = _select_readable,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        source_name: str = "imap",
    ) -> None:
        self.name = source_name
        self._host, self._port = host, port
        self._user, self._password = user, password
        self._folder = folder
        self._since_days = since_days
        self._is_known = is_known
        self._load_cursor = load_cursor
        self._save_cursor = save_cursor
        self._connect = connect or (lambda h, p: imaplib.IMAP4_SSL(h, p, timeout=timeout))
        self._readable = readable
        self._now = now
        self._conn: Any = None
        self._uidvalidity: bytes | None = None
        self.last_uid: int | None = None

    @property
    def is_open(self) -> bool:
        return self._conn is not None

    @property
    def supports_idle(self) -> bool:
        caps = getattr(self._conn, "capabilities", ()) or ()
        return "IDLE" in {str(c).upper() for c in caps}

    def open(self) -> None:
        conn = self._connect(self._host, self._port)
        self._conn = conn
        try:
            ImapSource._check(conn.login(self._user, self._password), "LOGIN")
            ImapSource._check(
                conn.select(format_imap_folder(self._folder), readonly=True), "SELECT"
            )
        except Exception:
            self.close()
            raise
        _, data = conn.response("UIDVALIDITY")
        uidvalidity = data[0] if data and data[0] else None
        if uidvalidity != self._uidvalidity:
            # Posta kutusu yeniden numaralandı (ya da ilk bağlantı): baştan tara.
            self._uidvalidity, self.last_uid = uidvalidity, None
            try:
                stored = self._load_cursor() if self._load_cursor else None
                if stored is not None and stored[0] == self._validity_text:
                    self.last_uid = stored[1]  # kaldığı yerden devam
                elif self._since_days is None:
                    # Geçmişe dokunma: bundan sonra gelenler, şu anki en büyük UID'den büyükler.
                    self._advance(self._current_max_uid(conn))
            except Exception:
                # Konum okunamadı/yazılamadı (ör. veritabanı kapalı): yarım durum kalmasın,
                # bir sonraki open() konumu yeniden yüklesin.
                self._uidvalidity, self.last_uid = None, None
                self.close()
                raise

    @property
    def _validity_text(self) -> str:
        value = self._uidvalidity
        return value.decode() if isinstance(value, bytes) else str(value or "")

    def _advance(self, uid: int) -> None:
        self.last_uid = uid
        if self._save_cursor is not None:
            self._save_cursor(self._validity_text, uid)

    @staticmethod
    def _current_max_uid(conn: Any) -> int:
        _, data = conn.response("UIDNEXT")
        if data and data[0]:
            return int(data[0]) - 1
        uids = _uid_list(ImapSource._check(conn.uid("SEARCH", "ALL"), "SEARCH"))
        return uids[-1] if uids else 0

    def close(self) -> None:
        conn, self._conn = self._conn, None
        if conn is not None:
            with contextlib.suppress(Exception):
                conn.logout()

    def fetch(self) -> Generator[IncomingEmail]:
        """Yeni e-postalar (EmailSource). Bağlantı kapalıysa açar."""
        if self._conn is None:
            self.open()
        conn: Any = self._conn
        last_uid = self.last_uid
        if last_uid is None and self._since_days is None:
            # Geçmişe dokunmama modunda konum hiç belirlenmemiş olamaz; yine de taramak yerine
            # şu anki sondan başla.
            self._advance(self._current_max_uid(conn))
            last_uid = self.last_uid
        initial = last_uid is None
        if last_uid is None:
            since = imap_date(self._now() - timedelta(days=self._since_days or 0))
            uids = _uid_list(ImapSource._check(conn.uid("SEARCH", "SINCE", since), "SEARCH"))
        else:
            criteria = f"{last_uid + 1}:*"
            found = ImapSource._check(conn.uid("SEARCH", "UID", criteria), "SEARCH")
            # "n:*" kutudaki son e-postayı her zaman döndürür; gerçekten yeni olanları tut.
            uids = [u for u in _uid_list(found) if u > last_uid]
        if initial and not uids:
            # Son N günde e-posta yok: daha eskilere dokunma, şu anki sondan devam et.
            self._advance(self._current_max_uid(conn))
        for uid in uids:
            key = str(uid).encode()
            if initial and self._already_known(conn, key):
                self._advance(uid)
                continue
            parts = ImapSource._check(conn.uid("FETCH", key, "(BODY.PEEK[])"), "FETCH")
            raw = _payload(parts)
            if raw is not None:
                # Bozuk e-posta atlanmaz: ham hâliyle kaydedilip insana gider (ADR-021).
                yield parse_or_fallback(raw)
            # Buraya ancak tüketici bir sonrakini isteyince gelinir: işlenemeyen e-posta atlanmaz.
            self._advance(uid)

    def _already_known(self, conn: Any, key: bytes) -> bool:
        spec = "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])"
        header = _payload(ImapSource._check(conn.uid("FETCH", key, spec), "FETCH"))
        if not header:
            return False
        message_id = str(BytesHeaderParser().parsebytes(header).get("Message-ID") or "").strip()
        return bool(message_id) and self._is_known(message_id)

    def wait(self, timeout: float, *, poll_seconds: float = 60.0) -> bool:
        """Yeni e-posta gelene ya da süre dolana dek bekler. Sunucu haber verdiyse True."""
        if self._conn is None:
            raise ImapError("Bağlantı kapalı")
        if not self.supports_idle:
            time.sleep(min(timeout, poll_seconds))
            return False
        return self._idle(timeout)

    def _idle(self, timeout: float) -> bool:
        """RFC 2177 IDLE: sunucu `* n EXISTS` gönderene ya da süre dolana dek bekler."""
        conn = self._conn
        tag = conn._new_tag()
        conn.send(tag + b" IDLE\r\n")
        signalled = False
        # Sunucu "+ idling"den önce bekleyen etiketsiz satırlar (ör. "* 5 EXISTS") gönderebilir.
        while not (line := conn.readline()).startswith(b"+"):
            if not line:
                raise ImapError("IMAP bağlantısı kapandı")
            if line.startswith(tag):
                raise ImapError(f"IMAP IDLE reddedildi: {line!r}")
            if b"EXISTS" in line.upper():
                signalled = True
        deadline = time.monotonic() + timeout
        try:
            while not signalled and (left := deadline - time.monotonic()) > 0:
                if not self._readable(conn.sock, left):
                    break
                line = conn.readline()
                if not line:
                    raise ImapError("IMAP bağlantısı kapandı")
                if b"EXISTS" in line.upper():
                    signalled = True
                    break
        finally:
            conn.send(b"DONE\r\n")
            while True:
                line = conn.readline()
                if not line:
                    raise ImapError("IMAP bağlantısı kapandı")
                if line.startswith(tag):
                    if not line[len(tag) :].strip().upper().startswith(b"OK"):
                        raise ImapError(f"IMAP IDLE bitmedi: {line!r}")
                    break
        return signalled
