import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  CloudOff,
  Link2,
  Loader2,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { driveApi, extractApiError } from '../services/api';
import { StatusBadge } from '../components/common/StatusBadge';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { formatDateTime } from '../utils/formatters';

export default function DriveIntegration() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [status, setStatus] = useState(null);
  const [lastSyncResult, setLastSyncResult] = useState(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [error, setError] = useState(null);
  const [bannerMsg, setBannerMsg] = useState(null);

  const loadStatus = useCallback(async () => {
    setLoading(true);
    try {
      const data = await driveApi.getStatus();
      setStatus(data);
      setSyncing(Boolean(data.sync_in_progress));
      if (data.sync_status === 'error' && data.last_error) {
        setError(data.last_error);
      }
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const connectedParam = searchParams.get('connected');
    const errorParam = searchParams.get('error');
    if (connectedParam === 'true') {
      setBannerMsg('Google Drive connected successfully. Click "Sync Now" to import profit_data.xlsx.');
      setSearchParams({});
    } else if (errorParam) {
      setError(`Google Drive OAuth error: ${errorParam}`);
      setSearchParams({});
    }
    loadStatus();
  }, [loadStatus, searchParams, setSearchParams]);

  const handleConnect = async () => {
    setConnecting(true);
    setError(null);
    setBannerMsg(null);
    try {
      const res = await driveApi.connect();
      if (res.connected) {
        setBannerMsg(res.message);
        await loadStatus();
      } else if (res.auth_url) {
        window.location.href = res.auth_url;
      }
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setConnecting(false);
    }
  };

  const handleDisconnect = async () => {
    setError(null);
    setBannerMsg(null);
    try {
      const res = await driveApi.disconnect();
      setBannerMsg(res.message);
      await loadStatus();
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  const handleSync = async (force = false) => {
    setSyncing(true);
    setError(null);
    setBannerMsg(null);
    try {
      const res = await driveApi.sync(force);
      setLastSyncResult(res);
      if (res.success) {
        setBannerMsg(res.message);
      } else {
        setError(res.message);
      }
      await loadStatus();
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setSyncing(false);
    }
  };

  const report = lastSyncResult?.validation_report || status?.validation_report;
  const valStatus = status?.validation_status || 'not_synced';
  const valVariant =
    valStatus === 'valid'
      ? 'success'
      : valStatus === 'valid_with_warnings'
      ? 'warning'
      : valStatus === 'failed'
      ? 'danger'
      : 'neutral';

  return (
    <div className="space-y-6">
      <ErrorBanner message={error} onRetry={loadStatus} />

      {bannerMsg && (
        <div className="flex items-center gap-2.5 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm text-indigo-800 dark:border-indigo-900/60 dark:bg-indigo-950/40 dark:text-indigo-200">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{bannerMsg}</span>
        </div>
      )}

      {loading ? (
        <div className="h-60 animate-pulse rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900" />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-300/85 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 bg-slate-100/80 px-6 py-5 dark:border-slate-800 dark:bg-slate-950/50">
            <div>
              <h2 className="text-base font-bold text-slate-950 dark:text-slate-100">
                Google Drive Workbook Sync
              </h2>
              <p className="mt-1 text-sm font-medium text-slate-600 dark:text-slate-400">
                Detects file updates automatically and validates records before updating your active dataset.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <StatusBadge variant={status?.connected ? 'success' : 'neutral'} dot>
                {status?.connected ? 'Connected' : 'Disconnected'}
              </StatusBadge>
              <StatusBadge variant={valVariant}>
                {valStatus === 'valid' ? 'Valid' : valStatus.replaceAll('_', ' ')}
              </StatusBadge>
            </div>
          </div>

          <dl className="grid grid-cols-1 gap-6 p-6 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <dt className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                Workbook Filename
              </dt>
              <dd className="mt-1.5 font-semibold text-slate-950 dark:text-slate-100">
                {status?.filename}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                Worksheet Name
              </dt>
              <dd className="mt-1.5 font-semibold text-slate-950 dark:text-slate-100">
                {status?.worksheet}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                Imported Records
              </dt>
              <dd className="mt-1.5 text-base font-bold tabular-nums text-indigo-700 dark:text-indigo-400">
                {status?.imported_records ?? 0}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                Rejected Records
              </dt>
              <dd className="mt-1.5 text-base font-bold tabular-nums text-slate-950 dark:text-slate-100">
                {status?.rejected_records ?? 0}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                Last Sync Time
              </dt>
              <dd className="mt-1.5 font-semibold text-slate-950 dark:text-slate-100">
                {formatDateTime(status?.last_sync_time)}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                Dataset Version
              </dt>
              <dd className="mt-1.5 font-mono text-xs font-medium text-slate-800 dark:text-slate-300">
                {status?.dataset_version || '—'}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                File Modified Time
              </dt>
              <dd className="mt-1.5 text-sm font-medium text-slate-800 dark:text-slate-300">
                {formatDateTime(status?.drive_modified_time)}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                Sync Status
              </dt>
              <dd className="mt-1.5 font-mono text-xs font-bold uppercase text-slate-800 dark:text-slate-300">
                {status?.sync_status}
              </dd>
            </div>
          </dl>

          {(!status?.oauth_configured || !status?.drive_file_id_configured) && (
            <div className="mx-6 mb-5 rounded-lg border border-amber-300 bg-amber-50 p-3.5 text-xs font-medium text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/40 dark:text-amber-200">
              <strong>Configuration Required:</strong>{' '}
              {!status?.oauth_configured && 'Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env. '}
              {!status?.drive_file_id_configured && 'Set GOOGLE_DRIVE_FILE_ID in backend/.env.'}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3 border-t border-slate-200 bg-slate-50 px-6 py-4 dark:border-slate-800 dark:bg-slate-950/35">
            {!status?.connected ? (
              <button
                type="button"
                disabled={connecting}
                onClick={handleConnect}
                className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {connecting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Link2 className="h-4 w-4" />}
                Connect Google Drive
              </button>
            ) : (
              <>
                <button
                  type="button"
                  disabled={syncing}
                  onClick={() => handleSync(false)}
                  className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  <RefreshCw className={`h-4 w-4 ${syncing ? 'animate-spin' : ''}`} />
                  {syncing ? 'Synchronizing...' : 'Sync Now'}
                </button>
                <button
                  type="button"
                  disabled={syncing}
                  onClick={() => handleSync(true)}
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                >
                  Force Re-Sync
                </button>
                <button
                  type="button"
                  disabled={syncing}
                  onClick={handleDisconnect}
                  className="inline-flex items-center gap-2 rounded-lg border border-rose-300 bg-white px-4 py-2.5 text-sm font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50 dark:border-rose-900/60 dark:bg-transparent dark:text-rose-400 dark:hover:bg-rose-950/40"
                >
                  <CloudOff className="h-4 w-4" />
                  Disconnect
                </button>
              </>
            )}
          </div>

          {syncing && (
            <div className="mx-6 mb-5 mt-3 flex items-center gap-2.5 rounded-lg border border-indigo-200 bg-indigo-50 px-4 py-3 text-xs font-medium text-indigo-800 dark:border-indigo-900/60 dark:bg-indigo-950/30 dark:text-indigo-300">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Checking Google Drive workbook and validating records...</span>
            </div>
          )}
        </div>
      )}

      {report && (
        <div className="overflow-hidden rounded-xl border border-slate-300/85 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-slate-100/80 px-6 py-4 dark:border-slate-800 dark:bg-slate-950/50">
            <div className="flex items-center gap-2.5">
              <ShieldCheck className="h-5 w-5 text-slate-700 dark:text-slate-300" />
              <h3 className="text-base font-bold text-slate-950 dark:text-slate-100">
                Data Validation Summary
              </h3>
            </div>
            <div className="flex flex-wrap gap-2 text-xs">
              <StatusBadge variant="success">Valid: {report.valid_records_count}</StatusBadge>
              <StatusBadge variant={report.critical_error_count > 0 ? 'danger' : 'neutral'}>
                Errors: {report.critical_error_count}
              </StatusBadge>
              <StatusBadge variant={report.warning_count > 0 ? 'warning' : 'neutral'}>
                Warnings: {report.warning_count}
              </StatusBadge>
            </div>
          </div>

          <div className="p-6 pt-4">
            {report.critical_error_count === 0 && report.warning_count === 0 ? (
              <p className="flex items-center gap-2 text-sm font-medium text-emerald-800 dark:text-emerald-300">
                <CheckCircle2 className="h-4 w-4" />
                All {report.valid_records_count} records verified with zero schema, date, or consistency errors.
              </p>
            ) : (
              <div className="space-y-4">
                {report.critical_errors?.length > 0 && (
                  <div>
                    <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-rose-700 dark:text-rose-400">
                      <XCircle className="h-4 w-4" /> Critical Errors (Previous Dataset Preserved)
                    </h4>
                    <ul className="space-y-2">
                      {report.critical_errors.map((issue, idx) => (
                        <li
                          key={idx}
                          className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 font-mono text-xs text-rose-800 dark:border-rose-900/50 dark:bg-rose-950/30 dark:text-rose-200"
                        >
                          {issue.formatted_message}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {report.warnings?.length > 0 && (
                  <div>
                    <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-amber-700 dark:text-amber-400">
                      <AlertTriangle className="h-4 w-4" /> Warnings
                    </h4>
                    <ul className="space-y-2">
                      {report.warnings.slice(0, 25).map((issue, idx) => (
                        <li
                          key={idx}
                          className="rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 font-mono text-xs text-amber-800 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-200"
                        >
                          {issue.formatted_message}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
