import { Plus, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { fieldLabel, PROPOSAL_EDIT_TEXT } from '../lib/text'
import { Alert, Button } from './ui'

interface EditorProps {
  type: string
  payload: Record<string, unknown>
  pending: boolean
  error: string | null
  onSave: (payload: Record<string, unknown>) => void
  onCancel: () => void
}

function asStr(v: unknown): string {
  if (v === null || v === undefined) return ''
  return String(v)
}

function parseOptionalNumber(raw: string): number | null {
  const trimmed = raw.trim().replace(',', '.')
  if (!trimmed) return null
  const num = Number(trimmed)
  return Number.isFinite(num) ? num : null
}

function parseOptionalDecimalStr(raw: string): string | null {
  const trimmed = raw.trim().replace(',', '.')
  return trimmed ? trimmed : null
}

function parseOptionalInt(raw: string): number | null {
  const trimmed = raw.trim()
  if (!trimmed) return null
  const num = Number.parseInt(trimmed, 10)
  return Number.isFinite(num) ? num : null
}

// ---------- 1. reply_draft ----------

function ReplyDraftEditor({ payload, pending, error, onSave, onCancel }: Omit<EditorProps, 'type'>) {
  const [to, setTo] = useState(() => asStr(payload.to))
  const [subject, setSubject] = useState(() => asStr(payload.subject))
  const [body, setBody] = useState(() => asStr(payload.body))

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSave({
      ...payload,
      to: to.trim(),
      subject: subject.trim(),
      body,
    })
  }

  return (
    <form className="mt-3 space-y-2.5" onSubmit={submit}>
      <label className="block">
        <span className="text-[12px] font-medium text-text">{fieldLabel('to')}</span>
        <input
          className="field mt-1"
          type="text"
          value={to}
          onChange={(e) => setTo(e.target.value)}
          required
        />
      </label>
      <label className="block">
        <span className="text-[12px] font-medium text-text">{fieldLabel('subject')}</span>
        <input
          className="field mt-1"
          type="text"
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
          required
        />
      </label>
      <label className="block">
        <span className="text-[12px] font-medium text-text">{fieldLabel('body')}</span>
        <textarea
          className="field mt-1 min-h-[11rem] leading-relaxed resize-y"
          rows={8}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          required
        />
      </label>
      {error && <Alert tone="danger">{error}</Alert>}
      <EditorActions pending={pending} onCancel={onCancel} />
    </form>
  )
}

// ---------- 2. create_purchase_request ----------

interface RequestItemRow {
  product_code: string
  description: string
  quantity: string
  unit: string
}

