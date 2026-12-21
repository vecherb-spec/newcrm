export function formatMoney(value: number | string | null | undefined, compact = false): string {
  const num = Number(value ?? 0);
  if (Number.isNaN(num)) return '0 ₽';
  if (compact && Math.abs(num) >= 1_000_000) {
    return `${(num / 1_000_000).toFixed(2).replace('.', ',')} млн ₽`;
  }
  return new Intl.NumberFormat('ru-RU', {
    style: 'currency',
    currency: 'RUB',
    maximumFractionDigits: 0,
  }).format(num);
}

export function formatNumber(value: number | string | null | undefined, digits = 0): string {
  const num = Number(value ?? 0);
  if (Number.isNaN(num)) return '0';
  return new Intl.NumberFormat('ru-RU', {
    maximumFractionDigits: digits,
  }).format(num);
}

export function formatDateTime(value?: string | null): string {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatDate(value?: string | null): string {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString('ru-RU', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
}

export function toLocalDateTimeInput(value?: string | null): string {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export function toIsoOrNull(value?: string | null): string | null {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

export function initials(name?: string | null): string {
  if (!name) return '?';
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}

export function stageColor(code: string, isWon?: boolean, isLost?: boolean): string {
  if (isWon || code === 'CLOSED_WON') return '#059669';
  if (isLost || code === 'CLOSED_LOST') return '#dc2626';
  const palette: Record<string, string> = {
    NEW_LEAD: '#3b82f6',
    QUALIFICATION: '#0284c7',
    CALCULATION: '#6366f1',
    PROPOSAL_SENT: '#d97706',
    NEGOTIATION: '#ea580c',
    CONTRACT_SENT: '#0d9488',
    PREPAYMENT: '#10b981',
    PRODUCTION: '#0891b2',
  };
  return palette[code] || '#64748b';
}

export const ROLE_LABELS: Record<string, string> = {
  ADMIN: 'Администратор',
  SALES: 'Менеджер продаж',
  ENGINEER: 'Инженер',
  OPERATIONS: 'Операционный',
  WAREHOUSE: 'Склад',
  FINANCE: 'Финансы',
};

export const PROJECT_COLUMNS: { code: string; label: string; color: string }[] = [
  { code: 'PLANNING', label: 'Подготовка', color: '#64748b' },
  { code: 'PROCUREMENT', label: 'Закупка', color: '#d97706' },
  { code: 'PRODUCTION', label: 'Производство', color: '#2563eb' },
  { code: 'DELIVERY', label: 'Доставка', color: '#0284c7' },
  { code: 'INSTALLATION', label: 'Монтаж', color: '#ea580c' },
  { code: 'COMMISSIONING', label: 'Сдача / акты', color: '#0d9488' },
  { code: 'COMPLETED', label: 'Завершён', color: '#059669' },
];

export const ENTRY_TYPE_LABELS: Record<string, string> = {
  REVENUE: 'Выручка',
  MATERIAL: 'Комплектующие',
  PAYROLL: 'ФОТ / работы',
  DELIVERY: 'Логистика',
  TRAVEL: 'Командировки',
  RENTAL: 'Аренда техники',
  OTHER: 'Прочее',
};

export const INVOICE_STATUS_LABELS: Record<string, string> = {
  draft: 'Черновик',
  sent: 'Отправлен',
  paid: 'Оплачен',
  cancelled: 'Отменён',
};

export const DOC_TYPE_LABELS: Record<string, string> = {
  QUOTE: 'КП',
  INVOICE: 'Счёт',
  SUPPLY_CONTRACT: 'Договор поставки',
  WAYBILL_UPD: 'ТОРГ-12 / УПД',
  ACT: 'Акт',
  SPECIFICATION: 'Спецификация',
};

export const DOC_STATUS_LABELS: Record<string, string> = {
  DRAFT: 'Черновик',
  SENT: 'Отправлен',
  SIGNED: 'Подписан',
  PAID: 'Оплачен',
};

export const CREW_ROLE_LABELS: Record<string, string> = {
  INSTALLER: 'Монтажник',
  ENGINEER: 'Инженер',
  DRIVER: 'Водитель',
  CONTRACTOR: 'Подрядчик',
};

export const INSTALLATION_STATUS_LABELS: Record<string, string> = {
  SCHEDULED: 'Запланирован',
  IN_PROGRESS: 'В работе',
  COMPLETED: 'Завершён',
  RESCHEDULED: 'Перенесён',
};

export const PRIORITY_LABELS: Record<string, string> = {
  LOW: 'Низкий',
  NORMAL: 'Обычный',
  HIGH: 'Высокий',
  URGENT: 'Срочно',
};

export const STOCK_TX_LABELS: Record<string, string> = {
  RECEIPT: 'Приход',
  ISSUE: 'Выдача',
  RESERVATION: 'Резерв под проект',
  RELEASE: 'Снятие резерва',
  RETURN: 'Возврат',
  WRITE_OFF: 'Списание',
};
