"""Satın Alma ajanı (v1 kapsamı 3.6; ADR-015, ADR-016).

- `new_quote`: ekteki (yoksa gövdedeki) her belge → çıkar → doğrula → `record_quote`; aynı talebe
  başka tedarikçi teklifi varsa → `purchase_draft`. Aynı tedarikçi + teklif no + aynı içerik zaten
  kayıtlı ya da onay bekliyorsa tekrar önerilmez; farklı içerikse revizyon uyarısıyla önerilir.
- `price_update`: fiyat listesi → önceki fiyatla fark → `update_supplier_prices`.
- `order_status_inquiry`, `supplier_complaint`: referansları kayıtlarda ara → `reply_draft`
  (yalnızca taslak, gönderilmez).
- `purchase_request`: iç talep → `create_purchase_request`.
"""

from collections.abc import Callable
from decimal import Decimal

from flowpilot.core.registry import AgentContext, ProposalDraft
from flowpilot.departments.procurement import internal_request, pricing, replies
from flowpilot.departments.procurement.comparison import compare
from flowpilot.departments.procurement.extraction import extract_quote
from flowpilot.departments.procurement.validation import (
    Issue,
    QuoteData,
    fingerprint,
    norm_quote_no,
    norm_supplier,
    validate,
)
from flowpilot.llm import LLMClient

PRIORITY_LABEL = {"low": "düşük", "normal": "normal", "high": "yüksek", "urgent": "acil"}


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


def _quote_key(quote: QuoteData) -> tuple[str, str]:
    return norm_supplier(quote.supplier), norm_quote_no(quote.quote_no)


