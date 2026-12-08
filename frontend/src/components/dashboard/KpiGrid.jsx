import React from 'react';
import {
  ArrowDownRight,
  ArrowUpRight,
  Award,
  CalendarDays,
  Database,
  IndianRupee,
  TrendingUp,
} from 'lucide-react';
import { formatCurrency, formatNumber } from '../../utils/formatters';

function KpiCard({ title, value, subtitle, icon: Icon, accent = 'indigo' }) {
  const accentMap = {
    indigo: 'border-indigo-200 bg-indigo-50 text-indigo-700 dark:border-transparent dark:bg-indigo-950/60 dark:text-indigo-400',
    emerald: 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-transparent dark:bg-emerald-950/60 dark:text-emerald-400',
    amber: 'border-amber-200 bg-amber-50 text-amber-700 dark:border-transparent dark:bg-amber-950/60 dark:text-amber-400',
    rose: 'border-rose-200 bg-rose-50 text-rose-700 dark:border-transparent dark:bg-rose-950/60 dark:text-rose-400',
    slate: 'border-slate-300 bg-slate-100 text-slate-700 dark:border-transparent dark:bg-slate-800 dark:text-slate-300',
  };

  return (
    <div className="rounded-xl border border-slate-300/85 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center justify-between gap-3">
        <span className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
          {title}
        </span>
        <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border ${accentMap[accent]}`}>
          <Icon className="h-4 w-4" />
        </div>
      </div>
      <div className="mt-3 text-2xl font-bold tracking-tight tabular-nums text-slate-950 dark:text-slate-100">
        {value}
      </div>
      {subtitle && (
        <p className="mt-1.5 text-xs font-medium text-slate-600 dark:text-slate-400">{subtitle}</p>
      )}
    </div>
  );
}

export function KpiGrid({ summary }) {
  const currency = summary?.currency || 'INR';

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          title="Total Profit"
          value={formatCurrency(summary?.total_profit, currency)}
          subtitle={
            summary?.date_range_start
              ? `${summary.date_range_start} to ${summary.date_range_end}`
              : 'No records loaded'
          }
          icon={IndianRupee}
          accent="indigo"
        />
        <KpiCard
          title="Total Records"
          value={formatNumber(summary?.total_records)}
          subtitle="Imported transactions"
          icon={Database}
          accent="slate"
        />
        <KpiCard
          title="Average Daily Profit"
          value={formatCurrency(summary?.average_profit, currency)}
          subtitle="Mean per day"
          icon={TrendingUp}
          accent="emerald"
        />
        <KpiCard
          title="Best Month"
          value={summary?.best_month || '—'}
          subtitle={
            summary?.best_month_profit !== null && summary?.best_month_profit !== undefined
              ? `${formatCurrency(summary.best_month_profit, currency)} total`
              : '—'
          }
          icon={Award}
          accent="amber"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <KpiCard
          title="Highest Single Day"
          value={formatCurrency(summary?.highest_profit, currency)}
          subtitle={
            summary?.highest_profit_date
              ? `${summary.highest_profit_date} (${summary.highest_profit_record_id})`
              : '—'
          }
          icon={ArrowUpRight}
          accent="emerald"
        />
        <KpiCard
          title="Lowest Single Day"
          value={formatCurrency(summary?.lowest_profit, currency)}
          subtitle={
            summary?.lowest_profit_date
              ? `${summary.lowest_profit_date} (${summary.lowest_profit_record_id})`
              : '—'
          }
          icon={ArrowDownRight}
          accent="rose"
        />
        <KpiCard
          title="Best Weekday"
          value={summary?.best_weekday || '—'}
          subtitle={
            summary?.best_weekday_profit !== null && summary?.best_weekday_profit !== undefined
              ? `${formatCurrency(summary.best_weekday_profit, currency)} total`
              : '—'
          }
          icon={CalendarDays}
          accent="indigo"
        />
      </div>
    </div>
  );
}
