import { useState } from 'react'
import {
  ApiError,
  canEditProposal,
  type AgentRun,
  type Counts,
  type OutboundMode,
  type Proposal,
  type User,
} from '../lib/api'
import { fullTime } from '../lib/format'
import {
  agentNoProposalText,
  departmentName,
  describeActor,
  OUTBOUND_TEXT,
  PROPOSAL_EDIT_TEXT,
  proposalStatusLabel,
} from '../lib/text'
import ProposalEditor from './ProposalEditor'
import ProposalPayload from './ProposalPayload'
import { Alert, Badge, Button, ConfirmDialog } from './ui'

const STATUS_TONE: Record<Proposal['status'], 'warning' | 'neutral' | 'success' | 'danger'> = {
  pending: 'warning',
  approved: 'neutral',
  rejected: 'neutral',
  executed: 'success',
  failed: 'danger',
}

interface CardProps {
  proposal: Proposal
  canDecide: boolean
  pending: boolean
  editPending: boolean
  outboundMode: OutboundMode
  outboundTestRecipient: string
  onEdit: (payload: Record<string, unknown>) => Promise<void>
  onApprove: () => void
  onReject: (reason: string) => void
  onRetry: () => void
  onRetryOutbound: (outboundId: string) => void
}

function ProposalCard({
  proposal,
  canDecide,
  pending,
  editPending,
  outboundMode,
  outboundTestRecipient,
  onEdit,
  onApprove,
  onReject,
  onRetry,
  onRetryOutbound,
}: CardProps) {
  const [rejecting, setRejecting] = useState(false)
  const [editing, setEditing] = useState(false)
  const [confirmSend, setConfirmSend] = useState(false)
  const [showSent, setShowSent] = useState(false)
  const [editError, setEditError] = useState<string | null>(null)
  const [conflictNotice, setConflictNotice] = useState<string | null>(null)
  const [showOriginal, setShowOriginal] = useState(false)
  const [reason, setReason] = useState('')
  const decidable = canDecide && proposal.current
  const editable = decidable && proposal.status === 'pending' && canEditProposal(proposal.type)
  const isEdited = Boolean(proposal.edited_at || proposal.original_payload)
  const isReplyDraft = proposal.type === 'reply_draft'
  const needsSendConfirm = isReplyDraft && outboundMode !== 'off'
  const draftTo = typeof proposal.payload.to === 'string' ? proposal.payload.to : ''

  const handleSave = async (nextPayload: Record<string, unknown>) => {
    setEditError(null)
    setConflictNotice(null)
    try {
      await onEdit(nextPayload)
      setEditing(false)
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setEditing(false)
        setConflictNotice(err.message)
      } else {
        setEditError(err instanceof Error ? err.message : 'Kaydedilemedi.')
      }
    }
  }

  return (
    <li className="rounded-md border border-border bg-surface p-3.5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-[11px] font-medium text-text-subtle">{proposal.type_label}</p>
          <p className="text-[13px] font-semibold text-text leading-snug">
            {proposal.summary || proposal.type_label}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {isEdited && <Badge tone="accent">{PROPOSAL_EDIT_TEXT.editedBadge}</Badge>}
          <Badge tone={STATUS_TONE[proposal.status]}>{proposalStatusLabel[proposal.status]}</Badge>
        </div>
      </div>
      {!proposal.current && (
        <p className="mt-2 text-[12px] text-text-subtle">
          Yönlendirme düzeltildiği için bu öneri artık geçerli değil.
        </p>
      )}
      {conflictNotice && (
        <Alert tone="danger" className="mt-2.5">
          {conflictNotice}
        </Alert>
      )}

      {editing ? (
        <ProposalEditor
          type={proposal.type}
          payload={proposal.payload}
          pending={editPending}
          error={editError}
          onSave={handleSave}
          onCancel={() => {
            setEditing(false)
            setEditError(null)
          }}
        />
      ) : (
        <ProposalPayload data={proposal.payload} />
      )}

      {!editing && proposal.edited_by && (
        <p className="mt-2.5 text-[12px] text-text-subtle">
          {PROPOSAL_EDIT_TEXT.editedByPrefix}: {describeActor(proposal.edited_by)}
          {proposal.edited_at && `, ${fullTime(proposal.edited_at)}`}
        </p>
      )}

      {!editing && proposal.original_payload && (
        <div className="mt-2">
          <button
            type="button"
            className="text-[12px] font-medium text-accent hover:underline cursor-pointer"
            onClick={() => setShowOriginal((v) => !v)}
          >
            {showOriginal ? PROPOSAL_EDIT_TEXT.hideOriginal : PROPOSAL_EDIT_TEXT.showOriginal}
          </button>
          {showOriginal && (
            <div className="mt-2 rounded border border-border bg-surface-subtle/50 p-3">
              <p className="text-[11px] font-medium uppercase tracking-wide text-text-subtle">
                Ajanın ilk hâli
              </p>
              <ProposalPayload data={proposal.original_payload} />
            </div>
          )}
        </div>
      )}

      {proposal.decided_by && proposal.status !== 'pending' && (
        <p className="mt-3 text-[12px] text-text-subtle">
          {proposal.status === 'rejected' ? 'Reddeden' : 'Onaylayan'}:{' '}
          {describeActor(proposal.decided_by)}
          {proposal.decided_at && `, ${fullTime(proposal.decided_at)}`}
        </p>
      )}
      {proposal.reason && <p className="mt-1 text-[13px] text-text-muted">“{proposal.reason}”</p>}
      {proposal.status === 'failed' && proposal.error && (
        <Alert tone="danger" className="mt-2">
          Hata ({proposal.attempts}. deneme): {proposal.error}
        </Alert>
      )}

      {isReplyDraft && proposal.status === 'pending' && (
        <p
          className={`mt-2.5 rounded border px-2.5 py-1.5 text-[12px] ${
            outboundMode === 'live'
              ? 'border-accent/30 bg-accent-soft text-accent'
              : outboundMode === 'test'
                ? 'border-warning/30 bg-warning-soft text-warning'
                : 'border-border bg-surface-subtle text-text-muted'
          }`}
        >
          {outboundMode === 'test'
            ? OUTBOUND_TEXT.modeTestBanner(outboundTestRecipient)
            : outboundMode === 'live'
              ? OUTBOUND_TEXT.modeLiveBanner
              : OUTBOUND_TEXT.modeOffBanner}
        </p>
      )}

      {proposal.outbound && (
        <div className="mt-3 rounded border border-border bg-surface-subtle/60 p-2.5 text-[12px] space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-medium text-text">
              E-posta gönderimi:{' '}
              <span
                className={
                  proposal.outbound.status === 'sent'
                    ? 'text-success'
                    : proposal.outbound.status === 'failed'
                      ? 'text-danger'
                      : 'text-text-muted'
                }
              >
                {OUTBOUND_TEXT.statusLabel[proposal.outbound.status]}
              </span>
              {proposal.outbound.sent_at && ` · ${fullTime(proposal.outbound.sent_at)}`}
            </span>
            {proposal.outbound.mode === 'test' && <Badge tone="warning">Test kipi</Badge>}
          </div>
          <p className="text-text-subtle">
            Alıcı: <span className="text-text">{proposal.outbound.actual_recipients.join(', ')}</span>
          </p>
          {proposal.outbound.last_error && (
            <p className="text-danger">Hata: {proposal.outbound.last_error}</p>
          )}
          <div className="flex flex-wrap items-center gap-2 pt-0.5">
            <button
              type="button"
              className="text-[12px] font-medium text-accent hover:underline cursor-pointer"
              onClick={() => setShowSent((v) => !v)}
            >
              {showSent ? OUTBOUND_TEXT.hideSentEmail : OUTBOUND_TEXT.showSentEmail}
            </button>
            {decidable && proposal.outbound.status === 'failed' && (
              <Button
                variant="secondary"
                size="sm"
                disabled={pending}
                onClick={() => onRetryOutbound(proposal.outbound!.id)}
              >
                {OUTBOUND_TEXT.retryButton}
              </Button>
            )}
          </div>
          {showSent && (
            <div className="mt-2 rounded border border-border bg-surface p-2.5 space-y-1">
              <p className="text-text-subtle">
                Konu: <span className="text-text font-medium">{proposal.outbound.subject}</span>
              </p>
              <p className="whitespace-pre-line text-text">{proposal.outbound.body}</p>
            </div>
          )}
        </div>
      )}

      {isReplyDraft && proposal.status === 'executed' && !proposal.outbound && (
        <p className="mt-2.5 text-[12px] text-text-subtle">{OUTBOUND_TEXT.savedNotSent}</p>
      )}

      {decidable && proposal.status === 'pending' && !rejecting && !editing && (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button
            size="sm"
            disabled={pending || editPending}
            onClick={() => (needsSendConfirm ? setConfirmSend(true) : onApprove())}
          >
            Onayla ve uygula
          </Button>
          {editable && (
            <Button
              variant="secondary"
              size="sm"
              disabled={pending || editPending}
              onClick={() => {
                setEditError(null)
                setConflictNotice(null)
                setEditing(true)
              }}
            >
              {PROPOSAL_EDIT_TEXT.editButton}
            </Button>
          )}
          <Button
            variant="secondary"
            size="sm"
            disabled={pending || editPending}
            onClick={() => setRejecting(true)}
          >
            Reddet
          </Button>
        </div>
      )}
      {decidable && proposal.status === 'pending' && rejecting && (
        <form
          className="mt-3 space-y-2"
          onSubmit={(e) => {
            e.preventDefault()
            onReject(reason)
          }}
        >
          <label className="block">
            <span className="text-[12px] font-medium text-text">Ret gerekçesi</span>
            <input
              className="field mt-1"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              autoFocus
              required
            />
          </label>
          <div className="flex gap-2">
            <Button type="submit" variant="danger-solid" size="sm" disabled={pending || !reason.trim()}>
              Reddet
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setRejecting(false)}>
              Vazgeç
            </Button>
          </div>
        </form>
      )}
      {decidable && proposal.status === 'failed' && (
        <Button variant="secondary" size="sm" className="mt-3" disabled={pending} onClick={onRetry}>
          Yeniden dene
        </Button>
      )}
      <ConfirmDialog
        open={confirmSend}
        title={OUTBOUND_TEXT.confirmTitle}
        description={
          outboundMode === 'test'
            ? OUTBOUND_TEXT.confirmTestBody(draftTo, outboundTestRecipient)
            : OUTBOUND_TEXT.confirmLiveBody(draftTo)
        }
        confirmLabel={OUTBOUND_TEXT.confirmOk}
        cancelLabel={OUTBOUND_TEXT.confirmCancel}
        pending={pending}
        onCancel={() => setConfirmSend(false)}
        onConfirm={() => {
          setConfirmSend(false)
          onApprove()
        }}
      />
    </li>
  )
}

