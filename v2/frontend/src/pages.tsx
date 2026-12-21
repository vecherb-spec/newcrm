import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  api,
  money,
  type Archive,
  type AssistantFeed,
  type Dashboard,
  type Deal,
  type DealPnl,
  type DocRow,
  type InstallCard,
  type InstallRow,
  type Notice,
  type ServiceRow,
  type StockRow,
  type SupplierRow,
  type Taxes,
} from './api'

const field = 'mt-1 w-full rounded-lg border border-[var(--color-line)] bg-transparent px-3 py-2 text-sm'
const card = 'rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)] p-4'

export function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null)
  const [opening, setOpening] = useState('')
  const navigate = useNavigate()
  async function load() { setData(await api.dashboard()) }
  useEffect(() => { void load() }, [])
  if (!data) return <p className="text-sm text-[var(--color-muted)]">Загрузка дашборда…</p>
  const maxFunnel = Math.max(1, ...data.funnel.map((row) => row.amount || row.count))
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Командный центр</h1>
        <p className="text-sm text-[var(--color-muted)]">Курс, счета, воронка и быстрые действия</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <section className={card}>
          <p className="text-xs uppercase tracking-wide text-[var(--color-muted)]">Курс USD ЦБ</p>
          <p className="tabular mt-2 text-3xl font-semibold">{data.usd.value.toFixed(4)}</p>
          <p className="text-sm text-[var(--color-muted)]">{data.usd.date} · {data.usd.delta == null ? 'нет дельты' : `${data.usd.delta > 0 ? '+' : ''}${data.usd.delta}`}</p>
          <button className="mt-2 text-sm text-[var(--color-accent)]" onClick={() => void api.refreshRate().then(load)}>Обновить курс</button>
        </section>
        <Link to="/finance" className={card}><p className="text-xs uppercase text-[var(--color-muted)]">Баланс счетов</p><p className="tabular mt-2 text-3xl font-semibold">{money(data.balance)}</p></Link>
        <Link to="/finance" className={card}><p className="text-xs uppercase text-[var(--color-muted)]">Выручка месяца, оплачено</p><p className="tabular mt-2 text-3xl font-semibold">{money(data.revenue_month_paid)}</p><p className="text-sm">в сделках {money(data.revenue_month_deals)}</p></Link>
        <Link to="/finance" className={card}><p className="text-xs uppercase text-[var(--color-muted)]">Чистая прибыль</p><p className="tabular mt-2 text-3xl font-semibold">{money(data.net_profit)}</p></Link>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <section className={card}><p className="text-sm text-[var(--color-muted)]">Дебиторка</p><p className="tabular text-2xl font-semibold">{money(data.receivable)}</p></section>
        <section className={card}><p className="text-sm text-[var(--color-muted)]">НДС к уплате</p><p className="tabular text-2xl font-semibold">{money(data.vat_payable)}</p><p className="text-xs">к вычету {money(data.input_vat)}</p></section>
        <Link to="/leads" className={card}><p className="text-sm text-[var(--color-muted)]">Новые лиды</p><p className="tabular text-2xl font-semibold">{data.leads}</p><p className="text-xs">конверсия {data.lead_conversion}%</p></Link>
        <Link to="/deals" className={card}><p className="text-sm text-[var(--color-muted)]">Дожимы просрочены</p><p className="tabular text-2xl font-semibold">{data.overdue_followups}</p></Link>
      </div>
      <section className={card}>
        <h2 className="font-medium">Счета и баланс</h2>
        <div className="mt-3 space-y-3">
          {data.accounts.map((account) => (
            <div key={account.id} className="flex flex-wrap items-end justify-between gap-2 border-t border-[var(--color-line)] pt-2">
              <div>
                <p className="font-medium">{account.name}</p>
                <p className="text-xs text-[var(--color-muted)]">{account.bank_name} · {account.account_number || 'р/с не задан'}</p>
              </div>
              <p className="tabular text-xl font-semibold">{money(account.balance)}</p>
              <form className="flex gap-2" onSubmit={(event) => { event.preventDefault(); void api.patchAccount(account.id, Number(opening)).then(load) }}>
                <input value={opening} onChange={(e) => setOpening(e.target.value)} placeholder={`старт ${account.opening_balance}`} className="w-32 rounded border border-[var(--color-line)] bg-transparent px-2 py-1 text-sm" />
                <button className="text-sm">Сохранить остаток</button>
              </form>
            </div>
          ))}
        </div>
      </section>
      <section className={card}>
        <h2 className="font-medium">Воронка продаж</h2>
        <div className="mt-3 space-y-2">
          {data.funnel.map((row) => (
            <div key={row.code}>
              <div className="flex justify-between text-sm"><span>{row.name}</span><span className="tabular">{row.count} · {money(row.amount)}</span></div>
              <div className="mt-1 h-2 rounded bg-[var(--color-line)]"><div className="h-2 rounded bg-[var(--color-accent)]" style={{ width: `${Math.max(6, ((row.amount || row.count) / maxFunnel) * 100)}%` }} /></div>
            </div>
          ))}
        </div>
      </section>
      <div className="grid gap-2 sm:grid-cols-4">
        <button className="rounded-lg bg-[var(--color-accent)] px-3 py-3 text-sm text-white" onClick={() => navigate('/leads')}>Новый лид</button>
        <button className="rounded-lg border border-[var(--color-line)] px-3 py-3 text-sm" onClick={() => navigate('/calculator')}>Калькулятор КП</button>
        <button className="rounded-lg border border-[var(--color-line)] px-3 py-3 text-sm" onClick={() => navigate('/documents')}>Выставить счёт</button>
        <button className="rounded-lg border border-[var(--color-line)] px-3 py-3 text-sm" onClick={() => navigate('/installations')}>Создать монтаж</button>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Link to="/deals" className={card}><p className="text-sm text-[var(--color-muted)]">Сделки в работе</p><p className="tabular text-2xl font-semibold">{data.deals}</p></Link>
        <Link to="/installations" className={card}><p className="text-sm text-[var(--color-muted)]">Активные монтажи</p><p className="tabular text-2xl font-semibold">{data.installations}</p></Link>
        <Link to="/service" className={card}><p className="text-sm text-[var(--color-muted)]">Гарантийные экраны</p><p className="tabular text-2xl font-semibold">{data.warranty}</p></Link>
      </div>
    </div>
  )
}

