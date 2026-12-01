// Backend API'si (backend/src/flowpilot/api/schemas.py ile aynı biçim).

export type Priority = 'low' | 'normal' | 'high' | 'urgent'
export type EmailStatus =
  | 'received'
  | 'classifying'
  | 'routed'
  | 'needs_review'
  | 'processing'
  | 'awaiting_approval'
  | 'done'

export type OutboundMode = 'off' | 'test' | 'live'
export type OutboundStatus = 'queued' | 'sending' | 'sent' | 'failed' | 'cancelled'

export interface User {
  email: string
  name: string
  role: 'admin' | 'department_user'
  departments: string[]
  demo_mode?: boolean
  outbound_mode?: OutboundMode
  outbound_test_recipient?: string
}

export interface DemoResetResult {
  emails: number
  proposals: number
}

export interface AuthConfig {
  demo_mode: boolean
  demo_accounts: boolean
  public_site?: boolean
  repo_url?: string
  data_controller_name?: string
  contact_email?: string
}

export type PilotApplicationStatus = 'new' | 'contacted' | 'closed'

export interface PilotApplication {
  id: string
  full_name: string
  work_email: string
  company: string
  role: string | null
  company_size: string
  note: string | null
  consent_text_version: string
  status: PilotApplicationStatus
  created_at: string
}

export interface PilotApplicationCreateInput {
  full_name: string
  work_email: string
  company: string
  role?: string | null
  company_size: string
  note?: string | null
  consent_accepted: boolean
  website?: string
}

export interface Intent {
  key: string
  label: string
  description: string
}

export interface Department {
  key: string
  name: string
  description: string
  color?: string | null
  intents: Intent[]
  open_count: number
}

export interface Counts {
  all: number
  needs_review: number
  awaiting_approval: number
  departments: Department[]
}

export interface Route {
  id: string
  department: string
  department_name?: string
  department_archived?: boolean
  intent: string | null
  intent_label?: string | null
  priority: Priority
  confidence: number
  suggested_action: string
  origin: 'ai' | 'manual'
  status: 'open' | 'done'
  done_by: string | null
  done_at: string | null
}

export interface EmailListItem {
  id: string
  from_addr: string
  subject: string
  snippet: string
  received_at: string
  status: EmailStatus
  attachment_count: number
  routes: Route[]
}

export interface Attachment {
  id: string
  filename: string
  mime: string
  size: number
  parse_status: 'ok' | 'unsupported' | 'failed'
  parse_error: string | null
  text_preview: string | null
  text_truncated: boolean
}

export interface Decision {
  id: string
  created_at: string
  model: string
  prompt_version: string
  reasoning: string
  needs_review: boolean
  review_reason: string | null
  routes: Route[]
}

export interface AuditEvent {
  at: string
  actor: string
  action: string
  data: Record<string, unknown>
}

export type ProposalStatus = 'pending' | 'approved' | 'rejected' | 'executed' | 'failed'

const EDITABLE_PROPOSAL_TYPES = new Set([
  'reply_draft',
  'create_purchase_request',
  'record_quote',
  'update_supplier_prices',
  'purchase_draft',
])

export function canEditProposal(type: string): boolean {
  return EDITABLE_PROPOSAL_TYPES.has(type)
}

export interface OutboundEmail {
  id: string
  status: OutboundStatus
  mode: string
  to_addrs: string[]
  actual_recipients: string[]
  subject: string
  body: string
  attempts: number
  last_error: string | null
  created_at: string
  sent_at: string | null
}

export interface Proposal {
  id: string
  department: string
  type: string
  type_label: string
  summary: string
  payload: Record<string, unknown>
  original_payload?: Record<string, unknown> | null
  version?: number
  edited_by?: string | null
  edited_at?: string | null
  status: ProposalStatus
  requires_approval: boolean
  created_at: string
  decided_by: string | null
  decided_at: string | null
  reason: string | null
  executed_at: string | null
  attempts: number
  result: Record<string, unknown> | null
  error: string | null
  /** Öneri e-postanın geçerli yönlendirmesine mi ait? Düzeltilmişse eskidir. */
  current: boolean
  outbound?: OutboundEmail | null
}

