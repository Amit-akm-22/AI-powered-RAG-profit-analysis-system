import React from 'react';
import { FileSpreadsheet, Moon, Plus, Sun, Trash2, TrendingUp } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { formatNumber } from '../../utils/formatters';

export function ChatShell({
  children,
  datasetStatus = null,
  messageCount = 0,
  onNewChat = null,
  onClear = null,
}) {
  const { theme, toggleTheme } = useTheme();
  const isLoaded = Boolean(datasetStatus?.dataset_loaded && (datasetStatus?.record_count || 0) > 0);
  const workbookName = datasetStatus?.filename || 'profit_data.xlsx';
  const recordCount = datasetStatus?.record_count || 0;

  return (
    <div className="relative flex h-screen flex-col overflow-hidden bg-[#eef2f6] text-slate-900 dark:bg-[#080c14] dark:text-slate-100">
      {/* Subtle ambient glow (primarily deepens dark theme without washing out light canvas) */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-x-0 top-0 z-0 h-[360px] bg-[radial-gradient(ellipse_75%_55%_at_50%_-15%,rgba(99,102,241,0.06),transparent)] dark:bg-[radial-gradient(ellipse_75%_55%_at_50%_-15%,rgba(99,102,241,0.18),transparent)]"
      />

      {/* Sticky Unified Header */}
      <header className="relative z-20 shrink-0 border-b border-slate-300/80 bg-white shadow-sm shadow-slate-900/[0.03] backdrop-blur-xl dark:border-white/[0.08] dark:bg-[#0b101b]/90 dark:shadow-none">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          {/* Left: Brand Identity */}
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 via-indigo-600 to-violet-600 text-white shadow-md shadow-indigo-500/25 ring-1 ring-white/20">
              <TrendingUp className="h-[18px] w-[18px]" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="text-[15px] font-bold tracking-tight text-slate-950 dark:text-white">
                  ProfitLens
                </span>
                <span className="hidden rounded-full border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700 dark:border-indigo-500/25 dark:bg-indigo-500/15 dark:text-indigo-300 sm:inline-flex">
                  Assistant
                </span>
              </div>
              <p className="hidden truncate text-xs font-medium text-slate-600 dark:text-slate-400 sm:block">
                Verified Excel Profit Insights
              </p>
            </div>
          </div>

          {/* Right: Live Workbook Pill + Conversation Actions + Theme Toggle */}
          <div className="flex items-center gap-2 sm:gap-2.5">
            {datasetStatus && (
              <div
                title={
                  isLoaded
                    ? `${workbookName} (${recordCount} records loaded)`
                    : 'Workbook awaiting sync'
                }
                className={`hidden items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-semibold md:inline-flex ${
                  isLoaded
                    ? 'border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-300'
                    : 'border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-300'
                }`}
              >
                <span
                  className={`h-2 w-2 rounded-full ${
                    isLoaded ? 'bg-emerald-600 dark:bg-emerald-400' : 'bg-amber-600 dark:bg-amber-400'
                  }`}
                />
                <FileSpreadsheet className="h-3.5 w-3.5" />
                <span className="max-w-[150px] truncate">{workbookName}</span>
                {isLoaded && (
                  <>
                    <span className="opacity-50">·</span>
                    <span className="tabular-nums">{formatNumber(recordCount)} rows</span>
                  </>
                )}
              </div>
            )}

            {onNewChat && (
              <button
                type="button"
                onClick={onNewChat}
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 text-xs font-semibold text-slate-800 shadow-xs transition-all hover:border-slate-400 hover:bg-slate-100 dark:border-white/[0.12] dark:bg-white/[0.05] dark:text-slate-100 dark:hover:border-white/[0.2] dark:hover:bg-white/[0.1]"
              >
                <Plus className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
                <span>New Chat</span>
              </button>
            )}

            {onClear && messageCount > 0 && (
              <button
                type="button"
                onClick={onClear}
                title="Clear conversation"
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 text-xs font-semibold text-slate-700 transition-all hover:border-rose-300 hover:bg-rose-50 hover:text-rose-700 dark:border-white/[0.12] dark:bg-white/[0.05] dark:text-slate-300 dark:hover:border-rose-500/30 dark:hover:bg-rose-500/10 dark:hover:text-rose-300"
              >
                <Trash2 className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Clear</span>
              </button>
            )}

            <div className="mx-0.5 hidden h-5 w-px bg-slate-300 dark:bg-white/[0.12] sm:block" />

            <button
              type="button"
              onClick={toggleTheme}
              className="flex h-9 w-9 items-center justify-center rounded-xl border border-slate-300 bg-white text-slate-700 transition-all hover:border-slate-400 hover:bg-slate-100 dark:border-white/[0.12] dark:bg-white/[0.05] dark:text-slate-200 dark:hover:border-white/[0.2] dark:hover:bg-white/[0.1]"
              aria-label="Toggle color theme"
              title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </header>

      {/* Main Content Workspace */}
      <div className="relative z-10 flex min-h-0 flex-1 flex-col">{children}</div>
    </div>
  );
}
