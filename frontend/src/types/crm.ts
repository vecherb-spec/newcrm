export type UserRole = 'ADMIN' | 'SALES' | 'ENGINEER' | 'OPERATIONS' | 'WAREHOUSE' | 'FINANCE';

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
}

export interface ApiToken {
  id: string;
  name: string;
  created_by_id: string;
  is_active: boolean;
  token?: string;
}

export interface PipelineStage {
  code: string;
  name: string;
  sort_order: number;
  is_won: boolean;
  is_lost: boolean;
  amo_status_id?: number | null;
}

export interface Contact {
  id: string;
  amo_id?: string | null;
  name: string;
  phone?: string | null;
  normalized_phone?: string | null;
  email?: string | null;
  company?: string | null;
  inn?: string | null;
  kpp?: string | null;
  ogrn?: string | null;
  legal_address?: string | null;
  bank_name?: string | null;
  bank_bik?: string | null;
  bank_account?: string | null;
  bank_corr_account?: string | null;
  telegram?: string | null;
  vk?: string | null;
  radist_chat_id?: string | null;
  created_at: string;
}

export interface UserSummary {
  id: string;
  full_name: string;
  email: string;
}

export interface Lead {
  id: string;
  amo_id?: string | null;
  title: string;
  status: string;
  source: string;
  raw_text?: string | null;
  parsed_data?: Record<string, unknown>;
  contact_id?: string | null;
  contact?: Contact | null;
  amount?: number | string | null;
  responsible_user_id?: string | null;
  responsible_user?: UserSummary | null;
  next_contact_at?: string | null;
  lost_reason?: string | null;
  contract_signed: boolean;
  paid: boolean;
  specs?: Record<string, Record<string, unknown>>;
  created_at: string;
}

export interface LeadActivity {
  id: string;
  lead_id: string;
  type: 'CALL' | 'MESSAGE' | 'MEETING' | 'COMMENT';
  body: string;
  author_id: string;
  author?: UserSummary | null;
  occurred_at: string;
  created_at: string;
}

export interface TaskItem {
  id: string;
  title: string;
  due_at?: string | null;
  status: 'TODO' | 'IN_PROGRESS' | 'DONE';
  priority: 'LOW' | 'NORMAL' | 'HIGH' | 'URGENT';
  is_completed: boolean;
  completed_at?: string | null;
  kind: string;
  lead_id?: string | null;
  contact_id?: string | null;
  responsible_user_id?: string | null;
  author_id: string;
  lead?: Lead | null;
  contact?: Contact | null;
  responsible_user?: UserSummary | null;
  author?: UserSummary | null;
  created_at: string;
}

export interface CalculationSummary {
  id: string;
  name: string;
  total_bom_cost: number | string;
  suggested_sales_price: number | string;
  created_at: string;
}

export interface LeadDetail extends Lead {
  activities: LeadActivity[];
  tasks: TaskItem[];
  calculations: CalculationSummary[];
  project_id?: string | null;
  ready_for_project: boolean;
}

export interface TimelineEvent {
  kind: string;
  at: string;
  title: string;
  body: string;
  author?: string | null;
  meta?: Record<string, unknown>;
}

export interface SpecField {
  key: string;
  label: string;
  type: string;
  unit?: string;
  options?: string[];
  computed?: boolean;
}

export interface SpecSection {
  id: string;
  title: string;
  fields: SpecField[];
}

export interface SpecSchema {
  sections: SpecSection[];
}

export interface ScreenModuleOption {
  name: string;
  env: string;
  pitch: number;
  hz?: number | null;
  w: number;
  h: number;
  usd: number;
  led?: string | null;
  brightness_nit?: string | number | null;
  ip?: string | null;
  scan?: string | null;
  module_resolution?: string | null;
}

export interface ScreenOptionsResponse {
  modules: ScreenModuleOption[];
  rate: { value: number; date: string; markup_pct: number };
  brightness_by_env: Record<string, unknown>;
}

export interface BomLine {
  name: string;
  qty: number;
  note?: string;
  rub_sum?: number;
  rub_sum_no_vat?: number;
}

