"""Çıkarılan teklifin deterministik doğrulaması (ADR-015, kriter 5).

Hiçbir değer düzeltilmez ya da tahmin edilmez. Tutmayan alan `Issue` ile işaretlenir:
- `error`: kaynakta yok, aritmetik tutmuyor, zorunlu alan eksik → bu sayıya güvenilmez.
- `warning`: katalogda yok, süresi geçmiş, tedarikçi adı yok → bilgi.
"""

import hashlib
import json
import re
from contextlib import suppress
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, Field

from flowpilot.departments.procurement.catalog import DEMO_FX_TRY, PRODUCTS
from flowpilot.departments.procurement.extraction import QuoteExtraction

TOLERANCE = Decimal("0.01")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


class Issue(BaseModel):
    field: str
    level: Literal["error", "warning"]
    message: str


class QuoteLineData(BaseModel):
    product_code: str | None = None
    description: str = ""
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None
    line_total: Decimal | None = None
    lead_time_days: int | None = None


class QuoteData(BaseModel):
    """`record_quote` önerisinin verisi: çıkarılan + doğrulanan teklif."""

    source_filename: str
    supplier: str
    quote_no: str | None = None
    request_no: str | None = None
    currency: str | None = None
    valid_until: date | None = None
    lines: list[QuoteLineData] = Field(default_factory=list)
    subtotal: Decimal | None = None
    vat: Decimal | None = None
    total: Decimal | None = None
    issues: list[Issue] = Field(default_factory=list)

    def has_errors(self) -> bool:
        return any(i.level == "error" for i in self.issues)

    def flagged(self, field: str) -> bool:
        return any(i.field == field and i.level == "error" for i in self.issues)


def _num(value: Decimal | None) -> str | None:
    return None if value is None else format(value.normalize(), "f")


_TR_LOWER = str.maketrans({"İ": "i", "I": "ı"})
# Şirket türü ekleri: "Özkan Rulman San. ve Tic. Ltd. Şti." ile "Özkan Rulman" aynı tedarikçi.
_COMPANY_WORDS = {
    "san", "sanayi", "tic", "ticaret", "ve", "ltd", "şti", "sti", "a", "ş", "as", "aş",
    "inc", "co", "llc", "gmbh",
}  # fmt: skip


def _fold(text: str | None) -> str:
    return (text or "").translate(_TR_LOWER).casefold()


def norm_supplier(name: str | None) -> str:
    words = re.sub(r"[^\w\s]", " ", _fold(name)).split()
    while words and words[-1] in _COMPANY_WORDS:
        words.pop()
    return " ".join(words)


def norm_quote_no(value: str | None) -> str:
    """ "TK-2611-07", "TK 2611 07" ve "tk/2611.07" aynı numara."""
    return re.sub(r"[^0-9a-zçğıöşü]", "", _fold(value))


def fingerprint(quote: QuoteData) -> str:
    """Teklifin içeriği (tedarikçi adı ve teklif no hariç): para birimi, talep no, geçerlilik,
    ara toplam/KDV/toplam ve satırlar (kod, kodsuzsa açıklama, miktar, birim, fiyat, tutar,
    termin; sıradan bağımsız). Aynı numara + aynı parmak izi = aynı teklif tekrar gelmiş;
    geçerlilik ya da termin değişikliği revizyondur."""
    lines = sorted(
        json.dumps(
            [
                _fold(line.product_code),
                "" if line.product_code else " ".join(_fold(line.description).split()),
                _num(line.quantity),
                _fold(line.unit),
                _num(line.unit_price),
                _num(line.line_total),
                line.lead_time_days,
            ]
        )
        for line in quote.lines
    )
    content = {
        "currency": (quote.currency or "").upper(),
        "request_no": norm_quote_no(quote.request_no),
        "valid_until": quote.valid_until.isoformat() if quote.valid_until else None,
        "subtotal": _num(quote.subtotal),
        "vat": _num(quote.vat),
        "total": _num(quote.total),
        "lines": lines,
    }
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def _variants(token: str) -> set[Decimal]:
    """Bir sayı yazımının TR (1.234,56) ve EN (1,234.56) okumalarının hepsi."""
    t = token.strip(".,")
    found: set[Decimal] = set()

    def add(s: str) -> None:
        with suppress(InvalidOperation):
            found.add(Decimal(s))

    if not t:
        return found
    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):
            add(t.replace(".", "").replace(",", "."))
        else:
            add(t.replace(",", ""))
    elif "," in t:
        if t.count(",") == 1:
            add(t.replace(",", "."))
        add(t.replace(",", ""))
    elif "." in t:
        if t.count(".") == 1:
            add(t)
        add(t.replace(".", ""))
    else:
        add(t)
    return found


