import React from 'react';
import {
  ArrowUpRight,
  Award,
  BarChart3,
  Calendar,
  CalendarDays,
  Scale,
  TrendingUp,
} from 'lucide-react';

const SUGGESTIONS = [
  {
    question: 'Total profit in January',
    hint: 'Single month total',
    icon: TrendingUp,
  },
  {
    question: 'Compare January and February',
    hint: 'Side-by-side comparison',
    icon: Scale,
  },
  {
    question: 'Profit of the first 7 days',
    hint: 'Custom day range',
    icon: CalendarDays,
  },
  {
    question: 'Which month performed best?',
    hint: 'Top earning month',
    icon: Award,
  },
  {
    question: 'Thursday profit in January',
    hint: 'Weekday breakdown',
    icon: Calendar,
  },
  {
    question: 'Monthly profit breakdown',
    hint: 'Full-year overview',
    icon: BarChart3,
  },
];

export function SuggestedQuestions({ onSelect, disabled = false }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {SUGGESTIONS.map((item) => {
        const Icon = item.icon;
        return (
          <button
            key={item.question}
            type="button"
            disabled={disabled}
            onClick={() => onSelect(item.question)}
            className="group flex items-center gap-3.5 rounded-2xl border border-slate-300/90 bg-white px-4 py-3.5 text-left shadow-sm transition-all duration-150 hover:-translate-y-0.5 hover:border-indigo-400 hover:shadow-md hover:shadow-indigo-500/10 disabled:pointer-events-none disabled:opacity-50 dark:border-white/[0.08] dark:bg-white/[0.04] dark:hover:border-indigo-400/40 dark:hover:bg-white/[0.07]"
          >
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-slate-200 bg-slate-100 text-slate-700 transition-colors group-hover:border-indigo-200 group-hover:bg-indigo-50 group-hover:text-indigo-700 dark:border-white/[0.06] dark:bg-white/[0.06] dark:text-slate-300 dark:group-hover:bg-indigo-500/20 dark:group-hover:text-indigo-300">
              <Icon className="h-4 w-4" />
            </div>

            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-slate-900 transition-colors group-hover:text-indigo-950 dark:text-slate-100 dark:group-hover:text-white">
                {item.question}
              </p>
              <p className="mt-0.5 text-xs font-medium text-slate-600 dark:text-slate-400">
                {item.hint}
              </p>
            </div>

            <ArrowUpRight className="h-4 w-4 shrink-0 text-slate-400 transition-all group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-indigo-600 dark:text-slate-500 dark:group-hover:text-indigo-400" />
          </button>
        );
      })}
    </div>
  );
}
