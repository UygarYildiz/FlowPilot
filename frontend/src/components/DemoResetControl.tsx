import { useMutation } from '@tanstack/react-query'
import { RotateCcw } from 'lucide-react'
import { useState } from 'react'
import { api, type DemoResetResult } from '../lib/api'
import {
  DEMO_RESET_BUTTON,
  DEMO_RESET_CONFIRM_BODY,
  DEMO_RESET_CONFIRM_CANCEL,
  DEMO_RESET_CONFIRM_OK,
  DEMO_RESET_CONFIRM_TITLE,
  DEMO_RESET_PENDING,
} from '../lib/text'
import { ConfirmDialog } from './ui'

interface Props {
  onSuccess: (result: DemoResetResult) => void
}

/** Yönetici için demo verisini ilk hâline döndürme düğmesi ve onay penceresi. */
export default function DemoResetControl({ onSuccess }: Props) {
  const [open, setOpen] = useState(false)
  const reset = useMutation({
    mutationFn: api.resetDemo,
    onSuccess: (result) => {
      setOpen(false)
      onSuccess(result)
    },
  })

  const openDialog = () => {
    reset.reset()
    setOpen(true)
  }

  return (
    <>
      <button
        type="button"
        className="mt-2.5 inline-flex items-center gap-1.5 text-[12px] font-medium text-text-muted hover:text-text cursor-pointer"
        onClick={openDialog}
      >
        <RotateCcw className="size-3.5" strokeWidth={1.75} aria-hidden />
        {DEMO_RESET_BUTTON}
      </button>

      <ConfirmDialog
        open={open}
        title={DEMO_RESET_CONFIRM_TITLE}
        description={DEMO_RESET_CONFIRM_BODY}
        error={reset.isError ? reset.error.message : null}
        confirmLabel={reset.isPending ? DEMO_RESET_PENDING : DEMO_RESET_CONFIRM_OK}
        cancelLabel={DEMO_RESET_CONFIRM_CANCEL}
        confirmVariant="danger-solid"
        pending={reset.isPending}
        onCancel={() => setOpen(false)}
        onConfirm={() => reset.mutate()}
      />
    </>
  )
}
