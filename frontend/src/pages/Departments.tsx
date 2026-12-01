import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Archive,
  ArchiveRestore,
  ArrowDown,
  ArrowUp,
  Bot,
  ChevronDown,
  ChevronRight,
  Lock,
  Pencil,
  Plus,
} from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Alert, Badge, Button, ConfirmDialog, EmptyState, PageHeader } from '../components/ui'
import {
  api,
  type CompanyProfile,
  type DepartmentIntentManage,
  type DepartmentManage,
} from '../lib/api'
import { keys, useCompanyProfile, useMe } from '../lib/hooks'
import { DEPARTMENTS_TEXT as T, deptDotColor } from '../lib/text'

const MAX_NAME = 80
const MAX_SHORT_NAME = 40
const MAX_COMPANY_DESC = 1200
const MIN_DESC = 20
const MAX_DEPT_DESC = 800
const MAX_INTENT_DESC = 400
const MAX_EXAMPLES = 5

function CharCounter({
  value,
  max,
  min,
}: {
  value: string
  max: number
  min?: number
}) {
  const len = value.trim().length
  const over = value.length > max
  const under = min !== undefined && len > 0 && len < min
  return (
    <span
      className={`num text-[11px] ${
        over || under ? 'text-danger font-medium' : 'text-text-subtle'
      }`}
    >
      {value.length}/{max}
    </span>
  )
}

function parseLines(raw: string): string[] {
  return raw
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
}

function parseDomains(raw: string): string[] {
  return raw
    .split(/[\n,]+/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function CompanyProfileCard({
  profile,
  onSaved,
}: {
  profile: CompanyProfile
  onSaved: (msg: string) => void
}) {
  const queryClient = useQueryClient()
  const [name, setName] = useState(profile.name)
  const [shortName, setShortName] = useState(profile.short_name ?? '')
  const [description, setDescription] = useState(profile.description)
  const [domains, setDomains] = useState(profile.internal_domains.join(', '))
  const [error, setError] = useState<string | null>(null)

  const save = useMutation({
    mutationFn: () =>
      api.updateCompanyProfile({
        name,
        short_name: shortName.trim() ? shortName : null,
        description,
        internal_domains: parseDomains(domains),
      }),
    onSuccess: (updated) => {
      setError(null)
      queryClient.setQueryData(keys.companyProfile, updated)
      onSaved(T.companySaved)
    },
    onError: (err: Error) => {
      setError(err.message)
    },
  })

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate()
  }

  return (
    <section className="rounded-md border border-border bg-surface p-5">
      <div className="mb-4">
        <h2 className="text-[14px] font-semibold text-text">{T.companyHeading}</h2>
        <p className="mt-0.5 text-[12px] text-text-muted">{T.companySubtitle}</p>
      </div>
      <form onSubmit={handleSubmit} className="space-y-3.5">
        <div className="grid gap-3.5 md:grid-cols-2">
          <label className="block">
            <span className="flex items-center justify-between text-[12px] font-medium text-text">
              <span>{T.companyNameLabel}</span>
              <CharCounter value={name} max={MAX_NAME} />
            </span>
            <input
              className="field mt-1"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={MAX_NAME}
              required
            />
          </label>
          <label className="block">
            <span className="flex items-center justify-between text-[12px] font-medium text-text">
              <span>{T.companyShortNameLabel}</span>
              <CharCounter value={shortName} max={MAX_SHORT_NAME} />
            </span>
            <input
              className="field mt-1"
              value={shortName}
              onChange={(e) => setShortName(e.target.value)}
              maxLength={MAX_SHORT_NAME}
            />
            <span className="mt-1 block text-[11px] text-text-subtle">{T.companyShortNameHint}</span>
          </label>
        </div>

        <label className="block">
          <span className="flex items-center justify-between text-[12px] font-medium text-text">
            <span>{T.companyDescLabel}</span>
            <CharCounter value={description} max={MAX_COMPANY_DESC} />
          </span>
          <textarea
            className="field mt-1 min-h-[72px]"
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            maxLength={MAX_COMPANY_DESC}
          />
          <span className="mt-1 block text-[11px] text-text-subtle">{T.companyDescHint}</span>
        </label>

        <label className="block">
          <span className="text-[12px] font-medium text-text">{T.companyDomainsLabel}</span>
          <input
            className="field mt-1 font-mono text-[12px]"
            value={domains}
            onChange={(e) => setDomains(e.target.value)}
            placeholder="sirketiniz.com"
          />
          <span className="mt-1 block text-[11px] text-text-subtle">{T.companyDomainsHint}</span>
        </label>

        {error && <Alert tone="danger">{error}</Alert>}

        <div className="flex justify-end">
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? T.savingButton : T.saveButton}
          </Button>
        </div>
      </form>
    </section>
  )
}

