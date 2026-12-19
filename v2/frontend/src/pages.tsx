import { useEffect, useState, type FormEvent } from 'react'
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
  useEffect(() => { void api.dashboard().then(setData) }, [])
  if (!data) return <p className="text-sm text-[var(--color-muted)]">Загрузка дашборда…</p>
  const cards = [
    ['Оборот', data.turnover, '/finance'],
    ['Выручка', data.revenue, '/deals'],
    ['Остаток', data.balance, '/finance'],
    ['Дебиторка', data.receivable, '/finance'],
    ['Чистая прибыль', data.net_profit, '/finance'],
  ] as const
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Дашборд</h1>
        <p className="text-sm text-[var(--color-muted)]">Сводка за сегодня, читается с телефона</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {cards.map(([label, value, to]) => (
          <Link key={label} to={to} className={card}>
            <p className="text-xs uppercase tracking-wide text-[var(--color-muted)]">{label}</p>
            <p className="tabular mt-2 text-2xl font-semibold">{money(value)}</p>
          </Link>
        ))}
      </div>
      <div className="grid gap-3 sm:grid-cols-4">
        <Link to="/leads" className={card}><p className="text-sm text-[var(--color-muted)]">Активные лиды</p><p className="tabular text-2xl font-semibold">{data.leads}</p></Link>
        <Link to="/deals" className={card}><p className="text-sm text-[var(--color-muted)]">Сделки в работе</p><p className="tabular text-2xl font-semibold">{data.deals}</p></Link>
        <Link to="/installations" className={card}><p className="text-sm text-[var(--color-muted)]">Монтажи</p><p className="tabular text-2xl font-semibold">{data.installations}</p></Link>
        <Link to="/service" className={card}><p className="text-sm text-[var(--color-muted)]">Гарантийные экраны</p><p className="tabular text-2xl font-semibold">{data.warranty}</p></Link>
      </div>
      <section className={card}>
        <h2 className="font-medium">Поступления и расходы</h2>
        <div className="mt-3 space-y-2">
          {data.chart.length === 0 && <p className="text-sm text-[var(--color-muted)]">Движений пока нет</p>}
          {data.chart.map((row) => (
            <div key={row.month} className="grid grid-cols-[72px_1fr] items-center gap-2 text-sm">
              <span className="tabular text-[var(--color-muted)]">{row.month}</span>
              <div className="space-y-1">
                <div className="h-2 rounded bg-teal-700/70" style={{ width: `${Math.min(100, row.in / 10000)}%` }} />
                <div className="h-2 rounded bg-amber-600/70" style={{ width: `${Math.min(100, row.out / 10000)}%` }} />
              </div>
            </div>
          ))}
        </div>
      </section>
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
  async function load() {
    const [docs, dealRows, typeRows] = await Promise.all([api.documents(dealId), api.deals(), api.documentTypes()])
    setRows(docs)
    setDeals(dealRows)
    setTypes(typeRows)
    if (!deal && dealRows[0]) setDeal(dealRows[0].id)
  }
  useEffect(() => { void load() }, [dealId])
  return (
    <div className="space-y-4">
      {!dealId && <h1 className="text-2xl font-semibold">Документы</h1>}
      <form className={`${card} grid gap-2 md:grid-cols-4`} onSubmit={(event) => {
        event.preventDefault()
        void api.createDocument({ deal_id: dealId || deal, doc_type: docType, invoice_kind: invoiceKind }).then(load)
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
  const [name, setName] = useState('p10.ru')
  const [inn, setInn] = useState('')
  const [item, setItem] = useState('Модуль P2.5')
  const [qty, setQty] = useState('10')
  const [batch, setBatch] = useState('')
  async function load() {
    const [a, b] = await Promise.all([api.suppliers(), api.warehouse()])
    setSuppliers(a)
    setStock(b)
  }
  useEffect(() => { void load() }, [])
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Склад и поставщики</h1>
      <form className={`${card} grid gap-2 md:grid-cols-3`} onSubmit={(event) => { event.preventDefault(); void api.createSupplier({ name, inn }).then(load) }}>
        <input value={name} onChange={(e) => setName(e.target.value)} className={field} placeholder="Поставщик" />
        <input value={inn} onChange={(e) => setInn(e.target.value)} className={field} placeholder="ИНН" />
        <button className="rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white">Добавить поставщика</button>
      </form>
      <ul className="text-sm">{suppliers.map((row) => <li key={row.id}>{row.name} · ИНН {row.inn || '—'} · оплаты {money(row.paid_out)}</li>)}</ul>
      <form className={`${card} grid gap-2 md:grid-cols-4`} onSubmit={(event) => {
        event.preventDefault()
        const supplier = suppliers[0]
        if (!supplier) return
        void api.receiveStock({ supplier_id: supplier.id, name: item, qty: Number(qty), batch, category: 'module' }).then(load)
      }}>
        <input value={item} onChange={(e) => setItem(e.target.value)} className={field} />
        <input value={qty} onChange={(e) => setQty(e.target.value)} className={field} />
        <input value={batch} onChange={(e) => setBatch(e.target.value)} className={field} placeholder="Партия" />
        <button className="rounded-lg border border-[var(--color-line)] px-3 py-2 text-sm">Приход</button>
      </form>
      <table className="w-full text-left text-sm">
        <thead className="text-[var(--color-muted)]"><tr><th>Позиция</th><th>Партия</th><th>Остаток</th></tr></thead>
        <tbody>{stock.map((row) => <tr key={row.id} className="border-t border-[var(--color-line)]"><td className="py-2">{row.name}</td><td>{row.batch || '—'}</td><td className="tabular">{row.qty_on_hand}</td></tr>)}</tbody>
      </table>
    </div>
  )
}

export function InstallationsPage() {
  const [rows, setRows] = useState<InstallRow[]>([])
  const [deals, setDeals] = useState<Deal[]>([])
  const [dealId, setDealId] = useState('')
  const [title, setTitle] = useState('Монтаж')
  useEffect(() => { void Promise.all([api.installations(), api.deals()]).then(([a, b]) => { setRows(a); setDeals(b); if (b[0]) setDealId(b[0].id) }) }, [])
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Монтажи</h1>
      <form className={`${card} grid gap-2 md:grid-cols-3`} onSubmit={(event) => {
        event.preventDefault()
        void api.createInstallation({ deal_id: dealId, title }).then(() => api.installations().then(setRows))
      }}>
        <select value={dealId} onChange={(e) => setDealId(e.target.value)} className={field}>{deals.map((deal) => <option key={deal.id} value={deal.id}>{deal.title}</option>)}</select>
        <input value={title} onChange={(e) => setTitle(e.target.value)} className={field} />
        <button className="rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white">Создать монтаж</button>
      </form>
      <div className="grid gap-3 md:grid-cols-2">
        {rows.map((row) => (
          <Link key={row.id} to={`/installations/${row.id}`} className={card}>
            <p className="font-medium">{row.title}</p>
            <p className="text-sm text-[var(--color-muted)]">{row.status} · доставка {row.delivery_status}</p>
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
  const [expense, setExpense] = useState('')
  async function load() { setCardData(await api.installation(id)) }
  useEffect(() => { void load() }, [id])
  if (!cardData) return <p>Загрузка монтажа…</p>
  return (
    <div className="space-y-4">
      <Link to="/installations" className="text-sm text-[var(--color-muted)]">← Монтажи</Link>
      <h1 className="text-2xl font-semibold">{cardData.title}</h1>
      <p className="text-sm">{cardData.address || 'Адрес не указан'} · <Link to={`/deals/${cardData.deal_id}`}>сделка</Link></p>
      <div className="flex flex-wrap gap-2">
        {['waiting_date', 'in_progress', 'completed', 'incomplete'].map((status) => (
          <button key={status} className="rounded-lg border border-[var(--color-line)] px-3 py-1 text-sm" onClick={() => void api.setInstallStatus(id, status).then(load)}>{status}</button>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        {['waiting', 'shipped', 'in_transit', 'arrived'].map((status) => (
          <button key={status} className="rounded-lg border border-[var(--color-line)] px-3 py-1 text-sm" onClick={() => void api.setDelivery(id, { status }).then(load)}>{status}</button>
        ))}
      </div>
      <section className={card}>
        <h2 className="font-medium">Бригада</h2>
        <ul className="mt-2 text-sm">{cardData.crew.map((item) => <li key={item.id}>{item.name} · {item.role} · {item.phone}</li>)}</ul>
        <form className="mt-2 flex gap-2" onSubmit={(event) => { event.preventDefault(); void api.addCrew(id, { name: crew }).then(() => { setCrew(''); return load() }) }}>
          <input value={crew} onChange={(e) => setCrew(e.target.value)} className={field} placeholder="Кто едет" />
          <button className="text-sm">Добавить</button>
        </form>
      </section>
      <section className={card}>
        <h2 className="font-medium">Расход с чеком</h2>
        <form className="mt-2 flex gap-2" onSubmit={(event) => { event.preventDefault(); void api.addInstallExpense(id, { title: 'Расход монтажа', amount: Number(expense), category: 'installation' }).then(() => setExpense('')) }}>
          <input value={expense} onChange={(e) => setExpense(e.target.value)} className={field} placeholder="Сумма" />
          <button className="text-sm">Записать в P&L</button>
        </form>
      </section>
      <p className="text-sm text-[var(--color-muted)]">Каркас: {cardData.frame_note || 'по расчёту КП'}. После статуса «Завершён» файлы уходят в автоархив, экран появляется в сервисе.</p>
    </div>
  )
}

export function ServicePage() {
  const [rows, setRows] = useState<ServiceRow[]>([])
  const [ticket, setTicket] = useState('')
  useEffect(() => { void api.service().then(setRows) }, [])
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Сервис и гарантия</h1>
      {rows.map((row) => (
        <article key={row.id} className={card}>
          <p className="font-medium">{row.client_name}</p>
          <p className="text-sm text-[var(--color-muted)]">{row.site || 'объект'} · {row.screen_model || 'экран'} · гарантия до {row.warranty_until || '—'}</p>
          <p className="tabular mt-2 text-sm">Партия {row.batch || '—'} · на экране {row.modules_installed} · запас {row.batch_stock} · ЗИП {row.spare_required}</p>
          <div className="mt-2 flex gap-2">
            <Link className="text-sm text-[var(--color-accent)]" to={`/deals/${row.deal_id}`}>Автоархив в сделке</Link>
            <input value={ticket} onChange={(e) => setTicket(e.target.value)} placeholder="Обращение" className="rounded border border-[var(--color-line)] bg-transparent px-2 py-1 text-sm" />
            <button className="text-sm" onClick={() => void api.addTicket(row.id, { title: ticket || 'Гарантийный выезд' }).then(() => setTicket(''))}>Записать</button>
          </div>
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
      <button onClick={() => setOpen((value) => !value)} className="rounded-lg border border-[var(--color-line)] px-2 py-1 text-xs">● {unread}</button>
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
  useEffect(() => { if (open) void api.assistant().then(setFeed) }, [open])
  return (
    <div className="fixed bottom-4 right-4 z-20">
      <button onClick={() => setOpen((value) => !value)} className="rounded-full bg-[var(--color-accent)] px-4 py-2 text-sm text-white">Малыш</button>
      {open && (
        <div className="mt-2 w-80 rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)] p-3 shadow-lg">
          <p className="text-sm font-medium">Пульт ассистента</p>
          <p className="text-xs text-[var(--color-muted)]">Дожимы: {feed?.open_followups ?? '—'}</p>
          <ul className="mt-2 max-h-28 overflow-y-auto text-xs">{feed?.activity.map((item) => <li key={item.title + item.kind}>{item.title}</li>)}</ul>
          <div className="mt-2 max-h-32 space-y-1 overflow-y-auto text-sm">{feed?.messages.map((item) => <p key={item.id}><b>{item.author_name}</b>: {item.body}</p>)}</div>
          <form className="mt-2 flex gap-2" onSubmit={(event) => { event.preventDefault(); void api.assistantNote(body).then(() => { setBody(''); return api.assistant().then(setFeed) }) }}>
            <input value={body} onChange={(e) => setBody(e.target.value)} className={field} placeholder="Заметка ассистенту" />
            <button className="text-sm">Ок</button>
          </form>
        </div>
      )}
    </div>
  )
}
