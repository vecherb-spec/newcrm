import { DndContext, PointerSensor, useSensor, useSensors, type DragEndEvent } from '@dnd-kit/core'
import { useDraggable, useDroppable } from '@dnd-kit/core'
import {
  Banknote,
  Kanban,
  LogOut,
  Mail,
  Moon,
  Plus,
  Search,
  Settings,
  Sun,
} from 'lucide-react'
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, Route, Routes, useNavigate, useParams } from 'react-router-dom'
import { api, money, type Deal, type FeedItem, type ModuleItem, type SearchAll, type Stage, type User } from './api'
import { CalculatorPage } from './calculator'
import { AssistantPanel, DashboardPage, DealOps, DocumentsPage, FinanceExtras, InstallationPage, InstallationsPage, LeadsPage, NoticeBell, ServicePage, WarehousePage } from './pages'

type Theme = 'light' | 'dark' | 'system'

function applyTheme(theme: Theme) {
  const dark = theme === 'dark' || (theme === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.classList.toggle('dark', dark)
}

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)
  const [theme, setTheme] = useState<Theme>(() => (localStorage.getItem('theme') as Theme) || 'system')

  useEffect(() => {
    applyTheme(theme)
    localStorage.setItem('theme', theme)
  }, [theme])

  useEffect(() => {
    api.me().then(setUser).catch(() => setUser(null)).finally(() => setReady(true))
  }, [])

  if (!ready) return <div className="p-8 text-sm text-[var(--color-muted)]">Загрузка…</div>
  if (!user) return <Login onLogin={setUser} />
  return <Shell user={user} theme={theme} setTheme={setTheme} onLogout={() => { void api.logout(); setUser(null) }} />
}

function Login({ onLogin }: { onLogin: (user: User) => void }) {
  const [login, setLogin] = useState('owner')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  async function submit(event: FormEvent) {
    event.preventDefault()
    try {
      onLogin(await api.login(login, password))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ошибка входа')
    }
  }
  return (
    <div className="min-h-screen grid place-items-center p-6">
      <form onSubmit={submit} className="w-full max-w-sm rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)] p-6 shadow-sm">
        <p className="text-xs uppercase tracking-[0.2em] text-[var(--color-muted)]">Medialive</p>
        <h1 className="mt-2 text-2xl font-semibold">Вход в CRM</h1>
        <label className="mt-6 block text-sm">Логин или email
          <input value={login} onChange={(e) => setLogin(e.target.value)} className="mt-1 w-full rounded-lg border border-[var(--color-line)] bg-transparent px-3 py-2" />
        </label>
        <label className="mt-3 block text-sm">Пароль
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} className="mt-1 w-full rounded-lg border border-[var(--color-line)] bg-transparent px-3 py-2" />
        </label>
        {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
        <button className="mt-5 w-full rounded-lg bg-[var(--color-accent)] px-3 py-2 text-white">Войти</button>
      </form>
    </div>
  )
}

