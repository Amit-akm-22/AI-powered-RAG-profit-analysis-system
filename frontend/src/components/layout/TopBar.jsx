import React from 'react';
import { Menu, Moon, Sun } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { StatusBadge } from '../common/StatusBadge';

export function TopBar({ title, systemStatus, onOpenSidebar }) {
  const { theme, toggleTheme } = useTheme();
  const isReady = systemStatus?.dataset_loaded;

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-slate-300/80 bg-white px-5 shadow-xs dark:border-slate-800 dark:bg-slate-900/95 sm:px-8">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenSidebar}
          className="rounded-lg p-2 text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 lg:hidden"
          aria-label="Toggle navigation"
        >
          <Menu className="h-5 w-5" />
        </button>
        <h1 className="text-lg font-bold tracking-tight text-slate-950 dark:text-slate-100">
          {title}
        </h1>
      </div>

      <div className="flex items-center gap-3">
        {systemStatus && (
          <div className="hidden items-center gap-2 sm:flex">
            <StatusBadge variant={isReady ? 'success' : 'warning'} dot>
              {isReady ? `${systemStatus.record_count} Records` : 'Awaiting Sync'}
            </StatusBadge>
            <StatusBadge variant={systemStatus.drive_connected ? 'info' : 'neutral'} dot>
              {systemStatus.drive_connected ? 'Drive Connected' : 'Drive Disconnected'}
            </StatusBadge>
          </div>
        )}

        <button
          type="button"
          onClick={toggleTheme}
          className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-300 bg-white text-slate-700 transition-colors hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
          aria-label="Toggle color theme"
        >
          {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
      </div>
    </header>
  );
}