function CreateDepartmentForm({
  onCancel,
  onCreated,
}: {
  onCancel: () => void
  onCreated: (msg: string) => void
}) {
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [key, setKey] = useState('')
  const [description, setDescription] = useState('')
  const [color, setColor] = useState('')
  const [intentLabel, setIntentLabel] = useState('')
  const [intentKey, setIntentKey] = useState('')
  const [intentDesc, setIntentDesc] = useState('')
  const [intentExamples, setIntentExamples] = useState('')
  const [error, setError] = useState<string | null>(null)

  const create = useMutation({
    mutationFn: () =>
      api.createDepartment({
        name,
        key: key.trim() || null,
        description,
        color: color.trim() || null,
        intents: [
          {
            label: intentLabel,
            key: intentKey.trim() || null,
            description: intentDesc,
            examples: parseLines(intentExamples),
          },
        ],
      }),
    onSuccess: () => {
      setError(null)
      queryClient.invalidateQueries({ queryKey: keys.departments })
      queryClient.invalidateQueries({ queryKey: keys.counts })
      onCreated(T.deptCreated)
    },
    onError: (err: Error) => {
      setError(err.message)
    },
  })

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    create.mutate()
  }

  return (
    <section className="rounded-md border border-accent/40 bg-surface p-5">
      <h3 className="text-[14px] font-semibold text-text">{T.addDepartmentHeading}</h3>
      <form onSubmit={handleSubmit} className="mt-4 space-y-3.5">
        <div className="grid gap-3.5 md:grid-cols-3">
          <label className="block">
            <span className="flex items-center justify-between text-[12px] font-medium text-text">
              <span>{T.deptNameLabel}</span>
              <CharCounter value={name} max={MAX_NAME} />
            </span>
            <input
              className="field mt-1"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={MAX_NAME}
              required
            />
          </label>
          <label className="block">
            <span className="text-[12px] font-medium text-text">{T.deptKeyLabel}</span>
            <input
              className="field mt-1 font-mono text-[12px]"
              value={key}
              onChange={(e) => setKey(e.target.value)}
              placeholder="kalite_kontrol"
              maxLength={63}
            />
            <span className="mt-1 block text-[11px] text-text-subtle">{T.deptKeyHint}</span>
          </label>
          <label className="block">
            <span className="text-[12px] font-medium text-text">{T.deptColorLabel}</span>
            <input
              className="field mt-1 font-mono text-[12px]"
              value={color}
              onChange={(e) => setColor(e.target.value)}
              placeholder="#0f766e"
              maxLength={7}
            />
            <span className="mt-1 block text-[11px] text-text-subtle">{T.deptColorHint}</span>
          </label>
        </div>

        <label className="block">
          <span className="flex items-center justify-between text-[12px] font-medium text-text">
            <span>{T.deptDescLabel}</span>
            <CharCounter value={description} min={MIN_DESC} max={MAX_DEPT_DESC} />
          </span>
          <textarea
            className="field mt-1 min-h-[64px]"
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            maxLength={MAX_DEPT_DESC}
            required
          />
          <span className="mt-1 block text-[11px] text-text-subtle">{T.deptDescHint}</span>
        </label>

        <div className="border-t border-border pt-3.5 space-y-3">
          <p className="text-[12px] font-semibold text-text">{T.firstIntentHeading}</p>
          <div className="grid gap-3.5 md:grid-cols-2">
            <label className="block">
              <span className="flex items-center justify-between text-[12px] font-medium text-text">
                <span>{T.intentLabelField}</span>
                <CharCounter value={intentLabel} max={MAX_NAME} />
              </span>
              <input
                className="field mt-1"
                value={intentLabel}
                onChange={(e) => setIntentLabel(e.target.value)}
                maxLength={MAX_NAME}
                required
              />
            </label>
            <label className="block">
              <span className="text-[12px] font-medium text-text">{T.intentKeyField}</span>
              <input
                className="field mt-1 font-mono text-[12px]"
                value={intentKey}
                onChange={(e) => setIntentKey(e.target.value)}
                maxLength={63}
              />
            </label>
          </div>
          <label className="block">
            <span className="flex items-center justify-between text-[12px] font-medium text-text">
              <span>{T.intentDescField}</span>
              <CharCounter value={intentDesc} min={MIN_DESC} max={MAX_INTENT_DESC} />
            </span>
            <textarea
              className="field mt-1 min-h-[56px]"
              rows={2}
              value={intentDesc}
              onChange={(e) => setIntentDesc(e.target.value)}
              maxLength={MAX_INTENT_DESC}
              required
            />
            <span className="mt-1 block text-[11px] text-text-subtle">{T.intentDescHint}</span>
          </label>
          <label className="block">
            <span className="flex items-center justify-between text-[12px] font-medium text-text">
              <span>{T.intentExamplesField}</span>
              <span className="num text-[11px] text-text-subtle">
                {parseLines(intentExamples).length}/{MAX_EXAMPLES}
              </span>
            </span>
            <textarea
              className="field mt-1 min-h-[52px]"
              rows={2}
              value={intentExamples}
              onChange={(e) => setIntentExamples(e.target.value)}
            />
            <span className="mt-1 block text-[11px] text-text-subtle">{T.intentExamplesHint}</span>
          </label>
        </div>

        {error && <Alert tone="danger">{error}</Alert>}

        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onCancel} disabled={create.isPending}>
            {T.cancelButton}
          </Button>
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? T.creatingButton : T.createButton}
          </Button>
        </div>
      </form>
    </section>
  )
}

