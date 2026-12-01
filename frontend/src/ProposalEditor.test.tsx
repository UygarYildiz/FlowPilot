import { QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import type { EmailDetail, Proposal } from './lib/api'
import { createQueryClient, routes } from './router'

const ADMIN = {
  email: 'yonetici@atlas-endustri.example',
  name: 'Demo Yönetici',
  role: 'admin' as const,
  departments: [],
}

const COUNTS = {
  all: 1,
  needs_review: 0,
  awaiting_approval: 1,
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

function makeEmail(proposal: Proposal, events: EmailDetail['events'] = []): EmailDetail {
  return {
    id: 'e1',
    message_id: '<e1@x>',
    source: 'seed',
    from_addr: 'satis@tedarikci.example',
    to_addrs: ['satinalma@atlas-endustri.example'],
    cc_addrs: [],
    subject: 'Test konusu',
    body_text: 'Test gövdesi',
    received_at: '2026-11-19T09:00:00Z',
    status: 'awaiting_approval',
    parse_problem: null,
    attachments: [],
    current_decision: {
      id: 'd1',
      created_at: '2026-11-19T09:00:01Z',
      model: 'subq',
      prompt_version: 'v2',
      reasoning: '',
      needs_review: false,
      review_reason: null,
      routes: [],
    },
    previous_decisions: [],
    agent_runs: [],
    proposals: [proposal],
    events,
  }
}

function baseProposal(type: string, typeLabel: string, payload: Record<string, unknown>): Proposal {
  return {
    id: 'p1',
    department: 'procurement',
    type,
    type_label: typeLabel,
    summary: 'İlk özet',
    payload,
    original_payload: null,
    version: 1,
    edited_by: null,
    edited_at: null,
    status: 'pending',
    requires_approval: true,
    created_at: '2026-11-19T09:00:02Z',
    decided_by: null,
    decided_at: null,
    reason: null,
    executed_at: null,
    attempts: 0,
    result: null,
    error: null,
    current: true,
  }
}

function stubApi(
  initialProposal: Proposal,
  onPatch?: (payload: Record<string, unknown>) => Proposal,
) {
  const patches: Record<string, unknown>[] = []
  let current = initialProposal
  let events: EmailDetail['events'] = []

  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const path = input.split('?')[0]
      if (path === '/api/auth/me') return new Response(JSON.stringify(ADMIN), { status: 200 })
      if (path === '/api/counts') return new Response(JSON.stringify(COUNTS), { status: 200 })
      if (path === '/api/emails/e1') {
        return new Response(JSON.stringify(makeEmail(current, events)), { status: 200 })
      }
      if (path === '/api/proposals/p1' && init?.method === 'PATCH') {
        const parsed = JSON.parse(String(init.body)) as { payload: Record<string, unknown> }
        patches.push(parsed.payload)
        current = onPatch
          ? onPatch(parsed.payload)
          : {
              ...current,
              original_payload: current.original_payload ?? current.payload,
              payload: parsed.payload,
              edited_by: 'user:yonetici@atlas-endustri.example',
              edited_at: '2026-12-01T14:30:00Z',
            }
        events = [
          {
            at: '2026-12-01T14:30:00Z',
            actor: 'user:yonetici@atlas-endustri.example',
            action: 'proposal.edited',
            data: { changed_fields: ['subject', 'body'] },
          },
        ]
        return new Response(JSON.stringify(makeEmail(current, events)), { status: 200 })
      }
      return new Response(JSON.stringify({ detail: 'yok' }), { status: 404 })
    }),
  )
  return patches
}

