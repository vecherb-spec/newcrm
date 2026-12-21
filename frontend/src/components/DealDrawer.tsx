import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  X,
  Phone,
  Mail,
  Building2,
  Send,
  FileDown,
  Upload,
  CheckSquare,
  MessageSquare,
  Sliders,
  Calculator,
  FileText,
  Bot,
  Trash2,
  FolderKanban,
  ShoppingCart,
  ExternalLink,
  Plus,
  Clock,
} from 'lucide-react';
import { apiDelete, apiDownload, apiFetch, apiPatch, apiPost, getToken } from '@/api/client';
import type {
  BossMessageItem,
  LeadDetail,
  OfficeTemplateItem,
  PipelineStage,
  QuoteCalcResponse,
  SpecSchema,
  TimelineEvent,
  User,
} from '@/types/crm';
import { formatDateTime, formatMoney, toIsoOrNull, toLocalDateTimeInput } from '@/utils/format';
import { Drawer } from './Modal';
import { CalculatorWidget, type CalcFormState } from './CalculatorWidget';
import { useToast } from './ToastProvider';

interface DealDrawerProps {
  leadId: string | null;
  stages: PipelineStage[];
  users: User[];
  specSchema: SpecSchema | null;
  defaultMarkup: number;
  onClose: () => void;
  onChanged: () => Promise<void>;
  onOpenProject: (projectId: string) => void;
}

type DealTab = 'timeline' | 'specs' | 'quote' | 'docs' | 'tasks' | 'boss';

const ACTIVITY_TYPES = [
  { code: 'CALL', label: 'Звонок' },
  { code: 'MESSAGE', label: 'Сообщение' },
  { code: 'MEETING', label: 'Встреча' },
  { code: 'COMMENT', label: 'Комментарий' },
];