function EditDepartmentForm({
  dept,
  onCancel,
  onSaved,
}: {
  dept: DepartmentManage
  onCancel: () => void
  onSaved: (msg: string) => void
}) {
  const queryClient = useQueryClient()
  const [name, setName] = useState(dept.name)
  const [description, setDescription] = useState(dept.description)
  const [color, setColor] = useState(dept.color ?? '')
  const [error, setError] = useState<string | null>(null)

  const save = useMutation({
    mutationFn: () =>
      api.updateDepartment(dept.key, {
        name,
        description,
        color: color.trim() || null,
      }),
    onSuccess: () => {
      setError(null)
      queryClient.invalidateQueries({ queryKey: keys.departments })
      queryClient.invalidateQueries({ queryKey: keys.counts })
      onSaved(T.deptUpdated)
    },
    onError: (err: Error) => {
      setError(err.message)
    },
  })

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        save.mutate()
      }}
      className="border-t border-border bg-surface-subtle/50 p-4 space-y-3"
    >
      <p className="text-[12px] font-semibold text-text">
        {T.editDepartmentHeading}{' '}
        <span className="font-mono font-normal text-text-subtle">({dept.key})</span>
      </p>
      <div className="grid gap-3 md:grid-cols-2">
        <label className="block">
          <span className="flex items-center justify-between text-[12px] font-medium text-text">
            <span>{T.deptNameLabel}</span>
            <CharCounter value={name} max={MAX_NAME} />
          </span>
          <input
            className="field mt-1"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={MAX_NAME}
            required
          />
        </label>
        <label className="block">
          <span className="text-[12px] font-medium text-text">{T.deptColorLabel}</span>
          <input
            className="field mt-1 font-mono text-[12px]"
            value={color}
            onChange={(e) => setColor(e.target.value)}
            placeholder="#0f766e"
            maxLength={7}
          />
          <span className="mt-1 block text-[11px] text-text-subtle">{T.deptColorHint}</span>
        </label>
      </div>
      <label className="block">
        <span className="flex items-center justify-between text-[12px] font-medium text-text">
          <span>{T.deptDescLabel}</span>
          <CharCounter value={description} min={MIN_DESC} max={MAX_DEPT_DESC} />
        </span>
        <textarea
          className="field mt-1 min-h-[60px]"
          rows={2}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          maxLength={MAX_DEPT_DESC}
          required
        />
        <span className="mt-1 block text-[11px] text-text-subtle">{T.deptDescHint}</span>
      </label>
      {error && <Alert tone="danger">{error}</Alert>}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" size="sm" onClick={onCancel} disabled={save.isPending}>
          {T.cancelButton}
        </Button>
        <Button type="submit" size="sm" disabled={save.isPending}>
          {save.isPending ? T.savingButton : T.saveButton}
        </Button>
      </div>
    </form>
  )
}