function Shell({ user, theme, setTheme, onLogout }: { user: User; theme: Theme; setTheme: (theme: Theme) => void; onLogout: () => void }) {
  const [palette, setPalette] = useState(false)
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setPalette(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
  return (
    <div className="min-h-screen md:grid md:grid-cols-[220px_1fr]">
      <aside className="border-b border-[var(--color-line)] bg-[var(--color-panel)] p-4 md:border-b-0 md:border-r">
        <div className="flex items-center justify-between md:block">
          <div>
            <p className="text-xs uppercase tracking-[0.18em] text-[var(--color-muted)]">Medialive</p>
            <p className="font-semibold">CRM v2</p>
          </div>
          <p className="text-xs text-[var(--color-muted)] md:mt-1">{user.full_name}</p>
        </div>
        <nav className="mt-4 flex gap-2 overflow-x-auto md:flex-col">
          <p className="hidden px-3 text-[10px] uppercase tracking-wide text-[var(--color-muted)] md:block">Продажи</p>
          <NavLink to="/" icon={<Kanban size={16} />} label="Дашборд" />
          <NavLink to="/leads" icon={<Kanban size={16} />} label="Лиды" />
          <NavLink to="/deals" icon={<Kanban size={16} />} label="Сделки" />
          <NavLink to="/calculator" icon={<Kanban size={16} />} label="Калькулятор" />
          <NavLink to="/mail" icon={<Mail size={16} />} label="Почта" />
          <p className="hidden px-3 pt-2 text-[10px] uppercase tracking-wide text-[var(--color-muted)] md:block">Операции</p>
          <NavLink to="/documents" icon={<Kanban size={16} />} label="Документы" />
          <NavLink to="/warehouse" icon={<Kanban size={16} />} label="Склад" />
          <NavLink to="/installations" icon={<Kanban size={16} />} label="Монтажи" />
          <NavLink to="/service" icon={<Kanban size={16} />} label="Сервис" />
          <p className="hidden px-3 pt-2 text-[10px] uppercase tracking-wide text-[var(--color-muted)] md:block">Учёт</p>
          <NavLink to="/finance" icon={<Banknote size={16} />} label="Финансы" />
          <NavLink to="/settings" icon={<Settings size={16} />} label="Настройки" />
        </nav>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <button onClick={() => setPalette(true)} className="inline-flex h-8 items-center rounded-lg border border-[var(--color-line)] px-2 text-xs">⌘K</button>
          <NoticeBell />
          <AssistantPanel />
          <button onClick={() => setTheme(theme === 'dark' ? 'light' : theme === 'light' ? 'system' : 'dark')} className="inline-flex h-8 items-center rounded-lg border border-[var(--color-line)] px-2">
            {theme === 'dark' ? <Moon size={14} /> : <Sun size={14} />}
          </button>
          <button onClick={onLogout} className="inline-flex h-8 items-center rounded-lg border border-[var(--color-line)] px-2"><LogOut size={14} /></button>
        </div>
      </aside>
      <main className="min-w-0 p-4 md:p-6">
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/leads" element={<LeadsPage />} />
          <Route path="/leads/:id" element={<DealPage />} />
          <Route path="/deals" element={<Pipeline />} />
          <Route path="/deals/:id" element={<DealPage />} />
          <Route path="/calculator" element={<CalculatorPage />} />
          <Route path="/deals/:id/calculator" element={<CalculatorPage />} />
          <Route path="/documents" element={<DocumentsPage />} />
          <Route path="/warehouse" element={<WarehousePage />} />
          <Route path="/installations" element={<InstallationsPage />} />
          <Route path="/installations/:id" element={<InstallationPage />} />
          <Route path="/service" element={<ServicePage />} />
          <Route path="/mail" element={<MailPage />} />
          <Route path="/finance" element={<FinancePage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
      {palette && <CommandPalette onClose={() => setPalette(false)} />}
    </div>
  )
}

function NavLink({ to, icon, label }: { to: string; icon: ReactNode; label: string }) {
  return <Link to={to} className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm hover:bg-[var(--color-bg)]">{icon}{label}</Link>
}

function Pipeline() {
  const [stages, setStages] = useState<Stage[]>([])
  const [deals, setDeals] = useState<Deal[]>([])
  const [view, setView] = useState<'kanban' | 'table'>('kanban')
  const [followup, setFollowup] = useState(false)
  const [creating, setCreating] = useState(false)
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }))
  const navigate = useNavigate()

  async function load() {
    const [stageRows, dealRows] = await Promise.all([api.stages(), api.deals(followup ? '?followup=true' : '')])
    setStages(stageRows)
    setDeals(dealRows)
  }
  useEffect(() => { void load() }, [followup])

  async function onDragEnd(event: DragEndEvent) {
    const dealId = String(event.active.id)
    const stage = event.over?.id ? String(event.over.id) : null
    if (!stage) return
    await api.patchDeal(dealId, { stage_code: stage })
    await load()
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Воронка</h1>
          <p className="text-sm text-[var(--color-muted)]">Суммы этапов без НДС</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={() => setFollowup((v) => !v)} className={`rounded-lg border px-3 py-2 text-sm ${followup ? 'border-[var(--color-warn)] text-[var(--color-warn)]' : 'border-[var(--color-line)]'}`}>Дожимы</button>
          <button onClick={() => setView(view === 'kanban' ? 'table' : 'kanban')} className="rounded-lg border border-[var(--color-line)] px-3 py-2 text-sm">{view === 'kanban' ? 'Таблица' : 'Канбан'}</button>
          <button onClick={() => setCreating(true)} className="flex items-center gap-1 rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white"><Plus size={14} />Сделка</button>
        </div>
      </div>
      {view === 'kanban' ? (
        <DndContext sensors={sensors} onDragEnd={(event) => void onDragEnd(event)}>
          <div className="mt-5 flex gap-3 overflow-x-auto pb-4">
            {stages.filter((stage) => !stage.is_won && !stage.is_lost).map((stage) => (
              <Column key={stage.code} stage={stage} deals={deals.filter((deal) => deal.stage_code === stage.code)} onOpen={(id) => navigate(`/deals/${id}`)} />
            ))}
          </div>
        </DndContext>
      ) : (
        <table className="mt-5 w-full text-left text-sm">
          <thead className="text-[var(--color-muted)]"><tr><th className="py-2">Сделка</th><th>Этап</th><th>Сумма</th></tr></thead>
          <tbody>
            {deals.map((deal) => (
              <tr key={deal.id} className="border-t border-[var(--color-line)]">
                <td className="py-2"><Link to={`/deals/${deal.id}`}>{deal.title}</Link></td>
                <td>{stages.find((stage) => stage.code === deal.stage_code)?.name}</td>
                <td className="tabular">{money(deal.amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {creating && <CreateDeal onClose={() => setCreating(false)} onCreated={(id) => navigate(`/deals/${id}`)} />}
    </div>
  )
}

function Column({ stage, deals, onOpen }: { stage: Stage; deals: Deal[]; onOpen: (id: string) => void }) {
  const { setNodeRef } = useDroppable({ id: stage.code })
  const sum = deals.reduce((acc, deal) => acc + (deal.amount || 0), 0)
  return (
    <section ref={setNodeRef} className="w-72 shrink-0 rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)] p-3">
      <div className="flex items-baseline justify-between">
        <h2 className="text-sm font-medium">{stage.name}</h2>
        <span className="tabular text-xs text-[var(--color-muted)]">{money(sum)}</span>
      </div>
      <div className="mt-3 space-y-2">
        {deals.map((deal) => <DealCard key={deal.id} deal={deal} onOpen={onOpen} />)}
      </div>
    </section>
  )
}

function DealCard({ deal, onOpen }: { deal: Deal; onOpen: (id: string) => void }) {
  const { attributes, listeners, setNodeRef, transform } = useDraggable({ id: deal.id })
  return (
    <button
      ref={setNodeRef}
      style={{ transform: transform ? `translate(${transform.x}px, ${transform.y}px)` : undefined }}
      {...listeners}
      {...attributes}
      onClick={() => onOpen(deal.id)}
      className={`w-full rounded-xl border p-3 text-left ${deal.followup_needed ? 'border-[var(--color-warn)]' : 'border-[var(--color-line)]'}`}
    >
      <p className="text-sm font-medium">{deal.title}</p>
      <p className="mt-1 text-xs text-[var(--color-muted)]">{deal.contact?.name || deal.company?.name || deal.source}</p>
      <p className="tabular mt-2 text-sm">{money(deal.amount)}</p>
    </button>
  )
}

function CreateDeal({ onClose, onCreated }: { onClose: () => void; onCreated: (id: string) => void }) {
  const [title, setTitle] = useState('')
  const [phone, setPhone] = useState('')
  async function submit(event: FormEvent) {
    event.preventDefault()
    const deal = await api.createDeal({ title, contact_name: title, contact_phone: phone })
    onCreated(deal.id)
  }
  return (
    <div className="fixed inset-0 grid place-items-center bg-black/30 p-4">
      <form onSubmit={(e) => void submit(e)} className="w-full max-w-md rounded-2xl bg-[var(--color-panel)] p-5">
        <h2 className="text-lg font-semibold">Новая сделка</h2>
        <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Название" className="mt-4 w-full rounded-lg border border-[var(--color-line)] bg-transparent px-3 py-2" />
        <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Телефон" className="mt-2 w-full rounded-lg border border-[var(--color-line)] bg-transparent px-3 py-2" />
        <div className="mt-4 flex justify-end gap-2">
          <button type="button" onClick={onClose}>Отмена</button>
          <button className="rounded-lg bg-[var(--color-accent)] px-3 py-2 text-white">Создать</button>
        </div>
      </form>
    </div>
  )
}

function DealPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const [deal, setDeal] = useState<Deal | null>(null)
  const [feed, setFeed] = useState<FeedItem[]>([])
  const [tab, setTab] = useState<'quotes' | 'finance' | 'files' | 'install'>('quotes')
  const [channel, setChannel] = useState('note')
  const [body, setBody] = useState('')
  const [modules, setModules] = useState<ModuleItem[]>([])
  const [form, setForm] = useState({ width_mm: 3840, height_mm: 2080, env: 'indoor', construction: 'monolith', placement: 'wall', module: '', rate: 83.8, work_mode: 'install' })

  async function load() {
    const [card, messages, options] = await Promise.all([api.deal(id), api.feed(id), api.kpOptions()])
    setDeal(card)
    setFeed(messages)
    setModules(options.modules)
    setForm((prev) => ({
      ...prev,
      width_mm: card.width_mm || prev.width_mm,
      height_mm: card.height_mm || prev.height_mm,
      env: card.env,
      construction: card.construction || 'monolith',
      placement: card.placement,
      rate: options.rate.value,
    }))
  }
  useEffect(() => { void load() }, [id])
  useEffect(() => {
    const source = new EventSource('/api/events')
    source.onmessage = () => { void load() }
    return () => source.close()
  }, [id])

  const filtered = useMemo(() => modules.filter((item) => item.env === (form.env === 'outdoor' ? 'Улица' : 'Интерьер')), [modules, form.env])

  if (!deal) return <p>Загрузка сделки…</p>
  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1.1fr)_minmax(320px,0.9fr)]">
      <section className="space-y-4">
        <div>
          <Link to={deal.kind === 'lead' ? '/leads' : '/deals'} className="text-sm text-[var(--color-muted)]">{deal.kind === 'lead' ? '← Лиды' : '← Сделки'}</Link>
          <h1 className="mt-1 text-2xl font-semibold">{deal.title}</h1>
          <p className="tabular text-sm text-[var(--color-muted)]">{money(deal.amount)} без НДС · {deal.env === 'outdoor' ? 'улица' : 'интерьер'} · {deal.width_mm || '—'}×{deal.height_mm || '—'}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Link to={`/calculator?deal_id=${deal.id}`} className="rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white">Открыть в калькуляторе</Link>
            {deal.kind === 'lead' && (
              <button className="rounded-lg border border-[var(--color-line)] px-3 py-2 text-sm" onClick={() => void api.convertLead(deal.id).then(() => navigate(`/deals/${deal.id}`))}>Перевести в сделку</button>
            )}
          </div>
        </div>
        <div className="rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)] p-4">
          <h2 className="font-medium">Клиент</h2>
          <p className="mt-2 text-sm">{deal.company?.name || 'Без компании'} · ИНН {deal.company?.inn || '—'}</p>
          <p className="text-sm">{deal.contact?.name} · {deal.contact?.email || 'нет email'}</p>
          <button className="mt-2 text-sm text-[var(--color-accent)]" onClick={() => deal.contact?.phone && navigator.clipboard.writeText(deal.contact.phone)}>
            {deal.contact?.phone || 'нет телефона'} · копировать
          </button>
          <p className="mt-1 text-xs text-[var(--color-muted)]">Max {deal.contact?.max_id || '—'} · TG {deal.contact?.telegram || '—'}</p>
        </div>
        <div className="rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)] p-4">
          <h2 className="font-medium">Параметры экрана</h2>
          <div className="mt-3 grid grid-cols-2 gap-2 text-sm">
            <label>Ширина, мм<input type="number" value={form.width_mm} onChange={(e) => setForm({ ...form, width_mm: Number(e.target.value) })} className="mt-1 w-full rounded border border-[var(--color-line)] bg-transparent px-2 py-1" /></label>
            <label>Высота, мм<input type="number" value={form.height_mm} onChange={(e) => setForm({ ...form, height_mm: Number(e.target.value) })} className="mt-1 w-full rounded border border-[var(--color-line)] bg-transparent px-2 py-1" /></label>
          </div>
          <div className="mt-3 flex gap-3 text-sm">
            <label><input type="radio" name="env" checked={form.env === 'indoor'} onChange={() => { setForm({ ...form, env: 'indoor', module: '' }); void api.patchDeal(deal.id, { env: 'indoor' }) }} /> Интерьер</label>
            <label><input type="radio" name="env" checked={form.env === 'outdoor'} onChange={() => { setForm({ ...form, env: 'outdoor', module: '' }); void api.patchDeal(deal.id, { env: 'outdoor' }) }} /> Улица</label>
          </div>
          <div className="mt-2 flex flex-col gap-1 text-sm">
            {[['monolith', 'Монолитный'], ['cabinet', 'Кабинетный'], ['frontal', 'Фронтальный']].map(([value, label]) => (
              <label key={value}><input type="radio" name="construction" checked={form.construction === value} onChange={() => { setForm({ ...form, construction: value }); void api.patchDeal(deal.id, { construction: value }) }} /> {label}</label>
            ))}
          </div>
          <select value={form.module} onChange={(e) => setForm({ ...form, module: e.target.value })} className="mt-3 w-full rounded border border-[var(--color-line)] bg-transparent px-2 py-2 text-sm">
            <option value="">Модуль 3840/7680 Гц</option>
            {filtered.map((item) => <option key={item.name} value={item.name}>P{item.pitch} · {item.hz} Гц</option>)}
          </select>
        </div>
        <div className="flex gap-2 text-sm">
          {[['quotes', 'Расчёты КП'], ['finance', 'Финансы и счета'], ['files', 'Файлы'], ['install', 'Закупка и монтаж']].map(([key, label]) => (
            <button key={key} onClick={() => setTab(key as typeof tab)} className={`rounded-lg px-3 py-1 ${tab === key ? 'bg-[var(--color-accent)] text-white' : 'border border-[var(--color-line)]'}`}>{label}</button>
          ))}
        </div>
        {tab === 'quotes' && (
          <div className="rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)] p-4">
            <p className="text-sm text-[var(--color-muted)]">Полный расчёт с конструкцией, сеткой и КП открывается на отдельной странице.</p>
            <Link to={`/calculator?deal_id=${deal.id}`} className="mt-3 inline-block rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white">Открыть в калькуляторе</Link>
            <ul className="mt-3 space-y-2 text-sm">
              {(deal.quotes || []).map((quote) => (
                <li key={quote.id} className="flex items-center justify-between rounded-lg border border-[var(--color-line)] px-3 py-2">
                  <span>{quote.number} · v{quote.version} · {money(quote.total_without_vat)}</span>
                  <a href={`/api/quotes/${quote.id}/pdf`} className="text-[var(--color-accent)]">PDF</a>
                </li>
              ))}
            </ul>
          </div>
        )}
        {tab === 'finance' && <p className="text-sm text-[var(--color-muted)]">Счета 80/20 и P&L открываются в разделе «Финансы». Профит экрана считается отдельно от монтажа и доставки.</p>}
        {tab === 'files' && (
          <ul className="text-sm">{(deal.files || []).map((file) => <li key={file.id}><a href={`/api/files/${file.id}`}>{file.filename}</a></li>)}</ul>
        )}
        {tab === 'install' && <DealOps dealId={deal.id} />}
      </section>
      <section className="flex min-h-[70vh] flex-col rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)]">
        <div className="border-b border-[var(--color-line)] px-4 py-3 font-medium">Лента</div>
        <div className="flex-1 space-y-3 overflow-y-auto p-4">
          {feed.map((item) => (
            <article key={item.id} className={`max-w-[90%] rounded-xl px-3 py-2 text-sm ${item.direction === 'in' ? 'bg-[var(--color-bg)]' : 'ml-auto bg-teal-700/10'}`}>
              <p className="text-[10px] uppercase tracking-wide text-[var(--color-muted)]">{item.channel} · {item.sender_name || ''}</p>
              <p>{item.body}</p>
            </article>
          ))}
        </div>
        <form className="border-t border-[var(--color-line)] p-3" onSubmit={(event) => {
          event.preventDefault()
          void api.reply(deal.id, { channel, body }).then(() => { setBody(''); return load() })
        }}>
          <div className="mb-2 flex gap-2 text-xs">
            {['max', 'telegram', 'email', 'note'].map((item) => (
              <button type="button" key={item} onClick={() => setChannel(item)} className={`rounded-full px-2 py-1 ${channel === item ? 'bg-[var(--color-accent)] text-white' : 'border border-[var(--color-line)]'}`}>{item === 'note' ? 'Заметка' : item}</button>
            ))}
            {(deal.quotes || []).filter((quote) => quote.is_current).map((quote) => (
              <button type="button" key={quote.id} onClick={() => void api.reply(deal.id, { channel, body: `КП ${quote.filename}`, quote_id: quote.id }).then(load)} className="rounded-full border border-[var(--color-line)] px-2 py-1">КП в 1 клик</button>
            ))}
          </div>
          <textarea value={body} onChange={(e) => setBody(e.target.value)} className="h-20 w-full rounded-lg border border-[var(--color-line)] bg-transparent p-2 text-sm" placeholder="Ответ клиенту или заметка" />
          <button className="mt-2 rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white">Отправить</button>
        </form>
      </section>
    </div>
  )
}

function MailPage() {
  const [threads, setThreads] = useState<{ id: string; subject: string; unread_count: number }[]>([])
  const [active, setActive] = useState<string>('')
  const [detail, setDetail] = useState<{ subject: string; messages: { id: string; body_text: string | null; from_addr: string | null }[] } | null>(null)
  useEffect(() => { void api.mailThreads().then(setThreads) }, [])
  return (
    <div className="grid gap-4 md:grid-cols-[280px_1fr]">
      <div>
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-semibold">Почта</h1>
          <button className="text-sm text-[var(--color-accent)]" onClick={() => void api.mailSync().then(() => api.mailThreads().then(setThreads))}>Синхронизировать</button>
        </div>
        <ul className="mt-4 space-y-2">
          {threads.map((thread) => (
            <li key={thread.id}>
              <button className="w-full rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)] p-3 text-left" onClick={() => { setActive(thread.id); void api.mailThread(thread.id).then(setDetail) }}>
                <p className="text-sm font-medium">{thread.subject || 'Без темы'}</p>
                {thread.unread_count > 0 && <p className="text-xs text-[var(--color-warn)]">Непрочитанные: {thread.unread_count}</p>}
              </button>
            </li>
          ))}
        </ul>
      </div>
      <div className="rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)] p-4">
        {detail ? detail.messages.map((item) => <p key={item.id} className="mb-3 text-sm"><b>{item.from_addr}</b><br />{item.body_text}</p>) : <p className="text-sm text-[var(--color-muted)]">{active ? 'Загрузка…' : 'Выберите цепочку. Переписка info@ открывается здесь, без Яндекс.Почты.'}</p>}
      </div>
    </div>
  )
}

function FinancePage() {
  const [pnl, setPnl] = useState<Awaited<ReturnType<typeof api.pnl>>>([])
  const [cash, setCash] = useState<Awaited<ReturnType<typeof api.cashflow>>>([])
  const [invoices, setInvoices] = useState<Awaited<ReturnType<typeof api.invoices>>>([])
  useEffect(() => {
    void Promise.all([api.pnl(), api.cashflow(), api.invoices()]).then(([a, b, c]) => { setPnl(a); setCash(b); setInvoices(c) })
  }, [])
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Финансы</h1>
      <FinanceExtras />
      <section>
        <h2 className="font-medium">P&L по сделкам</h2>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-[var(--color-muted)]"><tr><th>Сделка</th><th>Выручка</th><th>Закупка</th><th>Каркас</th><th>Профит экрана</th><th>Чистая</th></tr></thead>
            <tbody>
              {pnl.map((row) => (
                <tr key={row.deal_id} className="border-t border-[var(--color-line)]">
                  <td className="py-2">{row.title}</td>
                  <td className="tabular">{money(row.revenue_without_vat)}</td>
                  <td className="tabular">{money(row.purchase)}</td>
                  <td className="tabular">{money(row.frame)}</td>
                  <td className="tabular">{money(row.screen_profit)}</td>
                  <td className="tabular">{money(row.net_profit)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section>
        <h2 className="font-medium">ДДС</h2>
        <ul className="mt-2 text-sm">{cash.map((row) => <li key={row.id}>{row.occurred_on} · {row.direction === 'in' ? 'поступление' : 'расход'} · {money(row.amount)} · {row.purpose}</li>)}</ul>
      </section>
      <section>
        <h2 className="font-medium">Счета</h2>
        <ul className="mt-2 text-sm">{invoices.map((row) => <li key={row.id}>{row.number} · {row.kind} · {money(row.amount)} · {row.status}</li>)}</ul>
      </section>
    </div>
  )
}

function SettingsPage() {
  const [items, setItems] = useState<Awaited<ReturnType<typeof api.integrations>>>([])
  const [audit, setAudit] = useState<Awaited<ReturnType<typeof api.audit>>>([])
  const [backup, setBackup] = useState('')
  const [entities, setEntities] = useState<Awaited<ReturnType<typeof api.legalEntities>>>([])
  const [ipAccount, setIpAccount] = useState('')
  const [ipCorr, setIpCorr] = useState('')
  useEffect(() => {
    void api.integrations().then(setItems)
    void api.audit().then(setAudit)
    void api.backups().then((row) => setBackup(row.detail))
    void api.legalEntities().then((rows) => {
      setEntities(rows)
      const ip = rows.find((row) => row.code === 'ip_vecher')
      setIpAccount(ip?.bank_account || '')
      setIpCorr(ip?.bank_corr_account || '')
    })
  }, [])
  return (
    <div>
      <h1 className="text-2xl font-semibold">Настройки → Интеграции</h1>
      <p className="mt-1 text-sm text-[var(--color-muted)]">Включайте сервисы поэтапно. Локальный диск активен, Яндекс Диск выключен по умолчанию.</p>
      <div className="mt-4 space-y-3">
        {items.map((item) => (
          <article key={item.key} className="flex items-center justify-between rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)] p-4">
            <div>
              <p className="font-medium">{item.title}</p>
              <p className="text-sm text-[var(--color-muted)]">{item.hint}</p>
              <p className="text-xs text-[var(--color-muted)]">{item.configured ? 'Ключ задан' : 'Ключ не задан'}</p>
            </div>
            <button onClick={() => void api.toggleIntegration(item.key, !item.enabled).then(() => api.integrations().then(setItems))} className={`rounded-lg px-3 py-2 text-sm ${item.enabled ? 'bg-[var(--color-accent)] text-white' : 'border border-[var(--color-line)]'}`}>
              {item.enabled ? 'Включено' : 'Выключено'}
            </button>
          </article>
        ))}
      </div>
      <section className="mt-6 rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)] p-4">
        <h2 className="font-medium">Юрлица</h2>
        <ul className="mt-2 text-sm">{entities.map((row) => <li key={row.code}>{row.title} · ИНН {row.inn} · {row.vat_mode === 'vat22' ? 'НДС 22%' : 'без НДС'}</li>)}</ul>
        <form className="mt-3 grid gap-2 sm:grid-cols-2" onSubmit={(event) => { event.preventDefault(); void api.patchLegal('ip_vecher', { bank_account: ipAccount, bank_corr_account: ipCorr }).then(() => api.legalEntities().then(setEntities)) }}>
          <input value={ipAccount} onChange={(e) => setIpAccount(e.target.value)} placeholder="р/с ИП" className="rounded-lg border border-[var(--color-line)] bg-transparent px-3 py-2 text-sm" />
          <input value={ipCorr} onChange={(e) => setIpCorr(e.target.value)} placeholder="к/с ИП" className="rounded-lg border border-[var(--color-line)] bg-transparent px-3 py-2 text-sm" />
          <button className="text-sm text-[var(--color-accent)]">Сохранить реквизиты ИП</button>
        </form>
      </section>
      <section className="mt-6">
        <h2 className="font-medium">Бэкапы PostgreSQL</h2>
        <p className="mt-1 text-sm text-[var(--color-muted)]">{backup || 'Проверка…'}</p>
      </section>
      <section className="mt-6">
        <h2 className="font-medium">История изменений</h2>
        <ul className="mt-2 text-sm">{audit.map((row) => <li key={row.id}>{row.created_at} · {row.actor_name} · {row.action} · {row.detail}</li>)}</ul>
      </section>
    </div>
  )
}

function CommandPalette({ onClose }: { onClose: () => void }) {
  const [q, setQ] = useState('')
  const [result, setResult] = useState<SearchAll | null>(null)
  const navigate = useNavigate()
  useEffect(() => {
    if (q.trim().length < 2) return
    const handle = setTimeout(() => { void api.searchAll(q).then(setResult) }, 200)
    return () => clearTimeout(handle)
  }, [q])
  return (
    <div className="fixed inset-0 z-20 bg-black/30 p-4" onClick={onClose}>
      <div className="mx-auto mt-24 max-w-xl rounded-2xl bg-[var(--color-panel)] p-4" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-2 border-b border-[var(--color-line)] pb-2"><Search size={16} /><input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Сделки, клиенты, сообщения" className="w-full bg-transparent outline-none" /></div>
        <div className="mt-3 max-h-80 overflow-y-auto text-sm">
          {result?.leads.map((deal) => <button key={deal.id} className="block w-full py-1 text-left" onClick={() => { navigate(`/leads/${deal.id}`); onClose() }}>Лид · {deal.title}</button>)}
          {result?.deals.map((deal) => <button key={deal.id} className="block w-full py-1 text-left" onClick={() => { navigate(`/deals/${deal.id}`); onClose() }}>{deal.title}</button>)}
          {result?.documents.map((item) => <button key={item.id} className="block w-full py-1 text-left" onClick={() => { navigate('/documents'); onClose() }}>{item.title}</button>)}
          {result?.suppliers.map((item) => <p key={item.id} className="py-1">Поставщик · {item.name}</p>)}
          {result?.batches.map((item) => <p key={item.id} className="py-1">Партия {item.batch} · {item.name}</p>)}
          {result?.assets.map((item) => <button key={item.id} className="block w-full py-1 text-left" onClick={() => { navigate('/service'); onClose() }}>{item.client_name}</button>)}
        </div>
      </div>
    </div>
  )
}
