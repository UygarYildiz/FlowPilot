import { QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { createQueryClient, routes } from './router'

function respond(map: Record<string, { status: number; body?: unknown }>) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = input.split('?')[0]
      const hit = map[path] ?? { status: 404, body: { detail: 'yok' } }
      return new Response(hit.body === undefined ? null : JSON.stringify(hit.body), { status: hit.status })
    }),
  )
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

test('giriş yapılmamışsa giriş sayfasına yönlendirir', async () => {
  respond({ '/api/auth/me': { status: 401, body: { detail: 'Giriş yapmanız gerekiyor.' } } })
  renderAt('/')
  expect(await screen.findByRole('heading', { name: 'Giriş yap' })).toBeDefined()
})

test('gelen kutusunu ve inceleme rozetini gösterir', async () => {
  respond({
    '/api/auth/me': {
      status: 200,
      body: { email: 'yonetici@atlas-endustri.example', name: 'Demo Yönetici', role: 'admin', departments: [] },
    },
    '/api/counts': {
      status: 200,
      body: {
        all: 1,
        needs_review: 1,
        departments: [
          {
            key: 'procurement',
            name: 'Satın Alma',
            description: '',
            open_count: 0,
            intents: [{ key: 'new_quote', label: 'Yeni teklif', description: '' }],
          },
        ],
      },
    },
    '/api/emails': {
      status: 200,
      body: {
        total: 1,
        items: [
          {
            id: 'e1',
            from_addr: 'satis@ozkanrulman.example',
            subject: 'Fiyat teklifimiz',
            snippet: 'Teklifimiz ektedir',
            received_at: '2026-11-19T09:00:00Z',
            status: 'needs_review',
            attachment_count: 1,
            routes: [
              {
                id: 'r1',
                department: 'procurement',
                intent: 'new_quote',
                priority: 'normal',
                confidence: 0.6,
                suggested_action: '',
                origin: 'ai',
                status: 'open',
                done_by: null,
                done_at: null,
              },
            ],
          },
        ],
      },
    },
  })
  renderAt('/')
  expect((await screen.findAllByText('Fiyat teklifimiz')).length).toBeGreaterThan(0)
  expect(screen.getAllByText('Yeni teklif').length).toBeGreaterThan(0)
  expect(screen.getAllByText('İnceleme gerekli').length).toBeGreaterThan(0)
  expect(screen.getByText('İnceleme bekleyenler')).toBeDefined()
})

const ADMIN = {
  status: 200,
  body: { email: 'yonetici@atlas-endustri.example', name: 'Demo Yönetici', role: 'admin', departments: [] },
}
const COUNTS = {
  status: 200,
  body: { all: 1, needs_review: 0, awaiting_approval: 1, departments: [] },
}

test('e-posta sayfası bekleyen öneriyi onay ve ret düğmeleriyle gösterir', async () => {
  respond({
    '/api/auth/me': ADMIN,
    '/api/counts': COUNTS,
    '/api/emails/e1': {
      status: 200,
      body: {
        id: 'e1',
        message_id: '<e1@x>',
        source: 'seed',
        from_addr: 'satis@ozkanrulman.example',
        to_addrs: [],
        cc_addrs: [],
        subject: 'Fiyat teklifimiz',
        body_text: 'Teklifimiz ektedir.',
        received_at: '2026-11-19T09:00:00Z',
        status: 'awaiting_approval',
        attachments: [],
        current_decision: null,
        previous_decisions: [],
        agent_runs: [],
        proposals: [
          {
            id: 'p1',
            department: 'procurement',
            type: 'save_quote',
            type_label: 'Teklifi kaydet',
            summary: 'Özkan Rulman teklifi: 1.250 TL',
            payload: { supplier: 'Özkan Rulman', total: 1250 },
            status: 'pending',
            requires_approval: true,
            created_at: '2026-11-19T09:01:00Z',
            decided_by: null,
            decided_at: null,
            reason: null,
            executed_at: null,
            attempts: 0,
            result: null,
            error: null,
            current: true,
          },
        ],
        events: [],
      },
    },
  })
  renderAt('/eposta/e1')
  expect(await screen.findByText('Özkan Rulman teklifi: 1.250 TL')).toBeDefined()
  expect(screen.getByRole('button', { name: 'Onayla ve uygula' })).toBeDefined()
  expect(screen.getByRole('button', { name: 'Reddet' })).toBeDefined()
  expect(screen.getAllByText('Onay bekliyor').length).toBeGreaterThan(0)
})

