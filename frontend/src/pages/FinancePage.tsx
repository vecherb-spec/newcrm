import React, { useEffect, useState } from 'react';
import {
  Wallet,
  TrendingUp,
  Receipt,
  Plus,
  FileDown,
  Trash2,
  ArrowUpRight,
} from 'lucide-react';
import { apiDelete, apiDownload, apiFetch, apiPatch, apiPost } from '@/api/client';
import type {
  FinanceSummary,
  GlobalFinanceEntry,
  GlobalInvoice,
  ProfitReport,
  Project,
} from '@/types/crm';
import {
  ENTRY_TYPE_LABELS,
  formatDate,
  formatMoney,
  INVOICE_STATUS_LABELS,
  PROJECT_COLUMNS,
} from '@/utils/format';
import { Modal } from '@/components/Modal';
import { useToast } from '@/components/ToastProvider';

interface FinancePageProps {
  onOpenDeal: (leadId: string) => void;
  onOpenProject: (projectId: string) => void;
}

export function FinancePage({ onOpenDeal, onOpenProject }: FinancePageProps) {
  const toast = useToast();
  const [tab, setTab] = useState<'overview' | 'invoices' | 'entries'>('overview');
  const [summary, setSummary] = useState<FinanceSummary | null>(null);
  const [profit, setProfit] = useState<ProfitReport | null>(null);
  const [invoices, setInvoices] = useState<GlobalInvoice[]>([]);
  const [entries, setEntries] = useState<GlobalFinanceEntry[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);

  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  // Create Entry Modal
  const [entryModal, setEntryModal] = useState(false);
  const [entryForm, setEntryForm] = useState({
    project_id: '',
    type: 'REVENUE',
    amount: '',
    is_planned: false,
    occurred_on: '',
    description: '',
  });

  // Create Invoice Modal
  const [invModal, setInvModal] = useState(false);
  const [invForm, setInvForm] = useState({
    project_id: '',
    number: '',
    amount: '',
    due_date: '',
  });

  async function load() {
    try {
      const pParams = new URLSearchParams();
      if (dateFrom) pParams.set('date_from', dateFrom);
      if (dateTo) pParams.set('date_to', dateTo);
      const [sum, prof, invs, ents, projs] = await Promise.all([
        apiFetch<FinanceSummary>('/finance/summary'),
        apiFetch<ProfitReport>(`/reports/profit${pParams.toString() ? `?${pParams}` : ''}`),
        apiFetch<GlobalInvoice[]>('/finance/invoices'),
        apiFetch<GlobalFinanceEntry[]>('/finance/entries'),
        apiFetch<Project[]>('/projects'),
      ]);
      setSummary(sum);
      setProfit(prof);
      setInvoices(invs);
      setEntries(ents);
      setProjects(projs);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки финансов');
    }
  }

  useEffect(() => {
    load();
  }, [dateFrom, dateTo]);

  async function createEntry(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiPost(`/finance/projects/${entryForm.project_id}/entries`, {
        type: entryForm.type,
        amount: Number(entryForm.amount),
        is_planned: entryForm.is_planned,
        occurred_on: entryForm.occurred_on || null,
        description: entryForm.description || null,
      });
      setEntryModal(false);
      setEntryForm({ project_id: '', type: 'REVENUE', amount: '', is_planned: false, occurred_on: '', description: '' });
      toast.success('Операция записана');
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка записи');
    }
  }

  async function createInvoice(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiPost(`/finance/projects/${invForm.project_id}/invoices`, {
        number: invForm.number.trim(),
        amount: Number(invForm.amount),
        due_date: invForm.due_date || null,
      });
      setInvModal(false);
      setInvForm({ project_id: '', number: '', amount: '', due_date: '' });
      toast.success('Счёт выставлен');
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания счёта');
    }
  }

  async function updateInvoiceStatus(invId: string, status: string) {
    try {
      await apiPatch(`/finance/invoices/${invId}`, { status });
      toast.success('Статус счёта обновлён');
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка обновления счёта');
    }
  }

  async function deleteEntry(id: string) {
    if (!window.confirm('Удалить финансовую запись?')) return;
    try {
      await apiDelete(`/finance/entries/${id}`);
      toast.success('Запись удалена');
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка удаления');
    }
  }

  const colLabel = (code: string) => PROJECT_COLUMNS.find((c) => c.code === code)?.label || code;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Финансы и прибыль</h1>
          <p className="page-subtitle">Сводка P&amp;L по проектам, плановая маржа по КП, счета и движение денежных средств</p>
        </div>
        <div className="page-actions">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => {
              setInvForm((f) => ({ ...f, project_id: projects[0]?.id || '' }));
              setInvModal(true);
            }}
          >
            <Receipt size={14} /> Выставить счёт
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              setEntryForm((f) => ({ ...f, project_id: projects[0]?.id || '' }));
              setEntryModal(true);
            }}
          >
            <Plus size={15} /> Новая операция
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Факт. выручка проектов</span>
            <span className="kpi-icon accent"><Wallet /></span>
          </div>
          <div className="kpi-value">{formatMoney(summary?.actual_revenue ?? 0, true)}</div>
          <div className="kpi-meta">План: {formatMoney(summary?.planned_revenue ?? 0, true)}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Валовая прибыль проектов</span>
            <span className="kpi-icon success"><TrendingUp /></span>
          </div>
          <div className="kpi-value success">{formatMoney(summary?.gross_margin ?? 0, true)}</div>
          <div className="kpi-meta">
            Расходы: {formatMoney(summary?.actual_costs ?? 0, true)}
            {summary?.gross_margin_percent != null ? ` · Маржа ${summary.gross_margin_percent}%` : ''}
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">План. прибыль по КП ({profit?.quotes ?? 0})</span>
            <span className="kpi-icon success"><ArrowUpRight /></span>
          </div>
          <div className="kpi-value success">{formatMoney(profit?.planned_profit ?? 0, true)}</div>
          <div className="kpi-meta">
            Выручка КП без НДС: {formatMoney(profit?.planned_revenue_without_vat ?? 0, true)}
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Неоплаченные счета</span>
            <span className="kpi-icon warning"><Receipt /></span>
          </div>
          <div className="kpi-value warning">{formatMoney(summary?.unpaid_invoices_total ?? 0, true)}</div>
          <div className="kpi-meta">
            {summary?.unpaid_invoices_count ?? 0} шт · Оплачено: {formatMoney(summary?.paid_invoices_total ?? 0, true)}
          </div>
        </div>
      </div>

      <div className="filter-bar" style={{ justifyContent: 'space-between' }}>
        <div className="segmented">
          <button type="button" className={`segmented-btn ${tab === 'overview' ? 'active' : ''}`} onClick={() => setTab('overview')}>
            Прибыль и P&amp;L
          </button>
          <button type="button" className={`segmented-btn ${tab === 'invoices' ? 'active' : ''}`} onClick={() => setTab('invoices')}>
            Счета ({invoices.length})
          </button>
          <button type="button" className={`segmented-btn ${tab === 'entries' ? 'active' : ''}`} onClick={() => setTab('entries')}>
            Движение средств ({entries.length})
          </button>
        </div>

        {tab === 'overview' && (
          <div className="row" style={{ gap: 8 }}>
            <span className="text-xs muted">Период КП:</span>
            <input type="date" className="input sm" style={{ width: 145 }} value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
            <span className="muted">—</span>
            <input type="date" className="input sm" style={{ width: 145 }} value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
          </div>
        )}
      </div>

      {tab === 'overview' && (
        <div className="stack" style={{ gap: 18 }}>
          {/* KP Profit Report Table */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">Отчёт по прибыли активных КП</span>
              <span className="badge success mono">
                Итого профит: {formatMoney(profit?.planned_profit ?? 0)}
              </span>
            </div>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>КП / Сделка</th>
                    <th style={{ textAlign: 'right' }}>Без НДС</th>
                    <th style={{ textAlign: 'right' }}>Закупка</th>
                    <th style={{ textAlign: 'right' }}>Профит</th>
                    <th style={{ textAlign: 'right' }}>Маржа</th>
                    <th>Дата</th>
                  </tr>
                </thead>
                <tbody>
                  {(profit?.items || []).map((item) => (
                    <tr key={item.id} className="clickable" onClick={() => onOpenDeal(item.lead_id)}>
                      <td>
                        <div className="fw-600">{item.lead_title}</div>
                        <div className="text-xs muted mono">{item.number} · {item.filename}</div>
                      </td>
                      <td className="mono" style={{ textAlign: 'right' }}>{formatMoney(item.total_without_vat)}</td>
                      <td className="mono muted" style={{ textAlign: 'right' }}>{formatMoney(item.purchase_rub)}</td>
                      <td className="mono fw-600" style={{ textAlign: 'right', color: 'var(--success)' }}>
                        {formatMoney(item.profit_rub)}
                      </td>
                      <td className="mono" style={{ textAlign: 'right' }}>
                        <span className={`badge ${item.margin_percent >= 25 ? 'success' : 'warning'}`}>
                          {item.margin_percent}%
                        </span>
                      </td>
                      <td className="mono text-xs muted">{formatDate(item.created_at)}</td>
                    </tr>
                  ))}
                  {!profit?.items?.length && (
                    <tr>
                      <td colSpan={6} className="muted" style={{ textAlign: 'center', padding: 30 }}>
                        Сохранённых КП за выбранный период нет
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Per-Project P&L Table */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">Экономика по проектам (план / факт)</span>
            </div>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Проект</th>
                    <th>Этап</th>
                    <th style={{ textAlign: 'right' }}>Выручка факт</th>
                    <th style={{ textAlign: 'right' }}>Расходы факт</th>
                    <th style={{ textAlign: 'right' }}>Маржа ₽</th>
                    <th style={{ textAlign: 'right' }}>Маржа %</th>
                  </tr>
                </thead>
                <tbody>
                  {(summary?.projects || []).map((row) => (
                    <tr key={row.project_id} className="clickable" onClick={() => onOpenProject(row.project_id)}>
                      <td className="fw-600">{row.project_name}</td>
                      <td><span className="badge">{colLabel(row.status)}</span></td>
                      <td className="mono" style={{ textAlign: 'right' }}>{formatMoney(row.actual_revenue)}</td>
                      <td className="mono muted" style={{ textAlign: 'right' }}>{formatMoney(row.actual_costs)}</td>
                      <td
                        className="mono fw-600"
                        style={{
                          textAlign: 'right',
                          color: Number(row.gross_margin) >= 0 ? 'var(--success)' : 'var(--danger)',
                        }}
                      >
                        {formatMoney(row.gross_margin)}
                      </td>
                      <td className="mono" style={{ textAlign: 'right' }}>
                        {row.gross_margin_percent != null ? `${row.gross_margin_percent}%` : '—'}
                      </td>
                    </tr>
                  ))}
                  {!summary?.projects.length && (
                    <tr>
                      <td colSpan={6} className="muted" style={{ textAlign: 'center', padding: 30 }}>
                        Проектов пока нет
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {tab === 'invoices' && (
        <div className="card">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Номер счёта</th>
                  <th>Проект</th>
                  <th style={{ textAlign: 'right' }}>Сумма</th>
                  <th>Срок оплаты</th>
                  <th>Статус</th>
                  <th style={{ width: 90 }}></th>
                </tr>
              </thead>
              <tbody>
                {invoices.map((inv) => (
                  <tr key={inv.id}>
                    <td className="mono fw-600">{inv.number}</td>
                    <td className="clickable" onClick={() => onOpenProject(inv.project_id)}>
                      {inv.project_name}
                    </td>
                    <td className="mono fw-600" style={{ textAlign: 'right' }}>{formatMoney(inv.amount)}</td>
                    <td className="mono text-xs muted">{formatDate(inv.due_date)}</td>
                    <td>
                      <select
                        className="select sm"
                        style={{ width: 135 }}
                        value={inv.status}
                        onChange={(e) => updateInvoiceStatus(inv.id, e.target.value)}
                      >
                        {Object.entries(INVOICE_STATUS_LABELS).map(([k, v]) => (
                          <option key={k} value={k}>
                            {v}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-secondary btn-xs"
                        onClick={() =>
                          apiDownload(`/documents/invoices/${inv.id}.pdf`, `invoice-${inv.number}.pdf`).catch((e) =>
                            toast.error(e.message),
                          )
                        }
                      >
                        <FileDown size={13} /> PDF
                      </button>
                    </td>
                  </tr>
                ))}
                {invoices.length === 0 && (
                  <tr>
                    <td colSpan={6} className="muted" style={{ textAlign: 'center', padding: 36 }}>
                      Счетов пока нет
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'entries' && (
        <div className="card">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Дата</th>
                  <th>Проект</th>
                  <th>Статья</th>
                  <th>Описание</th>
                  <th style={{ textAlign: 'right' }}>Сумма</th>
                  <th style={{ width: 60 }}></th>
                </tr>
              </thead>
              <tbody>
                {entries.map((e) => (
                  <tr key={e.id}>
                    <td className="mono text-xs muted">{formatDate(e.occurred_on || e.created_at)}</td>
                    <td className="fw-600">{e.project_name}</td>
                    <td>
                      <span className={`badge ${e.type === 'REVENUE' ? 'success' : ''}`}>
                        {ENTRY_TYPE_LABELS[e.type] || e.type}
                      </span>{' '}
                      {e.is_planned && <span className="badge">план</span>}
                    </td>
                    <td className="text-sm muted">{e.description || '—'}</td>
                    <td
                      className="mono fw-600"
                      style={{
                        textAlign: 'right',
                        color: e.type === 'REVENUE' ? 'var(--success)' : 'var(--ink-primary)',
                      }}
                    >
                      {e.type === 'REVENUE' ? '+' : '−'}
                      {formatMoney(e.amount)}
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-ghost btn-icon sm"
                        onClick={() => deleteEntry(e.id)}
                        title="Удалить запись"
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
                {entries.length === 0 && (
                  <tr>
                    <td colSpan={6} className="muted" style={{ textAlign: 'center', padding: 36 }}>
                      Финансовых операций пока нет
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* New Entry Modal */}
      <Modal open={entryModal} onClose={() => setEntryModal(false)} title="Новая финансовая операция">
        <form onSubmit={createEntry} className="stack">
          <label className="field">
            <span className="field-label">Проект *</span>
            <select
              className="select"
              required
              value={entryForm.project_id}
              onChange={(e) => setEntryForm({ ...entryForm, project_id: e.target.value })}
            >
              <option value="">Выберите проект...</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </label>
          <div className="grid-2">
            <label className="field">
              <span className="field-label">Статья *</span>
              <select
                className="select"
                value={entryForm.type}
                onChange={(e) => setEntryForm({ ...entryForm, type: e.target.value })}
              >
                {Object.entries(ENTRY_TYPE_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field-label">Сумма, ₽ *</span>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                className="input mono"
                value={entryForm.amount}
                onChange={(e) => setEntryForm({ ...entryForm, amount: e.target.value })}
              />
            </label>
          </div>
          <label className="field">
            <span className="field-label">Дата операции</span>
            <input
              type="date"
              className="input"
              value={entryForm.occurred_on}
              onChange={(e) => setEntryForm({ ...entryForm, occurred_on: e.target.value })}
            />
          </label>
          <label className="field">
            <span className="field-label">Комментарий</span>
            <input
              className="input"
              value={entryForm.description}
              onChange={(e) => setEntryForm({ ...entryForm, description: e.target.value })}
              placeholder="Оплата 80% по договору, закупка модулей и т.д."
            />
          </label>
          <label className="row text-sm" style={{ gap: 8 }}>
            <input
              type="checkbox"
              checked={entryForm.is_planned}
              onChange={(e) => setEntryForm({ ...entryForm, is_planned: e.target.checked })}
            />
            Это плановая сумма (не фактическая)
          </label>
          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setEntryModal(false)}>Отмена</button>
            <button type="submit" className="btn btn-primary">Сохранить</button>
          </div>
        </form>
      </Modal>

      {/* New Invoice Modal */}
      <Modal open={invModal} onClose={() => setInvModal(false)} title="Выставить счёт">
        <form onSubmit={createInvoice} className="stack">
          <label className="field">
            <span className="field-label">Проект *</span>
            <select
              className="select"
              required
              value={invForm.project_id}
              onChange={(e) => setInvForm({ ...invForm, project_id: e.target.value })}
            >
              <option value="">Выберите проект...</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </label>
          <div className="grid-2">
            <label className="field">
              <span className="field-label">Номер счёта *</span>
              <input
                className="input mono"
                required
                value={invForm.number}
                onChange={(e) => setInvForm({ ...invForm, number: e.target.value })}
                placeholder="СЧ-2026-001"
              />
            </label>
            <label className="field">
              <span className="field-label">Сумма, ₽ *</span>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                className="input mono"
                value={invForm.amount}
                onChange={(e) => setInvForm({ ...invForm, amount: e.target.value })}
              />
            </label>
          </div>
          <label className="field">
            <span className="field-label">Оплатить до</span>
            <input
              type="date"
              className="input"
              value={invForm.due_date}
              onChange={(e) => setInvForm({ ...invForm, due_date: e.target.value })}
            />
          </label>
          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setInvModal(false)}>Отмена</button>
            <button type="submit" className="btn btn-primary">Создать счёт</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
