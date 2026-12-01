import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router'
import { Alert } from '../components/ui'
import { useAuthConfig } from '../lib/hooks'
import { KVKK_TEXT } from '../lib/text'

export default function Kvkk() {
  const config = useAuthConfig()
  const controllerName = (config.data?.data_controller_name ?? '').trim() || KVKK_TEXT.placeholder
  const contactEmail = (config.data?.contact_email ?? '').trim() || KVKK_TEXT.placeholder
  const s = KVKK_TEXT.sections

  return (
    <div className="min-h-screen bg-bg text-text">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto max-w-3xl px-5 py-3.5 flex items-center justify-between gap-4">
          <Link to="/" className="text-[15px] font-semibold tracking-[-0.01em] text-text">
            FlowPilot
          </Link>
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 text-[13px] font-medium text-text-muted hover:text-text"
          >
            <ArrowLeft className="size-4" strokeWidth={1.75} aria-hidden />
            {KVKK_TEXT.backHome}
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-3xl px-5 py-8 space-y-5">
        <Alert tone="warning">{KVKK_TEXT.templateNotice}</Alert>

        <article className="rounded-md border border-border bg-surface p-6 sm:p-8 space-y-6">
          <h1 className="text-[20px] font-semibold tracking-[-0.01em] text-text">
            {KVKK_TEXT.title}
          </h1>

          <section className="space-y-1.5">
            <h2 className="text-[14px] font-semibold text-text">{s.controllerTitle}</h2>
            <p className="text-[13px] leading-6 text-text-muted">
              Veri sorumlusu: <strong className="font-medium text-text">{controllerName}</strong>
              <br />
              İletişim e-postası: <span className="font-mono text-text">{contactEmail}</span>
            </p>
          </section>

          <section className="space-y-1.5">
            <h2 className="text-[14px] font-semibold text-text">{s.purposeTitle}</h2>
            <p className="text-[13px] leading-6 text-text-muted">{s.purposeBody}</p>
          </section>

          <section className="space-y-1.5">
            <h2 className="text-[14px] font-semibold text-text">{s.minimizationTitle}</h2>
            <p className="text-[13px] leading-6 text-text-muted">{s.minimizationBody}</p>
          </section>

          <section className="space-y-1.5">
            <h2 className="text-[14px] font-semibold text-text">{s.legalBasisTitle}</h2>
            <p className="text-[13px] leading-6 text-text-muted">{s.legalBasisBody}</p>
          </section>

          <section className="space-y-1.5">
            <h2 className="text-[14px] font-semibold text-text">{s.retentionTitle}</h2>
            <p className="text-[13px] leading-6 text-text-muted">{s.retentionBody}</p>
          </section>

          <section className="space-y-1.5">
            <h2 className="text-[14px] font-semibold text-text">{s.transferTitle}</h2>
            <p className="text-[13px] leading-6 text-text-muted">{s.transferBody}</p>
          </section>

          <section className="space-y-2">
            <h2 className="text-[14px] font-semibold text-text">{s.rightsTitle}</h2>
            <p className="text-[13px] leading-6 text-text-muted">{s.rightsIntro}</p>
            <ul className="list-disc pl-5 space-y-1 text-[13px] leading-6 text-text-muted">
              {s.rightsItems.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <p className="text-[13px] leading-6 text-text-muted">{s.rightsOutro}</p>
          </section>
        </article>
      </main>
    </div>
  )
}
