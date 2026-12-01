import type { Counts, Decision, Route, User } from '../lib/api'
import { fullTime, percent } from '../lib/format'
import {
  priorityLabel,
  routeDepartmentName,
  routeDeptColor,
  routeIntentLabel,
  UNKNOWN,
} from '../lib/text'
import { Alert, Badge, Button } from './ui'

const THRESHOLD = 0.75

/** Güven göstergesi: eşiğin (0,75) altı incelemeye gider; çizgi eşiği gösterir. */
function Confidence({ value, color }: { value: number; color: string }) {
  return (
    <div
      className="flex items-center gap-2"
      title={`Güven ${percent(value)}; ${percent(THRESHOLD)} altı incelemeye gider`}
    >
      <div className="relative h-1.5 w-20 rounded-full bg-surface-subtle overflow-hidden" aria-hidden>
        <div
          className="absolute inset-y-0 left-0 rounded-full"
          style={{ width: `${value * 100}%`, backgroundColor: color }}
        />
        <div
          className="absolute inset-y-0 w-px bg-text/50"
          style={{ left: `${THRESHOLD * 100}%` }}
        />
      </div>
      <span className="num text-[12px] font-medium text-text">{percent(value)}</span>
      <span className="sr-only">güven</span>
    </div>
  )
}

interface Props {
  decision: Decision
  counts: Counts | undefined
  user: User
  onDone?: (route: Route) => void
  donePending?: boolean
  /** Geçmiş kararlar için: işlem düğmeleri gösterilmez. */
  readOnly?: boolean
  /** E-posta kapandıysa inceleme uyarısı artık gösterilmez. */
  closed?: boolean
}

export default function RoutingSlip({
  decision,
  counts,
  user,
  onDone,
  donePending,
  readOnly,
  closed,
}: Props) {
  const manual = decision.model === 'manual'
  return (
    <section className="rounded-md border border-border bg-surface">
      <div className="flex items-start justify-between gap-3 border-b border-border px-4 py-3">
        <h2 className="text-[14px] font-semibold text-text">Yönlendirme kararı</h2>
        <div className="text-right text-[11px] text-text-subtle leading-snug">
          <p>{manual ? 'Elle yönlendirildi' : `Yapay zekâ: ${decision.model.replace(/^[a-z]+:/, '')}`}</p>
          <p className="num">{fullTime(decision.created_at)}</p>
        </div>
      </div>

      {decision.needs_review && !closed && !readOnly && (
        <div className="px-4 pt-3">
          <Alert tone="warning">
            <p className="font-semibold">İnceleme gerekli</p>
            <p className="mt-0.5">
              {decision.review_reason?.includes('eşleşmedi')
                ? 'Yapay zekâ bu e-postayı herhangi bir departmanla eşleştiremedi.'
                : decision.review_reason?.includes('eşiğin')
                  ? `Yapay zekâ kararından yeterince emin değil (${percent(THRESHOLD)} altı).`
                  : (decision.review_reason ?? 'Yapay zekâ geçerli bir karar üretemedi.')}
            </p>
          </Alert>
        </div>
      )}

      <ol className="divide-y divide-border">
        {decision.routes.length === 0 && (
          <li className="px-4 py-3 text-[13px] text-text-muted">Bu kararda departman bulunmuyor.</li>
        )}
        {decision.routes.map((route) => {
          const deptName = routeDepartmentName(route, counts)
          const intentName = routeIntentLabel(route, counts)
          const color = routeDeptColor(route, counts)
          const canClose =
            !readOnly &&
            onDone !== undefined &&
            route.department !== UNKNOWN &&
            route.status === 'open' &&
            !decision.needs_review &&
            (user.role === 'admin' || user.departments.includes(route.department))
          return (
            <li key={route.id} className="px-4 py-3 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <span
                    className="size-2.5 rounded-full shrink-0"
                    style={{ backgroundColor: color }}
                    aria-hidden
                  />
                  <span className="text-[14px] font-semibold text-text">{deptName}</span>
                  {route.department_archived && <Badge tone="warning">Arşivli</Badge>}
                </div>
                {route.department !== UNKNOWN && route.origin === 'ai' && (
                  <Confidence value={route.confidence} color={color} />
                )}
              </div>

              <dl className="grid grid-cols-[6.5rem_1fr] gap-y-1 text-[13px]">
                <dt className="text-text-subtle">Konu türü</dt>
                <dd className="font-medium text-text">{intentName}</dd>
                {route.department !== UNKNOWN && (
                  <>
                    <dt className="text-text-subtle">Öncelik</dt>
                    <dd>
                      <Badge
                        tone={
                          route.priority === 'urgent'
                            ? 'danger'
                            : route.priority === 'high'
                              ? 'warning'
                              : 'neutral'
                        }
                      >
                        {priorityLabel[route.priority]}
                      </Badge>
                    </dd>
                  </>
                )}
                {route.suggested_action && (
                  <>
                    <dt className="text-text-subtle">Önerilen işlem</dt>
                    <dd className="text-text-muted">{route.suggested_action}</dd>
                  </>
                )}
              </dl>

              {route.status === 'done' ? (
                <p className="text-[12px] text-text-subtle">
                  Kapatıldı: {route.done_by}
                  {route.done_at && `, ${fullTime(route.done_at)}`}
                </p>
              ) : (
                canClose && (
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={donePending}
                    onClick={() => onDone?.(route)}
                  >
                    İşlendi olarak kapat
                  </Button>
                )
              )}
            </li>
          )
        })}
      </ol>

      {decision.reasoning && (
        <div className="border-t border-border bg-surface-subtle/40 px-4 py-3 text-[13px]">
          <p className="text-[12px] font-medium text-text-subtle">
            {manual ? 'Düzeltme gerekçesi' : 'Karar gerekçesi'}
          </p>
          <p className="mt-1 text-text-muted leading-relaxed whitespace-pre-line">
            {decision.reasoning}
          </p>
        </div>
      )}
    </section>
  )
}
