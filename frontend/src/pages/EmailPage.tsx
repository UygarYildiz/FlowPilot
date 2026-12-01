import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Paperclip } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import CorrectionForm from '../components/CorrectionForm'
import Proposals from '../components/Proposals'
import RoutingSlip from '../components/RoutingSlip'
import { Alert, Badge, Button } from '../components/ui'
import {
  api,
  ApiError,
  type AuditEvent,
  type EmailDetail,
  type EmailStatus,
  type RouteInput,
} from '../lib/api'
import { fileSize, fullTime } from '../lib/format'
import { keys, useCounts, useMe } from '../lib/hooks'
import {
  describeAction,
  describeActor,
  fieldLabel,
  PARSE_PROBLEM_BODY,
  PARSE_PROBLEM_TITLE,
  PARSE_WARNINGS_LABEL,
  PROPOSAL_EDIT_TEXT,
  statusLabel,
} from '../lib/text'

type ProposalAction =
  | { kind: 'approve'; id: string; expectedVersion?: number }
  | { kind: 'retry'; id: string }
  | { kind: 'retry_outbound'; id: string }
  | { kind: 'reject'; id: string; reason: string }

const PARSE_LABEL = {
  ok: 'Metni okundu',
  unsupported: 'Desteklenmeyen dosya türü',
  failed: 'Dosya okunamadı',
} as const

function statusTone(status: EmailStatus): 'neutral' | 'accent' | 'warning' {
  if (status === 'needs_review' || status === 'awaiting_approval') return 'warning'
  if (status === 'routed') return 'accent'
  return 'neutral'
}

