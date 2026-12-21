import React, { useMemo, useState } from 'react';
import {
  LayoutGrid,
  List,
  Plus,
  Search,
  Phone,
  Building2,
  Clock,
  CheckCircle2,
  AlertCircle,
} from 'lucide-react';
import { apiPatch } from '@/api/client';
import type { Lead, PipelineStage, User } from '@/types/crm';
import { formatDateTime, formatMoney, initials, stageColor } from '@/utils/format';
import { useToast } from '@/components/ToastProvider';

interface DealsPageProps {
  leads: Lead[];
  stages: PipelineStage[];
  users: User[];
  currentUser: User;
  onRefresh: () => Promise<void>;
  onOpenDeal: (leadId: string) => void;
  onNewDeal: () => void;
}

export function DealsPage({
  leads,
  stages,
  users,
  currentUser,
  onRefresh,
  onOpenDeal,
  onNewDeal,
}: DealsPageProps) {
  const toast = useToast();
  const [viewMode, setViewMode] = useState<'kanban' | 'table'>('kanban');
  const [query, setQuery] = useState('');
  const [stageFilter, setStageFilter] = useState('');
  const [responsibleFilter, setResponsibleFilter] = useState('');
  const [onlyOverdue, setOnlyOverdue] = useState(false);
  const [onlyMine, setOnlyMine] = useState(false);
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const [dragOverStage, setDragOverStage] = useState<string | null>(null);

  const stageMap = useMemo(() => {
    const map = new Map<string, PipelineStage>();
    stages.forEach((s) => map.set(s.code, s));
    return map;
  }, [stages]);

  function isTerminal(code: string) {
    const st = stageMap.get(code);
    return st ? st.is_won || st.is_lost : code === 'CLOSED_WON' || code === 'CLOSED_LOST';
  }

  function isOverdue(lead: Lead) {
    return Boolean(
      lead.next_contact_at &&
        new Date(lead.next_contact_at) < new Date() &&
        !isTerminal(lead.status),
    );
  }

  const filteredLeads = useMemo(() => {
    const q = query.trim().toLowerCase();
    return leads.filter((lead) => {
      if (stageFilter && lead.status !== stageFilter) return false;
      if (responsibleFilter && lead.responsible_user_id !== responsibleFilter) return false;
      if (onlyMine && lead.responsible_user_id !== currentUser.id) return false;
      if (onlyOverdue && !isOverdue(lead)) return false;
      if (q) {
        const hay = [
          lead.title,
          lead.contact?.name,
          lead.contact?.company,
          lead.contact?.phone,
          lead.contact?.inn,
          lead.source,
        ]
          .filter(Boolean)
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [leads, query, stageFilter, responsibleFilter, onlyMine, onlyOverdue, currentUser.id, stageMap]);

  const openDeals = filteredLeads.filter((l) => !isTerminal(l.status));
  const pipelineTotal = openDeals.reduce((acc, l) => acc + Number(l.amount || 0), 0);
  const wonTotal = filteredLeads
    .filter((l) => stageMap.get(l.status)?.is_won || l.status === 'CLOSED_WON')
    .reduce((acc, l) => acc + Number(l.amount || 0), 0);
  const overdueCount = filteredLeads.filter(isOverdue).length;

  async function moveLeadStage(leadId: string, nextStatus: string) {
    const lead = leads.find((l) => l.id === leadId);
    if (!lead || lead.status === nextStatus) return;
    try {
      await apiPatch(`/leads/${leadId}`, { status: nextStatus });
      const st = stageMap.get(nextStatus);
      toast.success(`Сделка перемещена в «${st?.name || nextStatus}»`);
      await onRefresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Не удалось изменить этап');
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Воронка сделок</h1>
          <p className="page-subtitle">
            {openDeals.length} в работе на{' '}
            <strong className="mono">{formatMoney(pipelineTotal)}</strong>
            {wonTotal > 0 && (
              <>
                {' · '}Выиграно: <strong className="mono" style={{ color: 'var(--success)' }}>{formatMoney(wonTotal)}</strong>
              </>
            )}
            {overdueCount > 0 && (
              <>
                {' · '}
                <span style={{ color: 'var(--danger)', fontWeight: 600 }}>
                  Просрочено: {overdueCount}
                </span>
              </>
            )}
          </p>
        </div>
        <div className="page-actions">
          <div className="segmented">
            <button
              type="button"
              className={`segmented-btn ${viewMode === 'kanban' ? 'active' : ''}`}
              onClick={() => setViewMode('kanban')}
            >
              <LayoutGrid /> Канбан
            </button>
            <button
              type="button"
              className={`segmented-btn ${viewMode === 'table' ? 'active' : ''}`}
              onClick={() => setViewMode('table')}
            >
              <List /> Список
            </button>
          </div>
          <button type="button" className="btn btn-primary" onClick={onNewDeal}>
            <Plus size={15} /> Новая сделка
          </button>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="filter-bar">
        <div className="search-wrap">
          <Search />
          <input
            className="input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Поиск по сделке, компании, телефону, ИНН..."
          />
        </div>
        <select
          className="select"
          value={stageFilter}
          onChange={(e) => setStageFilter(e.target.value)}
        >
          <option value="">Все этапы</option>
          {stages.map((s) => (
            <option key={s.code} value={s.code}>
              {s.name}
            </option>
          ))}
        </select>
        <select
          className="select"
          value={responsibleFilter}
          onChange={(e) => setResponsibleFilter(e.target.value)}
        >
          <option value="">Все ответственные</option>
          {users.map((u) => (
            <option key={u.id} value={u.id}>
              {u.full_name}
            </option>
          ))}
        </select>
        <button
          type="button"
          className={`btn btn-sm ${onlyMine ? 'btn-primary' : 'btn-secondary'}`}
          onClick={() => setOnlyMine((v) => !v)}
        >
          Только мои
        </button>
        <button
          type="button"
          className={`btn btn-sm ${onlyOverdue ? 'btn-danger' : 'btn-secondary'}`}
          onClick={() => setOnlyOverdue((v) => !v)}
        >
          <AlertCircle size={14} /> Просрочено {overdueCount > 0 ? `(${overdueCount})` : ''}
        </button>
      </div>

      {/* Kanban View */}
      {viewMode === 'kanban' ? (
        <div className="kanban-board">
          {stages.map((stage) => {
            const colLeads = filteredLeads.filter((l) => l.status === stage.code);
            const colSum = colLeads.reduce((s, l) => s + Number(l.amount || 0), 0);
            const dot = stageColor(stage.code, stage.is_won, stage.is_lost);
            return (
              <div
                key={stage.code}
                className={`kanban-col ${dragOverStage === stage.code ? 'drag-over' : ''}`}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOverStage(stage.code);
                }}
                onDragLeave={() => setDragOverStage(null)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragOverStage(null);
                  const id = draggingId || e.dataTransfer.getData('text/plain');
                  setDraggingId(null);
                  if (id) moveLeadStage(id, stage.code);
                }}
              >
                <div className="kanban-col-head">
                  <div className="kanban-col-title-row">
                    <span className="stage-dot" style={{ background: dot }} />
                    <span className="kanban-col-title" title={stage.name}>
                      {stage.name}
                    </span>
                    <span className="kanban-col-count">{colLeads.length}</span>
                  </div>
                  <div className="kanban-col-sum">{formatMoney(colSum)}</div>
                </div>

                <div className="kanban-cards">
                  {colLeads.map((lead) => {
                    const overdue = isOverdue(lead);
                    return (
                      <article
                        key={lead.id}
                        draggable
                        onDragStart={(e) => {
                          setDraggingId(lead.id);
                          e.dataTransfer.setData('text/plain', lead.id);
                        }}
                        onDragEnd={() => {
                          setDraggingId(null);
                          setDragOverStage(null);
                        }}
                        onClick={() => onOpenDeal(lead.id)}
                        className={`deal-card ${draggingId === lead.id ? 'dragging' : ''}`}
                      >
                        <div className="row-between" style={{ alignItems: 'flex-start', gap: 6 }}>
                          <div className="deal-card-title">{lead.title}</div>
                          {overdue && (
                            <span className="badge danger" style={{ fontSize: 10.5, padding: '1px 6px' }}>
                              просрочено
                            </span>
                          )}
                        </div>

                        <div className="deal-card-company row" style={{ gap: 5 }}>
                          <Building2 size={12} style={{ flexShrink: 0 }} />
                          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>
                            {lead.contact?.company || lead.contact?.name || 'Клиент не указан'}
                          </span>
                        </div>

                        {(lead.contact?.phone || lead.next_contact_at) && (
                          <div className="row-wrap" style={{ marginTop: 6, gap: 8 }}>
                            {lead.contact?.phone && (
                              <span className="text-xs muted row" style={{ gap: 3 }}>
                                <Phone size={11} /> {lead.contact.phone}
                              </span>
                            )}
                            {lead.next_contact_at && (
                              <span
                                className="text-xs row"
                                style={{
                                  gap: 3,
                                  color: overdue ? 'var(--danger)' : 'var(--ink-muted)',
                                }}
                              >
                                <Clock size={11} /> {formatDateTime(lead.next_contact_at)}
                              </span>
                            )}
                          </div>
                        )}

                        {(lead.contract_signed || lead.paid) && (
                          <div className="row-wrap" style={{ marginTop: 7, gap: 4 }}>
                            {lead.contract_signed && (
                              <span className="badge info" style={{ fontSize: 10.5 }}>Договор</span>
                            )}
                            {lead.paid && (
                              <span className="badge success" style={{ fontSize: 10.5 }}>
                                <CheckCircle2 size={10} /> Оплачено
                              </span>
                            )}
                          </div>
                        )}

                        <div className="deal-card-foot">
                          <span className={`deal-card-amount ${!lead.amount ? 'empty' : ''}`}>
                            {lead.amount ? formatMoney(lead.amount) : 'Без суммы'}
                          </span>
                          {lead.responsible_user ? (
                            <div className="row" style={{ gap: 5 }} title={lead.responsible_user.full_name}>
                              <span className="avatar sm">{initials(lead.responsible_user.full_name)}</span>
                            </div>
                          ) : (
                            <span className="text-xs muted">—</span>
                          )}
                        </div>
                      </article>
                    );
                  })}
                  {colLeads.length === 0 && (
                    <div
                      style={{
                        padding: '24px 10px',
                        textAlign: 'center',
                        fontSize: 12,
                        color: 'var(--ink-faint)',
                      }}
                    >
                      Нет сделок
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        /* Table View */
        <div className="card">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Сделка</th>
                  <th>Клиент</th>
                  <th>Этап</th>
                  <th style={{ textAlign: 'right' }}>Сумма без НДС</th>
                  <th>Ответственный</th>
                  <th>След. контакт</th>
                </tr>
              </thead>
              <tbody>
                {filteredLeads.map((lead) => {
                  const overdue = isOverdue(lead);
                  return (
                    <tr key={lead.id} className="clickable" onClick={() => onOpenDeal(lead.id)}>
                      <td>
                        <div className="fw-600">{lead.title}</div>
                        <div className="text-xs muted">{lead.source}</div>
                      </td>
                      <td>
                        <div>{lead.contact?.company || lead.contact?.name || '—'}</div>
                        <div className="text-xs muted mono">{lead.contact?.phone || ''}</div>
                      </td>
                      <td onClick={(e) => e.stopPropagation()}>
                        <select
                          className="select sm"
                          value={lead.status}
                          onChange={(e) => moveLeadStage(lead.id, e.target.value)}
                          style={{ width: 175 }}
                        >
                          {stages.map((s) => (
                            <option key={s.code} value={s.code}>
                              {s.name}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="mono fw-600" style={{ textAlign: 'right', color: lead.amount ? 'var(--success)' : 'var(--ink-faint)' }}>
                        {lead.amount ? formatMoney(lead.amount) : '—'}
                      </td>
                      <td className="text-sm">{lead.responsible_user?.full_name || '—'}</td>
                      <td className="mono text-xs" style={{ color: overdue ? 'var(--danger)' : 'var(--ink-muted)' }}>
                        {formatDateTime(lead.next_contact_at)}
                      </td>
                    </tr>
                  );
                })}
                {filteredLeads.length === 0 && (
                  <tr>
                    <td colSpan={6} className="muted" style={{ textAlign: 'center', padding: 36 }}>
                      По текущим фильтрам сделок не найдено
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
