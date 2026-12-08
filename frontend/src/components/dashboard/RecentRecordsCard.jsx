import React from 'react';
import { Link } from 'react-router-dom';
import { formatCurrency } from '../../utils/formatters';

export function RecentRecordsCard({ records = [] }) {
  return (
    <div className="overflow-hidden rounded-xl border border-slate-300/85 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center justify-between border-b border-slate-200 bg-slate-100/75 px-6 py-4 dark:border-slate-800 dark:bg-slate-950/50">
        <div>
          <h2 className="text-base font-bold text-slate-950 dark:text-slate-100">
            Recent Profit Records
          </h2>
          <p className="mt-0.5 text-xs font-medium text-slate-600 dark:text-slate-400">
            Latest entries from your synced workbook
          </p>
        </div>
        <Link
          to="/admin/documents"
          className="text-xs font-semibold text-indigo-700 hover:text-indigo-800 dark:text-indigo-400"
        >
          View all records →
        </Link>
      </div>

      {records.length === 0 ? (
        <div className="p-8 text-center text-sm font-medium text-slate-600 dark:text-slate-400">
          No records available yet. Connect Google Drive and synchronize your workbook.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
            <thead className="bg-slate-100 dark:bg-slate-950/60">
              <tr className="text-left text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
                <th className="px-6 py-3">Record ID</th>
                <th className="px-6 py-3">Date</th>
                <th className="px-6 py-3">Day</th>
                <th className="px-6 py-3">Month</th>
                <th className="px-6 py-3 text-right">Profit</th>
                <th className="px-6 py-3">Category</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200/80 dark:divide-slate-800/80">
              {records.map((rec) => (
                <tr
                  key={rec.record_id}
                  className="odd:bg-white even:bg-slate-50/75 hover:bg-indigo-50/50 dark:odd:bg-transparent dark:even:bg-slate-900/40 dark:hover:bg-slate-800/40"
                >
                  <td className="whitespace-nowrap px-6 py-3 font-mono text-xs font-semibold text-indigo-700 dark:text-indigo-400">
                    {rec.record_id}
                  </td>
                  <td className="whitespace-nowrap px-6 py-3 font-medium text-slate-900 dark:text-slate-200">
                    {rec.date}
                  </td>
                  <td className="whitespace-nowrap px-6 py-3 text-slate-700 dark:text-slate-300">
                    {rec.day}
                  </td>
                  <td className="whitespace-nowrap px-6 py-3 text-slate-700 dark:text-slate-300">
                    {rec.month}
                  </td>
                  <td className="whitespace-nowrap px-6 py-3 text-right font-bold tabular-nums text-slate-950 dark:text-slate-100">
                    {formatCurrency(rec.profit, rec.currency)}
                  </td>
                  <td className="whitespace-nowrap px-6 py-3 font-medium text-slate-700 dark:text-slate-300">
                    {rec.category}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
