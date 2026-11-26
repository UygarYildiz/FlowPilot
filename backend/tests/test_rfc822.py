from email.message import EmailMessage

import pytest

from flowpilot.core.ingestion.rfc822 import html_to_text, parse_rfc822


def _message() -> EmailMessage:
    message = EmailMessage()
    message["From"] = "Mert Özkan <Satis@OzkanRulman.example>"
    message["To"] = "Satın Alma <satinalma@atlas-endustri.example>, x@atlas-endustri.example"
    message["Cc"] = "kalite@atlas-endustri.example"
    message["Subject"] = "Fiyat teklifi — SAT-2026-031"
    message["Message-ID"] = "<abc123@ozkanrulman.example>"
    message["Date"] = "Wed, 18 Nov 2026 10:15:00 +0300"
    message.set_content("Teklifimiz ektedir.\nSaygılarımızla")
    message.add_alternative("<p>Teklifimiz <b>ektedir</b>.</p>", subtype="html")
    message.add_attachment(
        b"%PDF-1.4 ...", maintype="application", subtype="pdf", filename="teklif.pdf"
    )
    return message


def test_parses_headers_body_and_attachments() -> None:
    parsed = parse_rfc822(_message().as_bytes())
    assert parsed.message_id == "<abc123@ozkanrulman.example>"
    assert parsed.from_addr == "satis@ozkanrulman.example"
    assert parsed.to_addrs == ["satinalma@atlas-endustri.example", "x@atlas-endustri.example"]
    assert parsed.cc_addrs == ["kalite@atlas-endustri.example"]
    assert parsed.subject == "Fiyat teklifi — SAT-2026-031"
    assert parsed.body_text == "Teklifimiz ektedir.\nSaygılarımızla"
    assert parsed.received_at is not None and parsed.received_at.utcoffset() is not None
    assert [(a.filename, a.mime) for a in parsed.attachments] == [("teklif.pdf", "application/pdf")]
    assert parsed.attachments[0].content == b"%PDF-1.4 ..."


def test_html_only_body_is_converted_to_text() -> None:
    message = EmailMessage()
    message["From"] = "a@b.example"
    message["Subject"] = "Bilgi"
    message.set_content(
        "<div>Merhaba</div><script>x()</script><p>Sevkiyat yarın</p>", subtype="html"
    )
    parsed = parse_rfc822(message.as_bytes())
    assert parsed.body_text == "Merhaba\nSevkiyat yarın"
    assert parsed.message_id is None


def test_html_to_text_skips_style() -> None:
    assert html_to_text("<style>p{}</style><p>a</p><br>b") == "a\nb"


# ---------- Bozuk e-posta kaybolmaz (ADR-021) ----------

UNKNOWN_CHARSET = (
    b"From: Tedarikci <satis@tedarikci.example>\r\n"
    b"To: satinalma@atlas-endustri.example\r\n"
    b"Subject: Fiyat listesi\r\n"
    b"Message-ID: <bozuk1@tedarikci.example>\r\n"
    b"Content-Type: text/plain; charset=x-bilinmeyen-9\r\n"
    b"Content-Transfer-Encoding: 8bit\r\n\r\n"
    b"Merhaba, fiyat listemiz ektedir. \xfe\xfd\r\n"
)


def test_unknown_charset_is_decoded_with_replacement_and_warned() -> None:
    from flowpilot.core.ingestion.rfc822 import parse_or_fallback

    email = parse_or_fallback(UNKNOWN_CHARSET)

    assert email.parse_problem is None
    assert email.body_text.startswith("Merhaba, fiyat listemiz ektedir.")
    assert "�" in email.body_text  # okunamayan baytlar kaybolmaz, işaretlenir
    assert email.parse_warnings and "metin tam çözülemedi" in email.parse_warnings[0]
    assert email.from_addr == "satis@tedarikci.example"


def test_bad_bytes_in_declared_charset_are_replaced() -> None:
    from flowpilot.core.ingestion.rfc822 import parse_rfc822

    raw = UNKNOWN_CHARSET.replace(b"x-bilinmeyen-9", b"utf-8")
    email = parse_rfc822(raw)

    assert "�" in email.body_text and email.body_text.startswith("Merhaba")


def test_clean_email_has_no_warnings() -> None:
    from flowpilot.core.ingestion.rfc822 import parse_rfc822

    raw = UNKNOWN_CHARSET.replace(b"x-bilinmeyen-9", b"iso-8859-9")
    email = parse_rfc822(raw)

    assert email.parse_warnings == [] and email.body_text.endswith("ektedir. şı")


