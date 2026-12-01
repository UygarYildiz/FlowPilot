import { QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { createQueryClient, routes } from './router'

type Handler = (url: string, init?: RequestInit) => Response | Promise<Response>

function mockFetch(handler: Handler) {
  vi.stubGlobal('fetch', vi.fn(handler))
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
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

test('public_site açıkken oturumsuz ziyaretçiye tanıtım sayfasını gösterir', async () => {
  mockFetch((url) => {
    const path = url.split('?')[0]
    if (path === '/api/auth/me') return jsonResponse({ detail: 'Giriş gerekli' }, 401)
    if (path === '/api/auth/config') {
      return jsonResponse({
        demo_mode: true,
        demo_accounts: true,
        public_site: true,
        repo_url: 'https://github.com/UygarYildiz/FlowPilot',
        data_controller_name: '',
        contact_email: '',
      })
    }
    return jsonResponse({ detail: 'yok' }, 404)
  })

  renderAt('/')
  expect(
    await screen.findByRole('heading', {
      name: /Şirketinize gelen e-postaları doğru departmana yönlendirin/i,
    }),
  ).toBeDefined()
  expect(screen.getByText('%97,3')).toBeDefined()
  expect(screen.getByText('%98,7')).toBeDefined()
  expect(screen.getByText(/Kurgusal veri setiyle ölçülmüştür/i)).toBeDefined()
  expect(screen.getByRole('link', { name: /Canlı demoyu deneyin/i })).toBeDefined()
  expect(screen.getByRole('link', { name: /GitHub'da inceleyin/i })).toBeDefined()
})

test('repo_url boşsa GitHub bağlantısını gizler ve başvuru formunu doğrular', async () => {
  const postCalls: unknown[] = []
  mockFetch(async (url, init) => {
    const path = url.split('?')[0]
    if (path === '/api/auth/me') return jsonResponse({ detail: 'Giriş gerekli' }, 401)
    if (path === '/api/auth/config') {
      return jsonResponse({
        demo_mode: false,
        demo_accounts: false,
        public_site: true,
        repo_url: '',
        data_controller_name: '',
        contact_email: '',
      })
    }
    if (path === '/api/pilot-applications' && init?.method === 'POST') {
      postCalls.push(JSON.parse(String(init.body)))
      return jsonResponse({ accepted: true }, 200)
    }
    return jsonResponse({ detail: 'yok' }, 404)
  })

  renderAt('/')
  await screen.findByRole('heading', { name: 'Pilot programına başvurun' })
  expect(screen.queryByRole('link', { name: /GitHub'da inceleyin/i })).toBeNull()

  fireEvent.change(screen.getByLabelText(/Ad soyad/i), { target: { value: 'Ayşe Demir' } })
  fireEvent.change(screen.getByLabelText(/İş e-postası/i), {
    target: { value: 'ayse@ornek.example' },
  })
  fireEvent.change(screen.getByLabelText(/^Şirket \*/i), { target: { value: 'Örnek Makina A.Ş.' } })
  fireEvent.change(screen.getByLabelText(/Kısa not/i), {
    target: { value: 'Satın alma ekibi için denemek istiyoruz.' },
  })

  // Onay kutusu işaretlenmeden gönderilmez
  fireEvent.click(screen.getByRole('button', { name: 'Başvuruyu gönder' }))
  expect(await screen.findByText(/aydınlatma metnini onaylamanız gerekir/i)).toBeDefined()
  expect(postCalls).toHaveLength(0)

  // Onay kutusu işaretlenince gönderilir ve teşekkür mesajı görünür
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(screen.getByRole('button', { name: 'Başvuruyu gönder' }))
  expect(await screen.findByText(/Başvurunuz alındı/i)).toBeDefined()
  expect(screen.getByText(/En kısa sürede dönüş yapılacaktır/i)).toBeDefined()
  expect(postCalls).toHaveLength(1)
})

test('public_site kapalıyken oturumsuz ziyaretçiyi giriş sayfasına yönlendirir', async () => {
  mockFetch((url) => {
    const path = url.split('?')[0]
    if (path === '/api/auth/me') return jsonResponse({ detail: 'Giriş gerekli' }, 401)
    if (path === '/api/auth/config') {
      return jsonResponse({ demo_mode: false, demo_accounts: false, public_site: false })
    }
    return jsonResponse({ detail: 'yok' }, 404)
  })

  renderAt('/')
  expect(await screen.findByRole('heading', { name: 'Giriş yap' })).toBeDefined()
})

test('/kvkk sayfası şablon uyarısını ve boş ayarlarda [Doldurulmalı] yer tutucusunu gösterir', async () => {
  mockFetch((url) => {
    if (url.split('?')[0] === '/api/auth/config') {
      return jsonResponse({
        demo_mode: false,
        demo_accounts: false,
        public_site: true,
        repo_url: '',
        data_controller_name: '',
        contact_email: '',
      })
    }
    return jsonResponse({ detail: 'yok' }, 404)
  })

  renderAt('/kvkk')
  expect(
    await screen.findByText(/Bu metin bir şablondur; yayınlamadan önce hukuki olarak gözden geçirilmelidir/i),
  ).toBeDefined()
  expect(screen.getAllByText('[Doldurulmalı]').length).toBeGreaterThanOrEqual(2)
})

test('yönetici pilot başvurularını listeler, durumunu değiştirir ve KVKK kapsamında siler', async () => {
  let apps = [
    {
      id: 'app-1',
      full_name: 'Ayşe Demir',
      work_email: 'ayse@ornek.example',
      company: 'Örnek Makina A.Ş.',
      role: 'Operasyon Müdürü',
      company_size: '51-250',
      note: 'Pilot deneme talebi',
      consent_text_version: 'kvkk-v1',
      status: 'new',
      created_at: '2026-12-01T10:00:00Z',
    },
  ]

  mockFetch(async (url, init) => {
    const path = url.split('?')[0]
    if (path === '/api/auth/me') {
      return jsonResponse({
        email: 'yonetici@atlas-endustri.example',
        name: 'Demo Yönetici',
        role: 'admin',
        departments: [],
      })
    }
    if (path === '/api/counts') {
      return jsonResponse({ all: 0, needs_review: 0, awaiting_approval: 0, departments: [] })
    }
    if (path === '/api/settings/company') {
      return jsonResponse({
        name: 'Atlas Endüstri A.Ş.',
        short_name: 'Atlas',
        description: '',
        internal_domains: [],
        config_version: 1,
      })
    }
    if (path === '/api/pilot-applications' && (!init?.method || init.method === 'GET')) {
      return jsonResponse({ items: apps, total: apps.length })
    }
    if (path === '/api/pilot-applications/app-1' && init?.method === 'PATCH') {
      const body = JSON.parse(String(init.body)) as { status: string }
      apps = apps.map((a) => (a.id === 'app-1' ? { ...a, status: body.status } : a))
      return jsonResponse(apps[0])
    }
    if (path === '/api/pilot-applications/app-1' && init?.method === 'DELETE') {
      apps = []
      return new Response(null, { status: 204 })
    }
    return jsonResponse({ detail: 'yok' }, 404)
  })

  renderAt('/ayarlar/pilot-basvurulari')
  expect(await screen.findByText('Ayşe Demir')).toBeDefined()
  expect(screen.getByText('Örnek Makina A.Ş.')).toBeDefined()

  // Durum güncelle
  const select = screen.getByLabelText('Ayşe Demir başvuru durumu')
  fireEvent.change(select, { target: { value: 'contacted' } })
  await waitFor(() => {
    expect((select as HTMLSelectElement).value).toBe('contacted')
  })

  // Silme (onay penceresiyle)
  fireEvent.click(screen.getByLabelText('Ayşe Demir başvurusunu sil'))
  expect(await screen.findByRole('dialog')).toBeDefined()
  fireEvent.click(screen.getByRole('button', { name: 'Kalıcı olarak sil' }))

  expect(await screen.findByText('Henüz pilot başvurusu bulunmuyor.')).toBeDefined()
})
