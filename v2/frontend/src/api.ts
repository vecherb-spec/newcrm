export type User = { id: string; email: string; login: string; full_name: string; role: string }
export type Stage = { code: string; name: string; sort_order: number; is_won: boolean; is_lost: boolean }
export type Company = {
  id: string
  name: string
  inn: string | null
  kpp: string | null
  ogrn: string | null
  legal_address: string | null
  phone: string | null
  email: string | null
}
export type Contact = {
  id: string
  name: string
  phone: string | null
  email: string | null
  telegram: string | null
  max_id: string | null
}
export type Deal = {
  id: string
  title: string
  stage_code: string
  source: string
  amount: number | null
  env: string
  placement: string
  construction: string
  pitch: number | null
  width_mm: number | null
  height_mm: number | null
  installation: string
  kind?: string
  lead_status?: string
  followup_needed: boolean
  followup_reason: string | null
  company: Company | null
  contact: Contact | null
  telegram_chat_id?: string | null
  max_chat_id?: string | null
  quotes?: Quote[]
  files?: { id: string; filename: string; kind: string; size: number }[]
  tasks?: { id: string; title: string; due_at: string | null; status: string; overdue: boolean }[]
}
export type Quote = {
  id: string
  version: number
  is_current: boolean
  number: string
  filename: string
  total_without_vat: number
  total_with_vat: number
  purchase_rub: number
  screen_profit_rub: number
  frame_cost_rub: number
  profit_rub: number
  pdf_file_id: string | null
}
export type FeedItem = {
  id: string
  channel: string
  direction: string
  body: string | null
  sender_name: string | null
  occurred_at: string | null
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...(init.headers || {}) },
    ...init,
  })
  if (response.status === 401) {
    throw new Error('unauthorized')
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => ({ detail: response.statusText }))
    throw new Error(typeof payload.detail === 'string' ? payload.detail : 'Ошибка запроса')
  }
  if (response.status === 204) return undefined as T
  const type = response.headers.get('content-type') || ''
  if (type.includes('application/json')) return response.json() as Promise<T>
  return undefined as T
}

