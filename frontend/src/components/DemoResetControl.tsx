import { useMutation } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api, type DemoResetResult } from '../lib/api'
import {
  DEMO_RESET_BUTTON,
  DEMO_RESET_CONFIRM_BODY,
  DEMO_RESET_CONFIRM_CANCEL,
  DEMO_RESET_CONFIRM_OK,
  DEMO_RESET_CONFIRM_TITLE,
  DEMO_RESET_PENDING,
} from '../lib/text'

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

  useEffect(() => {
    if (!open) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !reset.isPending) setOpen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, reset.isPending])

  const openDialog = () => {
    reset.reset()
    setOpen(true)
  }

  return (
    <>
      <button
        type="button"
        className="mt-3 block text-left underline text-steel hover:text-ink cursor-pointer"
        onClick={openDialog}
      >
        {DEMO_RESET_BUTTON}
      </button>

      {open && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 px-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="demo-reset-title"
        >
          <div className="w-full max-w-md rounded-md border border-rule bg-panel p-6 shadow-lg">
            <h2 id="demo-reset-title" className="wide text-lg font-bold text-ink">
              {DEMO_RESET_CONFIRM_TITLE}
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-steel">{DEMO_RESET_CONFIRM_BODY}</p>

            {reset.isError && (
              <p role="alert" className="mt-3 text-sm text-danger">
                {reset.error.message}
              </p>
            )}

            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                className="btn btn-quiet"
                disabled={reset.isPending}
                onClick={() => setOpen(false)}
              >
                {DEMO_RESET_CONFIRM_CANCEL}
              </button>
              <button
                type="button"
                className="btn"
                disabled={reset.isPending}
                onClick={() => reset.mutate()}
              >
                {reset.isPending ? DEMO_RESET_PENDING : DEMO_RESET_CONFIRM_OK}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
