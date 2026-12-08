import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  BarChart3,
  CloudCog,
  FileSpreadsheet,
  LayoutDashboard,
  MessageSquareText,
  SearchCode,
  TrendingUp,
} from 'lucide-react';

const ADMIN_NAV_ITEMS = [
  { to: '.', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: 'analytics', label: 'Analytics', icon: BarChart3, end: false },
  { to: 'drive', label: 'Google Drive', icon: CloudCog, end: false },
  { to: 'documents', label: 'Profit Records', icon: FileSpreadsheet, end: false },
  { to: 'inspector', label: 'Search Inspector', icon: SearchCode, end: false },
];

export function Sidebar({ open, onClose }) {
  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-300/85 bg-white shadow-sm transition-transform duration-200 dark:border-slate-800 dark:bg-slate-900 lg:static lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center gap-3 border-b border-slate-300/80 px-5 dark:border-slate-800">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm">
            <TrendingUp className="h-4 w-4" />
          </div>
          <div>
            <span className="block text-sm font-bold tracking-tight text-slate-950 dark:text-slate-100">
              ProfitLens
            </span>
            <span className="block text-xs font-medium text-slate-600 dark:text-slate-400">
              Admin Console
            </span>
          </div>
        </div>

        <nav className="flex-1 space-y-1.5 p-4">
          {ADMIN_NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={onClose}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3.5 py-2.5 text-sm font-semibold transition-colors ${
                  isActive
                    ? 'border border-indigo-200 bg-indigo-50 text-indigo-800 dark:border-indigo-500/25 dark:bg-indigo-950/60 dark:text-indigo-300'
                    : 'text-slate-700 hover:bg-slate-100 hover:text-slate-950 dark:text-slate-400 dark:hover:bg-slate-800/70 dark:hover:text-slate-100'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-300/80 bg-slate-50/75 p-4 dark:border-slate-800 dark:bg-slate-900">
          <NavLink
            to="/chat"
            onClick={onClose}
            className="flex items-center gap-3 rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm font-semibold text-slate-800 shadow-xs transition-colors hover:border-indigo-300 hover:bg-indigo-50/60 dark:border-slate-700 dark:bg-slate-800/60 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <MessageSquareText className="h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-400" />
            <span>Open User Chat</span>
          </NavLink>
        </div>
      </aside>
    </>
  );
}
