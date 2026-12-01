import type { Counts, Route } from '../lib/api'
import { percent } from '../lib/format'
import { routeDepartmentName, routeDeptColor, routeIntentLabel } from '../lib/text'

/** Listede bir rotanın kısa gösterimi: çerçevesiz, üstte departman noktası+adı, altta konu türü. */
export default function RouteTag({ route, counts }: { route: Route; counts: Counts | undefined }) {
  const done = route.status === 'done'
  const deptName = routeDepartmentName(route, counts)
  const intentName = routeIntentLabel(route, counts)
  const color = routeDeptColor(route, counts)

  return (
    <div
      className={`flex flex-col leading-tight min-w-0 ${done ? 'opacity-65' : ''}`}
      title={`${deptName}: ${intentName} (güven ${percent(route.confidence)})`}
    >
      <span className="inline-flex items-center gap-1.5 text-[12px] font-medium text-text min-w-0">
        <span
          className="size-1.5 rounded-full shrink-0"
          style={{ backgroundColor: color }}
          aria-hidden
        />
        <span className="truncate">{deptName}</span>
        {route.department_archived && (
          <span className="text-[11px] font-normal text-text-subtle shrink-0">(arşivli)</span>
        )}
        {done && (
          <span className="text-[11px] font-normal text-text-subtle shrink-0">· Kapandı</span>
        )}
      </span>
      <span className="pl-3 text-[11px] text-text-subtle truncate">{intentName}</span>
    </div>
  )
}
