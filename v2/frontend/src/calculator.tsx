import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, money, type Deal, type ModuleItem, type Preview } from './api'

const field = 'mt-1 w-full rounded-lg border border-[var(--color-line)] bg-transparent px-3 py-2 text-sm'
const card = 'rounded-2xl border border-[var(--color-line)] bg-[var(--color-panel)] p-4'

type Extra = { name: string; qty: number; price: number; markup: number; section: string }

export function CalculatorPage() {
  const params = useParams()
  const [search] = useSearchParams()
  const navigate = useNavigate()
  const dealId = params.id || search.get('deal_id') || ''
  const [deal, setDeal] = useState<Deal | null>(null)
  const [deals, setDeals] = useState<Deal[]>([])
  const [modules, setModules] = useState<ModuleItem[]>([])
  const [processors, setProcessors] = useState<string[]>([])
  const [preview, setPreview] = useState<Preview | null>(null)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const [sendNote, setSendNote] = useState('')
  const [bindId, setBindId] = useState(dealId)
  const [extras, setExtras] = useState<Extra[]>([])
  const [form, setForm] = useState({
    width_mm: 3840,
    height_mm: 2080,
    env: 'indoor',
    construction: 'monolith',
    placement: 'wall',
    module: '',
    processor: '',
    rate: 83.8,
    work_mode: 'install',
    pitch: 2.5,
    hz: 3840,
    frame_override: '' as string | number,
    install_override: '' as string | number,
    delivery_override: '' as string | number,
  })

  useEffect(() => {
    void Promise.all([api.kpOptions(), api.deals(), api.leads()]).then(([options, dealRows, leadRows]) => {
      setModules(options.modules)
      setProcessors(options.processors || [])
      setDeals([...dealRows, ...leadRows])
      setForm((prev) => ({ ...prev, rate: options.rate.value }))
    })
  }, [])

  useEffect(() => {
    if (!dealId) return
    void api.deal(dealId).then((card) => {
      setDeal(card)
      setBindId(card.id)
      const quote = (card.quotes || []).find((item) => item.is_current)
      setForm((prev) => ({
        ...prev,
        width_mm: card.width_mm || prev.width_mm,
        height_mm: card.height_mm || prev.height_mm,
        env: card.env || prev.env,
        construction: card.construction || 'monolith',
        placement: card.placement || 'wall',
        pitch: card.pitch || prev.pitch,
        work_mode: card.installation === 'chef' ? 'chef' : 'install',
      }))
      if (quote) setSaved(quote.id)
    })
  }, [dealId])

  const filtered = useMemo(
    () => modules.filter((item) => item.env === (form.env === 'outdoor' ? 'Улица' : 'Интерьер') && item.hz !== 1920),
    [modules, form.env],
  )

  useEffect(() => {
    const module = filtered.find((item) => item.name === form.module) || filtered.find((item) => item.pitch === (deal?.pitch || 2.5) && item.hz === 3840) || filtered[0]
    if (!module) return
    const handle = window.setTimeout(() => {
      const payload = {
        ...form,
        pitch: module.pitch,
        hz: module.hz || 3840,
        module: module.name,
        processor: form.processor || undefined,
        frame_override: form.frame_override === '' ? undefined : Number(form.frame_override),
        install_override: form.install_override === '' ? undefined : Number(form.install_override),
        delivery_override: form.delivery_override === '' ? undefined : Number(form.delivery_override),
        extras: extras.map((item) => ({ ...item })),
        snap: true,
      }
      void api.preview(payload).then((data) => {
        setPreview(data)
        setError('')
        if (data.snapped) {
          setForm((prev) => (
            prev.width_mm === data.snapped?.width_mm && prev.height_mm === data.snapped?.height_mm
              ? prev
              : { ...prev, width_mm: data.snapped!.width_mm, height_mm: data.snapped!.height_mm, module: module.name, pitch: module.pitch, hz: module.hz || 3840 }
          ))
        }
      }).catch((err: Error) => {
        setPreview(null)
        setError(err.message)
      })
    }, 250)
    return () => window.clearTimeout(handle)
  }, [form, extras, filtered, deal?.pitch])

  async function save() {
    if (!bindId) {
      setError('Выберите сделку или лид')
      return
    }
    const module = filtered.find((item) => item.name === form.module) || filtered[0]
    if (!module) return
    const quote = await api.saveQuote(bindId, {
      ...form,
      pitch: module.pitch,
      hz: module.hz || 3840,
      module: module.name,
      processor: form.processor || undefined,
      extras,
      snap: true,
      frame_override: form.frame_override === '' ? undefined : Number(form.frame_override),
      install_override: form.install_override === '' ? undefined : Number(form.install_override),
      delivery_override: form.delivery_override === '' ? undefined : Number(form.delivery_override),
    })
    setSaved(quote.id)
    navigate(`/calculator?deal_id=${bindId}`)
  }

  const calc = preview?.calc
  const gridX = calc?.grid?.[0] || 0
  const gridY = calc?.grid?.[1] || 0

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Калькулятор КП</h1>
          <p className="text-sm text-[var(--color-muted)]">{deal ? deal.title : 'Новый расчёт, можно привязать к сделке или лиду'}</p>
        </div>
        {deal && <Link to={deal.kind === 'lead' ? `/leads/${deal.id}` : `/deals/${deal.id}`} className="text-sm text-[var(--color-accent)]">К карточке</Link>}
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <section className={`${card} space-y-3`}>
          <label className="block text-sm">Сделка или лид
            <select value={bindId} onChange={(e) => setBindId(e.target.value)} className={field}>
              <option value="">Не привязан</option>
              {deals.map((item) => <option key={item.id} value={item.id}>{item.kind === 'lead' ? 'Лид' : 'Сделка'} · {item.title}</option>)}
            </select>
          </label>
          <div className="flex flex-wrap gap-3 text-sm">
            <label><input type="radio" checked={form.env === 'indoor'} onChange={() => setForm({ ...form, env: 'indoor', module: '' })} /> Интерьерный</label>
            <label><input type="radio" checked={form.env === 'outdoor'} onChange={() => setForm({ ...form, env: 'outdoor', module: '', construction: form.construction === 'cabinet_640' ? 'cabinet_960' : form.construction })} /> Уличный</label>
          </div>
          <div className="grid gap-1 text-sm">
            {[
              ['monolith', 'Монолитный, модули на металлокаркасе'],
              ['cabinet_960', 'Кабинетный 960×960'],
              ['cabinet_640', 'Кабинетный 640×640'],
              ['frontal', 'Фронтальное обслуживание'],
            ].map(([value, label]) => (
              <label key={value} className={form.env === 'outdoor' && value === 'cabinet_640' ? 'text-[var(--color-muted)]' : ''}>
                <input type="radio" disabled={form.env === 'outdoor' && value === 'cabinet_640'} checked={form.construction === value} onChange={() => setForm({ ...form, construction: value })} /> {label}
                {form.env === 'outdoor' && value === 'cabinet_640' ? ' — только интерьер' : ''}
              </label>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-2">
            <label className="text-sm">Ширина, мм<input type="number" value={form.width_mm} onChange={(e) => setForm({ ...form, width_mm: Number(e.target.value) })} className={field} /></label>
            <label className="text-sm">Высота, мм<input type="number" value={form.height_mm} onChange={(e) => setForm({ ...form, height_mm: Number(e.target.value) })} className={field} /></label>
          </div>
          <button className="text-sm text-[var(--color-accent)]" onClick={() => void api.snap(form.width_mm, form.construction).then((size) => setForm({ ...form, ...size }))}>Подобрать ближайший 16:9</button>
          <select value={form.module} onChange={(e) => setForm({ ...form, module: e.target.value })} className={field}>
            <option value="">Модуль из прайса P10, 3840/7680 Гц</option>
            {filtered.map((item) => <option key={item.name} value={item.name}>{item.name} · ${item.usd}</option>)}
          </select>
          <select value={form.processor} onChange={(e) => setForm({ ...form, processor: e.target.value })} className={field}>
            <option value="">Процессор подобрать автоматически</option>
            {processors.map((name) => <option key={name} value={name}>{name}</option>)}
          </select>
          <div className="grid gap-2 sm:grid-cols-3">
            <label className="text-sm">Каркас<input value={form.frame_override} onChange={(e) => setForm({ ...form, frame_override: e.target.value })} className={field} placeholder={String(calc?.frame ?? '')} /></label>
            <label className="text-sm">Монтаж<input value={form.install_override} onChange={(e) => setForm({ ...form, install_override: e.target.value })} className={field} placeholder={String(calc?.installation ?? '')} /></label>
            <label className="text-sm">Доставка<input value={form.delivery_override} onChange={(e) => setForm({ ...form, delivery_override: e.target.value })} className={field} placeholder={String(calc?.delivery ?? '')} /></label>
          </div>
          <div className="flex gap-3 text-sm">
            <label><input type="radio" checked={form.work_mode === 'install'} onChange={() => setForm({ ...form, work_mode: 'install' })} /> Монтаж</label>
            <label><input type="radio" checked={form.work_mode === 'chef'} onChange={() => setForm({ ...form, work_mode: 'chef' })} /> Шеф-монтаж</label>
          </div>
          <div className="space-y-2">
            <p className="text-sm font-medium">Доп. позиции</p>
            {extras.map((item, index) => (
              <div key={index} className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <input value={item.name} onChange={(e) => setExtras(extras.map((row, i) => i === index ? { ...row, name: e.target.value } : row))} className={field} />
                <input type="number" value={item.price} onChange={(e) => setExtras(extras.map((row, i) => i === index ? { ...row, price: Number(e.target.value) } : row))} className={field} />
                <input type="number" value={item.markup} onChange={(e) => setExtras(extras.map((row, i) => i === index ? { ...row, markup: Number(e.target.value) } : row))} className={field} />
                <button className="text-sm" onClick={() => setExtras(extras.filter((_, i) => i !== index))}>Убрать</button>
              </div>
            ))}
            <button className="text-sm text-[var(--color-accent)]" onClick={() => setExtras([...extras, { name: 'Транспортный кейс', qty: 1, price: 10000, markup: 1.45, section: 'equipment' }])}>Добавить позицию</button>
          </div>
        </section>
        <section className="space-y-4">
          {error && <p className="text-sm text-red-600">{error}</p>}
          {calc && (
            <>
              <div className={card}>
                <h2 className="font-medium">Схема раскладки</h2>
                <p className="mt-1 text-sm text-[var(--color-muted)]">Модули {gridX}×{gridY}{calc.cabinets ? ` · кабинеты ${calc.cabinets.cols}×${calc.cabinets.rows}` : ''}</p>
                <div className="mt-3 grid gap-0.5" style={{ gridTemplateColumns: `repeat(${Math.max(gridX, 1)}, minmax(0, 1fr))` }}>
                  {Array.from({ length: Math.min(gridX * gridY, 240) }).map((_, index) => (
                    <div key={index} className="aspect-[2/1] rounded-[2px] bg-[var(--color-accent)]/70" />
                  ))}
                </div>
                <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
                  <div>Размер {calc.size?.[0]}×{calc.size?.[1]} мм</div>
                  <div>Разрешение {calc.resolution?.[0]}×{calc.resolution?.[1]}</div>
                  <div>Площадь {calc.area_m2} м²</div>
                  <div>Шаг P{calc.pitch}</div>
                  <div>Яркость {calc.brightness_nit || '—'}</div>
                  <div>Вес {calc.weight_kg} кг</div>
                  <div>Мощность {calc.power_avg_kw} / {calc.power_max_kw} кВт</div>
                  <div>БП {calc.psu_count} · карты {calc.cards}</div>
                  <div>ЗИП модулей {calc.zip?.modules ?? '—'}</div>
                  <div>{calc.processor}</div>
                </dl>
              </div>
              <div className={card}>
                <h2 className="font-medium">Финансы, только внутри CRM</h2>
                <p className="tabular mt-2 text-sm">Закупка ${calc.usd_total} · {money(preview?.economics.purchase_rub)} без НДС</p>
                <ul className="mt-2 max-h-40 overflow-y-auto text-xs">
                  {(preview?.purchase_rows || []).map((row) => <li key={row.name}>{row.name} · {row.qty} · ${row.usd_sum} · {money(row.rub_sum_no_vat)}</li>)}
                </ul>
                <p className="tabular mt-3 text-sm">Профит экрана {money(preview?.economics.screen_profit_rub)}</p>
                <p className="text-xs text-[var(--color-muted)]">Каркас, монтаж и доставка в профит экрана не входят. Каркас {money(preview?.economics.frame_cost_rub)} всегда затрата.</p>
                <p className="tabular mt-2 text-sm">Без НДС {money(preview?.totals.without_vat)} · НДС 22% {money(preview?.totals.vat_amount)} · с НДС {money(preview?.totals.with_vat)} · маржа {preview?.economics.margin_percent}%</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button className="rounded-lg bg-[var(--color-accent)] px-3 py-2 text-sm text-white" onClick={() => void save()}>Сохранить в сделку и сформировать КП</button>
                {saved && <a className="rounded-lg border border-[var(--color-line)] px-3 py-2 text-sm" href={`/api/quotes/${saved}/pdf`}>Скачать PDF</a>}
                {bindId && saved && (
                  <button className="rounded-lg border border-[var(--color-line)] px-3 py-2 text-sm" onClick={() => {
                    const channel = deal?.contact?.email ? 'email' : deal?.telegram_chat_id ? 'telegram' : deal?.max_chat_id ? 'max' : 'note'
                    void api.reply(bindId, { channel, quote_id: saved, body: 'Направляем коммерческое предложение Medialive.' })
                      .then(() => setSendNote(channel === 'note' ? 'КП сохранено в переписке сделки. Для отправки укажите email или чат клиента.' : 'КП отправлено клиенту.'))
                      .catch((err: Error) => setError(err.message))
                  }}>Отправить клиенту</button>
                )}
                {sendNote && <p className="text-sm text-[var(--color-muted)]">{sendNote}</p>}
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  )
}
