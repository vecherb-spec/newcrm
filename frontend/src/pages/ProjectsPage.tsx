import React, { useEffect, useState } from 'react';
import {
  FolderKanban,
  LayoutGrid,
  List,
  Plus,
  RefreshCw,
  X,
  Briefcase,
  Package,
  CheckSquare,
  Wallet,
  Clock,
  FileDown,
} from 'lucide-react';
import { apiDownload, apiFetch, apiPatch, apiPost } from '@/api/client';
import type {
  GlobalFinanceEntry,
  GlobalInvoice,
  Lead,
  Project,
  ProjectDetail,
  SKU,
  TimelineEvent,
} from '@/types/crm';
import {
  ENTRY_TYPE_LABELS,
  formatDate,
  formatDateTime,
  formatMoney,
  INVOICE_STATUS_LABELS,
  PROJECT_COLUMNS,
} from '@/utils/format';
import { Drawer, Modal } from '@/components/Modal';
import { useToast } from '@/components/ToastProvider';

interface ProjectsPageProps {
  leads: Lead[];
  openProjectId: string | null;
  onClearOpenProject: () => void;
  onOpenDeal: (leadId: string) => void;
  onChanged: () => Promise<void>;
}

type ProjectTab = 'overview' | 'checklist' | 'finance' | 'specs' | 'timeline';