function IntentForm({
  deptKey,
  intent,
  onCancel,
  onSaved,
}: {
  deptKey: string
  intent?: DepartmentIntentManage
  onCancel: () => void
  onSaved: (msg: string) => void
}) {
  const queryClient = useQueryClient()
  const isEdit = Boolean(intent)
  const [label, setLabel] = useState(intent?.label ?? '')
  const [key, setKey] = useState('')
  const [description, setDescription] = useState(intent?.description ?? '')
  const [examples, setExamples] = useState(intent?.examples.join('\n') ?? '')
  const [error, setError] = useState<string | null>(null)

  const save = useMutation({
    mutationFn: () =>
      intent
        ? api.updateIntent(deptKey, intent.key, {
            label,
            description,
            examples: parseLines(examples),
          })
        : api.createIntent(deptKey, {
            key: key.trim() || null,
            label,
            description,
            examples: parseLines(examples),
          }),
    onSuccess: () => {
      setError(null)
      queryClient.invalidateQueries({ queryKey: keys.departments })
      queryClient.invalidateQueries({ queryKey: keys.counts })
      onSaved(isEdit ? T.intentUpdated : T.intentCreated)
    },
    onError: (err: Error) => {
      setError(err.message)
    },
  })

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        save.mutate()
      }}
      className="rounded-md border border-border-strong bg-surface-subtle/50 p-3.5 space-y-3"
    >
      <p className="text-[12px] font-semibold text-text">
        {isEdit ? T.editIntentHeading : T.addIntentButton}
        {intent && (
          <span className="ml-1.5 font-mono font-normal text-text-subtle">({intent.key})</span>
        )}
      </p>
      <div className={`grid gap-3 ${isEdit ? '' : 'md:grid-cols-2'}`}>
        <label className="block">
          <span className="flex items-center justify-between text-[12px] font-medium text-text">
            <span>{T.intentLabelField}</span>
            <CharCounter value={label} max={MAX_NAME} />
          </span>
          <input
            className="field mt-1"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            maxLength={MAX_NAME}
            required
          />
        </label>
        {!isEdit && (
          <label className="block">
            <span className="text-[12px] font-medium text-text">{T.intentKeyField}</span>
            <input
              className="field mt-1 font-mono text-[12px]"
              value={key}
              onChange={(e) => setKey(e.target.value)}
              maxLength={63}
            />
          </label>
        )}
      </div>
      <label className="block">
        <span className="flex items-center justify-between text-[12px] font-medium text-text">
          <span>{T.intentDescField}</span>
          <CharCounter value={description} min={MIN_DESC} max={MAX_INTENT_DESC} />
        </span>
        <textarea
          className="field mt-1 min-h-[56px]"
          rows={2}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          maxLength={MAX_INTENT_DESC}
          required
        />
        <span className="mt-1 block text-[11px] text-text-subtle">{T.intentDescHint}</span>
      </label>
      <label className="block">
        <span className="flex items-center justify-between text-[12px] font-medium text-text">
          <span>{T.intentExamplesField}</span>
          <span className="num text-[11px] text-text-subtle">
            {parseLines(examples).length}/{MAX_EXAMPLES}
          </span>
        </span>
        <textarea
          className="field mt-1 min-h-[52px]"
          rows={2}
          value={examples}
          onChange={(e) => setExamples(e.target.value)}
        />
        <span className="mt-1 block text-[11px] text-text-subtle">{T.intentExamplesHint}</span>
      </label>
      {error && <Alert tone="danger">{error}</Alert>}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" size="sm" onClick={onCancel} disabled={save.isPending}>
          {T.cancelButton}
        </Button>
        <Button type="submit" size="sm" disabled={save.isPending}>
          {save.isPending ? T.savingButton : T.saveButton}
        </Button>
      </div>
    </form>
  )
}

