import React, { useEffect, useState } from 'react';
import { Bot, Send, Briefcase, RefreshCw, Sparkles } from 'lucide-react';
import { apiFetch, apiPost } from '@/api/client';
import type { BossMessageItem, BossThreadSummary, Lead } from '@/types/crm';
import { formatDateTime, formatMoney } from '@/utils/format';
import { useToast } from '@/components/ToastProvider';

interface BossPageProps {
  leads: Lead[];
  onOpenDeal: (leadId: string) => void;
}

export function BossPage({ leads, onOpenDeal }: BossPageProps) {
  const toast = useToast();
  const [threads, setThreads] = useState<BossThreadSummary[]>([]);
  const [selectedLeadId, setSelectedLeadId] = useState<string>('');
  const [messages, setMessages] = useState<BossMessageItem[]>([]);
  const [thinking, setThinking] = useState(false);
  const [question, setQuestion] = useState('');
  const [sending, setSending] = useState(false);

  async function loadThreads() {
    try {
      const list = await apiFetch<BossThreadSummary[]>('/boss/threads');
      setThreads(list);
      if (!selectedLeadId && list[0]) {
        setSelectedLeadId(list[0].lead_id);
      } else if (!selectedLeadId && leads[0]) {
        setSelectedLeadId(leads[0].id);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки веток Босса');
    }
  }

  async function loadThread(leadId: string) {
    if (!leadId) return;
    try {
      const data = await apiFetch<{ thinking: boolean; messages: BossMessageItem[] }>(`/leads/${leadId}/boss`);
      setMessages(data.messages);
      setThinking(data.thinking);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки диалога');
    }
  }

  useEffect(() => {
    loadThreads();
  }, []);

  useEffect(() => {
    if (selectedLeadId) loadThread(selectedLeadId);
  }, [selectedLeadId]);

  useEffect(() => {
    if (!selectedLeadId || !thinking) return;
    const t = setInterval(() => {
      loadThread(selectedLeadId);
      loadThreads();
    }, 10000);
    return () => clearInterval(t);
  }, [selectedLeadId, thinking]);

  async function ask(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedLeadId || !question.trim()) return;
    setSending(true);
    try {
      await apiPost(`/leads/${selectedLeadId}/boss`, { text: question.trim() });
      setQuestion('');
      toast.info('Вопрос отправлен Боссу');
      await Promise.all([loadThread(selectedLeadId), loadThreads()]);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка отправки');
    } finally {
      setSending(false);
    }
  }

  const currentLead = leads.find((l) => l.id === selectedLeadId);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Спросить Босса / Ассистент</h1>
          <p className="page-subtitle">Согласование скидок, условий и нестандартных расчётов по сделкам</p>
        </div>
        <div className="page-actions">
          <select
            className="select sm"
            style={{ width: 260 }}
            value={selectedLeadId}
            onChange={(e) => setSelectedLeadId(e.target.value)}
          >
            <option value="">Выберите сделку для вопроса...</option>
            {leads.map((l) => (
              <option key={l.id} value={l.id}>
                {l.title} {l.amount ? `(${formatMoney(l.amount)})` : ''}
              </option>
            ))}
          </select>
          <button type="button" className="btn btn-secondary" onClick={loadThreads}>
            <RefreshCw size={14} /> Обновить
          </button>
        </div>
      </div>

      <div className="inbox-layout" style={{ gridTemplateColumns: '320px minmax(0, 1fr)' }}>
        {/* Left Thread List */}
        <aside className="inbox-pane">
          <div style={{ padding: '12px 14px', borderBottom: '1px solid var(--border-subtle)', fontWeight: 600, fontSize: 13.5 }}>
            Активные согласования ({threads.length})
          </div>
          <div style={{ flex: 1, overflowY: 'auto' }}>
            {threads.map((t) => (
              <button
                key={t.lead_id}
                type="button"
                onClick={() => setSelectedLeadId(t.lead_id)}
                style={{
                  width: '100%',
                  textAlign: 'left',
                  padding: '12px 14px',
                  border: 0,
                  borderBottom: '1px solid var(--border-subtle)',
                  background: selectedLeadId === t.lead_id ? 'var(--accent-soft)' : 'transparent',
                }}
              >
                <div className="row-between">
                  <span className="fw-600 text-sm" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {t.lead_title}
                  </span>
                  {t.thinking && <span className="badge warning">ждёт ответа</span>}
                </div>
                <div className="text-xs muted" style={{ marginTop: 4, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {t.last_message}
                </div>
                <div className="row-between text-xs muted" style={{ marginTop: 4 }}>
                  <span>{t.contact_name || '—'}</span>
                  <span className="mono">{t.lead_amount ? formatMoney(t.lead_amount) : ''}</span>
                </div>
              </button>
            ))}
            {threads.length === 0 && (
              <div className="empty-state" style={{ padding: 28 }}>
                <Sparkles size={24} />
                <span className="text-sm">Вопросов Боссу ещё не задавали</span>
                <span className="text-xs">Выберите сделку справа и напишите первый вопрос</span>
              </div>
            )}
          </div>
        </aside>

        {/* Right Chat */}
        <section className="inbox-pane">
          {selectedLeadId ? (
            <>
              <div
                style={{
                  padding: '12px 16px',
                  borderBottom: '1px solid var(--border-subtle)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                }}
              >
                <div>
                  <div className="fw-600">{currentLead?.title || 'Сделка'}</div>
                  <div className="text-xs muted">
                    {currentLead?.contact?.company || currentLead?.contact?.name || ''}
                    {currentLead?.amount ? ` · ${formatMoney(currentLead.amount)} без НДС` : ''}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => onOpenDeal(selectedLeadId)}
                >
                  <Briefcase size={14} /> Открыть сделку
                </button>
              </div>

              <div style={{ flex: 1, overflowY: 'auto', padding: 16 }} className="stack">
                {messages.length === 0 && (
                  <div className="empty-state" style={{ margin: 'auto' }}>
                    <Bot />
                    <span className="fw-600">Согласование по сделке</span>
                    <span className="text-xs">
                      Босс автоматически получит контекст сделки, версию КП и маржинальность
                    </span>
                  </div>
                )}
                {messages.map((m) => (
                  <div key={m.id} className={`msg-bubble ${m.direction === 'boss' ? 'in' : 'out'}`}>
                    <div style={{ fontSize: 11, opacity: 0.75, marginBottom: 3 }}>
                      {m.direction === 'boss' ? 'Босс' : m.author_name || 'Менеджер'}
                    </div>
                    <div>{m.body}</div>
                    {m.created_at && (
                      <div style={{ fontSize: 10.5, opacity: 0.65, marginTop: 4 }}>
                        {formatDateTime(m.created_at)}
                      </div>
                    )}
                  </div>
                ))}
                {thinking && (
                  <div className="badge info" style={{ alignSelf: 'flex-start' }}>
                    Босс изучает вопрос и ответит в течение пары минут...
                  </div>
                )}
              </div>

              <form
                onSubmit={ask}
                style={{ padding: 12, borderTop: '1px solid var(--border-subtle)', background: 'var(--bg-subtle)' }}
                className="row"
              >
                <input
                  className="input"
                  required
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Задайте вопрос Боссу по этой сделке..."
                />
                <button type="submit" className="btn btn-primary" disabled={sending}>
                  <Send size={14} /> Спросить
                </button>
              </form>
            </>
          ) : (
            <div className="empty-state" style={{ flex: 1, justifyContent: 'center' }}>
              <Bot />
              <span>Выберите сделку в списке сверху, чтобы задать вопрос Боссу</span>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
