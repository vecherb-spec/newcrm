import React, { useEffect, useState } from 'react';
import {
  FileText,
  Plus,
  Search,
  FileDown,
  Upload,
  Copy,
  CheckCircle2,
} from 'lucide-react';
import { apiDownload, apiFetch, apiPatch, apiPost, getToken } from '@/api/client';
import type { GeneratedDocument, Lead, OfficeTemplateItem, Project, User } from '@/types/crm';
import { DOC_STATUS_LABELS, DOC_TYPE_LABELS, formatMoney } from '@/utils/format';
import { Modal } from '@/components/Modal';
import { useToast } from '@/components/ToastProvider';

interface DocumentsPageProps {
  leads: Lead[];
  currentUser: User;
}

export function DocumentsPage({ leads, currentUser }: DocumentsPageProps) {
  const toast = useToast();
  const [tab, setTab] = useState<'registry' | 'blanks'>('registry');
  const [docs, setDocs] = useState<GeneratedDocument[]>([]);
  const [blanks, setBlanks] = useState<OfficeTemplateItem[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [query, setQuery] = useState('');
  const [blankLeadId, setBlankLeadId] = useState('');

  // Generate Modal
  const [genOpen, setGenOpen] = useState(false);
  const [genForm, setGenForm] = useState({
    doc_type: 'INVOICE',
    title: '',
    lead_id: '',
    project_id: '',
    amount: '',
  });

  async function load() {
    try {
      const params = query.trim() ? `?query=${encodeURIComponent(query.trim())}` : '';
      const [docList, tplList, projList] = await Promise.all([
        apiFetch<GeneratedDocument[]>(`/documents/documents${params}`),
        apiFetch<OfficeTemplateItem[]>('/office/templates'),
        apiFetch<Project[]>('/projects'),
      ]);
      setDocs(docList);
      setBlanks(tplList);
      setProjects(projList);
      if (!blankLeadId && leads[0]) setBlankLeadId(leads[0].id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки документов');
    }
  }

  useEffect(() => {
    load();
  }, [query]);

  async function generateDoc(e: React.FormEvent) {
    e.preventDefault();
    try {
      const created = await apiPost<GeneratedDocument>('/documents/documents/generate', {
        doc_type: genForm.doc_type,
        title: genForm.title.trim(),
        lead_id: genForm.lead_id || null,
        project_id: genForm.project_id || null,
        amount: genForm.amount ? Number(genForm.amount) : null,
      });
      setGenOpen(false);
      setGenForm({ doc_type: 'INVOICE', title: '', lead_id: '', project_id: '', amount: '' });
      toast.success(`Документ ${created.number} создан`);
      await load();
      await apiDownload(`/documents/documents/${created.id}/pdf`, `${created.number}.pdf`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка генерации документа');
    }
  }

  async function changeStatus(docId: string, status: string) {
    try {
      await apiPatch(`/documents/documents/${docId}/status`, { status });
      toast.success('Статус документа обновлён');
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка статуса');
    }
  }

  async function reviseDoc(docId: string) {
    try {
      const rev = await apiPost<GeneratedDocument>(`/documents/documents/${docId}/revise`, {});
      toast.success(`Создана ревизия v${rev.version}`);
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка создания ревизии');
    }
  }

  async function uploadScan(docId: string, file: File) {
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch(`/api/v1/documents/documents/${docId}/scan`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${getToken()}` },
        body: fd,
      });
      if (!res.ok) throw new Error('Не удалось загрузить скан');
      toast.success('Подписанный скан загружен — статус «Подписан»');
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки скана');
    }
  }

  async function uploadBlankTemplate(kind: string, file: File) {
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch(`/api/v1/office/templates/${encodeURIComponent(kind)}/file`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${getToken()}` },
        body: fd,
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || 'Ошибка загрузки шаблона');
      }
      toast.success(`Шаблон «${kind}» обновлён`);
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ошибка загрузки шаблона');
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Документы и бланки</h1>
          <p className="page-subtitle">Реестр договоров, счетов, УПД, актов и официальные DOCX-шаблоны Medialive</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn btn-primary" onClick={() => setGenOpen(true)}>
            <Plus size={15} /> Сгенерировать документ
          </button>
        </div>
      </div>

      <div className="filter-bar" style={{ justifyContent: 'space-between' }}>
        <div className="segmented">
          <button type="button" className={`segmented-btn ${tab === 'registry' ? 'active' : ''}`} onClick={() => setTab('registry')}>
            <FileText /> Реестр ({docs.length})
          </button>
          <button type="button" className={`segmented-btn ${tab === 'blanks' ? 'active' : ''}`} onClick={() => setTab('blanks')}>
            Бланки Medialive ({blanks.length})
          </button>
        </div>

        {tab === 'registry' ? (
          <div className="search-wrap" style={{ maxWidth: 320 }}>
            <Search />
            <input
              className="input"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Поиск по номеру или названию..."
            />
          </div>
        ) : (
          <div className="row" style={{ gap: 8 }}>
            <span className="text-xs muted">Сделка для выгрузки:</span>
            <select
              className="select sm"
              style={{ width: 260 }}
              value={blankLeadId}
              onChange={(e) => setBlankLeadId(e.target.value)}
            >
              <option value="">Выберите сделку...</option>
              {leads.map((l) => (
                <option key={l.id} value={l.id}>{l.title}</option>
              ))}
            </select>
          </div>
        )}
      </div>

      {tab === 'registry' ? (
        <div className="card">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Номер</th>
                  <th>Название</th>
                  <th>Тип</th>
                  <th style={{ textAlign: 'right' }}>Сумма</th>
                  <th>Статус</th>
                  <th style={{ textAlign: 'right' }}>Действия</th>
                </tr>
              </thead>
              <tbody>
                {docs.map((doc) => (
                  <tr key={doc.id}>
                    <td className="mono fw-600">
                      {doc.number}{' '}
                      <span className="text-xs muted">v{doc.version}</span>
                    </td>
                    <td>
                      <div className="fw-600">{doc.title}</div>
                      {doc.scan_storage_key && (
                        <span className="badge success" style={{ marginTop: 2 }}>
                          <CheckCircle2 size={11} /> Скан загружен
                        </span>
                      )}
                    </td>
                    <td><span className="badge">{DOC_TYPE_LABELS[doc.doc_type] || doc.doc_type}</span></td>
                    <td className="mono" style={{ textAlign: 'right' }}>
                      {doc.amount ? formatMoney(doc.amount) : '—'}
                    </td>
                    <td>
                      <select
                        className="select sm"
                        style={{ width: 130 }}
                        value={doc.status}
                        onChange={(e) => changeStatus(doc.id, e.target.value)}
                      >
                        {Object.entries(DOC_STATUS_LABELS).map(([k, v]) => (
                          <option key={k} value={k}>{v}</option>
                        ))}
                      </select>
                    </td>
                    <td>
                      <div className="row" style={{ justifyContent: 'flex-end', gap: 5 }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-xs"
                          onClick={() =>
                            apiDownload(`/documents/documents/${doc.id}/pdf`, `${doc.number}.pdf`).catch((e) =>
                              toast.error(e.message),
                            )
                          }
                        >
                          PDF
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-xs"
                          onClick={() =>
                            apiDownload(`/documents/documents/${doc.id}/docx`, `${doc.number}.docx`).catch((e) =>
                              toast.error(e.message),
                            )
                          }
                        >
                          DOCX
                        </button>
                        <label className="btn btn-ghost btn-xs" title="Загрузить скан с подписью" style={{ cursor: 'pointer' }}>
                          <Upload size={13} />
                          <input
                            type="file"
                            style={{ display: 'none' }}
                            onChange={(e) => {
                              const f = e.target.files?.[0];
                              if (f) uploadScan(doc.id, f);
                            }}
                          />
                        </label>
                        <button
                          type="button"
                          className="btn btn-ghost btn-xs"
                          title="Новая версия"
                          onClick={() => reviseDoc(doc.id)}
                        >
                          <Copy size={13} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {docs.length === 0 && (
                  <tr>
                    <td colSpan={6} className="muted" style={{ textAlign: 'center', padding: 36 }}>
                      Документов в реестре пока нет
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="grid-2">
          {blanks.map((tpl) => (
            <div key={tpl.kind} className="card card-pad row-between" style={{ gap: 12 }}>
              <div style={{ minWidth: 0 }}>
                <div className="fw-600">{tpl.name}</div>
                <div className="text-xs muted mono" style={{ marginTop: 2 }}>
                  {tpl.kind} · {tpl.filename}
                </div>
              </div>
              <div className="row-wrap" style={{ gap: 6 }}>
                <button
                  type="button"
                  className="btn btn-secondary btn-xs"
                  disabled={!blankLeadId}
                  onClick={() =>
                    apiDownload(`/leads/${blankLeadId}/office/${tpl.kind}`, `${tpl.name}.docx`, 'POST').catch((e) =>
                      toast.error(e.message),
                    )
                  }
                >
                  <FileDown size={13} /> DOCX
                </button>
                <button
                  type="button"
                  className="btn btn-primary btn-xs"
                  disabled={!blankLeadId}
                  onClick={() =>
                    apiDownload(`/leads/${blankLeadId}/office/${tpl.kind}.pdf`, `${tpl.name}.pdf`, 'GET').catch((e) =>
                      toast.error(e.message),
                    )
                  }
                >
                  PDF
                </button>
                {currentUser.role === 'ADMIN' && (
                  <label className="btn btn-ghost btn-xs" title="Заменить .docx шаблон" style={{ cursor: 'pointer' }}>
                    <Upload size={13} />
                    <input
                      type="file"
                      accept=".docx"
                      style={{ display: 'none' }}
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) uploadBlankTemplate(tpl.kind, f);
                      }}
                    />
                  </label>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={genOpen} onClose={() => setGenOpen(false)} title="Сгенерировать документ">
        <form onSubmit={generateDoc} className="stack">
          <div className="grid-2">
            <label className="field">
              <span className="field-label">Тип документа</span>
              <select
                className="select"
                value={genForm.doc_type}
                onChange={(e) => setGenForm({ ...genForm, doc_type: e.target.value })}
              >
                {Object.entries(DOC_TYPE_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field-label">Сумма, ₽ (опционально)</span>
              <input
                type="number"
                step="0.01"
                min="0"
                className="input mono"
                value={genForm.amount}
                onChange={(e) => setGenForm({ ...genForm, amount: e.target.value })}
                placeholder="Подтянется из сделки"
              />
            </label>
          </div>
          <label className="field">
            <span className="field-label">Название документа *</span>
            <input
              className="input"
              required
              minLength={2}
              value={genForm.title}
              onChange={(e) => setGenForm({ ...genForm, title: e.target.value })}
              placeholder="Договор поставки LED-экрана 4×2 м"
            />
          </label>
          <div className="grid-2">
            <label className="field">
              <span className="field-label">Сделка</span>
              <select
                className="select"
                value={genForm.lead_id}
                onChange={(e) => setGenForm({ ...genForm, lead_id: e.target.value })}
              >
                <option value="">Без сделки</option>
                {leads.map((l) => (
                  <option key={l.id} value={l.id}>{l.title}</option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field-label">Проект</span>
              <select
                className="select"
                value={genForm.project_id}
                onChange={(e) => setGenForm({ ...genForm, project_id: e.target.value })}
              >
                <option value="">Без проекта</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="row" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setGenOpen(false)}>Отмена</button>
            <button type="submit" className="btn btn-primary">Сгенерировать и скачать PDF</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
