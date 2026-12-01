import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  ClipboardList,
  Database,
  Inbox as InboxIcon,
  LogOut,
  Mail,
  ScrollText,
} from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { Navigate, NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import DemoResetControl from '../components/DemoResetControl'
import { Alert } from '../components/ui'
import { api, ApiError, type DemoResetResult } from '../lib/api'
import { keys, useAuthConfig, useCompanyProfile, useCounts, useMe } from '../lib/hooks'
import {
  demoResetSuccessText,
  deptDotColor,
  MAILBOX_TEXT,
  NAV_TEXT,
  PROCUREMENT_RECORDS_TEXT,
} from '../lib/text'
import Landing from './Landing'

function NavItem({
  to,
  label,
  icon,
  count,
  dotColor,
  attention,
}: {
  to: string
  label: string
  icon?: ReactNode
  count?: number
  dotColor?: string
  attention?: boolean
}) {
  return (
    <NavLink
      to={to}
      end
      className={({ isActive }) =>
        `flex items-center gap-2 rounded-md px-2.5 py-1.5 text-[13px] transition-colors ${
          isActive
            ? 'bg-accent-soft text-accent font-medium'
            : 'text-text-muted hover:bg-surface-subtle hover:text-text'
        }`
      }
    >
      {icon && <span className="shrink-0 opacity-85" aria-hidden>{icon}</span>}
      {dotColor && (
        <span
          className="size-2 rounded-full shrink-0"
          style={{ backgroundColor: dotColor }}
          aria-hidden
        />
      )}
      <span className="flex-1 truncate">{label}</span>
      {count !== undefined && count > 0 && (
        <span
          className={`num text-[11px] font-medium rounded px-1.5 py-0.5 leading-none ${
            attention
              ? 'border border-warning/30 bg-warning-soft text-warning'
              : 'text-text-subtle'
          }`}
        >
          {count}
        </span>
      )}
    </NavLink>
  )
}

export default function Layout() {
  const location = useLocation()
  const me = useMe()
  const unauthenticated = me.error instanceof ApiError && me.error.status === 401
  const isRoot = location.pathname === '/'
  const authConfig = useAuthConfig(unauthenticated && isRoot)
  const counts = useCounts()
  const isAdmin = me.data?.role === 'admin'
  const company = useCompanyProfile(Boolean(isAdmin))
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [resetNotice, setResetNotice] = useState<string | null>(null)
  const logout = useMutation({
    mutationFn: api.logout,
    onSuccess: () => {
      queryClient.clear()
      navigate('/giris', { replace: true })
    },
  })

  if (me.isPending) return <p className="p-8 text-[13px] text-text-muted">Yükleniyor…</p>
  if (unauthenticated) {
    if (isRoot) {
      if (authConfig.isPending) return <p className="p-8 text-[13px] text-text-muted">Yükleniyor…</p>
      if (authConfig.data?.public_site) return <Landing config={authConfig.data} />
    }
    return <Navigate to="/giris" replace />
  }
  if (me.isError) return <p className="p-8 text-[13px] text-danger">Panel açılamadı: {me.error.message}</p>

  const user = me.data
  const companyName = isAdmin && company.data?.name ? company.data.name : null

  const handleDemoReset = (result: DemoResetResult) => {
    queryClient.clear()
    queryClient.setQueryData(keys.me, user)
    setResetNotice(demoResetSuccessText(result.emails, result.proposals))
    navigate('/')
  }

  return (
    <div className="min-h-screen bg-bg lg:grid lg:grid-cols-[248px_1fr]">
      <aside className="border-b lg:border-b-0 lg:border-r border-border bg-surface px-3 py-4 lg:min-h-screen flex flex-col gap-5">
        <div className="px-2">
          <p className="text-[15px] font-semibold tracking-[-0.01em] text-text">FlowPilot</p>
          {companyName && (
            <p className="mt-0.5 text-[12px] text-text-subtle truncate" title={companyName}>
              {companyName}
            </p>
          )}
        </div>

        <nav className="flex flex-col gap-0.5" aria-label={NAV_TEXT.inboxesGroup}>
          <p className="px-2 pb-1 text-[11px] font-medium uppercase tracking-wider text-text-subtle">
            {NAV_TEXT.inboxesGroup}
          </p>
          <NavItem
            to="/"
            label={NAV_TEXT.allEmails}
            icon={<InboxIcon className="size-4" strokeWidth={1.75} />}
            count={counts.data?.all}
          />
          <NavItem
            to="/onay"
            label={NAV_TEXT.awaitingApproval}
            icon={<CheckCircle2 className="size-4" strokeWidth={1.75} />}
            count={counts.data?.awaiting_approval}
            attention
          />
          {isAdmin && (
            <NavItem
              to="/inceleme"
              label={NAV_TEXT.needsReview}
              icon={<AlertCircle className="size-4" strokeWidth={1.75} />}
              count={counts.data?.needs_review}
              attention
            />
          )}
        </nav>

        <nav className="flex flex-col gap-0.5" aria-label={NAV_TEXT.departmentsGroup}>
          <p className="px-2 pb-1 text-[11px] font-medium uppercase tracking-wider text-text-subtle">
            {NAV_TEXT.departmentsGroup}
          </p>
          {counts.data?.departments.map((d) => (
            <div key={d.key} className="flex flex-col gap-0.5">
              <NavItem
                to={`/departman/${d.key}`}
                label={d.name}
                count={d.open_count}
                dotColor={deptDotColor(d.key, d.color)}
              />
              {d.key === 'procurement' && (
                <div className="pl-4">
                  <NavItem
                    to="/departman/procurement/kayitlar"
                    label={PROCUREMENT_RECORDS_TEXT.navLabel}
                    icon={<Database className="size-3.5" strokeWidth={1.75} />}
                  />
                </div>
              )}
            </div>
          ))}
        </nav>

        {isAdmin && (
          <nav className="flex flex-col gap-0.5" aria-label={NAV_TEXT.adminGroup}>
            <p className="px-2 pb-1 text-[11px] font-medium uppercase tracking-wider text-text-subtle">
              {NAV_TEXT.adminGroup}
            </p>
            <NavItem
              to="/denetim"
              label={NAV_TEXT.auditLog}
              icon={<ScrollText className="size-4" strokeWidth={1.75} />}
            />
            <NavItem
              to="/ayarlar/departmanlar"
              label={NAV_TEXT.departmentsSettings}
              icon={<Building2 className="size-4" strokeWidth={1.75} />}
            />
            <NavItem
              to="/ayarlar/pilot-basvurulari"
              label={NAV_TEXT.pilotApplications}
              icon={<ClipboardList className="size-4" strokeWidth={1.75} />}
            />
            {!user.demo_mode && (
              <NavItem
                to="/ayarlar/posta-kutulari"
                label={MAILBOX_TEXT.navLabel}
                icon={<Mail className="size-4" strokeWidth={1.75} />}
              />
            )}
          </nav>
        )}

        <div className="mt-auto border-t border-border pt-3 px-2 text-[12px]">
          <p className="font-medium text-text truncate">{user.name}</p>
          <p className="text-text-subtle break-all">{user.email}</p>
          {user.demo_mode && isAdmin && <DemoResetControl onSuccess={handleDemoReset} />}
          <button
            type="button"
            className="mt-2.5 inline-flex items-center gap-1.5 text-[12px] font-medium text-text-muted hover:text-text cursor-pointer"
            onClick={() => logout.mutate()}
          >
            <LogOut className="size-3.5" strokeWidth={1.75} aria-hidden />
            {NAV_TEXT.logout}
          </button>
        </div>
      </aside>

      <main className="min-w-0">
        {resetNotice && (
          <div className="mx-5 lg:mx-8 mt-5">
            <Alert tone="success" onClose={() => setResetNotice(null)}>
              {resetNotice}
            </Alert>
          </div>
        )}
        <Outlet />
      </main>
    </div>
  )
}
