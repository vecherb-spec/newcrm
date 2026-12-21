import React, { useState } from 'react';
import { ArrowRight, ShieldCheck, Layers, Calculator, BarChart3 } from 'lucide-react';
import { setToken } from '@/api/client';

interface AuthScreenProps {
  onAuthenticated: () => Promise<void>;
}

export function AuthScreen({ onAuthenticated }: AuthScreenProps) {
  const [bootstrap, setBootstrap] = useState(false);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      if (bootstrap) {
        const res = await fetch('/api/v1/auth/bootstrap', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email, password, full_name: fullName }),
        });
        if (!res.ok) {
          const d = await res.json().catch(() => ({}));
          throw new Error(d.detail || 'Не удалось создать администратора');
        }
      }
      const tokenRes = await fetch('/api/v1/auth/token', {
        method: 'POST',
        body: new URLSearchParams({ username: email, password }),
      });
      const tokenData = await tokenRes.json().catch(() => ({}));
      if (!tokenRes.ok) {
        throw new Error(tokenData.detail || 'Неверный email или пароль');
      }
      setToken(tokenData.access_token);
      await onAuthenticated();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Ошибка входа');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-hero">
        <div className="row" style={{ gap: 12 }}>
          <div className="brand-mark" style={{ width: 38, height: 38, fontSize: 17 }}>
            M
          </div>
          <div>
            <div style={{ fontFamily: 'var(--font-display)', fontWeight: 700, fontSize: 18 }}>
              Medialive CRM
            </div>
            <div style={{ fontSize: 12.5, color: '#94a3b8' }}>
              Продажа, расчёт и монтаж LED-экранов
            </div>
          </div>
        </div>

        <div style={{ maxWidth: 460, position: 'relative', zIndex: 2 }}>
          <h1 style={{ fontSize: 36, fontWeight: 800, color: '#ffffff', lineHeight: 1.15 }}>
            Вся воронка, расчёт КП и производство в одной системе
          </h1>
          <p style={{ marginTop: 16, fontSize: 15, color: '#94a3b8', lineHeight: 1.6 }}>
            От первого обращения в мессенджере до точного инженерного расчёта по прайсу p10,
            генерации PDF/DOCX-документов, резерва на складе и сдачи объекта.
          </p>

          <div className="stack" style={{ marginTop: 32, gap: 14 }}>
            <div className="row" style={{ gap: 12 }}>
              <div className="kpi-icon accent" style={{ background: 'rgba(59,130,246,0.18)', color: '#60a5fa' }}>
                <Calculator size={16} />
              </div>
              <div>
                <div style={{ fontWeight: 600, color: '#f8fafc', fontSize: 13.5 }}>
                  Точный калькулятор LED-экранов
                </div>
                <div style={{ fontSize: 12.5, color: '#94a3b8' }}>
                  Прайс p10, курс ЦБ, внутренняя экономика и PDF КП в один клик
                </div>
              </div>
            </div>
            <div className="row" style={{ gap: 12 }}>
              <div className="kpi-icon success" style={{ background: 'rgba(16,185,129,0.18)', color: '#34d399' }}>
                <Layers size={16} />
              </div>
              <div>
                <div style={{ fontWeight: 600, color: '#f8fafc', fontSize: 13.5 }}>
                  Сквозной цикл: сделка → проект → склад → монтаж
                </div>
                <div style={{ fontSize: 12.5, color: '#94a3b8' }}>
                  Контроль бригад без накладок, резервы SKU и бланки договоров
                </div>
              </div>
            </div>
            <div className="row" style={{ gap: 12 }}>
              <div className="kpi-icon warning" style={{ background: 'rgba(245,158,11,0.18)', color: '#fbbf24' }}>
                <BarChart3 size={16} />
              </div>
              <div>
                <div style={{ fontWeight: 600, color: '#f8fafc', fontSize: 13.5 }}>
                  Прозрачные финансы и маржа
                </div>
                <div style={{ fontSize: 12.5, color: '#94a3b8' }}>
                  Счета 80/20, план-факт по проектам и отчёт по прибыли КП
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="row" style={{ gap: 8, color: '#64748b', fontSize: 12 }}>
          <ShieldCheck size={15} />
          <span>Защищённый контур Medialive · crm.medialive.ru</span>
        </div>
      </div>

      <div className="auth-panel">
        <form className="auth-card" onSubmit={handleSubmit}>
          <div style={{ marginBottom: 24 }}>
            <h2 style={{ fontSize: 22, fontWeight: 700 }}>
              {bootstrap ? 'Первый запуск CRM' : 'Вход в систему'}
            </h2>
            <p className="text-sm muted" style={{ marginTop: 4 }}>
              {bootstrap
                ? 'Создайте учётную запись первого администратора'
                : 'Введите рабочий email и пароль сотрудника'}
            </p>
          </div>

          <div className="stack" style={{ gap: 14 }}>
            {bootstrap && (
              <label className="field">
                <span className="field-label">Имя и фамилия</span>
                <input
                  className="input"
                  required
                  minLength={2}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Алексей Вечер"
                />
              </label>
            )}
            <label className="field">
              <span className="field-label">Email</span>
              <input
                className="input"
                type="email"
                required
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@medialive.ru"
              />
            </label>
            <label className="field">
              <span className="field-label">Пароль</span>
              <input
                className="input"
                type="password"
                required
                minLength={12}
                autoComplete={bootstrap ? 'new-password' : 'current-password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Минимум 12 символов"
              />
            </label>

            {error && (
              <div
                style={{
                  padding: '10px 12px',
                  borderRadius: 'var(--radius-sm)',
                  background: 'var(--danger-soft)',
                  border: '1px solid var(--danger-border)',
                  color: 'var(--danger)',
                  fontSize: 13,
                }}
              >
                {error}
              </div>
            )}

            <button type="submit" className="btn btn-primary" disabled={loading} style={{ width: '100%', height: 40 }}>
              {loading ? 'Входим...' : bootstrap ? 'Создать администратора' : 'Войти'}
              <ArrowRight size={15} />
            </button>
          </div>

          <div style={{ marginTop: 18, textAlign: 'center' }}>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => {
                setBootstrap((b) => !b);
                setError('');
              }}
            >
              {bootstrap ? 'Уже есть аккаунт? Войти' : 'Первый запуск (создать администратора)'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