function PurchaseRequestEditor({
  payload,
  pending,
  error,
  onSave,
  onCancel,
}: Omit<EditorProps, 'type'>) {
  const [neededBy, setNeededBy] = useState(() => asStr(payload.needed_by).slice(0, 10))
  const [costCenter, setCostCenter] = useState(() => asStr(payload.cost_center))
  const [reason, setReason] = useState(() => asStr(payload.reason))
  const [items, setItems] = useState<RequestItemRow[]>(() => {
    const raw = Array.isArray(payload.items) ? (payload.items as Record<string, unknown>[]) : []
    return raw.map((it) => ({
      product_code: asStr(it.product_code),
      description: asStr(it.description),
      quantity: asStr(it.quantity),
      unit: asStr(it.unit),
    }))
  })

  const updateItem = (idx: number, patch: Partial<RequestItemRow>) =>
    setItems((prev) => prev.map((it, i) => (i === idx ? { ...it, ...patch } : it)))

  const addItem = () =>
    setItems((prev) => [...prev, { product_code: '', description: '', quantity: '', unit: 'adet' }])

  const removeItem = (idx: number) => setItems((prev) => prev.filter((_, i) => i !== idx))

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSave({
      ...payload,
      needed_by: neededBy.trim() || null,
      cost_center: costCenter.trim() || null,
      reason: reason.trim(),
      items: items.map((it) => ({
        product_code: it.product_code.trim() || null,
        description: it.description.trim(),
        quantity: parseOptionalNumber(it.quantity),
        unit: it.unit.trim() || null,
      })),
    })
  }

  return (
    <form className="mt-3 space-y-3" onSubmit={submit}>
      <div className="grid grid-cols-2 gap-2">
        <label className="block">
          <span className="text-[12px] font-medium text-text">{fieldLabel('needed_by')}</span>
          <input
            className="field mt-1"
            type="date"
            value={neededBy}
            onChange={(e) => setNeededBy(e.target.value)}
          />
        </label>
        <label className="block">
          <span className="text-[12px] font-medium text-text">{fieldLabel('cost_center')}</span>
          <input
            className="field mt-1"
            type="text"
            value={costCenter}
            onChange={(e) => setCostCenter(e.target.value)}
          />
        </label>
      </div>
      <label className="block">
        <span className="text-[12px] font-medium text-text">{fieldLabel('reason')}</span>
        <textarea
          className="field mt-1"
          rows={2}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
      </label>

      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-[12px] font-medium text-text">{fieldLabel('items')}</span>
          <Button type="button" variant="ghost" size="sm" onClick={addItem}>
            <Plus className="size-3.5" strokeWidth={1.75} aria-hidden />
            {PROPOSAL_EDIT_TEXT.addItemButton}
          </Button>
        </div>
        {items.map((item, idx) => (
          <div
            key={idx}
            className="rounded border border-border bg-surface-subtle/50 p-2 space-y-2"
          >
            <div className="grid grid-cols-[1fr_auto] gap-2 items-center">
              <div className="grid grid-cols-2 gap-2">
                <label className="block">
                  <span className="text-[11px] text-text-subtle">{fieldLabel('product_code')}</span>
                  <input
                    className="field mt-0.5 text-[12px]"
                    value={item.product_code}
                    onChange={(e) => updateItem(idx, { product_code: e.target.value })}
                  />
                </label>
                <label className="block">
                  <span className="text-[11px] text-text-subtle">{fieldLabel('description')}</span>
                  <input
                    className="field mt-0.5 text-[12px]"
                    value={item.description}
                    onChange={(e) => updateItem(idx, { description: e.target.value })}
                  />
                </label>
              </div>
              <button
                type="button"
                aria-label={`${idx + 1}. kalemi sil`}
                className="mt-4 p-1.5 rounded text-text-subtle hover:text-danger hover:bg-danger-soft cursor-pointer"
                onClick={() => removeItem(idx)}
              >
                <Trash2 className="size-3.5" strokeWidth={1.75} aria-hidden />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label className="block">
                <span className="text-[11px] text-text-subtle">{fieldLabel('quantity')}</span>
                <input
                  className="field mt-0.5 text-[12px] num"
                  type="number"
                  step="any"
                  value={item.quantity}
                  onChange={(e) => updateItem(idx, { quantity: e.target.value })}
                />
              </label>
              <label className="block">
                <span className="text-[11px] text-text-subtle">{fieldLabel('unit')}</span>
                <input
                  className="field mt-0.5 text-[12px]"
                  value={item.unit}
                  onChange={(e) => updateItem(idx, { unit: e.target.value })}
                />
              </label>
            </div>
          </div>
        ))}
      </div>
      {error && <Alert tone="danger">{error}</Alert>}
      <EditorActions pending={pending} onCancel={onCancel} />
    </form>
  )
}

// ---------- 3. record_quote ----------

interface QuoteLineRow {
  product_code: string
  description: string
  quantity: string
  unit: string
  unit_price: string
  line_total: string
  lead_time_days: string
}

