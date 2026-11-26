import { QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { createQueryClient, routes } from './router'

const ADMIN = {
  email: 'yonetici@atlas-endustri.example',
  name: 'Demo Yönetici',
  role: 'admin',
  departments: [],
  demo_mode: false,
}

const DEMO_ADMIN = { ...ADMIN, demo_mode: true }

const DEPT_USER = {
  email: 'satinalma@atlas-endustri.example',
  name: 'Satın Alma',
  role: 'department_user',
  departments: ['procurement'],
  demo_mode: false,
}

const COUNTS = { all: 0, needs_review: 0, awaiting_approval: 0, departments: [] }

const PRESETS = [
  {
    key: 'gmail',
    label: 'Gmail',
    host: 'imap.gmail.com',
    port: 993,
    folder: 'INBOX',
    help_url: 'https://support.google.com/accounts/answer/185833',
    note: 'Google Hesabı → Uygulama Şifreleri',
  },
  {
    key: 'other',
    label: 'Diğer',
    host: '',
    port: 993,
    folder: 'INBOX',
    help_url: null,
    note: 'Özel IMAP sunucunuzun SSL (993) bilgilerini girin.',
  },
]

const ENV_MAILBOX = {
  id: null,
  source: 'env',
  name: 'kutu@gmail.com (.env)',
  host: 'imap.gmail.com',
  port: 993,
  username: 'kutu@gmail.com',
  folder: 'INBOX',
  enabled: true,
  has_password: true,
  in_env: true,
  last_checked_at: null,
  last_success_at: null,
  last_error: null,
  created_at: null,
  updated_at: null,
}

const DB_MAILBOX = {
  id: 'mb-1',
  source: 'db',
  name: 'Satın Alma',
  host: 'imap.yandex.com',
  port: 993,
  username: 'satinalma@firma.example',
  folder: 'INBOX',
  enabled: true,
  has_password: true,
  in_env: true,
  last_checked_at: null,
  last_success_at: null,
  last_error: null,
  created_at: '2026-11-26T12:00:00Z',
  updated_at: '2026-11-26T12:00:00Z',
}

function respond(
  handler: (path: string, method: string, body?: unknown) => { status: number; body?: unknown },
) {
  const fetchMock = vi.fn(async (input: string, init?: RequestInit) => {
    const path = input.split('?')[0]
    const method = init?.method ?? 'GET'
    const parsedBody = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    const hit = handler(path, method, parsedBody)
    return new Response(hit.body === undefined ? null : JSON.stringify(hit.body), {
      status: hit.status,
    })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(
    <QueryClientProvider client={createQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('departman kullanıcısında menü yok ve doğrudan erişimde 403 mesajı gösterir', async () => {
  respond((path) => {
    if (path === '/api/auth/me') return { status: 200, body: DEPT_USER }
    if (path === '/api/counts') return { status: 200, body: COUNTS }
    return { status: 404, body: { detail: 'yok' } }
  })

  renderAt('/ayarlar/posta-kutulari')
  expect((await screen.findByRole('alert')).textContent).toContain(
    'Bu sayfa yalnızca yöneticilere açıktır.',
  )
  expect(screen.queryByRole('link', { name: 'Posta kutuları' })).toBeNull()
})

test('demo modunda menü yok ve doğrudan erişimde kapalı mesajı gösterir', async () => {
  respond((path) => {
    if (path === '/api/auth/me') return { status: 200, body: DEMO_ADMIN }
    if (path === '/api/counts') return { status: 200, body: COUNTS }
    return { status: 404, body: { detail: 'yok' } }
  })

  renderAt('/ayarlar/posta-kutulari')
  expect((await screen.findByRole('alert')).textContent).toContain(
    'Posta kutusu ayarları demo modunda kapalıdır.',
  )
  expect(screen.queryByRole('link', { name: 'Posta kutuları' })).toBeNull()
})

test('posta kutusu listesini, .env rozetini, sağlayıcı seçimini ve sınamayı gösterir', async () => {
  const fetchMock = respond((path, method, body) => {
    if (path === '/api/auth/me') return { status: 200, body: ADMIN }
    if (path === '/api/counts') return { status: 200, body: COUNTS }
    if (path === '/api/mailboxes') return { status: 200, body: { items: [ENV_MAILBOX, DB_MAILBOX] } }
    if (path === '/api/mailboxes/presets') return { status: 200, body: PRESETS }
    if (path === '/api/mailboxes/test' && method === 'POST') {
      const payload = body as { host: string }
      if (payload.host === 'imap.gmail.com') {
        return { status: 200, body: { ok: true, message_count: 12, folders: ['INBOX', 'FlowPilot'], error: null } }
      }
      return { status: 200, body: { ok: false, message_count: null, folders: null, error: 'Sunucuya ulaşılamadı.' } }
    }
    return { status: 404 }
  })

  renderAt('/ayarlar/posta-kutulari')

  // Liste ve .env rozeti
  expect(await screen.findByText('kutu@gmail.com (.env)')).toBeDefined()
  expect(screen.getByText('ayar dosyasından, panelden değiştirilemez')).toBeDefined()
  expect(screen.getAllByText('Henüz kontrol edilmedi').length).toBeGreaterThan(0)

  // Sağlayıcı seçimi formu doldurur
  const presetSelect = screen.getByLabelText('E-posta sağlayıcısı') as HTMLSelectElement
  fireEvent.change(presetSelect, { target: { value: 'gmail' } })
  expect((screen.getByLabelText('IMAP sunucusu') as HTMLInputElement).value).toBe('imap.gmail.com')
  expect((screen.getByLabelText('Port') as HTMLInputElement).value).toBe('993')
  expect(screen.getByRole('link', { name: 'Uygulama şifresi nasıl alınır?' })).toBeDefined()

  // Başarılı bağlantı sınaması
  fireEvent.change(screen.getByLabelText('E-posta adresi'), { target: { value: 'test@gmail.com' } })
  fireEvent.change(screen.getByLabelText('Uygulama şifresi'), { target: { value: 'app-pw' } })
  fireEvent.click(screen.getByRole('button', { name: 'Bağlantıyı sına' }))

  expect(await screen.findByText("Bağlandı: INBOX'ta 12 e-posta")).toBeDefined()
  // Gelen folders listesiyle klasör alanı select'e dönüşür
  expect((screen.getByLabelText('Klasör') as HTMLSelectElement).tagName).toBe('SELECT')

  // Hatalı bağlantı sınaması
  fireEvent.change(screen.getByLabelText('IMAP sunucusu'), { target: { value: 'imap.invalid' } })
  fireEvent.click(screen.getByRole('button', { name: 'Bağlantıyı sına' }))
  expect((await screen.findByRole('alert')).textContent).toContain('Sunucuya ulaşılamadı.')

  await waitFor(() => expect(fetchMock).toHaveBeenCalled())
})

test('düzenlemede sunucu değişince şifre zorunlu uyarısı verir ve silme onay penceresi açar', async () => {
  respond((path, method) => {
    if (path === '/api/auth/me') return { status: 200, body: ADMIN }
    if (path === '/api/counts') return { status: 200, body: COUNTS }
    if (path === '/api/mailboxes') return { status: 200, body: { items: [DB_MAILBOX] } }
    if (path === '/api/mailboxes/presets') return { status: 200, body: PRESETS }
    if (path === '/api/mailboxes/mb-1' && method === 'DELETE') return { status: 204 }
    return { status: 404 }
  })

  renderAt('/ayarlar/posta-kutulari')

  fireEvent.click(await screen.findByRole('button', { name: 'Düzenle' }))
  fireEvent.change(screen.getByLabelText('IMAP sunucusu'), { target: { value: 'imap.baska.example' } })

  expect((await screen.findByRole('alert')).textContent).toContain(
    'Sunucu ya da kullanıcı adı değişti: uygulama şifresini yeniden girin.',
  )
  expect((screen.getByRole('button', { name: 'Kaydet' }) as HTMLButtonElement).disabled).toBe(true)

  // Silme onay penceresi (.env'de de varsa uyarı görünür)
  fireEvent.click(screen.getByRole('button', { name: 'Sil' }))
  const dialog = await screen.findByRole('dialog')
  expect(dialog.textContent).toContain('Kutu silinir; daha önce gelen e-postalar kalır.')
  expect(dialog.textContent).toContain(
    'Bu kutu ayar dosyasında da tanımlı; silerseniz oradan yeniden izlenir. Bağlantıyı kesmek için kapatın.',
  )
})

test('.env kutusunu panele taşır ve etkin/kapalı anahtarıyla kapatır', async () => {
  let imported = false
  let enabled = true
  respond((path, method, body) => {
    if (path === '/api/auth/me') return { status: 200, body: ADMIN }
    if (path === '/api/counts') return { status: 200, body: COUNTS }
    if (path === '/api/mailboxes/presets') return { status: 200, body: PRESETS }
    if (path === '/api/mailboxes') {
      return {
        status: 200,
        body: {
          items: imported ? [{ ...DB_MAILBOX, id: 'mb-env', name: 'kutu@gmail.com', enabled }] : [ENV_MAILBOX],
        },
      }
    }
    if (path === '/api/mailboxes/import-env' && method === 'POST') {
      imported = true
      return { status: 201, body: { ...DB_MAILBOX, id: 'mb-env', name: 'kutu@gmail.com', enabled: true } }
    }
    if (path === '/api/mailboxes/mb-env' && method === 'PATCH') {
      enabled = Boolean((body as { enabled: boolean }).enabled)
      return { status: 200, body: { ...DB_MAILBOX, id: 'mb-env', name: 'kutu@gmail.com', enabled } }
    }
    return { status: 404 }
  })

  renderAt('/ayarlar/posta-kutulari')

  expect(
    await screen.findByText('Taşıyınca panelden kapatıp açabilir, düzenleyebilirsiniz; ayar dosyası değişmez.'),
  ).toBeDefined()
  fireEvent.click(screen.getByRole('button', { name: 'Panele taşı' }))

  const toggle = await screen.findByRole('switch')
  expect(toggle.getAttribute('aria-checked')).toBe('true')
  fireEvent.click(toggle)

  expect(await screen.findByText('Kapalı — izlenmiyor')).toBeDefined()
})
