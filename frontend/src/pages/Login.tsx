import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useNavigate } from 'react-router'
import { Alert, Button } from '../components/ui'
import { api } from '../lib/api'
import { keys } from '../lib/hooks'
import { LOGIN_TEXT } from '../lib/text'

const DEMO_PASSWORD = import.meta.env.VITE_DEMO_PASSWORD ?? 'flowpilot-demo'
const DEMO_ACCOUNTS = [
  { email: 'yonetici@atlas-endustri.example', who: 'Yönetici', note: 'Tüm departmanlar ve ayarlar' },
  { email: 'satinalma@atlas-endustri.example', who: 'Satın Alma', note: 'Departman kullanıcısı' },
  { email: 'finans@atlas-endustri.example', who: 'Finans', note: 'Departman kullanıcısı' },
  { email: 'lojistik@atlas-endustri.example', who: 'Lojistik', note: 'Departman kullanıcısı' },
]

export default function Login() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const authConfig = useQuery({
    queryKey: keys.authConfig,
    queryFn: api.authConfig,
    retry: false,
  })
  const login = useMutation({
    mutationFn: () => api.login(email, password),
    onSuccess: (user) => {
      queryClient.clear()
      queryClient.setQueryData(keys.me, user)
      navigate('/', { replace: true })
    },
  })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    login.mutate()
  }

  return (
    <main className="min-h-screen bg-bg flex flex-col items-center justify-center px-4 py-10">
      <div className="w-full max-w-[380px]">
        <div className="mb-6 text-center">
          <p className="text-[18px] font-semibold tracking-[-0.01em] text-text">FlowPilot</p>
          <p className="mt-1 text-[13px] text-text-muted">{LOGIN_TEXT.productSubtitle}</p>
        </div>

        <section className="rounded-md border border-border bg-surface p-6">
          <h1 className="text-[16px] font-semibold text-text">{LOGIN_TEXT.heading}</h1>
          <form onSubmit={submit} className="mt-4 space-y-3.5">
            <label className="block">
              <span className="text-[12px] font-medium text-text">{LOGIN_TEXT.emailLabel}</span>
              <input
                className="field mt-1"
                type="email"
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </label>
            <label className="block">
              <span className="text-[12px] font-medium text-text">{LOGIN_TEXT.passwordLabel}</span>
              <input
                className="field mt-1"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </label>
            {login.isError && <Alert tone="danger">{login.error.message}</Alert>}
            <Button type="submit" className="w-full" disabled={login.isPending}>
              {login.isPending ? LOGIN_TEXT.submitting : LOGIN_TEXT.submit}
            </Button>
          </form>
        </section>

        {authConfig.data?.demo_accounts && (
          <section className="mt-4 rounded-md border border-border bg-surface p-4">
            <p className="text-[12px] font-medium text-text-muted">{LOGIN_TEXT.demoHeading}</p>
            <ul className="mt-2 divide-y divide-border">
              {DEMO_ACCOUNTS.map((account) => (
                <li key={account.email}>
                  <button
                    type="button"
                    className="w-full flex items-center justify-between gap-2 py-2 text-left text-[13px] hover:bg-surface-subtle px-1.5 -mx-1.5 rounded cursor-pointer"
                    onClick={() => {
                      setEmail(account.email)
                      setPassword(DEMO_PASSWORD)
                    }}
                  >
                    <span className="font-medium text-text">{account.who}</span>
                    <span className="text-[12px] text-text-subtle">{account.note}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </main>
  )
}
