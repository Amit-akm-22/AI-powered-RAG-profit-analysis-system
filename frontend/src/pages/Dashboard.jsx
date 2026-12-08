import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CloudCog } from 'lucide-react';
import { analyticsApi, documentsApi, driveApi, extractApiError } from '../services/api';
import { KpiGrid } from '../components/dashboard/KpiGrid';
import { SyncSummaryCard } from '../components/dashboard/SyncSummaryCard';
import { RecentRecordsCard } from '../components/dashboard/RecentRecordsCard';
import { ChartCard, ChartTooltip } from '../components/analytics/ChartCard';
import { EmptyState } from '../components/common/EmptyState';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { useTheme } from '../context/ThemeContext';

export default function Dashboard() {
  const { theme } = useTheme();
  const axisTickColor = theme === 'dark' ? '#94a3b8' : '#334155';
  const gridStrokeColor = theme === 'dark' ? '#334155' : '#cbd5e1';
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState(null);
  const [summary, setSummary] = useState(null);
  const [monthly, setMonthly] = useState([]);
  const [daily, setDaily] = useState([]);
  const [recentRecords, setRecentRecords] = useState([]);
  const [driveStatus, setDriveStatus] = useState(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumRes, monRes, dayRes, docRes, drvRes] = await Promise.all([
        analyticsApi.getSummary(),
        analyticsApi.getMonthly(),
        analyticsApi.getDaily(),
        documentsApi.list({ page: 1, page_size: 8, sort_by: 'date', sort_order: 'desc' }),
        driveApi.getStatus(),
      ]);
      setSummary(sumRes);
      setMonthly(monRes.items || []);
      setDaily(dayRes.items || []);
      setRecentRecords(docRes.items || []);
      setDriveStatus(drvRes);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const handleSync = async () => {
    setSyncing(true);
    setError(null);
    try {
      await driveApi.sync(false);
      await loadDashboard();
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setSyncing(false);
    }
  };

  const currency = summary?.currency || 'INR';

  return (
    <div className="space-y-6">
      <ErrorBanner message={error} onRetry={loadDashboard} />

      {loading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[...Array(4)].map((_, idx) => (
            <div
              key={idx}
              className="h-32 animate-pulse rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
            />
          ))}
        </div>
      ) : (
        <>
          <KpiGrid summary={summary} />

          <SyncSummaryCard driveStatus={driveStatus} syncing={syncing} onSync={handleSync} />

          {!summary?.has_data ? (
            <EmptyState
              icon={CloudCog}
              title="No Workbook Synchronized"
              description="Connect your Google Drive account and sync profit_data.xlsx to view profit dashboards, charts, and records."
              action={
                <Link
                  to="/admin/drive"
                  className="inline-flex items-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
                >
                  Open Google Drive Sync
                </Link>
              }
            />
          ) : (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <ChartCard title="Daily Profit Trend" subtitle="Daily profit across the full period">
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={daily} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                      <defs>
                        <linearGradient id="dashProfitGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#4f46e5" stopOpacity={0.25} />
                          <stop offset="95%" stopColor="#4f46e5" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeColor} opacity={0.45} />
                      <XAxis dataKey="date" tick={{ fontSize: 11, fill: axisTickColor }} minTickGap={35} />
                      <YAxis tick={{ fontSize: 11, fill: axisTickColor }} />
                      <Tooltip content={<ChartTooltip currency={currency} valueLabel="Profit" />} />
                      <Area
                        type="monotone"
                        dataKey="profit"
                        stroke="#4f46e5"
                        strokeWidth={2}
                        fill="url(#dashProfitGrad)"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </ChartCard>

              <ChartCard title="Monthly Profit Overview" subtitle="Total profit grouped by month">
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={monthly} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeColor} opacity={0.45} />
                      <XAxis
                        dataKey="month"
                        tick={{ fontSize: 11, fill: axisTickColor }}
                        tickFormatter={(val) => val.slice(0, 3)}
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
            </div>
          )}

          <RecentRecordsCard records={recentRecords} />
        </>
      )}
    </div>
  );
}