function RecordQuoteEditor({
  payload,
  pending,
  error,
  onSave,
  onCancel,
}: Omit<EditorProps, 'type'>) {
  const [supplier, setSupplier] = useState(() => asStr(payload.supplier))
  const [quoteNo, setQuoteNo] = useState(() => asStr(payload.quote_no))
  const [requestNo, setRequestNo] = useState(() => asStr(payload.request_no))
  const [currency, setCurrency] = useState(() => asStr(payload.currency))
  const [validUntil, setValidUntil] = useState(() => asStr(payload.valid_until).slice(0, 10))
  const [subtotal, setSubtotal] = useState(() => asStr(payload.subtotal))
  const [vat, setVat] = useState(() => asStr(payload.vat))
  const [total, setTotal] = useState(() => asStr(payload.total))
  const [lines, setLines] = useState<QuoteLineRow[]>(() => {
    const raw = Array.isArray(payload.lines) ? (payload.lines as Record<string, unknown>[]) : []
    return raw.map((l) => ({
      product_code: asStr(l.product_code),
      description: asStr(l.description),
      quantity: asStr(l.quantity),
      unit: asStr(l.unit),
      unit_price: asStr(l.unit_price),
      line_total: asStr(l.line_total),
      lead_time_days: asStr(l.lead_time_days),
    }))
  })

  const updateLine = (idx: number, patch: Partial<QuoteLineRow>) =>
    setLines((prev) => prev.map((l, i) => (i === idx ? { ...l, ...patch } : l)))

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSave({
      ...payload,
      supplier: supplier.trim(),
      quote_no: quoteNo.trim() || null,
      request_no: requestNo.trim() || null,
      currency: currency.trim().toUpperCase() || null,
      valid_until: validUntil.trim() || null,
      subtotal: parseOptionalDecimalStr(subtotal),
      vat: parseOptionalDecimalStr(vat),
      total: parseOptionalDecimalStr(total),
      lines: lines.map((l) => ({
        product_code: l.product_code.trim() || null,
        description: l.description.trim(),
        quantity: parseOptionalDecimalStr(l.quantity),
        unit: l.unit.trim() || null,
        unit_price: parseOptionalDecimalStr(l.unit_price),
        line_total: parseOptionalDecimalStr(l.line_total),
        lead_time_days: parseOptionalInt(l.lead_time_days),
      })),
    })
  }

  return (
    <form className="mt-3 space-y-3" onSubmit={submit}>
      <p className="text-[11px] font-medium uppercase tracking-wide text-text-subtle">
        {PROPOSAL_EDIT_TEXT.headerSection}
      </p>
      <div className="grid grid-cols-2 gap-2">
        <label className="block col-span-2">
          <span className="text-[12px] font-medium text-text">{fieldLabel('supplier')}</span>
          <input
            className="field mt-1"
            value={supplier}
            onChange={(e) => setSupplier(e.target.value)}
            required
          />
        </label>
        <label className="block">
          <span className="text-[12px] font-medium text-text">{fieldLabel('quote_no')}</span>
          <input
            className="field mt-1"
            value={quoteNo}
            onChange={(e) => setQuoteNo(e.target.value)}
          />
        </label>
        <label className="block">
          <span className="text-[12px] font-medium text-text">{fieldLabel('request_no')}</span>
          <input
            className="field mt-1"
            value={requestNo}
            onChange={(e) => setRequestNo(e.target.value)}
          />
        </label>
        <label className="block">
          <span className="text-[12px] font-medium text-text">{fieldLabel('currency')}</span>
          <input
            className="field mt-1"
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
          />
        </label>
        <label className="block">
          <span className="text-[12px] font-medium text-text">{fieldLabel('valid_until')}</span>
          <input
            className="field mt-1"
            type="date"
            value={validUntil}
            onChange={(e) => setValidUntil(e.target.value)}
          />
        </label>
      </div>
      <div className="grid grid-cols-3 gap-2">
        <label className="block">
          <span className="text-[12px] font-medium text-text">{fieldLabel('subtotal')}</span>
          <input
            className="field mt-1 num"
            type="number"
            step="any"
            value={subtotal}
            onChange={(e) => setSubtotal(e.target.value)}
          />
        </label>
        <label className="block">
          <span className="text-[12px] font-medium text-text">{fieldLabel('vat')}</span>
          <input
            className="field mt-1 num"
            type="number"
            step="any"
            value={vat}
            onChange={(e) => setVat(e.target.value)}
          />
        </label>
        <label className="block">
          <span className="text-[12px] font-medium text-text">{fieldLabel('total')}</span>
          <input
            className="field mt-1 num"
            type="number"
            step="any"
            value={total}
            onChange={(e) => setTotal(e.target.value)}
          />
        </label>
      </div>

      <div className="space-y-2">
        <p className="text-[11px] font-medium uppercase tracking-wide text-text-subtle">
          {PROPOSAL_EDIT_TEXT.linesSection} ({lines.length})
        </p>
        {lines.map((line, idx) => (
          <div
            key={idx}
            className="rounded border border-border bg-surface-subtle/50 p-2 space-y-2"
          >
            <p className="text-[12px] font-medium text-text">
              {line.product_code || `${idx + 1}. satır`}
              {line.description && ` · ${line.description}`}
            </p>
            <div className="grid grid-cols-2 gap-2">
              <label className="block">
                <span className="text-[11px] text-text-subtle">
                  {fieldLabel('quantity')} ({idx + 1})
                </span>
                <input
                  className="field mt-0.5 text-[12px] num"
                  type="number"
                  step="any"
                  value={line.quantity}
                  onChange={(e) => updateLine(idx, { quantity: e.target.value })}
                />
              </label>
              <label className="block">
                <span className="text-[11px] text-text-subtle">
                  {fieldLabel('unit_price')} ({idx + 1})
                </span>
                <input
                  className="field mt-0.5 text-[12px] num"
                  type="number"
                  step="any"
                  value={line.unit_price}
                  onChange={(e) => updateLine(idx, { unit_price: e.target.value })}
                />
              </label>
              <label className="block">
                <span className="text-[11px] text-text-subtle">
                  {fieldLabel('line_total')} ({idx + 1})
                </span>
                <input
                  className="field mt-0.5 text-[12px] num"
                  type="number"
                  step="any"
                  value={line.line_total}
                  onChange={(e) => updateLine(idx, { line_total: e.target.value })}
                />
              </label>
              <label className="block">
                <span className="text-[11px] text-text-subtle">
                  {fieldLabel('lead_time_days')} ({idx + 1})
                </span>
                <input
                  className="field mt-0.5 text-[12px] num"
                  type="number"
                  step="1"
                  value={line.lead_time_days}
                  onChange={(e) => updateLine(idx, { lead_time_days: e.target.value })}
                />
              </label>
            </div>
          </div>
        ))}
      </div>
      {error && <Alert tone="danger">{error}</Alert>}
      <EditorActions pending={pending} onCancel={onCancel} />
    </form>
  )
}

