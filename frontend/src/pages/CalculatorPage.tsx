import React from 'react';
import { CalculatorWidget } from '@/components/CalculatorWidget';
import type { Lead } from '@/types/crm';

interface CalculatorPageProps {
  leads: Lead[];
  onSaved: () => Promise<void>;
}

export function CalculatorPage({ leads, onSaved }: CalculatorPageProps) {
  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Калькулятор LED-экранов</h1>
          <p className="page-subtitle">
            Официальные правила Medialive: прайс p10, наценка железа ×1,45, НДС 22%, курс ЦБ без надбавки
          </p>
        </div>
      </div>
      <CalculatorWidget leads={leads} onSaved={onSaved} />
    </div>
  );
}