export function DealDrawer({
  leadId,
  stages,
  users,
  specSchema,
  defaultMarkup,
  onClose,
  onChanged,
  onOpenProject,
}: DealDrawerProps) {
  const toast = useToast();
  const [deal, setDeal] = useState<LeadDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [tab, setTab] = useState<DealTab>('timeline');

  // Header form fields
  const [title, setTitle] = useState('');
  const [status, setStatus] = useState('');
  const [amount, setAmount] = useState<string>('');
  const [responsibleId, setResponsibleId] = useState('');
  const [nextContact, setNextContact] = useState('');
  const [contractSigned, setContractSigned] = useState(false);
  const [paid, setPaid] = useState(false);
  const [lostReason, setLostReason] = useState('');

  // Specs
  const [specs, setSpecs] = useState<Record<string, Record<string, unknown>>>({});
  const [specsDirty, setSpecsDirty] = useState(false);

  // Timeline
  const [timeline, setTimeline] = useState<TimelineEvent[]>([]);
  const [actType, setActType] = useState<'CALL' | 'MESSAGE' | 'MEETING' | 'COMMENT'>('COMMENT');
  const [actBody, setActBody] = useState('');

  // Quotes & Radist send
  const [quotes, setQuotes] = useState<QuoteCalcResponse[]>([]);
  const [activeQuote, setActiveQuote] = useState<QuoteCalcResponse | null>(null);
  const [sendDraft, setSendDraft] = useState<{
    text: string;
    filename: string;
    already_sent: boolean;
    late: boolean;
    connection: 'telegram' | 'max';
  } | null>(null);

  // Office blanks & Files
  const [officeTemplates, setOfficeTemplates] = useState<OfficeTemplateItem[]>([]);
  const [uploadKind, setUploadKind] = useState('kp_pdf');
  const fileRef = useRef<HTMLInputElement>(null);

  // Tasks
  const [taskTitle, setTaskTitle] = useState('');
  const [taskDue, setTaskDue] = useState('');

  // Boss
  const [bossMessages, setBossMessages] = useState<BossMessageItem[]>([]);
  const [bossThinking, setBossThinking] = useState(false);
  const [bossText, setBossText] = useState('');

  async function loadDeal(id: string) {
    setLoading(true);
    try {
      const [detail, tl, kpList, templates] = await Promise.all([
        apiFetch<LeadDetail>(`/leads/${id}`),
        apiFetch<TimelineEvent[]>(`/leads/${id}/timeline`),
        apiFetch<QuoteCalcResponse[]>(`/leads/${id}/kp`).catch(() => []),
        apiFetch<OfficeTemplateItem[]>('/office/templates').catch(() => []),
      ]);
      setDeal(detail);
      setTitle(detail.title);
      setStatus(detail.status);
      setAmount(detail.amount != null ? String(detail.amount) : '');
      setResponsibleId(detail.responsible_user_id || '');
      setNextContact(toLocalDateTimeInput(detail.next_contact_at));
      setContractSigned(Boolean(detail.contract_signed));
      setPaid(Boolean(detail.paid));
      setLostReason(detail.lost_reason || '');

      const nextSpecs = JSON.parse(JSON.stringify(detail.specs || {}));
      if (!nextSpecs.internal) nextSpecs.internal = {};
      if (!nextSpecs.internal.markup_coefficient) {
        nextSpecs.internal.markup_coefficient = defaultMarkup || 1.45;
      }
      setSpecs(nextSpecs);
      setSpecsDirty(false);
      setTimeline(tl);
      setQuotes(kpList);
      setActiveQuote(kpList[0] || null);
      setOfficeTemplates(templates);
      setSendDraft(null);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки сделки');
    } finally {
      setLoading(false);
    }
  }

  async function loadBoss(id: string) {
    try {
      const data = await apiFetch<{ thinking: boolean; messages: BossMessageItem[] }>(`/leads/${id}/boss`);
      setBossMessages(data.messages);
      setBossThinking(data.thinking);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Не удалось загрузить переписку с Боссом');
    }
  }

  useEffect(() => {
    if (!leadId) {
      setDeal(null);
      setQuotes([]);
      setActiveQuote(null);
      setSendDraft(null);
      setBossMessages([]);
      return;
    }
    setTab('timeline');
    loadDeal(leadId);
  }, [leadId]);

  useEffect(() => {
    if (!leadId || tab !== 'boss') return;
    loadBoss(leadId);
  }, [leadId, tab]);

  useEffect(() => {
    if (!leadId || tab !== 'boss' || !bossThinking) return;
    const timer = setInterval(() => loadBoss(leadId), 10000);
    return () => clearInterval(timer);
  }, [leadId, tab, bossThinking]);

  async function patchDeal(patch: Record<string, unknown>, quiet = false) {
    if (!deal) return;
    try {
      const updated = await apiPatch<LeadDetail>(`/leads/${deal.id}`, patch);
      setDeal(updated);
      if (updated.amount != null) setAmount(String(updated.amount));
      if (!quiet) toast.success('Сделка обновлена');
      await onChanged();
      const tl = await apiFetch<TimelineEvent[]>(`/leads/${deal.id}/timeline`);
      setTimeline(tl);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка сохранения');
    }
  }

  function updateSpecField(sectionId: string, key: string, value: unknown) {
    setSpecs((prev) => {
      const section = { ...(prev[sectionId] || {}), [key]: value };
      if (sectionId === 'internal' && (key === 'purchase_cost_rub' || key === 'markup_coefficient')) {
        const purchase = Number(section.purchase_cost_rub || 0);
        const markup = Number(section.markup_coefficient || defaultMarkup || 1.45);
        if (purchase > 0 && markup > 0) {
          const screen = Math.round(purchase * markup * 100) / 100;
          const margin = Math.round((screen - purchase) * 100) / 100;
          section.screen_price_rub = screen;
          section.margin_rub = margin;
          section.margin_percent = screen ? Math.round((margin / screen) * 10000) / 100 : 0;
        }
      }
      return { ...prev, [sectionId]: section };
    });
    setSpecsDirty(true);
  }

  async function saveSpecs() {
    if (!deal) return;
    await patchDeal({ specs });
    setSpecsDirty(false);
  }

  async function addActivity(e: React.FormEvent) {
    e.preventDefault();
    if (!deal || !actBody.trim()) return;
    try {
      await apiPost(`/leads/${deal.id}/activities`, { type: actType, body: actBody.trim() });
      setActBody('');
      toast.success('Запись добавлена в ленту');
      const tl = await apiFetch<TimelineEvent[]>(`/leads/${deal.id}/timeline`);
      setTimeline(tl);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка добавления заметки');
    }
  }

  async function addTask(e: React.FormEvent) {
    e.preventDefault();
    if (!deal || !taskTitle.trim()) return;
    try {
      await apiPost(`/leads/${deal.id}/tasks`, {
        title: taskTitle.trim(),
        due_at: toIsoOrNull(taskDue),
        priority: 'NORMAL',
      });
      setTaskTitle('');
      setTaskDue('');
      toast.success('Задача создана');
      await loadDeal(deal.id);
      await onChanged();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания задачи');
    }
  }

  async function toggleTask(taskId: string, isCompleted: boolean) {
    if (!deal) return;
    try {
      if (!isCompleted) {
        await apiPost(`/tasks/${taskId}/complete`, {});
      } else {
        await apiPatch(`/leads/${deal.id}/tasks/${taskId}`, { is_completed: false });
      }
      await loadDeal(deal.id);
      await onChanged();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка обновления задачи');
    }
  }

  async function uploadFile(e: React.FormEvent) {
    e.preventDefault();
    if (!deal) return;
    const file = fileRef.current?.files?.[0];
    if (!file) {
      toast.error('Выберите файл');
      return;
    }
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch(`/api/v1/leads/${deal.id}/files?kind=${encodeURIComponent(uploadKind)}`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${getToken()}` },
        body: fd,
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || 'Ошибка загрузки');
      }
      if (fileRef.current) fileRef.current.value = '';
      toast.success(`Файл «${file.name}» загружен`);
      await loadDeal(deal.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки файла');
    }
  }

  async function prepareRadistSend() {
    if (!deal) return;
    try {
      const draft = await apiFetch<{
        text: string;
        filename: string;
        already_sent: boolean;
        late: boolean;
      }>(`/leads/${deal.id}/kp/message`);
      setSendDraft({ ...draft, connection: 'telegram' });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Сначала рассчитайте и сохраните КП');
    }
  }

  async function confirmRadistSend() {
    if (!deal || !sendDraft) return;
    try {
      await apiPost(`/leads/${deal.id}/kp/send`, {
        text: sendDraft.text,
        connection: sendDraft.connection,
        confirm_resend: sendDraft.already_sent,
        confirm_late: sendDraft.late,
      });
      setSendDraft(null);
      toast.success('КП отправлено клиенту через Radist');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка отправки через Radist');
    }
  }

  async function createExecutionFromKp() {
    if (!deal) return;
    try {
      const res = await apiPost<{ project_id: string }>(`/leads/${deal.id}/execution`, {});
      toast.success('Проект создан из КП');
      await loadDeal(deal.id);
      await onChanged();
      onOpenProject(res.project_id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания проекта');
    }
  }

  async function createPurchaseFromKp() {
    if (!deal) return;
    try {
      const res = await apiPost<{ number: string; total_rub: number }>(`/leads/${deal.id}/purchase`, {});
      toast.success(`Закупка ${res.number} на ${formatMoney(res.total_rub)} сформирована`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания закупки');
    }
  }

  async function createProjectForDeal() {
    if (!deal) return;
    try {
      const res = await apiPost<{ project_id: string }>(`/leads/${deal.id}/create-project`, {});
      toast.success('Проект запущен');
      await loadDeal(deal.id);
      await onChanged();
      onOpenProject(res.project_id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания проекта');
    }
  }

  async function sendBossQuestion(e: React.FormEvent) {
    e.preventDefault();
    if (!deal || !bossText.trim()) return;
    try {
      await apiPost(`/leads/${deal.id}/boss`, { text: bossText.trim() });
      setBossText('');
      toast.info('Вопрос отправлен Боссу');
      await loadBoss(deal.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка отправки вопроса');
    }
  }

  async function handleDeleteDeal() {
    if (!deal) return;
    if (!window.confirm(`Удалить сделку «${deal.title}»? Действие необратимо.`)) return;
    try {
      await apiDelete(`/leads/${deal.id}`);
      toast.success('Сделка удалена');
      onClose();
      await onChanged();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Не удалось удалить сделку');
    }
  }

  const calcInitialOverrides = useMemo<Partial<CalcFormState> | undefined>(() => {
    if (!deal) return undefined;
    const latestInput = quotes[0]?.input as Record<string, unknown> | undefined;
    if (latestInput) {
      return {
        width_mm: Number(latestInput.width_mm || 3840),
        height_mm: Number(latestInput.height_mm || 2080),
        env: (latestInput.env as 'indoor' | 'outdoor') || 'indoor',
        placement: (latestInput.placement as CalcFormState['placement']) || 'wall',
        construction: (latestInput.construction as CalcFormState['construction']) || 'monolith',
        module: String(latestInput.module || ''),
        video_inputs: Number(latestInput.video_inputs || 1),
        screen_count: Number(latestInput.screen_count || 1),
        rate: Number(latestInput.rate || 83.8),
        work_mode: latestInput.use_chef
          ? 'chef'
          : latestInput.needs_installation === false
            ? 'none'
            : 'install',
      };
    }
    const screen = (specs.screen || {}) as Record<string, unknown>;
    const overrides: Partial<CalcFormState> = {};
    if (screen.width_mm) overrides.width_mm = Number(screen.width_mm);
    if (screen.height_mm) overrides.height_mm = Number(screen.height_mm);
    if (screen.screen_count) overrides.screen_count = Number(screen.screen_count);
    return overrides;
  }, [deal?.id, quotes]);

  const attachments = ((specs.files as Record<string, unknown> | undefined)?.attachments || []) as {
    id: string;
    kind: string;
    name: string;
  }[];

  const header = deal ? (
    <div>
      <div className="row-between" style={{ alignItems: 'flex-start', paddingBottom: 14 }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            onBlur={() => {
              if (title.trim() && title.trim() !== deal.title) {
                patchDeal({ title: title.trim() });
              }
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter') (e.target as HTMLInputElement).blur();
            }}
            style={{
              width: '100%',
              border: 0,
              outline: 'none',
              background: 'transparent',
              fontFamily: 'var(--font-display)',
              fontSize: 20,
              fontWeight: 700,
              padding: 0,
            }}
            placeholder="Название сделки"
          />
          <div className="row-wrap" style={{ marginTop: 6, gap: 12 }}>
            {deal.contact && (
              <span className="text-sm muted row" style={{ gap: 5 }}>
                <Building2 size={14} /> {deal.contact.company || deal.contact.name}
              </span>
            )}
            {deal.contact?.phone && (
              <a href={`tel:${deal.contact.phone}`} className="text-sm row" style={{ gap: 4 }}>
                <Phone size={13} /> {deal.contact.phone}
              </a>
            )}
            {deal.contact?.email && (
              <a href={`mailto:${deal.contact.email}`} className="text-sm row" style={{ gap: 4 }}>
                <Mail size={13} /> {deal.contact.email}
              </a>
            )}
            {deal.contact?.telegram && (
              <span className="badge info">{deal.contact.telegram}</span>
            )}
          </div>
        </div>

        <div className="row" style={{ gap: 6 }}>
          {deal.project_id ? (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onOpenProject(deal.project_id!)}
            >
              <FolderKanban size={14} /> Открыть проект
            </button>
          ) : deal.ready_for_project ? (
            <button type="button" className="btn btn-success btn-sm" onClick={createProjectForDeal}>
              <FolderKanban size={14} /> Создать проект
            </button>
          ) : null}
          <button
            type="button"
            className="btn btn-ghost btn-icon sm"
            onClick={handleDeleteDeal}
            title="Удалить сделку"
            style={{ color: 'var(--danger)' }}
          >
            <Trash2 size={16} />
          </button>
          <button type="button" className="btn btn-ghost btn-icon sm" onClick={onClose} aria-label="Закрыть">
            <X size={18} />
          </button>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="tabs">
        {[
          { id: 'timeline' as DealTab, label: 'Лента', icon: <MessageSquare /> },
          { id: 'specs' as DealTab, label: 'Параметры LED', icon: <Sliders /> },
          { id: 'quote' as DealTab, label: `Калькулятор и КП (${quotes.length})`, icon: <Calculator /> },
          { id: 'docs' as DealTab, label: 'Бланки и файлы', icon: <FileText /> },
          { id: 'tasks' as DealTab, label: `Задачи (${deal.tasks.length})`, icon: <CheckSquare /> },
          { id: 'boss' as DealTab, label: 'Спросить Босса', icon: <Bot /> },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            className={`tab-btn ${tab === t.id ? 'active' : ''}`}
            onClick={() => setTab(t.id)}
          >
            {t.icon}
            {t.label}
          </button>
        ))}
      </div>
    </div>
  ) : null;

  return (
    <Drawer open={Boolean(leadId)} onClose={onClose} size="xl" header={header}>
      {loading && !deal ? (
        <div className="empty-state">Загружаем карточку сделки...</div>
      ) : deal ? (
        <div className="deal-workspace-grid">
          {/* Left Sticky Metadata Rail */}
          <aside className="deal-side">
            <div className="stack" style={{ gap: 14 }}>
              <label className="field">
                <span className="field-label">Этап воронки</span>
                <select
                  className="select"
                  value={status}
                  onChange={(e) => {
                    setStatus(e.target.value);
                    patchDeal({ status: e.target.value });
                  }}
                >
                  {stages.map((s) => (
                    <option key={s.code} value={s.code}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="field">
                <span className="field-label">Сумма сделки без НДС, ₽</span>
                <input
                  type="number"
                  min={0}
                  step="0.01"
                  className="input mono fw-600"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  onBlur={() => {
                    const num = amount === '' ? null : Number(amount);
                    if (num !== (deal.amount != null ? Number(deal.amount) : null)) {
                      patchDeal({ amount: num });
                    }
                  }}
                  placeholder="0"
                />
              </label>

              <label className="field">
                <span className="field-label">Ответственный менеджер</span>
                <select
                  className="select"
                  value={responsibleId}
                  onChange={(e) => {
                    setResponsibleId(e.target.value);
                    patchDeal({ responsible_user_id: e.target.value || null });
                  }}
                >
                  <option value="">Не назначен</option>
                  {users.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.full_name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="field">
                <span className="field-label">Следующий контакт</span>
                <input
                  type="datetime-local"
                  className="input"
                  value={nextContact}
                  onChange={(e) => {
                    setNextContact(e.target.value);
                    patchDeal({ next_contact_at: toIsoOrNull(e.target.value) });
                  }}
                />
              </label>

              <div
                style={{
                  padding: '10px 12px',
                  borderRadius: 'var(--radius-sm)',
                  background: 'var(--bg-subtle)',
                  border: '1px solid var(--border-subtle)',
                }}
                className="stack"
              >
                <label className="row" style={{ gap: 8, cursor: 'pointer', fontSize: 13 }}>
                  <input
                    type="checkbox"
                    checked={contractSigned}
                    onChange={(e) => {
                      setContractSigned(e.target.checked);
                      patchDeal({ contract_signed: e.target.checked });
                    }}
                    style={{ accentColor: 'var(--accent)' }}
                  />
                  <span>Договор подписан</span>
                </label>
                <label className="row" style={{ gap: 8, cursor: 'pointer', fontSize: 13 }}>
                  <input
                    type="checkbox"
                    checked={paid}
                    onChange={(e) => {
                      setPaid(e.target.checked);
                      patchDeal({ paid: e.target.checked });
                    }}
                    style={{ accentColor: 'var(--success)' }}
                  />
                  <span>Предоплата / счёт оплачен</span>
                </label>
              </div>

              {(status === 'CLOSED_LOST' || lostReason) && (
                <label className="field">
                  <span className="field-label">Причина отказа</span>
                  <input
                    className="input"
                    value={lostReason}
                    onChange={(e) => setLostReason(e.target.value)}
                    onBlur={() => patchDeal({ lost_reason: lostReason || null })}
                    placeholder="Почему не купили..."
                  />
                </label>
              )}

              {/* Quick Tasks Summary */}
              <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: 14 }}>
                <div className="row-between" style={{ marginBottom: 8 }}>
                  <span className="text-xs fw-600 muted" style={{ textTransform: 'uppercase' }}>
                    Активные задачи
                  </span>
                  <button type="button" className="btn btn-ghost btn-xs" onClick={() => setTab('tasks')}>
                    + Добавить
                  </button>
                </div>
                <div className="stack" style={{ gap: 6 }}>
                  {deal.tasks.filter((t) => !t.is_completed).slice(0, 4).map((t) => (
                    <label
                      key={t.id}
                      className="row"
                      style={{
                        gap: 8,
                        padding: '6px 8px',
                        borderRadius: 7,
                        background: 'var(--bg-subtle)',
                        alignItems: 'flex-start',
                        cursor: 'pointer',
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={t.is_completed}
                        onChange={() => toggleTask(t.id, t.is_completed)}
                        style={{ marginTop: 3, accentColor: 'var(--accent)' }}
                      />
                      <div style={{ minWidth: 0 }}>
                        <div className="text-xs fw-600">{t.title}</div>
                        {t.due_at && (
                          <div className="text-xs muted">{formatDateTime(t.due_at)}</div>
                        )}
                      </div>
                    </label>
                  ))}
                  {deal.tasks.filter((t) => !t.is_completed).length === 0 && (
                    <p className="text-xs muted">Нет открытых задач</p>
                  )}
                </div>
              </div>

              {/* Contact Requisites Card */}
              {deal.contact && (
                <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: 14 }}>
                  <div className="text-xs fw-600 muted" style={{ textTransform: 'uppercase', marginBottom: 6 }}>
                    Реквизиты клиента
                  </div>
                  <div className="stack" style={{ gap: 4, fontSize: 12.5 }}>
                    <div><strong>{deal.contact.name}</strong></div>
                    {deal.contact.company && <div className="muted">{deal.contact.company}</div>}
                    {deal.contact.inn && <div className="mono muted">ИНН: {deal.contact.inn}</div>}
                    {deal.contact.kpp && <div className="mono muted">КПП: {deal.contact.kpp}</div>}
                    {deal.contact.radist_chat_id && (
                      <div className="mono text-xs muted">Radist ID: {deal.contact.radist_chat_id}</div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </aside>

          {/* Main Tab Content */}
          <div className="deal-main">
            {/* TAB 1: TIMELINE */}
            {tab === 'timeline' && (
              <div className="stack" style={{ gap: 16 }}>
                <form className="card card-pad" onSubmit={addActivity}>
                  <div className="row" style={{ gap: 8, marginBottom: 10 }}>
                    {ACTIVITY_TYPES.map((a) => (
                      <button
                        key={a.code}
                        type="button"
                        className={`btn btn-xs ${actType === a.code ? 'btn-primary' : 'btn-secondary'}`}
                        onClick={() => setActType(a.code as typeof actType)}
                      >
                        {a.label}
                      </button>
                    ))}
                  </div>
                  <div className="row" style={{ gap: 8 }}>
                    <input
                      className="input"
                      value={actBody}
                      onChange={(e) => setActBody(e.target.value)}
                      placeholder="Зафиксируйте звонок, договорённость или заметку по сделке..."
                      required
                    />
                    <button type="submit" className="btn btn-primary">
                      Добавить
                    </button>
                  </div>
                </form>

                {deal.raw_text && (
                  <div className="card card-pad" style={{ borderLeft: '3px solid var(--info)' }}>
                    <div className="text-xs fw-600 muted" style={{ marginBottom: 4 }}>
                      Исходный запрос клиента
                    </div>
                    <p className="text-sm" style={{ whiteSpace: 'pre-wrap' }}>{deal.raw_text}</p>
                  </div>
                )}

                <div className="stack" style={{ gap: 10 }}>
                  {timeline.map((ev, idx) => (
                    <div key={`${ev.kind}-${ev.at}-${idx}`} className="card card-pad">
                      <div className="row-between" style={{ marginBottom: 4 }}>
                        <div className="row" style={{ gap: 8 }}>
                          <span className="badge">{ev.kind}</span>
                          <span className="fw-600 text-sm">{ev.title}</span>
                        </div>
                        <span className="text-xs muted mono">{formatDateTime(ev.at)}</span>
                      </div>
                      {ev.body && (
                        <p className="text-sm" style={{ color: 'var(--ink-secondary)', whiteSpace: 'pre-wrap', marginTop: 4 }}>
                          {ev.body}
                        </p>
                      )}
                      {ev.author && (
                        <div className="text-xs muted" style={{ marginTop: 6 }}>
                          Автор: {ev.author}
                        </div>
                      )}
                    </div>
                  ))}
                  {timeline.length === 0 && (
                    <div className="empty-state">
                      <Clock />
                      <span>История событий пока пуста</span>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* TAB 2: LED SPECS */}
            {tab === 'specs' && (
              <div className="stack" style={{ gap: 14 }}>
                <div className="row-between">
                  <div>
                    <h3 style={{ fontSize: 16, fontWeight: 700 }}>Техническое задание и экономика</h3>
                    <p className="text-xs muted">Структурированные поля карточки LED-экрана</p>
                  </div>
                  <button
                    type="button"
                    className={`btn ${specsDirty ? 'btn-primary' : 'btn-secondary'}`}
                    onClick={saveSpecs}
                  >
                    {specsDirty ? 'Сохранить изменения *' : 'Сохранить поля'}
                  </button>
                </div>

                {(specSchema?.sections || [])
                  .filter((s) => s.id !== 'files')
                  .map((section) => (
                    <div key={section.id} className="card">
                      <div className="card-header">
                        <span className="card-title">{section.title}</span>
                        {section.id === 'internal' && (
                          <span className="badge warning">Только внутри CRM</span>
                        )}
                      </div>
                      <div className="card-pad grid-2">
                        {section.fields.map((field) => {
                          const val = (specs[section.id] || {})[field.key];
                          if (field.computed) {
                            return (
                              <div
                                key={field.key}
                                style={{
                                  padding: '8px 11px',
                                  borderRadius: 8,
                                  background: 'var(--bg-subtle)',
                                  border: '1px solid var(--border-subtle)',
                                }}
                              >
                                <div className="text-xs muted">
                                  {field.label} {field.unit ? `(${field.unit})` : ''}
                                </div>
                                <div className="mono fw-600" style={{ marginTop: 2 }}>
                                  {val != null && val !== '' ? String(val) : '—'}
                                </div>
                              </div>
                            );
                          }
                          if (field.type === 'boolean') {
                            return (
                              <label key={field.key} className="row" style={{ gap: 8, cursor: 'pointer' }}>
                                <input
                                  type="checkbox"
                                  checked={Boolean(val)}
                                  onChange={(e) => updateSpecField(section.id, field.key, e.target.checked)}
                                  style={{ accentColor: 'var(--accent)' }}
                                />
                                <span className="text-sm">{field.label}</span>
                              </label>
                            );
                          }
                          if (field.type === 'select') {
                            return (
                              <label key={field.key} className="field">
                                <span className="field-label">
                                  {field.label} {field.unit ? `(${field.unit})` : ''}
                                </span>
                                <select
                                  className="select"
                                  value={String(val ?? '')}
                                  onChange={(e) => updateSpecField(section.id, field.key, e.target.value)}
                                >
                                  <option value="">—</option>
                                  {(field.options || []).map((opt) => (
                                    <option key={opt} value={opt}>
                                      {opt}
                                    </option>
                                  ))}
                                </select>
                              </label>
                            );
                          }
                          return (
                            <label key={field.key} className="field">
                              <span className="field-label">
                                {field.label} {field.unit ? `(${field.unit})` : ''}
                              </span>
                              <input
                                type={
                                  field.type === 'number' || field.type === 'integer'
                                    ? 'number'
                                    : field.type === 'date'
                                      ? 'date'
                                      : 'text'
                                }
                                className="input"
                                value={val != null ? String(val) : ''}
                                onChange={(e) => updateSpecField(section.id, field.key, e.target.value)}
                              />
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  ))}
              </div>
            )}

            {/* TAB 3: QUOTE & CALCULATOR */}
            {tab === 'quote' && (
              <div className="stack" style={{ gap: 18 }}>
                {activeQuote && (
                  <div className="card card-pad" style={{ borderLeft: '3px solid var(--success)' }}>
                    <div className="row-between" style={{ flexWrap: 'wrap', gap: 10 }}>
                      <div>
                        <div className="row" style={{ gap: 8 }}>
                          <span className="badge success">Актуальное КП v{activeQuote.version}</span>
                          <span className="mono text-xs muted">{activeQuote.number}</span>
                        </div>
                        <div className="fw-600" style={{ fontSize: 15, marginTop: 4 }}>
                          {activeQuote.filename}
                        </div>
                        <div className="row-wrap" style={{ marginTop: 6, gap: 14 }}>
                          <span className="text-sm">
                            Без НДС: <strong className="mono">{formatMoney(activeQuote.totals.without_vat)}</strong>
                          </span>
                          <span className="text-sm muted">
                            С НДС: <strong className="mono">{formatMoney(activeQuote.totals.with_vat)}</strong>
                          </span>
                          <span className="text-sm" style={{ color: 'var(--success)' }}>
                            Профит: <strong className="mono">{formatMoney(activeQuote.economics.profit_rub)}</strong> (
                            {activeQuote.economics.margin_percent}%)
                          </span>
                        </div>
                      </div>
                      <div className="row-wrap" style={{ gap: 6 }}>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() =>
                            apiDownload(`/kp/${activeQuote.id}.pdf`, activeQuote.filename || 'kp.pdf').catch((e) =>
                              toast.error(e.message),
                            )
                          }
                        >
                          <FileDown size={14} /> Скачать PDF
                        </button>
                        <button type="button" className="btn btn-secondary btn-sm" onClick={prepareRadistSend}>
                          <Send size={14} /> Отправить в Radist
                        </button>
                        <button type="button" className="btn btn-secondary btn-sm" onClick={createExecutionFromKp}>
                          <FolderKanban size={14} /> В проект
                        </button>
                        <button type="button" className="btn btn-secondary btn-sm" onClick={createPurchaseFromKp}>
                          <ShoppingCart size={14} /> Закупка
                        </button>
                      </div>
                    </div>

                    {sendDraft && (
                      <div
                        style={{
                          marginTop: 14,
                          padding: 14,
                          borderRadius: 'var(--radius-sm)',
                          background: 'var(--warning-soft)',
                          border: '1px solid var(--warning-border)',
                        }}
                        className="stack"
                      >
                        <div className="row-between">
                          <span className="fw-600 text-sm">Отправка КП одним сообщением ({sendDraft.filename})</span>
                          <div className="segmented">
                            <button
                              type="button"
                              className={`segmented-btn ${sendDraft.connection === 'telegram' ? 'active' : ''}`}
                              onClick={() => setSendDraft({ ...sendDraft, connection: 'telegram' })}
                            >
                              Telegram
                            </button>
                            <button
                              type="button"
                              className={`segmented-btn ${sendDraft.connection === 'max' ? 'active' : ''}`}
                              onClick={() => setSendDraft({ ...sendDraft, connection: 'max' })}
                            >
                              Max
                            </button>
                          </div>
                        </div>
                        {sendDraft.already_sent && (
                          <div className="text-xs" style={{ color: 'var(--warning)', fontWeight: 600 }}>
                            Внимание: это КП уже отправлялось клиенту ранее. Нажатие «Отправить» подтвердит повторную отправку.
                          </div>
                        )}
                        {sendDraft.late && (
                          <div className="text-xs" style={{ color: 'var(--warning)', fontWeight: 600 }}>
                            Внимание: сейчас после 20:00 по Москве.
                          </div>
                        )}
                        <textarea
                          className="textarea"
                          rows={5}
                          value={sendDraft.text}
                          onChange={(e) => setSendDraft({ ...sendDraft, text: e.target.value })}
                        />
                        <div className="row" style={{ justifyContent: 'flex-end' }}>
                          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setSendDraft(null)}>
                            Отмена
                          </button>
                          <button type="button" className="btn btn-primary btn-sm" onClick={confirmRadistSend}>
                            <Send size={14} /> Подтвердить и отправить
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                <CalculatorWidget
                  lockedLeadId={deal.id}
                  initialOverrides={calcInitialOverrides}
                  onSaved={async (saved) => {
                    setActiveQuote(saved);
                    await loadDeal(deal.id);
                    await onChanged();
                  }}
                />

                {quotes.length > 1 && (
                  <div className="card">
                    <div className="card-header">
                      <span className="card-title">История версий КП</span>
                    </div>
                    <div className="table-wrap">
                      <table className="table">
                        <thead>
                          <tr>
                            <th>Версия</th>
                            <th>Файл</th>
                            <th style={{ textAlign: 'right' }}>Без НДС</th>
                            <th style={{ textAlign: 'right' }}>Профит</th>
                            <th style={{ width: 90 }}></th>
                          </tr>
                        </thead>
                        <tbody>
                          {quotes.map((q) => (
                            <tr key={q.id}>
                              <td className="mono">
                                v{q.version} {q.is_current && <span className="badge success">тек.</span>}
                              </td>
                              <td className="text-sm">{q.filename}</td>
                              <td className="mono" style={{ textAlign: 'right' }}>
                                {formatMoney(q.totals.without_vat)}
                              </td>
                              <td className="mono" style={{ textAlign: 'right', color: 'var(--success)' }}>
                                {formatMoney(q.economics.profit_rub)}
                              </td>
                              <td>
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-xs"
                                  onClick={() =>
                                    apiDownload(`/kp/${q.id}.pdf`, q.filename || 'kp.pdf').catch((e) =>
                                      toast.error(e.message),
                                    )
                                  }
                                >
                                  PDF
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* TAB 4: OFFICE BLANKS & FILES */}
            {tab === 'docs' && (
              <div className="stack" style={{ gap: 16 }}>
                <div className="card">
                  <div className="card-header">
                    <div>
                      <span className="card-title">Генерация официальных бланков Medialive</span>
                      <p className="text-xs muted">Подставляются реквизиты юрлица, клиента и суммы из текущего КП</p>
                    </div>
                  </div>
                  <div className="card-pad grid-2">
                    {officeTemplates.map((tpl) => (
                      <div
                        key={tpl.kind}
                        className="row-between"
                        style={{
                          padding: '10px 12px',
                          borderRadius: 9,
                          border: '1px solid var(--border-subtle)',
                          background: 'var(--bg-subtle)',
                        }}
                      >
                        <div style={{ minWidth: 0 }}>
                          <div className="fw-600 text-sm">{tpl.name}</div>
                          <div className="text-xs muted mono">{tpl.kind}</div>
                        </div>
                        <div className="row" style={{ gap: 6 }}>
                          <button
                            type="button"
                            className="btn btn-secondary btn-xs"
                            onClick={() =>
                              apiDownload(`/leads/${deal.id}/office/${tpl.kind}`, `${tpl.name}.docx`, 'POST').catch(
                                (e) => toast.error(e.message),
                              )
                            }
                          >
                            DOCX
                          </button>
                          <button
                            type="button"
                            className="btn btn-primary btn-xs"
                            onClick={() =>
                              apiDownload(`/leads/${deal.id}/office/${tpl.kind}.pdf`, `${tpl.name}.pdf`, 'GET').catch(
                                (e) => toast.error(e.message),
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

                <div className="card card-pad">
                  <h3 style={{ fontSize: 14.5, fontWeight: 600, marginBottom: 10 }}>Файлы и вложения сделки</h3>
                  <form className="row-wrap" onSubmit={uploadFile} style={{ marginBottom: 14 }}>
                    <select
                      className="select sm"
                      style={{ width: 170 }}
                      value={uploadKind}
                      onChange={(e) => setUploadKind(e.target.value)}
                    >
                      <option value="kp_pdf">КП PDF</option>
                      <option value="client_photo">ТЗ / фото объекта</option>
                      <option value="calc_json">JSON расчёта</option>
                      <option value="other">Другое</option>
                    </select>
                    <input ref={fileRef} type="file" className="text-sm" />
                    <button type="submit" className="btn btn-secondary btn-sm">
                      <Upload size={14} /> Загрузить
                    </button>
                  </form>

                  <div className="stack" style={{ gap: 8 }}>
                    {attachments.map((file) => (
                      <div
                        key={file.id}
                        className="row-between"
                        style={{
                          padding: '9px 12px',
                          borderRadius: 8,
                          background: 'var(--bg-subtle)',
                          border: '1px solid var(--border-subtle)',
                        }}
                      >
                        <div className="row" style={{ gap: 8 }}>
                          <span className="badge">{file.kind}</span>
                          <span className="text-sm fw-600">{file.name}</span>
                        </div>
                      </div>
                    ))}
                    {(deal.calculations || []).map((calc) => (
                      <div
                        key={calc.id}
                        className="row-between"
                        style={{
                          padding: '9px 12px',
                          borderRadius: 8,
                          background: 'var(--bg-subtle)',
                          border: '1px solid var(--border-subtle)',
                        }}
                      >
                        <span className="text-sm fw-600">{calc.name}</span>
                        <button
                          type="button"
                          className="btn btn-secondary btn-xs"
                          onClick={() =>
                            apiDownload(`/documents/quotes/${calc.id}.pdf`, `kp-${calc.id}.pdf`).catch((e) =>
                              toast.error(e.message),
                            )
                          }
                        >
                          <ExternalLink size={12} /> PDF
                        </button>
                      </div>
                    ))}
                    {attachments.length === 0 && (deal.calculations || []).length === 0 && (
                      <p className="text-sm muted">Файлов пока нет</p>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* TAB 5: TASKS */}
            {tab === 'tasks' && (
              <div className="stack" style={{ gap: 14 }}>
                <form className="card card-pad" onSubmit={addTask}>
                  <div className="grid-2" style={{ marginBottom: 10 }}>
                    <input
                      className="input"
                      required
                      minLength={2}
                      value={taskTitle}
                      onChange={(e) => setTaskTitle(e.target.value)}
                      placeholder="Что нужно сделать по этой сделке?"
                    />
                    <input
                      type="datetime-local"
                      className="input"
                      value={taskDue}
                      onChange={(e) => setTaskDue(e.target.value)}
                    />
                  </div>
                  <button type="submit" className="btn btn-primary btn-sm">
                    <Plus size={14} /> Добавить задачу
                  </button>
                </form>

                <div className="stack" style={{ gap: 8 }}>
                  {deal.tasks.map((t) => (
                    <div key={t.id} className="card card-pad row-between">
                      <label className="row" style={{ gap: 10, cursor: 'pointer', flex: 1 }}>
                        <input
                          type="checkbox"
                          checked={t.is_completed}
                          onChange={() => toggleTask(t.id, t.is_completed)}
                          style={{ accentColor: 'var(--accent)' }}
                        />
                        <div>
                          <div
                            className="fw-600 text-sm"
                            style={{ textDecoration: t.is_completed ? 'line-through' : 'none' }}
                          >
                            {t.title}
                          </div>
                          <div className="text-xs muted">
                            {t.due_at ? formatDateTime(t.due_at) : 'Без срока'}
                            {t.responsible_user && ` · ${t.responsible_user.full_name}`}
                          </div>
                        </div>
                      </label>
                      <span className={`badge ${t.is_completed ? 'success' : ''}`}>
                        {t.is_completed ? 'Выполнена' : 'В работе'}
                      </span>
                    </div>
                  ))}
                  {deal.tasks.length === 0 && (
                    <div className="empty-state">
                      <CheckSquare />
                      <span>Задач по этой сделке ещё нет</span>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* TAB 6: ASK BOSS */}
            {tab === 'boss' && (
              <div className="stack" style={{ gap: 14 }}>
                <div className="card card-pad stack" style={{ gap: 10, minHeight: 260 }}>
                  {bossMessages.length === 0 && (
                    <div className="empty-state" style={{ padding: '32px 10px' }}>
                      <Bot />
                      <span>Задайте вопрос Боссу — он видит сумму, КП и внутреннюю экономику этой сделки</span>
                    </div>
                  )}
                  {bossMessages.map((m) => (
                    <div key={m.id} className={`msg-bubble ${m.direction === 'boss' ? 'in' : 'out'}`}>
                      <div style={{ fontSize: 11, opacity: 0.75, marginBottom: 3 }}>
                        {m.direction === 'boss' ? 'Босс' : m.author_name || 'Вы'}
                      </div>
                      <div>{m.body}</div>
                    </div>
                  ))}
                  {bossThinking && (
                    <div className="badge info" style={{ alignSelf: 'flex-start' }}>
                      Босс изучает сделку и ответит в течение пары минут...
                    </div>
                  )}
                </div>

                <form className="row" style={{ gap: 8 }} onSubmit={sendBossQuestion}>
                  <input
                    className="input"
                    required
                    value={bossText}
                    onChange={(e) => setBossText(e.target.value)}
                    placeholder="Например: можно ли дать скидку 5% при предоплате 100%?"
                  />
                  <button type="submit" className="btn btn-primary">
                    <Send size={14} /> Спросить
                  </button>
                </form>
              </div>
            )}
          </div>
        </div>
      ) : null}
    </Drawer>
  );
}
