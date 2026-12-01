import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Pencil, Trash2 } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Alert, Badge, Button, ConfirmDialog, EmptyState, PageHeader } from '../components/ui'
import {
  api,
  ApiError,
  type Mailbox,
  type MailboxPreset,
  type MailboxSmtpTestResult,
  type MailboxTestResult,
} from '../lib/api'
import { fullTime } from '../lib/format'
import { keys, useMe } from '../lib/hooks'
import { MAILBOX_TEXT, OUTBOUND_TEXT } from '../lib/text'

interface FormState {
  presetKey: string
  name: string
  host: string
  port: string
  username: string
  password: string
  folder: string
  smtpHost: string
  smtpPort: string
  smtpSecurity: 'ssl' | 'starttls'
  fromAddress: string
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
  smtpHost: '',
  smtpPort: '465',
  smtpSecurity: 'ssl',
  fromAddress: '',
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
  const [smtpTestResult, setSmtpTestResult] = useState<MailboxSmtpTestResult | null>(null)
  const [availableFolders, setAvailableFolders] = useState<string[] | null>(null)
  const [customFolderMode, setCustomFolderMode] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<Mailbox | null>(null)
  const outboundMode = me.data?.outbound_mode ?? 'off'
  const outboundTestRecipient = me.data?.outbound_test_recipient ?? ''

  const resetForm = () => {
    setEditing(null)
    setForm(INITIAL_FORM)
    setFormError(null)
    setTestResult(null)
    setSmtpTestResult(null)
    setAvailableFolders(null)
    setCustomFolderMode(false)
  }

  const smtpChanged =
    editing !== null &&
    ((form.smtpHost.trim().toLowerCase() !== '' &&
      form.smtpHost.trim().toLowerCase() !== (editing.smtp_host ?? '')) ||
      (form.smtpHost.trim() !== '' &&
        editing.smtp_port != null &&
        (Number(form.smtpPort) || 465) !== editing.smtp_port))

