import React, { useCallback, useEffect, useState } from 'react';
import {
  LayoutDashboard,
  Briefcase,
  Users,
  CheckSquare,
  MessageSquare,
  Calculator,
  FolderKanban,
  Package,
  Wrench,
  Wallet,
  FileText,
  Bot,
  Settings,
  Search,
  Plus,
  Sun,
  Moon,
  LogOut,
  Menu,
  X,
} from 'lucide-react';
import {
  apiFetch,
  apiPost,
  getToken,
  registerUnauthorizedHandler,
  setToken,
} from '@/api/client';
import type {
  Contact,
  Lead,
  PipelineStage,
  Project,
  SpecSchema,
  TaskDashboard,
  User,
} from '@/types/crm';
import { initials, ROLE_LABELS, toIsoOrNull } from '@/utils/format';
import { ToastProvider, useToast } from '@/components/ToastProvider';
import { AuthScreen } from '@/components/AuthScreen';
import { CommandPalette, type NavSection } from '@/components/CommandPalette';
import { Modal } from '@/components/Modal';
import { DealDrawer } from '@/components/DealDrawer';
import { DashboardPage } from '@/pages/DashboardPage';
import { DealsPage } from '@/pages/DealsPage';
import { ContactsPage } from '@/pages/ContactsPage';
import { TasksPage } from '@/pages/TasksPage';
import { InboxPage } from '@/pages/InboxPage';
import { CalculatorPage } from '@/pages/CalculatorPage';
import { ProjectsPage } from '@/pages/ProjectsPage';
import { WarehousePage } from '@/pages/WarehousePage';
import { InstallationsPage } from '@/pages/InstallationsPage';
import { FinancePage } from '@/pages/FinancePage';
import { DocumentsPage } from '@/pages/DocumentsPage';
import { BossPage } from '@/pages/BossPage';
import { SettingsPage } from '@/pages/SettingsPage';

const ROUTE_TO_SECTION: Record<string, NavSection> = {
  '/': 'dashboard',
  '/dashboard': 'dashboard',
  '/deals': 'deals',
  '/contacts': 'contacts',
  '/tasks': 'tasks',
  '/inbox': 'inbox',
  '/calculator': 'calculator',
  '/projects': 'projects',
  '/warehouse': 'warehouse',
  '/installations': 'installations',
  '/finance': 'finance',
  '/documents': 'documents',
  '/boss': 'boss',
  '/settings': 'settings',
};

function sectionFromPath(): NavSection {
  return ROUTE_TO_SECTION[window.location.pathname] || 'dashboard';
}