function renderEmailPage() {
  const router = createMemoryRouter(routes, { initialEntries: ['/eposta/e1'] })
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

test('reply_draft düzenlenir, Düzenlendi rozeti ve ajanın ilk hâli gösterilir', async () => {
  const prop = baseProposal('reply_draft', 'Yanıt taslağı', {
    kind: 'order_status_inquiry',
    to: 'satis@tedarikci.example',
    subject: 'Ynt: PO-1',
    body: 'Ajanın yazdığı ilk metin.',
    summary: 'Özet',
    priority: 'normal',
    priority_reason: 'Rutin',
    references: [],
    records: [],
    issues: [],
  })
  const patches = stubApi(prop)
  renderEmailPage()

  fireEvent.click(await screen.findByRole('button', { name: 'Düzenle' }))
  fireEvent.change(screen.getByLabelText('Konu'), { target: { value: 'Ynt: PO-1 (Güncel)' } })
  fireEvent.change(screen.getByLabelText('Taslak metni'), {
    target: { value: 'İnsanın düzenlediği metin.' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Kaydet' }))

  await waitFor(() => expect(patches).toHaveLength(1))
  expect(patches[0].subject).toBe('Ynt: PO-1 (Güncel)')
  expect(patches[0].body).toBe('İnsanın düzenlediği metin.')

  expect(await screen.findByText('Düzenlendi')).toBeDefined()
  expect(screen.getByText('Öneri düzenlendi')).toBeDefined()

  fireEvent.click(screen.getByRole('button', { name: 'Ajanın ilk hâlini göster' }))
  expect(screen.getByText('Ajanın yazdığı ilk metin.')).toBeDefined()
})

test('create_purchase_request kalem ekleyip silerek ve başlık alanlarını düzenleyerek kaydeder', async () => {
  const prop = baseProposal('create_purchase_request', 'Satın alma talebi oluştur', {
    requester: 'Mert',
    department: 'Bakım',
    cost_center: 'MM-10',
    needed_by: '2026-12-20',
    reason: 'Hat 3 bakımı',
    items: [{ product_code: 'RUL-6205', description: 'Rulman', quantity: 4, unit: 'adet' }],
    issues: [],
  })
  const patches = stubApi(prop)
  renderEmailPage()

  fireEvent.click(await screen.findByRole('button', { name: 'Düzenle' }))
  fireEvent.change(screen.getByLabelText('Masraf merkezi'), { target: { value: 'MM-25' } })
  fireEvent.click(screen.getByRole('button', { name: 'Kalem ekle' }))
  fireEvent.click(screen.getByRole('button', { name: '1. kalemi sil' }))
  fireEvent.change(screen.getByLabelText('Kod'), { target: { value: 'FLT-01' } })
  fireEvent.change(screen.getByLabelText('Ürün'), { target: { value: 'Filtre' } })
  fireEvent.change(screen.getByLabelText('Miktar'), { target: { value: '6' } })
  fireEvent.click(screen.getByRole('button', { name: 'Kaydet' }))

  await waitFor(() => expect(patches).toHaveLength(1))
  expect(patches[0].cost_center).toBe('MM-25')
  expect(patches[0].items).toEqual([
    { product_code: 'FLT-01', description: 'Filtre', quantity: 6, unit: 'adet' },
  ])
})

test('record_quote başlık ve satır alanlarını düzenler', async () => {
  const prop = baseProposal('record_quote', 'Teklifi kaydet', {
    source_filename: 'teklif.pdf',
    supplier: 'Özkan Rulman',
    quote_no: 'TK-1',
    request_no: 'SAT-2026-031',
    currency: 'TRY',
    valid_until: '2026-12-30',
    subtotal: '900.00',
    vat: '180.00',
    total: '1080.00',
    lines: [
      {
        product_code: 'RUL-6205',
        description: 'Rulman',
        quantity: '10',
        unit: 'adet',
        unit_price: '100.00',
        line_total: '900.00',
        lead_time_days: 5,
      },
    ],
    issues: [],
  })
  const patches = stubApi(prop)
  renderEmailPage()

  fireEvent.click(await screen.findByRole('button', { name: 'Düzenle' }))
  fireEvent.change(screen.getByLabelText('Tutar (1)'), { target: { value: '1000' } })
  fireEvent.change(screen.getByLabelText('Genel toplam'), { target: { value: '1200' } })
  fireEvent.click(screen.getByRole('button', { name: 'Kaydet' }))

  await waitFor(() => expect(patches).toHaveLength(1))
  expect(patches[0].total).toBe('1200')
  expect((patches[0].lines as Record<string, unknown>[])[0].line_total).toBe('1000')
})

test('update_supplier_prices satır başına yeni fiyatı düzenler', async () => {
  const prop = baseProposal('update_supplier_prices', 'Tedarikçi fiyatlarını güncelle', {
    source_filename: 'fiyat.csv',
    supplier: 'Kaya Hidrolik',
    currency: 'TRY',
    valid_from: '2026-12-01',
    items: [
      {
        product_code: 'RUL-6205',
        description: 'Rulman',
        unit: 'adet',
        new_price: '110.00',
        previous_price: '100.00',
        previous_source: 'kayıtlı fiyat',
        change_pct: '10.0',
      },
    ],
    issues: [],
  })
  const patches = stubApi(prop)
  renderEmailPage()

  fireEvent.click(await screen.findByRole('button', { name: 'Düzenle' }))
  fireEvent.change(screen.getByLabelText('Yeni fiyat (RUL-6205)'), { target: { value: '125' } })
  fireEvent.click(screen.getByRole('button', { name: 'Kaydet' }))

  await waitFor(() => expect(patches).toHaveLength(1))
  expect((patches[0].items as Record<string, unknown>[])[0].new_price).toBe('125')
})

test('purchase_draft kalem başına seçilen tedarikçiyi değiştirir', async () => {
  const offerA = {
    supplier: 'Anadolu Endüstri',
    quote_no: 'TK-1',
    currency: 'TRY',
    unit_price: '100.00',
    unit_price_try: '100.00',
    lead_time_days: 10,
    valid_until: '2026-12-30',
  }
  const offerB = {
    supplier: 'Özkan Rulman',
    quote_no: 'TK-2',
    currency: 'TRY',
    unit_price: '125.00',
    unit_price_try: '125.00',
    lead_time_days: 2,
    valid_until: '2026-12-30',
  }
  const prop = baseProposal('purchase_draft', 'Satın alma taslağı', {
    request_no: 'SAT-2026-031',
    currency: 'TRY',
    lines: [
      {
        product_code: 'RUL-6205',
        description: 'Rulman',
        quantity: '10',
        unit: 'adet',
        chosen: offerA,
        line_total_try: '1000.00',
        alternatives: [offerB],
      },
    ],
    total: '1000.00',
    reasoning: 'Anadolu en ucuz.',
    fx_note: 'Sabit demo kuru.',
  })
  const patches = stubApi(prop)
  renderEmailPage()

  fireEvent.click(await screen.findByRole('button', { name: 'Düzenle' }))
  const select = screen.getByLabelText('Seçilen tedarikçi (RUL-6205)')
  fireEvent.change(select, { target: { value: 'Özkan Rulman|TK-2|125.00' } })
  fireEvent.click(screen.getByRole('button', { name: 'Kaydet' }))

  await waitFor(() => expect(patches).toHaveLength(1))
  const line = (patches[0].lines as Record<string, unknown>[])[0]
  expect((line.chosen as { supplier: string }).supplier).toBe('Özkan Rulman')
  expect((line.alternatives as { supplier: string }[])[0].supplier).toBe('Anadolu Endüstri')
})

test('eski sürümle onay 409 döndüğünde mesajı gösterir ve güncel öneriyi yeniler', async () => {
  const stale = baseProposal('reply_draft', 'Yanıt taslağı', {
    kind: 'order_status_inquiry',
    to: 'satis@tedarikci.example',
    subject: 'Ynt: PO-1',
    body: 'Eski metin.',
    summary: 'Özet',
    priority: 'normal',
    priority_reason: 'Rutin',
    references: [],
    records: [],
    issues: [],
  })
  const fresh: Proposal = {
    ...stale,
    version: 2,
    payload: { ...stale.payload, body: 'Başka kullanıcının güncellediği metin.' },
    original_payload: stale.payload,
    edited_by: 'user:satinalma@atlas-endustri.example',
    edited_at: '2026-12-01T14:40:00Z',
  }

  let emailFetches = 0
  let approveBody: unknown = null
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const path = input.split('?')[0]
      if (path === '/api/auth/me') return new Response(JSON.stringify(ADMIN), { status: 200 })
      if (path === '/api/counts') return new Response(JSON.stringify(COUNTS), { status: 200 })
      if (path === '/api/emails/e1') {
        emailFetches += 1
        return new Response(JSON.stringify(makeEmail(emailFetches === 1 ? stale : fresh)), {
          status: 200,
        })
      }
      if (path === '/api/proposals/p1/approve' && init?.method === 'POST') {
        approveBody = JSON.parse(String(init.body))
        return new Response(
          JSON.stringify({ detail: 'Öneri siz incelerken değişti; güncel hâlini gözden geçirin.' }),
          { status: 409 },
        )
      }
      return new Response(JSON.stringify({ detail: 'yok' }), { status: 404 })
    }),
  )

  renderEmailPage()
  expect(await screen.findByText('Eski metin.')).toBeDefined()
  fireEvent.click(screen.getByRole('button', { name: 'Onayla ve uygula' }))

  await waitFor(() => expect(approveBody).toEqual({ expected_version: 1 }))
  expect(
    await screen.findByText('Öneri siz incelerken değişti; güncel hâlini gözden geçirin.'),
  ).toBeDefined()
  expect(await screen.findByText('Başka kullanıcının güncellediği metin.')).toBeDefined()
})

test('test kipinde yanıt taslağı onayında onay penceresi alıcıyı gösterir ve onaylar', async () => {
  const testUser = {
    ...ADMIN,
    outbound_mode: 'test' as const,
    outbound_test_recipient: 'qa@atlas-endustri.example',
  }
  const prop = baseProposal('reply_draft', 'Yanıt taslağı', {
    kind: 'order_status_inquiry',
    to: 'satis@tedarikci.example',
    subject: 'Ynt: PO-1',
    body: 'Siparişiniz hazır.',
    summary: 'Özet',
    priority: 'normal',
    priority_reason: 'Rutin',
    references: [],
    records: [],
    issues: [],
  })
  const queuedProp: Proposal = {
    ...prop,
    status: 'executed',
    outbound: {
      id: 'out-1',
      status: 'sent',
      mode: 'test',
      to_addrs: ['satis@tedarikci.example'],
      actual_recipients: ['qa@atlas-endustri.example'],
      subject: 'Re: Ynt: PO-1',
      body: 'Siparişiniz hazır.',
      attempts: 1,
      last_error: null,
      created_at: '2026-12-01T15:00:00Z',
      sent_at: '2026-12-01T15:01:00Z',
    },
  }
  let approved = false
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const path = input.split('?')[0]
      if (path === '/api/auth/me') return new Response(JSON.stringify(testUser), { status: 200 })
      if (path === '/api/counts') return new Response(JSON.stringify(COUNTS), { status: 200 })
      if (path === '/api/emails/e1') {
        return new Response(JSON.stringify(makeEmail(approved ? queuedProp : prop)), {
          status: 200,
        })
      }
      if (path === '/api/proposals/p1/approve' && init?.method === 'POST') {
        approved = true
        return new Response(JSON.stringify(makeEmail(queuedProp)), { status: 200 })
      }
      return new Response(JSON.stringify({ detail: 'yok' }), { status: 404 })
    }),
  )

  renderEmailPage()
  expect(
    await screen.findByText(/Test kipi: onaylanan e-postalar.*qa@atlas-endustri\.example/),
  ).toBeDefined()
  fireEvent.click(screen.getByRole('button', { name: 'Onayla ve uygula' }))
  expect(
    await screen.findByText(/qa@atlas-endustri\.example adresine e-posta olarak gönderilecek/),
  ).toBeDefined()
  fireEvent.click(screen.getByRole('button', { name: 'Onayla ve gönder' }))

  expect(await screen.findByText('Gönderildi')).toBeDefined()
  fireEvent.click(screen.getByRole('button', { name: 'Gönderilen e-postayı göster' }))
  expect(screen.getByText('Re: Ynt: PO-1')).toBeDefined()
})


