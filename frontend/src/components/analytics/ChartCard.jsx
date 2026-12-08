import React from 'react';
import { formatCurrency } from '../../utils/formatters';

export function ChartTooltip({ active, payload, label, currency = 'INR', valueLabel = 'Profit' }) {
  if (!active || !payload || !payload.length) return null;
  const val = payload[0]?.value;

  return (
    <div className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs shadow-lg dark:border-slate-700 dark:bg-slate-900">
      <p className="font-semibold text-slate-700 dark:text-slate-300">{label}</p>
      <p className="mt-0.5 font-bold text-slate-950 dark:text-slate-100">
        {valueLabel}: {formatCurrency(val, currency)}
      </p>
    </div>
  );
}

export function ChartCard({ title, subtitle = null, action = null, children }) {
  return (
    <div className="overflow-hidden rounded-xl border border-slate-300/85 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-slate-100/75 px-6 py-4 dark:border-slate-800 dark:bg-slate-950/40">
        <div>
          <h3 className="text-base font-bold text-slate-950 dark:text-slate-100">{title}</h3>
          {subtitle && (
            <p className="mt-0.5 text-xs font-medium text-slate-600 dark:text-slate-400">{subtitle}</p>
          )}
        </div>
        {action}
      </div>
      <div className="p-6">{children}</div>
    </div>
  );
}
