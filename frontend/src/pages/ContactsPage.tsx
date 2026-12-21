import React, { useEffect, useState } from 'react';
import {
  Search,
  Plus,
  Building2,
  Phone,
  Mail,
  Sparkles,
  Trash2,
  Briefcase,
  X,
  Save,
} from 'lucide-react';
import { apiDelete, apiFetch, apiPatch, apiPost } from '@/api/client';
import type { Contact, Lead } from '@/types/crm';
import { formatMoney } from '@/utils/format';
import { Drawer } from '@/components/Modal';
import { useToast } from '@/components/ToastProvider';

interface ContactsPageProps {
  contacts: Contact[];
  onRefresh: () => Promise<void>;
  onOpenDeal: (leadId: string) => void;
}

const EMPTY_CONTACT = {
  name: '',
  company: '',
  phone: '',
  email: '',
  telegram: '',
  vk: '',
  radist_chat_id: '',
  inn: '',
  kpp: '',
  ogrn: '',
  legal_address: '',
  bank_name: '',
  bank_bik: '',
  bank_account: '',
  bank_corr_account: '',
};

export function ContactsPage({ contacts, onRefresh, onOpenDeal }: ContactsPageProps) {
  const toast = useToast();
  const [query, setQuery] = useState('');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editing, setEditing] = useState<Contact | null>(null);
  const [form, setForm] = useState(EMPTY_CONTACT);
  const [linkedDeals, setLinkedDeals] = useState<Lead[]>([]);
  const [dadataLoading, setDadataLoading] = useState(false);
  const [saving, setSaving] = useState(false);

  const filtered = contacts.filter((c) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return [c.name, c.company, c.phone, c.email, c.inn, c.telegram]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
      .includes(q);
  });

  async function openContact(contact: Contact | null) {
    setEditing(contact);
    if (contact) {
      setForm({
        name: contact.name || '',
        company: contact.company || '',
        phone: contact.phone || '',
        email: contact.email || '',
        telegram: contact.telegram || '',
        vk: contact.vk || '',
        radist_chat_id: contact.radist_chat_id || '',
        inn: contact.inn || '',
        kpp: contact.kpp || '',
        ogrn: contact.ogrn || '',
        legal_address: contact.legal_address || '',
        bank_name: contact.bank_name || '',
        bank_bik: contact.bank_bik || '',
        bank_account: contact.bank_account || '',
        bank_corr_account: contact.bank_corr_account || '',
      });
      setDrawerOpen(true);
      try {
        const deals = await apiFetch<Lead[]>(`/contacts/${contact.id}/leads`);
        setLinkedDeals(deals);
      } catch {
        setLinkedDeals([]);
      }
    } else {
      setForm(EMPTY_CONTACT);
      setLinkedDeals([]);
      setDrawerOpen(true);
    }
  }

  async function lookupInn() {
    const inn = form.inn.trim();
    if (!inn) {
      toast.error('Введите ИНН для автозаполнения');
      return;
    }
    setDadataLoading(true);
    try {
      const data = await apiFetch<Record<string, string>>(`/integrations/dadata/${encodeURIComponent(inn)}`);
      setForm((prev) => ({
        ...prev,
        company: data.name || data.full_name || prev.company,
        kpp: data.kpp || prev.kpp,
        ogrn: data.ogrn || prev.ogrn,
        legal_address: data.address || prev.legal_address,
      }));
      toast.success('Реквизиты заполнены из DaData');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Не удалось найти организацию по ИНН');
    } finally {
      setDadataLoading(false);
    }
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = Object.fromEntries(
        Object.entries(form).map(([k, v]) => [k, v.trim() === '' ? null : v.trim()]),
      );
      if (editing) {
        await apiPatch(`/contacts/${editing.id}`, payload);
        toast.success('Контакт обновлён');
      } else {
        await apiPost('/contacts', payload);
        toast.success('Контакт создан');
      }
      setDrawerOpen(false);
      await onRefresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка сохранения контакта');
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    if (!editing) return;
    if (!window.confirm(`Удалить контакт «${editing.name}»?`)) return;
    try {
      await apiDelete(`/contacts/${editing.id}`);
      toast.success('Контакт удалён');
      setDrawerOpen(false);
      await onRefresh();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка удаления контакта');
    }
  }

  useEffect(() => {
    onRefresh();
  }, []);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Контакты и контрагенты</h1>
          <p className="page-subtitle">Клиентская база, реквизиты юрлиц, мессенджеры и связанные сделки ({contacts.length})</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn btn-primary" onClick={() => openContact(null)}>
            <Plus size={15} /> Новый контакт
          </button>
        </div>
      </div>

      <div className="filter-bar">
        <div className="search-wrap">
          <Search />
          <input
            className="input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Поиск по имени, компании, телефону, email или ИНН..."
          />
        </div>
      </div>

      <div className="card">
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Контакт</th>
                <th>Компания / ИНН</th>
                <th>Телефон</th>
                <th>Email</th>
                <th>Мессенджеры</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((c) => (
                <tr key={c.id} className="clickable" onClick={() => openContact(c)}>
                  <td className="fw-600">{c.name}</td>
                  <td>
                    <div>{c.company || '—'}</div>
                    {c.inn && <div className="text-xs muted mono">ИНН {c.inn}</div>}
                  </td>
                  <td className="mono text-sm">{c.phone || '—'}</td>
                  <td className="text-sm">{c.email || '—'}</td>
                  <td>
                    <div className="row-wrap" style={{ gap: 4 }}>
                      {c.telegram && <span className="badge info">{c.telegram}</span>}
                      {c.vk && <span className="badge">VK</span>}
                      {c.radist_chat_id && <span className="badge accent">Radist</span>}
                      {!c.telegram && !c.vk && !c.radist_chat_id && <span className="muted">—</span>}
                    </div>
                  </td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={5} className="muted" style={{ textAlign: 'center', padding: 36 }}>
                    Контактов не найдено
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <Drawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        size="md"
        header={
          <div className="row-between" style={{ paddingBottom: 14 }}>
            <div>
              <h2 style={{ fontSize: 18, fontWeight: 700 }}>
                {editing ? editing.name : 'Новый контакт'}
              </h2>
              <p className="text-xs muted">
                {editing?.company || 'Контактные данные и реквизиты контрагента'}
              </p>
            </div>
            <div className="row" style={{ gap: 6 }}>
              {editing && (
                <button
                  type="button"
                  className="btn btn-ghost btn-icon sm"
                  style={{ color: 'var(--danger)' }}
                  onClick={handleDelete}
                  title="Удалить контакт"
                >
                  <Trash2 size={16} />
                </button>
              )}
              <button type="button" className="btn btn-ghost btn-icon sm" onClick={() => setDrawerOpen(false)}>
                <X size={18} />
              </button>
            </div>
          </div>
        }
      >
        <form onSubmit={handleSave} className="stack" style={{ padding: 20, gap: 16 }}>
          <div className="card card-pad stack">
            <h3 style={{ fontSize: 14, fontWeight: 600 }}>Основные данные</h3>
            <div className="grid-2">
              <label className="field">
                <span className="field-label">Имя / ФИО *</span>
                <input
                  className="input"
                  required
                  minLength={2}
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                />
              </label>
              <label className="field">
                <span className="field-label">Компания</span>
                <input
                  className="input"
                  value={form.company}
                  onChange={(e) => setForm({ ...form, company: e.target.value })}
                />
              </label>
              <label className="field">
                <span className="field-label">Телефон</span>
                <input
                  className="input mono"
                  value={form.phone}
                  onChange={(e) => setForm({ ...form, phone: e.target.value })}
                  placeholder="+7 (999) 000-00-00"
                />
              </label>
              <label className="field">
                <span className="field-label">Email</span>
                <input
                  type="email"
                  className="input"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                />
              </label>
              <label className="field">
                <span className="field-label">Telegram</span>
                <input
                  className="input"
                  value={form.telegram}
                  onChange={(e) => setForm({ ...form, telegram: e.target.value })}
                  placeholder="@username"
                />
              </label>
              <label className="field">
                <span className="field-label">Radist Chat ID</span>
                <input
                  className="input mono"
                  value={form.radist_chat_id}
                  onChange={(e) => setForm({ ...form, radist_chat_id: e.target.value })}
                />
              </label>
            </div>
          </div>

          <div className="card card-pad stack">
            <div className="row-between">
              <h3 style={{ fontSize: 14, fontWeight: 600 }}>Юридические и банковские реквизиты</h3>
              <button
                type="button"
                className="btn btn-secondary btn-xs"
                onClick={lookupInn}
                disabled={dadataLoading}
              >
                <Sparkles size={13} /> {dadataLoading ? 'Ищем...' : 'Заполнить по ИНН'}
              </button>
            </div>
            <div className="grid-3">
              <label className="field">
                <span className="field-label">ИНН</span>
                <input
                  className="input mono"
                  value={form.inn}
                  onChange={(e) => setForm({ ...form, inn: e.target.value })}
                  placeholder="7700000000"
                />
              </label>
              <label className="field">
                <span className="field-label">КПП</span>
                <input
                  className="input mono"
                  value={form.kpp}
                  onChange={(e) => setForm({ ...form, kpp: e.target.value })}
                />
              </label>
              <label className="field">
                <span className="field-label">ОГРН</span>
                <input
                  className="input mono"
                  value={form.ogrn}
                  onChange={(e) => setForm({ ...form, ogrn: e.target.value })}
                />
              </label>
            </div>
            <label className="field">
              <span className="field-label">Юридический адрес</span>
              <input
                className="input"
                value={form.legal_address}
                onChange={(e) => setForm({ ...form, legal_address: e.target.value })}
              />
            </label>
            <div className="grid-2">
              <label className="field">
                <span className="field-label">Банк</span>
                <input
                  className="input"
                  value={form.bank_name}
                  onChange={(e) => setForm({ ...form, bank_name: e.target.value })}
                />
              </label>
              <label className="field">
                <span className="field-label">БИК</span>
                <input
                  className="input mono"
                  value={form.bank_bik}
                  onChange={(e) => setForm({ ...form, bank_bik: e.target.value })}
                />
              </label>
              <label className="field">
                <span className="field-label">Расчётный счёт</span>
                <input
                  className="input mono"
                  value={form.bank_account}
                  onChange={(e) => setForm({ ...form, bank_account: e.target.value })}
                />
              </label>
              <label className="field">
                <span className="field-label">Корр. счёт</span>
                <input
                  className="input mono"
                  value={form.bank_corr_account}
                  onChange={(e) => setForm({ ...form, bank_corr_account: e.target.value })}
                />
              </label>
            </div>
          </div>

          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setDrawerOpen(false)}>
              Отмена
            </button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              <Save size={14} /> {saving ? 'Сохраняем...' : 'Сохранить контакт'}
            </button>
          </div>

          {editing && (
            <div className="card">
              <div className="card-header">
                <span className="card-title">Связанные сделки ({linkedDeals.length})</span>
              </div>
              <div className="card-pad stack" style={{ gap: 8 }}>
                {linkedDeals.map((d) => (
                  <button
                    key={d.id}
                    type="button"
                    className="row-between"
                    style={{
                      padding: '9px 12px',
                      borderRadius: 8,
                      border: '1px solid var(--border-subtle)',
                      background: 'var(--bg-subtle)',
                      textAlign: 'left',
                    }}
                    onClick={() => {
                      setDrawerOpen(false);
                      onOpenDeal(d.id);
                    }}
                  >
                    <div className="row" style={{ gap: 8 }}>
                      <Briefcase size={14} style={{ color: 'var(--accent)' }} />
                      <span className="fw-600 text-sm">{d.title}</span>
                    </div>
                    <span className="mono text-sm" style={{ color: 'var(--success)' }}>
                      {d.amount ? formatMoney(d.amount) : '—'}
                    </span>
                  </button>
                ))}
                {linkedDeals.length === 0 && (
                  <p className="text-sm muted">Сделок с этим контактом пока нет</p>
                )}
              </div>
            </div>
          )}
        </form>
      </Drawer>
    </div>
  );
}
