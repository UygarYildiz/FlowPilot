import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Alert, Badge, Button, ConfirmDialog, EmptyState, PageHeader } from '../components/ui'
import {
  api,
  ApiError,
  type PilotApplication,
  type PilotApplicationStatus,
} from '../lib/api'
import { fullTime } from '../lib/format'
import { keys, useMe } from '../lib/hooks'
import { PILOT_APPLICATIONS_TEXT, PILOT_STATUS_LABEL } from '../lib/text'

const STATUS_OPTIONS: PilotApplicationStatus[] = ['new', 'contacted', 'closed']

function statusTone(status: PilotApplicationStatus) {
  if (status === 'new') return 'accent' as const
  if (status === 'contacted') return 'warning' as const
  return 'neutral' as const
}

export default function PilotApplications() {
  const me = useMe()
  const isAdmin = me.data?.role === 'admin'
  const queryClient = useQueryClient()
  const [statusFilter, setStatusFilter] = useState<PilotApplicationStatus | ''>('')
  const [deleteTarget, setDeleteTarget] = useState<PilotApplication | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const list = useQuery({
    queryKey: [...keys.pilotApplications, statusFilter],
    queryFn: () => api.pilotApplications(statusFilter || undefined),
    enabled: Boolean(isAdmin),
  })

  const updateStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: PilotApplicationStatus }) =>
      api.updatePilotApplicationStatus(id, status),
    onSuccess: () => {
      setError(null)
      queryClient.invalidateQueries({ queryKey: keys.pilotApplications })
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : 'Durum güncellenemedi.')
    },
  })

  const remove = useMutation({
    mutationFn: (id: string) => api.deletePilotApplication(id),
    onSuccess: () => {
      setDeleteTarget(null)
      setError(null)
      setNotice(PILOT_APPLICATIONS_TEXT.deletedNotice)
      queryClient.invalidateQueries({ queryKey: keys.pilotApplications })
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : 'Başvuru silinemedi.')
    },
  })

  if (!isAdmin) {
    return (
      <div className="p-6 lg:p-8 max-w-5xl">
        <PageHeader title={PILOT_APPLICATIONS_TEXT.pageTitle} />
        <div className="mt-4">
          <Alert tone="warning">{PILOT_APPLICATIONS_TEXT.forbidden}</Alert>
        </div>
      </div>
    )
  }

  const items = list.data?.items ?? []

  return (
    <div className="p-5 lg:p-8 max-w-6xl space-y-5">
      <PageHeader
        title={PILOT_APPLICATIONS_TEXT.pageTitle}
        subtitle={PILOT_APPLICATIONS_TEXT.pageSubtitle}
      />

      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Durum filtresi">
        <Button
          size="sm"
          variant={statusFilter === '' ? 'primary' : 'secondary'}
          onClick={() => setStatusFilter('')}
        >
          {PILOT_APPLICATIONS_TEXT.filterAll}
        </Button>
        {STATUS_OPTIONS.map((st) => (
          <Button
            key={st}
            size="sm"
            variant={statusFilter === st ? 'primary' : 'secondary'}
            onClick={() => setStatusFilter(st)}
          >
            {PILOT_STATUS_LABEL[st]}
          </Button>
        ))}
      </div>

      {notice && (
        <Alert tone="success" onClose={() => setNotice(null)}>
          {notice}
        </Alert>
      )}
      {error && (
        <Alert tone="danger" onClose={() => setError(null)}>
          {error}
        </Alert>
      )}

      {list.isPending && (
        <p className="text-[13px] text-text-muted">{PILOT_APPLICATIONS_TEXT.loading}</p>
      )}
      {list.isError && <Alert tone="danger">{list.error.message}</Alert>}

      {list.isSuccess && items.length === 0 && (
        <EmptyState title={PILOT_APPLICATIONS_TEXT.empty} />
      )}

      {list.isSuccess && items.length > 0 && (
        <div className="overflow-x-auto rounded-md border border-border bg-surface">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">{PILOT_APPLICATIONS_TEXT.colDate}</th>
                <th scope="col">{PILOT_APPLICATIONS_TEXT.colApplicant}</th>
                <th scope="col">{PILOT_APPLICATIONS_TEXT.colCompany}</th>
                <th scope="col">{PILOT_APPLICATIONS_TEXT.colNote}</th>
                <th scope="col">{PILOT_APPLICATIONS_TEXT.colStatus}</th>
                <th scope="col" className="text-right">
                  {PILOT_APPLICATIONS_TEXT.colActions}
                </th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.id}>
                  <td className="num whitespace-nowrap text-[12px] text-text-muted">
                    {fullTime(item.created_at)}
                  </td>
                  <td>
                    <div className="font-medium text-text">{item.full_name}</div>
                    <div className="font-mono text-[12px] text-text-subtle">{item.work_email}</div>
                    {item.role && <div className="text-[12px] text-text-muted">{item.role}</div>}
                  </td>
                  <td>
                    <div className="font-medium text-text">{item.company}</div>
                    <div className="text-[12px] text-text-subtle">{item.company_size}</div>
                  </td>
                  <td className="max-w-xs text-[12px] text-text-muted whitespace-pre-wrap break-words">
                    {item.note || '—'}
                  </td>
                  <td>
                    <div className="flex flex-col gap-1.5 items-start">
                      <Badge tone={statusTone(item.status)}>{PILOT_STATUS_LABEL[item.status]}</Badge>
                      <select
                        aria-label={`${item.full_name} başvuru durumu`}
                        className="field !h-7 !py-0 !text-[12px] w-36"
                        value={item.status}
                        disabled={updateStatus.isPending}
                        onChange={(e) =>
                          updateStatus.mutate({
                            id: item.id,
                            status: e.target.value as PilotApplicationStatus,
                          })
                        }
                      >
                        {STATUS_OPTIONS.map((st) => (
                          <option key={st} value={st}>
                            {PILOT_STATUS_LABEL[st]}
                          </option>
                        ))}
                      </select>
                    </div>
                  </td>
                  <td className="text-right whitespace-nowrap">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setDeleteTarget(item)}
                      aria-label={`${item.full_name} başvurusunu sil`}
                    >
                      <Trash2 className="size-3.5" strokeWidth={1.75} aria-hidden />
                      {PILOT_APPLICATIONS_TEXT.deleteButton}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={PILOT_APPLICATIONS_TEXT.deleteConfirmTitle}
        description={
          deleteTarget
            ? `${deleteTarget.full_name} (${deleteTarget.work_email}) — ${PILOT_APPLICATIONS_TEXT.deleteConfirmBody}`
            : ''
        }
        confirmLabel={PILOT_APPLICATIONS_TEXT.deleteConfirmOk}
        cancelLabel={PILOT_APPLICATIONS_TEXT.deleteConfirmCancel}
        confirmVariant="danger-solid"
        pending={remove.isPending}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => {
          if (deleteTarget) remove.mutate(deleteTarget.id)
        }}
      />
    </div>
  )
}
