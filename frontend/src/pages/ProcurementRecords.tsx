import { useQuery } from '@tanstack/react-query'
import { Check, ChevronDown, ChevronUp, Copy, Download, ExternalLink, Search } from 'lucide-react'
import { Fragment, useState } from 'react'
import { Link } from 'react-router'
import { Alert, Badge, Button, EmptyState, PageHeader } from '../components/ui'
import {
  api,
  ApiError,
  type PurchaseDraftRecord,
  type PurchaseRequestRecord,
  type QuoteRecord,
  type ReplyRecord,
  type SupplierPriceRecord,
} from '../lib/api'
import { keys, useMe } from '../lib/hooks'
import { OUTBOUND_TEXT, PROCUREMENT_RECORDS_TEXT } from '../lib/text'

type TabKey = 'quotes' | 'purchase-drafts' | 'purchase-requests' | 'supplier-prices' | 'replies'

const TABS: TabKey[] = [
  'quotes',
  'purchase-drafts',
  'purchase-requests',
  'supplier-prices',
  'replies',
]

const CSV_TABS = new Set<TabKey>(['quotes', 'purchase-drafts', 'purchase-requests'])
const PAGE_SIZE = 25

function formatMoney(value: string | number | null | undefined, currency?: string | null): string {
  if (value === null || value === undefined || value === '') return '—'
  const num = Number(value)
  const formatted = Number.isFinite(num)
    ? num.toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : String(value)
  return currency ? `${formatted} ${currency}` : formatted
}

