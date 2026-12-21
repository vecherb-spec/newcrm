import React, { useEffect, useMemo, useState } from 'react';
import {
  CheckSquare,
  Calendar,
  List,
  Plus,
  Trash2,
  AlertTriangle,
  Clock,
  Briefcase,
} from 'lucide-react';
import { apiDelete, apiFetch, apiPatch, apiPost } from '@/api/client';
import type { ProposalNoResponse, TaskDashboard, TaskItem, User } from '@/types/crm';
import { formatDate, formatDateTime, PRIORITY_LABELS } from '@/utils/format';
import { useToast } from '@/components/ToastProvider';

interface TasksPageProps {
  users: User[];
  onOpenDeal: (leadId: string) => void;
  onNewTask: () => void;
  refreshSignal: number;
}

type TaskTab = 'today' | 'overdue' | 'week' | 'all' | 'no_response';

export function TasksPage({ users, onOpenDeal, onNewTask, refreshSignal }: TasksPageProps) {
  const toast = useToast();
  const [view, setView] = useState<TaskTab>('today');
  const [mode, setMode] = useState<'list' | 'calendar'>('list');
  const [responsibleId, setResponsibleId] = useState('');
  const [dashboard, setDashboard] = useState<TaskDashboard>({
    today: 0,
    overdue: 0,
    week: 0,
    no_response_proposals: 0,
  });
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [calendarTasks, setCalendarTasks] = useState<TaskItem[]>([]);
  const [noResponse, setNoResponse] = useState<ProposalNoResponse[]>([]);

  async function load() {
    try {
      const dash = await apiFetch<TaskDashboard>('/tasks/dashboard');
      setDashboard(dash);

      if (view === 'no_response') {
        const flags = await apiFetch<ProposalNoResponse[]>('/tasks/proposal-no-response');
        setNoResponse(flags);
      } else {
        const params = new URLSearchParams({ view });
        if (responsibleId) params.set('responsible_user_id', responsibleId);
        const list = await apiFetch<TaskItem[]>(`/tasks?${params}`);
        setTasks(list);
      }

      if (mode === 'calendar') {
        const cal = await apiFetch<TaskItem[]>('/tasks/calendar');
        setCalendarTasks(cal);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки задач');
    }
  }

  useEffect(() => {
    load();
  }, [view, mode, responsibleId, refreshSignal]);

  async function toggleTask(task: TaskItem) {
    try {
      if (task.status !== 'DONE') {
        await apiPost(`/tasks/${task.id}/complete`, {});
        toast.success('Задача выполнена');
      } else {
        await apiPatch(`/tasks/${task.id}`, { is_completed: false });
        toast.info('Задача возвращена в работу');
      }
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка обновления');
    }
  }

  async function handleDelete(task: TaskItem) {
    if (!window.confirm(`Удалить задачу «${task.title}»?`)) return;
    try {
      await apiDelete(`/tasks/${task.id}`);
      toast.success('Задача удалена');
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка удаления');
    }
  }

  const calendarGroups = useMemo(() => {
    const groups = new Map<string, TaskItem[]>();
    calendarTasks.forEach((t) => {
      const key = t.due_at ? t.due_at.slice(0, 10) : 'без-срока';
      groups.set(key, [...(groups.get(key) || []), t]);
    });
    return Array.from(groups.entries()).sort(([a], [b]) => a.localeCompare(b));
  }, [calendarTasks]);

  function priorityBadge(p: string) {
    if (p === 'URGENT') return 'danger';
    if (p === 'HIGH') return 'warning';
    if (p === 'LOW') return '';
    return 'accent';
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Задачи</h1>
          <p className="page-subtitle">Рабочий план менеджеров, контроль сроков и КП без ответа</p>
        </div>
        <div className="page-actions">
          <div className="segmented">
            <button
              type="button"
              className={`segmented-btn ${mode === 'list' ? 'active' : ''}`}
              onClick={() => setMode('list')}
            >
              <List /> Список
            </button>
            <button
              type="button"
              className={`segmented-btn ${mode === 'calendar' ? 'active' : ''}`}
              onClick={() => setMode('calendar')}
            >
              <Calendar /> Календарь
            </button>
          </div>
          <button type="button" className="btn btn-primary" onClick={onNewTask}>
            <Plus size={15} /> Новая задача
          </button>
        </div>
      </div>

      {/* KPI Clickable Tabs */}
      <div className="kpi-grid">
        <div
          className="kpi-card clickable"
          style={view === 'today' ? { borderColor: 'var(--accent)' } : undefined}
          onClick={() => { setMode('list'); setView('today'); }}
        >
          <div className="kpi-label">На сегодня</div>
          <div className="kpi-value">{dashboard.today}</div>
        </div>
        <div
          className="kpi-card clickable"
          style={view === 'overdue' ? { borderColor: 'var(--danger)' } : undefined}
          onClick={() => { setMode('list'); setView('overdue'); }}
        >
          <div className="kpi-label">Просрочено</div>
          <div className={`kpi-value ${dashboard.overdue > 0 ? 'danger' : ''}`}>{dashboard.overdue}</div>
        </div>
        <div
          className="kpi-card clickable"
          style={view === 'week' ? { borderColor: 'var(--accent)' } : undefined}
          onClick={() => { setMode('list'); setView('week'); }}
        >
          <div className="kpi-label">На неделю</div>
          <div className="kpi-value">{dashboard.week}</div>
        </div>
        <div
          className="kpi-card clickable"
          style={view === 'no_response' ? { borderColor: 'var(--warning)' } : undefined}
          onClick={() => { setMode('list'); setView('no_response'); }}
        >
          <div className="kpi-label">КП без ответа (&gt;3 дн.)</div>
          <div className={`kpi-value ${dashboard.no_response_proposals > 0 ? 'warning' : ''}`}>
            {dashboard.no_response_proposals}
          </div>
        </div>
      </div>

      {mode === 'list' ? (
        <div className="card">
          <div className="card-header" style={{ flexWrap: 'wrap' }}>
            <div className="segmented">
              {[
                { id: 'today' as TaskTab, label: 'Сегодня' },
                { id: 'overdue' as TaskTab, label: 'Просрочено' },
                { id: 'week' as TaskTab, label: 'Неделя' },
                { id: 'all' as TaskTab, label: 'Все' },
                { id: 'no_response' as TaskTab, label: 'КП без ответа' },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className={`segmented-btn ${view === t.id ? 'active' : ''}`}
                  onClick={() => setView(t.id)}
                >
                  {t.label}
                </button>
              ))}
            </div>

            {view !== 'no_response' && (
              <select
                className="select sm"
                style={{ width: 200 }}
                value={responsibleId}
                onChange={(e) => setResponsibleId(e.target.value)}
              >
                <option value="">Все сотрудники</option>
                {users.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name}
                  </option>
                ))}
              </select>
            )}
          </div>

          {view === 'no_response' ? (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Сделка</th>
                    <th>Клиент</th>
                    <th>Последняя активность</th>
                    <th>Без ответа</th>
                  </tr>
                </thead>
                <tbody>
                  {noResponse.map((item) => (
                    <tr key={item.lead_id} className="clickable" onClick={() => onOpenDeal(item.lead_id)}>
                      <td className="fw-600">{item.title}</td>
                      <td>{item.contact_name || '—'}</td>
                      <td className="mono text-xs muted">{formatDateTime(item.last_activity_at)}</td>
                      <td>
                        <span className="badge warning">
                          <AlertTriangle size={12} /> {item.days_without_activity} дн.
                        </span>
                      </td>
                    </tr>
                  ))}
                  {noResponse.length === 0 && (
                    <tr>
                      <td colSpan={4} className="muted" style={{ textAlign: 'center', padding: 36 }}>
                        Все отправленные КП в работе — зависших нет
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          ) : (
            <div>
              {tasks.map((task) => {
                const overdue =
                  task.due_at && new Date(task.due_at) < new Date() && task.status !== 'DONE';
                return (
                  <div
                    key={task.id}
                    className="row-between"
                    style={{
                      padding: '12px 18px',
                      borderBottom: '1px solid var(--border-subtle)',
                      gap: 14,
                    }}
                  >
                    <div className="row" style={{ gap: 12, flex: 1, minWidth: 0, alignItems: 'flex-start' }}>
                      <input
                        type="checkbox"
                        checked={task.status === 'DONE'}
                        onChange={() => toggleTask(task)}
                        style={{ marginTop: 4, width: 16, height: 16, accentColor: 'var(--accent)', cursor: 'pointer' }}
                      />
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div className="row-wrap" style={{ gap: 6 }}>
                          <span
                            className="fw-600"
                            style={{
                              textDecoration: task.status === 'DONE' ? 'line-through' : 'none',
                              color: task.status === 'DONE' ? 'var(--ink-muted)' : 'var(--ink-primary)',
                            }}
                          >
                            {task.title}
                          </span>
                          <span className={`badge ${priorityBadge(task.priority)}`}>
                            {PRIORITY_LABELS[task.priority] || task.priority}
                          </span>
                          {overdue && <span className="badge danger">просрочено</span>}
                        </div>
                        <div className="row-wrap text-xs muted" style={{ marginTop: 4, gap: 10 }}>
                          <span className="row" style={{ gap: 4 }}>
                            <Clock size={12} /> {task.due_at ? formatDateTime(task.due_at) : 'Без срока'}
                          </span>
                          {task.lead && (
                            <button
                              type="button"
                              className="btn btn-ghost btn-xs"
                              style={{ padding: 0, height: 'auto', color: 'var(--accent)' }}
                              onClick={() => onOpenDeal(task.lead!.id)}
                            >
                              <Briefcase size={12} /> {task.lead.title}
                            </button>
                          )}
                          {task.responsible_user && <span>{task.responsible_user.full_name}</span>}
                        </div>
                      </div>
                    </div>

                    <button
                      type="button"
                      className="btn btn-ghost btn-icon sm"
                      onClick={() => handleDelete(task)}
                      title="Удалить задачу"
                      style={{ color: 'var(--ink-muted)' }}
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                );
              })}
              {tasks.length === 0 && (
                <div className="empty-state">
                  <CheckSquare />
                  <span>В этом списке задач нет</span>
                </div>
              )}
            </div>
          )}
        </div>
      ) : (
        <div className="grid-3">
          {calendarGroups.map(([day, items]) => (
            <div key={day} className="card">
              <div className="card-header">
                <span className="card-title">{day === 'без-срока' ? 'Без срока' : formatDate(day)}</span>
                <span className="badge">{items.length}</span>
              </div>
              <div className="card-pad stack" style={{ gap: 8 }}>
                {items.map((t) => (
                  <div
                    key={t.id}
                    style={{
                      padding: '9px 11px',
                      borderRadius: 8,
                      background: 'var(--bg-subtle)',
                      border: '1px solid var(--border-subtle)',
                    }}
                  >
                    <label className="row" style={{ gap: 8, alignItems: 'flex-start', cursor: 'pointer' }}>
                      <input
                        type="checkbox"
                        checked={t.status === 'DONE'}
                        onChange={() => toggleTask(t)}
                        style={{ marginTop: 3, accentColor: 'var(--accent)' }}
                      />
                      <div style={{ minWidth: 0 }}>
                        <div className="text-sm fw-600">{t.title}</div>
                        <div className="text-xs muted">
                          {t.due_at ? new Date(t.due_at).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' }) : ''}
                          {t.lead ? ` · ${t.lead.title}` : ''}
                        </div>
                      </div>
                    </label>
                  </div>
                ))}
              </div>
            </div>
          ))}
          {calendarGroups.length === 0 && (
            <div className="card empty-state" style={{ gridColumn: '1 / -1' }}>
              <Calendar />
              <span>На ближайшие 30 дней задач с датой нет</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
