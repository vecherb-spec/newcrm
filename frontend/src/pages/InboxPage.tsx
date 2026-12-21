import React, { useEffect, useState } from 'react';
import {
  MessageSquare,
  RefreshCw,
  Send,
  Briefcase,
  Search,
  Link2,
  Paperclip,
  Download,
} from 'lucide-react';
import { apiFetch, apiPatch, apiPost } from '@/api/client';
import type { Contact, InboxChannelStatus, InboxConversation, Lead } from '@/types/crm';
import { formatDateTime } from '@/utils/format';
import { useToast } from '@/components/ToastProvider';

interface InboxPageProps {
  leads: Lead[];
  contacts: Contact[];
  onOpenDeal: (leadId: string) => void;
  onLeadCreated: () => Promise<void>;
}

export function InboxPage({ leads, contacts, onOpenDeal, onLeadCreated }: InboxPageProps) {
  const toast = useToast();
  const [channels, setChannels] = useState<InboxChannelStatus[]>([]);
  const [selectedChannel, setSelectedChannel] = useState<string>('');
  const [conversations, setConversations] = useState<InboxConversation[]>([]);
  const [selected, setSelected] = useState<InboxConversation | null>(null);
  const [search, setSearch] = useState('');
  const [text, setText] = useState('');
  const [filename, setFilename] = useState('');
  const [sending, setSending] = useState(false);
  const [syncing, setSyncing] = useState(false);

  async function loadAll(channel = selectedChannel) {
    try {
      const [ch, convs] = await Promise.all([
        apiFetch<InboxChannelStatus[]>('/inbox/channels'),
        apiFetch<InboxConversation[]>(
          `/inbox/conversations${channel ? `?channel=${encodeURIComponent(channel)}` : ''}`,
        ),
      ]);
      setChannels(ch);
      setConversations(convs);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки сообщений');
    }
  }

  useEffect(() => {
    loadAll(selectedChannel);
  }, [selectedChannel]);

  async function openConversation(id: string) {
    try {
      const detail = await apiFetch<InboxConversation>(`/inbox/conversations/${id}`);
      setSelected(detail);
      loadAll(selectedChannel);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Не удалось открыть диалог');
    }
  }

  async function sendMessage(e: React.FormEvent) {
    e.preventDefault();
    if (!selected || !text.trim()) return;
    setSending(true);
    try {
      await apiPost(`/inbox/conversations/${selected.id}/messages`, {
        text: text.trim(),
        original_filename: filename || null,
      });
      setText('');
      setFilename('');
      await openConversation(selected.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка отправки сообщения');
    } finally {
      setSending(false);
    }
  }

  async function linkConversation(contactId: string | null, leadId: string | null) {
    if (!selected) return;
    try {
      await apiPatch(`/inbox/conversations/${selected.id}/link`, {
        contact_id: contactId || null,
        lead_id: leadId || null,
      });
      toast.success('Привязка диалога обновлена');
      await openConversation(selected.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Не удалось привязать диалог');
    }
  }

  async function createLead() {
    if (!selected) return;
    try {
      const lead = await apiPost<Lead>(`/inbox/conversations/${selected.id}/lead`, {
        title: selected.title || 'Сделка из входящих сообщений',
        source: 'inbox',
      });
      toast.success(`Сделка «${lead.title}» создана`);
      await onLeadCreated();
      await openConversation(selected.id);
      onOpenDeal(lead.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания сделки');
    }
  }

  async function runRadistBackfill() {
    setSyncing(true);
    try {
      const res = await apiPost<{ status: string; items: number }>('/inbox/radist/backfill');
      toast.info(
        res.status === 'ok'
          ? `Синхронизация Radist завершена: +${res.items} сообщ.`
          : 'Канал Radist не подключён в переменных окружения',
      );
      await loadAll(selectedChannel);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка синхронизации Radist');
    } finally {
      setSyncing(false);
    }
  }

  const filteredConvs = conversations.filter((c) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return [c.title, c.contact?.name, c.contact?.company, c.contact?.phone]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
      .includes(q);
  });

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Сообщения (Inbox)</h1>
          <p className="page-subtitle">Единый центр переписки из Radist (Telegram/Max/WA), почты и ВКонтакте</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn btn-secondary" onClick={runRadistBackfill} disabled={syncing}>
            <Download size={14} /> {syncing ? 'Синхронизация...' : 'Подтянуть Radist'}
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => loadAll(selectedChannel)}>
            <RefreshCw size={14} /> Обновить
          </button>
        </div>
      </div>

      <div className="inbox-layout">
        {/* Channels */}
        <aside className="inbox-pane inbox-channels-col" style={{ padding: 12 }}>
          <div className="nav-group-label" style={{ paddingBottom: 8 }}>Каналы связи</div>
          <button
            type="button"
            className={`nav-item ${selectedChannel === '' ? 'active' : ''}`}
            onClick={() => setSelectedChannel('')}
          >
            <MessageSquare />
            <span>Все каналы</span>
          </button>
          {channels.map((ch) => (
            <button
              key={ch.channel}
              type="button"
              className={`nav-item ${selectedChannel === ch.channel ? 'active' : ''}`}
              onClick={() => setSelectedChannel(ch.channel)}
              style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 2 }}
            >
              <div className="row" style={{ width: '100%', justifyContent: 'space-between' }}>
                <span className="fw-600 text-sm">{ch.channel}</span>
                <span
                  className="stage-dot"
                  style={{ background: ch.connected ? 'var(--success)' : 'var(--ink-faint)' }}
                  title={ch.connected ? 'Подключено' : 'Не подключено'}
                />
              </div>
              <span className="text-xs muted" style={{ fontWeight: 400 }}>{ch.label}</span>
            </button>
          ))}
        </aside>

        {/* Dialogs List */}
        <section className="inbox-pane">
          <div style={{ padding: 10, borderBottom: '1px solid var(--border-subtle)' }}>
            <div className="search-wrap">
              <Search />
              <input
                className="input sm"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Поиск диалога..."
              />
            </div>
          </div>
          <div style={{ flex: 1, overflowY: 'auto' }}>
            {filteredConvs.map((c) => {
              const active = selected?.id === c.id;
              return (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => openConversation(c.id)}
                  style={{
                    width: '100%',
                    textAlign: 'left',
                    padding: '12px 14px',
                    border: 0,
                    borderBottom: '1px solid var(--border-subtle)',
                    background: active ? 'var(--accent-soft)' : 'transparent',
                    transition: 'background 0.14s',
                  }}
                >
                  <div className="row-between" style={{ gap: 6 }}>
                    <span className="fw-600 text-sm" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {c.title}
                    </span>
                    {c.unread_count > 0 && <span className="nav-badge accent">{c.unread_count}</span>}
                  </div>
                  <div className="row-between text-xs muted" style={{ marginTop: 4 }}>
                    <span>{c.contact?.company || c.contact?.name || 'Не привязан'}</span>
                    <span className="badge" style={{ fontSize: 10, padding: '0 6px' }}>{c.channel}</span>
                  </div>
                </button>
              );
            })}
            {filteredConvs.length === 0 && (
              <div className="empty-state" style={{ padding: 32 }}>
                <MessageSquare size={26} />
                <span className="text-sm">Диалогов пока нет</span>
              </div>
            )}
          </div>
        </section>

        {/* Chat Area */}
        <section className="inbox-pane">
          {selected ? (
            <>
              <div
                style={{
                  padding: '12px 16px',
                  borderBottom: '1px solid var(--border-subtle)',
                  display: 'flex',
                  flexWrap: 'wrap',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 10,
                }}
              >
                <div>
                  <div className="fw-600" style={{ fontSize: 15 }}>{selected.title}</div>
                  <div className="text-xs muted">
                    {selected.contact ? `${selected.contact.name} ${selected.contact.phone || ''}` : 'Контакт не привязан'}
                  </div>
                </div>
                <div className="row-wrap" style={{ gap: 6 }}>
                  <select
                    className="select sm"
                    style={{ width: 170 }}
                    value={selected.contact_id || ''}
                    onChange={(e) => linkConversation(e.target.value || null, selected.lead_id || null)}
                    title="Привязать контакт"
                  >
                    <option value="">Контакт не выбран</option>
                    {contacts.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} {c.company ? `(${c.company})` : ''}
                      </option>
                    ))}
                  </select>
                  <select
                    className="select sm"
                    style={{ width: 170 }}
                    value={selected.lead_id || ''}
                    onChange={(e) => linkConversation(selected.contact_id || null, e.target.value || null)}
                    title="Привязать сделку"
                  >
                    <option value="">Сделка не выбрана</option>
                    {leads.map((l) => (
                      <option key={l.id} value={l.id}>
                        {l.title}
                      </option>
                    ))}
                  </select>
                  {selected.lead_id ? (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => onOpenDeal(selected.lead_id!)}
                    >
                      <Briefcase size={13} /> Сделка
                    </button>
                  ) : (
                    <button type="button" className="btn btn-primary btn-sm" onClick={createLead}>
                      <Link2 size={13} /> Создать сделку
                    </button>
                  )}
                </div>
              </div>

              <div style={{ flex: 1, overflowY: 'auto', padding: 16 }} className="stack">
                {(selected.messages || []).map((msg) => (
                  <div
                    key={msg.id}
                    className={`msg-bubble ${msg.direction === 'OUTBOUND' ? 'out' : 'in'}`}
                  >
                    {msg.sender_name && msg.direction === 'INBOUND' && (
                      <div style={{ fontSize: 11, fontWeight: 600, marginBottom: 3, opacity: 0.75 }}>
                        {msg.sender_name}
                      </div>
                    )}
                    <div>{msg.body || msg.original_filename || 'Вложение'}</div>
                    {msg.original_filename && (
                      <div className="row" style={{ gap: 4, marginTop: 4, fontSize: 12, opacity: 0.85 }}>
                        <Paperclip size={12} /> {msg.original_filename}
                      </div>
                    )}
                    <div style={{ marginTop: 5, fontSize: 10.5, opacity: 0.7 }}>
                      {formatDateTime(msg.occurred_at)}
                    </div>
                  </div>
                ))}
              </div>

              <form
                onSubmit={sendMessage}
                style={{
                  padding: 12,
                  borderTop: '1px solid var(--border-subtle)',
                  background: 'var(--bg-subtle)',
                }}
              >
                <div className="row" style={{ gap: 8 }}>
                  <input
                    className="input"
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    placeholder="Напишите сообщение клиенту..."
                    required
                  />
                  <button type="submit" className="btn btn-primary" disabled={sending}>
                    <Send size={14} /> Отправить
                  </button>
                </div>
                <div className="row-between" style={{ marginTop: 6 }}>
                  <label className="text-xs muted row" style={{ gap: 6, cursor: 'pointer' }}>
                    <Paperclip size={13} />
                    <span>{filename || 'Прикрепить имя файла (опционально)'}</span>
                    <input
                      type="file"
                      style={{ display: 'none' }}
                      onChange={(e) => setFilename(e.target.files?.[0]?.name || '')}
                    />
                  </label>
                  {filename && (
                    <button type="button" className="btn btn-ghost btn-xs" onClick={() => setFilename('')}>
                      Очистить
                    </button>
                  )}
                </div>
              </form>
            </>
          ) : (
            <div className="empty-state" style={{ flex: 1, justifyContent: 'center' }}>
              <MessageSquare />
              <span className="fw-600">Выберите диалог слева</span>
              <span className="text-xs">Здесь отображается полная переписка и привязка к сделкам</span>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