test('denetim kaydı olayları okunur adlarla listeler', async () => {
  respond({
    '/api/auth/me': ADMIN,
    '/api/counts': COUNTS,
    '/api/audit': {
      status: 200,
      body: {
        total: 1,
        items: [
          {
            id: 7,
            at: '2026-11-19T09:05:00Z',
            actor: 'user:satinalma@atlas-endustri.example',
            action: 'proposal.rejected',
            entity_type: 'email',
            entity_id: 'e1',
            email_subject: 'Fiyat teklifimiz',
            data: { reason: 'Eski teklif' },
          },
        ],
      },
    },
  })
  renderAt('/denetim')
  expect(await screen.findByText('Öneri reddedildi')).toBeDefined()
  expect(screen.getByRole('link', { name: 'Fiyat teklifimiz' })).toBeDefined()
  expect(screen.getByText('“Eski teklif”')).toBeDefined()
  expect(screen.getByText('satinalma@atlas-endustri.example')).toBeDefined()
})

const COUNTS_WITH_PROCUREMENT = {
  status: 200,
  body: {
    all: 1,
    needs_review: 0,
    awaiting_approval: 0,
    departments: [{ key: 'procurement', name: 'Satın Alma', description: '', open_count: 1, intents: [] }],
  },
}

function emailDetailBody(overrides: Record<string, unknown>) {
  return {
    id: 'e2',
    message_id: '<e2@x>',
    source: 'seed',
    from_addr: 'satis@ozkanrulman.example',
    to_addrs: [],
    cc_addrs: [],
    subject: 'Teklif hk.',
    body_text: 'Merhaba.',
    received_at: '2026-11-26T10:00:00Z',
    status: 'routed',
    parse_problem: null,
    attachments: [],
    current_decision: null,
    previous_decisions: [],
    agent_runs: [],
    proposals: [],
    events: [],
    ...overrides,
  }
}

test('0 önerili ajan çalışmasında notu ve geçmişteki agent.ran notunu gösterir', async () => {
  respond({
    '/api/auth/me': ADMIN,
    '/api/counts': COUNTS_WITH_PROCUREMENT,
    '/api/emails/e2': {
      status: 200,
      body: emailDetailBody({
        agent_runs: [
          {
            id: 'run1',
            department: 'procurement',
            status: 'succeeded',
            attempts: 1,
            error: null,
            note: 'aynen tekrar teklif atlandı',
            started_at: '2026-11-26T10:00:05Z',
            finished_at: '2026-11-26T10:00:08Z',
          },
        ],
        events: [
          {
            at: '2026-11-26T10:00:08Z',
            actor: 'agent:procurement',
            action: 'agent.ran',
            data: { proposals: 0, note: 'aynen tekrar teklif atlandı' },
          },
        ],
      }),
    },
  })
  renderAt('/eposta/e2')
  expect(await screen.findByText('Ajan öneri üretmedi: aynen tekrar teklif atlandı')).toBeDefined()
  expect(screen.getByText('Ajan e-postayı inceledi')).toBeDefined()
  expect(screen.getByText('“aynen tekrar teklif atlandı”')).toBeDefined()
})

test('0 önerili ajan çalışmasında not yoksa sade mesaj gösterir', async () => {
  respond({
    '/api/auth/me': ADMIN,
    '/api/counts': COUNTS_WITH_PROCUREMENT,
    '/api/emails/e2': {
      status: 200,
      body: emailDetailBody({
        agent_runs: [
          {
            id: 'run2',
            department: 'procurement',
            status: 'succeeded',
            attempts: 1,
            error: null,
            note: null,
            started_at: '2026-11-26T10:00:05Z',
            finished_at: '2026-11-26T10:00:08Z',
          },
        ],
      }),
    },
  })
  renderAt('/eposta/e2')
  expect(await screen.findByText('Ajan öneri üretmedi')).toBeDefined()
})