function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString('tr-TR', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

function formatTime(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return d.toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' })
}

function SourceEmailCell({
  emailId,
  subject,
}: {
  emailId: string | null
  subject: string | null
}) {
  if (!emailId) return <span className="text-text-subtle">—</span>
  return (
    <Link
      to={`/eposta/${emailId}`}
      className="inline-flex items-center gap-1 text-accent hover:underline max-w-[220px]"
      title={subject ?? PROCUREMENT_RECORDS_TEXT.openEmail}
    >
      <span className="truncate">{subject || PROCUREMENT_RECORDS_TEXT.openEmail}</span>
      <ExternalLink className="size-3 shrink-0" strokeWidth={1.75} aria-hidden />
    </Link>
  )
}

function ApproverCell({
  approvedBy,
  approvedAt,
}: {
  approvedBy: string | null
  approvedAt: string | null
}) {
  if (!approvedBy) return <span className="text-text-subtle">—</span>
  return (
    <div className="min-w-0">
      <p className="truncate text-[12px] text-text" title={approvedBy}>
        {approvedBy}
      </p>
      {approvedAt && <p className="num text-[11px] text-text-subtle">{formatDate(approvedAt)}</p>}
    </div>
  )
}

function OutboundBadge({ reply }: { reply: ReplyRecord }) {
  const ob = reply.outbound
  if (!ob) {
    return <Badge tone="neutral">{OUTBOUND_TEXT.savedNotSent}</Badge>
  }
  if (ob.status === 'sent') {
    const time = formatTime(ob.sent_at)
    return (
      <Badge tone="success">
        {OUTBOUND_TEXT.statusLabel.sent}
        {time ? ` ${time}` : ''}
      </Badge>
    )
  }
  if (ob.status === 'failed') {
    return (
      <Badge tone="danger" className="max-w-[200px] truncate">
        {OUTBOUND_TEXT.statusLabel.failed}
      </Badge>
    )
  }
  if (ob.status === 'queued' || ob.status === 'sending') {
    return <Badge tone="warning">{OUTBOUND_TEXT.statusLabel[ob.status]}</Badge>
  }
  return <Badge tone="neutral">{OUTBOUND_TEXT.statusLabel[ob.status]}</Badge>
}

export default function ProcurementRecords() {
  const me = useMe()
  const [tab, setTab] = useState<TabKey>('quotes')
  const [searchInput, setSearchInput] = useState('')
  const [queryText, setQueryText] = useState('')
  const [offset, setOffset] = useState(0)
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [copiedId, setCopiedId] = useState<string | null>(null)

  const canAccess =
    me.data?.role === 'admin' || Boolean(me.data?.departments.includes('procurement'))

  const records = useQuery({
    queryKey: keys.procurementRecords(tab, queryText, offset),
    enabled: canAccess,
    queryFn: async () => {
      switch (tab) {
        case 'quotes':
          return api.procurementQuotes(queryText, offset, PAGE_SIZE)
        case 'purchase-drafts':
          return api.procurementPurchaseDrafts(queryText, offset, PAGE_SIZE)
        case 'purchase-requests':
          return api.procurementPurchaseRequests(queryText, offset, PAGE_SIZE)
        case 'supplier-prices':
          return api.procurementSupplierPrices(queryText, offset, PAGE_SIZE)
        case 'replies':
          return api.procurementReplies(queryText, offset, PAGE_SIZE)
      }
    },
  })

  if (me.data && !canAccess) {
    return (
      <div className="p-5 lg:p-8 max-w-5xl">
        <Alert tone="danger">{PROCUREMENT_RECORDS_TEXT.forbidden}</Alert>
      </div>
    )
  }

  const switchTab = (next: TabKey) => {
    setTab(next)
    setOffset(0)
    setExpandedId(null)
  }

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault()
    setQueryText(searchInput.trim())
    setOffset(0)
    setExpandedId(null)
  }

  const copyReplyBody = async (id: string, body: string) => {
    try {
      await navigator.clipboard.writeText(body)
      setCopiedId(id)
      window.setTimeout(() => setCopiedId((cur) => (cur === id ? null : cur)), 2000)
    } catch {
      // Pano erişilemezse sessizce geç
    }
  }

  const total = records.data?.total ?? 0
  const items = records.data?.items ?? []
  const hasPrev = offset > 0
  const hasNext = offset + PAGE_SIZE < total
  const csvTab = CSV_TABS.has(tab)
    ? (tab as 'quotes' | 'purchase-drafts' | 'purchase-requests')
    : null

  return (
    <div className="p-5 lg:p-8 max-w-[1280px] space-y-5">
      <PageHeader
        title={PROCUREMENT_RECORDS_TEXT.pageTitle}
        subtitle={PROCUREMENT_RECORDS_TEXT.pageSubtitle}
        actions={
          csvTab ? (
            <a
              href={api.procurementCsvUrl(csvTab, queryText)}
              download
              className="btn btn-secondary btn-sm inline-flex items-center gap-1.5"
            >
              <Download className="size-3.5" strokeWidth={1.75} aria-hidden />
              {PROCUREMENT_RECORDS_TEXT.exportCsv}
            </a>
          ) : undefined
        }
      />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          role="tablist"
          aria-label={PROCUREMENT_RECORDS_TEXT.pageTitle}
          className="inline-flex flex-wrap gap-1 rounded-lg border border-border bg-surface p-1"
        >
          {TABS.map((t) => {
            const active = tab === t
            return (
              <button
                key={t}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => switchTab(t)}
                className={`rounded-md px-3 py-1.5 text-[13px] transition-colors cursor-pointer ${
                  active
                    ? 'bg-accent-soft text-accent font-medium'
                    : 'text-text-muted hover:bg-surface-subtle hover:text-text'
                }`}
              >
                {PROCUREMENT_RECORDS_TEXT.tabs[t]}
              </button>
            )
          })}
        </div>

        <form onSubmit={handleSearch} className="flex items-center gap-2 w-full sm:w-auto">
          <div className="relative flex-1 sm:w-72">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 size-3.5 text-text-subtle"
              strokeWidth={1.75}
              aria-hidden
            />
            <input
              type="search"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder={PROCUREMENT_RECORDS_TEXT.searchPlaceholder}
              className="field pl-8 text-[13px] w-full"
            />
          </div>
          <Button type="submit" variant="secondary" size="sm">
            Ara
          </Button>
        </form>
      </div>

      {records.isError && (
        <Alert tone="danger">
          {records.error instanceof ApiError
            ? records.error.message
            : 'Kayıtlar yüklenirken hata oluştu.'}
        </Alert>
      )}

      {records.isPending ? (
        <p className="text-[13px] text-text-muted py-6">{PROCUREMENT_RECORDS_TEXT.loading}</p>
      ) : items.length === 0 ? (
        <EmptyState
          title={PROCUREMENT_RECORDS_TEXT.emptyTitle}
          description={PROCUREMENT_RECORDS_TEXT.emptyDesc}
        />
      ) : (
        <div className="rounded-lg border border-border bg-surface overflow-x-auto">
          {tab === 'quotes' && (
            <QuotesTable
              rows={items as QuoteRecord[]}
              expandedId={expandedId}
              onToggle={(id) => setExpandedId((cur) => (cur === id ? null : id))}
            />
          )}
          {tab === 'purchase-drafts' && (
            <DraftsTable
              rows={items as PurchaseDraftRecord[]}
              expandedId={expandedId}
              onToggle={(id) => setExpandedId((cur) => (cur === id ? null : id))}
            />
          )}
          {tab === 'purchase-requests' && (
            <RequestsTable
              rows={items as PurchaseRequestRecord[]}
              expandedId={expandedId}
              onToggle={(id) => setExpandedId((cur) => (cur === id ? null : id))}
            />
          )}
          {tab === 'supplier-prices' && <PricesTable rows={items as SupplierPriceRecord[]} />}
          {tab === 'replies' && (
            <RepliesTable
              rows={items as ReplyRecord[]}
              expandedId={expandedId}
              copiedId={copiedId}
              onToggle={(id) => setExpandedId((cur) => (cur === id ? null : id))}
              onCopy={copyReplyBody}
            />
          )}
        </div>
      )}

      {total > 0 && (
        <div className="flex items-center justify-between text-[12px] text-text-muted">
          <span className="num">
            {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} / {total} kayıt
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={!hasPrev}
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
            >
              {PROCUREMENT_RECORDS_TEXT.prevPage}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={!hasNext}
              onClick={() => setOffset(offset + PAGE_SIZE)}
            >
              {PROCUREMENT_RECORDS_TEXT.nextPage}
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}

function QuotesTable({
  rows,
  expandedId,
  onToggle,
}: {
  rows: QuoteRecord[]
  expandedId: string | null
  onToggle: (id: string) => void
}) {
  return (
    <table className="w-full text-left text-[13px] border-collapse">
      <thead className="border-b border-border bg-surface-subtle text-[11px] uppercase tracking-wider text-text-subtle">
        <tr>
          <th className="px-3.5 py-2.5 font-medium">Tedarikçi</th>
          <th className="px-3.5 py-2.5 font-medium">Teklif / Talep No</th>
          <th className="px-3.5 py-2.5 font-medium text-right">Toplam</th>
          <th className="px-3.5 py-2.5 font-medium">Geçerlilik</th>
          <th className="px-3.5 py-2.5 font-medium">{PROCUREMENT_RECORDS_TEXT.sourceEmail}</th>
          <th className="px-3.5 py-2.5 font-medium">{PROCUREMENT_RECORDS_TEXT.approvedBy}</th>
          <th className="px-3.5 py-2.5 font-medium text-right">Satırlar</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-border">
        {rows.map((r) => {
          const open = expandedId === r.id
          return (
            <Fragment key={r.id}>
              <tr className="hover:bg-surface-subtle/60">
                <td className="px-3.5 py-2.5 font-medium text-text">{r.supplier_name}</td>
                <td className="px-3.5 py-2.5 num text-text-muted">
                  <div>{r.quote_no || '—'}</div>
                  {r.request_no && <div className="text-[11px] text-text-subtle">{r.request_no}</div>}
                </td>
                <td className="px-3.5 py-2.5 num text-right font-medium text-text">
                  {formatMoney(r.total, r.currency)}
                </td>
                <td className="px-3.5 py-2.5 num text-text-muted">{formatDate(r.valid_until)}</td>
                <td className="px-3.5 py-2.5">
                  <SourceEmailCell emailId={r.source_email_id} subject={r.source_email_subject} />
                </td>
                <td className="px-3.5 py-2.5">
                  <ApproverCell approvedBy={r.approved_by} approvedAt={r.approved_at} />
                </td>
                <td className="px-3.5 py-2.5 text-right">
                  <Button variant="ghost" size="sm" onClick={() => onToggle(r.id)}>
                    <span className="num">{r.lines.length}</span>
                    {open ? (
                      <ChevronUp className="size-3.5" aria-hidden />
                    ) : (
                      <ChevronDown className="size-3.5" aria-hidden />
                    )}
                  </Button>
                </td>
              </tr>
              {open && (
                <tr className="bg-surface-subtle/40">
                  <td colSpan={7} className="px-4 py-3">
                    <div className="space-y-2">
                      <div className="flex flex-wrap gap-4 text-[12px] text-text-muted">
                        <span>Ara toplam: {formatMoney(r.subtotal, r.currency)}</span>
                        <span>KDV: {formatMoney(r.vat, r.currency)}</span>
                        {r.source_filename && <span>Ek: {r.source_filename}</span>}
                      </div>
                      <table className="w-full text-[12px] border border-border rounded bg-surface">
                        <thead className="border-b border-border bg-surface-subtle text-text-subtle">
                          <tr>
                            <th className="px-2.5 py-1.5 font-medium">Kod</th>
                            <th className="px-2.5 py-1.5 font-medium">Açıklama</th>
                            <th className="px-2.5 py-1.5 font-medium text-right">Miktar</th>
                            <th className="px-2.5 py-1.5 font-medium text-right">Birim fiyat</th>
                            <th className="px-2.5 py-1.5 font-medium text-right">Satır toplamı</th>
                            <th className="px-2.5 py-1.5 font-medium text-right">Teslim (gün)</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border">
                          {r.lines.map((ln) => (
                            <tr key={ln.id}>
                              <td className="px-2.5 py-1.5 num text-text-muted">
                                {ln.product_code || '—'}
                              </td>
                              <td className="px-2.5 py-1.5 text-text">{ln.description}</td>
                              <td className="px-2.5 py-1.5 num text-right">
                                {ln.quantity ?? '—'} {ln.unit ?? ''}
                              </td>
                              <td className="px-2.5 py-1.5 num text-right">
                                {formatMoney(ln.unit_price, r.currency)}
                              </td>
                              <td className="px-2.5 py-1.5 num text-right font-medium">
                                {formatMoney(ln.line_total, r.currency)}
                              </td>
                              <td className="px-2.5 py-1.5 num text-right">
                                {ln.lead_time_days ?? '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </td>
                </tr>
              )}
            </Fragment>
          )
        })}
      </tbody>
    </table>
  )
}

function DraftsTable({
  rows,
  expandedId,
  onToggle,
}: {
  rows: PurchaseDraftRecord[]
  expandedId: string | null
  onToggle: (id: string) => void
}) {
  return (
    <table className="w-full text-left text-[13px] border-collapse">
      <thead className="border-b border-border bg-surface-subtle text-[11px] uppercase tracking-wider text-text-subtle">
        <tr>
          <th className="px-3.5 py-2.5 font-medium">Talep No</th>
          <th className="px-3.5 py-2.5 font-medium">Seçilen tedarikçiler</th>
          <th className="px-3.5 py-2.5 font-medium text-right">Toplam</th>
          <th className="px-3.5 py-2.5 font-medium">{PROCUREMENT_RECORDS_TEXT.sourceEmail}</th>
          <th className="px-3.5 py-2.5 font-medium">{PROCUREMENT_RECORDS_TEXT.approvedBy}</th>
          <th className="px-3.5 py-2.5 font-medium text-right">Kalemler</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-border">
        {rows.map((r) => {
          const open = expandedId === r.id
          return (
            <Fragment key={r.id}>
              <tr className="hover:bg-surface-subtle/60">
                <td className="px-3.5 py-2.5 num font-medium text-text">{r.request_no}</td>
                <td className="px-3.5 py-2.5">
                  <div className="flex flex-wrap gap-1">
                    {r.selected_suppliers.length > 0 ? (
                      r.selected_suppliers.map((sup) => (
                        <Badge key={sup} tone="accent">
                          {sup}
                        </Badge>
                      ))
                    ) : (
                      <span className="text-text-subtle">—</span>
                    )}
                  </div>
                </td>
                <td className="px-3.5 py-2.5 num text-right font-medium text-text">
                  {formatMoney(r.total, r.currency)}
                </td>
                <td className="px-3.5 py-2.5">
                  <SourceEmailCell emailId={r.source_email_id} subject={r.source_email_subject} />
                </td>
                <td className="px-3.5 py-2.5">
                  <ApproverCell approvedBy={r.approved_by} approvedAt={r.approved_at} />
                </td>
                <td className="px-3.5 py-2.5 text-right">
                  <Button variant="ghost" size="sm" onClick={() => onToggle(r.id)}>
                    <span className="num">{r.lines.length}</span>
                    {open ? (
                      <ChevronUp className="size-3.5" aria-hidden />
                    ) : (
                      <ChevronDown className="size-3.5" aria-hidden />
                    )}
                  </Button>
                </td>
              </tr>
              {open && (
                <tr className="bg-surface-subtle/40">
                  <td colSpan={6} className="px-4 py-3 space-y-2">
                    {r.reasoning && <p className="text-[12px] text-text-muted">{r.reasoning}</p>}
                    <table className="w-full text-[12px] border border-border rounded bg-surface">
                      <thead className="border-b border-border bg-surface-subtle text-text-subtle">
                        <tr>
                          <th className="px-2.5 py-1.5 font-medium">Kod</th>
                          <th className="px-2.5 py-1.5 font-medium">Açıklama</th>
                          <th className="px-2.5 py-1.5 font-medium">Seçilen tedarikçi</th>
                          <th className="px-2.5 py-1.5 font-medium text-right">Miktar</th>
                          <th className="px-2.5 py-1.5 font-medium text-right">Satır toplamı</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {r.lines.map((ln, idx) => (
                          <tr key={`${r.id}-${idx}`}>
                            <td className="px-2.5 py-1.5 num text-text-muted">
                              {ln.product_code || '—'}
                            </td>
                            <td className="px-2.5 py-1.5 text-text">{ln.description || '—'}</td>
                            <td className="px-2.5 py-1.5 font-medium text-text">
                              {ln.chosen?.supplier ?? ln.supplier ?? '—'}
                            </td>
                            <td className="px-2.5 py-1.5 num text-right">
                              {ln.quantity ?? '—'} {ln.unit ?? ''}
                            </td>
                            <td className="px-2.5 py-1.5 num text-right font-medium">
                              {formatMoney(ln.line_total_try ?? ln.line_total, r.currency)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </td>
                </tr>
              )}
            </Fragment>
          )
        })}
      </tbody>
    </table>
  )
}

function RequestsTable({
  rows,
  expandedId,
  onToggle,
}: {
  rows: PurchaseRequestRecord[]
  expandedId: string | null
  onToggle: (id: string) => void
}) {
  return (
    <table className="w-full text-left text-[13px] border-collapse">
      <thead className="border-b border-border bg-surface-subtle text-[11px] uppercase tracking-wider text-text-subtle">
        <tr>
          <th className="px-3.5 py-2.5 font-medium">Talep No</th>
          <th className="px-3.5 py-2.5 font-medium">Talep eden / Birim</th>
          <th className="px-3.5 py-2.5 font-medium">İstenen tarih</th>
          <th className="px-3.5 py-2.5 font-medium">{PROCUREMENT_RECORDS_TEXT.sourceEmail}</th>
          <th className="px-3.5 py-2.5 font-medium">{PROCUREMENT_RECORDS_TEXT.approvedBy}</th>
          <th className="px-3.5 py-2.5 font-medium text-right">Kalemler</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-border">
        {rows.map((r) => {
          const open = expandedId === r.id
          return (
            <Fragment key={r.id}>
              <tr className="hover:bg-surface-subtle/60">
                <td className="px-3.5 py-2.5 num font-medium text-text">{r.request_no}</td>
                <td className="px-3.5 py-2.5">
                  <div className="text-text">{r.requester || '—'}</div>
                  <div className="text-[11px] text-text-subtle">
                    {[r.department, r.cost_center].filter(Boolean).join(' · ') || '—'}
                  </div>
                </td>
                <td className="px-3.5 py-2.5 num text-text-muted">{formatDate(r.needed_by)}</td>
                <td className="px-3.5 py-2.5">
                  <SourceEmailCell emailId={r.source_email_id} subject={r.source_email_subject} />
                </td>
                <td className="px-3.5 py-2.5">
                  <ApproverCell approvedBy={r.approved_by} approvedAt={r.approved_at} />
                </td>
                <td className="px-3.5 py-2.5 text-right">
                  <Button variant="ghost" size="sm" onClick={() => onToggle(r.id)}>
                    <span className="num">{r.items.length}</span>
                    {open ? (
                      <ChevronUp className="size-3.5" aria-hidden />
                    ) : (
                      <ChevronDown className="size-3.5" aria-hidden />
                    )}
                  </Button>
                </td>
              </tr>
              {open && (
                <tr className="bg-surface-subtle/40">
                  <td colSpan={6} className="px-4 py-3 space-y-2">
                    {r.reason && <p className="text-[12px] text-text-muted">{r.reason}</p>}
                    <ul className="list-disc pl-5 text-[12px] text-text space-y-1">
                      {r.items.map((it, idx) => (
                        <li key={`${r.id}-${idx}`}>
                          {it.description || '—'}
                          {it.quantity !== null && it.quantity !== undefined
                            ? ` — ${it.quantity} ${it.unit ?? ''}`
                            : ''}
                        </li>
                      ))}
                    </ul>
                  </td>
                </tr>
              )}
            </Fragment>
          )
        })}
      </tbody>
    </table>
  )
}

function PricesTable({ rows }: { rows: SupplierPriceRecord[] }) {
  return (
    <table className="w-full text-left text-[13px] border-collapse">
      <thead className="border-b border-border bg-surface-subtle text-[11px] uppercase tracking-wider text-text-subtle">
        <tr>
          <th className="px-3.5 py-2.5 font-medium">Tedarikçi</th>
          <th className="px-3.5 py-2.5 font-medium">Ürün kodu</th>
          <th className="px-3.5 py-2.5 font-medium">Açıklama</th>
          <th className="px-3.5 py-2.5 font-medium text-right">Fiyat</th>
          <th className="px-3.5 py-2.5 font-medium">Geçerlilik</th>
          <th className="px-3.5 py-2.5 font-medium">{PROCUREMENT_RECORDS_TEXT.sourceEmail}</th>
          <th className="px-3.5 py-2.5 font-medium">{PROCUREMENT_RECORDS_TEXT.approvedBy}</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-border">
        {rows.map((r) => (
          <tr key={r.id} className="hover:bg-surface-subtle/60">
            <td className="px-3.5 py-2.5 font-medium text-text">{r.supplier_name}</td>
            <td className="px-3.5 py-2.5 num text-text-muted">{r.product_code}</td>
            <td className="px-3.5 py-2.5 text-text">{r.description || '—'}</td>
            <td className="px-3.5 py-2.5 num text-right font-medium text-text">
              {formatMoney(r.price, r.currency)}
              {r.unit ? <span className="text-text-subtle font-normal"> / {r.unit}</span> : null}
            </td>
            <td className="px-3.5 py-2.5 num text-text-muted">{formatDate(r.valid_from)}</td>
            <td className="px-3.5 py-2.5">
              <SourceEmailCell emailId={r.source_email_id} subject={r.source_email_subject} />
            </td>
            <td className="px-3.5 py-2.5">
              <ApproverCell approvedBy={r.approved_by} approvedAt={r.approved_at} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function RepliesTable({
  rows,
  expandedId,
  copiedId,
  onToggle,
  onCopy,
}: {
  rows: ReplyRecord[]
  expandedId: string | null
  copiedId: string | null
  onToggle: (id: string) => void
  onCopy: (id: string, body: string) => void
}) {
  return (
    <table className="w-full text-left text-[13px] border-collapse">
      <thead className="border-b border-border bg-surface-subtle text-[11px] uppercase tracking-wider text-text-subtle">
        <tr>
          <th className="px-3.5 py-2.5 font-medium">Alıcı / Konu</th>
          <th className="px-3.5 py-2.5 font-medium">Tür</th>
          <th className="px-3.5 py-2.5 font-medium">Gönderim durumu</th>
          <th className="px-3.5 py-2.5 font-medium">{PROCUREMENT_RECORDS_TEXT.sourceEmail}</th>
          <th className="px-3.5 py-2.5 font-medium">{PROCUREMENT_RECORDS_TEXT.approvedBy}</th>
          <th className="px-3.5 py-2.5 font-medium text-right">Metin</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-border">
        {rows.map((r) => {
          const open = expandedId === r.id
          const isCopied = copiedId === r.id
          return (
            <Fragment key={r.id}>
              <tr className="hover:bg-surface-subtle/60">
                <td className="px-3.5 py-2.5">
                  <div className="font-medium text-text">{r.subject}</div>
                  <div className="text-[12px] text-text-subtle">{r.to_addr}</div>
                </td>
                <td className="px-3.5 py-2.5 text-text-muted">
                  {PROCUREMENT_RECORDS_TEXT.replyKind[r.kind] ?? r.kind}
                </td>
                <td className="px-3.5 py-2.5">
                  <OutboundBadge reply={r} />
                  {r.outbound?.last_error && (
                    <p className="mt-1 text-[11px] text-danger max-w-[220px] truncate" title={r.outbound.last_error}>
                      {r.outbound.last_error}
                    </p>
                  )}
                </td>
                <td className="px-3.5 py-2.5">
                  <SourceEmailCell emailId={r.source_email_id} subject={r.source_email_subject} />
                </td>
                <td className="px-3.5 py-2.5">
                  <ApproverCell approvedBy={r.approved_by} approvedAt={r.approved_at} />
                </td>
                <td className="px-3.5 py-2.5 text-right">
                  <div className="inline-flex items-center gap-1">
                    <Button variant="secondary" size="sm" onClick={() => onCopy(r.id, r.body)}>
                      {isCopied ? (
                        <>
                          <Check className="size-3.5" aria-hidden />
                          {PROCUREMENT_RECORDS_TEXT.copied}
                        </>
                      ) : (
                        <>
                          <Copy className="size-3.5" aria-hidden />
                          {PROCUREMENT_RECORDS_TEXT.copyText}
                        </>
                      )}
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => onToggle(r.id)}>
                      {open ? (
                        <ChevronUp className="size-3.5" aria-hidden />
                      ) : (
                        <ChevronDown className="size-3.5" aria-hidden />
                      )}
                    </Button>
                  </div>
                </td>
              </tr>
              {open && (
                <tr className="bg-surface-subtle/40">
                  <td colSpan={6} className="px-4 py-3">
                    <pre className="whitespace-pre-wrap font-sans text-[13px] text-text bg-surface border border-border rounded-md p-3">
                      {r.body}
                    </pre>
                  </td>
                </tr>
              )}
            </Fragment>
          )
        })}
      </tbody>
    </table>
  )
}
