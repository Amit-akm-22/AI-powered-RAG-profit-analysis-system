import React from 'react';
import { Link } from 'react-router-dom';
import { CloudCog, RefreshCw } from 'lucide-react';
import { StatusBadge } from '../common/StatusBadge';
import { formatDateTime } from '../../utils/formatters';

export function SyncSummaryCard({ driveStatus, syncing, onSync }) {
  const connected = driveStatus?.connected;
  const valStatus = driveStatus?.validation_status || 'not_synced';

  const valVariant =
    valStatus === 'valid'
      ? 'success'
      : valStatus === 'valid_with_warnings'
      ? 'warning'
      : valStatus === 'failed'
      ? 'danger'
      : 'neutral';

  return (
    <div className="overflow-hidden rounded-xl border border-slate-300/85 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-slate-100/80 px-6 py-4 dark:border-slate-800 dark:bg-slate-950/50">
        <div className="flex items-center gap-2.5">
          <CloudCog className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
          <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
            Data Source & Sync Status
          </h2>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge variant={connected ? 'success' : 'neutral'} dot>
            {connected ? 'Drive Connected' : 'Drive Disconnected'}
          </StatusBadge>
          <StatusBadge variant={valVariant}>
            {valStatus === 'valid' ? 'Validated' : valStatus.replaceAll('_', ' ')}
          </StatusBadge>
        </div>
      </div>

      <dl className="grid grid-cols-2 gap-6 px-6 py-5 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
            Workbook
          </dt>
          <dd className="mt-1.5 font-semibold text-slate-950 dark:text-slate-100">
            {driveStatus?.filename || 'profit_data.xlsx'}
          </dd>
        </div>
        <div>
          <dt className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
            Worksheet
          </dt>
          <dd className="mt-1.5 font-semibold text-slate-950 dark:text-slate-100">
            {driveStatus?.worksheet || 'Profit Records'}
          </dd>
        </div>
        <div>
          <dt className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
            Last Sync
          </dt>
          <dd className="mt-1.5 font-semibold text-slate-950 dark:text-slate-100">
            {formatDateTime(driveStatus?.last_sync_time)}
          </dd>
        </div>
        <div>
          <dt className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
            Imported / Rejected
          </dt>
          <dd className="mt-1.5 font-semibold tabular-nums text-slate-950 dark:text-slate-100">
            {driveStatus?.imported_records ?? 0} / {driveStatus?.rejected_records ?? 0}
          </dd>
        </div>
      </dl>

      <div className="flex flex-wrap items-center gap-3 border-t border-slate-200 bg-slate-50 px-6 py-3.5 dark:border-slate-800 dark:bg-slate-950/35">
        {connected && (
          <button
            type="button"
            disabled={syncing}
            onClick={onSync}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} />
            {syncing ? 'Syncing...' : 'Sync Now'}
          </button>
        )}
        <Link
          to="/admin/drive"
          className="inline-flex items-center rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
        >
          Manage Google Drive
        </Link>
      </div>
    </div>
  );
}