test('önerili ajan çalışmasında not varsa küçük açıklama olarak gösterir', async () => {
  respond({
    '/api/auth/me': ADMIN,
    '/api/counts': COUNTS_WITH_PROCUREMENT,
    '/api/emails/e2': {
      status: 200,
      body: emailDetailBody({
        status: 'awaiting_approval',
        agent_runs: [
          {
            id: 'run3',
            department: 'procurement',
            status: 'succeeded',
            attempts: 1,
            error: null,
            note: 'revizyon uyarısı eklendi',
            started_at: '2026-11-26T10:00:05Z',
            finished_at: '2026-11-26T10:00:08Z',
          },
        ],
        proposals: [
          {
            id: 'p2',
            department: 'procurement',
            type: 'record_quote',
            type_label: 'Teklifi kaydet',
            summary: 'Özkan Rulman teklifi',
            payload: { supplier: 'Özkan Rulman' },
            status: 'pending',
            requires_approval: true,
            created_at: '2026-11-26T10:00:08Z',
            decided_by: null,
            decided_at: null,
            reason: null,
            executed_at: null,
            attempts: 0,
            result: null,
            error: null,
            current: true,
          },
        ],
      }),
    },
  })
  renderAt('/eposta/e2')
  expect(await screen.findByText('revizyon uyarısı eklendi')).toBeDefined()
  expect(screen.getByText('Özkan Rulman teklifi')).toBeDefined()
})

test('ayrıştırılamayan e-postada uyarı, ham ek bağlantısı ve boş gövde bilgisini gösterir', async () => {
  respond({
    '/api/auth/me': ADMIN,
    '/api/counts': COUNTS_WITH_PROCUREMENT,
    '/api/emails/e2': {
      status: 200,
      body: emailDetailBody({
        status: 'needs_review',
        body_text: '',
        parse_problem: 'LookupError: unknown encoding x-mac-turkish',
        attachments: [
          {
            id: 'att1',
            filename: 'ham-eposta.eml',
            mime: 'message/rfc822',
            size: 2048,
            parse_status: 'unsupported',
            parse_error: null,
            text_preview: null,
            text_truncated: false,
          },
        ],
      }),
    },
  })
  renderAt('/eposta/e2')
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toContain('E-posta tam okunamadı')
  expect(alert.textContent).toContain('LookupError: unknown encoding x-mac-turkish')
  const links = screen.getAllByRole('link', { name: 'ham-eposta.eml' })
  expect(links.length).toBeGreaterThanOrEqual(1)
  expect(links[0].getAttribute('href')).toBe('/api/emails/e2/attachments/att1')
  expect(screen.getByText('(gövde boş)')).toBeDefined()
})

test('kısmi ayrıştırmada email.received olayında parse_warnings uyarısını gösterir', async () => {
  respond({
    '/api/auth/me': ADMIN,
    '/api/counts': COUNTS_WITH_PROCUREMENT,
    '/api/emails/e2': {
      status: 200,
      body: emailDetailBody({
        events: [
          {
            at: '2026-11-26T10:00:00Z',
            actor: 'system',
            action: 'email.received',
            data: { source: 'imap', parse_warnings: ['body: unknown-8bit replace'] },
          },
        ],
      }),
    },
  })
  renderAt('/eposta/e2')
  expect(await screen.findByText('E-posta alındı')).toBeDefined()
  expect(screen.getByText('Bazı karakterler okunamadı')).toBeDefined()
})

