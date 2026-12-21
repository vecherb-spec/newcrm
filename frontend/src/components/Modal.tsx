import React, { useEffect } from 'react';
import { X } from 'lucide-react';

interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  size?: 'md' | 'lg';
  footer?: React.ReactNode;
  children: React.ReactNode;
}

export function Modal({ open, onClose, title, subtitle, size = 'md', footer, children }: ModalProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="overlay"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className={`modal ${size === 'lg' ? 'lg' : ''}`} role="dialog" aria-modal="true">
        <div className="modal-head">
          <div>
            <h2 style={{ fontSize: 16, fontWeight: 700 }}>{title}</h2>
            {subtitle && <p className="text-xs muted" style={{ marginTop: 2 }}>{subtitle}</p>}
          </div>
          <button type="button" className="btn btn-ghost btn-icon sm" onClick={onClose} aria-label="Закрыть">
            <X size={16} />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

interface DrawerProps {
  open: boolean;
  onClose: () => void;
  size?: 'md' | 'xl';
  header?: React.ReactNode;
  children: React.ReactNode;
}

export function Drawer({ open, onClose, size = 'xl', header, children }: DrawerProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = '';
      window.removeEventListener('keydown', onKey);
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="overlay drawer-overlay"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className={`drawer ${size === 'md' ? 'md' : ''}`} role="dialog" aria-modal="true">
        {header && <div className="drawer-head">{header}</div>}
        <div className="drawer-body">{children}</div>
      </div>
    </div>
  );
}