function Attachments({ email }: { email: EmailDetail }) {
  if (email.attachments.length === 0) return null
  return (
    <section className="mt-6">
      <h2 className="text-[14px] font-semibold text-text">Ekler ({email.attachments.length})</h2>
      <ul className="mt-2.5 space-y-2">
        {email.attachments.map((a) => (
          <li key={a.id} className="rounded-md border border-border bg-surface">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 text-[13px]">
              <Paperclip className="size-3.5 text-text-subtle shrink-0" strokeWidth={1.75} aria-hidden />
              <a
                className="font-medium text-accent hover:underline break-all"
                href={api.attachmentUrl(email.id, a.id)}
              >
                {a.filename}
              </a>
              <span className="text-[12px] text-text-subtle num">{fileSize(a.size)}</span>
              <Badge tone={a.parse_status === 'ok' ? 'neutral' : 'danger'}>
                {PARSE_LABEL[a.parse_status]}
              </Badge>
            </div>
            {a.text_preview && (
              <details className="border-t border-border">
                <summary className="px-4 py-2 text-[12px] font-medium text-text-muted cursor-pointer hover:text-text">
                  Çıkarılan metni göster
                </summary>
                <pre className="px-4 pb-3 text-[12px] whitespace-pre-wrap font-sans leading-relaxed text-text-muted max-h-96 overflow-auto">
                  {a.text_preview}
                  {a.text_truncated && '\n…'}
                </pre>
              </details>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

function History({ events }: { events: AuditEvent[] }) {
  return (
    <section className="mt-6">
      <h2 className="text-[14px] font-semibold text-text">İşlem geçmişi</h2>
      <ol className="mt-3 border-l border-border ml-1.5 space-y-3.5">
        {events.map((event, index) => (
          <li key={index} className="relative pl-4">
            <span
              className="absolute -left-[5px] top-1.5 size-2.5 rounded-full border border-border-strong bg-surface"
              aria-hidden
            />
            <p className="text-[13px] font-medium text-text">{describeAction(event.action)}</p>
            <p className="text-[12px] text-text-subtle">
              {describeActor(event.actor)} · <span className="num">{fullTime(event.at)}</span>
            </p>
            {typeof event.data.reason === 'string' && event.data.reason && (
              <p className="text-[13px] text-text-muted mt-0.5">“{event.data.reason}”</p>
            )}
            {typeof event.data.note === 'string' && event.data.note && (
              <p className="text-[13px] text-text-muted mt-0.5">“{event.data.note}”</p>
            )}
            {event.action === 'proposal.edited' &&
              Array.isArray(event.data.changed_fields) &&
              event.data.changed_fields.length > 0 && (
                <p className="text-[12px] text-text-muted mt-0.5">
                  {PROPOSAL_EDIT_TEXT.changedFieldsPrefix}:{' '}
                  {event.data.changed_fields
                    .filter((f): f is string => typeof f === 'string')
                    .map((f) => fieldLabel(f))
                    .join(', ')}
                </p>
              )}
            {event.action === 'email.received' &&
              Array.isArray(event.data.parse_warnings) &&
              event.data.parse_warnings.length > 0 && (
                <p className="text-[12px] text-text-subtle mt-0.5">{PARSE_WARNINGS_LABEL}</p>
              )}
          </li>
        ))}
      </ol>
    </section>
  )
}

export default function EmailPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const me = useMe()
  const counts = useCounts()
  const queryClient = useQueryClient()
  const email = useQuery({ queryKey: keys.email(id), queryFn: () => api.email(id) })
  const [editing, setEditing] = useState(false)
  const [dismissReason, setDismissReason] = useState('')
  const [dismissing, setDismissing] = useState(false)

  const refresh = (detail: EmailDetail) => {
    queryClient.setQueryData(keys.email(id), detail)
    queryClient.invalidateQueries({ queryKey: keys.emails })
    queryClient.invalidateQueries({ queryKey: keys.counts })
  }
  const correct = useMutation({
    mutationFn: ({ routes, reason }: { routes: RouteInput[]; reason: string }) =>
      api.correct(id, routes, reason),
    onSuccess: (detail) => {
      refresh(detail)
      setEditing(false)
    },
  })
  const done = useMutation({
    mutationFn: (routeId: string) => api.routeDone(routeId),
    onSuccess: refresh,
  })
  const decide = useMutation({
    mutationFn: (action: ProposalAction) => {
      if (action.kind === 'reject') return api.reject(action.id, action.reason)
      if (action.kind === 'approve') return api.approve(action.id, action.expectedVersion)
      if (action.kind === 'retry_outbound') return api.retryOutbound(action.id)
      return api.retry(action.id)
    },
    onSuccess: (detail) => {
      refresh(detail)
      queryClient.invalidateQueries({ queryKey: keys.audit })
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 409) {
        queryClient.invalidateQueries({ queryKey: keys.email(id) })
        queryClient.invalidateQueries({ queryKey: keys.counts })
      }
    },
  })
  const editProposal = useMutation({
    mutationFn: ({
      proposalId,
      payload,
      expectedVersion,
    }: {
      proposalId: string
      payload: Record<string, unknown>
      expectedVersion?: number
    }) => api.editProposal(proposalId, payload, expectedVersion),
    onSuccess: (detail) => {
      refresh(detail)
      queryClient.invalidateQueries({ queryKey: keys.audit })
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 409) {
        queryClient.invalidateQueries({ queryKey: keys.email(id) })
        queryClient.invalidateQueries({ queryKey: keys.counts })
      }
    },
  })
  const dismiss = useMutation({
    mutationFn: () => api.dismiss(id, dismissReason),
    onSuccess: (detail) => {
      refresh(detail)
      setDismissing(false)
    },
  })

  if (email.isPending || !me.data) {
    return <p className="px-6 py-8 text-[13px] text-text-muted">Yükleniyor…</p>
  }
  if (email.isError) {
    return (
      <div className="px-6 py-8 max-w-3xl space-y-3">
        <Alert tone="danger">{email.error.message}</Alert>
        <Link to="/" className="text-[13px] font-medium text-accent hover:underline">
          Tüm e-postalara dön
        </Link>
      </div>
    )
  }

  const data = email.data
  const user = me.data
  const decision = data.current_decision
  const canDismiss = user.role === 'admin' && data.status !== 'done'
  const rawAttachment = data.attachments.find((a) => a.filename === 'ham-eposta.eml')

  return (
    <div className="px-4 sm:px-6 lg:px-8 py-6 max-w-7xl">
      <button
        type="button"
        className="inline-flex items-center gap-1.5 text-[13px] font-medium text-text-muted hover:text-text cursor-pointer"
        onClick={() => navigate(-1)}
      >
        <ArrowLeft className="size-3.5" strokeWidth={1.75} aria-hidden />
        Listeye dön
      </button>

      <div className="mt-4 grid gap-6 xl:grid-cols-[minmax(0,1fr)_25rem]">
        <article className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={statusTone(data.status)}>
              {data.status === 'needs_review' ? 'İnceleme gerekli' : statusLabel[data.status]}
            </Badge>
            <span className="text-[12px] text-text-subtle num">{fullTime(data.received_at)}</span>
          </div>
          <h1 className="mt-2 text-[20px] font-semibold tracking-[-0.01em] text-text leading-snug">
            {data.subject || '(konusuz)'}
          </h1>

          <dl className="mt-3 rounded-md border border-border bg-surface px-4 py-3 grid grid-cols-[5rem_1fr] gap-y-1 text-[13px]">
            <dt className="text-text-subtle">Gönderen</dt>
            <dd className="font-medium text-text break-all">{data.from_addr}</dd>
            <dt className="text-text-subtle">Alıcı</dt>
            <dd className="text-text-muted break-all">{data.to_addrs.join(', ') || '-'}</dd>
            {data.cc_addrs.length > 0 && (
              <>
                <dt className="text-text-subtle">CC</dt>
                <dd className="text-text-muted break-all">{data.cc_addrs.join(', ')}</dd>
              </>
            )}
          </dl>

          {data.parse_problem && (
            <Alert tone="danger" className="mt-4">
              <p className="font-semibold">{PARSE_PROBLEM_TITLE}</p>
              <p className="mt-0.5">
                {PARSE_PROBLEM_BODY}{' '}
                {rawAttachment ? (
                  <a
                    className="font-semibold underline"
                    href={api.attachmentUrl(data.id, rawAttachment.id)}
                  >
                    {rawAttachment.filename}
                  </a>
                ) : (
                  <span className="font-semibold">ham-eposta.eml</span>
                )}
              </p>
              <p className="mt-1 text-[12px] opacity-85 break-words">{data.parse_problem}</p>
            </Alert>
          )}

          <div className="mt-4 rounded-md border border-border bg-surface px-5 py-4 text-[14px] text-text whitespace-pre-wrap leading-relaxed">
            {data.body_text || <span className="text-text-subtle">(gövde boş)</span>}
          </div>

          <Attachments email={data} />
          <History events={data.events} />
        </article>

        <aside className="space-y-4 xl:sticky xl:top-6 self-start">
          {decision ? (
            <RoutingSlip
              decision={decision}
              counts={counts.data}
              user={user}
              closed={data.status === 'done'}
              donePending={done.isPending}
              onDone={(route) => done.mutate(route.id)}
            />
          ) : (
            <div className="rounded-md border border-border bg-surface px-4 py-3 text-[13px] text-text-muted">
              Bu e-posta henüz sınıflandırılmadı.
            </div>
          )}
          {done.isError && <Alert tone="danger">{done.error.message}</Alert>}

          <Proposals
            proposals={data.proposals}
            runs={data.agent_runs}
            counts={counts.data}
            user={user}
            pending={decide.isPending}
            editPending={editProposal.isPending}
            error={decide.isError ? decide.error.message : null}
            onEdit={async (proposalId, payload, expectedVersion) => {
              await editProposal.mutateAsync({ proposalId, payload, expectedVersion })
            }}
            onApprove={(proposalId, expectedVersion) =>
              decide.mutate({ kind: 'approve', id: proposalId, expectedVersion })
            }
            onReject={(proposalId, reason) =>
              decide.mutate({ kind: 'reject', id: proposalId, reason })
            }
            onRetry={(proposalId) => decide.mutate({ kind: 'retry', id: proposalId })}
            onRetryOutbound={(outboundId) =>
              decide.mutate({ kind: 'retry_outbound', id: outboundId })
            }
          />

          {data.status !== 'done' && counts.data && counts.data.departments.length > 0 && (
            <div className="rounded-md border border-border bg-surface p-4">
              {editing ? (
                <CorrectionForm
                  counts={counts.data}
                  current={decision?.routes ?? []}
                  pending={correct.isPending}
                  error={correct.isError ? correct.error.message : null}
                  onSubmit={(routes, reason) => correct.mutate({ routes, reason })}
                  onCancel={() => setEditing(false)}
                />
              ) : dismissing ? (
                <form
                  className="space-y-3"
                  onSubmit={(e) => {
                    e.preventDefault()
                    dismiss.mutate()
                  }}
                >
                  <label className="block">
                    <span className="text-[12px] font-medium text-text">
                      Kapatma gerekçesi (ör. reklam, ilgisiz bildirim)
                    </span>
                    <input
                      className="field mt-1"
                      value={dismissReason}
                      onChange={(e) => setDismissReason(e.target.value)}
                      required
                    />
                  </label>
                  {dismiss.isError && <Alert tone="danger">{dismiss.error.message}</Alert>}
                  <div className="flex gap-2">
                    <Button
                      type="submit"
                      size="sm"
                      disabled={dismiss.isPending || !dismissReason.trim()}
                    >
                      İlgisiz olarak kapat
                    </Button>
                    <Button variant="secondary" size="sm" onClick={() => setDismissing(false)}>
                      Vazgeç
                    </Button>
                  </div>
                </form>
              ) : (
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" onClick={() => setEditing(true)}>
                    {decision?.needs_review ? 'Departmana yönlendir' : 'Yönlendirmeyi düzelt'}
                  </Button>
                  {canDismiss && (
                    <Button variant="secondary" size="sm" onClick={() => setDismissing(true)}>
                      İlgisiz olarak kapat
                    </Button>
                  )}
                </div>
              )}
            </div>
          )}

          {data.previous_decisions.length > 0 && (
            <details className="rounded-md border border-border bg-surface px-4 py-3 text-[13px]">
              <summary className="font-medium text-text-muted cursor-pointer hover:text-text">
                Önceki kararlar ({data.previous_decisions.length})
              </summary>
              <div className="mt-3 space-y-3">
                {data.previous_decisions.map((d) => (
                  <RoutingSlip key={d.id} decision={d} counts={counts.data} user={user} readOnly />
                ))}
              </div>
            </details>
          )}
        </aside>
      </div>
    </div>
  )
}