function CrmWorkspace() {
  const toast = useToast();
  const [hasToken, setHasToken] = useState(Boolean(getToken()));
  const [user, setUser] = useState<User | null>(null);
  const [section, setSection] = useState<NavSection>(sectionFromPath);
  const [theme, setTheme] = useState<'light' | 'dark'>(
    () => (localStorage.getItem('medialive_theme') === 'dark' ? 'dark' : 'light'),
  );
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  // Core shared state
  const [users, setUsers] = useState<User[]>([]);
  const [stages, setStages] = useState<PipelineStage[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [specSchema, setSpecSchema] = useState<SpecSchema | null>(null);
  const [defaultMarkup, setDefaultMarkup] = useState<number>(1.45);
  const [taskDash, setTaskDash] = useState<TaskDashboard>({
    today: 0,
    overdue: 0,
    week: 0,
    no_response_proposals: 0,
  });
  const [unreadInbox, setUnreadInbox] = useState(0);
  const [taskRefreshSignal, setTaskRefreshSignal] = useState(0);

  // Overlays
  const [cmdOpen, setCmdOpen] = useState(false);
  const [activeDealId, setActiveDealId] = useState<string | null>(null);
  const [openProjectId, setOpenProjectId] = useState<string | null>(null);
  const [newDealOpen, setNewDealOpen] = useState(false);
  const [newTaskOpen, setNewTaskOpen] = useState(false);

  // Quick-create forms
  const [dealForm, setDealForm] = useState({
    title: '',
    contact_name: '',
    contact_phone: '',
    contact_company: '',
    source: 'manual',
    amount: '',
    responsible_user_id: '',
    next_contact_at: '',
    raw_text: '',
  });
  const [taskForm, setTaskForm] = useState({
    title: '',
    due_at: '',
    priority: 'NORMAL',
    responsible_user_id: '',
    lead_id: '',
  });

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('medialive_theme', theme);
  }, [theme]);

  useEffect(() => {
    registerUnauthorizedHandler(() => {
      setHasToken(false);
      setUser(null);
    });
  }, []);

  useEffect(() => {
    const onPop = () => setSection(sectionFromPath());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const navigate = useCallback((next: NavSection) => {
    setSection(next);
    setMobileNavOpen(false);
    const targetPath = next === 'dashboard' ? '/' : `/${next}`;
    if (window.location.pathname !== targetPath) {
      window.history.pushState({}, '', targetPath);
    }
  }, []);

  const refreshCore = useCallback(async () => {
    try {
      const me = await apiFetch<User>('/auth/me');
      setUser(me);
      const [uList, stList, lList, cList, pList, schema, td, convs] = await Promise.all([
        apiFetch<User[]>('/auth/users'),
        apiFetch<PipelineStage[]>('/leads/stages'),
        apiFetch<Lead[]>('/leads'),
        apiFetch<Contact[]>('/contacts'),
        apiFetch<Project[]>('/projects'),
        apiFetch<SpecSchema>('/leads/spec-schema'),
        apiFetch<TaskDashboard>('/tasks/dashboard'),
        apiFetch<{ unread_count: number }[]>('/inbox/conversations').catch(() => []),
      ]);
      setUsers(uList);
      setStages(stList);
      setLeads(lList);
      setContacts(cList);
      setProjects(pList);
      setSpecSchema(schema);
      setTaskDash(td);
      setUnreadInbox(convs.reduce((sum, c) => sum + (c.unread_count || 0), 0));
      if (me.role === 'ADMIN') {
        apiFetch<{ default_markup_coefficient: number }>('/leads/pricing-settings')
          .then((ps) => setDefaultMarkup(ps.default_markup_coefficient || 1.45))
          .catch(() => {});
      }
    } catch (err) {
      if (getToken()) {
        toast.error(err instanceof Error ? err.message : 'Ошибка загрузки данных');
      }
    }
  }, [toast]);

  useEffect(() => {
    if (hasToken) {
      refreshCore();
    }
  }, [hasToken, refreshCore]);

  function logout() {
    setToken('');
    setHasToken(false);
    setUser(null);
  }

  function openNewDeal() {
    setDealForm({
      title: '',
      contact_name: '',
      contact_phone: '',
      contact_company: '',
      source: 'manual',
      amount: '',
      responsible_user_id: user?.id || '',
      next_contact_at: '',
      raw_text: '',
    });
    setNewDealOpen(true);
  }

  function openNewTask() {
    setTaskForm({
      title: '',
      due_at: '',
      priority: 'NORMAL',
      responsible_user_id: user?.id || '',
      lead_id: '',
    });
    setNewTaskOpen(true);
  }

  async function submitNewDeal(e: React.FormEvent) {
    e.preventDefault();
    try {
      const created = await apiPost<Lead>('/leads', {
        title: dealForm.title.trim(),
        contact_name: dealForm.contact_name.trim(),
        contact_phone: dealForm.contact_phone.trim() || null,
        contact_company: dealForm.contact_company.trim() || null,
        source: dealForm.source.trim() || 'manual',
        amount: dealForm.amount ? Number(dealForm.amount) : null,
        responsible_user_id: dealForm.responsible_user_id || null,
        next_contact_at: toIsoOrNull(dealForm.next_contact_at),
        raw_text: dealForm.raw_text.trim() || null,
      });
      setNewDealOpen(false);
      toast.success(`Сделка «${created.title}» создана`);
      await refreshCore();
      setActiveDealId(created.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания сделки');
    }
  }

  async function submitNewTask(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiPost('/tasks', {
        title: taskForm.title.trim(),
        due_at: toIsoOrNull(taskForm.due_at),
        priority: taskForm.priority,
        responsible_user_id: taskForm.responsible_user_id || null,
        lead_id: taskForm.lead_id || null,
      });
      setNewTaskOpen(false);
      toast.success('Задача создана');
      setTaskRefreshSignal((n) => n + 1);
      await refreshCore();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания задачи');
    }
  }

  function openProjectFromAnywhere(projectId: string) {
    setActiveDealId(null);
    setOpenProjectId(projectId);
    navigate('projects');
  }

  if (!hasToken) {
    return (
      <AuthScreen
        onAuthenticated={async () => {
          setHasToken(true);
        }}
      />
    );
  }

  const openDealsCount = leads.filter(
    (l) => l.status !== 'CLOSED_WON' && l.status !== 'CLOSED_LOST',
  ).length;

  const navGroups: {
    label: string;
    items: {
      id: NavSection;
      label: string;
      icon: React.ReactNode;
      badge?: number;
      badgeKind?: 'danger' | 'accent';
      adminOnly?: boolean;
    }[];
  }[] = [
    {
      label: 'Продажи',
      items: [
        { id: 'dashboard', label: 'Обзор', icon: <LayoutDashboard /> },
        { id: 'deals', label: 'Воронка сделок', icon: <Briefcase />, badge: openDealsCount },
        { id: 'contacts', label: 'Контакты', icon: <Users /> },
        {
          id: 'inbox',
          label: 'Сообщения',
          icon: <MessageSquare />,
          badge: unreadInbox || undefined,
          badgeKind: 'accent',
        },
        {
          id: 'tasks',
          label: 'Задачи',
          icon: <CheckSquare />,
          badge: taskDash.overdue || taskDash.today || undefined,
          badgeKind: taskDash.overdue > 0 ? 'danger' : undefined,
        },
      ],
    },
    {
      label: 'Инжиниринг и операции',
      items: [
        { id: 'calculator', label: 'Калькулятор LED', icon: <Calculator /> },
        { id: 'projects', label: 'Проекты', icon: <FolderKanban />, badge: projects.length || undefined },
        { id: 'warehouse', label: 'Склад', icon: <Package /> },
        { id: 'installations', label: 'Монтажи', icon: <Wrench /> },
      ],
    },
    {
      label: 'Управление',
      items: [
        { id: 'finance', label: 'Финансы', icon: <Wallet /> },
        { id: 'documents', label: 'Документы', icon: <FileText /> },
        { id: 'boss', label: 'Спросить Босса', icon: <Bot /> },
        { id: 'settings', label: 'Настройки', icon: <Settings />, adminOnly: true },
      ],
    },
  ];

  return (
    <div className="app-shell">
      <div
        className={`sidebar-backdrop ${mobileNavOpen ? 'open' : ''}`}
        onClick={() => setMobileNavOpen(false)}
      />

      <aside className={`sidebar ${mobileNavOpen ? 'open' : ''}`}>
        <div className="sidebar-brand">
          <div className="brand-mark">M</div>
          <div className="brand-text">
            <span className="brand-name">Medialive</span>
            <span className="brand-sub">LED CRM &amp; ERP</span>
          </div>
          <button
            type="button"
            className="btn btn-ghost btn-icon sm mobile-menu-btn"
            style={{ marginLeft: 'auto' }}
            onClick={() => setMobileNavOpen(false)}
          >
            <X size={16} />
          </button>
        </div>

        <nav className="sidebar-scroll" aria-label="Основная навигация">
          {navGroups.map((group) => (
            <div key={group.label} className="nav-group">
              <div className="nav-group-label">{group.label}</div>
              {group.items
                .filter((item) => !item.adminOnly || user?.role === 'ADMIN')
                .map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={`nav-item ${section === item.id ? 'active' : ''}`}
                    onClick={() => navigate(item.id)}
                  >
                    {item.icon}
                    <span>{item.label}</span>
                    {item.badge != null && item.badge > 0 && (
                      <span className={`nav-badge ${item.badgeKind || ''}`}>{item.badge}</span>
                    )}
                  </button>
                ))}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="avatar">{initials(user?.full_name)}</div>
          <div className="sidebar-user-meta">
            <div className="sidebar-user-name">{user?.full_name || 'Загрузка...'}</div>
            <div className="sidebar-user-role">
              {user ? ROLE_LABELS[user.role] || user.role : ''}
            </div>
          </div>
          <button
            type="button"
            className="btn btn-ghost btn-icon sm"
            onClick={logout}
            title="Выйти из аккаунта"
          >
            <LogOut size={15} />
          </button>
        </div>
      </aside>

      <div className="main-wrap">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="btn btn-ghost btn-icon mobile-menu-btn"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Открыть меню"
            >
              <Menu size={18} />
            </button>

            <button type="button" className="cmd-trigger" onClick={() => setCmdOpen(true)}>
              <Search size={15} />
              <span>Быстрый поиск сделок, контактов...</span>
              <kbd className="cmd-kbd">⌘K</kbd>
            </button>
          </div>

          <div className="topbar-right">
            <button type="button" className="btn btn-secondary btn-sm" onClick={openNewTask}>
              <Plus size={14} /> Задача
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={openNewDeal}>
              <Plus size={14} /> Сделка
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-icon"
              onClick={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
              title={theme === 'light' ? 'Тёмная тема' : 'Светлая тема'}
            >
              {theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}
            </button>
          </div>
        </header>

        <main className="page-content">
          {section === 'dashboard' && (
            <DashboardPage
              leads={leads}
              onNavigate={navigate}
              onOpenDeal={setActiveDealId}
              onNewDeal={openNewDeal}
              onNewTask={openNewTask}
            />
          )}

          {section === 'deals' && user && (
            <DealsPage
              leads={leads}
              stages={stages}
              users={users}
              currentUser={user}
              onRefresh={refreshCore}
              onOpenDeal={setActiveDealId}
              onNewDeal={openNewDeal}
            />
          )}

          {section === 'contacts' && (
            <ContactsPage
              contacts={contacts}
              onRefresh={refreshCore}
              onOpenDeal={setActiveDealId}
            />
          )}

          {section === 'tasks' && (
            <TasksPage
              users={users}
              onOpenDeal={setActiveDealId}
              onNewTask={openNewTask}
              refreshSignal={taskRefreshSignal}
            />
          )}

          {section === 'inbox' && (
            <InboxPage
              leads={leads}
              contacts={contacts}
              onOpenDeal={setActiveDealId}
              onLeadCreated={refreshCore}
            />
          )}

          {section === 'calculator' && <CalculatorPage leads={leads} onSaved={refreshCore} />}

          {section === 'projects' && (
            <ProjectsPage
              leads={leads}
              openProjectId={openProjectId}
              onClearOpenProject={() => setOpenProjectId(null)}
              onOpenDeal={setActiveDealId}
              onChanged={refreshCore}
            />
          )}

          {section === 'warehouse' && <WarehousePage />}

          {section === 'installations' && <InstallationsPage />}

          {section === 'finance' && (
            <FinancePage
              onOpenDeal={setActiveDealId}
              onOpenProject={openProjectFromAnywhere}
            />
          )}

          {section === 'documents' && user && (
            <DocumentsPage leads={leads} currentUser={user} />
          )}

          {section === 'boss' && <BossPage leads={leads} onOpenDeal={setActiveDealId} />}

          {section === 'settings' && user?.role === 'ADMIN' && (
            <SettingsPage
              stages={stages}
              users={users}
              defaultMarkup={defaultMarkup}
              onRefreshCore={refreshCore}
            />
          )}
        </main>
      </div>

      {/* Global Overlays */}
      <CommandPalette
        open={cmdOpen}
        onClose={() => setCmdOpen(false)}
        leads={leads}
        contacts={contacts}
        projects={projects}
        onNavigate={navigate}
        onOpenDeal={setActiveDealId}
        onOpenProject={openProjectFromAnywhere}
        onNewDeal={openNewDeal}
        onNewTask={openNewTask}
      />

      <DealDrawer
        leadId={activeDealId}
        stages={stages}
        users={users}
        specSchema={specSchema}
        defaultMarkup={defaultMarkup}
        onClose={() => setActiveDealId(null)}
        onChanged={refreshCore}
        onOpenProject={openProjectFromAnywhere}
      />

      {/* Quick Create Deal Modal */}
      <Modal
        open={newDealOpen}
        onClose={() => setNewDealOpen(false)}
        title="Новая сделка"
        subtitle="После создания откроется карточка с расчётом экрана и КП"
        size="lg"
      >
        <form onSubmit={submitNewDeal} className="stack">
          <div className="grid-2">
            <label className="field">
              <span className="field-label">Название сделки *</span>
              <input
                className="input"
                required
                minLength={2}
                value={dealForm.title}
                onChange={(e) => setDealForm({ ...dealForm, title: e.target.value })}
                placeholder="Экран P2.5 3840×2080 в шоурум"
              />
            </label>
            <label className="field">
              <span className="field-label">Имя клиента *</span>
              <input
                className="input"
                required
                minLength={2}
                value={dealForm.contact_name}
                onChange={(e) => setDealForm({ ...dealForm, contact_name: e.target.value })}
                placeholder="Иван Петров"
              />
            </label>
            <label className="field">
              <span className="field-label">Телефон</span>
              <input
                className="input mono"
                value={dealForm.contact_phone}
                onChange={(e) => setDealForm({ ...dealForm, contact_phone: e.target.value })}
                placeholder="+7 (999) 123-45-67"
              />
            </label>
            <label className="field">
              <span className="field-label">Компания</span>
              <input
                className="input"
                value={dealForm.contact_company}
                onChange={(e) => setDealForm({ ...dealForm, contact_company: e.target.value })}
                placeholder="ООО «Вектор»"
              />
            </label>
            <label className="field">
              <span className="field-label">Сумма без НДС, ₽</span>
              <input
                type="number"
                min="0"
                step="0.01"
                className="input mono"
                value={dealForm.amount}
                onChange={(e) => setDealForm({ ...dealForm, amount: e.target.value })}
                placeholder="Рассчитается в КП или вручную"
              />
            </label>
            <label className="field">
              <span className="field-label">Ответственный</span>
              <select
                className="select"
                value={dealForm.responsible_user_id}
                onChange={(e) => setDealForm({ ...dealForm, responsible_user_id: e.target.value })}
              >
                <option value="">Не назначен</option>
                {users.map((u) => (
                  <option key={u.id} value={u.id}>{u.full_name}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field-label">Источник</span>
              <input
                className="input"
                value={dealForm.source}
                onChange={(e) => setDealForm({ ...dealForm, source: e.target.value })}
              />
            </label>
            <label className="field">
              <span className="field-label">Следующий контакт</span>
              <input
                type="datetime-local"
                className="input"
                value={dealForm.next_contact_at}
                onChange={(e) => setDealForm({ ...dealForm, next_contact_at: e.target.value })}
              />
            </label>
          </div>
          <label className="field">
            <span className="field-label">Запрос клиента / комментарий</span>
            <textarea
              className="textarea"
              rows={3}
              value={dealForm.raw_text}
              onChange={(e) => setDealForm({ ...dealForm, raw_text: e.target.value })}
              placeholder="Размеры, место установки, пожелания по срокам..."
            />
          </label>
          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setNewDealOpen(false)}>
              Отмена
            </button>
            <button type="submit" className="btn btn-primary">Создать сделку</button>
          </div>
        </form>
      </Modal>

      {/* Quick Create Task Modal */}
      <Modal open={newTaskOpen} onClose={() => setNewTaskOpen(false)} title="Быстрая задача">
        <form onSubmit={submitNewTask} className="stack">
          <label className="field">
            <span className="field-label">Что нужно сделать *</span>
            <input
              className="input"
              required
              minLength={2}
              value={taskForm.title}
              onChange={(e) => setTaskForm({ ...taskForm, title: e.target.value })}
              placeholder="Перезвонить клиенту после отправки КП"
            />
          </label>
          <div className="grid-2">
            <label className="field">
              <span className="field-label">Срок</span>
              <input
                type="datetime-local"
                className="input"
                value={taskForm.due_at}
                onChange={(e) => setTaskForm({ ...taskForm, due_at: e.target.value })}
              />
            </label>
            <label className="field">
              <span className="field-label">Приоритет</span>
              <select
                className="select"
                value={taskForm.priority}
                onChange={(e) => setTaskForm({ ...taskForm, priority: e.target.value })}
              >
                <option value="LOW">Низкий</option>
                <option value="NORMAL">Обычный</option>
                <option value="HIGH">Высокий</option>
                <option value="URGENT">Срочно</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">Ответственный</span>
              <select
                className="select"
                value={taskForm.responsible_user_id}
                onChange={(e) => setTaskForm({ ...taskForm, responsible_user_id: e.target.value })}
              >
                <option value="">Я ({user?.full_name})</option>
                {users.map((u) => (
                  <option key={u.id} value={u.id}>{u.full_name}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field-label">Связанная сделка</span>
              <select
                className="select"
                value={taskForm.lead_id}
                onChange={(e) => setTaskForm({ ...taskForm, lead_id: e.target.value })}
              >
                <option value="">Без сделки</option>
                {leads.map((l) => (
                  <option key={l.id} value={l.id}>{l.title}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setNewTaskOpen(false)}>
              Отмена
            </button>
            <button type="submit" className="btn btn-primary">Создать задачу</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

export function App() {
  return (
    <ToastProvider>
      <CrmWorkspace />
    </ToastProvider>
  );
}