export interface QuoteTotals {
  without_vat: number;
  vat_amount: number;
  with_vat: number;
  prepay_80: number;
  rest_20: number;
}

export interface QuoteEconomics {
  purchase_rub: number;
  profit_rub: number;
  margin_percent: number;
  markup_percent: number;
  delivery_rub: number;
  installation_rub: number;
}

export interface CalcDetails {
  grid: [number, number];
  resolution: [number, number];
  size: [number, number];
  area_m2: number;
  modules: number;
  modules_with_zip: number;
  psu_count: number;
  cards: number;
  zip?: { modules?: number; psu?: number; receiving_cards?: number };
  module: string;
  brightness_nit?: string | number;
  led?: string;
  psu?: string;
  processor?: string;
  cabinets?: { count: number; name: string } | null;
  screen_price: number;
  frame: number;
  installation: number;
  installation_name?: string;
  delivery: number;
  bom?: BomLine[];
  profile?: BomLine[];
  flags?: string[];
}

export interface QuoteCalcResponse {
  id?: string;
  lead_id?: string;
  version?: number;
  number?: string;
  filename?: string;
  is_current?: boolean;
  calc: CalcDetails;
  bom?: BomLine[];
  totals: QuoteTotals;
  economics: QuoteEconomics;
  flags?: string[];
  input?: Record<string, unknown>;
}

export interface BossMessageItem {
  id: string;
  direction: 'staff' | 'boss' | string;
  body: string;
  status: string;
  author_name?: string | null;
  created_at?: string | null;
}

export interface BossThreadSummary {
  lead_id: string;
  lead_title: string;
  lead_status: string;
  lead_amount?: number | null;
  contact_name?: string | null;
  message_count: number;
  thinking: boolean;
  last_message: string;
  last_direction: string;
  last_at?: string | null;
}

export interface TaskDashboard {
  today: number;
  overdue: number;
  week: number;
  no_response_proposals: number;
}

export interface ProposalNoResponse {
  lead_id: string;
  title: string;
  contact_name?: string | null;
  last_activity_at: string;
  days_without_activity: number;
  flag: string;
}

export interface InboxChannelStatus {
  channel: 'RADIST' | 'EMAIL' | 'VK';
  label: string;
  connected: boolean;
}

export interface InboxMessage {
  id: string;
  conversation_id: string;
  channel: string;
  direction: 'INBOUND' | 'OUTBOUND';
  body?: string | null;
  sender_name?: string | null;
  original_filename?: string | null;
  attachment_url?: string | null;
  occurred_at?: string | null;
}

export interface InboxConversation {
  id: string;
  channel: 'RADIST' | 'EMAIL' | 'VK';
  external_id: string;
  title: string;
  unread_count: number;
  contact_id?: string | null;
  lead_id?: string | null;
  contact?: Contact | null;
  last_message_at?: string | null;
  messages?: InboxMessage[];
}

export interface ProjectTask {
  id: string;
  project_id: string;
  title: string;
  assignee?: string | null;
  due_date?: string | null;
  status: 'TODO' | 'IN_PROGRESS' | 'DONE';
}

export interface Project {
  id: string;
  name: string;
  lead_id?: string | null;
  status: string;
  delivery_status: string;
  installation_date?: string | null;
  installation_address?: string | null;
  calculation_id?: string | null;
  amount?: number | string | null;
  responsible_user_id?: string | null;
  deadline?: string | null;
  specs?: Record<string, unknown>;
  tasks: ProjectTask[];
}

export interface ProjectEconomics {
  project_id: string;
  planned_revenue: number | string;
  actual_revenue: number | string;
  planned_costs: number | string;
  actual_costs: number | string;
  gross_margin: number | string;
  gross_margin_percent?: number | string | null;
  actual_costs_by_type: Record<string, number | string>;
}

export interface ProjectDetail extends Project {
  contact?: Contact | null;
  notes: { id: string; body: string; occurred_at: string }[];
  reserved_stock: { sku_id: string; code: string; name: string; quantity: number | string; unit: string }[];
  installations: { id: string; title: string; address: string; starts_at: string; ends_at: string; status: string }[];
  economics?: ProjectEconomics | null;
}

