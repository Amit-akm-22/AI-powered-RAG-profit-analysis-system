import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BarChart3 } from 'lucide-react';
import { analyticsApi, extractApiError } from '../services/api';
import { ChartCard, ChartTooltip } from '../components/analytics/ChartCard';
import { EmptyState } from '../components/common/EmptyState';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { formatCurrency } from '../utils/formatters';
import { useTheme } from '../context/ThemeContext';

const CATEGORY_COLORS = ['#4f46e5', '#0ea5e9', '#10b981', '#f59e0b', '#ec4899'];

export default function Analytics() {
  const { theme } = useTheme();
  const axisTickColor = theme === 'dark' ? '#94a3b8' : '#334155';
  const gridStrokeColor = theme === 'dark' ? '#334155' : '#cbd5e1';
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [summary, setSummary] = useState(null);
  const [monthly, setMonthly] = useState([]);
  const [daily, setDaily] = useState([]);
  const [weekday, setWeekday] = useState([]);
  const [category, setCategory] = useState([]);
  const [selectedMonth, setSelectedMonth] = useState('');

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumRes, monRes, dayRes, wkRes, catRes] = await Promise.all([
        analyticsApi.getSummary(),
        analyticsApi.getMonthly(),
        analyticsApi.getDaily(selectedMonth ? { month: selectedMonth } : {}),
        analyticsApi.getWeekday(),
        analyticsApi.getCategory(),
      ]);
      setSummary(sumRes);
      setMonthly(monRes.items || []);
      setDaily(dayRes.items || []);
      setWeekday(wkRes.items || []);
      setCategory(catRes.items || []);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, [selectedMonth]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const currency = summary?.currency || 'INR';

  if (loading) {
    return (
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {[...Array(4)].map((_, i) => (
          <div
            key={i}
            className="h-80 animate-pulse rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
          />
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <ErrorBanner message={error} onRetry={loadAll} />

      {!summary?.has_data ? (
        <EmptyState
          icon={BarChart3}
          title="Analytics Unavailable"
          description="Sync your Google Drive Excel workbook to view monthly, daily, weekday, and category profit reports."
          action={
            <Link
              to="/admin/drive"
              className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
            >
              Go to Google Drive Sync
            </Link>
          }
        />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <ChartCard title="Monthly Profit" subtitle="Total profit by calendar month">
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={monthly} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeColor} opacity={0.45} />
                    <XAxis
                      dataKey="month"
                      tick={{ fontSize: 11, fill: axisTickColor }}
                      tickFormatter={(m) => m.slice(0, 3)}
                    />
                    <YAxis tick={{ fontSize: 11, fill: axisTickColor }} />
                    <Tooltip
                      content={<ChartTooltip currency={currency} valueLabel="Total Profit" />}
                    />
                    <Bar dataKey="total_profit" fill="#4f46e5" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard
              title="Daily Profit"
              subtitle={selectedMonth ? `Filtered to ${selectedMonth}` : 'Full daily time series'}
              action={
                <select
                  value={selectedMonth}
                  onChange={(e) => setSelectedMonth(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                >
                  <option value="">All Months</option>
                  {monthly.map((m) => (
                    <option key={m.month} value={m.month}>
                      {m.month}
                    </option>
                  ))}
                </select>
              }
            >
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={daily} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeColor} opacity={0.45} />
                    <XAxis dataKey="date" tick={{ fontSize: 11, fill: axisTickColor }} minTickGap={30} />
                    <YAxis tick={{ fontSize: 11, fill: axisTickColor }} />
                    <Tooltip content={<ChartTooltip currency={currency} valueLabel="Profit" />} />
                    <Line
                      type="monotone"
                      dataKey="profit"
                      stroke="#0ea5e9"
                      strokeWidth={2}
                      dot={daily.length <= 35}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard title="Profit by Weekday" subtitle="Monday through Sunday comparison">
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={weekday} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeColor} opacity={0.45} />
                    <XAxis
                      dataKey="day"
                      tick={{ fontSize: 11, fill: axisTickColor }}
                      tickFormatter={(d) => d.slice(0, 3)}
                    />
                    <YAxis tick={{ fontSize: 11, fill: axisTickColor }} />
                    <Tooltip
                      content={<ChartTooltip currency={currency} valueLabel="Total Profit" />}
                    />
                    <Bar dataKey="total_profit" fill="#10b981" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard title="Profit by Category" subtitle="Total profit share across categories">
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={category} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeColor} opacity={0.45} />
                    <XAxis dataKey="category" tick={{ fontSize: 12, fill: axisTickColor }} />
                    <YAxis tick={{ fontSize: 11, fill: axisTickColor }} />
                    <Tooltip
                      content={<ChartTooltip currency={currency} valueLabel="Total Profit" />}
                    />
                    <Bar dataKey="total_profit" radius={[4, 4, 0, 0]} maxBarSize={96}>
                      {category.map((entry, idx) => (
                        <Cell
                          key={entry.category}
                          fill={CATEGORY_COLORS[idx % CATEGORY_COLORS.length]}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>
          </div>

          <ChartCard
            title="Monthly Performance Breakdown"
            subtitle="Totals, daily averages, range, and month-over-month growth"
          >
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
              <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
                <thead className="bg-slate-100 dark:bg-slate-950/60">
                  <tr className="text-left text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
                    <th className="px-5 py-3">Month</th>
                    <th className="px-5 py-3 text-right">Records</th>
                    <th className="px-5 py-3 text-right">Total Profit</th>
                    <th className="px-5 py-3 text-right">Daily Average</th>
                    <th className="px-5 py-3 text-right">Min / Max</th>
                    <th className="px-5 py-3 text-right">MoM Change</th>
                    <th className="px-5 py-3 text-right">MoM %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200/80 dark:divide-slate-800">
                  {monthly.map((m) => (
                    <tr
                      key={m.month}
                      className="odd:bg-white even:bg-slate-50/75 hover:bg-indigo-50/50 dark:odd:bg-transparent dark:even:bg-slate-900/40 dark:hover:bg-slate-800/40"
                    >
                      <td className="px-5 py-3 font-semibold text-slate-950 dark:text-slate-100">
                        {m.month}
                      </td>
                      <td className="px-5 py-3 text-right font-medium tabular-nums text-slate-700 dark:text-slate-300">
                        {m.record_count}
                      </td>
                      <td className="px-5 py-3 text-right font-bold tabular-nums text-slate-950 dark:text-slate-100">
                        {formatCurrency(m.total_profit, currency)}
                      </td>
                      <td className="px-5 py-3 text-right font-medium tabular-nums text-slate-700 dark:text-slate-300">
                        {formatCurrency(m.average_profit, currency)}
                      </td>
                      <td className="px-5 py-3 text-right font-mono text-xs font-medium text-slate-700 dark:text-slate-400">
                        {m.min_profit} / {m.max_profit}
                      </td>
                      <td className="px-5 py-3 text-right tabular-nums text-slate-700 dark:text-slate-300">
                        {m.mom_change !== null && m.mom_change !== undefined
                          ? `${m.mom_change >= 0 ? '+' : ''}${m.mom_change}`
                          : '—'}
                      </td>
                      <td className="px-5 py-3 text-right tabular-nums">
                        {m.mom_growth_percent !== null && m.mom_growth_percent !== undefined ? (
                          <span
                            className={`rounded px-2 py-0.5 text-xs font-medium ${
                              m.mom_growth_percent >= 0
                                ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                                : 'bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300'
                            }`}
                          >
                            {m.mom_growth_percent >= 0 ? '+' : ''}
                            {m.mom_growth_percent}%
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ChartCard>
        </>
      )}
    </div>
  );
}
