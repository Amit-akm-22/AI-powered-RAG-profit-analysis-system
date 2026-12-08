import React, { useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';

export function CollapsibleSection({ title, badge = null, defaultOpen = false, children }) {
  const [open, setOpen] = useState(defaultOpen);

  return (
    <div className="overflow-hidden rounded-xl border border-slate-300/85 bg-white shadow-sm dark:border-slate-700/80 dark:bg-slate-900">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between bg-slate-100/85 px-4 py-3 text-left text-xs font-bold text-slate-800 hover:bg-slate-200/70 dark:bg-slate-950/60 dark:text-slate-200 dark:hover:bg-slate-800/60"
      >
        <div className="flex items-center gap-2">
          {open ? (
            <ChevronDown className="h-3.5 w-3.5 text-slate-600 dark:text-slate-400" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 text-slate-600 dark:text-slate-400" />
          )}
          <span>{title}</span>
        </div>
        {badge !== null && badge !== undefined && (
          <span className="rounded bg-white px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-700 ring-1 ring-slate-300/70 dark:bg-slate-800 dark:text-slate-300 dark:ring-0">
            {badge}
          </span>
        )}
      </button>
      {open && (
        <div className="border-t border-slate-200 bg-white p-4 text-xs dark:border-slate-700/80 dark:bg-slate-900">
          {children}
        </div>
      )}
    </div>
  );
}
