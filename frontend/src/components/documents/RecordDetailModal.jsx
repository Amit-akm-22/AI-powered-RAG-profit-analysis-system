import React from 'react';
import { X } from 'lucide-react';
import { formatCurrency } from '../../utils/formatters';

export function RecordDetailModal({ record, onClose }) {
  if (!record) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-700 dark:bg-slate-900"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 pb-4 dark:border-slate-800">
          <div>
            <span className="font-mono text-xs font-medium text-indigo-600 dark:text-indigo-400">
              {record.record_id}
            </span>
            <h3 className="mt-0.5 text-base font-semibold text-slate-900 dark:text-slate-100">
              Profit Record Details
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <dl className="mt-5 grid grid-cols-2 gap-4 text-sm">
          <div>
            <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">Date</dt>
            <dd className="mt-1 font-medium text-slate-900 dark:text-slate-100">{record.date}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">Weekday</dt>
            <dd className="mt-1 font-medium text-slate-900 dark:text-slate-100">{record.day}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">Month</dt>
            <dd className="mt-1 font-medium text-slate-900 dark:text-slate-100">
              {record.month} (Month {record.month_number})
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">Profit</dt>
            <dd className="mt-1 text-base font-semibold text-indigo-600 dark:text-indigo-400">
              {formatCurrency(record.profit, record.currency)}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Currency
            </dt>
            <dd className="mt-1 font-medium text-slate-900 dark:text-slate-100">
              {record.currency}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Category
            </dt>
            <dd className="mt-1 font-medium text-slate-900 dark:text-slate-100">
              {record.category}
            </dd>
          </div>
        </dl>
      </div>
    </div>
  );
}