export default function Departments() {
  const me = useMe()
  const isAdmin = me.data?.role === 'admin'
  const queryClient = useQueryClient()

  const company = useCompanyProfile(isAdmin)
  const departments = useQuery({
    queryKey: keys.departments,
    queryFn: api.departments,
    enabled: isAdmin,
  })

  const [notice, setNotice] = useState<{ tone: 'success' | 'warning'; text: string } | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [creatingDept, setCreatingDept] = useState(false)
  const [editingDeptKey, setEditingDeptKey] = useState<string | null>(null)
  const [expandedKeys, setExpandedKeys] = useState<Record<string, boolean>>({})
  const [addingIntentFor, setAddingIntentFor] = useState<string | null>(null)
  const [editingIntent, setEditingIntent] = useState<{ deptKey: string; ikey: string } | null>(null)
  const [showArchived, setShowArchived] = useState(false)
  const [archiveDeptTarget, setArchiveDeptTarget] = useState<DepartmentManage | null>(null)
  const [archiveIntentTarget, setArchiveIntentTarget] = useState<{
    deptKey: string
    intent: DepartmentIntentManage
  } | null>(null)

  const invalidateAll = () => {
    queryClient.invalidateQueries({ queryKey: keys.departments })
    queryClient.invalidateQueries({ queryKey: keys.counts })
  }

  const reorder = useMutation({
    mutationFn: (orderKeys: string[]) => api.reorderDepartments(orderKeys),
    onSuccess: (updated) => {
      setActionError(null)
      queryClient.setQueryData(keys.departments, updated)
      queryClient.invalidateQueries({ queryKey: keys.counts })
    },
    onError: (err: Error) => setActionError(err.message),
  })

  const archiveDept = useMutation({
    mutationFn: (deptKey: string) => api.archiveDepartment(deptKey),
    onSuccess: (updated) => {
      setActionError(null)
      setArchiveDeptTarget(null)
      invalidateAll()
      if (updated.warning) {
        setNotice({ tone: 'warning', text: `${T.deptArchived} ${updated.warning}` })
      } else {
        setNotice({ tone: 'success', text: T.deptArchived })
      }
    },
    onError: (err: Error) => {
      setArchiveDeptTarget(null)
      setActionError(err.message)
    },
  })

  const restoreDept = useMutation({
    mutationFn: (deptKey: string) => api.restoreDepartment(deptKey),
    onSuccess: () => {
      setActionError(null)
      invalidateAll()
      setNotice({ tone: 'success', text: T.deptRestored })
    },
    onError: (err: Error) => setActionError(err.message),
  })

  const archiveIntentMut = useMutation({
    mutationFn: ({ deptKey, ikey }: { deptKey: string; ikey: string }) =>
      api.archiveIntent(deptKey, ikey),
    onSuccess: () => {
      setActionError(null)
      setArchiveIntentTarget(null)
      invalidateAll()
      setNotice({ tone: 'success', text: T.intentArchived })
    },
    onError: (err: Error) => {
      setArchiveIntentTarget(null)
      setActionError(err.message)
    },
  })

  const restoreIntentMut = useMutation({
    mutationFn: ({ deptKey, ikey }: { deptKey: string; ikey: string }) =>
      api.restoreIntent(deptKey, ikey),
    onSuccess: () => {
      setActionError(null)
      invalidateAll()
      setNotice({ tone: 'success', text: T.intentRestored })
    },
    onError: (err: Error) => setActionError(err.message),
  })

  if (me.isPending) {
    return <p className="px-6 py-8 text-[13px] text-text-muted">{T.loading}</p>
  }
  if (!isAdmin) {
    return (
      <div className="px-5 lg:px-8 py-6 max-w-5xl">
        <Alert tone="danger">{T.forbidden}</Alert>
      </div>
    )
  }

  const allItems = departments.data?.items ?? []
  const activeItems = allItems.filter((d) => !d.archived)
  const archivedCount = allItems.length - activeItems.length
  const visibleItems = showArchived ? allItems : activeItems

  const moveDept = (deptKey: string, delta: -1 | 1) => {
    const activeKeys = activeItems.map((d) => d.key)
    const idx = activeKeys.indexOf(deptKey)
    const nextIdx = idx + delta
    if (idx < 0 || nextIdx < 0 || nextIdx >= activeKeys.length) return
    const nextOrder = [...activeKeys]
    const [moved] = nextOrder.splice(idx, 1)
    nextOrder.splice(nextIdx, 0, moved)
    reorder.mutate(nextOrder)
  }

  const toggleExpand = (deptKey: string) => {
    setExpandedKeys((prev) => ({ ...prev, [deptKey]: !prev[deptKey] }))
  }

  return (
    <div className="px-5 lg:px-8 py-6 max-w-5xl space-y-6">
      <PageHeader title={T.pageTitle} subtitle={T.pageSubtitle} />

      {notice && (
        <Alert tone={notice.tone} onClose={() => setNotice(null)}>
          {notice.text}
        </Alert>
      )}
      {actionError && (
        <Alert tone="danger" onClose={() => setActionError(null)}>
          {actionError}
        </Alert>
      )}

      {company.isError && <Alert tone="danger">{company.error.message}</Alert>}
      {company.data && (
        <CompanyProfileCard
          key={company.data.config_version}
          profile={company.data}
          onSaved={(msg) => setNotice({ tone: 'success', text: msg })}
        />
      )}

      <section className="space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <h2 className="text-[14px] font-semibold text-text">
              {T.departmentsHeading}{' '}
              <span className="num font-normal text-text-subtle">({activeItems.length})</span>
            </h2>
            {archivedCount > 0 && (
              <label className="inline-flex items-center gap-1.5 text-[12px] text-text-muted cursor-pointer">
                <input
                  type="checkbox"
                  checked={showArchived}
                  onChange={(e) => setShowArchived(e.target.checked)}
                />
                <span>
                  {T.showArchivedToggle} ({archivedCount})
                </span>
              </label>
            )}
          </div>
          {!creatingDept && (
            <Button size="sm" onClick={() => setCreatingDept(true)}>
              <Plus className="size-3.5" strokeWidth={2} aria-hidden />
              {T.addDepartmentButton}
            </Button>
          )}
        </div>

        {creatingDept && (
          <CreateDepartmentForm
            onCancel={() => setCreatingDept(false)}
            onCreated={(msg) => {
              setCreatingDept(false)
              setNotice({ tone: 'success', text: msg })
            }}
          />
        )}

        {departments.isPending && <p className="text-[13px] text-text-muted">{T.loading}</p>}
        {departments.isError && <Alert tone="danger">{departments.error.message}</Alert>}

        {departments.data && visibleItems.length === 0 && (
          <EmptyState title={T.emptyDepartments} />
        )}

        {visibleItems.length > 0 && (
          <div className="space-y-2.5">
            {visibleItems.map((dept) => {
              const activeIdx = activeItems.findIndex((a) => a.key === dept.key)
              const isExpanded = expandedKeys[dept.key] ?? !dept.archived
              const isEditing = editingDeptKey === dept.key
              const visibleIntents = showArchived
                ? dept.intents
                : dept.intents.filter((i) => !i.archived)

              return (
                <article
                  key={dept.key}
                  className={`rounded-md border border-border bg-surface ${
                    dept.archived ? 'opacity-75' : ''
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
                    <div className="min-w-0 flex-1 flex items-start gap-2.5">
                      <button
                        type="button"
                        className="mt-0.5 text-text-subtle hover:text-text cursor-pointer"
                        aria-expanded={isExpanded}
                        aria-label={`${dept.name} konu türlerini aç/kapat`}
                        onClick={() => toggleExpand(dept.key)}
                      >
                        {isExpanded ? (
                          <ChevronDown className="size-4" strokeWidth={1.75} />
                        ) : (
                          <ChevronRight className="size-4" strokeWidth={1.75} />
                        )}
                      </button>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className="size-2.5 rounded-full shrink-0"
                            style={{ backgroundColor: deptDotColor(dept.key, dept.color) }}
                            aria-hidden
                          />
                          <h3 className="text-[14px] font-semibold text-text">{dept.name}</h3>
                          <Badge className="font-mono">{dept.key}</Badge>
                          {dept.has_agent && (
                            <Badge tone="accent">
                              <Bot className="size-3" strokeWidth={1.75} aria-hidden />
                              {T.agentBadge}
                            </Badge>
                          )}
                          {dept.archived && <Badge tone="warning">{T.archivedBadge}</Badge>}
                        </div>
                        <p className="mt-1 text-[13px] text-text-muted">{dept.description}</p>
                      </div>
                    </div>

                    <div className="flex items-center gap-1 shrink-0">
                      {!dept.archived && (
                        <>
                          <Button
                            variant="ghost"
                            size="sm"
                            aria-label={`${dept.name}: ${T.moveUpLabel}`}
                            title={T.moveUpLabel}
                            disabled={reorder.isPending || activeIdx <= 0}
                            onClick={() => moveDept(dept.key, -1)}
                          >
                            <ArrowUp className="size-3.5" strokeWidth={1.75} />
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            aria-label={`${dept.name}: ${T.moveDownLabel}`}
                            title={T.moveDownLabel}
                            disabled={reorder.isPending || activeIdx >= activeItems.length - 1}
                            onClick={() => moveDept(dept.key, 1)}
                          >
                            <ArrowDown className="size-3.5" strokeWidth={1.75} />
                          </Button>
                        </>
                      )}
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => setEditingDeptKey(isEditing ? null : dept.key)}
                      >
                        <Pencil className="size-3.5" strokeWidth={1.75} aria-hidden />
                        {T.editButton}
                      </Button>
                      {dept.archived ? (
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={restoreDept.isPending}
                          onClick={() => restoreDept.mutate(dept.key)}
                        >
                          <ArchiveRestore className="size-3.5" strokeWidth={1.75} aria-hidden />
                          {T.restoreButton}
                        </Button>
                      ) : (
                        <Button
                          variant="danger"
                          size="sm"
                          onClick={() => setArchiveDeptTarget(dept)}
                        >
                          <Archive className="size-3.5" strokeWidth={1.75} aria-hidden />
                          {T.archiveButton}
                        </Button>
                      )}
                    </div>
                  </div>

                  {isEditing && (
                    <EditDepartmentForm
                      dept={dept}
                      onCancel={() => setEditingDeptKey(null)}
                      onSaved={(msg) => {
                        setEditingDeptKey(null)
                        setNotice({ tone: 'success', text: msg })
                      }}
                    />
                  )}

                  {isExpanded && (
                    <div className="border-t border-border px-4 py-3 space-y-2.5">
                      <div className="overflow-x-auto">
                        <table className="data-table">
                          <thead>
                            <tr>
                              <th className="w-56">Konu türü</th>
                              <th>Açıklama ve örnekler</th>
                              <th className="w-40 text-right">İşlem</th>
                            </tr>
                          </thead>
                          <tbody>
                            {visibleIntents.map((intent) => {
                              const isEditingThis =
                                editingIntent?.deptKey === dept.key &&
                                editingIntent.ikey === intent.key
                              if (isEditingThis) {
                                return (
                                  <tr key={intent.key}>
                                    <td colSpan={3}>
                                      <IntentForm
                                        deptKey={dept.key}
                                        intent={intent}
                                        onCancel={() => setEditingIntent(null)}
                                        onSaved={(msg) => {
                                          setEditingIntent(null)
                                          setNotice({ tone: 'success', text: msg })
                                        }}
                                      />
                                    </td>
                                  </tr>
                                )
                              }
                              return (
                                <tr
                                  key={intent.key}
                                  className={intent.archived ? 'opacity-65' : undefined}
                                >
                                  <td>
                                    <div className="font-medium text-text">{intent.label}</div>
                                    <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
                                      <span className="font-mono text-[11px] text-text-subtle">
                                        {intent.key}
                                      </span>
                                      {intent.locked && (
                                        <span title={T.lockedTooltip}>
                                          <Badge tone="accent">
                                            <Lock
                                              className="size-2.5"
                                              strokeWidth={2}
                                              aria-hidden
                                            />
                                            {T.lockedBadge}
                                          </Badge>
                                        </span>
                                      )}
                                      {intent.archived && (
                                        <Badge tone="warning">{T.archivedBadge}</Badge>
                                      )}
                                    </div>
                                  </td>
                                  <td>
                                    <p className="text-[13px] text-text-muted">
                                      {intent.description}
                                    </p>
                                    {intent.examples.length > 0 && (
                                      <p className="mt-1 text-[12px] text-text-subtle">
                                        Örnek: “{intent.examples[0]}”
                                        {intent.examples.length > 1 &&
                                          ` (+${intent.examples.length - 1})`}
                                      </p>
                                    )}
                                  </td>
                                  <td className="text-right whitespace-nowrap">
                                    <div className="inline-flex items-center gap-1">
                                      <Button
                                        variant="ghost"
                                        size="sm"
                                        onClick={() =>
                                          setEditingIntent({ deptKey: dept.key, ikey: intent.key })
                                        }
                                      >
                                        {T.editButton}
                                      </Button>
                                      {intent.archived ? (
                                        <Button
                                          variant="ghost"
                                          size="sm"
                                          disabled={restoreIntentMut.isPending}
                                          onClick={() =>
                                            restoreIntentMut.mutate({
                                              deptKey: dept.key,
                                              ikey: intent.key,
                                            })
                                          }
                                        >
                                          {T.restoreButton}
                                        </Button>
                                      ) : (
                                        !intent.locked && (
                                          <Button
                                            variant="ghost"
                                            size="sm"
                                            className="text-danger hover:text-danger"
                                            onClick={() =>
                                              setArchiveIntentTarget({
                                                deptKey: dept.key,
                                                intent,
                                              })
                                            }
                                          >
                                            {T.archiveButton}
                                          </Button>
                                        )
                                      )}
                                    </div>
                                  </td>
                                </tr>
                              )
                            })}
                          </tbody>
                        </table>
                      </div>

                      {addingIntentFor === dept.key ? (
                        <IntentForm
                          deptKey={dept.key}
                          onCancel={() => setAddingIntentFor(null)}
                          onSaved={(msg) => {
                            setAddingIntentFor(null)
                            setNotice({ tone: 'success', text: msg })
                          }}
                        />
                      ) : (
                        !dept.archived && (
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => setAddingIntentFor(dept.key)}
                          >
                            <Plus className="size-3.5" strokeWidth={2} aria-hidden />
                            {T.addIntentButton}
                          </Button>
                        )
                      )}
                    </div>
                  )}
                </article>
              )
            })}
          </div>
        )}
      </section>

      <ConfirmDialog
        open={archiveDeptTarget !== null}
        title={
          archiveDeptTarget ? `${T.archiveDeptTitle}: ${archiveDeptTarget.name}` : T.archiveDeptTitle
        }
        description={T.archiveDeptBody}
        warning={archiveDeptTarget?.has_agent ? T.archiveDeptAgentWarning : null}
        confirmLabel={T.archiveButton}
        pending={archiveDept.isPending}
        onCancel={() => setArchiveDeptTarget(null)}
        onConfirm={() => {
          if (archiveDeptTarget) archiveDept.mutate(archiveDeptTarget.key)
        }}
      />

      <ConfirmDialog
        open={archiveIntentTarget !== null}
        title={
          archiveIntentTarget
            ? `${T.archiveIntentTitle}: ${archiveIntentTarget.intent.label}`
            : T.archiveIntentTitle
        }
        description={T.archiveIntentBody}
        confirmLabel={T.archiveButton}
        pending={archiveIntentMut.isPending}
        onCancel={() => setArchiveIntentTarget(null)}
        onConfirm={() => {
          if (archiveIntentTarget) {
            archiveIntentMut.mutate({
              deptKey: archiveIntentTarget.deptKey,
              ikey: archiveIntentTarget.intent.key,
            })
          }
        }}
      />
    </div>
  )
}
