import { QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import type { CompanyProfile, DepartmentManage } from './lib/api'
import { createQueryClient, routes } from './router'

const ADMIN_USER = {
  email: 'yonetici@atlas-endustri.example',
  name: 'Demo Yönetici',
  role: 'admin' as const,
  departments: [],
  demo_mode: false,
}

const DEPT_USER = {
  email: 'satinalma@atlas-endustri.example',
  name: 'Satın Alma',
  role: 'department_user' as const,
  departments: ['procurement'],
  demo_mode: false,
}

const COMPANY: CompanyProfile = {
  name: 'Atlas Endüstri A.Ş.',
  short_name: 'Atlas',
  description: 'Atlas Endüstri makine yedek parçaları üretir.',
  internal_domains: ['atlas-endustri.example'],
  config_version: 1,
  updated_at: '2026-12-01T10:00:00Z',
}

function sampleDepartments(): DepartmentManage[] {
  return [
    {
      key: 'procurement',
      name: 'Satın Alma',
      description: 'Tedarikçilerle ilişkiler ve mal/hizmet alımı süreçleri.',
      color: '#0f766e',
      position: 0,
      archived: false,
      archived_at: null,
      has_agent: true,
      warning: null,
      intents: [
        {
          key: 'new_quote',
          label: 'Yeni teklif',
          description: 'Tedarikçilerden gelen fiyat teklifleri ve ekli belgeler.',
          examples: ['SAT-2026-031 talebiniz için fiyat teklifimiz ektedir.'],
          position: 0,
          archived: false,
          archived_at: null,
          locked: true,
        },
      ],
    },
    {
      key: 'finance',
      name: 'Finans',
      description: 'Faturalar, ödemeler ve tahsilat işlemlerinin takibi.',
      color: null,
      position: 1,
      archived: false,
      archived_at: null,
      has_agent: false,
      warning: null,
      intents: [
        {
          key: 'invoice_received',
          label: 'Gelen fatura',
          description: 'Tedarikçilerden gelen e-fatura ve PDF faturalar.',
          examples: [],
          position: 0,
          archived: false,
          archived_at: null,
          locked: false,
        },
      ],
    },
  ]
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

test('kurumsal giriş kartı slogan ve sabit şirket metni içermez; demo hesapları kartın altında', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = input.split('?')[0]
      if (path === '/api/auth/config') {
        return new Response(JSON.stringify({ demo_mode: true, demo_accounts: true }), {
          status: 200,
        })
      }
      return new Response(JSON.stringify({ detail: 'yok' }), { status: 404 })
    }),
  )
  renderAt('/giris')
  expect(await screen.findByRole('heading', { name: 'Giriş yap' })).toBeDefined()
  expect(screen.getByText('Kurumsal E-posta Yönlendirme')).toBeDefined()
  expect(await screen.findByText('Demo hesapları')).toBeDefined()
  expect(screen.queryByText(/doğru masaya/i)).toBeNull()
})

test('kenar çubuğu üç grubu ve yönetici için şirket adını gösterir', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = input.split('?')[0]
      if (path === '/api/auth/me') return new Response(JSON.stringify(ADMIN_USER), { status: 200 })
      if (path === '/api/settings/company')
        return new Response(JSON.stringify(COMPANY), { status: 200 })
      if (path === '/api/counts') {
        return new Response(
          JSON.stringify({
            all: 3,
            needs_review: 1,
            awaiting_approval: 1,
            departments: [
              { key: 'procurement', name: 'Satın Alma', description: '', color: '#0f766e', intents: [], open_count: 2 },
            ],
          }),
          { status: 200 },
        )
      }
      if (path === '/api/emails') {
        return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 })
      }
      return new Response(JSON.stringify({ detail: 'yok' }), { status: 404 })
    }),
  )

  renderAt('/')
  expect(await screen.findByText('Atlas Endüstri A.Ş.')).toBeDefined()
  expect(screen.getByRole('navigation', { name: 'Gelen kutuları' })).toBeDefined()
  expect(screen.getByRole('navigation', { name: 'Departmanlar' })).toBeDefined()
  expect(screen.getByRole('navigation', { name: 'Yönetim' })).toBeDefined()
})

test('departman kullanıcısı /ayarlar/departmanlar sayfasında yetki uyarısı görür', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = input.split('?')[0]
      if (path === '/api/auth/me') return new Response(JSON.stringify(DEPT_USER), { status: 200 })
      if (path === '/api/counts') {
        return new Response(
          JSON.stringify({ all: 0, needs_review: 0, awaiting_approval: 0, departments: [] }),
          { status: 200 },
        )
      }
      return new Response(JSON.stringify({ detail: 'yetkisiz' }), { status: 403 })
    }),
  )

  renderAt('/ayarlar/departmanlar')
  expect((await screen.findByRole('alert')).textContent).toContain('yalnızca yöneticilere')
  expect(screen.queryByText('Atlas Endüstri A.Ş.')).toBeNull()
})

