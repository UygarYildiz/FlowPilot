import { type ComponentPropsWithRef, type ReactNode, useEffect, useRef } from 'react'

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'danger-solid'
type ButtonSize = 'md' | 'sm'

const BUTTON_VARIANT: Record<ButtonVariant, string> = {
  primary: 'btn',
  secondary: 'btn btn-secondary',
  ghost: 'btn btn-ghost',
  danger: 'btn btn-danger',
  'danger-solid': 'btn btn-danger-solid',
}

export function Button({
  variant = 'primary',
  size = 'md',
  className = '',
  type = 'button',
  ...props
}: ComponentPropsWithRef<'button'> & {
  variant?: ButtonVariant
  size?: ButtonSize
}) {
  const sizeClass = size === 'sm' ? 'btn-sm' : ''
  return (
    <button
      type={type}
      className={`${BUTTON_VARIANT[variant]} ${sizeClass} ${className}`.trim()}
      {...props}
    />
  )
}

type BadgeTone = 'neutral' | 'accent' | 'success' | 'warning' | 'danger'

const BADGE_TONE: Record<BadgeTone, string> = {
  neutral: 'border-border bg-surface-subtle text-text-muted',
  accent: 'border-accent/25 bg-accent-soft text-accent',
  success: 'border-success/25 bg-success-soft text-success',
  warning: 'border-warning/30 bg-warning-soft text-warning',
  danger: 'border-danger/30 bg-danger-soft text-danger',
}

export function Badge({
  tone = 'neutral',
  className = '',
  children,
}: {
  tone?: BadgeTone
  className?: string
  children: ReactNode
}) {
  return <span className={`badge ${BADGE_TONE[tone]} ${className}`.trim()}>{children}</span>
}

type AlertTone = 'info' | 'success' | 'warning' | 'danger'

const ALERT_TONE: Record<AlertTone, string> = {
  info: 'border-border border-l-accent bg-accent-soft text-text',
  success: 'border-success/25 border-l-success bg-success-soft text-success',
  warning: 'border-warning/30 border-l-warning bg-warning-soft text-warning',
  danger: 'border-danger/30 border-l-danger bg-danger-soft text-danger',
}

export function Alert({
  tone = 'info',
  role,
  onClose,
  className = '',
  children,
}: {
  tone?: AlertTone
  role?: 'alert' | 'status'
  onClose?: () => void
  className?: string
  children: ReactNode
}) {
  const computedRole = role ?? (tone === 'danger' ? 'alert' : 'status')
  return (
    <div
      role={computedRole}
      className={`flex items-start justify-between gap-3 rounded-md border border-l-[3px] px-3.5 py-2.5 text-[13px] ${ALERT_TONE[tone]} ${className}`.trim()}
    >
      <div className="min-w-0 flex-1">{children}</div>
      {onClose && (
        <button
          type="button"
          className="shrink-0 text-xs font-medium underline opacity-80 hover:opacity-100 cursor-pointer"
          onClick={onClose}
        >
          Kapat
        </button>
      )}
    </div>
  )
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: ReactNode
  subtitle?: string
  actions?: ReactNode
}) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-4">
      <div className="min-w-0">
        <h1 className="text-[18px] font-semibold tracking-[-0.01em] text-text">{title}</h1>
        {subtitle && <p className="mt-1 text-[13px] text-text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
    </header>
  )
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="rounded-md border border-border bg-surface px-6 py-10 text-center">
      <p className="text-[14px] font-medium text-text">{title}</p>
      {description && <p className="mt-1 text-[13px] text-text-muted">{description}</p>}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  )
}

export function ConfirmDialog({
  open,
  title,
  description,
  warning,
  error,
  confirmLabel,
  cancelLabel = 'Vazgeç',
  confirmVariant = 'danger-solid',
  pending = false,
  onConfirm,
  onCancel,
}: {
  open: boolean
  title: string
  description: ReactNode
  warning?: string | null
  error?: string | null
  confirmLabel: string
  cancelLabel?: string
  confirmVariant?: ButtonVariant
  pending?: boolean
  onConfirm: () => void
  onCancel: () => void
}) {
  const cancelRef = useRef<HTMLButtonElement | null>(null)

  useEffect(() => {
    if (!open) return
    cancelRef.current?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !pending) onCancel()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, pending, onCancel])

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-text/40 p-4"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && !pending) onCancel()
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-dialog-title"
        className="w-full max-w-md rounded-md border border-border bg-surface p-5 shadow-sm"
      >
        <h2 id="confirm-dialog-title" className="text-[15px] font-semibold text-text">
          {title}
        </h2>
        <div className="mt-2 text-[13px] text-text-muted">{description}</div>
        {warning && (
          <Alert tone="warning" className="mt-3">
            {warning}
          </Alert>
        )}
        {error && (
          <Alert tone="danger" role="alert" className="mt-3">
            {error}
          </Alert>
        )}
        <div className="mt-5 flex justify-end gap-2">
          <Button ref={cancelRef} variant="secondary" disabled={pending} onClick={onCancel}>
            {cancelLabel}
          </Button>
          <Button variant={confirmVariant} disabled={pending} onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  )
}