export function LeadsPage() {
  const [rows, setRows] = useState<Deal[]>([])
  const [title, setTitle] = useState('')
  const [phone, setPhone] = useState('')
  const navigate = useNavigate()
  async function load() { setRows(await api.leads()) }
  useEffect(() => { void load() }, [])
  async function submit(event: FormEvent) {
    event.preventDefault()
    const lead = await api.createLead({ title, contact_name: title, contact_phone: phone })
    navigate(`/leads/${lead.id}`)
  }
  return (
    <div>
      <h1 className="text-2xl font-semibold">Лиды</h1>
      <p className="text-sm text-[var(--color-muted)]">Входящие заявки Marquiz и ручные лиды. Карточка полная: экран, КП и переписка.</p>
      <form onSubmit={(event) => void submit(event)} className="mt-4 flex flex-col gap-2 sm:flex-row">
        <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Название" className={field} />
        <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Телефон" className={field} />
        <button className="rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white">Создать лид</button>
      </form>
      <div className="mt-4 grid gap-3 md:grid-cols-2">
        {rows.map((lead) => (
          <Link key={lead.id} to={`/leads/${lead.id}`} className={card}>
            <p className="font-medium">{lead.title}</p>
            <p className="mt-1 text-sm text-[var(--color-muted)]">{lead.env === 'outdoor' ? 'Улица' : 'Интерьер'} · {lead.width_mm || '—'}×{lead.height_mm || '—'} мм</p>
            <p className="text-sm">{lead.contact?.phone || 'нет телефона'}</p>
          </Link>
        ))}
      </div>
    </div>
  )
}

