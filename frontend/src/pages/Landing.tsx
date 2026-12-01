import { useMutation } from '@tanstack/react-query'
import {
  ArrowRight,
  ExternalLink,
  FileCheck2,
  ScrollText,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Link } from 'react-router'
import { Alert, Badge, Button } from '../components/ui'
import { api, ApiError, type AuthConfig } from '../lib/api'
import { COMPANY_SIZE_OPTIONS, LANDING_TEXT } from '../lib/text'

const HIGHLIGHT_ICONS = [ShieldCheck, ScrollText, FileCheck2, SlidersHorizontal] as const
const MAX_NOTE_LENGTH = 1000

export default function Landing({ config }: { config: AuthConfig }) {
  const repoUrl = (config.repo_url ?? '').trim()

  const [fullName, setFullName] = useState('')
  const [workEmail, setWorkEmail] = useState('')
  const [company, setCompany] = useState('')
  const [role, setRole] = useState('')
  const [companySize, setCompanySize] = useState<string>('11-50')
  const [note, setNote] = useState('')
  const [consentAccepted, setConsentAccepted] = useState(false)
  const [website, setWebsite] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [submitted, setSubmitted] = useState(false)

  const submit = useMutation({
    mutationFn: api.submitPilotApplication,
    onSuccess: () => {
      setFormError(null)
      setSubmitted(true)
    },
    onError: (err) => {
      setFormError(err instanceof ApiError ? err.message : 'Başvuru gönderilemedi. Lütfen tekrar deneyin.')
    },
  })

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    setFormError(null)
    if (!fullName.trim() || !workEmail.trim() || !company.trim()) {
      setFormError('Lütfen zorunlu alanları doldurun.')
      return
    }
    if (!consentAccepted) {
      setFormError('Başvuru gönderebilmek için KVKK aydınlatma metnini onaylamanız gerekir.')
      return
    }
    if (note.length > MAX_NOTE_LENGTH) {
      setFormError(`Kısa not en fazla ${MAX_NOTE_LENGTH} karakter olabilir.`)
      return
    }
    submit.mutate({
      full_name: fullName.trim(),
      work_email: workEmail.trim(),
      company: company.trim(),
      role: role.trim() || null,
      company_size: companySize,
      note: note.trim() || null,
      consent_accepted: consentAccepted,
      website,
    })
  }

  return (
    <div className="min-h-screen bg-bg text-text flex flex-col">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto max-w-5xl px-5 py-3.5 flex items-center justify-between gap-4">
          <Link to="/" className="text-[15px] font-semibold tracking-[-0.01em] text-text">
            FlowPilot
          </Link>
          <nav className="flex items-center gap-3 text-[13px]" aria-label="Üst menü">
            <a href="#nasil-calisir" className="hidden sm:inline text-text-muted hover:text-text">
              {LANDING_TEXT.howHeading}
            </a>
            <a href="#sonuclar" className="hidden sm:inline text-text-muted hover:text-text">
              {LANDING_TEXT.metricsHeading}
            </a>
            {repoUrl && (
              <a
                href={repoUrl}
                target="_blank"
                rel="noreferrer"
                className="hidden sm:inline-flex items-center gap-1 text-text-muted hover:text-text"
              >
                {LANDING_TEXT.footerGithub}
                <ExternalLink className="size-3.5" strokeWidth={1.75} aria-hidden />
              </a>
            )}
            <Link to="/giris" className="btn btn-secondary">
              {LANDING_TEXT.loginLink}
            </Link>
          </nav>
        </div>
      </header>

      <main className="flex-1">
        {/* Kahraman */}
        <section className="border-b border-border bg-surface">
          <div className="mx-auto max-w-5xl px-5 py-12 sm:py-16">
            <Badge tone="accent">{LANDING_TEXT.badge}</Badge>
            <h1 className="mt-4 max-w-3xl text-[24px] sm:text-[30px] font-semibold leading-tight tracking-[-0.02em] text-text">
              {LANDING_TEXT.title}
            </h1>
            <p className="mt-3 max-w-2xl text-[14px] sm:text-[15px] leading-6 text-text-muted">
              {LANDING_TEXT.subtitle}
            </p>
            <div className="mt-6 flex flex-wrap items-center gap-2.5">
              <Link to="/giris" className="btn btn-primary">
                {LANDING_TEXT.ctaDemo}
                <ArrowRight className="size-4" strokeWidth={1.75} aria-hidden />
              </Link>
              <a href="#basvuru" className="btn btn-secondary">
                {LANDING_TEXT.ctaApply}
              </a>
              {repoUrl && (
                <a
                  href={repoUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="btn btn-ghost"
                >
                  {LANDING_TEXT.ctaGithub}
                  <ExternalLink className="size-3.5" strokeWidth={1.75} aria-hidden />
                </a>
              )}
            </div>
          </div>
        </section>

        {/* Nasıl çalışır */}
        <section id="nasil-calisir" className="mx-auto max-w-5xl px-5 py-12">
          <h2 className="text-[16px] font-semibold text-text">{LANDING_TEXT.howHeading}</h2>
          <div className="mt-4 grid gap-4 md:grid-cols-3">
            {LANDING_TEXT.howSteps.map((item) => (
              <div key={item.step} className="rounded-md border border-border bg-surface p-5">
                <p className="num font-mono text-[12px] font-medium text-accent">{item.step}</p>
                <h3 className="mt-2 text-[14px] font-semibold text-text">{item.title}</h3>
                <p className="mt-1.5 text-[13px] leading-5 text-text-muted">{item.body}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Ölçülmüş sonuçlar */}
        <section id="sonuclar" className="mx-auto max-w-5xl px-5 pb-12">
          <h2 className="text-[16px] font-semibold text-text">{LANDING_TEXT.metricsHeading}</h2>
          <p className="mt-1 text-[13px] text-text-muted">{LANDING_TEXT.metricsNote}</p>
          <div className="mt-4 overflow-x-auto rounded-md border border-border bg-surface">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">{LANDING_TEXT.metricsCols.metric}</th>
                  <th scope="col">{LANDING_TEXT.metricsCols.value}</th>
                  <th scope="col">{LANDING_TEXT.metricsCols.target}</th>
                </tr>
              </thead>
              <tbody>
                {LANDING_TEXT.metricsRows.map((row) => (
                  <tr key={row.metric}>
                    <td className="font-medium text-text">{row.metric}</td>
                    <td className="num font-mono font-semibold text-text">{row.value}</td>
                    <td className="num text-text-muted">{row.target}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Öne çıkanlar */}
        <section className="mx-auto max-w-5xl px-5 pb-12">
          <h2 className="text-[16px] font-semibold text-text">{LANDING_TEXT.highlightsHeading}</h2>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            {LANDING_TEXT.highlights.map((item, idx) => {
              const Icon = HIGHLIGHT_ICONS[idx % HIGHLIGHT_ICONS.length]
              return (
                <div key={item.title} className="rounded-md border border-border bg-surface p-5">
                  <div className="flex items-center gap-2 text-text">
                    <Icon className="size-4 text-accent shrink-0" strokeWidth={1.75} aria-hidden />
                    <h3 className="text-[14px] font-semibold">{item.title}</h3>
                  </div>
                  <p className="mt-2 text-[13px] leading-5 text-text-muted">{item.body}</p>
                </div>
              )
            })}
          </div>
        </section>

        {/* Pilot başvuru formu */}
        <section id="basvuru" className="mx-auto max-w-5xl px-5 pb-16">
          <div className="rounded-md border border-border bg-surface p-6 sm:p-8 max-w-2xl">
            <h2 className="text-[18px] font-semibold tracking-[-0.01em] text-text">
              {LANDING_TEXT.formHeading}
            </h2>
            <p className="mt-1 text-[13px] leading-5 text-text-muted">{LANDING_TEXT.formSubtitle}</p>

            {submitted ? (
              <div className="mt-5">
                <Alert tone="success">
                  <p className="font-medium">{LANDING_TEXT.successTitle}</p>
                  <p className="mt-0.5">{LANDING_TEXT.successBody}</p>
                </Alert>
              </div>
            ) : (
              <form className="mt-5 space-y-4" onSubmit={handleSubmit} noValidate>
                {/* Gizli bal küpü alanı: ekran okuyucu ve klavyeden gizli */}
                <div className="sr-only" aria-hidden="true">
                  <label htmlFor="pilot-website">Website</label>
                  <input
                    id="pilot-website"
                    name="website"
                    type="text"
                    tabIndex={-1}
                    autoComplete="off"
                    value={website}
                    onChange={(e) => setWebsite(e.target.value)}
                  />
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="pilot-full-name" className="block text-[12px] font-medium text-text">
                      {LANDING_TEXT.fullNameLabel} *
                    </label>
                    <input
                      id="pilot-full-name"
                      type="text"
                      required
                      maxLength={120}
                      className="field mt-1"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                    />
                  </div>
                  <div>
                    <label htmlFor="pilot-work-email" className="block text-[12px] font-medium text-text">
                      {LANDING_TEXT.workEmailLabel} *
                    </label>
                    <input
                      id="pilot-work-email"
                      type="email"
                      required
                      maxLength={255}
                      className="field mt-1"
                      value={workEmail}
                      onChange={(e) => setWorkEmail(e.target.value)}
                    />
                  </div>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="pilot-company" className="block text-[12px] font-medium text-text">
                      {LANDING_TEXT.companyLabel} *
                    </label>
                    <input
                      id="pilot-company"
                      type="text"
                      required
                      maxLength={120}
                      className="field mt-1"
                      value={company}
                      onChange={(e) => setCompany(e.target.value)}
                    />
                  </div>
                  <div>
                    <label htmlFor="pilot-role" className="block text-[12px] font-medium text-text">
                      {LANDING_TEXT.roleLabel}
                    </label>
                    <input
                      id="pilot-role"
                      type="text"
                      maxLength={120}
                      className="field mt-1"
                      value={role}
                      onChange={(e) => setRole(e.target.value)}
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="pilot-company-size" className="block text-[12px] font-medium text-text">
                    {LANDING_TEXT.companySizeLabel} *
                  </label>
                  <select
                    id="pilot-company-size"
                    className="field mt-1 sm:max-w-xs"
                    value={companySize}
                    onChange={(e) => setCompanySize(e.target.value)}
                  >
                    {COMPANY_SIZE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <div className="flex items-center justify-between gap-2">
                    <label htmlFor="pilot-note" className="block text-[12px] font-medium text-text">
                      {LANDING_TEXT.noteLabel}
                    </label>
                    <span className="num text-[11px] text-text-subtle">
                      {note.length} / {MAX_NOTE_LENGTH}
                    </span>
                  </div>
                  <textarea
                    id="pilot-note"
                    rows={3}
                    maxLength={MAX_NOTE_LENGTH}
                    placeholder={LANDING_TEXT.notePlaceholder}
                    className="field mt-1"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                  />
                </div>

                <div className="flex items-start gap-2.5">
                  <input
                    id="pilot-consent"
                    type="checkbox"
                    required
                    checked={consentAccepted}
                    onChange={(e) => setConsentAccepted(e.target.checked)}
                    className="mt-0.5 size-4 rounded border-border-strong accent-accent cursor-pointer"
                  />
                  <label htmlFor="pilot-consent" className="text-[12px] leading-5 text-text-muted">
                    {LANDING_TEXT.consentPrefix}
                    <Link to="/kvkk" className="font-medium text-accent underline hover:text-accent-hover">
                      {LANDING_TEXT.consentLink}
                    </Link>
                    {LANDING_TEXT.consentSuffix}
                  </label>
                </div>

                {formError && <Alert tone="danger">{formError}</Alert>}

                <div>
                  <Button type="submit" disabled={submit.isPending}>
                    {submit.isPending ? LANDING_TEXT.submittingButton : LANDING_TEXT.submitButton}
                  </Button>
                </div>
              </form>
            )}
          </div>
        </section>
      </main>

      <footer className="border-t border-border bg-surface">
        <div className="mx-auto max-w-5xl px-5 py-5 flex flex-wrap items-center justify-between gap-3 text-[12px] text-text-subtle">
          <p>{LANDING_TEXT.footerNote}</p>
          <div className="flex items-center gap-4">
            <Link to="/kvkk" className="hover:text-text underline">
              {LANDING_TEXT.footerKvkk}
            </Link>
            {repoUrl && (
              <a
                href={repoUrl}
                target="_blank"
                rel="noreferrer"
                className="hover:text-text underline"
              >
                {LANDING_TEXT.footerGithub}
              </a>
            )}
          </div>
        </div>
      </footer>
    </div>
  )
}
