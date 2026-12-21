import React, { useEffect, useRef, useState } from 'react';
import {
  Package,
  Plus,
  Search,
  AlertTriangle,
  Upload,
  ArrowLeftRight,
  History,
  Edit3,
} from 'lucide-react';
import { apiFetch, apiPatch, apiPost, getToken } from '@/api/client';
import type { Project, SKU, StockTransaction } from '@/types/crm';
import { formatDateTime, formatMoney, STOCK_TX_LABELS } from '@/utils/format';
import { Modal } from '@/components/Modal';
import { useToast } from '@/components/ToastProvider';

export function WarehousePage() {
  const toast = useToast();
  const [tab, setTab] = useState<'catalog' | 'history'>('catalog');
  const [skus, setSkus] = useState<SKU[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [transactions, setTransactions] = useState<StockTransaction[]>([]);
  const [query, setQuery] = useState('');
  const [lowOnly, setLowOnly] = useState(false);

  // SKU create/edit modal
  const [skuModalOpen, setSkuModalOpen] = useState(false);
  const [editingSku, setEditingSku] = useState<SKU | null>(null);
  const [skuForm, setSkuForm] = useState({
    code: '',
    name: '',
    category: 'module',
    unit: 'pcs',
    unit_cost: '0',
    minimum_stock: '0',
  });

  // Transaction modal
  const [txModalOpen, setTxModalOpen] = useState(false);
  const [txForm, setTxForm] = useState({
    sku_id: '',
    type: 'RECEIPT',
    quantity: '',
    project_id: '',
    reference: '',
    note: '',
  });

  const csvRef = useRef<HTMLInputElement>(null);

  async function load() {
    try {
      const params = new URLSearchParams();
      if (query.trim()) params.set('query', query.trim());
      if (lowOnly) params.set('low_stock', 'true');
      const [skuList, projList, txList] = await Promise.all([
        apiFetch<SKU[]>(`/inventory/skus${params.toString() ? `?${params}` : ''}`),
        apiFetch<Project[]>('/projects'),
        apiFetch<StockTransaction[]>('/inventory/transactions'),
      ]);
      setSkus(skuList);
      setProjects(projList);
      setTransactions(txList);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки склада');
    }
  }

  useEffect(() => {
    load();
  }, [query, lowOnly]);

  function openNewSku() {
    setEditingSku(null);
    setSkuForm({ code: '', name: '', category: 'module', unit: 'pcs', unit_cost: '0', minimum_stock: '0' });
    setSkuModalOpen(true);
  }

  function openEditSku(sku: SKU) {
    setEditingSku(sku);
    setSkuForm({
      code: sku.code,
      name: sku.name,
      category: sku.category,
      unit: sku.unit,
      unit_cost: String(sku.unit_cost),
      minimum_stock: String(sku.minimum_stock),
    });
    setSkuModalOpen(true);
  }

  async function saveSku(e: React.FormEvent) {
    e.preventDefault();
    try {
      const payload = {
        code: skuForm.code.trim(),
        name: skuForm.name.trim(),
        category: skuForm.category.trim(),
        unit: skuForm.unit.trim() || 'pcs',
        unit_cost: Number(skuForm.unit_cost || 0),
        minimum_stock: Number(skuForm.minimum_stock || 0),
      };
      if (editingSku) {
        await apiPatch(`/inventory/skus/${editingSku.id}`, payload);
        toast.success(`SKU ${payload.code} обновлён`);
      } else {
        await apiPost('/inventory/skus', payload);
        toast.success(`SKU ${payload.code} создан`);
      }
      setSkuModalOpen(false);
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка сохранения SKU');
    }
  }

  async function submitTx(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiPost('/inventory/transactions', {
        sku_id: txForm.sku_id,
        type: txForm.type,
        quantity: Number(txForm.quantity),
        project_id: txForm.project_id || null,
        reference: txForm.reference || null,
        note: txForm.note || null,
      });
      setTxModalOpen(false);
      setTxForm({ sku_id: '', type: 'RECEIPT', quantity: '', project_id: '', reference: '', note: '' });
      toast.success('Складская операция проведена');
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка проведения операции');
    }
  }

  async function importCsv(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch('/api/v1/inventory/import/csv', {
        method: 'POST',
        headers: { Authorization: `Bearer ${getToken()}` },
        body: fd,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Ошибка импорта CSV');
      toast.success(`CSV импортирован: создано ${data.created}, обновлено ${data.updated}`);
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка импорта CSV');
    } finally {
      if (csvRef.current) csvRef.current.value = '';
    }
  }

  const lowCount = skus.filter((s) => s.low_stock).length;
  const totalValue = skus.reduce(
    (sum, s) => sum + Number(s.quantity_on_hand || 0) * Number(s.unit_cost || 0),
    0,
  );
  const reservedCount = skus.filter((s) => Number(s.quantity_reserved) > 0).length;

  const skuById = new Map(skus.map((s) => [s.id, s]));
  const projectById = new Map(projects.map((p) => [p.id, p]));

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Склад и комплектующие</h1>
          <p className="page-subtitle">Учёт LED-модулей, БП, контроллеров, резервы под проекты и движения</p>
        </div>
        <div className="page-actions">
          <label className="btn btn-secondary" style={{ cursor: 'pointer' }}>
            <Upload size={14} /> Импорт CSV
            <input ref={csvRef} type="file" accept=".csv" onChange={importCsv} style={{ display: 'none' }} />
          </label>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => {
              setTxForm((prev) => ({ ...prev, sku_id: skus[0]?.id || '' }));
              setTxModalOpen(true);
            }}
          >
            <ArrowLeftRight size={14} /> Операция
          </button>
          <button type="button" className="btn btn-primary" onClick={openNewSku}>
            <Plus size={15} /> Добавить SKU
          </button>
        </div>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Всего позиций SKU</div>
          <div className="kpi-value">{skus.length}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Стоимость остатков</div>
          <div className="kpi-value">{formatMoney(totalValue, true)}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">В резерве под проекты</div>
          <div className="kpi-value">{reservedCount} <span style={{ fontSize: 13, fontWeight: 500 }} className="muted">поз.</span></div>
        </div>
        <div className="kpi-card clickable" onClick={() => setLowOnly((v) => !v)}>
          <div className="kpi-label">Ниже минимального остатка</div>
          <div className={`kpi-value ${lowCount > 0 ? 'danger' : 'success'}`}>{lowCount}</div>
        </div>
      </div>

      <div className="filter-bar">
        <div className="segmented">
          <button
            type="button"
            className={`segmented-btn ${tab === 'catalog' ? 'active' : ''}`}
            onClick={() => setTab('catalog')}
          >
            <Package /> Остатки
          </button>
          <button
            type="button"
            className={`segmented-btn ${tab === 'history' ? 'active' : ''}`}
            onClick={() => setTab('history')}
          >
            <History /> Журнал операций ({transactions.length})
          </button>
        </div>

        {tab === 'catalog' && (
          <>
            <div className="search-wrap">
              <Search />
              <input
                className="input"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Поиск по артикулу или названию..."
              />
            </div>
            <button
              type="button"
              className={`btn btn-sm ${lowOnly ? 'btn-danger' : 'btn-secondary'}`}
              onClick={() => setLowOnly((v) => !v)}
            >
              <AlertTriangle size={14} /> Только низкий остаток
            </button>
          </>
        )}
      </div>

      {tab === 'catalog' ? (
        <div className="card">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Код</th>
                  <th>Наименование</th>
                  <th>Категория</th>
                  <th style={{ textAlign: 'right' }}>На складе</th>
                  <th style={{ textAlign: 'right' }}>Резерв</th>
                  <th style={{ textAlign: 'right' }}>Доступно</th>
                  <th style={{ textAlign: 'right' }}>Мин.</th>
                  <th style={{ textAlign: 'right' }}>Цена ед.</th>
                  <th style={{ width: 90 }}></th>
                </tr>
              </thead>
              <tbody>
                {skus.map((sku) => (
                  <tr key={sku.id} className={sku.low_stock ? 'row-alert' : ''}>
                    <td className="mono fw-600">{sku.code}</td>
                    <td>
                      <div className="fw-600">{sku.name}</div>
                      {sku.low_stock && <span className="badge danger" style={{ marginTop: 2 }}>Низкий остаток</span>}
                    </td>
                    <td><span className="badge">{sku.category}</span></td>
                    <td className="mono" style={{ textAlign: 'right' }}>{sku.quantity_on_hand} {sku.unit}</td>
                    <td className="mono muted" style={{ textAlign: 'right' }}>{sku.quantity_reserved}</td>
                    <td className="mono fw-600" style={{ textAlign: 'right', color: sku.low_stock ? 'var(--danger)' : 'var(--success)' }}>
                      {sku.quantity_available}
                    </td>
                    <td className="mono muted" style={{ textAlign: 'right' }}>{sku.minimum_stock}</td>
                    <td className="mono" style={{ textAlign: 'right' }}>{formatMoney(sku.unit_cost)}</td>
                    <td>
                      <div className="row" style={{ gap: 4, justifyContent: 'flex-end' }}>
                        <button
                          type="button"
                          className="btn btn-ghost btn-icon sm"
                          onClick={() => {
                            setTxForm({ ...txForm, sku_id: sku.id });
                            setTxModalOpen(true);
                          }}
                          title="Провести операцию"
                        >
                          <ArrowLeftRight size={14} />
                        </button>
                        <button
                          type="button"
                          className="btn btn-ghost btn-icon sm"
                          onClick={() => openEditSku(sku)}
                          title="Редактировать SKU"
                        >
                          <Edit3 size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {skus.length === 0 && (
                  <tr>
                    <td colSpan={9} className="muted" style={{ textAlign: 'center', padding: 36 }}>
                      Складской каталог пуст — добавьте SKU или загрузите CSV
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="card">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Дата</th>
                  <th>Операция</th>
                  <th>SKU</th>
                  <th style={{ textAlign: 'right' }}>Кол-во</th>
                  <th>Проект</th>
                  <th>Комментарий</th>
                </tr>
              </thead>
              <tbody>
                {transactions.map((tx) => {
                  const sku = skuById.get(tx.sku_id);
                  const proj = tx.project_id ? projectById.get(tx.project_id) : null;
                  return (
                    <tr key={tx.id}>
                      <td className="mono text-xs muted">{formatDateTime(tx.created_at)}</td>
                      <td>
                        <span className={`badge ${tx.type === 'RECEIPT' || tx.type === 'RETURN' ? 'success' : tx.type === 'WRITE_OFF' ? 'danger' : 'accent'}`}>
                          {STOCK_TX_LABELS[tx.type] || tx.type}
                        </span>
                      </td>
                      <td className="fw-600">{sku ? `${sku.code} — ${sku.name}` : tx.sku_id}</td>
                      <td className="mono fw-600" style={{ textAlign: 'right' }}>{tx.quantity}</td>
                      <td className="text-sm">{proj ? proj.name : '—'}</td>
                      <td className="text-sm muted">{tx.note || tx.reference || '—'}</td>
                    </tr>
                  );
                })}
                {transactions.length === 0 && (
                  <tr>
                    <td colSpan={6} className="muted" style={{ textAlign: 'center', padding: 36 }}>
                      Операций со складом пока не было
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* SKU Create / Edit Modal */}
      <Modal
        open={skuModalOpen}
        onClose={() => setSkuModalOpen(false)}
        title={editingSku ? `Редактировать SKU ${editingSku.code}` : 'Новый SKU в каталоге'}
      >
        <form onSubmit={saveSku} className="stack">
          <div className="grid-2">
            <label className="field">
              <span className="field-label">Артикул (код) *</span>
              <input
                className="input mono"
                required
                disabled={Boolean(editingSku)}
                value={skuForm.code}
                onChange={(e) => setSkuForm({ ...skuForm, code: e.target.value })}
                placeholder="MOD-P2.5-IN"
              />
            </label>
            <label className="field">
              <span className="field-label">Категория *</span>
              <select
                className="select"
                value={skuForm.category}
                onChange={(e) => setSkuForm({ ...skuForm, category: e.target.value })}
              >
                <option value="module">LED-модуль</option>
                <option value="cabinet">Кабинет</option>
                <option value="psu">Блок питания</option>
                <option value="controller">Контроллер / карта</option>
                <option value="frame">Металлоконструкция</option>
                <option value="cable">Кабель / коммутация</option>
                <option value="general">Прочее</option>
              </select>
            </label>
          </div>
          <label className="field">
            <span className="field-label">Наименование *</span>
            <input
              className="input"
              required
              minLength={2}
              value={skuForm.name}
              onChange={(e) => setSkuForm({ ...skuForm, name: e.target.value })}
              placeholder="Модуль P2.5 интерьерный 320×160 3840 Гц"
            />
          </label>
          <div className="grid-3">
            <label className="field">
              <span className="field-label">Ед. изм.</span>
              <input
                className="input"
                value={skuForm.unit}
                onChange={(e) => setSkuForm({ ...skuForm, unit: e.target.value })}
                placeholder="шт"
              />
            </label>
            <label className="field">
              <span className="field-label">Себестоимость, ₽</span>
              <input
                type="number"
                step="0.01"
                min="0"
                className="input mono"
                value={skuForm.unit_cost}
                onChange={(e) => setSkuForm({ ...skuForm, unit_cost: e.target.value })}
              />
            </label>
            <label className="field">
              <span className="field-label">Мин. остаток</span>
              <input
                type="number"
                step="0.001"
                min="0"
                className="input mono"
                value={skuForm.minimum_stock}
                onChange={(e) => setSkuForm({ ...skuForm, minimum_stock: e.target.value })}
              />
            </label>
          </div>
          <div className="row" style={{ justifyContent: 'flex-end', marginTop: 6 }}>
            <button type="button" className="btn btn-secondary" onClick={() => setSkuModalOpen(false)}>
              Отмена
            </button>
            <button type="submit" className="btn btn-primary">Сохранить</button>
          </div>
        </form>
      </Modal>

      {/* Stock Transaction Modal */}
      <Modal
        open={txModalOpen}
        onClose={() => setTxModalOpen(false)}
        title="Складская операция"
        subtitle="Приход, выдача, резерв под проект, возврат или списание"
      >
        <form onSubmit={submitTx} className="stack">
          <label className="field">
            <span className="field-label">SKU *</span>
            <select
              className="select"
              required
              value={txForm.sku_id}
              onChange={(e) => setTxForm({ ...txForm, sku_id: e.target.value })}
            >
              <option value="">Выберите позицию...</option>
              {skus.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} — {s.name} (доступно: {s.quantity_available})
                </option>
              ))}
            </select>
          </label>
          <div className="grid-2">
            <label className="field">
              <span className="field-label">Тип операции *</span>
              <select
                className="select"
                value={txForm.type}
                onChange={(e) => setTxForm({ ...txForm, type: e.target.value })}
              >
                {Object.entries(STOCK_TX_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field-label">Количество *</span>
              <input
                type="number"
                step="0.001"
                min="0.001"
                required
                className="input mono"
                value={txForm.quantity}
                onChange={(e) => setTxForm({ ...txForm, quantity: e.target.value })}
              />
            </label>
          </div>
          <label className="field">
            <span className="field-label">Проект (для резерва/выдачи)</span>
            <select
              className="select"
              value={txForm.project_id}
              onChange={(e) => setTxForm({ ...txForm, project_id: e.target.value })}
            >
              <option value="">Не привязан</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="field-label">Комментарий / документ</span>
            <input
              className="input"
              value={txForm.note}
              onChange={(e) => setTxForm({ ...txForm, note: e.target.value })}
              placeholder="Поставка от поставщика, накладная №..."
            />
          </label>
          <div className="row" style={{ justifyContent: 'flex-end', marginTop: 6 }}>
            <button type="button" className="btn btn-secondary" onClick={() => setTxModalOpen(false)}>
              Отмена
            </button>
            <button type="submit" className="btn btn-primary">Провести</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