def numbers_in(text: str) -> set[Decimal]:
    numbers: set[Decimal] = set()
    for token in _NUMBER.findall(text):
        numbers |= _variants(token)
    return numbers


def to_decimal(value: float | int | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(repr(value)) if isinstance(value, float) else Decimal(value)


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def validate(
    extraction: QuoteExtraction,
    source_text: str,
    *,
    source_filename: str,
    fallback_supplier: str,
    today: date | None = None,
) -> QuoteData:
    today = today or date.today()
    issues: list[Issue] = []
    seen = numbers_in(source_text)

    def grounded(field: str, value: Decimal | int | None) -> None:
        if value is not None and Decimal(value) not in seen:
            issues.append(Issue(field=field, level="error", message="Bu sayı belgede geçmiyor."))

    supplier = (extraction.supplier or "").strip()
    if not supplier:
        supplier = fallback_supplier
        issues.append(
            Issue(field="supplier", level="warning", message="Tedarikçi adı belgede bulunamadı.")
        )

    currency = (extraction.currency or "").strip().upper() or None
    if currency is None:
        issues.append(Issue(field="currency", level="error", message="Para birimi belgede yok."))
    elif currency not in DEMO_FX_TRY:
        issues.append(
            Issue(field="currency", level="warning", message=f"Bilinmeyen para birimi: {currency}")
        )

    valid_until = parse_date(extraction.valid_until)
    if extraction.valid_until and valid_until is None:
        issues.append(
            Issue(field="valid_until", level="warning", message="Geçerlilik tarihi okunamadı.")
        )
    elif valid_until is not None and valid_until < today:
        issues.append(
            Issue(
                field="valid_until", level="warning", message="Teklifin geçerlilik süresi dolmuş."
            )
        )

    lines: list[QuoteLineData] = []
    computed_sum = Decimal(0)
    sum_known = True
    for index, raw in enumerate(extraction.lines):
        prefix = f"lines[{index}]"
        line = QuoteLineData(
            product_code=(raw.product_code or "").strip() or None,
            description=(raw.description or "").strip(),
            quantity=to_decimal(raw.quantity),
            unit=raw.unit,
            unit_price=to_decimal(raw.unit_price),
            line_total=to_decimal(raw.line_total),
            lead_time_days=raw.lead_time_days,
        )
        lines.append(line)
        grounded(f"{prefix}.quantity", line.quantity)
        grounded(f"{prefix}.unit_price", line.unit_price)
        grounded(f"{prefix}.line_total", line.line_total)
        grounded(f"{prefix}.lead_time_days", line.lead_time_days)

        if line.quantity is None:
            issues.append(Issue(field=f"{prefix}.quantity", level="error", message="Miktar yok."))
        elif line.quantity <= 0:
            issues.append(
                Issue(
                    field=f"{prefix}.quantity",
                    level="error",
                    message="Miktar sıfırdan büyük değil.",
                )
            )
        if line.unit_price is None:
            issues.append(
                Issue(field=f"{prefix}.unit_price", level="error", message="Birim fiyat yok.")
            )
        if line.product_code is None:
            issues.append(
                Issue(field=f"{prefix}.product_code", level="warning", message="Ürün kodu yok.")
            )
        elif line.product_code not in PRODUCTS:
            issues.append(
                Issue(
                    field=f"{prefix}.product_code",
                    level="warning",
                    message="Ürün kodu katalogda yok.",
                )
            )

        if line.quantity is not None and line.unit_price is not None:
            product = line.quantity * line.unit_price
            if line.line_total is not None and abs(product - line.line_total) > TOLERANCE:
                for field in ("quantity", "unit_price", "line_total"):
                    issues.append(
                        Issue(
                            field=f"{prefix}.{field}",
                            level="error",
                            message=f"Miktar × birim fiyat ({product:.2f}) satır tutarını"
                            " tutmuyor.",
                        )
                    )
            computed_sum += line.line_total if line.line_total is not None else product
        elif line.line_total is not None:
            computed_sum += line.line_total
        else:
            sum_known = False

    subtotal, vat, total = (
        to_decimal(extraction.subtotal),
        to_decimal(extraction.vat),
        to_decimal(extraction.total),
    )
    grounded("subtotal", subtotal)
    grounded("vat", vat)
    grounded("total", total)
    tolerance = TOLERANCE * (len(lines) + 1)
    if subtotal is not None and sum_known and lines and abs(computed_sum - subtotal) > tolerance:
        issues.append(
            Issue(
                field="subtotal",
                level="error",
                message=f"Satırların toplamı ({computed_sum:.2f}) ara toplamı tutmuyor.",
            )
        )
    if subtotal is not None and vat is not None and total is not None:
        if abs(subtotal + vat - total) > TOLERANCE:
            issues.append(
                Issue(
                    field="total", level="error", message="Ara toplam + KDV genel toplamı tutmuyor."
                )
            )
    elif total is not None and vat is None and sum_known and lines:
        base = subtotal if subtotal is not None else computed_sum
        if abs(base - total) > tolerance:
            issues.append(
                Issue(
                    field="total",
                    level="warning",
                    message="Genel toplam satırlarla tutmuyor (KDV ayrı yazılmamış olabilir).",
                )
            )

    if not lines:
        issues.append(Issue(field="lines", level="error", message="Teklifte satır bulunamadı."))

    return QuoteData(
        source_filename=source_filename,
        supplier=supplier,
        quote_no=(extraction.quote_no or "").strip() or None,
        request_no=(extraction.request_no or "").strip() or None,
        currency=currency,
        valid_until=valid_until,
        lines=lines,
        subtotal=subtotal,
        vat=vat,
        total=total,
        issues=issues,
    )


def money(value: Decimal | None, currency: str | None) -> str:
    if value is None:
        return "tutar yok"
    text = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{text} {currency or ''}".strip()


def _quote_total(quote: QuoteData) -> Decimal | None:
    if quote.total is not None:
        return quote.total
    if quote.subtotal is not None:
        return quote.subtotal
    if quote.lines and all(
        line.line_total is not None or (line.quantity is not None and line.unit_price is not None)
        for line in quote.lines
    ):
        return sum(
            (
                line.line_total
                if line.line_total is not None
                else (line.quantity or Decimal(0)) * (line.unit_price or Decimal(0))
                for line in quote.lines
            ),
            Decimal(0),
        )
    return None


def quote_summary(quote: QuoteData) -> str:
    errors = sum(1 for i in quote.issues if i.level == "error")
    warnings = sum(1 for i in quote.issues if i.level == "warning")
    flags = []
    if errors:
        flags.append(f"{errors} şüpheli alan")
    if warnings:
        flags.append(f"{warnings} uyarı")
    tail = f" — {', '.join(flags)}" if flags else ""
    return (
        f"{quote.supplier} teklifini kaydet: {len(quote.lines)} kalem, "
        f"{money(_quote_total(quote), quote.currency)}{tail}"
    )


def revalidate_quote(old: QuoteData, data: QuoteData, *, today: date | None = None) -> QuoteData:
    """İnsan düzenlemesi sonrası deterministik doğrulama: eski AI kaynak-sayı uyarıları
    temizlenir; zorunlu alanlar, katalog ve aritmetik tutarlılık güncel verilere göre yeniden
    hesaplanır."""
    today = today or date.today()
    issues: list[Issue] = []

    supplier = data.supplier.strip()
    if not supplier:
        issues.append(Issue(field="supplier", level="warning", message="Tedarikçi adı boş."))

    quote_no = (data.quote_no or "").strip() or None
    request_no = (data.request_no or "").strip() or None
    if norm_quote_no(old.quote_no) == norm_quote_no(quote_no):
        for prev in old.issues:
            if prev.field == "quote_no" and prev.level == "warning":
                issues.append(prev)

    currency = (data.currency or "").strip().upper() or None
    if currency is None:
        issues.append(Issue(field="currency", level="error", message="Para birimi yok."))
    elif currency not in DEMO_FX_TRY:
        issues.append(
            Issue(field="currency", level="warning", message=f"Bilinmeyen para birimi: {currency}")
        )

    if data.valid_until is not None and data.valid_until < today:
        issues.append(
            Issue(
                field="valid_until", level="warning", message="Teklifin geçerlilik süresi dolmuş."
            )
        )

    lines: list[QuoteLineData] = []
    computed_sum = Decimal(0)
    sum_known = True
    for index, raw in enumerate(data.lines):
        prefix = f"lines[{index}]"
        line = QuoteLineData(
            product_code=(raw.product_code or "").strip() or None,
            description=raw.description.strip(),
            quantity=raw.quantity,
            unit=(raw.unit or "").strip() or None,
            unit_price=raw.unit_price,
            line_total=raw.line_total,
            lead_time_days=raw.lead_time_days,
        )
        lines.append(line)

        if line.quantity is None:
            issues.append(Issue(field=f"{prefix}.quantity", level="error", message="Miktar yok."))
        elif line.quantity <= 0:
            issues.append(
                Issue(
                    field=f"{prefix}.quantity",
                    level="error",
                    message="Miktar sıfırdan büyük değil.",
                )
            )
        if line.unit_price is None:
            issues.append(
                Issue(field=f"{prefix}.unit_price", level="error", message="Birim fiyat yok.")
            )
        if line.product_code is None:
            issues.append(
                Issue(field=f"{prefix}.product_code", level="warning", message="Ürün kodu yok.")
            )
        elif line.product_code not in PRODUCTS:
            issues.append(
                Issue(
                    field=f"{prefix}.product_code",
                    level="warning",
                    message="Ürün kodu katalogda yok.",
                )
            )

        if line.quantity is not None and line.unit_price is not None:
            product = line.quantity * line.unit_price
            if line.line_total is not None and abs(product - line.line_total) > TOLERANCE:
                for field in ("quantity", "unit_price", "line_total"):
                    issues.append(
                        Issue(
                            field=f"{prefix}.{field}",
                            level="error",
                            message=f"Miktar × birim fiyat ({product:.2f}) satır tutarını"
                            " tutmuyor.",
                        )
                    )
            computed_sum += line.line_total if line.line_total is not None else product
        elif line.line_total is not None:
            computed_sum += line.line_total
        else:
            sum_known = False

    tolerance = TOLERANCE * (len(lines) + 1)
    if (
        data.subtotal is not None
        and sum_known
        and lines
        and abs(computed_sum - data.subtotal) > tolerance
    ):
        issues.append(
            Issue(
                field="subtotal",
                level="error",
                message=f"Satırların toplamı ({computed_sum:.2f}) ara toplamı tutmuyor.",
            )
        )
    if data.subtotal is not None and data.vat is not None and data.total is not None:
        if abs(data.subtotal + data.vat - data.total) > TOLERANCE:
            issues.append(
                Issue(
                    field="total", level="error", message="Ara toplam + KDV genel toplamı tutmuyor."
                )
            )
    elif data.total is not None and data.vat is None and sum_known and lines:
        base = data.subtotal if data.subtotal is not None else computed_sum
        if abs(base - data.total) > tolerance:
            issues.append(
                Issue(
                    field="total",
                    level="warning",
                    message="Genel toplam satırlarla tutmuyor (KDV ayrı yazılmamış olabilir).",
                )
            )

    if not lines:
        issues.append(Issue(field="lines", level="error", message="Teklifte satır bulunamadı."))

    return QuoteData(
        source_filename=data.source_filename,
        supplier=supplier,
        quote_no=quote_no,
        request_no=request_no,
        currency=currency,
        valid_until=data.valid_until,
        lines=lines,
        subtotal=data.subtotal,
        vat=data.vat,
        total=data.total,
        issues=issues,
    )