export interface AgentRun {
  id: string
  department: string
  status: 'running' | 'succeeded' | 'failed'
  attempts: number
  error: string | null
  note: string | null
  started_at: string
  finished_at: string | null
}

export interface AuditItem {
  id: number
  at: string
  actor: string
  action: string
  entity_type: string
  entity_id: string
  email_subject: string | null
  data: Record<string, unknown>
}

export interface MailboxPreset {
  key: string
  label: string
  host: string
  port: number
  folder: string
  help_url: string | null
  note: string
  smtp_host?: string
  smtp_port?: number
  smtp_security?: 'ssl' | 'starttls'
}

export interface Mailbox {
  id: string | null
  source: 'db' | 'env'
  name: string
  host: string
  port: number
  username: string
  folder: string
  smtp_host?: string | null
  smtp_port?: number | null
  smtp_security?: string
  from_address?: string | null
  enabled: boolean
  has_password: boolean
  in_env?: boolean
  last_checked_at: string | null
  last_success_at: string | null
  last_error: string | null
  created_at: string | null
  updated_at: string | null
}

export interface MailboxCreateInput {
  name: string
  host: string
  port: number
  username: string
  password: string
  folder: string
  smtp_host?: string | null
  smtp_port?: number | null
  smtp_security?: 'ssl' | 'starttls' | 'none'
  from_address?: string | null
  enabled: boolean
}

export interface MailboxUpdateInput {
  name?: string
  host?: string
  port?: number
  username?: string
  password?: string
  folder?: string
  smtp_host?: string | null
  smtp_port?: number | null
  smtp_security?: 'ssl' | 'starttls' | 'none'
  from_address?: string | null
  enabled?: boolean
}

export interface MailboxTestInput {
  id?: string
  host: string
  port: number
  username: string
  password: string
  folder: string
}

export interface MailboxTestResult {
  ok: boolean
  message_count: number | null
  folders: string[] | null
  error: string | null
}

export interface MailboxSmtpTestInput {
  id?: string
  smtp_host: string
  smtp_port: number
  smtp_security: 'ssl' | 'starttls' | 'none'
  username: string
  password: string
  from_address?: string | null
}

export interface MailboxSmtpTestResult {
  ok: boolean
  recipient: string | null
  error: string | null
}

export interface CompanyProfile {
  name: string
  short_name: string | null
  description: string
  internal_domains: string[]
  config_version: number
  updated_at: string
}

export interface CompanyProfileUpdateInput {
  name?: string
  short_name?: string | null
  description?: string
  internal_domains?: string[]
}

export interface DepartmentIntentManage {
  key: string
  label: string
  description: string
  examples: string[]
  position: number
  archived: boolean
  archived_at: string | null
  locked: boolean
}

export interface DepartmentManage {
  key: string
  name: string
  description: string
  color: string | null
  position: number
  archived: boolean
  archived_at: string | null
  has_agent: boolean
  intents: DepartmentIntentManage[]
  warning: string | null
}

export interface DepartmentListResponse {
  items: DepartmentManage[]
  config_version: number
}

export interface DepartmentIntentCreateInput {
  key?: string | null
  label: string
  description: string
  examples?: string[]
}

export interface DepartmentIntentUpdateInput {
  label?: string
  description?: string
  examples?: string[]
}

export interface DepartmentCreateInput {
  key?: string | null
  name: string
  description: string
  color?: string | null
  intents: DepartmentIntentCreateInput[]
}

export interface DepartmentUpdateInput {
  name?: string
  description?: string
  color?: string | null
}

