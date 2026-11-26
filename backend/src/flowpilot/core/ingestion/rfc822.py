"""Ham e-postayı (RFC 822 / .eml) `IncomingEmail`'e çevirir. IMAP adaptörü bunu kullanır.

Bozuk e-posta kaybolmaz (ADR-021): metin parçası çözülemezse baytlar `errors="replace"` ile
çözülür ve uyarı yazılır; e-posta hiç ayrıştırılamazsa ya da metni büyük ölçüde okunamıyorsa
`parse_or_fallback` ham hâlini ek olarak taşıyan, `parse_problem` dolu bir kayıt üretir.
"""

import codecs
import dataclasses
from datetime import datetime
from email import message_from_bytes, policy
from email.header import decode_header, make_header
from email.message import EmailMessage, Message
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from html.parser import HTMLParser

from flowpilot.core.ingestion.types import IncomingAttachment, IncomingEmail

RAW_FILENAME = "ham-eposta.eml"
RAW_MIME = "message/rfc822"
# Gövdenin bu oranından fazlası okunamayan karakterse içerik güvenilmez: insana.
MAX_REPLACEMENT_RATIO = 0.15
REPLACEMENT = "�"


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in ("br", "p", "div", "tr", "li"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # bozuk HTML: elde edilen kadarı
        pass
    lines = (line.strip() for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line)


def clean(text: str) -> str:
    """Veritabanına yazılabilir metin: surrogate (ham 8-bit başlık) ve NUL karakterleri gider.
    PostgreSQL ikisini de reddeder ve tüm kaydı düşürürdü."""
    return text.encode("utf-8", errors="replace").decode("utf-8").replace("\x00", "")


def replacement_ratio(text: str) -> float:
    visible = [c for c in text if not c.isspace()]
    return visible.count(REPLACEMENT) / len(visible) if visible else 0.0


def _decoded(value: object) -> str:
    """Ham RFC 2047 başlığını (`=?utf-8?b?...?=`, compat32'de kalır) çözer; olmazsa olduğu gibi."""
    text = str(value)
    try:
        return str(make_header(decode_header(text)))
    except Exception:
        return text


def _as_text(message: Message, value: object) -> str:
    # policy.default başlıkları zaten çözer; ikinci kez çözmek gerçek "=?...?=" metnini bozardı.
    return str(value) if isinstance(message, EmailMessage) else _decoded(value)


def _header(message: Message, name: str, warnings: list[str]) -> str:
    try:
        value = message.get(name)
        return clean(_as_text(message, value)) if value is not None else ""
    except Exception as exc:  # bozuk başlık: boş say, e-postayı kaybetme
        warnings.append(f"{name} başlığı okunamadı: {exc}")
        return ""


def _addresses(message: Message, header: str, warnings: list[str]) -> list[str]:
    try:
        values = [_as_text(message, v) for v in message.get_all(header, [])]
        return [clean(addr.lower()) for _, addr in getaddresses(values) if addr]
    except Exception as exc:
        warnings.append(f"{header} başlığı okunamadı: {exc}")
        return []


def _date(message: Message) -> datetime | None:
    try:
        if date := message.get("Date"):
            return parsedate_to_datetime(str(date))
    except Exception:
        return None
    return None


def _text(part: EmailMessage, warnings: list[str]) -> str:
    """Metin parçasını çözer; karakter seti tanınmıyor ya da bozuksa yerine koyarak çözer."""
    try:
        content = part.get_content()
        if isinstance(content, str):
            return content
    except (LookupError, UnicodeError, ValueError, AssertionError) as exc:
        name = type(exc).__name__
        warnings.append(f"metin tam çözülemedi ({name}); okunamayan karakterler {REPLACEMENT} oldu")
    payload = part.get_payload(decode=True)
    if not isinstance(payload, bytes):
        return ""
    charset = part.get_content_charset() or "utf-8"
    try:
        codecs.lookup(charset)
    except LookupError:
        charset = "utf-8"
    return payload.decode(charset, errors="replace")


def parse_rfc822(raw: bytes) -> IncomingEmail:
    message = message_from_bytes(raw, policy=policy.default)
    if not isinstance(message, EmailMessage):
        raise TypeError("Beklenmeyen e-posta nesnesi")
    warnings: list[str] = []

    body = ""
    part = message.get_body(preferencelist=("plain", "html"))
    if isinstance(part, EmailMessage):
        content = _text(part, warnings)
        body = html_to_text(content) if part.get_content_type() == "text/html" else content

    attachments = []
    for index, attachment in enumerate(message.iter_attachments()):
        try:
            payload = attachment.get_payload(decode=True)
        except Exception as exc:  # bozuk base64/quoted-printable: bu ek atlanır, e-posta kalır
            warnings.append(f"{index + 1}. ek çözülemedi: {exc}")
            continue
        if not isinstance(payload, bytes):
            continue
        try:
            filename = clean(attachment.get_filename() or "") or f"ek-{index + 1}"
        except Exception as exc:
            warnings.append(f"ek adı okunamadı: {exc}")
            filename = f"ek-{index + 1}"
        attachments.append(
            IncomingAttachment(
                filename=filename, mime=attachment.get_content_type(), content=payload
            )
        )

    return IncomingEmail(
        message_id=_header(message, "Message-ID", warnings).strip() or None,
        from_addr=clean(parseaddr(_header(message, "From", warnings))[1].lower()),
        to_addrs=_addresses(message, "To", warnings),
        cc_addrs=_addresses(message, "Cc", warnings),
        subject=_header(message, "Subject", warnings),
        body_text=clean(body).strip(),
        received_at=_date(message),
        attachments=attachments,
        parse_warnings=list(dict.fromkeys(warnings)),
    )


def parse_or_fallback(raw: bytes) -> IncomingEmail:
    """`parse_rfc822`; olmazsa ya da metin büyük ölçüde okunamıyorsa ham e-postayı ek olarak
    taşıyan, `parse_problem` dolu (karar motoru modeli çağırmaz, insana gider) bir kayıt."""
    raw_attachment = IncomingAttachment(RAW_FILENAME, RAW_MIME, raw)
    try:
        parsed = parse_rfc822(raw)
    except Exception as exc:
        problem = f"{type(exc).__name__}: {exc}"[:500]
    else:
        ratio = replacement_ratio(parsed.body_text)
        if not (parsed.from_addr or parsed.subject or parsed.message_id):
            problem = "e-posta başlıkları okunamadı (kimden, konu, Message-ID yok)"
        elif ratio > MAX_REPLACEMENT_RATIO:
            problem = f"metnin %{round(ratio * 100)}'i okunamadı (karakter seti)"
        else:
            return parsed
        # Okunabilen alanlar kalır; ham hâli eklenir, model çağrılmaz.
        return dataclasses.replace(
            parsed, attachments=[*parsed.attachments, raw_attachment], parse_problem=problem
        )

    try:
        message = message_from_bytes(raw, policy=policy.compat32)  # hoşgörülü, ham başlıklar
    except Exception:
        message = Message()
    ignored: list[str] = []
    return IncomingEmail(
        message_id=_header(message, "Message-ID", ignored).strip() or None,
        from_addr=clean(parseaddr(_header(message, "From", ignored))[1].lower()),
        to_addrs=_addresses(message, "To", ignored),
        cc_addrs=_addresses(message, "Cc", ignored),
        subject=_header(message, "Subject", ignored),
        body_text="",
        received_at=_date(message),
        attachments=[raw_attachment],
        parse_problem=problem,
    )