  const connectionChanged =
    editing !== null &&
    (form.host.trim().toLowerCase() !== editing.host ||
      (Number(form.port) || 993) !== editing.port ||
      form.username.trim() !== editing.username ||
      smtpChanged)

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
      smtpHost: preset ? (preset.smtp_host ?? '') : prev.smtpHost,
      smtpPort: preset ? String(preset.smtp_port ?? 465) : prev.smtpPort,
      smtpSecurity: preset?.smtp_security ?? 'ssl',
    }))
    setTestResult(null)
    setSmtpTestResult(null)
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
      smtpHost: mb.smtp_host ?? '',
      smtpPort: String(mb.smtp_port ?? (mb.smtp_security === 'starttls' ? 587 : 465)),
      smtpSecurity: mb.smtp_security === 'starttls' ? 'starttls' : 'ssl',
      fromAddress: mb.from_address ?? '',
      enabled: mb.enabled,
    })
    setFormError(null)
    setNotice(null)
    setTestResult(null)
    setSmtpTestResult(null)
    setAvailableFolders(null)
    setCustomFolderMode(false)
  }

  const saveMutation = useMutation({
    mutationFn: async () => {
      const port = Number(form.port) || 993
      const folder = form.folder.trim() || 'INBOX'
      const smtpHost = form.smtpHost.trim() || null
      const smtpPort = smtpHost ? Number(form.smtpPort) || (form.smtpSecurity === 'ssl' ? 465 : 587) : null
      const fromAddress = form.fromAddress.trim() || null
      if (editing && editing.id) {
        return api.updateMailbox(editing.id, {
          name: form.name.trim(),
          host: form.host.trim(),
          port,
          username: form.username.trim(),
          ...(form.password.trim() ? { password: form.password } : {}),
          folder,
          smtp_host: smtpHost,
          smtp_port: smtpPort,
          smtp_security: form.smtpSecurity,
          from_address: fromAddress,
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
        smtp_host: smtpHost,
        smtp_port: smtpPort,
        smtp_security: form.smtpSecurity,
        from_address: fromAddress,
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

  const testSmtpMutation = useMutation({
    mutationFn: () =>
      api.testMailboxSmtp({
        id: editing?.id ?? undefined,
        smtp_host: form.smtpHost.trim(),
        smtp_port: Number(form.smtpPort) || (form.smtpSecurity === 'ssl' ? 465 : 587),
        smtp_security: form.smtpSecurity,
        username: form.username.trim(),
        password: form.password,
        from_address: form.fromAddress.trim() || null,
      }),
    onSuccess: (res) => {
      setSmtpTestResult(res)
    },
    onError: (err) => {
      setSmtpTestResult({
        ok: false,
        recipient: null,
        error: err instanceof Error ? err.message : 'SMTP gönderimi sınanamadı.',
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

  if (!isAdmin) {
    return (
      <div className="px-4 sm:px-6 lg:px-8 py-6 max-w-4xl space-y-4">
        <PageHeader title={MAILBOX_TEXT.pageTitle} />
        <Alert tone="danger">{MAILBOX_TEXT.forbidden}</Alert>
      </div>
    )
  }

  if (isDemo) {
    return (
      <div className="px-4 sm:px-6 lg:px-8 py-6 max-w-4xl space-y-4">
        <PageHeader title={MAILBOX_TEXT.pageTitle} />
        <Alert tone="danger">{MAILBOX_TEXT.demoBlocked}</Alert>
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
    <div className="px-4 sm:px-6 lg:px-8 py-6 max-w-5xl space-y-6">
      <PageHeader title={MAILBOX_TEXT.pageTitle} subtitle={MAILBOX_TEXT.pageSubtitle} />

      <Alert tone={outboundMode === 'live' ? 'info' : outboundMode === 'test' ? 'info' : 'info'}>
        {outboundMode === 'test'
          ? OUTBOUND_TEXT.modeTestBanner(outboundTestRecipient)
          : outboundMode === 'live'
            ? OUTBOUND_TEXT.modeLiveBanner
            : OUTBOUND_TEXT.modeOffBanner}
      </Alert>

      {notice && (
        <Alert tone="success" onClose={() => setNotice(null)}>
          {notice}
        </Alert>
      )}

      <section aria-label="Kayıtlı posta kutuları">
        {mailboxes.isPending && <p className="text-[13px] text-text-muted">{MAILBOX_TEXT.loading}</p>}
        {mailboxes.isError && (
          <Alert tone="danger">
            {mailboxes.error instanceof ApiError && mailboxes.error.status === 404
              ? MAILBOX_TEXT.demoBlocked
              : mailboxes.error.message}
          </Alert>
        )}
        {mailboxes.data && mailboxes.data.items.length === 0 && (
          <EmptyState title={MAILBOX_TEXT.emptyList} />
        )}
        {mailboxes.data && mailboxes.data.items.length > 0 && (
          <ul className="divide-y divide-border rounded-md border border-border bg-surface">
            {mailboxes.data.items.map((mb) => {
              const isEnv = mb.source === 'env'
              return (
                <li
                  key={mb.id ?? `env-${mb.username}-${mb.host}-${mb.folder}`}
                  className="flex flex-wrap items-start justify-between gap-4 px-4 py-3.5"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[14px] font-semibold text-text">{mb.name}</span>
                      <Badge tone={mb.enabled ? 'success' : 'neutral'}>
                        {mb.enabled ? MAILBOX_TEXT.enabledLabel : MAILBOX_TEXT.disabledLabel}
                      </Badge>
                      {isEnv && <Badge>{MAILBOX_TEXT.envBadge}</Badge>}
                    </div>
                    <p className="text-[13px] text-text-muted break-all">
                      {mb.username} ·{' '}
                      <span className="font-mono text-[12px] num">
                        {mb.host}:{mb.port}
                      </span>{' '}
                      · <span className="font-medium text-text">{mb.folder}</span>
                    </p>
                    <p className="text-[12px] text-text-subtle">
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
                      <p className="text-[12px] text-text-subtle">{MAILBOX_TEXT.importEnvHint}</p>
                    )}
                  </div>
                  {isEnv ? (
                    <div className="flex items-center gap-1.5 shrink-0">
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={importEnvMutation.isPending}
                        onClick={() => importEnvMutation.mutate()}
                      >
                        {importEnvMutation.isPending
                          ? MAILBOX_TEXT.importEnvPending
                          : MAILBOX_TEXT.importEnvButton}
                      </Button>
                    </div>
                  ) : (
                    mb.id && (
                      <div className="flex items-center gap-1.5 shrink-0">
                        <Button
                          variant="secondary"
                          size="sm"
                          role="switch"
                          aria-checked={mb.enabled}
                          aria-label={`${mb.name} ${mb.enabled ? MAILBOX_TEXT.enabledLabel : MAILBOX_TEXT.disabledLabel}`}
                          disabled={
                            toggleMutation.isPending && toggleMutation.variables?.id === mb.id
                          }
                          onClick={() =>
                            mb.id && toggleMutation.mutate({ id: mb.id, enabled: !mb.enabled })
                          }
                        >
                          {mb.enabled ? MAILBOX_TEXT.enabledLabel : MAILBOX_TEXT.disabledLabel}
                        </Button>
                        <Button variant="secondary" size="sm" onClick={() => startEdit(mb)}>
                          <Pencil className="size-3.5" strokeWidth={1.75} aria-hidden />
                          {MAILBOX_TEXT.editButton}
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => {
                            deleteMutation.reset()
                            setDeleteTarget(mb)
                          }}
                        >
                          <Trash2 className="size-3.5" strokeWidth={1.75} aria-hidden />
                          {MAILBOX_TEXT.deleteButton}
                        </Button>
                      </div>
                    )
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </section>

      <section
        className="rounded-md border border-border bg-surface p-5"
        aria-labelledby="mailbox-form-heading"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="mailbox-form-heading" className="text-[14px] font-semibold text-text">
            {editing ? MAILBOX_TEXT.editHeading : MAILBOX_TEXT.addHeading}
          </h2>
          {editing && (
            <Button variant="ghost" size="sm" onClick={resetForm}>
              {MAILBOX_TEXT.cancelEdit}
            </Button>
          )}
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3.5">
          {presets.data && presets.data.length > 0 && (
            <div>
              <label htmlFor="mb-preset" className="block text-[12px] font-medium text-text">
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
                <p className="mt-1 text-[12px] text-text-subtle">
                  {selectedPreset.note}
                  {selectedPreset.help_url && (
                    <>
                      {' · '}
                      <a
                        href={selectedPreset.help_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-accent hover:underline"
                      >
                        {MAILBOX_TEXT.helpLinkLabel}
                      </a>
                    </>
                  )}
                </p>
              )}
            </div>
          )}

          <div className="grid gap-3.5 sm:grid-cols-2">
            <div>
              <label htmlFor="mb-name" className="block text-[12px] font-medium text-text">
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
              <label htmlFor="mb-username" className="block text-[12px] font-medium text-text">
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

          <div className="grid gap-3.5 sm:grid-cols-[1fr_7rem]">
            <div>
              <label htmlFor="mb-host" className="block text-[12px] font-medium text-text">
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
              <label htmlFor="mb-port" className="block text-[12px] font-medium text-text">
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

          <div className="grid gap-3.5 sm:grid-cols-2">
            <div>
              <label htmlFor="mb-password" className="block text-[12px] font-medium text-text">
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
                <p className="mt-1 text-[11px] text-text-subtle">{MAILBOX_TEXT.passwordEditHint}</p>
              )}
            </div>

            <div>
              <label htmlFor="mb-folder" className="block text-[12px] font-medium text-text">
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

          <div className="pt-2 border-t border-border space-y-3">
            <p className="text-[12px] font-semibold text-text">{MAILBOX_TEXT.smtpSectionHeading}</p>
            <div className="grid gap-3.5 sm:grid-cols-[1fr_6.5rem_8rem]">
              <div>
                <label htmlFor="mb-smtp-host" className="block text-[12px] font-medium text-text">
                  {MAILBOX_TEXT.smtpHostLabel}
                </label>
                <input
                  id="mb-smtp-host"
                  type="text"
                  className="field mt-1 w-full"
                  placeholder={MAILBOX_TEXT.smtpHostPlaceholder}
                  value={form.smtpHost}
                  onChange={(e) => setForm((f) => ({ ...f, smtpHost: e.target.value }))}
                />
              </div>
              <div>
                <label htmlFor="mb-smtp-port" className="block text-[12px] font-medium text-text">
                  {MAILBOX_TEXT.smtpPortLabel}
                </label>
                <input
                  id="mb-smtp-port"
                  type="number"
                  min={1}
                  max={65535}
                  className="field mt-1 w-full num"
                  value={form.smtpPort}
                  onChange={(e) => setForm((f) => ({ ...f, smtpPort: e.target.value }))}
                />
              </div>
              <div>
                <label htmlFor="mb-smtp-sec" className="block text-[12px] font-medium text-text">
                  {MAILBOX_TEXT.smtpSecurityLabel}
                </label>
                <select
                  id="mb-smtp-sec"
                  className="field mt-1 w-full"
                  value={form.smtpSecurity}
                  onChange={(e) =>
                    setForm((f) => ({
                      ...f,
                      smtpSecurity: e.target.value === 'starttls' ? 'starttls' : 'ssl',
                      smtpPort: e.target.value === 'starttls' ? '587' : '465',
                    }))
                  }
                >
                  <option value="ssl">SSL</option>
                  <option value="starttls">STARTTLS</option>
                </select>
              </div>
            </div>
            <div>
              <label htmlFor="mb-from-addr" className="block text-[12px] font-medium text-text">
                {MAILBOX_TEXT.fromAddressLabel}
              </label>
              <input
                id="mb-from-addr"
                type="email"
                className="field mt-1 w-full"
                placeholder={MAILBOX_TEXT.fromAddressPlaceholder}
                value={form.fromAddress}
                onChange={(e) => setForm((f) => ({ ...f, fromAddress: e.target.value }))}
              />
            </div>
          </div>

          <label className="flex items-center gap-2 text-[13px] text-text cursor-pointer">
            <input
              type="checkbox"
              checked={form.enabled}
              onChange={(e) => setForm((f) => ({ ...f, enabled: e.target.checked }))}
            />
            <span>{MAILBOX_TEXT.enabledFieldLabel}</span>
          </label>

          {passwordMissingOnChange && (
            <Alert tone="danger">{MAILBOX_TEXT.passwordRequiredOnChange}</Alert>
          )}
          {formError && !passwordMissingOnChange && <Alert tone="danger">{formError}</Alert>}

          {testResult && (
            <Alert tone={testResult.ok ? 'success' : 'danger'}>
              {testResult.ok
                ? testResult.message_count !== null
                  ? MAILBOX_TEXT.testConnected(
                      form.folder.trim() || 'INBOX',
                      testResult.message_count,
                    )
                  : MAILBOX_TEXT.testConnectedNoCount
                : testResult.error}
            </Alert>
          )}

          {smtpTestResult && (
            <Alert tone={smtpTestResult.ok ? 'success' : 'danger'}>
              {smtpTestResult.ok && smtpTestResult.recipient
                ? MAILBOX_TEXT.smtpTestSent(smtpTestResult.recipient)
                : smtpTestResult.error}
            </Alert>
          )}

          <div className="flex flex-wrap items-center gap-2.5 pt-1">
            <Button
              variant="secondary"
              disabled={
                testMutation.isPending ||
                passwordMissingOnChange ||
                !form.host.trim() ||
                !form.username.trim()
              }
              onClick={handleTest}
            >
              {testMutation.isPending ? MAILBOX_TEXT.testingButton : MAILBOX_TEXT.testButton}
            </Button>
            <Button
              variant="secondary"
              disabled={
                outboundMode === 'off' ||
                testSmtpMutation.isPending ||
                passwordMissingOnChange ||
                !form.smtpHost.trim() ||
                !form.username.trim()
              }
              title={outboundMode === 'off' ? MAILBOX_TEXT.testSmtpDisabledHint : undefined}
              onClick={() => {
                setFormError(null)
                setSmtpTestResult(null)
                testSmtpMutation.mutate()
              }}
            >
              {testSmtpMutation.isPending
                ? MAILBOX_TEXT.testingSmtpButton
                : MAILBOX_TEXT.testSmtpButton}
            </Button>
            <Button type="submit" disabled={saveMutation.isPending || passwordMissingOnChange}>
              {saveMutation.isPending ? MAILBOX_TEXT.savingButton : MAILBOX_TEXT.saveButton}
            </Button>
          </div>
        </form>
      </section>

      <ConfirmDialog
        open={deleteTarget !== null}
        title={MAILBOX_TEXT.deleteTitle}
        description={
          <>
            <p>{MAILBOX_TEXT.deleteBody}</p>
            {deleteTarget && (
              <p className="mt-1 font-medium text-text">{deleteTarget.name}</p>
            )}
          </>
        }
        warning={deleteTarget?.in_env ? MAILBOX_TEXT.deleteEnvWarning : null}
        error={deleteMutation.isError ? deleteMutation.error.message : null}
        confirmLabel={deleteMutation.isPending ? MAILBOX_TEXT.deleting : MAILBOX_TEXT.deleteConfirm}
        cancelLabel={MAILBOX_TEXT.deleteCancel}
        confirmVariant="danger-solid"
        pending={deleteMutation.isPending}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => {
          if (deleteTarget?.id) deleteMutation.mutate(deleteTarget.id)
        }}
      />
    </div>
  )
}