interface Props {
  proposals: Proposal[]
  runs: AgentRun[]
  counts: Counts | undefined
  user: User
  pending: boolean
  editPending?: boolean
  error: string | null
  onEdit?: (id: string, payload: Record<string, unknown>, expectedVersion?: number) => Promise<void>
  onApprove: (id: string, expectedVersion?: number) => void
  onReject: (id: string, reason: string) => void
  onRetry: (id: string) => void
  onRetryOutbound?: (outboundId: string) => void
}

/** Departman ajanlarının önerileri: insan onaylar ya da gerekçeyle reddeder (ADR-014). */
export default function Proposals({
  proposals,
  runs,
  counts,
  user,
  pending,
  editPending = false,
  error,
  onEdit,
  onApprove,
  onReject,
  onRetry,
  onRetryOutbound,
}: Props) {
  const failedRuns = runs.filter((r) => r.status === 'failed')
  const succeededRuns = runs.filter((r) => r.status === 'succeeded')
  if (proposals.length === 0 && failedRuns.length === 0 && succeededRuns.length === 0) return null
  const departments = [
    ...new Set([...runs.map((r) => r.department), ...proposals.map((p) => p.department)]),
  ]

  return (
    <section className="rounded-md border border-border bg-surface">
      <div className="border-b border-border px-4 py-3">
        <h2 className="text-[14px] font-semibold text-text">Ajan önerileri</h2>
      </div>
      <div className="p-4 space-y-4">
        {departments.map((department) => {
          const own = proposals.filter((p) => p.department === department)
          const failed = failedRuns.find((r) => r.department === department)
          const succeeded = succeededRuns.find((r) => r.department === department)
          const note = succeeded?.note?.trim() ?? null
          const canDecide = user.role === 'admin' || user.departments.includes(department)
          return (
            <div key={department}>
              <p className="text-[12px] font-medium text-text-subtle">
                {departmentName(counts, department)}
              </p>
              {failed && (
                <Alert tone="danger" className="mt-2">
                  Ajan bu e-postayı işleyemedi ({failed.attempts}. deneme): {failed.error}
                </Alert>
              )}
              {!failed && own.length === 0 && succeeded && (
                <p className="mt-1.5 text-[13px] text-text-muted">{agentNoProposalText(note)}</p>
              )}
              {own.length > 0 && note && (
                <p className="mt-1 text-[12px] text-text-subtle">{note}</p>
              )}
              {own.length > 0 && (
                <ul className="mt-2 space-y-2.5">
                  {own.map((p) => (
                    <ProposalCard
                      key={p.id}
                      proposal={p}
                      canDecide={canDecide}
                      pending={pending}
                      editPending={editPending}
                      outboundMode={user.outbound_mode ?? 'off'}
                      outboundTestRecipient={user.outbound_test_recipient ?? ''}
                      onEdit={(payload) =>
                        onEdit ? onEdit(p.id, payload, p.version) : Promise.resolve()
                      }
                      onApprove={() => onApprove(p.id, p.version)}
                      onReject={(reason) => onReject(p.id, reason)}
                      onRetry={() => onRetry(p.id)}
                      onRetryOutbound={(outboundId) => onRetryOutbound?.(outboundId)}
                    />
                  ))}
                </ul>
              )}
            </div>
          )
        })}
        {error && <Alert tone="danger">{error}</Alert>}
        {proposals.length > 0 && (
          <p className="text-[12px] text-text-subtle">
            Onaylanan öneri bir kez uygulanır; reddedilen öneri uygulanmaz.
          </p>
        )}
      </div>
    </section>
  )
}