export interface SKU {
  id: string;
  code: string;
  name: string;
  category: string;
  unit: string;
  unit_cost: number | string;
  minimum_stock: number | string;
  quantity_on_hand: number | string;
  quantity_reserved: number | string;
  quantity_available: number | string;
  low_stock: boolean;
}

export interface StockTransaction {
  id: string;
  sku_id: string;
  project_id?: string | null;
  type: string;
  quantity: number | string;
  reference?: string | null;
  note?: string | null;
  created_at: string;
}

export interface CrewMember {
  id: string;
  name: string;
  phone?: string | null;
  role: string;
  is_internal: boolean;
}

export interface InstallationJob {
  id: string;
  project_id: string;
  lead_id?: string | null;
  title: string;
  address: string;
  starts_at: string;
  ends_at: string;
  status: string;
  notes?: string | null;
  checklist: { text: string; done: boolean }[];
  crew: CrewMember[];
  conflicts: {
    crew_member_id: string;
    crew_member_name: string;
    conflicting_job_id: string;
    conflicting_job_title: string;
    starts_at: string;
    ends_at: string;
  }[];
}

export interface GeneratedDocument {
  id: string;
  version: number;
  is_current: boolean;
  doc_type: string;
  status: string;
  number: string;
  title: string;
  lead_id?: string | null;
  project_id?: string | null;
  amount?: number | string | null;
  vat_rate?: number | string | null;
  vat_included: boolean;
  scan_storage_key?: string | null;
}

export interface OfficeTemplateItem {
  id: string;
  kind: string;
  name: string;
  filename: string;
}

export interface LegalEntity {
  id: string;
  code: string;
  name: string;
  full_name: string;
  inn: string;
  kpp?: string | null;
  ogrn?: string | null;
  address?: string | null;
  bank_name?: string | null;
  bank_account?: string | null;
  bank_corr_account?: string | null;
  bik?: string | null;
  phone?: string | null;
  email?: string | null;
  director_name?: string | null;
  director_title?: string | null;
  is_default: boolean;
}

export interface FinanceSummary {
  planned_revenue: number | string;
  actual_revenue: number | string;
  planned_costs: number | string;
  actual_costs: number | string;
  gross_margin: number | string;
  gross_margin_percent?: number | string | null;
  unpaid_invoices_total: number | string;
  unpaid_invoices_count: number;
  paid_invoices_total: number | string;
  projects: {
    project_id: string;
    project_name: string;
    status: string;
    planned_revenue: number | string;
    actual_revenue: number | string;
    planned_costs: number | string;
    actual_costs: number | string;
    gross_margin: number | string;
    gross_margin_percent?: number | string | null;
  }[];
}

export interface GlobalInvoice {
  id: string;
  project_id: string;
  project_name: string;
  number: string;
  amount: number | string;
  status: 'draft' | 'sent' | 'paid' | 'cancelled';
  due_date?: string | null;
  created_at: string;
}

export interface GlobalFinanceEntry {
  id: string;
  project_id: string;
  project_name: string;
  type: string;
  amount: number | string;
  is_planned: boolean;
  occurred_on?: string | null;
  description?: string | null;
  created_at: string;
}

export interface ProfitReport {
  quotes: number;
  planned_revenue_without_vat: number;
  planned_purchase: number;
  planned_profit: number;
  date_from?: string | null;
  date_to?: string | null;
  items: {
    id: string;
    lead_id: string;
    lead_title: string;
    number: string;
    filename: string;
    total_without_vat: number;
    total_with_vat: number;
    purchase_rub: number;
    profit_rub: number;
    margin_percent: number;
    created_at?: string | null;
  }[];
}

export interface CrmOverview {
  total_deals: number;
  open_deals: number;
  won_deals: number;
  overdue_deals: number;
  pipeline_amount: number;
  won_amount: number;
  planned_profit: number;
  active_projects: number;
  low_stock_skus: number;
  unread_messages: number;
  active_installations: number;
  funnel: {
    code: string;
    name: string;
    is_won: boolean;
    is_lost: boolean;
    count: number;
    amount: number;
  }[];
  managers: {
    user_id: string;
    name: string;
    open_count: number;
    pipeline: number;
    won: number;
  }[];
}
