import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Search,
  Briefcase,
  Users,
  FolderKanban,
  ArrowRight,
  Plus,
  LayoutDashboard,
  Calculator,
  Wallet,
  FileText,
  Package,
  Wrench,
  MessageSquare,
  CheckSquare,
  Bot,
  Settings,
} from 'lucide-react';
import type { Contact, Lead, Project } from '@/types/crm';
import { formatMoney } from '@/utils/format';

export type NavSection =
  | 'dashboard'
  | 'deals'
  | 'contacts'
  | 'tasks'
  | 'inbox'
  | 'calculator'
  | 'projects'
  | 'warehouse'
  | 'installations'
  | 'finance'
  | 'documents'
  | 'boss'
  | 'settings';

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  leads: Lead[];
  contacts: Contact[];
  projects: Project[];
  onNavigate: (section: NavSection) => void;
  onOpenDeal: (leadId: string) => void;
  onOpenProject: (projectId: string) => void;
  onNewDeal: () => void;
  onNewTask: () => void;
}

const NAV_COMMANDS: { id: NavSection; label: string; icon: React.ReactNode }[] = [
  { id: 'dashboard', label: 'Обзор и аналитика', icon: <LayoutDashboard size={15} /> },
  { id: 'deals', label: 'Воронка сделок', icon: <Briefcase size={15} /> },
  { id: 'contacts', label: 'Контакты и клиенты', icon: <Users size={15} /> },
  { id: 'tasks', label: 'Задачи', icon: <CheckSquare size={15} /> },
  { id: 'inbox', label: 'Сообщения (Inbox)', icon: <MessageSquare size={15} /> },
  { id: 'calculator', label: 'Калькулятор LED-экранов', icon: <Calculator size={15} /> },
  { id: 'projects', label: 'Проекты', icon: <FolderKanban size={15} /> },
  { id: 'warehouse', label: 'Склад и остатки', icon: <Package size={15} /> },
  { id: 'installations', label: 'Монтажи и бригады', icon: <Wrench size={15} /> },
  { id: 'finance', label: 'Финансы и прибыль', icon: <Wallet size={15} /> },
  { id: 'documents', label: 'Документы и бланки', icon: <FileText size={15} /> },
  { id: 'boss', label: 'Спросить Босса', icon: <Bot size={15} /> },
  { id: 'settings', label: 'Настройки CRM', icon: <Settings size={15} /> },
];

export function CommandPalette({
  open,
  onClose,
  leads,
  contacts,
  projects,
  onNavigate,
  onOpenDeal,
  onOpenProject,
  onNewDeal,
  onNewTask,
}: CommandPaletteProps) {
  const [query, setQuery] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      setQuery('');
      setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  const q = query.trim().toLowerCase();

  const matchedLeads = useMemo(() => {
    if (!q) return leads.slice(0, 4);
    return leads
      .filter(
        (l) =>
          l.title.toLowerCase().includes(q) ||
          (l.contact?.company || '').toLowerCase().includes(q) ||
          (l.contact?.name || '').toLowerCase().includes(q) ||
          (l.contact?.phone || '').toLowerCase().includes(q),
      )
      .slice(0, 6);
  }, [leads, q]);

  const matchedProjects = useMemo(() => {
    if (!q) return projects.slice(0, 3);
    return projects.filter((p) => p.name.toLowerCase().includes(q)).slice(0, 5);
  }, [projects, q]);

  const matchedContacts = useMemo(() => {
    if (!q) return [];
    return contacts
      .filter(
        (c) =>
          c.name.toLowerCase().includes(q) ||
          (c.company || '').toLowerCase().includes(q) ||
          (c.phone || '').toLowerCase().includes(q) ||
          (c.inn || '').includes(q),
      )
      .slice(0, 5);
  }, [contacts, q]);

  const matchedNav = useMemo(() => {
    if (!q) return NAV_COMMANDS.slice(0, 6);
    return NAV_COMMANDS.filter((n) => n.label.toLowerCase().includes(q));
  }, [q]);

  if (!open) return null;

  return (
    <div
      className="overlay"
      style={{ alignItems: 'flex-start', paddingTop: '11vh' }}
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal" style={{ maxWidth: 600 }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            padding: '12px 16px',
            borderBottom: '1px solid var(--border-subtle)',
          }}
        >
          <Search size={17} style={{ color: 'var(--ink-muted)', flexShrink: 0 }} />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Поиск сделок, контактов, проектов или разделов..."
            style={{
              flex: 1,
              border: 0,
              outline: 'none',
              background: 'transparent',
              fontSize: 14.5,
            }}
          />
          <span className="cmd-kbd">ESC</span>
        </div>

        <div style={{ maxHeight: 420, overflowY: 'auto', padding: 10 }}>
          {!q && (
            <div style={{ marginBottom: 12 }}>
              <div className="nav-group-label">Быстрые действия</div>
              <div className="row-wrap" style={{ padding: '2px 6px' }}>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => {
                    onClose();
                    onNewDeal();
                  }}
                >
                  <Plus size={14} /> Новая сделка
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => {
                    onClose();
                    onNewTask();
                  }}
                >
                  <Plus size={14} /> Быстрая задача
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => {
                    onClose();
                    onNavigate('calculator');
                  }}
                >
                  <Calculator size={14} /> Рассчитать экран
                </button>
              </div>
            </div>
          )}

          {matchedLeads.length > 0 && (
            <div style={{ marginBottom: 12 }}>
              <div className="nav-group-label">Сделки</div>
              {matchedLeads.map((lead) => (
                <button
                  key={lead.id}
                  type="button"
                  className="nav-item"
                  onClick={() => {
                    onClose();
                    onOpenDeal(lead.id);
                  }}
                >
                  <Briefcase size={15} />
                  <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {lead.title}
                    {lead.contact?.company && (
                      <span className="muted"> · {lead.contact.company}</span>
                    )}
                  </span>
                  <span className="mono text-xs" style={{ color: 'var(--success)' }}>
                    {lead.amount ? formatMoney(lead.amount) : '—'}
                  </span>
                </button>
              ))}
            </div>
          )}

          {matchedProjects.length > 0 && (
            <div style={{ marginBottom: 12 }}>
              <div className="nav-group-label">Проекты</div>
              {matchedProjects.map((project) => (
                <button
                  key={project.id}
                  type="button"
                  className="nav-item"
                  onClick={() => {
                    onClose();
                    onOpenProject(project.id);
                  }}
                >
                  <FolderKanban size={15} />
                  <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {project.name}
                  </span>
                  <ArrowRight size={13} />
                </button>
              ))}
            </div>
          )}

          {matchedContacts.length > 0 && (
            <div style={{ marginBottom: 12 }}>
              <div className="nav-group-label">Контакты</div>
              {matchedContacts.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  className="nav-item"
                  onClick={() => {
                    onClose();
                    onNavigate('contacts');
                  }}
                >
                  <Users size={15} />
                  <span style={{ flex: 1 }}>
                    {c.name} {c.company ? `· ${c.company}` : ''}
                  </span>
                  <span className="mono text-xs muted">{c.phone || c.inn || ''}</span>
                </button>
              ))}
            </div>
          )}

          {matchedNav.length > 0 && (
            <div>
              <div className="nav-group-label">Разделы</div>
              {matchedNav.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className="nav-item"
                  onClick={() => {
                    onClose();
                    onNavigate(item.id);
                  }}
                >
                  {item.icon}
                  <span style={{ flex: 1 }}>{item.label}</span>
                  <ArrowRight size={13} />
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