class ProcurementAgent:
    def __init__(self, llm_factory: Callable[[], LLMClient]) -> None:
        self._llm_factory = llm_factory
        self._llm: LLMClient | None = None

    @property
    def llm(self) -> LLMClient:
        if self._llm is None:
            self._llm = self._llm_factory()
        return self._llm

    def handle(self, context: AgentContext) -> list[ProposalDraft]:
        if context.intent == "new_quote":
            return self._new_quote(context)
        if context.intent == "price_update":
            return self._price_update(context)
        if context.intent in ("order_status_inquiry", "supplier_complaint"):
            return self._reply(context)
        if context.intent == "purchase_request":
            return self._purchase_request(context)
        context.note("Bu konu türü için Satın Alma ajanının yapacağı bir iş yok")
        return []

    def _price_update(self, context: AgentContext) -> list[ProposalDraft]:
        sources = [(a.filename, a.text) for a in context.attachments if a.text and a.text.strip()]
        if not sources and context.body_text.strip():
            sources = [("e-posta gövdesi", context.body_text)]
        if not sources:
            context.note("E-postada okunabilir metin ya da ek yok")
        domain = context.from_addr.rsplit("@", 1)[-1]
        drafts = []
        for filename, text in sources:
            assert text is not None
            extraction = pricing.extract_price_list(
                self.llm,
                sender=context.from_addr,
                subject=context.subject,
                body=context.body_text,
                filename=filename,
                text=text,
            )
            if not extraction.is_price_list:
                context.note(f"{filename}: fiyat listesi bulunamadı")
                continue
            supplier = (extraction.supplier or "").strip()
            codes = [i.product_code for i in extraction.items if i.product_code]
            currency = (extraction.currency or "").upper() or None
            known = (
                context.tools.call(
                    "known_prices", supplier=supplier, codes=codes, currency=currency
                )
                if supplier and codes
                else {}
            )
            data = pricing.build_update(
                extraction,
                context.body_text + "\n" + text,
                source_filename=filename,
                fallback_supplier=f"Bilinmeyen tedarikçi ({domain})",
                known=known,
            )
            drafts.append(
                ProposalDraft(
                    "update_supplier_prices", data.model_dump(mode="json"), pricing.summary(data)
                )
            )
        return drafts

    def _reply(self, context: AgentContext) -> list[ProposalDraft]:
        kind = context.intent or ""
        references = replies.references_in(context.subject, context.body_text)
        records = context.tools.call("find_records", references=references) if references else []
        data = replies.draft_reply(
            self.llm,
            kind=kind,
            sender=context.from_addr,
            subject=context.subject,
            body=context.body_text,
            records=records,
            references=references,
        )
        label = replies.KIND_LABEL.get(kind, kind)
        found = "kayıt bulundu" if records else "kayıt bulunamadı"
        return [
            ProposalDraft(
                "reply_draft",
                data.model_dump(mode="json"),
                f"Yanıt taslağı ({label}, öncelik: {PRIORITY_LABEL[data.priority]}; {found})",
            )
        ]

    def _purchase_request(self, context: AgentContext) -> list[ProposalDraft]:
        extraction = internal_request.extract_request(
            self.llm,
            sender=context.from_addr,
            subject=context.subject,
            body=context.body_text,
            received=context.received_at[:10],
        )
        data = internal_request.build_request(
            extraction, context.subject + "\n" + context.body_text
        )
        return [
            ProposalDraft(
                "create_purchase_request",
                data.model_dump(mode="json"),
                internal_request.summary(data),
            )
        ]

    def _new_quote(self, context: AgentContext) -> list[ProposalDraft]:
        sender_domain = context.from_addr.rsplit("@", 1)[-1]
        sources = [(a.filename, a.text) for a in context.attachments if a.text and a.text.strip()]
        if not sources and context.body_text.strip():
            sources = [("e-posta gövdesi", context.body_text)]
        if not sources:
            context.note("E-postada okunabilir metin ya da ek yok")

        drafts: list[ProposalDraft] = []
        quotes: list[QuoteData] = []
        seen: set[tuple[str, str]] = set()  # aynı e-postada aynı teklifin ikinci kopyası
        for filename, text in sources:
            assert text is not None
            extraction = extract_quote(
                self.llm,
                sender=context.from_addr,
                subject=context.subject,
                filename=filename,
                text=text,
            )
            if not extraction.is_quote:
                context.note(f"{filename}: teklif bulunamadı")
                continue
            quote = validate(
                extraction,
                text,
                source_filename=filename,
                fallback_supplier=f"Bilinmeyen tedarikçi ({sender_domain})",
            )
            key = (norm_quote_no(quote.quote_no), fingerprint(quote))
            if key[0] and key in seen:
                context.note(f"{filename}: aynı teklifin ikinci kopyası, bir kez önerildi")
                continue
            if self._is_repeat(context, quote):
                context.note(
                    f"{filename}: {quote.supplier} teklifi ({quote.quote_no}) aynen daha önce "
                    "kaydedilmiş ya da onay bekliyor; yeniden önerilmedi"
                )
                continue
            seen.add(key)
            quotes.append(quote)
            drafts.append(
                ProposalDraft("record_quote", quote.model_dump(mode="json"), quote_summary(quote))
            )

        # Taslak yalnızca yeni ya da revize teklif gelen talepler için: tekrarlar yeni bilgi değil.
        for request_no in sorted({q.request_no for q in quotes if q.request_no}):
            current = [q for q in quotes if q.request_no == request_no]
            # Revize teklif gelince aynı tedarikçinin eski teklifi karşılaştırmadan çıkar (ad ve
            # numara farklı yazılmış olabilir).
            known = {_quote_key(q) for q in current}
            recorded = [
                QuoteData.model_validate(item)
                for item in context.tools.call("open_quotes", request_no=request_no)
            ]
            others = [q for q in recorded if _quote_key(q) not in known]
            draft = compare(request_no, current + others)
            if draft is not None:
                suppliers = sorted({line.chosen.supplier for line in draft.lines})
                drafts.append(
                    ProposalDraft(
                        "purchase_draft",
                        draft.model_dump(mode="json"),
                        f"{request_no} için satın alma taslağı: {len(draft.lines)} kalem, "
                        f"{money(draft.total, 'TRY')} ({', '.join(suppliers)})",
                    )
                )
        return drafts

    @staticmethod
    def _is_repeat(context: AgentContext, quote: QuoteData) -> bool:
        """Aynı teklif zaten kayıtlı/onay bekliyorsa True: aynı numara ve aynı içerik (içerik
        birebir aynıysa tedarikçi adı farklı çıkarılmış olabilir, yine tekrardır). Aynı tedarikçi
        + aynı numara ama farklı içerikse teklife revizyon uyarısı ekler ve False döner.
        Teklif no yoksa tekrar anlaşılamaz: False."""
        if not norm_quote_no(quote.quote_no):
            return False
        existing = context.tools.call(
            "find_quote", supplier=quote.supplier, quote_no=quote.quote_no
        )
        mine = fingerprint(quote)
        if any(e["fingerprint"] == mine for e in existing):
            return True
        for e in (e for e in existing if e["same_supplier"]):
            state = "kaydedilmiş" if e["source"] == "recorded" else "kayıt önerisi onay bekliyor"
            total = money(Decimal(e["total"]), e["currency"]) if e["total"] else "tutar yok"
            day = ".".join(reversed(e["date"].split("-")))
            quote.issues.append(
                Issue(
                    field="quote_no",
                    level="warning",
                    message=(
                        f"Bu teklif numarası {day} tarihinde farklı içerikle {state} ({total}): "
                        "revizyon olabilir, eskisini kontrol edin"
                    ),
                )
            )
        return False
