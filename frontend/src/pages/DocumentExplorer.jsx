import React, { useCallback, useEffect, useState } from 'react';
import { ArrowUpDown, ChevronLeft, ChevronRight, RotateCcw, Search } from 'lucide-react';
import { documentsApi, extractApiError } from '../services/api';
import { RecordDetailModal } from '../components/documents/RecordDetailModal';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { formatCurrency } from '../utils/formatters';

const COLUMNS = [
  { key: 'record_id', label: 'Record ID' },
  { key: 'date', label: 'Date' },
  { key: 'day', label: 'Day' },
  { key: 'month', label: 'Month' },
  { key: 'month_number', label: 'Month #' },
  { key: 'profit', label: 'Profit', align: 'right' },
  { key: 'currency', label: 'Currency' },
  { key: 'category', label: 'Category' },
];

export default function DocumentExplorer() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedRecord, setSelectedRecord] = useState(null);

  const [filters, setFilters] = useState({
    page: 1,
    page_size: 25,
    search: '',
    sort_by: 'date',
    sort_order: 'asc',
    start_date: '',
    end_date: '',
    month: '',
    weekday: '',
    category: '',
    currency: '',
  });

  const loadDocuments = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = Object.fromEntries(
        Object.entries(filters).filter(([, v]) => v !== '' && v !== null && v !== undefined)
      );
      const res = await documentsApi.list(params);
      setData(res);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    loadDocuments();
  }, [loadDocuments]);

  const updateFilter = (key, value) => {
    setFilters((prev) => ({
      ...prev,
      [key]: value,
      page: key === 'page' ? value : 1,
    }));
  };

  const toggleSort = (colKey) => {
    setFilters((prev) => ({
      ...prev,
      sort_by: colKey,
      sort_order: prev.sort_by === colKey && prev.sort_order === 'asc' ? 'desc' : 'asc',
      page: 1,
    }));
  };

  const resetFilters = () => {
    setFilters({
      page: 1,
      page_size: 25,
      search: '',
      sort_by: 'date',
      sort_order: 'asc',
      start_date: '',
      end_date: '',
      month: '',
      weekday: '',
      category: '',
      currency: '',
    });
  };

  return (
    <div className="space-y-6">
      <ErrorBanner message={error} onRetry={loadDocuments} />

      <div className="rounded-xl border border-slate-300/85 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="lg:col-span-2">
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
              Search Records
            </label>
            <div className="relative">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                value={filters.search}
                onChange={(e) => updateFilter('search', e.target.value)}
                placeholder="Filter by ID, date, day, month, or category..."
                className="w-full rounded-lg border border-slate-300 bg-slate-50/70 py-2 pl-9 pr-3 text-sm font-medium text-slate-950 placeholder-slate-500 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
              From Date
            </label>
            <input
              type="date"
              value={filters.start_date}
              onChange={(e) => updateFilter('start_date', e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2 text-sm font-medium text-slate-950 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
              To Date
            </label>
            <input
              type="date"
              value={filters.end_date}
              onChange={(e) => updateFilter('end_date', e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2 text-sm font-medium text-slate-950 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
              Month
            </label>
            <select
              value={filters.month}
              onChange={(e) => updateFilter('month', e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2 text-sm font-medium text-slate-950 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            >
              <option value="">All Months</option>
              {(data?.available_months || []).map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
              Weekday
            </label>
            <select
              value={filters.weekday}
              onChange={(e) => updateFilter('weekday', e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2 text-sm font-medium text-slate-950 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            >
              <option value="">All Weekdays</option>
              {(data?.available_weekdays || []).map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
              Category
            </label>
            <select
              value={filters.category}
              onChange={(e) => updateFilter('category', e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2 text-sm font-medium text-slate-950 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            >
              <option value="">All Categories</option>
              {(data?.available_categories || []).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
              Currency
            </label>
            <div className="flex gap-2">
              <select
                value={filters.currency}
                onChange={(e) => updateFilter('currency', e.target.value)}
                className="flex-1 rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2 text-sm font-medium text-slate-950 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              >
                <option value="">All Currencies</option>
                {(data?.available_currencies || []).map((cur) => (
                  <option key={cur} value={cur}>
                    {cur}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={resetFilters}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                title="Reset filters"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-300/85 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
            <thead className="bg-slate-100 dark:bg-slate-950/60">
              <tr>
                {COLUMNS.map((col) => (
                  <th
                    key={col.key}
                    className={`px-5 py-3.5 text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300 ${
                      col.align === 'right' ? 'text-right' : 'text-left'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => toggleSort(col.key)}
                      className="inline-flex items-center gap-1 hover:text-slate-950 dark:hover:text-slate-100"
                    >
                      <span>{col.label}</span>
                      <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200/80 dark:divide-slate-800">
              {loading ? (
                [...Array(8)].map((_, idx) => (
                  <tr key={idx}>
                    <td colSpan={8} className="px-5 py-3.5">
                      <div className="h-4 animate-pulse rounded bg-slate-200 dark:bg-slate-800" />
                    </td>
                  </tr>
                ))
              ) : (data?.items || []).length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-5 py-12 text-center text-sm font-medium text-slate-600">
                    No records match the selected filters.
                  </td>
                </tr>
              ) : (
                data.items.map((rec) => (
                  <tr
                    key={rec.record_id}
                    onClick={() => setSelectedRecord(rec)}
                    className="cursor-pointer odd:bg-white even:bg-slate-50/75 transition-colors hover:bg-indigo-50/60 dark:odd:bg-transparent dark:even:bg-slate-900/40 dark:hover:bg-indigo-950/30"
                  >
                    <td className="whitespace-nowrap px-5 py-3 font-mono text-xs font-semibold text-indigo-700 dark:text-indigo-400">
                      {rec.record_id}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 font-medium text-slate-900 dark:text-slate-200">
                      {rec.date}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 text-slate-700 dark:text-slate-300">
                      {rec.day}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 text-slate-700 dark:text-slate-300">
                      {rec.month}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 font-mono text-xs font-medium text-slate-700 dark:text-slate-400">
                      {rec.month_number}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 text-right font-bold tabular-nums text-slate-950 dark:text-slate-100">
                      {formatCurrency(rec.profit, rec.currency)}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 font-mono text-xs font-semibold text-slate-700 dark:text-slate-300">
                      {rec.currency}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 font-medium text-slate-800 dark:text-slate-200">
                      {rec.category}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50 px-5 py-3.5 text-xs font-medium text-slate-700 dark:border-slate-800 dark:bg-slate-950/35 dark:text-slate-300">
          <div>
            Page <strong>{data?.page || 1}</strong> of <strong>{data?.total_pages || 1}</strong> ·{' '}
            <strong>{data?.total || 0}</strong> matching records
          </div>
          <div className="flex items-center gap-2">
            <select
              value={filters.page_size}
              onChange={(e) => updateFilter('page_size', Number(e.target.value))}
              className="rounded border border-slate-200 bg-white px-2.5 py-1 dark:border-slate-700 dark:bg-slate-800"
            >
              {[15, 25, 50, 100].map((size) => (
                <option key={size} value={size}>
                  {size} / page
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={filters.page <= 1}
              onClick={() => updateFilter('page', filters.page - 1)}
              className="rounded border border-slate-200 p-1.5 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              disabled={!data || filters.page >= data.total_pages}
              onClick={() => updateFilter('page', filters.page + 1)}
              className="rounded border border-slate-200 p-1.5 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>

      <RecordDetailModal record={selectedRecord} onClose={() => setSelectedRecord(null)} />
    </div>
  );
}
