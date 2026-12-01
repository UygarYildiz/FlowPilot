import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Paperclip, Search } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import RouteTag from '../components/RouteTag'
import { Alert, Badge, EmptyState, PageHeader } from '../components/ui'
import { api, type EmailQuery, type EmailStatus } from '../lib/api'
import { senderLabel, shortTime } from '../lib/format'
import { useCounts } from '../lib/hooks'
import { deptDotColor, NAV_TEXT, statusLabel } from '../lib/text'

type Mode = 'all' | 'review' | 'approval' | 'department'

const ROUTE_STATUS_TABS = [
  { value: 'open', label: 'Açık işler' },
  { value: 'done', label: 'Kapananlar' },
  { value: 'any', label: 'Tümü' },
] as const

const EMPTY_TITLE: Record<Mode, string> = {
  all: 'Henüz gelen e-posta bulunmuyor.',
  review: 'İnceleme bekleyen e-posta bulunmuyor.',
  approval: 'Onay bekleyen öneri bulunmuyor.',
  department: 'Bu departmanda açık kayıt bulunmuyor.',
}

const EMPTY_DESC: Record<Mode, string> = {
  all: 'Bağlı posta kutularına gelen e-postalar burada listelenir.',
  review: 'Yapay zekânın emin olamadığı e-postalar burada toplanır.',
  approval: 'Departman ajanlarının hazırladığı öneriler burada listelenir.',
  department: 'Seçili filtrede gösterilecek e-posta yok.',
}

function statusBadgeTone(status: EmailStatus): 'neutral' | 'accent' | 'success' | 'warning' {
  if (status === 'needs_review' || status === 'awaiting_approval') return 'warning'
  if (status === 'done') return 'neutral'
  if (status === 'routed') return 'accent'
  return 'neutral'
}

