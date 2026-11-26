import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useEffect, useState } from 'react'
import {
  api,
  ApiError,
  type Mailbox,
  type MailboxPreset,
  type MailboxTestResult,
} from '../lib/api'
import { fullTime } from '../lib/format'
import { keys, useMe } from '../lib/hooks'
import { MAILBOX_TEXT } from '../lib/text'

interface FormState {
  presetKey: string
  name: string
  host: string
  port: string
  username: string
  password: string
  folder: string
  enabled: boolean
}

const INITIAL_FORM: FormState = {
  presetKey: '',
  name: '',
  host: '',
  port: '993',
  username: '',
  password: '',
  folder: 'INBOX',
  enabled: true,
}

function matchPresetKey(presets: MailboxPreset[] | undefined, host: string): string {
  if (!presets) return ''
  const hit = presets.find((p) => p.host && p.host === host.toLowerCase())
  return hit ? hit.key : 'other'
}

export default function Mailboxes() {
  const me = useMe()
  const queryClient = useQueryClient()
  const isAdmin = me.data?.role === 'admin'
  const isDemo = Boolean(me.data?.demo_mode)
  const canAccess = isAdmin && !isDemo

  const mailboxes = useQuery({
    queryKey: keys.mailboxes,
    queryFn: api.mailboxes,
    enabled: canAccess,
  })
  const presets = useQuery({
    queryKey: keys.mailboxPresets,
    queryFn: api.mailboxPresets,
    enabled: canAccess,
  })

  const [editing, setEditing] = useState<Mailbox | null>(null)
  const [form, setForm] = useState<FormState>(INITIAL_FORM)
  const [formError, setFormError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [testResult, setTestResult] = useState<MailboxTestResult | null>(null)
  const [availableFolders, setAvailableFolders] = useState<string[] | null>(null)
  const [customFolderMode, setCustomFolderMode] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<Mailbox | null>(null)

  const resetForm = () => {
    setEditing(null)
    setForm(INITIAL_FORM)
    setFormError(null)
    setTestResult(null)
    setAvailableFolders(null)
    setCustomFolderMode(false)
  }

  const connectionChanged =
    editing !== null &&
    (form.host.trim().toLowerCase() !== editing.host ||
      (Number(form.port) || 993) !== editing.port ||
      form.username.trim() !== editing.username)

  const passwordMissingOnChange = connectionChanged && !form.password.trim()

  const selectedPreset = presets.data?.find((p) => p.key === form.presetKey)

  const selectPreset = (key: string) => {
    const preset = presets.data?.find((p) => p.key === key)
    setForm((prev) => ({
      ...prev,
      presetKey: key,
      host: preset ? preset.host : prev.host,
      port: preset ? String(preset.port) : prev.port,
      folder: preset ? preset.folder : prev.folder,
    }))
    setTestResult(null)
  }

  const startEdit = (mb: Mailbox) => {
    setEditing(mb)
    setForm({
      presetKey: matchPresetKey(presets.data, mb.host),
      name: mb.name,
      host: mb.host,
      port: String(mb.port),
      username: mb.username,
      password: '',
      folder: mb.folder,
      enabled: mb.enabled,
    })
    setFormError(null)
    setNotice(null)
    setTestResult(null)
    setAvailableFolders(null)
    setCustomFolderMode(false)
  }

  const saveMutation = useMutation({
    mutationFn: async () => {
      const port = Number(form.port) || 993
      const folder = form.folder.trim() || 'INBOX'
      if (editing && editing.id) {
        return api.updateMailbox(editing.id, {
          name: form.name.trim(),
          host: form.host.trim(),
          port,
          username: form.username.trim(),
          ...(form.password.trim() ? { password: form.password } : {}),
          folder,
          enabled: form.enabled,
        })
      }
      return api.createMailbox({
        name: form.name.trim(),
        host: form.host.trim(),
        port,
        username: form.username.trim(),
        password: form.password,
        folder,
        enabled: form.enabled,
      })
    },
    onSuccess: () => {
      resetForm()
      setNotice(MAILBOX_TEXT.savedNotice)
      void queryClient.invalidateQueries({ queryKey: keys.mailboxes })
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : 'Kaydedilemedi.')
    },
  })

  const testMutation = useMutation({
    mutationFn: () =>
      api.testMailbox({
        id: editing?.id ?? undefined,
        host: form.host.trim(),
        port: Number(form.port) || 993,
        username: form.username.trim(),
        password: form.password,
        folder: form.folder.trim() || 'INBOX',
      }),
    onSuccess: (res) => {
      setTestResult(res)
      if (res.folders && res.folders.length > 0) {
        setAvailableFolders(res.folders)
        setCustomFolderMode(false)
      }
    },
    onError: (err) => {
      setTestResult({
        ok: false,
        message_count: null,
        folders: null,
        error: err instanceof Error ? err.message : 'Bağlantı sınanamadı.',
      })
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteMailbox(id),
    onSuccess: () => {
      if (editing?.id === deleteTarget?.id) {
        resetForm()
      }
      setDeleteTarget(null)
      setNotice(MAILBOX_TEXT.deletedNotice)
      void queryClient.invalidateQueries({ queryKey: keys.mailboxes })
    },
  })

  const importEnvMutation = useMutation({
    mutationFn: api.importEnvMailbox,
    onSuccess: () => {
      setFormError(null)
      setNotice(MAILBOX_TEXT.importedEnvNotice)
      void queryClient.invalidateQueries({ queryKey: keys.mailboxes })
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : 'Panele taşınamadı.')
    },
  })

  const toggleMutation = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      api.updateMailbox(id, { enabled }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: keys.mailboxes })
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : 'Durum güncellenemedi.')
    },
  })

  useEffect(() => {
    if (!deleteTarget) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !deleteMutation.isPending) setDeleteTarget(null)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [deleteTarget, deleteMutation.isPending])

  if (!isAdmin) {
    return (
      <div className="px-5 lg:px-10 py-8 max-w-4xl">
        <h1 className="wide text-3xl font-extrabold">{MAILBOX_TEXT.pageTitle}</h1>
        <p role="alert" className="mt-6 rounded-md border border-danger bg-panel px-4 py-3 text-danger">
          {MAILBOX_TEXT.forbidden}
        </p>
      </div>
    )
  }

  if (isDemo) {
    return (
      <div className="px-5 lg:px-10 py-8 max-w-4xl">
        <h1 className="wide text-3xl font-extrabold">{MAILBOX_TEXT.pageTitle}</h1>
        <p role="alert" className="mt-6 rounded-md border border-danger bg-panel px-4 py-3 text-danger">
          {MAILBOX_TEXT.demoBlocked}
        </p>
      </div>
    )
  }

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    setFormError(null)
    setNotice(null)
    if (passwordMissingOnChange) {
      setFormError(MAILBOX_TEXT.passwordRequiredOnChange)
      return
    }
    if (!editing && !form.password.trim()) {
      setFormError(MAILBOX_TEXT.passwordRequiredOnCreate)
      return
    }
    saveMutation.mutate()
  }

  const handleTest = () => {
    setFormError(null)
    setTestResult(null)
    if (passwordMissingOnChange) {
      setFormError(MAILBOX_TEXT.passwordRequiredOnChange)
      return
    }
    testMutation.mutate()
  }

  const folderOptions = availableFolders
    ? Array.from(new Set([...availableFolders, form.folder.trim() || 'INBOX']))
    : null

  return (
    <div className="px-5 lg:px-10 py-8 max-w-5xl">
      <header className="max-w-2xl">
        <h1 className="wide text-3xl font-extrabold">{MAILBOX_TEXT.pageTitle}</h1>
        <p className="mt-2 text-steel">{MAILBOX_TEXT.pageSubtitle}</p>
      </header>

      {notice && (
        <div
          role="status"
          className="mt-6 flex items-center justify-between gap-4 rounded-md border border-ok bg-panel px-4 py-2.5 text-sm text-ok"
        >
          <span>{notice}</span>
          <button
            type="button"
            className="underline text-steel hover:text-ink cursor-pointer"
            onClick={() => setNotice(null)}
          >
            Kapat
          </button>
        </div>
      )}

      <section className="mt-6" aria-label="Kayıtlı posta kutuları">
        {mailboxes.isPending && <p className="text-steel">{MAILBOX_TEXT.loading}</p>}
        {mailboxes.isError && (
          <p role="alert" className="text-danger">
            {mailboxes.error instanceof ApiError && mailboxes.error.status === 404
              ? MAILBOX_TEXT.demoBlocked
              : mailboxes.error.message}
          </p>
        )}
        {mailboxes.data && mailboxes.data.items.length === 0 && (
          <p className="rounded-md border border-dashed border-rule px-5 py-4 text-steel">
            {MAILBOX_TEXT.emptyList}
          </p>
        )}
        {mailboxes.data && mailboxes.data.items.length > 0 && (
          <ul className="divide-y divide-rule rounded-md border border-rule bg-panel">
            {mailboxes.data.items.map((mb) => {
              const isEnv = mb.source === 'env'
              return (
                <li
                  key={mb.id ?? `env-${mb.username}-${mb.host}-${mb.folder}`}
                  className="flex flex-wrap items-start justify-between gap-4 px-5 py-4"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-ink">{mb.name}</span>
                      <span
                        className={`rounded px-2 py-0.5 text-xs font-medium ${
                          mb.enabled
                            ? 'bg-ok/10 text-ok'
                            : 'bg-steel/15 text-steel'
                        }`}
                      >
                        {mb.enabled ? MAILBOX_TEXT.enabledLabel : MAILBOX_TEXT.disabledLabel}
                      </span>
                      {isEnv && (
                        <span className="rounded border border-rule bg-paper px-2 py-0.5 text-xs text-steel">
                          {MAILBOX_TEXT.envBadge}
                        </span>
                      )}
                    </div>
                    <p className="text-sm text-ink/80 break-all">
                      {mb.username} · <span className="num">{mb.host}:{mb.port}</span> ·{' '}
                      <span className="font-medium">{mb.folder}</span>
                    </p>
                    <p className="text-xs text-steel">
                      {!mb.enabled ? (
                        MAILBOX_TEXT.disabledStatus
                      ) : mb.last_error ? (
                        <span className="text-danger">
                          {MAILBOX_TEXT.lastErrorPrefix} {mb.last_error}
                        </span>
                      ) : mb.last_success_at ? (
                        <span>
                          {MAILBOX_TEXT.lastSuccessPrefix} {fullTime(mb.last_success_at)}
                        </span>
                      ) : (
                        MAILBOX_TEXT.neverChecked
                      )}
                    </p>
                    {isEnv && (
                      <p className="text-xs text-steel">{MAILBOX_TEXT.importEnvHint}</p>
                    )}
                  </div>
                  {isEnv ? (
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        type="button"
                        className="btn btn-quiet text-sm"
                        disabled={importEnvMutation.isPending}
                        onClick={() => importEnvMutation.mutate()}
                      >
                        {importEnvMutation.isPending
                          ? MAILBOX_TEXT.importEnvPending
                          : MAILBOX_TEXT.importEnvButton}
                      </button>
                    </div>
                  ) : (
                    mb.id && (
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          type="button"
                          role="switch"
                          aria-checked={mb.enabled}
                          aria-label={`${mb.name} ${mb.enabled ? MAILBOX_TEXT.enabledLabel : MAILBOX_TEXT.disabledLabel}`}
                          disabled={toggleMutation.isPending && toggleMutation.variables?.id === mb.id}
                          className={`btn btn-quiet text-sm ${mb.enabled ? 'text-ok' : 'text-steel'}`}
                          onClick={() =>
                            mb.id && toggleMutation.mutate({ id: mb.id, enabled: !mb.enabled })
                          }
                        >
                          {mb.enabled ? MAILBOX_TEXT.enabledLabel : MAILBOX_TEXT.disabledLabel}
                        </button>
                        <button
                          type="button"
                          className="btn btn-quiet text-sm"
                          onClick={() => startEdit(mb)}
                        >
                          {MAILBOX_TEXT.editButton}
                        </button>
                        <button
                          type="button"
                          className="btn btn-quiet text-sm text-danger"
                          onClick={() => {
                            deleteMutation.reset()
                            setDeleteTarget(mb)
                          }}
                        >
                          {MAILBOX_TEXT.deleteButton}
                        </button>
                      </div>
                    )
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </section>

      <section className="mt-8 rounded-md border border-rule bg-panel p-6" aria-labelledby="mailbox-form-heading">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="mailbox-form-heading" className="wide text-xl font-bold">
            {editing ? MAILBOX_TEXT.editHeading : MAILBOX_TEXT.addHeading}
          </h2>
          {editing && (
            <button
              type="button"
              className="text-sm underline text-steel hover:text-ink cursor-pointer"
              onClick={resetForm}
            >
              {MAILBOX_TEXT.cancelEdit}
            </button>
          )}
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          {presets.data && presets.data.length > 0 && (
            <div>
              <label htmlFor="mb-preset" className="block text-sm font-medium text-ink">
                {MAILBOX_TEXT.providerLabel}
              </label>
              <select
                id="mb-preset"
                className="field mt-1 w-full max-w-sm"
                value={form.presetKey}
                onChange={(e) => selectPreset(e.target.value)}
              >
                <option value="">Seçiniz…</option>
                {presets.data.map((p) => (
                  <option key={p.key} value={p.key}>
                    {p.label}
                  </option>
                ))}
              </select>
              {selectedPreset && (
                <p className="mt-1.5 text-xs text-steel">
                  {selectedPreset.note}
                  {selectedPreset.help_url && (
                    <>
                      {' · '}
                      <a
                        href={selectedPreset.help_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="underline text-ink"
                      >
                        {MAILBOX_TEXT.helpLinkLabel}
                      </a>
                    </>
                  )}
                </p>
              )}
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="mb-name" className="block text-sm font-medium text-ink">
                {MAILBOX_TEXT.nameLabel}
              </label>
              <input
                id="mb-name"
                type="text"
                required
                className="field mt-1 w-full"
                placeholder={MAILBOX_TEXT.namePlaceholder}
                value={form.name}
                onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
              />
            </div>

            <div>
              <label htmlFor="mb-username" className="block text-sm font-medium text-ink">
                {MAILBOX_TEXT.usernameLabel}
              </label>
              <input
                id="mb-username"
                type="text"
                required
                className="field mt-1 w-full"
                placeholder={MAILBOX_TEXT.usernamePlaceholder}
                value={form.username}
                onChange={(e) => setForm((f) => ({ ...f, username: e.target.value }))}
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-[1fr_7rem]">
            <div>
              <label htmlFor="mb-host" className="block text-sm font-medium text-ink">
                {MAILBOX_TEXT.hostLabel}
              </label>
              <input
                id="mb-host"
                type="text"
                required
                className="field mt-1 w-full"
                placeholder={MAILBOX_TEXT.hostPlaceholder}
                value={form.host}
                onChange={(e) => setForm((f) => ({ ...f, host: e.target.value }))}
              />
            </div>

            <div>
              <label htmlFor="mb-port" className="block text-sm font-medium text-ink">
                {MAILBOX_TEXT.portLabel}
              </label>
              <input
                id="mb-port"
                type="number"
                min={1}
                max={65535}
                required
                className="field mt-1 w-full num"
                value={form.port}
                onChange={(e) => setForm((f) => ({ ...f, port: e.target.value }))}
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="mb-password" className="block text-sm font-medium text-ink">
                {MAILBOX_TEXT.passwordLabel}
              </label>
              <input
                id="mb-password"
                type="password"
                autoComplete="new-password"
                required={!editing || connectionChanged}
                className="field mt-1 w-full"
                value={form.password}
                onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
              />
              {editing && !connectionChanged && (
                <p className="mt-1 text-xs text-steel">{MAILBOX_TEXT.passwordEditHint}</p>
              )}
            </div>

            <div>
              <label htmlFor="mb-folder" className="block text-sm font-medium text-ink">
                {MAILBOX_TEXT.folderLabel}
              </label>
              {folderOptions && !customFolderMode ? (
                <select
                  id="mb-folder"
                  className="field mt-1 w-full"
                  value={form.folder}
                  onChange={(e) => {
                    if (e.target.value === '__custom__') {
                      setCustomFolderMode(true)
                    } else {
                      setForm((f) => ({ ...f, folder: e.target.value }))
                    }
                  }}
                >
                  {folderOptions.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                  <option value="__custom__">{MAILBOX_TEXT.folderCustomOption}</option>
                </select>
              ) : (
                <input
                  id="mb-folder"
                  type="text"
                  className="field mt-1 w-full"
                  value={form.folder}
                  onChange={(e) => setForm((f) => ({ ...f, folder: e.target.value }))}
                />
              )}
            </div>
          </div>

          <label className="flex items-center gap-2 text-sm text-ink cursor-pointer">
            <input
              type="checkbox"
              checked={form.enabled}
              onChange={(e) => setForm((f) => ({ ...f, enabled: e.target.checked }))}
            />
            <span>{MAILBOX_TEXT.enabledFieldLabel}</span>
          </label>

          {passwordMissingOnChange && (
            <p role="alert" className="text-sm text-danger">
              {MAILBOX_TEXT.passwordRequiredOnChange}
            </p>
          )}

          {formError && !passwordMissingOnChange && (
            <p role="alert" className="text-sm text-danger">
              {formError}
            </p>
          )}

          {testResult && (
            <div
              role={testResult.ok ? 'status' : 'alert'}
              className={`rounded-md border px-4 py-2.5 text-sm ${
                testResult.ok
                  ? 'border-ok text-ok bg-paper'
                  : 'border-danger text-danger bg-paper'
              }`}
            >
              {testResult.ok
                ? testResult.message_count !== null
                  ? MAILBOX_TEXT.testConnected(
                      form.folder.trim() || 'INBOX',
                      testResult.message_count,
                    )
                  : MAILBOX_TEXT.testConnectedNoCount
                : testResult.error}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <button
              type="button"
              className="btn btn-quiet"
              disabled={
                testMutation.isPending ||
                passwordMissingOnChange ||
                !form.host.trim() ||
                !form.username.trim()
              }
              onClick={handleTest}
            >
              {testMutation.isPending ? MAILBOX_TEXT.testingButton : MAILBOX_TEXT.testButton}
            </button>
            <button
              type="submit"
              className="btn"
              disabled={saveMutation.isPending || passwordMissingOnChange}
            >
              {saveMutation.isPending ? MAILBOX_TEXT.savingButton : MAILBOX_TEXT.saveButton}
            </button>
          </div>
        </form>
      </section>

      {deleteTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 px-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="mailbox-delete-title"
        >
          <div className="w-full max-w-md rounded-md border border-rule bg-panel p-6 shadow-lg">
            <h2 id="mailbox-delete-title" className="wide text-lg font-bold text-ink">
              {MAILBOX_TEXT.deleteTitle}
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-steel">
              {MAILBOX_TEXT.deleteBody}
            </p>
            <p className="mt-1 text-sm font-medium text-ink">{deleteTarget.name}</p>
            {deleteTarget.in_env && (
              <p
                role="note"
                className="mt-3 rounded-md border border-rule bg-paper px-3 py-2 text-xs text-ink"
              >
                {MAILBOX_TEXT.deleteEnvWarning}
              </p>
            )}

            {deleteMutation.isError && (
              <p role="alert" className="mt-3 text-sm text-danger">
                {deleteMutation.error.message}
              </p>
            )}

            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                className="btn btn-quiet"
                disabled={deleteMutation.isPending}
                onClick={() => setDeleteTarget(null)}
              >
                {MAILBOX_TEXT.deleteCancel}
              </button>
              <button
                type="button"
                className="btn"
                disabled={deleteMutation.isPending}
                onClick={() => deleteTarget.id && deleteMutation.mutate(deleteTarget.id)}
              >
                {deleteMutation.isPending ? MAILBOX_TEXT.deleting : MAILBOX_TEXT.deleteConfirm}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
