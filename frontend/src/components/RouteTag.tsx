import type { Counts, Route } from '../lib/api'
import { percent } from '../lib/format'
import { routeDepartmentName, routeDeptColor, routeIntentLabel } from '../lib/text'

/** Listede bir rotanın kısa gösterimi: departman işaret noktası, adı ve konu türü. */
export default function RouteTag({ route, counts }: { route: Route; counts: Counts | undefined }) {
  const done = route.status === 'done'
  const deptName = routeDepartmentName(route, counts)
  const intentName = routeIntentLabel(route, counts)
  const color = routeDeptColor(route, counts)

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded border px-1.5 py-0.5 text-[11px] leading-tight ${
        done
          ? 'border-border bg-surface-subtle text-text-subtle'
          : 'border-border bg-surface text-text'
      }`}
      title={`${deptName}: ${intentName} (güven ${percent(route.confidence)})`}
    >
      <span
        className="size-1.5 rounded-full shrink-0"
        style={{ backgroundColor: color }}
        aria-hidden
      />
      <span className="font-medium">{deptName}</span>
      {route.department_archived && <span className="text-text-subtle">(arşivli)</span>}
      <span className="text-text-subtle">{intentName}</span>
      {done && <span className="text-text-subtle">· Kapandı</span>}
    </span>
  )
}