// ---------- 4. update_supplier_prices ----------

function SupplierPricesEditor({
  payload,
  pending,
  error,
  onSave,
  onCancel,
}: Omit<EditorProps, 'type'>) {
  const rawItems = Array.isArray(payload.items) ? (payload.items as Record<string, unknown>[]) : []
  const [prices, setPrices] = useState<string[]>(() => rawItems.map((it) => asStr(it.new_price)))

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSave({
      ...payload,
      items: rawItems.map((it, idx) => ({
        ...it,
        new_price: parseOptionalDecimalStr(prices[idx] ?? '') ?? it.new_price,
      })),
    })
  }

  return (
    <form className="mt-3 space-y-2.5" onSubmit={submit}>
      {rawItems.map((it, idx) => {
        const code = asStr(it.product_code)
        const desc = asStr(it.description)
        const prev = asStr(it.previous_price)
        return (
          <div
            key={code || idx}
            className="rounded border border-border bg-surface-subtle/50 p-2.5 space-y-1.5"
          >
            <p className="text-[12px] font-medium text-text">
              {code}
              {desc && <span className="font-normal text-text-muted"> · {desc}</span>}
            </p>
            {prev && (
              <p className="text-[11px] text-text-subtle">
                {fieldLabel('previous_price')}: <span className="num">{prev}</span>
              </p>
            )}
            <label className="block">
              <span className="text-[11px] text-text-subtle">
                {fieldLabel('new_price')} ({code || idx + 1})
              </span>
              <input
                className="field mt-0.5 text-[12px] num"
                type="number"
                step="any"
                value={prices[idx] ?? ''}
                onChange={(e) =>
                  setPrices((list) => list.map((v, i) => (i === idx ? e.target.value : v)))
                }
                required
              />
            </label>
          </div>
        )
      })}
      {error && <Alert tone="danger">{error}</Alert>}
      <EditorActions pending={pending} onCancel={onCancel} />
    </form>
  )
}

// ---------- 5. purchase_draft ----------

interface OfferLike {
  supplier: string
  quote_no?: string | null
  currency: string
  unit_price: string | number
  unit_price_try: string | number
  lead_time_days?: number | null
  valid_until?: string | null
}

