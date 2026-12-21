import React, { useEffect, useState } from 'react';
import {
  TrendingUp,
  Briefcase,
  AlertTriangle,
  CheckCircle2,
  FolderKanban,
  Package,
  MessageSquare,
  Wrench,
  Plus,
  ArrowRight,
  Clock,
} from 'lucide-react';
import { apiFetch, apiPost } from '@/api/client';
import type { CrmOverview, Lead, TaskDashboard, TaskItem } from '@/types/crm';
import type { NavSection } from '@/components/CommandPalette';
import { formatDateTime, formatMoney, stageColor } from '@/utils/format';
import { useToast } from '@/components/ToastProvider';

interface DashboardPageProps {
  leads: Lead[];
  onNavigate: (section: NavSection) => void;
  onOpenDeal: (leadId: string) => void;
  onNewDeal: () => void;
  onNewTask: () => void;
}

export function DashboardPage({
  leads,
  onNavigate,
  onOpenDeal,
  onNewDeal,
  onNewTask,
}: DashboardPageProps) {
  const toast = useToast();
  const [overview, setOverview] = useState<CrmOverview | null>(null);
  const [taskDash, setTaskDash] = useState<TaskDashboard | null>(null);
  const [todayTasks, setTodayTasks] = useState<TaskItem[]>([]);
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    try {
      const [ov, td, tasks] = await Promise.all([
        apiFetch<CrmOverview>('/crm/overview'),
        apiFetch<TaskDashboard>('/tasks/dashboard'),
        apiFetch<TaskItem[]>('/tasks?view=today'),
      ]);
      setOverview(ov);
      setTaskDash(td);
      setTodayTasks(tasks);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки обзора');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function completeTask(task: TaskItem) {
    try {
      await apiPost(`/tasks/${task.id}/complete`, {});
      toast.success(`Задача «${task.title}» выполнена`);
      load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Не удалось завершить задачу');
    }
  }

  const maxStageAmount = Math.max(
    1,
    ...(overview?.funnel.filter((s) => !s.is_lost).map((s) => s.amount) || [1]),
  );

  const attentionLeads = leads
    .filter((l) => l.next_contact_at && new Date(l.next_contact_at) < new Date() && l.status !== 'CLOSED_WON' && l.status !== 'CLOSED_LOST')
    .slice(0, 6);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Обзор бизнеса</h1>
          <p className="page-subtitle">Сводка по воронке продаж, задачам, производству и финансам в реальном времени</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn btn-secondary" onClick={onNewTask}>
            <Plus size={15} /> Задача
          </button>
          <button type="button" className="btn btn-primary" onClick={onNewDeal}>
            <Plus size={15} /> Новая сделка
          </button>
        </div>
      </div>

      {/* Primary KPI Strip */}
      <div className="kpi-grid">
        <div className="kpi-card clickable" onClick={() => onNavigate('deals')}>
          <div className="kpi-top">
            <span className="kpi-label">Активный pipeline</span>
            <span className="kpi-icon accent"><Briefcase /></span>
          </div>
          <div className="kpi-value">{formatMoney(overview?.pipeline_amount ?? 0, true)}</div>
          <div className="kpi-meta">{overview?.open_deals ?? 0} открытых сделок из {overview?.total_deals ?? 0}</div>
        </div>

        <div className="kpi-card clickable" onClick={() => onNavigate('finance')}>
          <div className="kpi-top">
            <span className="kpi-label">Успешные сделки / Прибыль КП</span>
            <span className="kpi-icon success"><TrendingUp /></span>
          </div>
          <div className="kpi-value success">{formatMoney(overview?.won_amount ?? 0, true)}</div>
          <div className="kpi-meta">План. прибыль по КП: {formatMoney(overview?.planned_profit ?? 0, true)}</div>
        </div>

        <div className="kpi-card clickable" onClick={() => onNavigate('tasks')}>
          <div className="kpi-top">
            <span className="kpi-label">Задачи и просрочка</span>
            <span className={`kpi-icon ${(taskDash?.overdue || 0) > 0 ? 'danger' : 'accent'}`}>
              <Clock />
            </span>
          </div>
          <div className={`kpi-value ${(taskDash?.overdue || 0) > 0 ? 'danger' : ''}`}>
            {taskDash?.today ?? 0} <span style={{ fontSize: 14, fontWeight: 500, color: 'var(--ink-muted)' }}>на сегодня</span>
          </div>
          <div className="kpi-meta">
            Просрочено: {taskDash?.overdue ?? 0} · КП без ответа: {taskDash?.no_response_proposals ?? 0}
          </div>
        </div>

        <div className="kpi-card clickable" onClick={() => onNavigate('projects')}>
          <div className="kpi-top">
            <span className="kpi-label">Производство и монтажи</span>
            <span className="kpi-icon warning"><FolderKanban /></span>
          </div>
          <div className="kpi-value">{overview?.active_projects ?? 0} <span style={{ fontSize: 14, fontWeight: 500, color: 'var(--ink-muted)' }}>проектов</span></div>
          <div className="kpi-meta">
            Активных монтажей: {overview?.active_installations ?? 0} · Низкий остаток: {overview?.low_stock_skus ?? 0} SKU
          </div>
        </div>
      </div>

      {/* Operations Quick Badges */}
      <div className="grid-4" style={{ marginBottom: 20 }}>
        <button type="button" className="card card-pad row-between" style={{ border: '1px solid var(--border-subtle)', textAlign: 'left' }} onClick={() => onNavigate('inbox')}>
          <div className="row" style={{ gap: 10 }}>
            <MessageSquare size={17} style={{ color: 'var(--accent)' }} />
            <div>
              <div className="text-xs muted">Непрочитанные чаты</div>
              <div className="fw-600 mono">{overview?.unread_messages ?? 0}</div>
            </div>
          </div>
          <ArrowRight size={15} className="muted" />
        </button>

        <button type="button" className="card card-pad row-between" style={{ border: '1px solid var(--border-subtle)', textAlign: 'left' }} onClick={() => onNavigate('warehouse')}>
          <div className="row" style={{ gap: 10 }}>
            <Package size={17} style={{ color: (overview?.low_stock_skus || 0) > 0 ? 'var(--danger)' : 'var(--success)' }} />
            <div>
              <div className="text-xs muted">Критичный остаток</div>
              <div className="fw-600 mono">{overview?.low_stock_skus ?? 0} SKU</div>
            </div>
          </div>
          <ArrowRight size={15} className="muted" />
        </button>

        <button type="button" className="card card-pad row-between" style={{ border: '1px solid var(--border-subtle)', textAlign: 'left' }} onClick={() => onNavigate('installations')}>
          <div className="row" style={{ gap: 10 }}>
            <Wrench size={17} style={{ color: 'var(--warning)' }} />
            <div>
              <div className="text-xs muted">Выезды бригад</div>
              <div className="fw-600 mono">{overview?.active_installations ?? 0}</div>
            </div>
          </div>
          <ArrowRight size={15} className="muted" />
        </button>

        <button type="button" className="card card-pad row-between" style={{ border: '1px solid var(--border-subtle)', textAlign: 'left' }} onClick={() => onNavigate('deals')}>
          <div className="row" style={{ gap: 10 }}>
            <AlertTriangle size={17} style={{ color: (overview?.overdue_deals || 0) > 0 ? 'var(--danger)' : 'var(--ink-muted)' }} />
            <div>
              <div className="text-xs muted">Просроченные сделки</div>
              <div className="fw-600 mono">{overview?.overdue_deals ?? 0}</div>
            </div>
          </div>
          <ArrowRight size={15} className="muted" />
        </button>
      </div>

      {/* Main Split: Funnel + Tasks/Managers */}
      <div className="split-2">
        <div className="stack" style={{ gap: 18 }}>
          {/* Visual Funnel */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">Воронка продаж по этапам</span>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => onNavigate('deals')}>
                Открыть воронку <ArrowRight size={14} />
              </button>
            </div>
            <div className="card-pad stack" style={{ gap: 12 }}>
              {loading && !overview && <p className="muted text-sm">Загружаем аналитику...</p>}
              {overview?.funnel.map((stage) => {
                const pct = Math.min(100, Math.round((stage.amount / maxStageAmount) * 100));
                const color = stageColor(stage.code, stage.is_won, stage.is_lost);
                return (
                  <div key={stage.code} style={{ cursor: 'pointer' }} onClick={() => onNavigate('deals')}>
                    <div className="row-between" style={{ marginBottom: 5 }}>
                      <div className="row" style={{ gap: 8 }}>
                        <span className="stage-dot" style={{ background: color }} />
                        <span className="text-sm fw-600">{stage.name}</span>
                        <span className="badge">{stage.count}</span>
                      </div>
                      <span className="mono text-sm fw-600">{formatMoney(stage.amount)}</span>
                    </div>
                    <div className="funnel-bar-track">
                      <div
                        className="funnel-bar-fill"
                        style={{ width: `${stage.count > 0 ? Math.max(4, pct) : 0}%`, background: color }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Overdue Deals Attention */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">Требуют внимания (просроченный контакт)</span>
              <span className={`badge ${attentionLeads.length > 0 ? 'danger' : 'success'}`}>
                {attentionLeads.length}
              </span>
            </div>
            {attentionLeads.length === 0 ? (
              <div className="empty-state" style={{ padding: '28px 16px' }}>
                <CheckCircle2 size={28} style={{ color: 'var(--success)' }} />
                <span className="text-sm">Просроченных сделок нет — отличный темп!</span>
              </div>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <tbody>
                    {attentionLeads.map((lead) => (
                      <tr key={lead.id} className="clickable" onClick={() => onOpenDeal(lead.id)}>
                        <td>
                          <div className="fw-600">{lead.title}</div>
                          <div className="text-xs muted">{lead.contact?.company || lead.contact?.name || 'Клиент не указан'}</div>
                        </td>
                        <td className="mono text-xs" style={{ color: 'var(--danger)' }}>
                          {formatDateTime(lead.next_contact_at)}
                        </td>
                        <td className="mono fw-600" style={{ textAlign: 'right' }}>
                          {lead.amount ? formatMoney(lead.amount) : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        <div className="stack" style={{ gap: 18 }}>
          {/* Today's Tasks */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">Задачи на сегодня</span>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => onNavigate('tasks')}>
                Все задачи <ArrowRight size={14} />
              </button>
            </div>
            <div className="card-pad stack" style={{ gap: 8 }}>
              {todayTasks.length === 0 ? (
                <p className="muted text-sm" style={{ textAlign: 'center', padding: '16px 0' }}>
                  На сегодня задач нет
                </p>
              ) : (
                todayTasks.slice(0, 7).map((task) => (
                  <div
                    key={task.id}
                    className="row"
                    style={{
                      padding: '8px 10px',
                      borderRadius: 8,
                      background: 'var(--bg-subtle)',
                      alignItems: 'flex-start',
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={task.status === 'DONE'}
                      onChange={() => completeTask(task)}
                      style={{ marginTop: 3, accentColor: 'var(--accent)', cursor: 'pointer' }}
                    />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div
                        className="text-sm fw-600"
                        style={{ textDecoration: task.status === 'DONE' ? 'line-through' : 'none' }}
                      >
                        {task.title}
                      </div>
                      <div className="text-xs muted">
                        {task.due_at ? formatDateTime(task.due_at) : 'Без срока'}
                        {task.lead && (
                          <>
                            {' · '}
                            <button
                              type="button"
                              className="btn btn-ghost btn-xs"
                              style={{ padding: 0, height: 'auto', color: 'var(--accent)' }}
                              onClick={() => onOpenDeal(task.lead!.id)}
                            >
                              {task.lead.title}
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Manager Leaderboard */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">Нагрузка по менеджерам</span>
            </div>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Менеджер</th>
                    <th>В работе</th>
                    <th style={{ textAlign: 'right' }}>Pipeline</th>
                    <th style={{ textAlign: 'right' }}>Выиграно</th>
                  </tr>
                </thead>
                <tbody>
                  {(overview?.managers || []).map((m) => (
                    <tr key={m.user_id}>
                      <td className="fw-600">{m.name}</td>
                      <td className="mono">{m.open_count}</td>
                      <td className="mono" style={{ textAlign: 'right' }}>{formatMoney(m.pipeline, true)}</td>
                      <td className="mono" style={{ textAlign: 'right', color: 'var(--success)' }}>
                        {formatMoney(m.won, true)}
                      </td>
                    </tr>
                  ))}
                  {!overview?.managers.length && (
                    <tr>
                      <td colSpan={4} className="muted" style={{ textAlign: 'center', padding: 20 }}>
                        Сделок пока нет
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