export interface EmailDetail {
  id: string
  message_id: string
  source: string
  from_addr: string
  to_addrs: string[]
  cc_addrs: string[]
  subject: string
  body_text: string
  received_at: string
  status: EmailStatus
  parse_problem: string | null
  attachments: Attachment[]
  current_decision: Decision | null
  previous_decisions: Decision[]
  agent_runs: AgentRun[]
  proposals: Proposal[]
  events: AuditEvent[]
}

export interface RouteInput {
  department: string
  intent: string
  priority: Priority
}

export interface EmailQuery {
  view: 'all' | 'review' | 'approval' | 'department'
  department?: string
  route_status?: 'open' | 'done' | 'any'
  q?: string
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    credentials: 'same-origin',
    headers: init?.body ? { 'Content-Type': 'application/json' } : undefined,
    ...init,
  })
  if (!response.ok) {
    let message = `İstek başarısız oldu (${response.status}).`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') {
        message = body.detail
      } else if (Array.isArray(body.detail) && body.detail[0]?.msg) {
        message = String(body.detail[0].msg)
      }
    } catch {
      // gövde JSON değil; varsayılan mesaj kalır
    }
    throw new ApiError(response.status, message)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

const post = <T>(path: string, body: unknown) =>
  request<T>(path, { method: 'POST', body: JSON.stringify(body) })

const patch = <T>(path: string, body: unknown) =>
  request<T>(path, { method: 'PATCH', body: JSON.stringify(body) })

const put = <T>(path: string, body: unknown) =>
  request<T>(path, { method: 'PUT', body: JSON.stringify(body) })