def test_unparseable_email_falls_back_to_raw_attachment(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from flowpilot.core.ingestion import rfc822

    def boom(raw: bytes) -> None:
        raise ValueError("bozuk yapı")

    monkeypatch.setattr(rfc822, "parse_rfc822", boom)
    email = rfc822.parse_or_fallback(UNKNOWN_CHARSET)

    assert email.parse_problem == "ValueError: bozuk yapı"
    assert email.message_id == "<bozuk1@tedarikci.example>"
    assert email.from_addr == "satis@tedarikci.example" and email.subject == "Fiyat listesi"
    assert email.body_text == ""
    [raw] = email.attachments
    assert (raw.filename, raw.mime, raw.content) == (
        "ham-eposta.eml",
        "message/rfc822",
        UNKNOWN_CHARSET,
    )


def test_garbage_bytes_still_produce_a_record() -> None:
    from flowpilot.core.ingestion.rfc822 import parse_or_fallback

    email = parse_or_fallback(b"\x00\xff\xfe not an email at all")

    assert email.parse_problem and "başlıkları okunamadı" in email.parse_problem
    assert email.attachments[-1].filename == "ham-eposta.eml"  # kayıt var, ham hâli ekte


def test_fallback_decodes_encoded_word_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    from flowpilot.core.ingestion import rfc822

    def boom(raw: bytes) -> None:
        raise ValueError("bozuk")

    monkeypatch.setattr(rfc822, "parse_rfc822", boom)
    raw = (
        b"From: =?utf-8?b?w5Z6a2Fu?= <satis@ozkan.example>\r\n"
        b"Subject: =?utf-8?b?xZ5pa2F5ZXQ=?=\r\n\r\nx"
    )
    email = rfc822.parse_or_fallback(raw)

    assert email.subject == "Şikayet" and email.from_addr == "satis@ozkan.example"


def test_raw_8bit_header_and_nul_are_cleaned_for_database() -> None:
    from flowpilot.core.ingestion.rfc822 import parse_or_fallback

    raw = (
        b"From: satis@tedarikci.example\r\nSubject: Fiyat \xfe\xfd listesi\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Merhaba\x00 d\xc3\xbcnya, teklif ektedir.\r\n"
    )
    email = parse_or_fallback(raw)

    for text in (email.subject, email.body_text, email.from_addr):
        text.encode("utf-8")  # surrogate kalmadı (PostgreSQL reddederdi)
        assert "\x00" not in text
    assert email.body_text == "Merhaba dünya, teklif ektedir."
    assert email.subject.startswith("Fiyat") and email.subject.endswith("listesi")


def test_broken_attachment_is_skipped_but_email_kept() -> None:
    from flowpilot.core.ingestion.rfc822 import parse_or_fallback

    raw = (
        b"From: satis@tedarikci.example\r\nSubject: Teklif\r\nMIME-Version: 1.0\r\n"
        b'Content-Type: multipart/mixed; boundary="B"\r\n\r\n'
        b"--B\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nTeklif ektedir.\r\n"
        b"--B\r\nContent-Type: application/pdf\r\n"
        b'Content-Disposition: attachment; filename="a.pdf"\r\n'
        b"Content-Transfer-Encoding: base64\r\n\r\nQUJD!!!bozuk=\r\n--B--\r\n"
    )
    email = parse_or_fallback(raw)

    assert email.parse_problem is None and email.body_text == "Teklif ektedir."


def test_mostly_unreadable_body_goes_to_human_with_raw_copy() -> None:
    from flowpilot.core.ingestion.rfc822 import parse_or_fallback

    raw = UNKNOWN_CHARSET.replace(b"Merhaba, fiyat listemiz ektedir. ", b"\xfe\xfd\xf0" * 30)
    email = parse_or_fallback(raw)

    assert email.parse_problem and "okunamadı" in email.parse_problem
    assert email.subject == "Fiyat listesi"  # okunabilen alanlar kalır
    assert email.attachments[-1].filename == "ham-eposta.eml"


def test_broken_html_body_does_not_fail() -> None:
    from flowpilot.core.ingestion.rfc822 import html_to_text

    assert html_to_text("<p>Merhaba <b>dünya<!-- kapanmayan yorum").startswith("Merhaba")