export const api = {
  login: (login: string, password: string) =>
    request<User>('/api/auth/login', { method: 'POST', body: JSON.stringify({ login, password }) }),
  logout: () => request('/api/auth/logout', { method: 'POST' }),
  me: () => request<User>('/api/auth/me'),
  stages: () => request<Stage[]>('/api/stages'),
  deals: (query = '') => request<Deal[]>(`/api/deals${query}`),
  deal: (id: string) => request<Deal>(`/api/deals/${id}`),
  createDeal: (body: Record<string, unknown>) =>
    request<Deal>('/api/deals', { method: 'POST', body: JSON.stringify(body) }),
  patchDeal: (id: string, body: Record<string, unknown>) =>
    request<Deal>(`/api/deals/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  feed: (id: string) => request<FeedItem[]>(`/api/deals/${id}/feed`),
  reply: (id: string, body: Record<string, unknown>) =>
    request(`/api/deals/${id}/reply`, { method: 'POST', body: JSON.stringify(body) }),
  search: (q: string) => request<{ deals: Deal[]; contacts: Contact[]; messages: { id: string; deal_id: string | null; body: string | null; channel: string }[] }>(`/api/search?q=${encodeURIComponent(q)}`),
  kpOptions: () => request<{ modules: ModuleItem[]; processors?: string[]; rate: { value: number; date: string } }>('/api/kp/options'),
  snap: (width_mm: number, construction: string) =>
    request<{ width_mm: number; height_mm: number }>(`/api/kp/snap?width_mm=${width_mm}&height_mm=${Math.round(width_mm * 9 / 16)}&construction=${construction}&ratio=16:9`),
  preview: (body: Record<string, unknown>) => request<Preview>('/api/kp/preview', { method: 'POST', body: JSON.stringify(body) }),
  saveQuote: (dealId: string, body: Record<string, unknown>) =>
    request<{ id: string; filename?: string }>(`/api/deals/${dealId}/quotes`, { method: 'POST', body: JSON.stringify(body) }),
  mailThreads: () => request<MailThread[]>('/api/mail/threads'),
  mailThread: (id: string) => request<{ id: string; subject: string; deal_id: string | null; messages: { id: string; body_text: string | null; from_addr: string | null; occurred_at: string | null }[] }>(`/api/mail/threads/${id}`),
  mailSync: () => request<{ synced: number; detail?: string }>('/api/mail/sync', { method: 'POST' }),
  cashflow: () => request<CashRow[]>('/api/finance/cashflow'),
  pnl: () => request<PnlRow[]>('/api/finance/pnl'),
  invoices: () => request<InvoiceRow[]>('/api/finance/invoices'),
  integrations: () => request<Integration[]>('/api/integrations'),
  toggleIntegration: (key: string, enabled: boolean) =>
    request(`/api/integrations/${key}/toggle`, { method: 'POST', body: JSON.stringify({ enabled }) }),
  leads: () => request<Deal[]>('/api/leads'),
  createLead: (body: Record<string, unknown>) => request<Deal>('/api/leads', { method: 'POST', body: JSON.stringify(body) }),
  convertLead: (id: string) => request<Deal>(`/api/leads/${id}/convert`, { method: 'POST' }),
  documents: (dealId?: string) => request<DocRow[]>(`/api/documents${dealId ? `?deal_id=${dealId}` : ''}`),
  documentTypes: () => request<{ code: string; title: string }[]>('/api/documents/types'),
  createDocument: (body: Record<string, unknown>) => request<DocRow>('/api/documents', { method: 'POST', body: JSON.stringify(body) }),
  sendDocument: (id: string, channel: string) => request<DocRow>(`/api/documents/${id}/send`, { method: 'POST', body: JSON.stringify({ channel }) }),
  suppliers: () => request<SupplierRow[]>('/api/suppliers'),
  createSupplier: (body: Record<string, unknown>) => request<{ id: string }>('/api/suppliers', { method: 'POST', body: JSON.stringify(body) }),
  warehouse: () => request<StockRow[]>('/api/warehouse'),
  receiveStock: (body: Record<string, unknown>) => request('/api/warehouse/receipts', { method: 'POST', body: JSON.stringify(body) }),
  shipStock: (body: Record<string, unknown>) => request('/api/warehouse/ship', { method: 'POST', body: JSON.stringify(body) }),
  installations: () => request<InstallRow[]>('/api/installations'),
  installation: (id: string) => request<InstallCard>(`/api/installations/${id}`),
  createInstallation: (body: Record<string, unknown>) => request<InstallRow>('/api/installations', { method: 'POST', body: JSON.stringify(body) }),
  setInstallStatus: (id: string, status: string) => request(`/api/installations/${id}/status?status=${status}`, { method: 'POST' }),
  setDelivery: (id: string, body: Record<string, unknown>) => request(`/api/installations/${id}/delivery`, { method: 'POST', body: JSON.stringify(body) }),
  addCrew: (id: string, body: Record<string, unknown>) => request(`/api/installations/${id}/crew`, { method: 'POST', body: JSON.stringify(body) }),
  addInstallExpense: (id: string, body: Record<string, unknown>) => request(`/api/installations/${id}/expenses`, { method: 'POST', body: JSON.stringify(body) }),
  service: () => request<ServiceRow[]>('/api/service'),
  addTicket: (id: string, body: Record<string, unknown>) => request(`/api/service/${id}/tickets`, { method: 'POST', body: JSON.stringify(body) }),
  tickets: (id: string) => request<{ id: string; title: string; status: string }[]>(`/api/service/${id}/tickets`),
  dashboard: () => request<Dashboard>('/api/dashboard'),
  taxes: () => request<Taxes>('/api/finance/taxes'),
  dealPnl: (id: string) => request<DealPnl>(`/api/deals/${id}/expenses`),
  archive: (id: string) => request<Archive>(`/api/deals/${id}/archive`),
  parseRequisites: (id: string, text: string) => request<Record<string, string>>(`/api/deals/${id}/requisites/parse`, { method: 'POST', body: JSON.stringify({ text }) }),
  notifications: () => request<Notice[]>('/api/notifications'),
  readNotice: (id: string) => request(`/api/notifications/${id}/read`, { method: 'POST' }),
  audit: (entityId?: string) => request<AuditRow[]>(`/api/audit${entityId ? `?entity_id=${entityId}` : ''}`),
  assistant: () => request<AssistantFeed>('/api/assistant'),
  assistantNote: (body: string) => request('/api/assistant', { method: 'POST', body: JSON.stringify({ body }) }),
  clearAssistant: () => request('/api/assistant', { method: 'DELETE' }),
  legalEntities: () => request<LegalEntity[]>('/api/legal-entities'),
  patchLegal: (code: string, body: Record<string, unknown>) => request(`/api/legal-entities/${code}`, { method: 'PATCH', body: JSON.stringify(body) }),
  accounts: () => request<AccountRow[]>('/api/finance/accounts'),
  patchAccount: (id: string, opening_balance: number) => request(`/api/finance/accounts/${id}`, { method: 'PATCH', body: JSON.stringify({ opening_balance }) }),
  refreshRate: () => request<UsdRate>('/api/finance/rate', { method: 'POST', body: JSON.stringify({}) }),
  setRate: (value: number) => request<UsdRate>('/api/finance/rate', { method: 'POST', body: JSON.stringify({ value }) }),
  ticketStatus: (id: string, body: Record<string, unknown>) => request(`/api/service/tickets/${id}/status`, { method: 'POST', body: JSON.stringify(body) }),
  uploadDealFile: async (dealId: string, file: File, folder: string, docClass: string) => {
    const data = new FormData()
    data.append('file', file)
    const response = await fetch(`/api/deals/${dealId}/files?folder=${folder}&doc_class=${docClass}`, { method: 'POST', body: data, credentials: 'include' })
    if (!response.ok) throw new Error('Не удалось загрузить файл')
    return response.json()
  },
  backups: () => request<{ status: string; detail: string }>('/api/backups'),
  searchAll: (q: string) => request<SearchAll>(`/api/search/all?q=${encodeURIComponent(q)}`),
}

export type DocRow = { id: string; deal_id: string; doc_type: string; type_title: string; number: string; title: string; status: string; edo_status: string; pdf_file_id: string | null; docx_file_id: string | null }
export type SupplierRow = { id: string; name: string; inn: string | null; kpp?: string | null; phone?: string | null; paid_out: number }
export type StockRow = { id: string; name: string; category: string; batch: string | null; qty_on_hand: number; qty_reserved?: number; deal_id: string | null }
export type InstallRow = { id: string; deal_id: string; title: string; address: string | null; status: string; delivery_status: string; scheduled_on: string | null }
export type InstallCard = InstallRow & {
  crew: { id: string; name: string; role: string; phone: string | null }[]
  delivery: { status: string; comment: string | null; geo: string | null }[]
  frame_note: string | null
  expenses?: { id: string; title: string; amount: number; category: string; place: string | null }[]
  files?: { id: string; filename: string; folder: string; doc_class: string }[]
}
export type ServiceRow = { id: string; deal_id: string; client_name: string; site: string | null; screen_model: string | null; width_mm?: number | null; height_mm?: number | null; commissioned_on?: string | null; warranty_until: string | null; batch: string | null; modules_installed: number; spare_required: number; batch_stock: number }
export type UsdRate = { value: number; date: string; previous: number | null; delta: number | null; source: string; updated_at: string | null }
export type AccountRow = { id: string; name: string; legal_code: string; bank_name: string | null; account_number: string | null; opening_balance: number; balance: number; source: string }
export type LegalEntity = { code: string; title: string; inn: string | null; bank_account: string | null; bank_corr_account: string | null; vat_mode: string }
export type Dashboard = {
  turnover: number
  revenue: number
  revenue_month_paid: number
  revenue_month_deals: number
  balance: number
  receivable: number
  net_profit: number
  leads: number
  lead_conversion: number
  deals: number
  installations: number
  warranty: number
  overdue_followups: number
  vat_payable: number
  input_vat: number
  chart: { month: string; in: number; out: number }[]
  usd: UsdRate
  accounts: AccountRow[]
  funnel: { code: string; name: string; count: number; amount: number }[]
}
export type Taxes = { outgoing_vat: number; input_vat: number; vat_payable: number; profit_tax: number; note: string }
export type DealPnl = { revenue_without_vat: number; purchase: number; frame: number; installation: number; delivery: number; screen_profit: number; net_profit: number; expenses: { id: string; category: string; title: string; amount: number }[] }
export type Archive = { folders: Record<string, { id: string; filename: string; doc_class: string }[]> }
export type Notice = { id: string; title: string; body: string | null; is_read: boolean; deal_id: string | null }
export type AuditRow = { id: string; actor_name: string | null; action: string; detail: string | null; created_at: string | null }
export type AssistantFeed = { activity: { title: string; kind: string }[]; open_followups: number; waiting?: boolean; messages: { id: string; role: string; body: string; author_name: string | null; status?: string }[] }
export type SearchAll = { deals: Deal[]; leads: Deal[]; documents: DocRow[]; suppliers: SupplierRow[]; assets: { id: string; client_name: string; deal_id: string }[]; batches: { id: string; name: string; batch: string | null }[]; contacts: Contact[] }

export type ModuleItem = { name: string; env: string; pitch: number; hz: number | null; usd: number; w: number; h: number }
export type Preview = {
  calc: {
    screen_price: number
    frame: number
    installation: number
    delivery: number
    processor: string
    module: string
    grid: number[]
    size?: number[]
    resolution?: number[]
    area_m2?: number
    pitch?: number
    brightness_nit?: string
    weight_kg?: number
    power_avg_kw?: number
    power_max_kw?: number
    psu_count?: number
    cards?: number
    usd_total?: number
    zip?: { modules?: number }
    cabinets?: { cols: number; rows: number; count: number }
  }
  totals: { without_vat: number; with_vat: number; vat_amount?: number }
  economics: { screen_profit_rub: number; profit_rub: number; purchase_rub: number; frame_cost_rub: number; margin_percent?: number }
  purchase_rows?: { name: string; qty: number; usd_sum: number; rub_sum_no_vat: number }[]
  snapped?: { width_mm: number; height_mm: number }
}
export type MailThread = { id: string; subject: string; deal_id: string | null; unread_count: number; last_message_at: string | null }
export type CashRow = { id: string; direction: string; amount: number; occurred_on: string; purpose: string | null }
export type PnlRow = { deal_id: string; title: string; revenue_without_vat: number; purchase: number; frame: number; installation: number; delivery: number; vat: number; net_profit: number; screen_profit: number }
export type InvoiceRow = { id: string; number: string; kind: string; amount: number; status: string; deal_id: string }
export type Integration = { key: string; title: string; configured: boolean; enabled: boolean; hint: string; last_error: string | null }

export function money(value: number | null | undefined): string {
  return new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(value || 0)
}