test('departman ekleme, doğrulama hatası, kilitli intent, ajan arşiv uyarısı ve sıralama', async () => {
  let depts = sampleDepartments()
  const calls: Array<{ method: string; path: string; body?: unknown }> = []

  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const path = input.split('?')[0]
      const method = init?.method ?? 'GET'
      const body = init?.body ? JSON.parse(String(init.body)) : undefined
      calls.push({ method, path, body })

      if (path === '/api/auth/me') return new Response(JSON.stringify(ADMIN_USER), { status: 200 })
      if (path === '/api/settings/company')
        return new Response(JSON.stringify(COMPANY), { status: 200 })
      if (path === '/api/counts') {
        return new Response(
          JSON.stringify({
            all: 0,
            needs_review: 0,
            awaiting_approval: 0,
            departments: depts
              .filter((d) => !d.archived)
              .map((d) => ({
                key: d.key,
                name: d.name,
                description: d.description,
                color: d.color,
                intents: [],
                open_count: 0,
              })),
          }),
          { status: 200 },
        )
      }
      if (path === '/api/departments' && method === 'GET') {
        return new Response(JSON.stringify({ items: depts, config_version: 2 }), { status: 200 })
      }
      if (path === '/api/departments' && method === 'POST') {
        if ((body.description as string).length < 20) {
          return new Response(
            JSON.stringify({ detail: 'Departman açıklaması en az 20 karakter olmalı.' }),
            { status: 422 },
          )
        }
        const created: DepartmentManage = {
          key: 'kalite',
          name: body.name,
          description: body.description,
          color: body.color ?? null,
          position: depts.length,
          archived: false,
          archived_at: null,
          has_agent: false,
          warning: null,
          intents: [
            {
              key: 'uygunsuzluk',
              label: body.intents[0].label,
              description: body.intents[0].description,
              examples: body.intents[0].examples ?? [],
              position: 0,
              archived: false,
              archived_at: null,
              locked: false,
            },
          ],
        }
        depts = [...depts, created]
        return new Response(JSON.stringify(created), { status: 201 })
      }
      if (path === '/api/departments/order' && method === 'PUT') {
        const orderKeys = body.keys as string[]
        depts = orderKeys.map((k, idx) => ({
          ...depts.find((d) => d.key === k)!,
          position: idx,
        }))
        return new Response(JSON.stringify({ items: depts, config_version: 3 }), { status: 200 })
      }
      if (path === '/api/departments/procurement/archive' && method === 'POST') {
        const warning =
          'Bu departmana bağlı otomatik ajan devre dışı kalır; yeni e-postalarda öneri üretmez.'
        depts = depts.map((d) =>
          d.key === 'procurement'
            ? { ...d, archived: true, archived_at: '2026-12-01T12:00:00Z', warning }
            : d,
        )
        return new Response(
          JSON.stringify(depts.find((d) => d.key === 'procurement')),
          { status: 200 },
        )
      }
      return new Response(JSON.stringify({ detail: 'yok' }), { status: 404 })
    }),
  )

  renderAt('/ayarlar/departmanlar')

  // Kilitli intent rozeti görünür ve kilitli satırda Arşivle düğmesi yoktur
  const newQuoteRow = (await screen.findByText('Yeni teklif')).closest('tr')!
  expect(within(newQuoteRow).getByText('Ajan kilitli')).toBeDefined()
  expect(within(newQuoteRow).queryByRole('button', { name: 'Arşivle' })).toBeNull()

  // Kilitsiz intent satırında Arşivle düğmesi vardır
  const invoiceRow = screen.getByText('Gelen fatura').closest('tr')!
  expect(within(invoiceRow).getByRole('button', { name: 'Arşivle' })).toBeDefined()

  // Yeni departman formu: kısa açıklamada sunucu 422 hatası gösterilir
  fireEvent.click(screen.getByRole('button', { name: 'Yeni departman' }))
  fireEvent.change(screen.getByLabelText(/Departman adı/i), { target: { value: 'Kalite' } })
  fireEvent.change(screen.getByLabelText(/Departman açıklaması/i), { target: { value: 'kısa' } })
  fireEvent.change(screen.getByLabelText(/Konu türü adı/i), { target: { value: 'Uygunsuzluk' } })
  fireEvent.change(screen.getByLabelText(/Konu türü açıklaması/i), {
    target: { value: 'Kalite kontrol uygunsuzluk bildirimleri ve raporlar.' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Oluştur' }))
  expect(await screen.findByText(/en az 20 karakter/i)).toBeDefined()

  // Geçerli açıklamayla oluşturma
  fireEvent.change(screen.getByLabelText(/Departman açıklaması/i), {
    target: { value: 'Kalite kontrol süreçleri ve uygunsuzluk takibi.' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Oluştur' }))
  expect(await screen.findByText('Departman oluşturuldu.')).toBeDefined()

  // Sıralama: Finans'ı yukarı taşı -> PUT /api/departments/order
  fireEvent.click(screen.getByRole('button', { name: 'Finans: Yukarı taşı' }))
  await waitFor(() => {
    const reorderCall = calls.find((c) => c.path === '/api/departments/order' && c.method === 'PUT')
    expect(reorderCall?.body).toEqual({ keys: ['finance', 'procurement', 'kalite'] })
  })

  // Ajanlı departmanı arşivle -> onay penceresinde ajan uyarısı görünür
  const procCard = screen.getByRole('heading', { name: 'Satın Alma' }).closest('article')!
  fireEvent.click(within(procCard).getAllByRole('button', { name: 'Arşivle' })[0])
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).getByText(/otomatik ajan devre dışı kalır/i)).toBeDefined()
  fireEvent.click(within(dialog).getByRole('button', { name: 'Arşivle' }))
  expect(await screen.findByText(/Departman arşivlendi\./i)).toBeDefined()
})