export default function Inbox({ mode }: { mode: Mode }) {
  const { key } = useParams()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const routeStatus = (params.get('durum') ?? 'open') as 'open' | 'done' | 'any'
  const search = params.get('ara') ?? ''
  const [draft, setDraft] = useState(search)
  const counts = useCounts()

  const query: EmailQuery = {
    view: mode,
    department: mode === 'department' ? key : undefined,
    route_status: mode === 'department' ? routeStatus : undefined,
    q: search || undefined,
  }
  const emails = useQuery({
    queryKey: ['emails', query],
    queryFn: () => api.emails(query),
    placeholderData: keepPreviousData,
  })

  const department = counts.data?.departments.find((d) => d.key === key)
  const title =
    mode === 'review'
      ? NAV_TEXT.needsReview
      : mode === 'approval'
        ? NAV_TEXT.awaitingApproval
        : mode === 'department'
          ? (department?.name ?? '')
          : NAV_TEXT.allEmails

  const subtitle =
    mode === 'review'
      ? 'Yapay zekânın emin olamadığı veya eşleştiremediği e-postalar. Doğru departmana yönlendirin veya ilgisiz olarak kapatın.'
      : mode === 'approval'
        ? 'Departman ajanlarının hazırladığı ve onayınızı bekleyen öneriler.'
        : mode === 'department'
          ? department?.description
          : undefined

  const submitSearch = (event: FormEvent) => {
    event.preventDefault()
    const next = new URLSearchParams(params)
    if (draft.trim()) next.set('ara', draft.trim())
    else next.delete('ara')
    setParams(next)
  }

  return (
    <div className="px-4 sm:px-6 lg:px-8 py-6 max-w-6xl space-y-5">
      <PageHeader
        title={
          <span className="inline-flex items-center gap-2">
            {mode === 'department' && key && (
              <span
                className="size-2.5 rounded-full shrink-0"
                style={{ backgroundColor: deptDotColor(key, department?.color) }}
                aria-hidden
              />
            )}
            <span>{title}</span>
          </span>
        }
        subtitle={subtitle}
        actions={
          <form onSubmit={submitSearch} role="search" className="relative w-full sm:w-64">
            <label className="sr-only" htmlFor="ara">
              Konu, gönderen veya metinde ara
            </label>
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 size-3.5 text-text-subtle"
              strokeWidth={1.75}
              aria-hidden
            />
            <input
              id="ara"
              className="field pl-8"
              placeholder="Konu, gönderen veya metinde ara"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
            />
          </form>
        }
      />

      {mode === 'department' && (
        <div className="flex gap-1 border-b border-border" role="tablist">
          {ROUTE_STATUS_TABS.map((tab) => (
            <button
              key={tab.value}
              type="button"
              role="tab"
              aria-selected={routeStatus === tab.value}
              className={`px-3 py-2 -mb-px border-b-2 text-[13px] cursor-pointer transition-colors ${
                routeStatus === tab.value
                  ? 'border-accent text-accent font-medium'
                  : 'border-transparent text-text-muted hover:text-text'
              }`}
              onClick={() => {
                const next = new URLSearchParams(params)
                next.set('durum', tab.value)
                setParams(next)
              }}
            >
              {tab.label}
            </button>
          ))}
        </div>
      )}

      <section aria-live="polite" className="space-y-2">
        {emails.isPending && <p className="text-[13px] text-text-muted">Yükleniyor…</p>}
        {emails.isError && (
          <Alert tone="danger">E-postalar yüklenemedi: {emails.error.message}</Alert>
        )}
        {emails.data && emails.data.items.length === 0 && (
          <EmptyState
            title={search ? `"${search}" için sonuç bulunamadı.` : EMPTY_TITLE[mode]}
            description={search ? 'Farklı anahtar kelimelerle yeniden deneyin.' : EMPTY_DESC[mode]}
          />
        )}

        {emails.data && emails.data.items.length > 0 && (
          <>
            <p className="text-[12px] text-text-subtle num">{emails.data.total} e-posta</p>

            {/* Masaüstü: yoğun tablo */}
            <div className="hidden sm:block rounded-md border border-border bg-surface overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col" className="w-44">
                      Gönderen
                    </th>
                    <th scope="col">Konu ve özet</th>
                    <th scope="col" className="w-60">
                      Departman / Tür
                    </th>
                    <th scope="col" className="w-36">
                      Durum
                    </th>
                    <th scope="col" className="w-24 text-right">
                      Tarih
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {emails.data.items.map((email) => {
                    const sender = senderLabel(email.from_addr)
                    const closed = email.status === 'done'
                    const needsReview = email.status === 'needs_review'
                    return (
                      <tr
                        key={email.id}
                        className={`cursor-pointer hover:bg-surface-subtle/70 transition-colors ${
                          closed ? 'opacity-65' : ''
                        }`}
                        onClick={(e) => {
                          if ((e.target as HTMLElement).closest('a')) return
                          navigate(`/eposta/${email.id}`)
                        }}
                      >
                        <td className="max-w-[11rem]">
                          <div className="font-medium text-text truncate">{sender.name}</div>
                          <div className="text-[12px] text-text-subtle truncate">
                            {sender.domain}
                          </div>
                        </td>
                        <td className="max-w-md">
                          <div className="flex items-center gap-1.5 min-w-0">
                            <Link
                              to={`/eposta/${email.id}`}
                              className="font-medium text-text hover:text-accent truncate"
                            >
                              {email.subject || '(konusuz)'}
                            </Link>
                            {email.attachment_count > 0 && (
                              <Paperclip
                                className="size-3.5 text-text-subtle shrink-0"
                                strokeWidth={1.75}
                                aria-label="Ekli dosya var"
                              />
                            )}
                          </div>
                          <p className="text-[12px] text-text-muted truncate">{email.snippet}</p>
                        </td>
                        <td>
                          <div className="flex flex-wrap gap-1">
                            {email.routes.map((route) => (
                              <RouteTag key={route.id} route={route} counts={counts.data} />
                            ))}
                          </div>
                        </td>
                        <td>
                          <Badge tone={statusBadgeTone(email.status)}>
                            {needsReview ? 'İnceleme gerekli' : statusLabel[email.status]}
                          </Badge>
                        </td>
                        <td className="text-right text-[12px] text-text-subtle num whitespace-nowrap">
                          {shortTime(email.received_at)}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>

            {/* Mobil (<= 640px): iki satırlı kompakt görünüm, yatay kaydırma yok */}
            <ul className="sm:hidden rounded-md border border-border bg-surface divide-y divide-border overflow-hidden">
              {emails.data.items.map((email) => {
                const sender = senderLabel(email.from_addr)
                const closed = email.status === 'done'
                const needsReview = email.status === 'needs_review'
                return (
                  <li key={email.id}>
                    <Link
                      to={`/eposta/${email.id}`}
                      className={`block px-3.5 py-2.5 space-y-1 hover:bg-surface-subtle/70 ${
                        closed ? 'opacity-65' : ''
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 min-w-0">
                        <span className="text-[13px] font-medium text-text truncate">
                          {sender.name}
                        </span>
                        <span className="text-[11px] text-text-subtle num shrink-0">
                          {shortTime(email.received_at)}
                        </span>
                      </div>
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className="text-[13px] text-text truncate flex-1">
                          {email.subject || '(konusuz)'}
                        </span>
                        {email.attachment_count > 0 && (
                          <Paperclip
                            className="size-3.5 text-text-subtle shrink-0"
                            strokeWidth={1.75}
                            aria-label="Ekli dosya var"
                          />
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-1 pt-0.5">
                        <Badge tone={statusBadgeTone(email.status)}>
                          {needsReview ? 'İnceleme gerekli' : statusLabel[email.status]}
                        </Badge>
                        {email.routes.map((route) => (
                          <RouteTag key={route.id} route={route} counts={counts.data} />
                        ))}
                      </div>
                    </Link>
                  </li>
                )
              })}
            </ul>
          </>
        )}
      </section>
    </div>
  )
}
