import { type FormEvent, useState } from 'react'
import type { Counts, Priority, Route, RouteInput } from '../lib/api'
import { priorityLabel, UNKNOWN } from '../lib/text'
import { Alert, Button } from './ui'

interface Props {
  counts: Counts
  current: Route[]
  pending: boolean
  error: string | null
  onSubmit: (routes: RouteInput[], reason: string) => void
  onCancel: () => void
}

function firstIntent(counts: Counts, department: string) {
  return counts.departments.find((d) => d.key === department)?.intents[0]?.key ?? ''
}

export default function CorrectionForm({
  counts,
  current,
  pending,
  error,
  onSubmit,
  onCancel,
}: Props) {
  const activeDeptKeys = new Set(counts.departments.map((d) => d.key))
  const initial = current
    .filter((r) => r.department !== UNKNOWN && r.intent && activeDeptKeys.has(r.department))
    .map((r) => ({ department: r.department, intent: r.intent as string, priority: r.priority }))
  const [rows, setRows] = useState<RouteInput[]>(
    initial.length
      ? initial
      : [
          {
            department: counts.departments[0].key,
            intent: firstIntent(counts, counts.departments[0].key),
            priority: 'normal',
          },
        ],
  )
  const [reason, setReason] = useState('')

  const update = (index: number, patch: Partial<RouteInput>) =>
    setRows((all) => all.map((row, i) => (i === index ? { ...row, ...patch } : row)))

  const unused = counts.departments.filter((d) => !rows.some((r) => r.department === d.key))

  const submit = (event: FormEvent) => {
    event.preventDefault()
    onSubmit(rows, reason)
  }

  return (
    <form onSubmit={submit} className="space-y-3.5" aria-label="Yönlendirmeyi düzelt">
      {rows.map((row, index) => {
        const department = counts.departments.find((d) => d.key === row.department)
        return (
          <fieldset
            key={index}
            className="grid grid-cols-[1fr_auto] gap-2.5 items-end rounded-md border border-border bg-surface-subtle/40 p-3"
          >
            <legend className="sr-only">Departman {index + 1}</legend>
            <label className="block col-span-2">
              <span className="text-[12px] font-medium text-text">Departman</span>
              <select
                className="field mt-1"
                value={row.department}
                onChange={(e) =>
                  update(index, {
                    department: e.target.value,
                    intent: firstIntent(counts, e.target.value),
                  })
                }
              >
                {counts.departments
                  .filter(
                    (d) => d.key === row.department || !rows.some((r) => r.department === d.key),
                  )
                  .map((d) => (
                    <option key={d.key} value={d.key}>
                      {d.name}
                    </option>
                  ))}
              </select>
            </label>
            <label className="block col-span-2">
              <span className="text-[12px] font-medium text-text">Konu türü</span>
              <select
                className="field mt-1"
                value={row.intent}
                onChange={(e) => update(index, { intent: e.target.value })}
              >
                {department?.intents.map((intent) => (
                  <option key={intent.key} value={intent.key} title={intent.description}>
                    {intent.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="text-[12px] font-medium text-text">Öncelik</span>
              <select
                className="field mt-1"
                value={row.priority}
                onChange={(e) => update(index, { priority: e.target.value as Priority })}
              >
                {(Object.keys(priorityLabel) as Priority[]).map((p) => (
                  <option key={p} value={p}>
                    {priorityLabel[p]}
                  </option>
                ))}
              </select>
            </label>
            <Button
              variant="secondary"
              size="sm"
              disabled={rows.length === 1}
              onClick={() => setRows((all) => all.filter((_, i) => i !== index))}
            >
              Kaldır
            </Button>
          </fieldset>
        )
      })}
      {unused.length > 0 && (
        <Button
          variant="ghost"
          size="sm"
          onClick={() =>
            setRows((all) => [
              ...all,
              {
                department: unused[0].key,
                intent: firstIntent(counts, unused[0].key),
                priority: 'normal',
              },
            ])
          }
        >
          Bir departman daha ekle
        </Button>
      )}
      <label className="block">
        <span className="text-[12px] font-medium text-text">
          Düzeltme gerekçesi (kayda geçer ve yapay zekâ ölçümünde kullanılır)
        </span>
        <textarea
          className="field mt-1 min-h-[72px]"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          required
        />
      </label>
      {error && <Alert tone="danger">{error}</Alert>}
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={pending || !reason.trim()}>
          {pending ? 'Kaydediliyor…' : 'Yönlendirmeyi kaydet'}
        </Button>
        <Button variant="secondary" size="sm" onClick={onCancel}>
          Vazgeç
        </Button>
      </div>
    </form>
  )
}
