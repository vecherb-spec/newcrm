import React, { useEffect, useState } from 'react';
import {
  Wrench,
  Calendar,
  List,
  Plus,
  Users,
  AlertTriangle,
  MapPin,
  Clock,
  Phone,
} from 'lucide-react';
import { apiFetch, apiPatch, apiPost } from '@/api/client';
import type { CrewMember, InstallationJob, Project } from '@/types/crm';
import {
  CREW_ROLE_LABELS,
  formatDateTime,
  INSTALLATION_STATUS_LABELS,
  toIsoOrNull,
} from '@/utils/format';
import { Modal } from '@/components/Modal';
import { useToast } from '@/components/ToastProvider';

export function InstallationsPage() {
  const toast = useToast();
  const [tab, setTab] = useState<'list' | 'calendar' | 'crew'>('list');
  const [calRange, setCalRange] = useState<'week' | 'month'>('week');
  const [jobs, setJobs] = useState<InstallationJob[]>([]);
  const [calendarJobs, setCalendarJobs] = useState<InstallationJob[]>([]);
  const [crew, setCrew] = useState<CrewMember[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);

  // New Job modal
  const [jobModalOpen, setJobModalOpen] = useState(false);
  const [jobForm, setJobForm] = useState({
    project_id: '',
    title: '',
    address: '',
    starts_at: '',
    ends_at: '',
    notes: '',
    crew_member_ids: [] as string[],
  });

  // New Crew modal
  const [crewModalOpen, setCrewModalOpen] = useState(false);
  const [crewForm, setCrewForm] = useState({
    name: '',
    phone: '',
    role: 'INSTALLER',
    is_internal: true,
  });

  async function load() {
    try {
      const [jList, cList, pList] = await Promise.all([
        apiFetch<InstallationJob[]>('/installations/jobs'),
        apiFetch<CrewMember[]>('/installations/crew'),
        apiFetch<Project[]>('/projects'),
      ]);
      setJobs(jList);
      setCrew(cList);
      setProjects(pList);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки монтажей');
    }
  }

  async function loadCalendar() {
    try {
      const start = new Date();
      const days = calRange === 'month' ? 31 : 7;
      const end = new Date(start.getTime() + days * 86400000);
      const list = await apiFetch<InstallationJob[]>(
        `/installations/calendar?start=${encodeURIComponent(start.toISOString())}&end=${encodeURIComponent(end.toISOString())}`,
      );
      setCalendarJobs(list);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки календаря');
    }
  }

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    if (tab === 'calendar') loadCalendar();
  }, [tab, calRange]);

  async function createJob(e: React.FormEvent) {
    e.preventDefault();
    try {
      const created = await apiPost<InstallationJob>('/installations/jobs', {
        project_id: jobForm.project_id,
        title: jobForm.title.trim(),
        address: jobForm.address.trim(),
        starts_at: toIsoOrNull(jobForm.starts_at),
        ends_at: toIsoOrNull(jobForm.ends_at),
        notes: jobForm.notes || null,
        crew_member_ids: jobForm.crew_member_ids,
        checklist: [
          { text: 'Проверка электропитания и несущей конструкции', done: false },
          { text: 'Сборка и коммутация LED-экрана', done: false },
          { text: 'Настройка контроллера и калибровка', done: false },
          { text: 'Подписание акта выполненных работ', done: false },
        ],
      });
      setJobModalOpen(false);
      setJobForm({ project_id: '', title: '', address: '', starts_at: '', ends_at: '', notes: '', crew_member_ids: [] });
      if (created.conflicts.length > 0) {
        toast.info('Монтаж создан, но обнаружен конфликт занятости бригады!');
      } else {
        toast.success('Монтаж запланирован');
      }
      await load();
      if (tab === 'calendar') await loadCalendar();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания монтажа');
    }
  }

  async function updateJobStatus(job: InstallationJob, status: string) {
    try {
      await apiPatch(`/installations/jobs/${job.id}`, { status });
      toast.success('Статус монтажа обновлён');
      await load();
      if (tab === 'calendar') await loadCalendar();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка обновления статуса');
    }
  }

  async function toggleChecklist(job: InstallationJob, idx: number) {
    const next = job.checklist.map((item, i) => (i === idx ? { ...item, done: !item.done } : item));
    try {
      await apiPatch(`/installations/jobs/${job.id}`, { checklist: next });
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка обновления чеклиста');
    }
  }

  async function createCrewMember(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiPost('/installations/crew', {
        name: crewForm.name.trim(),
        phone: crewForm.phone.trim() || null,
        role: crewForm.role,
        is_internal: crewForm.is_internal,
      });
      setCrewModalOpen(false);
      setCrewForm({ name: '', phone: '', role: 'INSTALLER', is_internal: true });
      toast.success('Сотрудник добавлен в бригаду');
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка добавления сотрудника');
    }
  }

  function toggleCrewSelect(id: string) {
    setJobForm((prev) => ({
      ...prev,
      crew_member_ids: prev.crew_member_ids.includes(id)
        ? prev.crew_member_ids.filter((x) => x !== id)
        : [...prev.crew_member_ids, id],
    }));
  }

  const projectMap = new Map(projects.map((p) => [p.id, p]));
  const conflictsCount = jobs.filter((j) => j.conflicts.length > 0).length;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Монтажи и бригады</h1>
          <p className="page-subtitle">
            График выездов, контроль накладок бригад и чеклисты пусконаладки
            {conflictsCount > 0 && (
              <span style={{ color: 'var(--danger)', fontWeight: 600 }}> · Конфликтов: {conflictsCount}</span>
            )}
          </p>
        </div>
        <div className="page-actions">
          <div className="segmented">
            <button type="button" className={`segmented-btn ${tab === 'list' ? 'active' : ''}`} onClick={() => setTab('list')}>
              <List /> Задания ({jobs.length})
            </button>
            <button type="button" className={`segmented-btn ${tab === 'calendar' ? 'active' : ''}`} onClick={() => setTab('calendar')}>
              <Calendar /> Календарь
            </button>
            <button type="button" className={`segmented-btn ${tab === 'crew' ? 'active' : ''}`} onClick={() => setTab('crew')}>
              <Users /> Бригады ({crew.length})
            </button>
          </div>
          <button type="button" className="btn btn-secondary" onClick={() => setCrewModalOpen(true)}>
            <Plus size={14} /> Монтажник
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              setJobForm((prev) => ({ ...prev, project_id: projects[0]?.id || '' }));
              setJobModalOpen(true);
            }}
          >
            <Plus size={15} /> Запланировать монтаж
          </button>
        </div>
      </div>

      {tab === 'list' && (
        <div className="stack" style={{ gap: 12 }}>
          {jobs.map((job) => (
            <div key={job.id} className="card card-pad">
              <div className="row-between" style={{ alignItems: 'flex-start', flexWrap: 'wrap', gap: 12 }}>
                <div>
                  <div className="row-wrap" style={{ gap: 8 }}>
                    <h3 style={{ fontSize: 15.5, fontWeight: 700 }}>{job.title}</h3>
                    {projectMap.get(job.project_id) && (
                      <span className="badge accent">{projectMap.get(job.project_id)!.name}</span>
                    )}
                  </div>
                  <div className="row-wrap text-sm muted" style={{ marginTop: 6, gap: 14 }}>
                    <span className="row" style={{ gap: 4 }}>
                      <MapPin size={14} /> {job.address}
                    </span>
                    <span className="row mono text-xs" style={{ gap: 4 }}>
                      <Clock size={13} /> {formatDateTime(job.starts_at)} — {formatDateTime(job.ends_at)}
                    </span>
                  </div>
                  {job.crew.length > 0 && (
                    <div className="row-wrap" style={{ marginTop: 8, gap: 6 }}>
                      {job.crew.map((m) => (
                        <span key={m.id} className="badge">
                          {m.name} ({CREW_ROLE_LABELS[m.role] || m.role})
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <select
                  className="select sm"
                  style={{ width: 160 }}
                  value={job.status}
                  onChange={(e) => updateJobStatus(job, e.target.value)}
                >
                  {Object.entries(INSTALLATION_STATUS_LABELS).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </div>

              {job.conflicts.length > 0 && (
                <div
                  style={{
                    marginTop: 10,
                    padding: '9px 12px',
                    borderRadius: 8,
                    background: 'var(--danger-soft)',
                    border: '1px solid var(--danger-border)',
                    color: 'var(--danger)',
                    fontSize: 12.5,
                  }}
                  className="row"
                >
                  <AlertTriangle size={15} style={{ flexShrink: 0 }} />
                  <span>
                    Конфликт расписания:{' '}
                    {job.conflicts
                      .map((c) => `${c.crew_member_name} занят на «${c.conflicting_job_title}»`)
                      .join('; ')}
                  </span>
                </div>
              )}

              {job.checklist.length > 0 && (
                <div className="grid-2" style={{ marginTop: 12, paddingTop: 12, borderTop: '1px solid var(--border-subtle)', gap: 8 }}>
                  {job.checklist.map((item, idx) => (
                    <label key={idx} className="row text-sm" style={{ gap: 8, cursor: 'pointer' }}>
                      <input
                        type="checkbox"
                        checked={item.done}
                        onChange={() => toggleChecklist(job, idx)}
                        style={{ accentColor: 'var(--success)' }}
                      />
                      <span style={{ textDecoration: item.done ? 'line-through' : 'none', color: item.done ? 'var(--ink-muted)' : 'inherit' }}>
                        {item.text}
                      </span>
                    </label>
                  ))}
                </div>
              )}
            </div>
          ))}
          {jobs.length === 0 && (
            <div className="card empty-state">
              <Wrench />
              <span>Запланированных монтажей пока нет</span>
            </div>
          )}
        </div>
      )}

      {tab === 'calendar' && (
        <div className="stack">
          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <div className="segmented">
              <button type="button" className={`segmented-btn ${calRange === 'week' ? 'active' : ''}`} onClick={() => setCalRange('week')}>
                Ближайшая неделя
              </button>
              <button type="button" className={`segmented-btn ${calRange === 'month' ? 'active' : ''}`} onClick={() => setCalRange('month')}>
                Месяц (31 день)
              </button>
            </div>
          </div>
          <div className="grid-2">
            {calendarJobs.map((job) => (
              <div key={job.id} className="card card-pad">
                <div className="row-between">
                  <span className="fw-600">{job.title}</span>
                  <span className="badge accent">{INSTALLATION_STATUS_LABELS[job.status] || job.status}</span>
                </div>
                <div className="text-xs muted" style={{ marginTop: 4 }}>{job.address}</div>
                <div className="mono text-xs" style={{ marginTop: 6, color: 'var(--accent)' }}>
                  {formatDateTime(job.starts_at)} — {formatDateTime(job.ends_at)}
                </div>
                {job.conflicts.length > 0 && (
                  <div className="badge danger" style={{ marginTop: 8 }}>
                    <AlertTriangle size={12} /> Есть конфликт бригады
                  </div>
                )}
              </div>
            ))}
            {calendarJobs.length === 0 && (
              <div className="card empty-state" style={{ gridColumn: '1 / -1' }}>
                <Calendar />
                <span>На выбранный период монтажей не запланировано</span>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'crew' && (
        <div className="card">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Сотрудник</th>
                  <th>Роль</th>
                  <th>Телефон</th>
                  <th>Тип</th>
                </tr>
              </thead>
              <tbody>
                {crew.map((m) => (
                  <tr key={m.id}>
                    <td className="fw-600">{m.name}</td>
                    <td><span className="badge accent">{CREW_ROLE_LABELS[m.role] || m.role}</span></td>
                    <td className="mono text-sm">
                      {m.phone ? (
                        <a href={`tel:${m.phone}`} className="row" style={{ gap: 4 }}>
                          <Phone size={12} /> {m.phone}
                        </a>
                      ) : '—'}
                    </td>
                    <td>
                      <span className={`badge ${m.is_internal ? 'success' : 'warning'}`}>
                        {m.is_internal ? 'Штатный' : 'Подрядчик'}
                      </span>
                    </td>
                  </tr>
                ))}
                {crew.length === 0 && (
                  <tr>
                    <td colSpan={4} className="muted" style={{ textAlign: 'center', padding: 36 }}>
                      Бригада пока пуста — добавьте монтажников
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Schedule Installation Modal */}
      <Modal
        open={jobModalOpen}
        onClose={() => setJobModalOpen(false)}
        title="Запланировать монтаж"
        subtitle="Система автоматически проверит занятость выбранной бригады"
      >
        <form onSubmit={createJob} className="stack">
          <label className="field">
            <span className="field-label">Проект *</span>
            <select
              className="select"
              required
              value={jobForm.project_id}
              onChange={(e) => {
                const proj = projects.find((p) => p.id === e.target.value);
                setJobForm({
                  ...jobForm,
                  project_id: e.target.value,
                  title: jobForm.title || (proj ? `Монтаж: ${proj.name}` : ''),
                  address: jobForm.address || proj?.installation_address || '',
                });
              }}
            >
              <option value="">Выберите проект...</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="field-label">Название задания *</span>
            <input
              className="input"
              required
              minLength={2}
              value={jobForm.title}
              onChange={(e) => setJobForm({ ...jobForm, title: e.target.value })}
            />
          </label>
          <label className="field">
            <span className="field-label">Адрес объекта *</span>
            <input
              className="input"
              required
              minLength={2}
              value={jobForm.address}
              onChange={(e) => setJobForm({ ...jobForm, address: e.target.value })}
            />
          </label>
          <div className="grid-2">
            <label className="field">
              <span className="field-label">Начало *</span>
              <input
                type="datetime-local"
                required
                className="input"
                value={jobForm.starts_at}
                onChange={(e) => setJobForm({ ...jobForm, starts_at: e.target.value })}
              />
            </label>
            <label className="field">
              <span className="field-label">Окончание *</span>
              <input
                type="datetime-local"
                required
                className="input"
                value={jobForm.ends_at}
                onChange={(e) => setJobForm({ ...jobForm, ends_at: e.target.value })}
              />
            </label>
          </div>
          {crew.length > 0 && (
            <div className="field">
              <span className="field-label">Назначить бригаду</span>
              <div className="row-wrap" style={{ gap: 6 }}>
                {crew.map((m) => {
                  const selected = jobForm.crew_member_ids.includes(m.id);
                  return (
                    <button
                      key={m.id}
                      type="button"
                      className={`btn btn-xs ${selected ? 'btn-primary' : 'btn-secondary'}`}
                      onClick={() => toggleCrewSelect(m.id)}
                    >
                      {m.name}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
          <label className="field">
            <span className="field-label">Комментарий для бригады</span>
            <textarea
              className="textarea"
              rows={2}
              value={jobForm.notes}
              onChange={(e) => setJobForm({ ...jobForm, notes: e.target.value })}
              placeholder="Пропускной режим, высота работ, наличие вышки..."
            />
          </label>
          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setJobModalOpen(false)}>
              Отмена
            </button>
            <button type="submit" className="btn btn-primary">Запланировать</button>
          </div>
        </form>
      </Modal>

      {/* Add Crew Member Modal */}
      <Modal
        open={crewModalOpen}
        onClose={() => setCrewModalOpen(false)}
        title="Добавить участника бригады"
      >
        <form onSubmit={createCrewMember} className="stack">
          <label className="field">
            <span className="field-label">ФИО *</span>
            <input
              className="input"
              required
              minLength={2}
              value={crewForm.name}
              onChange={(e) => setCrewForm({ ...crewForm, name: e.target.value })}
            />
          </label>
          <div className="grid-2">
            <label className="field">
              <span className="field-label">Роль</span>
              <select
                className="select"
                value={crewForm.role}
                onChange={(e) => setCrewForm({ ...crewForm, role: e.target.value })}
              >
                {Object.entries(CREW_ROLE_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field-label">Телефон</span>
              <input
                className="input mono"
                value={crewForm.phone}
                onChange={(e) => setCrewForm({ ...crewForm, phone: e.target.value })}
              />
            </label>
          </div>
          <label className="row text-sm" style={{ gap: 8 }}>
            <input
              type="checkbox"
              checked={crewForm.is_internal}
              onChange={(e) => setCrewForm({ ...crewForm, is_internal: e.target.checked })}
            />
            Штатный сотрудник (снимите галочку для подрядчика)
          </label>
          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setCrewModalOpen(false)}>
              Отмена
            </button>
            <button type="submit" className="btn btn-primary">Добавить</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