function offerKey(o: OfferLike): string {
  return `${o.supplier}|${o.quote_no ?? ''}|${o.unit_price_try}`
}

function formatOfferOption(o: OfferLike): string {
  const lead = o.lead_time_days != null ? `, ${o.lead_time_days} gün` : ''
  return `${o.supplier} — ${o.unit_price_try} TRY${lead}`
}

function PurchaseDraftEditor({
  payload,
  pending,
  error,
  onSave,
  onCancel,
}: Omit<EditorProps, 'type'>) {
  const rawLines = Array.isArray(payload.lines) ? (payload.lines as Record<string, unknown>[]) : []
  const [selected, setSelected] = useState<string[]>(() =>
    rawLines.map((l) => offerKey(l.chosen as OfferLike)),
  )

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const nextLines = rawLines.map((line, idx) => {
      const currentChosen = line.chosen as OfferLike
      const alts = Array.isArray(line.alternatives) ? (line.alternatives as OfferLike[]) : []
      const allOffers = [currentChosen, ...alts]
      const chosenKey = selected[idx]
      const nextChosen = allOffers.find((o) => offerKey(o) === chosenKey) ?? currentChosen
      const nextAlts = allOffers.filter((o) => o !== nextChosen)
      return {
        ...line,
        chosen: nextChosen,
        alternatives: nextAlts,
      }
    })
    onSave({ ...payload, lines: nextLines })
  }

  return (
    <form className="mt-3 space-y-2.5" onSubmit={submit}>
      {rawLines.map((line, idx) => {
        const code = asStr(line.product_code)
        const desc = asStr(line.description)
        const qty = asStr(line.quantity)
        const currentChosen = line.chosen as OfferLike
        const alts = Array.isArray(line.alternatives) ? (line.alternatives as OfferLike[]) : []
        const allOffers = [currentChosen, ...alts]
        return (
          <div
            key={code || idx}
            className="rounded border border-border bg-surface-subtle/50 p-2.5 space-y-1.5"
          >
            <p className="text-[12px] font-medium text-text">
              {code}
              {desc && <span className="font-normal text-text-muted"> · {desc}</span>}
              {qty && <span className="font-normal text-text-subtle"> (miktar: {qty})</span>}
            </p>
            <label className="block">
              <span className="text-[11px] text-text-subtle">
                {PROPOSAL_EDIT_TEXT.supplierSelectLabel} ({code || idx + 1})
              </span>
              <select
                className="field mt-0.5 text-[12px]"
                value={selected[idx] ?? offerKey(currentChosen)}
                onChange={(e) =>
                  setSelected((list) => list.map((v, i) => (i === idx ? e.target.value : v)))
                }
              >
                {allOffers.map((o) => {
                  const key = offerKey(o)
                  return (
                    <option key={key} value={key}>
                      {formatOfferOption(o)}
                    </option>
                  )
                })}
              </select>
            </label>
          </div>
        )
      })}
      {error && <Alert tone="danger">{error}</Alert>}
      <EditorActions pending={pending} onCancel={onCancel} />
    </form>
  )
}

function EditorActions({ pending, onCancel }: { pending: boolean; onCancel: () => void }) {
  return (
    <div className="flex gap-2 pt-1">
      <Button type="submit" size="sm" disabled={pending}>
        {pending ? PROPOSAL_EDIT_TEXT.savingButton : PROPOSAL_EDIT_TEXT.saveButton}
      </Button>
      <Button type="button" variant="secondary" size="sm" disabled={pending} onClick={onCancel}>
        {PROPOSAL_EDIT_TEXT.cancelButton}
      </Button>
    </div>
  )
}

export default function ProposalEditor(props: EditorProps) {
  const { type, ...rest } = props
  if (type === 'reply_draft') return <ReplyDraftEditor {...rest} />
  if (type === 'create_purchase_request') return <PurchaseRequestEditor {...rest} />
  if (type === 'record_quote') return <RecordQuoteEditor {...rest} />
  if (type === 'update_supplier_prices') return <SupplierPricesEditor {...rest} />
  if (type === 'purchase_draft') return <PurchaseDraftEditor {...rest} />
  return null
}