export const api = {
  authConfig: () => request<AuthConfig>('/api/auth/config'),
  me: () => request<User>('/api/auth/me'),
  login: (email: string, password: string) => post<User>('/api/auth/login', { email, password }),
  logout: () => request<void>('/api/auth/logout', { method: 'POST' }),
  resetDemo: () => post<DemoResetResult>('/api/demo/reset', {}),
  counts: () => request<Counts>('/api/counts'),
  emails: (query: EmailQuery) => {
    const params = new URLSearchParams({ view: query.view })
    if (query.department) params.set('department', query.department)
    if (query.route_status) params.set('route_status', query.route_status)
    if (query.q) params.set('q', query.q)
    return request<{ items: EmailListItem[]; total: number }>(`/api/emails?${params}`)
  },
  email: (id: string) => request<EmailDetail>(`/api/emails/${id}`),
  correct: (id: string, routes: RouteInput[], reason: string) =>
    post<EmailDetail>(`/api/emails/${id}/correction`, { routes, reason }),
  dismiss: (id: string, reason: string) => post<EmailDetail>(`/api/emails/${id}/dismiss`, { reason }),
  routeDone: (routeId: string, reason = '') =>
    post<EmailDetail>(`/api/routes/${routeId}/done`, { reason }),
  editProposal: (proposalId: string, payload: Record<string, unknown>, expectedVersion?: number) =>
    patch<EmailDetail>(`/api/proposals/${proposalId}`, {
      payload,
      ...(expectedVersion !== undefined ? { expected_version: expectedVersion } : {}),
    }),
  approve: (proposalId: string, expectedVersion?: number) =>
    post<EmailDetail>(
      `/api/proposals/${proposalId}/approve`,
      expectedVersion !== undefined ? { expected_version: expectedVersion } : {},
    ),
  reject: (proposalId: string, reason: string) =>
    post<EmailDetail>(`/api/proposals/${proposalId}/reject`, { reason }),
  retry: (proposalId: string) => post<EmailDetail>(`/api/proposals/${proposalId}/retry`, {}),
  retryOutbound: (outboundId: string) => post<EmailDetail>(`/api/outbound/${outboundId}/retry`, {}),
  audit: (q: string, offset: number) => {
    const params = new URLSearchParams({ limit: '50', offset: String(offset) })
    if (q) params.set('q', q)
    return request<{ items: AuditItem[]; total: number }>(`/api/audit?${params}`)
  },
  attachmentUrl: (emailId: string, attachmentId: string) =>
    `/api/emails/${emailId}/attachments/${attachmentId}`,
  mailboxPresets: () => request<MailboxPreset[]>('/api/mailboxes/presets'),
  mailboxes: () => request<{ items: Mailbox[] }>('/api/mailboxes'),
  createMailbox: (body: MailboxCreateInput) => post<Mailbox>('/api/mailboxes', body),
  importEnvMailbox: () => post<Mailbox>('/api/mailboxes/import-env', {}),
  updateMailbox: (id: string, body: MailboxUpdateInput) => patch<Mailbox>(`/api/mailboxes/${id}`, body),
  deleteMailbox: (id: string) => request<void>(`/api/mailboxes/${id}`, { method: 'DELETE' }),
  testMailbox: (body: MailboxTestInput) => post<MailboxTestResult>('/api/mailboxes/test', body),
  testMailboxSmtp: (body: MailboxSmtpTestInput) =>
    post<MailboxSmtpTestResult>('/api/mailboxes/test-smtp', body),
  companyProfile: () => request<CompanyProfile>('/api/settings/company'),
  updateCompanyProfile: (body: CompanyProfileUpdateInput) =>
    patch<CompanyProfile>('/api/settings/company', body),
  departments: () => request<DepartmentListResponse>('/api/departments'),
  createDepartment: (body: DepartmentCreateInput) => post<DepartmentManage>('/api/departments', body),
  updateDepartment: (key: string, body: DepartmentUpdateInput) =>
    patch<DepartmentManage>(`/api/departments/${encodeURIComponent(key)}`, body),
  archiveDepartment: (key: string) =>
    post<DepartmentManage>(`/api/departments/${encodeURIComponent(key)}/archive`, {}),
  restoreDepartment: (key: string) =>
    post<DepartmentManage>(`/api/departments/${encodeURIComponent(key)}/restore`, {}),
  reorderDepartments: (keys: string[]) => put<DepartmentListResponse>('/api/departments/order', { keys }),
  createIntent: (deptKey: string, body: DepartmentIntentCreateInput) =>
    post<DepartmentIntentManage>(`/api/departments/${encodeURIComponent(deptKey)}/intents`, body),
  updateIntent: (deptKey: string, ikey: string, body: DepartmentIntentUpdateInput) =>
    patch<DepartmentIntentManage>(
      `/api/departments/${encodeURIComponent(deptKey)}/intents/${encodeURIComponent(ikey)}`,
      body,
    ),
  archiveIntent: (deptKey: string, ikey: string) =>
    post<DepartmentIntentManage>(
      `/api/departments/${encodeURIComponent(deptKey)}/intents/${encodeURIComponent(ikey)}/archive`,
      {},
    ),
  restoreIntent: (deptKey: string, ikey: string) =>
    post<DepartmentIntentManage>(
      `/api/departments/${encodeURIComponent(deptKey)}/intents/${encodeURIComponent(ikey)}/restore`,
      {},
    ),
  submitPilotApplication: (body: PilotApplicationCreateInput) =>
    post<{ accepted: boolean }>('/api/pilot-applications', body),
  pilotApplications: (status?: PilotApplicationStatus) => {
    const qs = status ? `?status=${encodeURIComponent(status)}` : ''
    return request<{ items: PilotApplication[]; total: number }>(`/api/pilot-applications${qs}`)
  },
  updatePilotApplicationStatus: (id: string, status: PilotApplicationStatus) =>
    patch<PilotApplication>(`/api/pilot-applications/${encodeURIComponent(id)}`, { status }),
  deletePilotApplication: (id: string) =>
    request<void>(`/api/pilot-applications/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  procurementQuotes: (q: string, offset: number, limit = 25) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
    if (q) params.set('q', q)
    return request<PagedRecords<QuoteRecord>>(`/api/procurement/quotes?${params}`)
  },
  procurementPurchaseDrafts: (q: string, offset: number, limit = 25) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
    if (q) params.set('q', q)
    return request<PagedRecords<PurchaseDraftRecord>>(`/api/procurement/purchase-drafts?${params}`)
  },
  procurementPurchaseRequests: (q: string, offset: number, limit = 25) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
    if (q) params.set('q', q)
    return request<PagedRecords<PurchaseRequestRecord>>(
      `/api/procurement/purchase-requests?${params}`,
    )
  },
  procurementSupplierPrices: (q: string, offset: number, limit = 25) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
    if (q) params.set('q', q)
    return request<PagedRecords<SupplierPriceRecord>>(`/api/procurement/supplier-prices?${params}`)
  },
  procurementReplies: (q: string, offset: number, limit = 25) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
    if (q) params.set('q', q)
    return request<PagedRecords<ReplyRecord>>(`/api/procurement/replies?${params}`)
  },
  procurementCsvUrl: (tab: 'quotes' | 'purchase-drafts' | 'purchase-requests', q: string) => {
    const params = new URLSearchParams({ format: 'csv' })
    if (q) params.set('q', q)
    return `/api/procurement/${tab}?${params}`
  },
}

export interface PagedRecords<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface QuoteLineRecord {
  id: string
  position: number
  product_code: string | null
  description: string
  quantity: string | null
  unit: string | null
  unit_price: string | null
  line_total: string | null
  lead_time_days: number | null
}

export interface QuoteRecord {
  id: string
  supplier_name: string
  quote_no: string | null
  request_no: string | null
  currency: string | null
  valid_until: string | null
  subtotal: string | null
  vat: string | null
  total: string | null
  source_filename: string | null
  issues: Array<{ severity?: string; field?: string; message?: string }>
  lines: QuoteLineRecord[]
  source_email_id: string | null
  source_email_subject: string | null
  source_email_from: string | null
  approved_by: string | null
  approved_at: string | null
  created_at: string
}

export interface PurchaseDraftRecord {
  id: string
  request_no: string
  currency: string
  total: string
  selected_suppliers: string[]
  lines: Array<{
    product_code?: string | null
    description?: string
    supplier?: string
    quote_no?: string | null
    quantity?: string | number | null
    unit?: string | null
    unit_price?: string | number | null
    currency?: string | null
    line_total?: string | number | null
    line_total_try?: string | number | null
    lead_time_days?: number | null
    chosen?: {
      supplier?: string
      quote_no?: string | null
      currency?: string
      unit_price?: string | number | null
      unit_price_try?: string | number | null
      lead_time_days?: number | null
    }
  }>
  reasoning: string
  source_email_id: string | null
  source_email_subject: string | null
  source_email_from: string | null
  approved_by: string | null
  approved_at: string | null
  created_at: string
}

export interface PurchaseRequestRecord {
  id: string
  request_no: string
  requester: string | null
  department: string | null
  cost_center: string | null
  needed_by: string | null
  reason: string
  items: Array<{
    description?: string
    quantity?: string | number | null
    unit?: string | null
    notes?: string | null
  }>
  issues: Array<{ severity?: string; field?: string; message?: string }>
  source_email_id: string | null
  source_email_subject: string | null
  source_email_from: string | null
  approved_by: string | null
  approved_at: string | null
  created_at: string
}

export interface SupplierPriceRecord {
  id: string
  supplier_name: string
  product_code: string
  description: string
  unit: string | null
  price: string
  currency: string
  valid_from: string | null
  source_email_id: string | null
  source_email_subject: string | null
  source_email_from: string | null
  approved_by: string | null
  approved_at: string | null
  created_at: string
}

export interface ReplyOutboundRecord {
  id: string
  status: OutboundStatus
  mode: OutboundMode
  actual_recipients: string[]
  attempts: number
  last_error: string | null
  sent_at: string | null
}

export interface ReplyRecord {
  id: string
  kind: string
  to_addr: string
  subject: string
  body: string
  priority: string
  source_email_id: string | null
  source_email_subject: string | null
  source_email_from: string | null
  approved_by: string | null
  approved_at: string | null
  created_at: string
  outbound: ReplyOutboundRecord | null
}
