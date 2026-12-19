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
  followup_needed: boolean
  followup_reason: string | null
  company: Company | null
  contact: Contact | null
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
  kpOptions: () => request<{ modules: ModuleItem[]; rate: { value: number; date: string } }>('/api/kp/options'),
  preview: (body: Record<string, unknown>) => request<Preview>('/api/kp/preview', { method: 'POST', body: JSON.stringify(body) }),
  saveQuote: (dealId: string, body: Record<string, unknown>) =>
    request<{ id: string }>(`/api/deals/${dealId}/quotes`, { method: 'POST', body: JSON.stringify(body) }),
  mailThreads: () => request<MailThread[]>('/api/mail/threads'),
  mailThread: (id: string) => request<{ id: string; subject: string; deal_id: string | null; messages: { id: string; body_text: string | null; from_addr: string | null; occurred_at: string | null }[] }>(`/api/mail/threads/${id}`),
  mailSync: () => request<{ synced: number; detail?: string }>('/api/mail/sync', { method: 'POST' }),
  cashflow: () => request<CashRow[]>('/api/finance/cashflow'),
  pnl: () => request<PnlRow[]>('/api/finance/pnl'),
  invoices: () => request<InvoiceRow[]>('/api/finance/invoices'),
  integrations: () => request<Integration[]>('/api/integrations'),
  toggleIntegration: (key: string, enabled: boolean) =>
    request(`/api/integrations/${key}/toggle`, { method: 'POST', body: JSON.stringify({ enabled }) }),
}

export type ModuleItem = { name: string; env: string; pitch: number; hz: number | null; usd: number; w: number; h: number }
export type Preview = {
  calc: { screen_price: number; frame: number; installation: number; delivery: number; processor: string; module: string; grid: number[] }
  totals: { without_vat: number; with_vat: number }
  economics: { screen_profit_rub: number; profit_rub: number; purchase_rub: number; frame_cost_rub: number }
}
export type MailThread = { id: string; subject: string; deal_id: string | null; unread_count: number; last_message_at: string | null }
export type CashRow = { id: string; direction: string; amount: number; occurred_on: string; purpose: string | null }
export type PnlRow = { deal_id: string; title: string; revenue_without_vat: number; purchase: number; frame: number; installation: number; delivery: number; vat: number; net_profit: number; screen_profit: number }
export type InvoiceRow = { id: string; number: string; kind: string; amount: number; status: string; deal_id: string }
export type Integration = { key: string; title: string; configured: boolean; enabled: boolean; hint: string; last_error: string | null }

export function money(value: number | null | undefined): string {
  return new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(value || 0)
}
