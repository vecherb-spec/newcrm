import React, { useEffect, useRef, useState } from 'react';
import {
  Sliders,
  Tag,
  Building2,
  Users,
  Key,
  Upload,
  Plus,
  Trash2,
  ArrowUp,
  ArrowDown,
  Save,
  Copy,
  FileSpreadsheet,
} from 'lucide-react';
import { apiDelete, apiFetch, apiPatch, apiPost, apiPut, getToken } from '@/api/client';
import type { ApiToken, LegalEntity, PipelineStage, User, UserRole } from '@/types/crm';
import { ROLE_LABELS } from '@/utils/format';
import { Modal } from '@/components/Modal';
import { useToast } from '@/components/ToastProvider';

interface SettingsPageProps {
  stages: PipelineStage[];
  users: User[];
  defaultMarkup: number;
  onRefreshCore: () => Promise<void>;
}

type SettingsTab = 'stages' | 'catalog' | 'entities' | 'team' | 'import';

export function SettingsPage({ stages, users, defaultMarkup, onRefreshCore }: SettingsPageProps) {
  const toast = useToast();
  const [tab, setTab] = useState<SettingsTab>('stages');

  // Stages & markup
  const [localStages, setLocalStages] = useState<PipelineStage[]>(stages);
  const [markup, setMarkup] = useState(defaultMarkup);
  const [newStageModal, setNewStageModal] = useState(false);
  const [newStage, setNewStage] = useState({ code: '', name: '' });

  // Catalog p10
  const [catalogSummary, setCatalogSummary] = useState<{
    modules?: number;
    history?: { id: string; replaced_at: string; source_filename: string; rows: number }[];
  } | null>(null);
  const [catalogQuery, setCatalogQuery] = useState('');
  const [catalogItems, setCatalogItems] = useState<{ name: string; usd: number }[]>([]);
  const catalogFileRef = useRef<HTMLInputElement>(null);

  // Legal Entities
  const [entities, setEntities] = useState<LegalEntity[]>([]);
  const [entityModal, setEntityModal] = useState(false);
  const [editingEntity, setEditingEntity] = useState<LegalEntity | null>(null);
  const [entityForm, setEntityForm] = useState({
    code: '',
    name: '',
    full_name: '',
    inn: '',
    kpp: '',
    ogrn: '',
    address: '',
    bank_name: '',
    bank_account: '',
    bank_corr_account: '',
    bik: '',
    phone: '',
    email: '',
    director_name: '',
    director_title: '',
    is_default: false,
  });

  // Team & Tokens
  const [tokens, setTokens] = useState<ApiToken[]>([]);
  const [newUserModal, setNewUserModal] = useState(false);
  const [newUser, setNewUser] = useState({
    full_name: '',
    email: '',
    password: '',
    role: 'SALES' as UserRole,
  });
  const [newTokenName, setNewTokenName] = useState('');
  const [revealedToken, setRevealedToken] = useState('');

  // amoCRM Import
  const [amoJson, setAmoJson] = useState('');
  const [amoResult, setAmoResult] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    setLocalStages(stages);
  }, [stages]);

  useEffect(() => {
    setMarkup(defaultMarkup);
  }, [defaultMarkup]);

  async function loadCatalog(q = catalogQuery) {
    try {
      const data = await apiFetch<{ summary: typeof catalogSummary; items: { name: string; usd: number }[] }>(
        `/kp/catalog${q ? `?q=${encodeURIComponent(q)}` : ''}`,
      );
      setCatalogSummary(data.summary);
      setCatalogItems(data.items || []);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки прайса');
    }
  }

  async function loadEntities() {
    try {
      setEntities(await apiFetch<LegalEntity[]>('/settings/legal-entities'));
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки юрлиц');
    }
  }

  async function loadTokens() {
    try {
      setTokens(await apiFetch<ApiToken[]>('/auth/api-tokens'));
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки токенов');
    }
  }

  useEffect(() => {
    if (tab === 'catalog') loadCatalog();
    if (tab === 'entities') loadEntities();
    if (tab === 'team') loadTokens();
  }, [tab]);

  // --- Stage Handlers ---
  async function saveStageName(st: PipelineStage) {
    try {
      await apiPatch(`/leads/stages/${st.code}`, { name: st.name });
      toast.success(`Этап «${st.name}» сохранён`);
      await onRefreshCore();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка сохранения этапа');
    }
  }

  async function moveStage(idx: number, dir: -1 | 1) {
    const target = idx + dir;
    if (target < 0 || target >= localStages.length) return;
    const copy = [...localStages];
    const [moved] = copy.splice(idx, 1);
    copy.splice(target, 0, moved);
    setLocalStages(copy);
    try {
      await apiPut('/leads/stages/reorder', { codes: copy.map((s) => s.code) });
      toast.success('Порядок этапов обновлён');
      await onRefreshCore();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка сортировки');
    }
  }

  async function createStage(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiPost('/leads/stages', {
        code: newStage.code.trim().toUpperCase(),
        name: newStage.name.trim(),
        sort_order: (localStages.length + 1) * 10,
      });
      setNewStageModal(false);
      setNewStage({ code: '', name: '' });
      toast.success('Этап добавлен');
      await onRefreshCore();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания этапа');
    }
  }

  async function deleteStage(code: string) {
    if (!window.confirm(`Удалить этап ${code}?`)) return;
    try {
      await apiDelete(`/leads/stages/${code}`);
      toast.success('Этап удалён');
      await onRefreshCore();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Нельзя удалить этап');
    }
  }

  async function saveMarkup(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiPatch('/leads/pricing-settings', { default_markup_coefficient: Number(markup) });
      toast.success('Коэффициент наценки сохранён');
      await onRefreshCore();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка сохранения наценки');
    }
  }

  // --- Catalog Handlers ---
  async function saveCatalogItem(item: { name: string; usd: number }) {
    try {
      await apiPatch('/kp/catalog', { name: item.name, usd: Number(item.usd) });
      toast.success(`Цена «${item.name}» обновлена`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка обновления цены');
    }
  }

  async function uploadCatalogFile(e: React.FormEvent) {
    e.preventDefault();
    const file = catalogFileRef.current?.files?.[0];
    if (!file) {
      toast.error('Выберите файл .xlsx или .json');
      return;
    }
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch('/api/v1/kp/catalog/import', {
        method: 'POST',
        headers: { Authorization: `Bearer ${getToken()}` },
        body: fd,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Ошибка импорта прайса');
      if (catalogFileRef.current) catalogFileRef.current.value = '';
      toast.success(data.message || 'Прайс p10 обновлён');
      await loadCatalog();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки прайса');
    }
  }

  // --- Legal Entity Handlers ---
  function openEntityModal(entity: LegalEntity | null) {
    setEditingEntity(entity);
    if (entity) {
      setEntityForm({
        code: entity.code || '',
        name: entity.name || '',
        full_name: entity.full_name || '',
        inn: entity.inn || '',
        kpp: entity.kpp || '',
        ogrn: entity.ogrn || '',
        address: entity.address || '',
        bank_name: entity.bank_name || '',
        bank_account: entity.bank_account || '',
        bank_corr_account: entity.bank_corr_account || '',
        bik: entity.bik || '',
        phone: entity.phone || '',
        email: entity.email || '',
        director_name: entity.director_name || '',
        director_title: entity.director_title || '',
        is_default: entity.is_default,
      });
    } else {
      setEntityForm({
        code: '',
        name: '',
        full_name: '',
        inn: '',
        kpp: '',
        ogrn: '',
        address: '',
        bank_name: '',
        bank_account: '',
        bank_corr_account: '',
        bik: '',
        phone: '',
        email: '',
        director_name: '',
        director_title: '',
        is_default: false,
      });
    }
    setEntityModal(true);
  }

  async function saveEntity(e: React.FormEvent) {
    e.preventDefault();
    try {
      if (editingEntity) {
        await apiPatch(`/settings/legal-entities/${editingEntity.id}`, entityForm);
        toast.success('Реквизиты юрлица обновлены');
      } else {
        await apiPost('/settings/legal-entities', entityForm);
        toast.success('Юрлицо добавлено');
      }
      setEntityModal(false);
      await loadEntities();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка сохранения юрлица');
    }
  }

  async function removeEntity(id: string) {
    if (!window.confirm('Удалить юридическое лицо?')) return;
    try {
      await apiDelete(`/settings/legal-entities/${id}`);
      toast.success('Юрлицо удалено');
      await loadEntities();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка удаления');
    }
  }

  // --- Team & Tokens Handlers ---
  async function createUser(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiPost('/auth/users', newUser);
      setNewUserModal(false);
      setNewUser({ full_name: '', email: '', password: '', role: 'SALES' });
      toast.success('Сотрудник добавлен');
      await onRefreshCore();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания пользователя');
    }
  }

  async function toggleUserActive(u: User) {
    try {
      await apiPatch(`/auth/users/${u.id}`, { is_active: !u.is_active });
      toast.success(u.is_active ? 'Доступ отключён' : 'Доступ включён');
      await onRefreshCore();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка изменения статуса');
    }
  }

  async function updateUserRole(u: User, role: UserRole) {
    try {
      await apiPatch(`/auth/users/${u.id}`, { role });
      toast.success('Роль обновлена');
      await onRefreshCore();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка изменения роли');
    }
  }

  async function createApiToken(e: React.FormEvent) {
    e.preventDefault();
    if (!newTokenName.trim()) return;
    try {
      const created = await apiPost<ApiToken>('/auth/api-tokens', { name: newTokenName.trim() });
      setNewTokenName('');
      setRevealedToken(created.token || '');
      toast.success('Сервисный токен создан — скопируйте его сейчас');
      await loadTokens();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания токена');
    }
  }

  async function revokeToken(id: string) {
    if (!window.confirm('Отозвать API-токен?')) return;
    try {
      await apiDelete(`/auth/api-tokens/${id}`);
      toast.success('Токен отозван');
      await loadTokens();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка отзыва');
    }
  }

  // --- amoCRM Import ---
  async function runAmoImport(dryRun: boolean) {
    try {
      const parsed = JSON.parse(amoJson);
      const list = Array.isArray(parsed) ? parsed : [parsed];
      const res = await apiPost<Record<string, unknown>>(
        `/imports/amo/deals?dry_run=${dryRun ? 'true' : 'false'}`,
        list,
      );
      setAmoResult(res);
      toast.success(dryRun ? 'Проверка завершена (dry-run)' : 'Импорт из amoCRM выполнен');
      if (!dryRun) await onRefreshCore();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Проверьте формат JSON');
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Настройки системы</h1>
          <p className="page-subtitle">Воронка продаж, прайс комплектующих p10, юрлица, сотрудники и интеграции</p>
        </div>
      </div>

      <div className="tabs" style={{ marginBottom: 20 }}>
        {[
          { id: 'stages' as SettingsTab, label: 'Этапы воронки', icon: <Sliders /> },
          { id: 'catalog' as SettingsTab, label: 'Прайс p10', icon: <Tag /> },
          { id: 'entities' as SettingsTab, label: 'Юридические лица', icon: <Building2 /> },
          { id: 'team' as SettingsTab, label: 'Команда и API', icon: <Users /> },
          { id: 'import' as SettingsTab, label: 'Импорт amoCRM', icon: <Upload /> },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            className={`tab-btn ${tab === t.id ? 'active' : ''}`}
            onClick={() => setTab(t.id)}
          >
            {t.icon} {t.label}
          </button>
        ))}
      </div>

      {/* TAB 1: STAGES */}
      {tab === 'stages' && (
        <div className="split-2">
          <div className="card">
            <div className="card-header">
              <span className="card-title">Этапы воронки сделок</span>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => setNewStageModal(true)}>
                <Plus size={14} /> Добавить этап
              </button>
            </div>
            <div className="card-pad stack" style={{ gap: 8 }}>
              {localStages.map((st, idx) => (
                <div
                  key={st.code}
                  className="row"
                  style={{
                    padding: '8px 10px',
                    borderRadius: 9,
                    background: 'var(--bg-subtle)',
                    border: '1px solid var(--border-subtle)',
                  }}
                >
                  <span className="mono text-xs muted" style={{ width: 22 }}>{idx + 1}</span>
                  <input
                    className="input sm"
                    style={{ flex: 1 }}
                    value={st.name}
                    onChange={(e) => {
                      const val = e.target.value;
                      setLocalStages((prev) =>
                        prev.map((item) => (item.code === st.code ? { ...item, name: val } : item)),
                      );
                    }}
                  />
                  <span className="badge mono">{st.code}</span>
                  <button type="button" className="btn btn-ghost btn-icon sm" onClick={() => moveStage(idx, -1)} disabled={idx === 0}>
                    <ArrowUp size={14} />
                  </button>
                  <button type="button" className="btn btn-ghost btn-icon sm" onClick={() => moveStage(idx, 1)} disabled={idx === localStages.length - 1}>
                    <ArrowDown size={14} />
                  </button>
                  <button type="button" className="btn btn-secondary btn-xs" onClick={() => saveStageName(st)}>
                    <Save size={13} />
                  </button>
                  {!st.is_won && !st.is_lost && (
                    <button
                      type="button"
                      className="btn btn-ghost btn-icon sm"
                      style={{ color: 'var(--danger)' }}
                      onClick={() => deleteStage(st.code)}
                    >
                      <Trash2 size={14} />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="card card-pad" style={{ alignSelf: 'start' }}>
            <h3 style={{ fontSize: 15, fontWeight: 700 }}>Наценка по умолчанию</h3>
            <p className="text-xs muted" style={{ marginTop: 4 }}>
              Используется для новых сделок в карточке (internal.markup_coefficient)
            </p>
            <form onSubmit={saveMarkup} className="row" style={{ marginTop: 14, gap: 10 }}>
              <input
                type="number"
                step="0.01"
                min="0.01"
                className="input mono"
                value={markup}
                onChange={(e) => setMarkup(Number(e.target.value))}
              />
              <button type="submit" className="btn btn-primary">Сохранить</button>
            </form>
          </div>
        </div>
      )}

      {/* TAB 2: CATALOG P10 */}
      {tab === 'catalog' && (
        <div className="split-2">
          <div className="card card-pad stack">
            <div className="row-between">
              <div>
                <h3 style={{ fontSize: 15, fontWeight: 700 }}>Поиск и ручная правка прайса</h3>
                <p className="text-xs muted">
                  Активных модулей в каталоге: {catalogSummary?.modules ?? '—'}
                </p>
              </div>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                loadCatalog(catalogQuery);
              }}
              className="row"
            >
              <input
                className="input"
                value={catalogQuery}
                onChange={(e) => setCatalogQuery(e.target.value)}
                placeholder="Например: P2.5, Novastar, Блок питания..."
              />
              <button type="submit" className="btn btn-primary">Найти</button>
            </form>

            <div className="stack" style={{ gap: 6 }}>
              {catalogItems.map((item) => (
                <div
                  key={item.name}
                  className="row"
                  style={{
                    padding: '8px 10px',
                    borderRadius: 8,
                    background: 'var(--bg-subtle)',
                    border: '1px solid var(--border-subtle)',
                  }}
                >
                  <span className="text-sm" style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {item.name}
                  </span>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    className="input sm mono"
                    style={{ width: 96 }}
                    value={item.usd}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      setCatalogItems((prev) =>
                        prev.map((x) => (x.name === item.name ? { ...x, usd: val } : x)),
                      );
                    }}
                  />
                  <span className="text-xs muted">USD</span>
                  <button type="button" className="btn btn-secondary btn-xs" onClick={() => saveCatalogItem(item)}>
                    Сохранить
                  </button>
                </div>
              ))}
              {catalogItems.length === 0 && (
                <p className="text-sm muted">Введите запрос, чтобы найти и отредактировать позиции каталога</p>
              )}
            </div>
          </div>

          <div className="stack" style={{ gap: 14 }}>
            <form onSubmit={uploadCatalogFile} className="card card-pad stack">
              <div className="row" style={{ gap: 8 }}>
                <FileSpreadsheet size={18} style={{ color: 'var(--success)' }} />
                <h3 style={{ fontSize: 15, fontWeight: 700 }}>Загрузить прайс p10 (.xlsx / .json)</h3>
              </div>
              <p className="text-xs muted">
                Формат xlsx: строка 3 — шапка «№», «Товары (работы, услуги)», «Кол-во», «Ед», «Цена, $ (USD)».
                Загрузка заменяет активный прайс и сохраняет предыдущий в истории.
              </p>
              <input ref={catalogFileRef} type="file" accept=".xlsx,.json" className="text-sm" />
              <button type="submit" className="btn btn-primary" style={{ alignSelf: 'flex-start' }}>
                <Upload size={14} /> Заменить прайс
              </button>
            </form>

            {catalogSummary?.history && catalogSummary.history.length > 0 && (
              <div className="card card-pad">
                <h3 style={{ fontSize: 14, fontWeight: 600, marginBottom: 8 }}>История загрузок</h3>
                <div className="stack" style={{ gap: 6 }}>
                  {catalogSummary.history.map((h) => (
                    <div key={h.id} className="text-xs muted mono">
                      {h.replaced_at} · {h.source_filename} · {h.rows} поз.
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: LEGAL ENTITIES */}
      {tab === 'entities' && (
        <div className="stack" style={{ gap: 14 }}>
          <div className="row-between">
            <p className="text-sm muted">Реквизиты компаний для подстановки в договоры, счета и спецификации</p>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => openEntityModal(null)}>
              <Plus size={14} /> Добавить юрлицо
            </button>
          </div>
          <div className="grid-2">
            {entities.map((ent) => (
              <div key={ent.id} className="card card-pad stack" style={{ gap: 8 }}>
                <div className="row-between">
                  <div>
                    <div className="row" style={{ gap: 6 }}>
                      <span className="fw-600">{ent.name}</span>
                      {ent.is_default && <span className="badge success">По умолчанию</span>}
                    </div>
                    <div className="text-xs muted">{ent.full_name}</div>
                  </div>
                  <div className="row" style={{ gap: 4 }}>
                    <button type="button" className="btn btn-secondary btn-xs" onClick={() => openEntityModal(ent)}>
                      Изменить
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost btn-icon sm"
                      style={{ color: 'var(--danger)' }}
                      onClick={() => removeEntity(ent.id)}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
                <div className="text-xs muted mono">
                  ИНН {ent.inn} {ent.kpp ? `· КПП ${ent.kpp}` : ''} {ent.ogrn ? `· ОГРН ${ent.ogrn}` : ''}
                </div>
                {ent.address && <div className="text-xs muted">{ent.address}</div>}
                {ent.bank_name && (
                  <div className="text-xs muted">
                    {ent.bank_name} · БИК {ent.bik || '—'} · р/с {ent.bank_account || '—'}
                  </div>
                )}
                {ent.director_name && (
                  <div className="text-xs muted">
                    {ent.director_title || 'Руководитель'}: {ent.director_name}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 4: TEAM & API TOKENS */}
      {tab === 'team' && (
        <div className="stack" style={{ gap: 18 }}>
          <div className="card">
            <div className="card-header">
              <span className="card-title">Сотрудники ({users.length})</span>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => setNewUserModal(true)}>
                <Plus size={14} /> Добавить сотрудника
              </button>
            </div>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Имя</th>
                    <th>Email</th>
                    <th>Роль</th>
                    <th>Статус</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="fw-600">{u.full_name}</td>
                      <td className="mono text-xs">{u.email}</td>
                      <td>
                        <select
                          className="select sm"
                          style={{ width: 170 }}
                          value={u.role}
                          onChange={(e) => updateUserRole(u, e.target.value as UserRole)}
                        >
                          {Object.entries(ROLE_LABELS).map(([k, v]) => (
                            <option key={k} value={k}>{v}</option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <button
                          type="button"
                          className={`btn btn-xs ${u.is_active ? 'btn-secondary' : 'btn-danger'}`}
                          onClick={() => toggleUserActive(u)}
                        >
                          {u.is_active ? 'Активен' : 'Отключён'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card card-pad stack">
            <div className="row" style={{ gap: 8 }}>
              <Key size={16} style={{ color: 'var(--accent)' }} />
              <h3 style={{ fontSize: 15, fontWeight: 700 }}>Сервисные API-токены (svc_...)</h3>
            </div>
            <form onSubmit={createApiToken} className="row">
              <input
                className="input"
                required
                minLength={2}
                value={newTokenName}
                onChange={(e) => setNewTokenName(e.target.value)}
                placeholder="Название интеграции (например, Бот склада)"
              />
              <button type="submit" className="btn btn-primary">Выпустить токен</button>
            </form>

            {revealedToken && (
              <div
                style={{
                  padding: '10px 12px',
                  borderRadius: 8,
                  background: 'var(--success-soft)',
                  border: '1px solid var(--success-border)',
                }}
                className="row-between"
              >
                <div>
                  <div className="text-xs fw-600" style={{ color: 'var(--success)' }}>
                    Скопируйте токен сейчас — повторно он показан не будет:
                  </div>
                  <code className="mono text-xs">{revealedToken}</code>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-xs"
                  onClick={() => {
                    navigator.clipboard.writeText(revealedToken);
                    toast.success('Скопировано в буфер');
                  }}
                >
                  <Copy size={13} /> Копировать
                </button>
              </div>
            )}

            <div className="stack" style={{ gap: 6 }}>
              {tokens.map((t) => (
                <div
                  key={t.id}
                  className="row-between"
                  style={{ padding: '8px 12px', borderRadius: 8, background: 'var(--bg-subtle)' }}
                >
                  <span className="fw-600 text-sm">{t.name}</span>
                  <button type="button" className="btn btn-danger btn-xs" onClick={() => revokeToken(t.id)}>
                    Отозвать
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 5: AMOCRM IMPORT */}
      {tab === 'import' && (
        <div className="card card-pad stack">
          <h3 style={{ fontSize: 15, fontWeight: 700 }}>Импорт сделок из amoCRM (JSON)</h3>
          <p className="text-xs muted">
            Вставьте JSON-массив сделок формата AmoImportDeal. Сначала можно выполнить Dry-run без записи в базу.
          </p>
          <textarea
            className="textarea mono text-xs"
            rows={10}
            value={amoJson}
            onChange={(e) => setAmoJson(e.target.value)}
            placeholder='[{"title": "Экран 3×2 м", "amount": 650000, "stage": "NEW_LEAD", "contact": {"name": "Иван", "phone": "+79991112233"}}]'
          />
          <div className="row">
            <button type="button" className="btn btn-secondary" onClick={() => runAmoImport(true)} disabled={!amoJson.trim()}>
              Проверить (Dry-run)
            </button>
            <button type="button" className="btn btn-primary" onClick={() => runAmoImport(false)} disabled={!amoJson.trim()}>
              Импортировать в CRM
            </button>
          </div>
          {amoResult && (
            <pre
              className="mono text-xs"
              style={{
                padding: 12,
                borderRadius: 8,
                background: 'var(--bg-subtle)',
                overflowX: 'auto',
              }}
            >
              {JSON.stringify(amoResult, null, 2)}
            </pre>
          )}
        </div>
      )}

      {/* Modals */}
      <Modal open={newStageModal} onClose={() => setNewStageModal(false)} title="Новый этап воронки">
        <form onSubmit={createStage} className="stack">
          <label className="field">
            <span className="field-label">Системный код (ЛАТИНИЦА_CAPS) *</span>
            <input
              className="input mono"
              required
              pattern="^[A-Z][A-Z0-9_]*$"
              value={newStage.code}
              onChange={(e) => setNewStage({ ...newStage, code: e.target.value.toUpperCase() })}
              placeholder="DESIGN_APPROVAL"
            />
          </label>
          <label className="field">
            <span className="field-label">Отображаемое название *</span>
            <input
              className="input"
              required
              minLength={2}
              value={newStage.name}
              onChange={(e) => setNewStage({ ...newStage, name: e.target.value })}
              placeholder="Согласование макета"
            />
          </label>
          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setNewStageModal(false)}>Отмена</button>
            <button type="submit" className="btn btn-primary">Создать</button>
          </div>
        </form>
      </Modal>

      <Modal
        open={entityModal}
        onClose={() => setEntityModal(false)}
        title={editingEntity ? `Редактировать: ${editingEntity.name}` : 'Новое юридическое лицо'}
        size="lg"
      >
        <form onSubmit={saveEntity} className="stack">
          <div className="grid-3">
            <label className="field">
              <span className="field-label">Код *</span>
              <input className="input mono" required disabled={Boolean(editingEntity)} value={entityForm.code} onChange={(e) => setEntityForm({ ...entityForm, code: e.target.value })} placeholder="ooo_medialive" />
            </label>
            <label className="field">
              <span className="field-label">Краткое название *</span>
              <input className="input" required value={entityForm.name} onChange={(e) => setEntityForm({ ...entityForm, name: e.target.value })} placeholder="ООО «МЕДИАЛАЙВ»" />
            </label>
            <label className="field">
              <span className="field-label">ИНН *</span>
              <input className="input mono" required value={entityForm.inn} onChange={(e) => setEntityForm({ ...entityForm, inn: e.target.value })} />
            </label>
          </div>
          <label className="field">
            <span className="field-label">Полное наименование *</span>
            <input className="input" required value={entityForm.full_name} onChange={(e) => setEntityForm({ ...entityForm, full_name: e.target.value })} />
          </label>
          <div className="grid-2">
            <label className="field">
              <span className="field-label">КПП</span>
              <input className="input mono" value={entityForm.kpp} onChange={(e) => setEntityForm({ ...entityForm, kpp: e.target.value })} />
            </label>
            <label className="field">
              <span className="field-label">ОГРН</span>
              <input className="input mono" value={entityForm.ogrn} onChange={(e) => setEntityForm({ ...entityForm, ogrn: e.target.value })} />
            </label>
          </div>
          <label className="field">
            <span className="field-label">Юридический адрес</span>
            <input className="input" value={entityForm.address} onChange={(e) => setEntityForm({ ...entityForm, address: e.target.value })} />
          </label>
          <div className="grid-2">
            <label className="field">
              <span className="field-label">Банк</span>
              <input className="input" value={entityForm.bank_name} onChange={(e) => setEntityForm({ ...entityForm, bank_name: e.target.value })} />
            </label>
            <label className="field">
              <span className="field-label">БИК</span>
              <input className="input mono" value={entityForm.bik} onChange={(e) => setEntityForm({ ...entityForm, bik: e.target.value })} />
            </label>
            <label className="field">
              <span className="field-label">Расчётный счёт</span>
              <input className="input mono" value={entityForm.bank_account} onChange={(e) => setEntityForm({ ...entityForm, bank_account: e.target.value })} />
            </label>
            <label className="field">
              <span className="field-label">Корр. счёт</span>
              <input className="input mono" value={entityForm.bank_corr_account} onChange={(e) => setEntityForm({ ...entityForm, bank_corr_account: e.target.value })} />
            </label>
            <label className="field">
              <span className="field-label">Руководитель (ФИО)</span>
              <input className="input" value={entityForm.director_name} onChange={(e) => setEntityForm({ ...entityForm, director_name: e.target.value })} />
            </label>
            <label className="field">
              <span className="field-label">Должность руководителя</span>
              <input className="input" value={entityForm.director_title} onChange={(e) => setEntityForm({ ...entityForm, director_title: e.target.value })} placeholder="Генеральный директор" />
            </label>
          </div>
          <label className="row text-sm" style={{ gap: 8 }}>
            <input type="checkbox" checked={entityForm.is_default} onChange={(e) => setEntityForm({ ...entityForm, is_default: e.target.checked })} />
            Использовать по умолчанию в документах
          </label>
          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setEntityModal(false)}>Отмена</button>
            <button type="submit" className="btn btn-primary">Сохранить</button>
          </div>
        </form>
      </Modal>

      <Modal open={newUserModal} onClose={() => setNewUserModal(false)} title="Добавить сотрудника">
        <form onSubmit={createUser} className="stack">
          <label className="field">
            <span className="field-label">Имя и фамилия *</span>
            <input className="input" required minLength={2} value={newUser.full_name} onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })} />
          </label>
          <label className="field">
            <span className="field-label">Email *</span>
            <input type="email" className="input" required value={newUser.email} onChange={(e) => setNewUser({ ...newUser, email: e.target.value })} />
          </label>
          <div className="grid-2">
            <label className="field">
              <span className="field-label">Пароль (от 12 символов) *</span>
              <input type="password" className="input" required minLength={12} value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} />
            </label>
            <label className="field">
              <span className="field-label">Роль</span>
              <select className="select" value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value as UserRole })}>
                {Object.entries(ROLE_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setNewUserModal(false)}>Отмена</button>
            <button type="submit" className="btn btn-primary">Создать</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