export function ProjectsPage({
  leads,
  openProjectId,
  onClearOpenProject,
  onOpenDeal,
  onChanged,
}: ProjectsPageProps) {
  const toast = useToast();
  const [viewMode, setViewMode] = useState<'board' | 'table'>('board');
  const [projects, setProjects] = useState<Project[]>([]);
  const [board, setBoard] = useState<Record<string, Project[]>>({});
  const [skus, setSkus] = useState<SKU[]>([]);
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const [dragCol, setDragCol] = useState<string | null>(null);

  // Create modal
  const [createOpen, setCreateOpen] = useState(false);
  const [newProject, setNewProject] = useState({
    name: '',
    lead_id: '',
    installation_address: '',
    installation_date: '',
  });

  // Project Detail Drawer
  const [detail, setDetail] = useState<ProjectDetail | null>(null);
  const [tab, setTab] = useState<ProjectTab>('overview');
  const [timeline, setTimeline] = useState<TimelineEvent[]>([]);
  const [entries, setEntries] = useState<GlobalFinanceEntry[]>([]);
  const [invoices, setInvoices] = useState<GlobalInvoice[]>([]);

  // Sub-forms inside Project Drawer
  const [noteBody, setNoteBody] = useState('');
  const [reserveForm, setReserveForm] = useState({ sku_id: '', quantity: '', note: '' });
  const [newTaskTitle, setNewTaskTitle] = useState('');
  const [newTaskAssignee, setNewTaskAssignee] = useState('');
  const [entryForm, setEntryForm] = useState({
    type: 'REVENUE',
    amount: '',
    is_planned: false,
    description: '',
  });
  const [invForm, setInvForm] = useState({ number: '', amount: '', due_date: '' });

  async function loadBoard() {
    try {
      const [list, brd, skuList] = await Promise.all([
        apiFetch<Project[]>('/projects'),
        apiFetch<{ columns: Record<string, Project[]> }>('/projects/board'),
        apiFetch<SKU[]>('/inventory/skus'),
      ]);
      setProjects(list);
      setBoard(brd.columns || {});
      setSkus(skuList);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки проектов');
    }
  }

  useEffect(() => {
    loadBoard();
  }, []);

  async function openProject(id: string) {
    try {
      const [proj, tl, ent, inv] = await Promise.all([
        apiFetch<ProjectDetail>(`/projects/${id}`),
        apiFetch<TimelineEvent[]>(`/projects/${id}/timeline`),
        apiFetch<GlobalFinanceEntry[]>(`/finance/projects/${id}/entries`),
        apiFetch<GlobalInvoice[]>(`/finance/projects/${id}/invoices`),
      ]);
      setDetail(proj);
      setTimeline(tl);
      setEntries(ent);
      setInvoices(inv);
      setTab('overview');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Не удалось открыть проект');
    }
  }

  useEffect(() => {
    if (openProjectId) {
      openProject(openProjectId);
      onClearOpenProject();
    }
  }, [openProjectId]);

  async function createProject(e: React.FormEvent) {
    e.preventDefault();
    try {
      const created = await apiPost<Project>('/projects', {
        name: newProject.name,
        lead_id: newProject.lead_id || null,
        installation_address: newProject.installation_address || null,
        installation_date: newProject.installation_date || null,
        create_default_tasks: true,
      });
      setCreateOpen(false);
      setNewProject({ name: '', lead_id: '', installation_address: '', installation_date: '' });
      toast.success('Проект создан');
      await loadBoard();
      await onChanged();
      openProject(created.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания проекта');
    }
  }

  async function moveProjectStatus(projectId: string, nextStatus: string) {
    try {
      await apiPatch(`/projects/${projectId}`, { status: nextStatus });
      toast.success('Статус проекта обновлён');
      await loadBoard();
      if (detail?.id === projectId) await openProject(projectId);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка обновления статуса');
    }
  }

  async function patchDetail(patch: Record<string, unknown>) {
    if (!detail) return;
    try {
      await apiPatch(`/projects/${detail.id}`, patch);
      toast.success('Проект обновлён');
      await loadBoard();
      await openProject(detail.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка обновления проекта');
    }
  }

  async function toggleProjectTask(taskId: string, currentStatus: string) {
    if (!detail) return;
    const nextStatus = currentStatus === 'DONE' ? 'TODO' : 'DONE';
    try {
      await apiPatch(`/projects/${detail.id}/tasks/${taskId}`, { status: nextStatus });
      await openProject(detail.id);
      await loadBoard();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка обновления чеклиста');
    }
  }

  async function addProjectTask(e: React.FormEvent) {
    e.preventDefault();
    if (!detail || !newTaskTitle.trim()) return;
    try {
      await apiPost(`/projects/${detail.id}/tasks`, {
        title: newTaskTitle.trim(),
        assignee: newTaskAssignee.trim() || null,
      });
      setNewTaskTitle('');
      setNewTaskAssignee('');
      toast.success('Пункт чеклиста добавлен');
      await openProject(detail.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка добавления пункта');
    }
  }

  async function reserveStock(e: React.FormEvent) {
    e.preventDefault();
    if (!detail) return;
    try {
      await apiPost(`/projects/${detail.id}/reservations`, {
        sku_id: reserveForm.sku_id,
        quantity: Number(reserveForm.quantity),
        note: reserveForm.note || null,
      });
      setReserveForm({ sku_id: '', quantity: '', note: '' });
      toast.success('Комплектующие зарезервированы под проект');
      await loadBoard();
      await openProject(detail.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка резервирования');
    }
  }

  async function addNote(e: React.FormEvent) {
    e.preventDefault();
    if (!detail || !noteBody.trim()) return;
    try {
      await apiPost(`/projects/${detail.id}/notes`, { body: noteBody.trim() });
      setNoteBody('');
      toast.success('Заметка добавлена');
      await openProject(detail.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка добавления заметки');
    }
  }

  async function addFinanceEntry(e: React.FormEvent) {
    e.preventDefault();
    if (!detail) return;
    try {
      await apiPost(`/finance/projects/${detail.id}/entries`, {
        type: entryForm.type,
        amount: Number(entryForm.amount),
        is_planned: entryForm.is_planned,
        description: entryForm.description || null,
      });
      setEntryForm({ type: 'REVENUE', amount: '', is_planned: false, description: '' });
      toast.success('Финансовая операция добавлена');
      await openProject(detail.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка операции');
    }
  }

  async function addInvoice(e: React.FormEvent) {
    e.preventDefault();
    if (!detail) return;
    try {
      await apiPost(`/finance/projects/${detail.id}/invoices`, {
        number: invForm.number.trim(),
        amount: Number(invForm.amount),
        due_date: invForm.due_date || null,
      });
      setInvForm({ number: '', amount: '', due_date: '' });
      toast.success('Счёт создан');
      await openProject(detail.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания счёта');
    }
  }

  async function updateInvoiceStatus(invId: string, status: string) {
    if (!detail) return;
    try {
      await apiPatch(`/finance/invoices/${invId}`, { status });
      toast.success('Статус счёта обновлён');
      await openProject(detail.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка обновления счёта');
    }
  }

  const colLabel = (code: string) => PROJECT_COLUMNS.find((c) => c.code === code)?.label || code;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Проекты и производство</h1>
          <p className="page-subtitle">
            Ведение заказов от закупки до монтажа и сдачи актов ({projects.length})
          </p>
        </div>
        <div className="page-actions">
          <div className="segmented">
            <button
              type="button"
              className={`segmented-btn ${viewMode === 'board' ? 'active' : ''}`}
              onClick={() => setViewMode('board')}
            >
              <LayoutGrid /> Доска
            </button>
            <button
              type="button"
              className={`segmented-btn ${viewMode === 'table' ? 'active' : ''}`}
              onClick={() => setViewMode('table')}
            >
              <List /> Таблица
            </button>
          </div>
          <button type="button" className="btn btn-secondary" onClick={loadBoard}>
            <RefreshCw size={14} /> Обновить
          </button>
          <button type="button" className="btn btn-primary" onClick={() => setCreateOpen(true)}>
            <Plus size={15} /> Новый проект
          </button>
        </div>
      </div>

      {viewMode === 'board' ? (
        <div className="kanban-board">
          {PROJECT_COLUMNS.map((col) => {
            const colProjects = board[col.code] || [];
            const colSum = colProjects.reduce((s, p) => s + Number(p.amount || 0), 0);
            return (
              <div
                key={col.code}
                className={`kanban-col ${dragCol === col.code ? 'drag-over' : ''}`}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragCol(col.code);
                }}
                onDragLeave={() => setDragCol(null)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragCol(null);
                  const id = draggingId || e.dataTransfer.getData('text/plain');
                  setDraggingId(null);
                  if (id) moveProjectStatus(id, col.code);
                }}
              >
                <div className="kanban-col-head">
                  <div className="kanban-col-title-row">
                    <span className="stage-dot" style={{ background: col.color }} />
                    <span className="kanban-col-title">{col.label}</span>
                    <span className="kanban-col-count">{colProjects.length}</span>
                  </div>
                  <div className="kanban-col-sum">{formatMoney(colSum)}</div>
                </div>
                <div className="kanban-cards">
                  {colProjects.map((p) => {
                    const done = p.tasks.filter((t) => t.status === 'DONE').length;
                    return (
                      <article
                        key={p.id}
                        draggable
                        onDragStart={(e) => {
                          setDraggingId(p.id);
                          e.dataTransfer.setData('text/plain', p.id);
                        }}
                        onDragEnd={() => {
                          setDraggingId(null);
                          setDragCol(null);
                        }}
                        onClick={() => openProject(p.id)}
                        className="deal-card"
                      >
                        <div className="deal-card-title">{p.name}</div>
                        {p.installation_address && (
                          <div className="deal-card-company">{p.installation_address}</div>
                        )}
                        <div className="row-between text-xs muted" style={{ marginTop: 8 }}>
                          <span>Чеклист: {done}/{p.tasks.length}</span>
                          {p.deadline && <span className="mono">{formatDate(p.deadline)}</span>}
                        </div>
                        <div className="deal-card-foot">
                          <span className={`deal-card-amount ${!p.amount ? 'empty' : ''}`}>
                            {p.amount ? formatMoney(p.amount) : 'Без суммы'}
                          </span>
                        </div>
                      </article>
                    );
                  })}
                  {colProjects.length === 0 && (
                    <div style={{ padding: '20px 8px', textAlign: 'center', fontSize: 12, color: 'var(--ink-faint)' }}>
                      Пусто
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="card">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Проект</th>
                  <th>Этап</th>
                  <th>Адрес монтажа</th>
                  <th>Дедлайн</th>
                  <th>Чеклист</th>
                  <th style={{ textAlign: 'right' }}>Бюджет</th>
                </tr>
              </thead>
              <tbody>
                {projects.map((p) => (
                  <tr key={p.id} className="clickable" onClick={() => openProject(p.id)}>
                    <td className="fw-600">{p.name}</td>
                    <td><span className="badge accent">{colLabel(p.status)}</span></td>
                    <td className="text-sm muted">{p.installation_address || '—'}</td>
                    <td className="mono text-xs">{formatDate(p.deadline)}</td>
                    <td className="mono text-xs">
                      {p.tasks.filter((t) => t.status === 'DONE').length}/{p.tasks.length}
                    </td>
                    <td className="mono fw-600" style={{ textAlign: 'right' }}>
                      {p.amount ? formatMoney(p.amount) : '—'}
                    </td>
                  </tr>
                ))}
                {projects.length === 0 && (
                  <tr>
                    <td colSpan={6} className="muted" style={{ textAlign: 'center', padding: 36 }}>
                      Проектов пока нет
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Create Project Modal */}
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Новый производственный проект"
        subtitle="Автоматически создастся базовый чеклист этапов"
      >
        <form onSubmit={createProject} className="stack">
          <label className="field">
            <span className="field-label">Название проекта *</span>
            <input
              className="input"
              required
              minLength={2}
              value={newProject.name}
              onChange={(e) => setNewProject({ ...newProject, name: e.target.value })}
              placeholder="Экран 4×2 м ТЦ Авиапарк"
            />
          </label>
          <label className="field">
            <span className="field-label">Связанная сделка (опционально)</span>
            <select
              className="select"
              value={newProject.lead_id}
              onChange={(e) => setNewProject({ ...newProject, lead_id: e.target.value })}
            >
              <option value="">Самостоятельный проект</option>
              {leads.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.title}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="field-label">Адрес объекта / монтажа</span>
            <input
              className="input"
              value={newProject.installation_address}
              onChange={(e) => setNewProject({ ...newProject, installation_address: e.target.value })}
              placeholder="Москва, Ходынский бульвар, 4"
            />
          </label>
          <label className="field">
            <span className="field-label">Плановая дата монтажа</span>
            <input
              type="date"
              className="input"
              value={newProject.installation_date}
              onChange={(e) => setNewProject({ ...newProject, installation_date: e.target.value })}
            />
          </label>
          <div className="row" style={{ justifyContent: 'flex-end', marginTop: 6 }}>
            <button type="button" className="btn btn-secondary" onClick={() => setCreateOpen(false)}>
              Отмена
            </button>
            <button type="submit" className="btn btn-primary">Создать проект</button>
          </div>
        </form>
      </Modal>

      {/* Project Workspace Drawer */}
      <Drawer
        open={Boolean(detail)}
        onClose={() => setDetail(null)}
        size="xl"
        header={
          detail && (
            <div>
              <div className="row-between" style={{ paddingBottom: 12, flexWrap: 'wrap' }}>
                <div>
                  <h2 style={{ fontSize: 19, fontWeight: 700 }}>{detail.name}</h2>
                  <p className="text-xs muted" style={{ marginTop: 3 }}>
                    {detail.installation_address || 'Адрес монтажа не указан'}
                    {detail.contact && ` · ${detail.contact.company || detail.contact.name}`}
                  </p>
                </div>
                <div className="row-wrap" style={{ gap: 8 }}>
                  <select
                    className="select sm"
                    style={{ width: 170 }}
                    value={detail.status}
                    onChange={(e) => moveProjectStatus(detail.id, e.target.value)}
                  >
                    {PROJECT_COLUMNS.map((c) => (
                      <option key={c.code} value={c.code}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                  <input
                    type="date"
                    className="input sm"
                    style={{ width: 150 }}
                    value={detail.deadline || ''}
                    onChange={(e) => patchDetail({ deadline: e.target.value || null })}
                    title="Дедлайн проекта"
                  />
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() =>
                      apiDownload(`/documents/acts/${detail.id}.pdf`, `act-${detail.id}.pdf`).catch((e) =>
                        toast.error(e.message),
                      )
                    }
                  >
                    <FileDown size={14} /> Акт PDF
                  </button>
                  {detail.lead_id && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => {
                        const lid = detail.lead_id!;
                        setDetail(null);
                        onOpenDeal(lid);
                      }}
                    >
                      <Briefcase size={14} /> Сделка
                    </button>
                  )}
                  <button type="button" className="btn btn-ghost btn-icon sm" onClick={() => setDetail(null)}>
                    <X size={18} />
                  </button>
                </div>
              </div>
              <div className="tabs">
                {[
                  { id: 'overview' as ProjectTab, label: 'Обзор и склад', icon: <Package /> },
                  { id: 'checklist' as ProjectTab, label: `Чеклист (${detail.tasks.length})`, icon: <CheckSquare /> },
                  { id: 'finance' as ProjectTab, label: 'Финансы и счета', icon: <Wallet /> },
                  { id: 'specs' as ProjectTab, label: 'ТЗ', icon: <FolderKanban /> },
                  { id: 'timeline' as ProjectTab, label: 'Лента', icon: <Clock /> },
                ].map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    className={`tab-btn ${tab === t.id ? 'active' : ''}`}
                    onClick={() => setTab(t.id)}
                  >
                    {t.icon} {t.label}
                  </button>
                ))}
              </div>
            </div>
          )
        }
      >
        {detail && (
          <div style={{ padding: 22 }} className="stack">
            {tab === 'overview' && (
              <>
                <div className="kpi-grid" style={{ marginBottom: 4 }}>
                  <div className="kpi-card">
                    <div className="kpi-label">Факт. выручка</div>
                    <div className="kpi-value">{formatMoney(detail.economics?.actual_revenue ?? 0)}</div>
                    <div className="kpi-meta">План: {formatMoney(detail.economics?.planned_revenue ?? 0)}</div>
                  </div>
                  <div className="kpi-card">
                    <div className="kpi-label">Факт. расходы</div>
                    <div className="kpi-value">{formatMoney(detail.economics?.actual_costs ?? 0)}</div>
                    <div className="kpi-meta">План: {formatMoney(detail.economics?.planned_costs ?? 0)}</div>
                  </div>
                  <div className="kpi-card">
                    <div className="kpi-label">Валовая маржа</div>
                    <div className="kpi-value success">{formatMoney(detail.economics?.gross_margin ?? 0)}</div>
                    <div className="kpi-meta">
                      {detail.economics?.gross_margin_percent != null
                        ? `${detail.economics.gross_margin_percent}%`
                        : 'Нет выручки'}
                    </div>
                  </div>
                  <div className="kpi-card">
                    <div className="kpi-label">Резерв / Монтажи</div>
                    <div className="kpi-value">
                      {detail.reserved_stock.length} / {detail.installations.length}
                    </div>
                    <div className="kpi-meta">Позиций на складе / выездов</div>
                  </div>
                </div>

                <div className="split-2">
                  <div className="card card-pad stack">
                    <h3 style={{ fontSize: 14.5, fontWeight: 600 }}>Резервирование комплектующих со склада</h3>
                    <form onSubmit={reserveStock} className="grid-2">
                      <select
                        className="select"
                        style={{ gridColumn: '1 / -1' }}
                        required
                        value={reserveForm.sku_id}
                        onChange={(e) => setReserveForm({ ...reserveForm, sku_id: e.target.value })}
                      >
                        <option value="">Выберите SKU...</option>
                        {skus.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.code} — {s.name} (доступно: {s.quantity_available} {s.unit})
                          </option>
                        ))}
                      </select>
                      <input
                        type="number"
                        step="0.001"
                        min="0.001"
                        required
                        className="input mono"
                        placeholder="Количество"
                        value={reserveForm.quantity}
                        onChange={(e) => setReserveForm({ ...reserveForm, quantity: e.target.value })}
                      />
                      <input
                        className="input"
                        placeholder="Комментарий"
                        value={reserveForm.note}
                        onChange={(e) => setReserveForm({ ...reserveForm, note: e.target.value })}
                      />
                      <button type="submit" className="btn btn-primary btn-sm" style={{ gridColumn: '1 / -1' }}>
                        Зарезервировать под проект
                      </button>
                    </form>

                    {detail.reserved_stock.length > 0 && (
                      <div className="stack" style={{ gap: 6, marginTop: 6 }}>
                        <div className="text-xs fw-600 muted">Зарезервировано:</div>
                        {detail.reserved_stock.map((item) => (
                          <div
                            key={item.sku_id}
                            className="row-between"
                            style={{ padding: '7px 10px', borderRadius: 7, background: 'var(--bg-subtle)' }}
                          >
                            <span className="text-sm">
                              <strong className="mono">{item.code}</strong> · {item.name}
                            </span>
                            <span className="badge accent mono">
                              {item.quantity} {item.unit}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="card card-pad stack">
                    <h3 style={{ fontSize: 14.5, fontWeight: 600 }}>Внутренние заметки проекта</h3>
                    <form onSubmit={addNote} className="row" style={{ gap: 8 }}>
                      <input
                        className="input"
                        required
                        value={noteBody}
                        onChange={(e) => setNoteBody(e.target.value)}
                        placeholder="Заметка для производства или монтажников..."
                      />
                      <button type="submit" className="btn btn-primary btn-sm">Добавить</button>
                    </form>
                    <div className="stack" style={{ gap: 8 }}>
                      {detail.notes.map((n) => (
                        <div
                          key={n.id}
                          style={{ padding: '9px 11px', borderRadius: 8, background: 'var(--bg-subtle)' }}
                        >
                          <div className="text-sm">{n.body}</div>
                          <div className="text-xs muted" style={{ marginTop: 3 }}>{formatDateTime(n.occurred_at)}</div>
                        </div>
                      ))}
                      {detail.notes.length === 0 && <p className="text-sm muted">Заметок пока нет</p>}
                    </div>
                  </div>
                </div>
              </>
            )}

            {tab === 'checklist' && (
              <div className="stack" style={{ gap: 14 }}>
                <form onSubmit={addProjectTask} className="card card-pad row-wrap">
                  <input
                    className="input"
                    style={{ flex: 2, minWidth: 220 }}
                    required
                    minLength={2}
                    placeholder="Новый этап / пункт чеклиста..."
                    value={newTaskTitle}
                    onChange={(e) => setNewTaskTitle(e.target.value)}
                  />
                  <input
                    className="input"
                    style={{ flex: 1, minWidth: 160 }}
                    placeholder="Исполнитель"
                    value={newTaskAssignee}
                    onChange={(e) => setNewTaskAssignee(e.target.value)}
                  />
                  <button type="submit" className="btn btn-primary btn-sm">
                    <Plus size={14} /> Добавить
                  </button>
                </form>

                <div className="card">
                  {detail.tasks.map((t) => (
                    <div
                      key={t.id}
                      className="row-between"
                      style={{ padding: '12px 16px', borderBottom: '1px solid var(--border-subtle)' }}
                    >
                      <label className="row" style={{ gap: 10, cursor: 'pointer', flex: 1 }}>
                        <input
                          type="checkbox"
                          checked={t.status === 'DONE'}
                          onChange={() => toggleProjectTask(t.id, t.status)}
                          style={{ width: 16, height: 16, accentColor: 'var(--success)' }}
                        />
                        <span
                          className="fw-600 text-sm"
                          style={{ textDecoration: t.status === 'DONE' ? 'line-through' : 'none' }}
                        >
                          {t.title}
                        </span>
                      </label>
                      <div className="row" style={{ gap: 10 }}>
                        {t.assignee && <span className="text-xs muted">{t.assignee}</span>}
                        <span className={`badge ${t.status === 'DONE' ? 'success' : ''}`}>{t.status}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {tab === 'finance' && (
              <div className="split-2">
                <div className="card card-pad stack">
                  <h3 style={{ fontSize: 14.5, fontWeight: 600 }}>Операции (доходы и расходы)</h3>
                  <form onSubmit={addFinanceEntry} className="grid-2">
                    <select
                      className="select"
                      value={entryForm.type}
                      onChange={(e) => setEntryForm({ ...entryForm, type: e.target.value })}
                    >
                      {Object.entries(ENTRY_TYPE_LABELS).map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                    <input
                      type="number"
                      step="0.01"
                      min="0.01"
                      required
                      className="input mono"
                      placeholder="Сумма ₽"
                      value={entryForm.amount}
                      onChange={(e) => setEntryForm({ ...entryForm, amount: e.target.value })}
                    />
                    <input
                      className="input"
                      style={{ gridColumn: '1 / -1' }}
                      placeholder="Описание операции"
                      value={entryForm.description}
                      onChange={(e) => setEntryForm({ ...entryForm, description: e.target.value })}
                    />
                    <label className="row text-xs" style={{ gap: 6 }}>
                      <input
                        type="checkbox"
                        checked={entryForm.is_planned}
                        onChange={(e) => setEntryForm({ ...entryForm, is_planned: e.target.checked })}
                      />
                      Плановая запись
                    </label>
                    <button type="submit" className="btn btn-primary btn-sm">Записать</button>
                  </form>

                  <div className="stack" style={{ gap: 6 }}>
                    {entries.map((e) => (
                      <div
                        key={e.id}
                        className="row-between"
                        style={{ padding: '8px 10px', borderRadius: 8, background: 'var(--bg-subtle)' }}
                      >
                        <div>
                          <div className="text-sm fw-600">
                            {ENTRY_TYPE_LABELS[e.type] || e.type}{' '}
                            {e.is_planned && <span className="badge">план</span>}
                          </div>
                          {e.description && <div className="text-xs muted">{e.description}</div>}
                        </div>
                        <span
                          className="mono fw-600 text-sm"
                          style={{ color: e.type === 'REVENUE' ? 'var(--success)' : 'var(--ink-primary)' }}
                        >
                          {e.type === 'REVENUE' ? '+' : '−'}
                          {formatMoney(e.amount)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="card card-pad stack">
                  <h3 style={{ fontSize: 14.5, fontWeight: 600 }}>Счета по проекту</h3>
                  <form onSubmit={addInvoice} className="grid-3">
                    <input
                      className="input"
                      required
                      placeholder="№ счёта"
                      value={invForm.number}
                      onChange={(e) => setInvForm({ ...invForm, number: e.target.value })}
                    />
                    <input
                      type="number"
                      step="0.01"
                      min="0.01"
                      required
                      className="input mono"
                      placeholder="Сумма ₽"
                      value={invForm.amount}
                      onChange={(e) => setInvForm({ ...invForm, amount: e.target.value })}
                    />
                    <input
                      type="date"
                      className="input"
                      value={invForm.due_date}
                      onChange={(e) => setInvForm({ ...invForm, due_date: e.target.value })}
                    />
                    <button type="submit" className="btn btn-primary btn-sm" style={{ gridColumn: '1 / -1' }}>
                      Выставить счёт
                    </button>
                  </form>

                  <div className="stack" style={{ gap: 8 }}>
                    {invoices.map((inv) => (
                      <div
                        key={inv.id}
                        className="row-between"
                        style={{ padding: '9px 11px', borderRadius: 8, background: 'var(--bg-subtle)' }}
                      >
                        <div>
                          <div className="fw-600 text-sm mono">Счёт № {inv.number}</div>
                          <div className="text-xs muted">
                            {formatMoney(inv.amount)} · до {formatDate(inv.due_date)}
                          </div>
                        </div>
                        <div className="row" style={{ gap: 6 }}>
                          <select
                            className="select sm"
                            style={{ width: 120 }}
                            value={inv.status}
                            onChange={(e) => updateInvoiceStatus(inv.id, e.target.value)}
                          >
                            {Object.entries(INVOICE_STATUS_LABELS).map(([k, v]) => (
                              <option key={k} value={k}>
                                {v}
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            className="btn btn-secondary btn-xs"
                            onClick={() =>
                              apiDownload(`/documents/invoices/${inv.id}.pdf`, `invoice-${inv.number}.pdf`).catch(
                                (err) => toast.error(err.message),
                              )
                            }
                          >
                            PDF
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {tab === 'specs' && (
              <div className="card card-pad">
                <h3 style={{ fontSize: 15, fontWeight: 600, marginBottom: 12 }}>Технические параметры проекта</h3>
                {Object.keys(detail.specs || {}).length === 0 ? (
                  <p className="text-sm muted">Техническая спецификация не заполнена</p>
                ) : (
                  <div className="grid-2">
                    {Object.entries(detail.specs || {}).map(([k, v]) => (
                      <div key={k} style={{ padding: '10px 12px', borderRadius: 8, background: 'var(--bg-subtle)' }}>
                        <div className="text-xs muted">{k}</div>
                        <div className="mono text-sm fw-600" style={{ marginTop: 3 }}>
                          {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {tab === 'timeline' && (
              <div className="stack" style={{ gap: 10 }}>
                {timeline.map((ev, idx) => (
                  <div key={`${ev.title}-${idx}`} className="card card-pad">
                    <div className="row-between">
                      <span className="fw-600 text-sm">{ev.title}</span>
                      <span className="text-xs muted mono">{formatDateTime(ev.at)}</span>
                    </div>
                    {ev.body && <p className="text-sm muted" style={{ marginTop: 4 }}>{ev.body}</p>}
                  </div>
                ))}
                {timeline.length === 0 && (
                  <div className="empty-state">
                    <Clock />
                    <span>Событий по проекту пока нет</span>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </Drawer>
    </div>
  );
}
