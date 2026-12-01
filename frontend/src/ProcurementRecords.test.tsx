import { QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { createQueryClient, routes } from './router'

const ADMIN = {
  email: 'yonetici@atlas-endustri.example',
  name: 'Demo Yönetici',
  role: 'admin' as const,
  departments: [],
}

const FINANCE = {
  email: 'finans@atlas-endustri.example',
  name: 'Finans Uzmanı',
  role: 'department_user' as const,
  departments: ['finance'],
}

const COUNTS = {
  all: 1,
  needs_review: 0,
  awaiting_approval: 0,
  departments: [
    {
      key: 'procurement',
      name: 'Satın Alma',
      description: '',
      open_count: 1,
      intents: [{ key: 'new_quote', label: 'Yeni teklif', description: '' }],
    },
  ],
}

function mockJson(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  const queryClient = createQueryClient()
  return render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

test('Satın Alma kayıtları: teklif satırları, CSV bağlantısı, taslaklar ve yanıt kopyalama', async () => {
  const writeText = vi.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator, 'clipboard', {
    value: { writeText },
    configurable: true,
  })

  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url === '/api/auth/me') return mockJson(ADMIN)
      if (url === '/api/counts') return mockJson(COUNTS)
      if (url === '/api/settings/company') return mockJson({ name: 'Atlas Endüstri A.Ş.' })
      if (url.startsWith('/api/procurement/quotes')) {
        return mockJson({
          total: 1,
          limit: 25,
          offset: 0,
          items: [
            {
              id: 'q1',
              supplier_name: 'Anadolu Makina Şti.',
              quote_no: 'AN-2026-77',
              request_no: 'SAT-2026-099',
              currency: 'TRY',
              valid_until: '2026-12-31',
              subtotal: '10000.00',
              vat: '2000.00',
              total: '12000.00',
              source_filename: 'teklif.pdf',
              issues: [],
              lines: [
                {
                  id: 'l1',
                  position: 0,
                  product_code: 'MKR-01',
                  description: 'Çelik Konveyör Makarası',
                  quantity: '10',
                  unit: 'adet',
                  unit_price: '1000.00',
                  line_total: '10000.00',
                  lead_time_days: 7,
                },
              ],
              source_email_id: 'email-1',
              source_email_subject: 'SAT-2026-099 Teklifimiz',
              source_email_from: 'satis@anadolu.example',
              approved_by: 'yonetici@atlas-endustri.example',
              approved_at: '2026-12-01T14:00:00Z',
              created_at: '2026-12-01T14:00:00Z',
            },
          ],
        })
      }
      if (url.startsWith('/api/procurement/purchase-drafts')) {
        return mockJson({
          total: 1,
          limit: 25,
          offset: 0,
          items: [
            {
              id: 'd1',
              request_no: 'SAT-2026-099',
              currency: 'TRY',
              total: '10000.00',
              selected_suppliers: ['Anadolu Makina Şti.'],
              lines: [
                {
                  product_code: 'MKR-01',
                  description: 'Çelik Konveyör Makarası',
                  quantity: '10',
                  unit: 'adet',
                  chosen: { supplier: 'Anadolu Makina Şti.' },
                  line_total_try: '10000.00',
                },
              ],
              reasoning: 'En düşük toplam tutar.',
              source_email_id: 'email-1',
              source_email_subject: 'SAT-2026-099 Teklifimiz',
              source_email_from: 'satis@anadolu.example',
              approved_by: 'yonetici@atlas-endustri.example',
              approved_at: '2026-12-01T14:05:00Z',
              created_at: '2026-12-01T14:05:00Z',
            },
          ],
        })
      }
      if (url.startsWith('/api/procurement/replies')) {
        return mockJson({
          total: 1,
          limit: 25,
          offset: 0,
          items: [
            {
              id: 'r1',
              kind: 'order_status_inquiry',
              to_addr: 'satis@anadolu.example',
              subject: 'Ynt: PO-2026-0902',
              body: 'Merhaba, siparişiniz sevk edildi.',
              priority: 'normal',
              source_email_id: 'email-2',
              source_email_subject: 'PO-2026-0902 durumu',
              source_email_from: 'satis@anadolu.example',
              approved_by: 'yonetici@atlas-endustri.example',
              approved_at: '2026-12-01T14:10:00Z',
              created_at: '2026-12-01T14:10:00Z',
              outbound: {
                id: 'ob1',
                status: 'sent',
                mode: 'test',
                actual_recipients: ['qa@atlas.example'],
                attempts: 1,
                last_error: null,
                sent_at: '2026-12-01T14:11:00Z',
              },
            },
          ],
        })
      }
      return mockJson({ items: [], total: 0, limit: 25, offset: 0 })
    }),
  )

  renderAt('/departman/procurement/kayitlar')

  // Menüde Satın Alma altında Kayıtlar
  expect(await screen.findByText('Anadolu Makina Şti.')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Kayıtlar' })).toBeTruthy()

  // Kaynak e-posta bağlantısı ve CSV indirme bağlantısı
  const emailLink = screen.getByRole('link', { name: /SAT-2026-099 Teklifimiz/i })
  expect(emailLink.getAttribute('href')).toBe('/eposta/email-1')
  const csvLink = screen.getByRole('link', { name: /CSV indir/i })
  expect(csvLink.getAttribute('href')).toContain('/api/procurement/quotes?format=csv')

  // Teklif satırlarını aç
  fireEvent.click(screen.getByRole('button', { name: '1' }))
  expect(await screen.findByText('Çelik Konveyör Makarası')).toBeTruthy()

  // Satın alma taslakları sekmesi
  fireEvent.click(screen.getByRole('tab', { name: 'Satın alma taslakları' }))
  expect(await screen.findByText('SAT-2026-099')).toBeTruthy()

  // Yanıtlar sekmesi: gönderim durumu + Metni kopyala
  fireEvent.click(screen.getByRole('tab', { name: 'Yanıtlar' }))
  expect(await screen.findByText('Ynt: PO-2026-0902')).toBeTruthy()
  expect(screen.getByText(/Gönderildi/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: /Metni kopyala/i }))
  await waitFor(() => expect(writeText).toHaveBeenCalledWith('Merhaba, siparişiniz sevk edildi.'))
})

test('Satın Alma dışındaki departman kullanıcısı kayıtları göremez', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url === '/api/auth/me') return mockJson(FINANCE)
      if (url === '/api/counts')
        return mockJson({ ...COUNTS, departments: [{ key: 'finance', name: 'Finans', description: '', open_count: 0, intents: [] }] })
      return mockJson({})
    }),
  )

  renderAt('/departman/procurement/kayitlar')
  expect(
    await screen.findByText(
      'Bu kayıtları yalnızca yöneticiler ve Satın Alma kullanıcıları görebilir.',
    ),
  ).toBeTruthy()
})
