import React, { useEffect, useMemo, useState } from 'react';
import { Calculator, Save, Sparkles, AlertTriangle, Layers, Cpu } from 'lucide-react';
import { apiFetch, apiPost } from '@/api/client';
import type { Lead, QuoteCalcResponse, ScreenModuleOption, ScreenOptionsResponse } from '@/types/crm';
import { formatMoney } from '@/utils/format';
import { useToast } from './ToastProvider';

export interface CalcFormState {
  width_mm: number;
  height_mm: number;
  env: 'indoor' | 'outdoor';
  module: string;
  construction: 'monolith' | 'cabinet' | 'frontal';
  placement: 'wall' | 'window' | 'facade' | 'freestanding' | 'suspended';
  video_inputs: number;
  screen_count: number;
  work_mode: 'install' | 'chef' | 'none';
  rate: number;
}

interface CalculatorWidgetProps {
  leads?: Lead[];
  lockedLeadId?: string;
  initialOverrides?: Partial<CalcFormState>;
  onSaved?: (quote: QuoteCalcResponse) => void;
}

export function CalculatorWidget({
  leads = [],
  lockedLeadId,
  initialOverrides,
  onSaved,
}: CalculatorWidgetProps) {
  const toast = useToast();
  const [modules, setModules] = useState<ScreenModuleOption[]>([]);
  const [rateDate, setRateDate] = useState<string>('—');
  const [selectedLeadId, setSelectedLeadId] = useState<string>(lockedLeadId || '');
  const [form, setForm] = useState<CalcFormState>({
    width_mm: 3840,
    height_mm: 2080,
    env: 'indoor',
    module: '',
    construction: 'monolith',
    placement: 'wall',
    video_inputs: 1,
    screen_count: 1,
    work_mode: 'install',
    rate: 83.8,
  });
  const [preview, setPreview] = useState<QuoteCalcResponse | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (lockedLeadId) setSelectedLeadId(lockedLeadId);
  }, [lockedLeadId]);

  useEffect(() => {
    let active = true;
    apiFetch<ScreenOptionsResponse>('/kp/screen-options')
      .then((data) => {
        if (!active) return;
        const list = data.modules || [];
        setModules(list);
        if (data.rate?.date) setRateDate(data.rate.date);
        setForm((prev) => {
          const merged = {
            ...prev,
            ...(initialOverrides || {}),
            rate: initialOverrides?.rate || data.rate?.value || prev.rate,
          };
          const envLabel = merged.env === 'outdoor' ? 'Улица' : 'Интерьер';
          const envList = list.filter((m) => m.env === envLabel);
          if (!merged.module || !envList.some((m) => m.name === merged.module)) {
            const pref = envList.find((m) => m.pitch === 2.5 && m.hz === 3840) || envList[0];
            merged.module = pref ? pref.name : '';
          }
          return merged;
        });
      })
      .catch((err) => toast.error(err.message));
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!initialOverrides || !modules.length) return;
    setForm((prev) => {
      const merged = { ...prev, ...initialOverrides };
      const envLabel = merged.env === 'outdoor' ? 'Улица' : 'Интерьер';
      const envList = modules.filter((m) => m.env === envLabel);
      if (!merged.module || !envList.some((m) => m.name === merged.module)) {
        const pref = envList.find((m) => m.pitch === 2.5 && m.hz === 3840) || envList[0];
        merged.module = pref ? pref.name : '';
      }
      return merged;
    });
  }, [initialOverrides, modules]);

  const filteredModules = useMemo(() => {
    const envLabel = form.env === 'outdoor' ? 'Улица' : 'Интерьер';
    return modules
      .filter((m) => m.env === envLabel)
      .sort((a, b) => a.pitch - b.pitch || (a.hz || 0) - (b.hz || 0));
  }, [modules, form.env]);

  const selectedModule = useMemo(
    () => modules.find((m) => m.name === form.module) || null,
    [modules, form.module],
  );

  function handleEnvChange(env: 'indoor' | 'outdoor') {
    const envLabel = env === 'outdoor' ? 'Улица' : 'Интерьер';
    const list = modules
      .filter((m) => m.env === envLabel)
      .sort((a, b) => a.pitch - b.pitch || (a.hz || 0) - (b.hz || 0));
    const pref = list.find((m) => m.pitch === 2.5 && m.hz === 3840) || list[0];
    setForm((prev) => ({ ...prev, env, module: pref ? pref.name : '' }));
  }

  function fitRatio(ratio: number) {
    const width = Math.max(320, Math.round(Number(form.width_mm || 320) / 320) * 320);
    const height = Math.max(160, Math.round(width / ratio / 160) * 160);
    setForm((prev) => ({ ...prev, width_mm: width, height_mm: height }));
  }

  function buildPayload() {
    if (!selectedModule) throw new Error('Выберите модуль из прайса p10');
    if (!form.rate || form.rate <= 0) throw new Error('Укажите курс ЦБ');
    return {
      width_mm: Number(form.width_mm),
      height_mm: Number(form.height_mm),
      pitch: selectedModule.pitch,
      env: form.env,
      placement: form.placement,
      hz: selectedModule.hz || 3840,
      module: selectedModule.name,
      construction: form.construction,
      video_inputs: Number(form.video_inputs || 1),
      rate: Number(form.rate),
      screen_count: Number(form.screen_count || 1),
      needs_installation: form.work_mode !== 'none',
      use_chef: form.work_mode === 'chef',
    };
  }

  async function runPreview() {
    setBusy(true);
    try {
      const res = await apiPost<QuoteCalcResponse>('/kp/preview', buildPayload());
      setPreview(res);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка расчёта');
    } finally {
      setBusy(false);
    }
  }

  async function saveToDeal() {
    const leadId = lockedLeadId || selectedLeadId;
    if (!leadId) {
      toast.error('Выберите сделку для сохранения КП');
      return;
    }
    setBusy(true);
    try {
      const saved = await apiPost<QuoteCalcResponse>(`/leads/${leadId}/kp`, buildPayload());
      const normalized: QuoteCalcResponse = {
        ...saved,
        calc: { ...saved.calc, bom: saved.bom || saved.calc.bom || [] },
      };
      setPreview(normalized);
      toast.success(`КП ${saved.number || ''} сохранено в сделку`);
      onSaved?.(normalized);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка сохранения КП');
    } finally {
      setBusy(false);
    }
  }

  const cols = Math.max(1, Math.round((form.width_mm || 320) / (selectedModule?.w || 320)));
  const rows = Math.max(1, Math.round((form.height_mm || 160) / (selectedModule?.h || 160)));
  const areaM2 = (((form.width_mm || 0) * (form.height_mm || 0)) / 1_000_000).toFixed(2);
  const bomList = preview?.calc?.bom || preview?.bom || [];
  const flags = preview?.calc?.flags || preview?.flags || [];

  // Visual preview box aspect
  const aspect = Math.max(0.35, Math.min(3.4, (form.width_mm || 16) / (form.height_mm || 9)));

  return (
    <div className="stack" style={{ gap: 16 }}>
      {/* Top Grid: Config + Live Screen Visualizer */}
      <div className="split-2">
        <div className="stack" style={{ gap: 14 }}>
          {/* Step 1: Dimensions */}
          <div className="card card-pad">
            <div className="row-between" style={{ marginBottom: 12 }}>
              <div>
                <h3 style={{ fontSize: 14.5, fontWeight: 600 }}>1. Размеры экрана</h3>
                <p className="text-xs muted">Шаг сетки 320×160 мм · пропорции подгоняют высоту</p>
              </div>
              <div className="row" style={{ gap: 4 }}>
                {[
                  { label: '16:9', val: 16 / 9 },
                  { label: '4:3', val: 4 / 3 },
                  { label: '21:9', val: 21 / 9 },
                  { label: '1:1', val: 1 },
                ].map((r) => (
                  <button
                    key={r.label}
                    type="button"
                    className="btn btn-secondary btn-xs mono"
                    onClick={() => fitRatio(r.val)}
                  >
                    {r.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="grid-3">
              <label className="field">
                <span className="field-label">Ширина, мм</span>
                <input
                  type="number"
                  min={320}
                  step={320}
                  className="input mono"
                  value={form.width_mm}
                  onChange={(e) => setForm({ ...form, width_mm: Number(e.target.value) })}
                />
              </label>
              <label className="field">
                <span className="field-label">Высота, мм</span>
                <input
                  type="number"
                  min={160}
                  step={160}
                  className="input mono"
                  value={form.height_mm}
                  onChange={(e) => setForm({ ...form, height_mm: Number(e.target.value) })}
                />
              </label>
              <label className="field">
                <span className="field-label">Кол-во экранов</span>
                <input
                  type="number"
                  min={1}
                  className="input mono"
                  value={form.screen_count}
                  onChange={(e) => setForm({ ...form, screen_count: Math.max(1, Number(e.target.value)) })}
                />
              </label>
            </div>
          </div>

          {/* Step 2: Module & Mechanics */}
          <div className="card card-pad">
            <div className="row-between" style={{ marginBottom: 12 }}>
              <h3 style={{ fontSize: 14.5, fontWeight: 600 }}>2. Модуль p10 и конструкция</h3>
              <div className="segmented">
                <button
                  type="button"
                  className={`segmented-btn ${form.env === 'indoor' ? 'active' : ''}`}
                  onClick={() => handleEnvChange('indoor')}
                >
                  Интерьер
                </button>
                <button
                  type="button"
                  className={`segmented-btn ${form.env === 'outdoor' ? 'active' : ''}`}
                  onClick={() => handleEnvChange('outdoor')}
                >
                  Улица
                </button>
              </div>
            </div>

            <label className="field" style={{ marginBottom: 12 }}>
              <span className="field-label">LED-модуль из активного прайса</span>
              <select
                className="select"
                value={form.module}
                onChange={(e) => setForm({ ...form, module: e.target.value })}
              >
                <option value="">Выберите модуль...</option>
                {filteredModules.map((m) => (
                  <option key={m.name} value={m.name}>
                    {`P${String(m.pitch).replace('.', ',')} · ${m.hz || '—'} Гц · ${m.w}×${m.h} мм · $${Number(m.usd).toFixed(2)}`}
                  </option>
                ))}
              </select>
            </label>

            {selectedModule && (
              <div
                className="row-wrap"
                style={{
                  padding: '9px 12px',
                  borderRadius: 'var(--radius-sm)',
                  background: 'var(--bg-subtle)',
                  border: '1px solid var(--border-subtle)',
                  marginBottom: 12,
                  gap: 6,
                }}
              >
                <span className="badge accent mono">P{String(selectedModule.pitch).replace('.', ',')}</span>
                <span className="badge mono">{selectedModule.hz || '—'} Гц</span>
                {selectedModule.led && <span className="badge">{selectedModule.led}</span>}
                {selectedModule.brightness_nit && (
                  <span className="badge">{selectedModule.brightness_nit} нит</span>
                )}
                {selectedModule.ip && <span className="badge">IP {selectedModule.ip}</span>}
                {selectedModule.scan && <span className="badge">{selectedModule.scan}</span>}
                <span className="badge success mono" style={{ marginLeft: 'auto' }}>
                  ${Number(selectedModule.usd).toFixed(2)} / мод.
                </span>
              </div>
            )}

            <div className="grid-3">
              <label className="field">
                <span className="field-label">Конструкция</span>
                <select
                  className="select"
                  value={form.construction}
                  onChange={(e) =>
                    setForm({ ...form, construction: e.target.value as CalcFormState['construction'] })
                  }
                >
                  <option value="monolith">Монолитный</option>
                  <option value="cabinet">Кабинетный</option>
                  <option value="frontal">Фронтальный</option>
                </select>
              </label>
              <label className="field">
                <span className="field-label">Размещение</span>
                <select
                  className="select"
                  value={form.placement}
                  onChange={(e) =>
                    setForm({ ...form, placement: e.target.value as CalcFormState['placement'] })
                  }
                >
                  <option value="wall">Стена</option>
                  <option value="window">Окно / витрина</option>
                  <option value="facade">Фасад</option>
                  <option value="freestanding">Отдельностоящий</option>
                  <option value="suspended">Подвес</option>
                </select>
              </label>
              <label className="field">
                <span className="field-label">Видеовходов</span>
                <input
                  type="number"
                  min={1}
                  max={128}
                  className="input mono"
                  value={form.video_inputs}
                  onChange={(e) => setForm({ ...form, video_inputs: Number(e.target.value) })}
                />
              </label>
            </div>
          </div>

          {/* Step 3: Works, Rate & Actions */}
          <div className="card card-pad">
            <h3 style={{ fontSize: 14.5, fontWeight: 600, marginBottom: 12 }}>3. Работы, курс ЦБ и сохранение</h3>
            <div className="grid-3" style={{ marginBottom: 14 }}>
              <label className="field">
                <span className="field-label">Монтажные работы</span>
                <select
                  className="select"
                  value={form.work_mode}
                  onChange={(e) =>
                    setForm({ ...form, work_mode: e.target.value as CalcFormState['work_mode'] })
                  }
                >
                  <option value="install">Монтаж под ключ</option>
                  <option value="chef">Шеф-монтаж</option>
                  <option value="none">Без работ</option>
                </select>
              </label>
              <label className="field">
                <span className="field-label">Курс ЦБ (₽/$) · {rateDate}</span>
                <input
                  type="number"
                  step="0.0001"
                  min={1}
                  className="input mono"
                  value={form.rate}
                  onChange={(e) => setForm({ ...form, rate: Number(e.target.value) })}
                />
              </label>
              {!lockedLeadId && (
                <label className="field">
                  <span className="field-label">Привязать к сделке</span>
                  <select
                    className="select"
                    value={selectedLeadId}
                    onChange={(e) => setSelectedLeadId(e.target.value)}
                  >
                    <option value="">Без сделки (превью)</option>
                    {leads.map((l) => (
                      <option key={l.id} value={l.id}>
                        {l.title}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>
            <div className="row-wrap">
              <button type="button" className="btn btn-primary" onClick={runPreview} disabled={busy}>
                <Calculator size={15} /> {busy ? 'Считаем...' : 'Рассчитать экран'}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={saveToDeal}
                disabled={busy || (!lockedLeadId && !selectedLeadId)}
              >
                <Save size={15} /> Сохранить КП в сделку
              </button>
            </div>
          </div>
        </div>

        {/* Visual Live Screen Geometry Preview */}
        <div className="card card-pad" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
          <div>
            <div className="row-between" style={{ marginBottom: 12 }}>
              <span className="card-title">Схема раскладки модулей</span>
              <span className="badge mono">
                {form.width_mm} × {form.height_mm} мм
              </span>
            </div>

            <div
              style={{
                background: 'var(--bg-subtle)',
                border: '1px solid var(--border-subtle)',
                borderRadius: 'var(--radius-md)',
                padding: 20,
                display: 'grid',
                placeItems: 'center',
                minHeight: 220,
              }}
            >
              <div
                style={{
                  width: '100%',
                  maxWidth: 340,
                  aspectRatio: String(aspect),
                  maxHeight: 210,
                  background: '#0f172a',
                  borderRadius: 6,
                  border: '2px solid var(--accent)',
                  position: 'relative',
                  display: 'grid',
                  gridTemplateColumns: `repeat(${Math.min(cols, 24)}, 1fr)`,
                  gridTemplateRows: `repeat(${Math.min(rows, 16)}, 1fr)`,
                  overflow: 'hidden',
                  boxShadow: '0 10px 28px rgba(15,23,42,0.22)',
                }}
              >
                {Array.from({ length: Math.min(cols, 24) * Math.min(rows, 16) }).map((_, i) => (
                  <div
                    key={i}
                    style={{
                      borderRight: '1px solid rgba(59,130,246,0.24)',
                      borderBottom: '1px solid rgba(59,130,246,0.24)',
                    }}
                  />
                ))}
                <div
                  style={{
                    position: 'absolute',
                    inset: 0,
                    display: 'grid',
                    placeItems: 'center',
                    pointerEvents: 'none',
                  }}
                >
                  <div
                    style={{
                      background: 'rgba(15,23,42,0.82)',
                      color: '#fff',
                      padding: '5px 10px',
                      borderRadius: 6,
                      fontSize: 12,
                      fontFamily: 'var(--font-mono)',
                      fontWeight: 600,
                      border: '1px solid rgba(255,255,255,0.16)',
                    }}
                  >
                    {cols}×{rows} мод. · {areaM2} м²
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="grid-2" style={{ marginTop: 14, gap: 10 }}>
            <div style={{ padding: 10, borderRadius: 8, background: 'var(--bg-subtle)' }}>
              <div className="text-xs muted">Площадь экрана</div>
              <div className="mono fw-600" style={{ fontSize: 16, marginTop: 2 }}>
                {areaM2} м²
              </div>
            </div>
            <div style={{ padding: 10, borderRadius: 8, background: 'var(--bg-subtle)' }}>
              <div className="text-xs muted">Сетка модулей</div>
              <div className="mono fw-600" style={{ fontSize: 16, marginTop: 2 }}>
                {cols} × {rows} = {cols * rows} шт
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Results Panel */}
      {preview && (
        <div className="stack" style={{ gap: 14 }}>
          <div className="grid-2">
            <div className="card card-pad" style={{ borderLeft: '3px solid var(--accent)' }}>
              <div className="row-between">
                <span className="text-xs muted fw-600" style={{ textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                  Цена клиенту (в КП)
                </span>
                <span className="badge accent">Наценка ×1,45 · НДС 22%</span>
              </div>
              <div className="mono" style={{ fontSize: 28, fontWeight: 700, marginTop: 8 }}>
                {formatMoney(preview.totals.without_vat)}
              </div>
              <div className="text-xs muted" style={{ marginTop: 2 }}>
                Без НДС (идёт в сумму сделки)
              </div>
              <div className="row-wrap" style={{ marginTop: 12, gap: 14 }}>
                <span className="text-sm">
                  С НДС: <strong className="mono">{formatMoney(preview.totals.with_vat)}</strong>
                </span>
                <span className="text-xs muted">
                  Аванс 80%: <strong className="mono">{formatMoney(preview.totals.prepay_80)}</strong>
                </span>
                <span className="text-xs muted">
                  Доплата 20%: <strong className="mono">{formatMoney(preview.totals.rest_20)}</strong>
                </span>
              </div>
            </div>

            <div
              className="card card-pad"
              style={{
                background: 'var(--warning-soft)',
                borderColor: 'var(--warning-border)',
              }}
            >
              <div className="row-between">
                <span className="text-xs fw-600" style={{ color: 'var(--warning)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                  Внутренняя экономика (не попадает в КП)
                </span>
                <span className="badge success mono">
                  Маржа {preview.economics.margin_percent}%
                </span>
              </div>
              <div className="grid-3" style={{ marginTop: 12, gap: 10 }}>
                <div>
                  <div className="text-xs muted">Закупка</div>
                  <div className="mono fw-600" style={{ fontSize: 16 }}>
                    {formatMoney(preview.economics.purchase_rub)}
                  </div>
                </div>
                <div>
                  <div className="text-xs muted">Профит</div>
                  <div className="mono fw-600" style={{ fontSize: 16, color: 'var(--success)' }}>
                    {formatMoney(preview.economics.profit_rub)}
                  </div>
                </div>
                <div>
                  <div className="text-xs muted">Наценка</div>
                  <div className="mono fw-600" style={{ fontSize: 16 }}>
                    {preview.economics.markup_percent}%
                  </div>
                </div>
              </div>
              <div className="text-xs muted" style={{ marginTop: 10 }}>
                Экран: {formatMoney(preview.calc.screen_price)} · Каркас: {formatMoney(preview.calc.frame)} · Монтаж:{' '}
                {formatMoney(preview.calc.installation)} · Доставка: {formatMoney(preview.calc.delivery)}
              </div>
            </div>
          </div>

          <div className="kpi-grid" style={{ marginBottom: 0 }}>
            <div className="kpi-card">
              <div className="kpi-label">Разрешение</div>
              <div className="kpi-value mono" style={{ fontSize: 18 }}>
                {preview.calc.resolution[0]} × {preview.calc.resolution[1]} px
              </div>
              <div className="kpi-meta">{preview.calc.grid[0]} × {preview.calc.grid[1]} модулей</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Модули + ЗИП</div>
              <div className="kpi-value mono" style={{ fontSize: 18 }}>
                {preview.calc.modules_with_zip} шт
              </div>
              <div className="kpi-meta">
                {preview.calc.modules} осн. + {preview.calc.zip?.modules || 0} ЗИП
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">БП и приемные карты</div>
              <div className="kpi-value mono" style={{ fontSize: 18 }}>
                {preview.calc.psu_count} БП · {preview.calc.cards} карт
              </div>
              <div className="kpi-meta">
                ЗИП: +{preview.calc.zip?.psu || 0} БП, +{preview.calc.zip?.receiving_cards || 0} карт
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Контроллер</div>
              <div className="kpi-value" style={{ fontSize: 14, marginTop: 10 }}>
                {preview.calc.processor || '—'}
              </div>
              <div className="kpi-meta">{preview.calc.psu || ''}</div>
            </div>
          </div>

          {flags.length > 0 && (
            <div
              className="card card-pad"
              style={{
                background: 'var(--info-soft)',
                display: 'flex',
                gap: 10,
                alignItems: 'flex-start',
              }}
            >
              <AlertTriangle size={16} style={{ color: 'var(--info)', marginTop: 2, flexShrink: 0 }} />
              <div className="text-sm">
                <div className="fw-600" style={{ marginBottom: 4 }}>Примечания калькулятора</div>
                <ul style={{ margin: 0, paddingLeft: 18 }}>
                  {flags.map((f, idx) => (
                    <li key={idx}>{f}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          {bomList.length > 0 && (
            <div className="card">
              <div className="card-header">
                <div className="row" style={{ gap: 8 }}>
                  <Layers size={15} className="muted" />
                  <span className="card-title">Спецификация закупки (BOM)</span>
                </div>
                <span className="badge">{bomList.length} поз.</span>
              </div>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Позиция</th>
                      <th style={{ width: 90 }}>Кол-во</th>
                      <th style={{ width: 150, textAlign: 'right' }}>Сумма с НДС</th>
                    </tr>
                  </thead>
                  <tbody>
                    {bomList.map((row, idx) => (
                      <tr key={`${row.name}-${idx}`}>
                        <td>
                          <div className="fw-600">{row.name}</div>
                          {row.note && <div className="text-xs muted">{row.note}</div>}
                        </td>
                        <td className="mono">{row.qty}</td>
                        <td className="mono" style={{ textAlign: 'right', fontWeight: 600 }}>
                          {formatMoney(row.rub_sum)}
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
    </div>
  );
}
