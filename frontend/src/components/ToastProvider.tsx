import React, { createContext, useCallback, useContext, useState } from 'react';
import { CheckCircle2, AlertCircle, Info, X } from 'lucide-react';

type ToastKind = 'success' | 'error' | 'info';

interface ToastItem {
  id: number;
  kind: ToastKind;
  message: string;
}

interface ToastContextValue {
  notify: (message: string, kind?: ToastKind) => void;
  success: (message: string) => void;
  error: (message: string) => void;
  info: (message: string) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

let nextId = 1;

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const remove = useCallback((id: number) => {
    setItems((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const notify = useCallback(
    (message: string, kind: ToastKind = 'info') => {
      const id = nextId++;
      setItems((prev) => [...prev.slice(-4), { id, kind, message }]);
      setTimeout(() => remove(id), kind === 'error' ? 5500 : 3500);
    },
    [remove],
  );

  const value: ToastContextValue = {
    notify,
    success: useCallback((m: string) => notify(m, 'success'), [notify]),
    error: useCallback((m: string) => notify(m, 'error'), [notify]),
    info: useCallback((m: string) => notify(m, 'info'), [notify]),
  };

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toast-stack" role="status" aria-live="polite">
        {items.map((item) => (
          <div key={item.id} className={`toast ${item.kind}`}>
            {item.kind === 'success' && <CheckCircle2 size={17} style={{ color: 'var(--success)', flexShrink: 0, marginTop: 1 }} />}
            {item.kind === 'error' && <AlertCircle size={17} style={{ color: 'var(--danger)', flexShrink: 0, marginTop: 1 }} />}
            {item.kind === 'info' && <Info size={17} style={{ color: 'var(--accent)', flexShrink: 0, marginTop: 1 }} />}
            <span style={{ flex: 1, lineHeight: 1.4 }}>{item.message}</span>
            <button
              type="button"
              className="btn btn-ghost btn-icon sm"
              onClick={() => remove(item.id)}
              aria-label="Закрыть"
              style={{ margin: '-4px -6px -4px 0' }}
            >
              <X size={14} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used within ToastProvider');
  return ctx;
}