test('demo modunda yöneticiye sıfırlama düğmesi görünür, onaylanınca sıfırlar ve ana sayfaya döner', async () => {
  const fetchMock = vi.fn(async (input: string) => {
    const path = input.split('?')[0]
    if (path === '/api/auth/me') {
      return new Response(
        JSON.stringify({
          email: 'yonetici@atlas-endustri.example',
          name: 'Demo Yönetici',
          role: 'admin',
          departments: [],
          demo_mode: true,
        }),
        { status: 200 },
      )
    }
    if (path === '/api/counts') {
      return new Response(JSON.stringify(COUNTS.body), { status: 200 })
    }
    if (path === '/api/audit') {
      return new Response(JSON.stringify({ total: 0, items: [] }), { status: 200 })
    }
    if (path === '/api/emails') {
      return new Response(JSON.stringify({ total: 0, items: [] }), { status: 200 })
    }
    if (path === '/api/demo/reset') {
      return new Response(JSON.stringify({ emails: 56, proposals: 12 }), { status: 200 })
    }
    return new Response(JSON.stringify({ detail: 'yok' }), { status: 404 })
  })
  vi.stubGlobal('fetch', fetchMock)

  renderAt('/denetim')
  const trigger = await screen.findByRole('button', { name: 'Demo verisini sıfırla' })
  fireEvent.click(trigger)

  const dialog = await screen.findByRole('dialog')
  expect(dialog.textContent).toContain('Hesaplar silinmez.')

  fireEvent.click(screen.getByRole('button', { name: 'Sıfırla' }))

  expect(await screen.findByRole('status')).toBeDefined()
  expect(screen.getByRole('status').textContent).toContain('56 e-posta, 12 öneri')
  expect(await screen.findByRole('heading', { name: 'Tüm e-postalar' })).toBeDefined()
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith('/api/demo/reset', expect.objectContaining({ method: 'POST' }))
  })
})

test('demo modu kapalıyken veya departman kullanıcısına sıfırlama düğmesi görünmez', async () => {
  respond({
    '/api/auth/me': {
      status: 200,
      body: {
        email: 'satinalma@atlas-endustri.example',
        name: 'Satın Alma',
        role: 'department_user',
        departments: ['procurement'],
        demo_mode: true,
      },
    },
    '/api/counts': COUNTS_WITH_PROCUREMENT,
    '/api/emails': { status: 200, body: { total: 0, items: [] } },
  })
  renderAt('/')
  expect(await screen.findByRole('heading', { name: 'Tüm e-postalar' })).toBeDefined()
  expect(screen.queryByRole('button', { name: 'Demo verisini sıfırla' })).toBeNull()
})

test('demo sıfırlama başarısız olursa onay penceresinde Türkçe hata gösterir', async () => {
  respond({
    '/api/auth/me': {
      status: 200,
      body: {
        email: 'yonetici@atlas-endustri.example',
        name: 'Demo Yönetici',
        role: 'admin',
        departments: [],
        demo_mode: true,
      },
    },
    '/api/counts': COUNTS,
    '/api/emails': { status: 200, body: { total: 0, items: [] } },
    '/api/demo/reset': { status: 500, body: { detail: 'Veritabanı meşgul.' } },
  })
  renderAt('/')
  fireEvent.click(await screen.findByRole('button', { name: 'Demo verisini sıfırla' }))
  fireEvent.click(screen.getByRole('button', { name: 'Sıfırla' }))

  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toContain('Veritabanı meşgul.')
})

test('giriş sayfası demo_accounts açıkken demo hesaplarını gösterir', async () => {
  respond({
    '/api/auth/config': { status: 200, body: { demo_mode: true, demo_accounts: true } },
  })
  renderAt('/giris')
  expect(await screen.findByText('Demo hesapları')).toBeDefined()
  fireEvent.click(screen.getByRole('button', { name: /Yönetici/ }))
  const emailInput = screen.getByLabelText('E-posta') as HTMLInputElement
  expect(emailInput.value).toBe('yonetici@atlas-endustri.example')
})

test('giriş sayfası demo_accounts kapalıyken veya istek başarısızsa demo hesaplarını gizler', async () => {
  respond({
    '/api/auth/config': { status: 200, body: { demo_mode: false, demo_accounts: false } },
  })
  renderAt('/giris')
  expect(await screen.findByRole('heading', { name: 'Giriş yap' })).toBeDefined()
  await waitFor(() => {
    expect(screen.queryByText('Demo hesapları')).toBeNull()
  })

  cleanup()
  respond({
    '/api/auth/config': { status: 500, body: { detail: 'hata' } },
  })
  renderAt('/giris')
  expect(await screen.findByRole('heading', { name: 'Giriş yap' })).toBeDefined()
  expect(screen.queryByText('Demo hesapları')).toBeNull()
})
