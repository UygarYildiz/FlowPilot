import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Search } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { Alert, Button, EmptyState, PageHeader } from '../components/ui'
import { api, type AuditItem, type Counts } from '../lib/api'
import { fullTime } from '../lib/format'
import { keys, useCounts } from '../lib/hooks'
import { departmentName, describeAction, describeActor } from '../lib/text'

const PAGE = 50

/** Olayın kısa ayrıntısı: gerekçe, öneri özeti ya da hata. */
function detail(item: AuditItem, counts: Counts | undefined): string | null {
  const d = item.data
  for (const key of ['reason', 'note', 'error', 'summary'] as const) {
    const value = d[key]
    if (typeof value === 'string' && value) return value
  }
  if (Array.isArray(d.routes)) {
    const names = d.routes
      .map((r) => (r && typeof r === 'object' && 'department' in r ? String(r.department) : ''))
      .filter(Boolean)
    if (names.length) return names.map((n) => departmentName(counts, n)).join(', ')
  }
  return null
}

/** Tüm sistemin denetim kaydı (yalnızca yönetici). Kayıtlar yalnızca eklenir. */
export default function AuditLog() {
  const [params, setParams] = useSearchParams()
  const search = params.get('ara') ?? ''
  const offset = Number(params.get('bas') ?? '0') || 0
  const [draft, setDraft] = useState(search)
  const counts = useCounts()
  const log = useQuery({
    queryKey: [...keys.audit, search, offset],
    queryFn: () => api.audit(search, offset),
    placeholderData: keepPreviousData,
  })

  const go = (next: { ara?: string; bas?: number }) => {
    const p = new URLSearchParams()
    const q = next.ara ?? search
    const start = next.bas ?? 0
    if (q) p.set('ara', q)
    if (start) p.set('bas', String(start))
    setParams(p)
  }
  const submit = (event: FormEvent) => {
    event.preventDefault()
    go({ ara: draft.trim(), bas: 0 })
  }

  return (
    <div className="px-4 sm:px-6 lg:px-8 py-6 max-w-6xl space-y-5">
      <PageHeader
        title="Denetim kaydı"
        subtitle="Sistemde gerçekleşen tüm işlemler; kayıtlar değiştirilemez ve silinemez."
        actions={
          <form onSubmit={submit} className="flex gap-2" role="search">
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 size-3.5 text-text-subtle"
                strokeWidth={1.75}
                aria-hidden
              />
              <input
                className="field pl-8 w-56"
                placeholder="Kullanıcı veya işlem ara"
                aria-label="Denetim kaydında ara"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
              />
            </div>
            <Button type="submit" variant="secondary">
              Ara
            </Button>
          </form>
        }
      />

      {log.isPending && <p className="text-[13px] text-text-muted">Yükleniyor…</p>}
      {log.isError && <Alert tone="danger">{log.error.message}</Alert>}

      {log.data && (
        <div className="space-y-3">
          <p className="text-[12px] text-text-subtle num">{log.data.total} kayıt</p>
          {log.data.items.length === 0 ? (
            <EmptyState
              title={search ? `"${search}" için kayıt bulunamadı.` : 'Henüz denetim kaydı bulunmuyor.'}
            />
          ) : (
            <div className="rounded-md border border-border bg-surface overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col" className="w-40">
                      Tarih
                    </th>
                    <th scope="col" className="w-52">
                      İşlem
                    </th>
                    <th scope="col">Kayıt / Özet</th>
                    <th scope="col" className="w-52 text-right">
                      Kullanıcı
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {log.data.items.map((item) => {
                    const note = detail(item, counts.data)
                    return (
                      <tr key={item.id}>
                        <td className="text-[12px] text-text-subtle num whitespace-nowrap">
                          {fullTime(item.at)}
                        </td>
                        <td className="font-medium text-text">{describeAction(item.action)}</td>
                        <td className="max-w-md">
                          {item.email_subject !== null && (
                            <Link
                              to={`/eposta/${item.entity_id}`}
                              className="block text-[13px] font-medium text-accent hover:underline truncate"
                            >
                              {item.email_subject || '(konusuz)'}
                            </Link>
                          )}
                          {note && (
                            <p className="text-[12px] text-text-muted break-words">“{note}”</p>
                          )}
                          {item.email_subject === null && !note && (
                            <span className="text-[12px] text-text-subtle">—</span>
                          )}
                        </td>
                        <td className="text-right text-[12px] text-text-muted break-all">
                          {describeActor(item.actor)}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}

          {log.data.total > PAGE && (
            <div className="flex items-center gap-3 text-[12px]">
              <Button
                variant="secondary"
                size="sm"
                disabled={offset === 0}
                onClick={() => go({ bas: Math.max(0, offset - PAGE) })}
              >
                Daha yeni
              </Button>
              <span className="text-text-subtle num">
                {offset + 1}–{Math.min(offset + PAGE, log.data.total)} / {log.data.total}
              </span>
              <Button
                variant="secondary"
                size="sm"
                disabled={offset + PAGE >= log.data.total}
                onClick={() => go({ bas: offset + PAGE })}
              >
                Daha eski
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