export function DocumentsPage({ dealId }: { dealId?: string }) {
  const [rows, setRows] = useState<DocRow[]>([])
  const [deals, setDeals] = useState<Deal[]>([])
  const [types, setTypes] = useState<{ code: string; title: string }[]>([])
  const [deal, setDeal] = useState(dealId || '')
  const [docType, setDocType] = useState('invoice')
  const [invoiceKind, setInvoiceKind] = useState('prepay_80')
  const [legal, setLegal] = useState('medialive')
  async function load() {
    const [docs, dealRows, leadRows, typeRows] = await Promise.all([api.documents(dealId), api.deals(), api.leads(), api.documentTypes()])
    setRows(docs)
    setDeals([...dealRows, ...leadRows])
    setTypes(typeRows)
    if (!deal && (dealRows[0] || leadRows[0])) setDeal((dealRows[0] || leadRows[0]).id)
  }
  useEffect(() => { void load() }, [dealId])
  return (
    <div className="space-y-4">
      {!dealId && <h1 className="text-2xl font-semibold">Документы</h1>}
      <form className={`${card} grid gap-2 md:grid-cols-4`} onSubmit={(event) => {
        event.preventDefault()
        void api.createDocument({ deal_id: dealId || deal, doc_type: docType, invoice_kind: invoiceKind, legal_code: legal }).then(load)
      }}>
        {!dealId && (
          <select value={deal} onChange={(e) => setDeal(e.target.value)} className={field}>
            {deals.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
          </select>
        )}
        <select value={docType} onChange={(e) => setDocType(e.target.value)} className={field}>
          {types.map((item) => <option key={item.code} value={item.code}>{item.title}</option>)}
        </select>
        <select value={invoiceKind} onChange={(e) => setInvoiceKind(e.target.value)} className={field}>
          <option value="prepay_80">Счёт 80%</option>
          <option value="rest_20">Счёт 20%</option>
          <option value="full_100">Счёт 100%</option>
        </select>
        <select value={legal} onChange={(e) => setLegal(e.target.value)} className={field}>
          <option value="medialive">ООО «МЕДИАЛАЙВ», НДС 22%</option>
          <option value="ip_vecher">ИП Вечер Алёна Юрьевна, без НДС</option>
        </select>
        <button className="rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white">Создать документ</button>
      </form>
      <div className="space-y-2">
        {rows.map((row) => (
          <article key={row.id} className={`${card} flex flex-wrap items-center justify-between gap-2`}>
            <div>
              <p className="font-medium">{row.title}</p>
              <p className="text-xs text-[var(--color-muted)]">{row.type_title} · {row.edo_status}</p>
            </div>
            <div className="flex flex-wrap gap-2 text-sm">
              {row.pdf_file_id && <a className="text-[var(--color-accent)]" href={`/api/files/${row.pdf_file_id}`}>PDF</a>}
              {row.docx_file_id && <a className="text-[var(--color-accent)]" href={`/api/files/${row.docx_file_id}`}>DOCX</a>}
              <button onClick={() => void api.sendDocument(row.id, 'email').then(load)}>Почта</button>
              <button onClick={() => void api.sendDocument(row.id, 'edo').then(load)}>ЭДО</button>
            </div>
          </article>
        ))}
      </div>
    </div>
  )
}

export function WarehousePage() {
  const [suppliers, setSuppliers] = useState<SupplierRow[]>([])
  const [stock, setStock] = useState<StockRow[]>([])
  const [deals, setDeals] = useState<Deal[]>([])
  const [name, setName] = useState('p10.ru')
  const [inn, setInn] = useState('')
  const [kpp, setKpp] = useState('')
  const [phone, setPhone] = useState('')
  const [supplierId, setSupplierId] = useState('')
  const [item, setItem] = useState('Модуль P2.5')
  const [category, setCategory] = useState('module')
  const [qty, setQty] = useState('10')
  const [batch, setBatch] = useState('')
  const [dealId, setDealId] = useState('')
  const [shipDealId, setShipDealId] = useState('')
  const [shipQty, setShipQty] = useState('1')
  const [shipError, setShipError] = useState('')
  async function load() {
    const [a, b, c] = await Promise.all([api.suppliers(), api.warehouse(), api.deals()])
    setSuppliers(a)
    setStock(b)
    setDeals(c)
    if (!supplierId && a[0]) setSupplierId(a[0].id)
  }
  useEffect(() => { void load() }, [])
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Склад и поставщики</h1>
      <form className={`${card} grid gap-2 md:grid-cols-4`} onSubmit={(event) => { event.preventDefault(); void api.createSupplier({ name, inn, kpp, phone }).then(load) }}>
        <input value={name} onChange={(e) => setName(e.target.value)} className={field} placeholder="Поставщик" />
        <input value={inn} onChange={(e) => setInn(e.target.value)} className={field} placeholder="ИНН" />
        <input value={kpp} onChange={(e) => setKpp(e.target.value)} className={field} placeholder="КПП" />
        <input value={phone} onChange={(e) => setPhone(e.target.value)} className={field} placeholder="Телефон" />
        <button className="rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white">Добавить поставщика</button>
      </form>
      <ul className="text-sm">{suppliers.map((row) => <li key={row.id}>{row.name} · ИНН {row.inn || '—'} · КПП {row.kpp || '—'} · {row.phone || 'нет телефона'} · оплаты {money(row.paid_out)}</li>)}</ul>
      <form className={`${card} grid gap-2 md:grid-cols-3`} onSubmit={(event) => {
        event.preventDefault()
        if (!supplierId) return
        void api.receiveStock({ supplier_id: supplierId, name: item, qty: Number(qty), batch, category, deal_id: dealId || undefined }).then(load)
      }}>
        <label className="text-sm">Поставщик
          <select value={supplierId} onChange={(e) => setSupplierId(e.target.value)} className={field}>{suppliers.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}</select>
        </label>
        <label className="text-sm">Позиция
          <input value={item} onChange={(e) => setItem(e.target.value)} className={field} />
        </label>
        <label className="text-sm">Категория
          <select value={category} onChange={(e) => setCategory(e.target.value)} className={field}>
            <option value="module">Модуль</option>
            <option value="psu">Блок питания</option>
            <option value="card">Приёмная карта</option>
            <option value="controller">Контроллер</option>
            <option value="cabinet">Кабинет</option>
          </select>
        </label>
        <label className="text-sm">Количество
          <input value={qty} onChange={(e) => setQty(e.target.value)} className={field} />
        </label>
        <label className="text-sm">Партия
          <input value={batch} onChange={(e) => setBatch(e.target.value)} className={field} placeholder="Партия" />
        </label>
        <label className="text-sm">Сделка
          <select value={dealId} onChange={(e) => setDealId(e.target.value)} className={field}>
            <option value="">Общий склад</option>
            {deals.map((deal) => <option key={deal.id} value={deal.id}>{deal.title}</option>)}
          </select>
        </label>
        <button className="rounded-lg border border-[var(--color-line)] px-3 py-2 text-sm">Приход</button>
      </form>
      <div className={`${card} grid gap-2 sm:grid-cols-2`}>
        <label className="text-sm">Сделка для списания
          <select value={shipDealId} onChange={(e) => setShipDealId(e.target.value)} className={field}>
            <option value="">Выберите сделку</option>
            {deals.map((deal) => <option key={deal.id} value={deal.id}>{deal.title}</option>)}
          </select>
        </label>
        {shipError && <p className="text-sm text-red-600">{shipError}</p>}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead className="text-[var(--color-muted)]"><tr><th>Позиция</th><th>Категория</th><th>Партия</th><th>Остаток</th><th>ЗИП</th><th>Сделка</th><th></th></tr></thead>
          <tbody>{stock.map((row) => (
            <tr key={row.id} className="border-t border-[var(--color-line)]">
              <td className="py-2">{row.name}</td><td>{row.category}</td><td>{row.batch || '—'}</td><td className="tabular">{row.qty_on_hand}</td><td className="tabular">{row.qty_reserved || 0}</td><td>{row.deal_id ? 'привязана' : 'склад'}</td>
              <td>
                <form className="flex flex-wrap gap-1" onSubmit={(event) => {
                  event.preventDefault()
                  if (!shipDealId) {
                    setShipError('Выберите сделку для списания')
                    return
                  }
                  setShipError('')
                  void api.shipStock({ item_id: row.id, qty: Number(shipQty), deal_id: shipDealId }).then(load).catch((err: Error) => setShipError(err.message))
                }}>
                  <input value={shipQty} onChange={(e) => setShipQty(e.target.value)} className="w-16 rounded border border-[var(--color-line)] bg-transparent px-2 py-1" />
                  <button className="rounded border border-[var(--color-line)] px-2 py-1 text-xs">Списать</button>
                </form>
              </td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </div>
  )
}

const INSTALL_LABEL: Record<string, string> = {
  created: 'Запланирован',
  planned: 'Запланирован',
  waiting_date: 'Ждёт дату',
  in_progress: 'В работе',
  completed: 'Завершён',
  incomplete: 'Не завершён',
  overdue: 'Просрочен',
  delayed: 'Просрочен',
}
const DELIVERY_LABEL: Record<string, string> = { waiting: 'Ожидает', shipped: 'Отгружен', in_transit: 'В пути', arrived: 'Прибыл' }

export function InstallationsPage() {
  const [rows, setRows] = useState<InstallRow[]>([])
  const [deals, setDeals] = useState<Deal[]>([])
  const [dealId, setDealId] = useState('')
  const [title, setTitle] = useState('Монтаж')
  const [address, setAddress] = useState('')
  const [when, setWhen] = useState('')
  const navigate = useNavigate()
  useEffect(() => { void Promise.all([api.installations(), api.deals()]).then(([a, b]) => { setRows(a); setDeals(b); if (b[0]) setDealId(b[0].id) }) }, [])
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Монтажи</h1>
      <form className={`${card} grid gap-2 md:grid-cols-2`} onSubmit={(event) => {
        event.preventDefault()
        void api.createInstallation({ deal_id: dealId, title, address, scheduled_on: when || undefined }).then((row) => navigate(`/installations/${row.id}`))
      }}>
        <select value={dealId} onChange={(e) => setDealId(e.target.value)} className={field}>{deals.map((deal) => <option key={deal.id} value={deal.id}>{deal.title}</option>)}</select>
        <input value={title} onChange={(e) => setTitle(e.target.value)} className={field} />
        <input value={address} onChange={(e) => setAddress(e.target.value)} className={field} placeholder="Адрес объекта" />
        <input type="date" value={when} onChange={(e) => setWhen(e.target.value)} className={field} />
        <button className="rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white">Создать монтаж</button>
      </form>
      <div className="grid gap-3 md:grid-cols-2">
        {rows.map((row) => (
          <Link key={row.id} to={`/installations/${row.id}`} className={card}>
            <p className="font-medium">{row.title}</p>
            <p className="text-sm text-[var(--color-muted)]">{INSTALL_LABEL[row.status] || row.status} · {DELIVERY_LABEL[row.delivery_status] || row.delivery_status}</p>
            <p className="text-sm">{row.address || 'адрес не указан'} · {row.scheduled_on || 'дата не назначена'}</p>
          </Link>
        ))}
      </div>
    </div>
  )
}

export function InstallationPage() {
  const { id = '' } = useParams()
  const [cardData, setCardData] = useState<InstallCard | null>(null)
  const [crew, setCrew] = useState('')
  const [role, setRole] = useState('монтажник')
  const [phone, setPhone] = useState('')
  const [expense, setExpense] = useState('')
  const [expenseTitle, setExpenseTitle] = useState('Расход монтажа')
  const [comment, setComment] = useState('')
  async function load() { setCardData(await api.installation(id)) }
  useEffect(() => { void load() }, [id])
  if (!cardData) return <p>Загрузка монтажа…</p>
  return (
    <div className="space-y-4">
      <Link to="/installations" className="text-sm text-[var(--color-muted)]">← Монтажи</Link>
      <h1 className="text-2xl font-semibold">{cardData.title}</h1>
      <p className="text-sm">{cardData.address || 'Адрес не указан'} · {cardData.scheduled_on || 'дата не назначена'} · <Link to={`/deals/${cardData.deal_id}`}>сделка</Link></p>
      <p className="text-sm">Статус: {INSTALL_LABEL[cardData.status] || cardData.status} · доставка: {DELIVERY_LABEL[cardData.delivery_status] || cardData.delivery_status}</p>
      <div className="flex flex-wrap gap-2">
        {['created', 'waiting_date', 'in_progress', 'completed', 'delayed'].map((status) => (
          <button key={status} className={`rounded-lg px-3 py-1 text-sm ${cardData.status === status || (status === 'created' && cardData.status === 'planned') ? 'bg-[var(--color-accent)] text-white' : 'border border-[var(--color-line)]'}`} onClick={() => void api.setInstallStatus(id, status).then(load)}>{INSTALL_LABEL[status]}</button>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        {['waiting', 'shipped', 'in_transit', 'arrived'].map((status) => (
          <button key={status} className={`rounded-lg px-3 py-1 text-sm ${cardData.delivery_status === status ? 'bg-[var(--color-accent)] text-white' : 'border border-[var(--color-line)]'}`} onClick={() => void api.setDelivery(id, { status, comment }).then(load)}>{DELIVERY_LABEL[status]}</button>
        ))}
      </div>
      <ul className="text-sm text-[var(--color-muted)]">{cardData.delivery.map((item, index) => <li key={`${item.status}-${index}`}>{DELIVERY_LABEL[item.status] || item.status}{item.comment ? ` · ${item.comment}` : ''}</li>)}</ul>
      <input value={comment} onChange={(e) => setComment(e.target.value)} className={field} placeholder="Комментарий к доставке" />
      <section className={card}>
        <h2 className="font-medium">Бригада</h2>
        <ul className="mt-2 text-sm">{cardData.crew.map((item) => <li key={item.id}>{item.name} · {item.role} · {item.phone}</li>)}</ul>
        <form className="mt-2 grid gap-2 sm:grid-cols-4" onSubmit={(event) => { event.preventDefault(); void api.addCrew(id, { name: crew, role, phone }).then(() => { setCrew(''); setPhone(''); return load() }) }}>
          <input value={crew} onChange={(e) => setCrew(e.target.value)} className={field} placeholder="Кто едет" />
          <input value={role} onChange={(e) => setRole(e.target.value)} className={field} placeholder="Роль" />
          <input value={phone} onChange={(e) => setPhone(e.target.value)} className={field} placeholder="Телефон" />
          <button className="rounded-lg border border-[var(--color-line)] px-3 py-2 text-sm">Добавить</button>
        </form>
      </section>
      <section className={card}>
        <h2 className="font-medium">Расходы монтажа</h2>
        <ul className="mt-2 text-sm">{(cardData.expenses || []).map((row) => <li key={row.id}>{row.title} · {money(row.amount)} · {row.place || ''}</li>)}</ul>
        <form className="mt-2 grid gap-2 sm:grid-cols-3" onSubmit={(event) => { event.preventDefault(); void api.addInstallExpense(id, { title: expenseTitle, amount: Number(expense), category: 'installation' }).then(() => { setExpense(''); return load() }) }}>
          <input value={expenseTitle} onChange={(e) => setExpenseTitle(e.target.value)} className={field} />
          <input value={expense} onChange={(e) => setExpense(e.target.value)} className={field} placeholder="Сумма" />
          <button className="rounded-lg border border-[var(--color-line)] px-3 py-2 text-sm">Записать в P&L</button>
        </form>
      </section>
      <section className={card}>
        <h2 className="font-medium">Фото, конфиги, прошивки</h2>
        <ul className="mt-2 text-sm">{(cardData.files || []).map((file) => <li key={file.id}><a href={`/api/files/${file.id}`}>{file.filename}</a> · {file.folder}</li>)}</ul>
        <input className="mt-2 text-sm" type="file" onChange={(event) => {
          const file = event.target.files?.[0]
          if (!file) return
          const photo = file.type.startsWith('image/')
          void api.uploadDealFile(cardData.deal_id, file, photo ? 'photos' : 'configs', photo ? 'photo' : 'config').then(load)
        }} />
      </section>
      <p className="text-sm text-[var(--color-muted)]">Каркас: {cardData.frame_note || 'по расчёту КП'}. После статуса «Завершён» файлы уходят в автоархив, экран появляется в сервисе.</p>
    </div>
  )
}

export function ServicePage() {
  const [rows, setRows] = useState<ServiceRow[]>([])
  const [ticket, setTicket] = useState('')
  const [tickets, setTickets] = useState<Record<string, { id: string; title: string; status: string }[]>>({})
  async function load() {
    const assets = await api.service()
    setRows(assets)
    const next: Record<string, { id: string; title: string; status: string }[]> = {}
    for (const asset of assets) next[asset.id] = await api.tickets(asset.id)
    setTickets(next)
  }
  useEffect(() => { void load() }, [])
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Сервис и гарантия</h1>
      {rows.length === 0 && <p className="text-sm text-[var(--color-muted)]">Экраны появятся после завершения монтажа.</p>}
      {rows.map((row) => (
        <article key={row.id} className={card}>
          <p className="font-medium">{row.client_name}</p>
          <p className="text-sm text-[var(--color-muted)]">{row.site || 'объект'} · {row.screen_model || 'экран'} · {row.width_mm || '—'}×{row.height_mm || '—'} · ввод {row.commissioned_on || '—'} · гарантия до {row.warranty_until || '—'}</p>
          <p className="tabular mt-2 text-sm">Партия {row.batch || '—'} · на экране {row.modules_installed} · запас {row.batch_stock} · норма ЗИП {row.spare_required}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Link className="text-sm text-[var(--color-accent)]" to={`/deals/${row.deal_id}`}>Автоархив в сделке</Link>
            <input value={ticket} onChange={(e) => setTicket(e.target.value)} placeholder="Обращение" className="rounded border border-[var(--color-line)] bg-transparent px-2 py-1 text-sm" />
            <button className="text-sm" onClick={() => void api.addTicket(row.id, { title: ticket || 'Гарантийный выезд' }).then(() => { setTicket(''); return load() })}>Записать</button>
          </div>
          <ul className="mt-2 text-sm">
            {(tickets[row.id] || []).map((item) => (
              <li key={item.id} className="flex flex-wrap items-center gap-2 py-1">
                <span>{item.title} · {item.status}</span>
                <button className="text-xs" onClick={() => void api.ticketStatus(item.id, { status: 'visit' }).then(load)}>Выезд</button>
                <button className="text-xs" onClick={() => void api.ticketStatus(item.id, { status: 'closed', spare_qty: 1 }).then(load)}>Списать 1 модуль ЗИП</button>
              </li>
            ))}
          </ul>
        </article>
      ))}
    </div>
  )
}

export function DealOps({ dealId }: { dealId: string }) {
  const [pnl, setPnl] = useState<DealPnl | null>(null)
  const [archive, setArchive] = useState<Archive | null>(null)
  const [text, setText] = useState('')
  useEffect(() => {
    void api.dealPnl(dealId).then(setPnl)
    void api.archive(dealId).then(setArchive)
  }, [dealId])
  return (
    <div className="space-y-3">
      <DocumentsPage dealId={dealId} />
      {pnl && (
        <section className={card}>
          <h2 className="font-medium">Расходы по сделке</h2>
          <p className="tabular mt-2 text-sm">Выручка {money(pnl.revenue_without_vat)} · закупка {money(pnl.purchase)} · каркас {money(pnl.frame)} · монтаж {money(pnl.installation)} · профит экрана {money(pnl.screen_profit)} · итог {money(pnl.net_profit)}</p>
          <ul className="mt-2 text-sm">{pnl.expenses.map((row) => <li key={row.id}>{row.category}: {row.title} · {money(row.amount)}</li>)}</ul>
        </section>
      )}
      {archive && (
        <section className={card}>
          <h2 className="font-medium">Папка проекта</h2>
          {Object.entries(archive.folders).map(([folder, files]) => (
            <div key={folder} className="mt-2">
              <p className="text-xs uppercase text-[var(--color-muted)]">{folder}</p>
              <ul className="text-sm">{files.map((file) => <li key={file.id}><a href={`/api/files/${file.id}`}>{file.filename}</a></li>)}</ul>
            </div>
          ))}
        </section>
      )}
      <form className={card} onSubmit={(event) => { event.preventDefault(); void api.parseRequisites(dealId, text) }}>
        <h2 className="font-medium">Разбор реквизитов</h2>
        <textarea value={text} onChange={(e) => setText(e.target.value)} className={`${field} h-24`} placeholder="Вставьте карточку компании: ИНН, КПП, ОГРН, р/с, БИК" />
        <button className="mt-2 text-sm text-[var(--color-accent)]">Разобрать в поля компании</button>
      </form>
    </div>
  )
}

export function FinanceExtras() {
  const [taxes, setTaxes] = useState<Taxes | null>(null)
  useEffect(() => { void api.taxes().then(setTaxes) }, [])
  if (!taxes) return null
  return (
    <section className={card}>
      <h2 className="font-medium">Налоги, предварительно</h2>
      <p className="mt-1 text-sm text-[var(--color-muted)]">{taxes.note}</p>
      <p className="tabular mt-2 text-sm">Исходящий НДС {money(taxes.outgoing_vat)} · входящий {money(taxes.input_vat)} · к уплате {money(taxes.vat_payable)} · налог на прибыль {money(taxes.profit_tax)}</p>
    </section>
  )
}

export function NoticeBell() {
  const [open, setOpen] = useState(false)
  const [rows, setRows] = useState<Notice[]>([])
  useEffect(() => { void api.notifications().then(setRows) }, [open])
  const unread = rows.filter((row) => !row.is_read).length
  return (
    <div className="relative">
      <button onClick={() => setOpen((value) => !value)} className="inline-flex h-8 items-center whitespace-nowrap rounded-lg border border-[var(--color-line)] px-2 text-xs">● {unread}</button>
      {open && (
        <div className="fixed bottom-16 left-4 z-30 w-72 rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)] p-3 shadow-sm">
          {rows.length === 0 && <p className="text-sm text-[var(--color-muted)]">Уведомлений нет</p>}
          {rows.map((row) => (
            <button key={row.id} className="block w-full py-1 text-left text-sm" onClick={() => void api.readNotice(row.id).then(() => api.notifications().then(setRows))}>
              <span className="font-medium">{row.title}</span>
              {row.body && <span className="mt-0.5 block text-xs text-[var(--color-muted)]">{row.body}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export function AssistantPanel() {
  const [open, setOpen] = useState(false)
  const [feed, setFeed] = useState<AssistantFeed | null>(null)
  const [body, setBody] = useState('')
  const endRef = useRef<HTMLDivElement | null>(null)
  async function load() { setFeed(await api.assistant()) }
  useEffect(() => { if (open) void load() }, [open])
  useEffect(() => {
    if (!open) return
    const source = new EventSource('/api/events')
    source.onmessage = () => { void load() }
    return () => source.close()
  }, [open])
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [feed])
  return (
    <div className="relative">
      <button onClick={() => setOpen((value) => !value)} className="inline-flex h-8 items-center whitespace-nowrap rounded-lg border border-[var(--color-line)] px-2 text-xs">Малыш</button>
      {open && (
        <div className="fixed bottom-4 right-4 z-30 w-[min(100%-2rem,22rem)] rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)] p-3 shadow-lg">
          <div className="flex items-center justify-between">
            <p className="text-sm font-medium">Пульт ассистента</p>
            <div className="flex gap-2">
              <button className="text-xs text-[var(--color-muted)]" onClick={() => void api.clearAssistant().then(load)}>Очистить</button>
              <button className="text-xs text-[var(--color-muted)]" onClick={() => setOpen(false)}>Закрыть</button>
            </div>
          </div>
          <p className="text-xs text-[var(--color-muted)]">Дожимы: {feed?.open_followups ?? '—'}</p>
          {feed?.waiting && <p className="mt-1 text-xs text-[var(--color-warn)]">Доставлено Малышу, жду ответа…</p>}
          <div className="mt-2 max-h-56 space-y-1 overflow-y-auto text-sm">
            {feed?.messages.map((item) => <p key={item.id}><b>{item.author_name}</b>: {item.body}</p>)}
            <div ref={endRef} />
          </div>
          <form className="mt-2 flex gap-2" onSubmit={(event) => { event.preventDefault(); if (!body.trim()) return; void api.assistantNote(body).then(() => { setBody(''); return load() }) }}>
            <input value={body} onChange={(e) => setBody(e.target.value)} className={field} placeholder="Сообщение Малышу" />
            <button className="rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white">Отправить</button>
          </form>
        </div>
      )}
    </div>
  )
}
