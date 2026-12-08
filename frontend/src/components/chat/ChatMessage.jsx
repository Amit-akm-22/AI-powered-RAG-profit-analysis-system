import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Calculator,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Cpu,
  FileSpreadsheet,
  Info,
  Sparkles,
} from 'lucide-react';
import { formatCurrency, formatMs, formatNumber } from '../../utils/formatters';

function formatConditionChip(cond) {
  if (!cond || typeof cond !== 'object') return null;
  const opMap = { gt: '>', gte: '>=', lt: '<', lte: '<=', eq: '=' };
  if (cond.operator === 'between') {
    return `between ${cond.value} and ${cond.upper_value}`;
  }
  return `${opMap[cond.operator] || cond.operator} ${cond.value}`;
}

function buildFilterChips(filters = {}) {
  const chips = [];
  if (filters.start_date && filters.end_date) {
    chips.push({ label: 'Period', value: `${filters.start_date} to ${filters.end_date}` });
  } else if (filters.start_date) {
    chips.push({ label: 'From', value: filters.start_date });
  } else if (filters.end_date) {
    chips.push({ label: 'To', value: filters.end_date });
  }

  if (Array.isArray(filters.months) && filters.months.length > 0) {
    chips.push({ label: 'Months', value: filters.months.join(', ') });
  }
  if (Array.isArray(filters.weekdays) && filters.weekdays.length > 0) {
    chips.push({ label: 'Days', value: filters.weekdays.join(', ') });
  }
  if (Array.isArray(filters.categories) && filters.categories.length > 0) {
    chips.push({ label: 'Categories', value: filters.categories.join(', ') });
  }
  if (Array.isArray(filters.currencies) && filters.currencies.length > 0) {
    chips.push({ label: 'Currency', value: filters.currencies.join(', ') });
  }
  if (Array.isArray(filters.record_ids) && filters.record_ids.length > 0) {
    chips.push({ label: 'Records', value: filters.record_ids.join(', ') });
  }
  if (filters.profit_filter) {
    const condText = formatConditionChip(filters.profit_filter);
    if (condText) chips.push({ label: 'Profit', value: condText });
  }
  if (filters.group_by) {
    chips.push({ label: 'Grouped By', value: filters.group_by });
  }
  if (filters.group_filter) {
    const condText = formatConditionChip(filters.group_filter);
    const metric = filters.group_metric || 'total';
    if (condText) chips.push({ label: `Group (${metric})`, value: condText });
  }
  return chips;
}

/**
 * Normalize or strip raw pipe-table blocks inside assistant text:
 * - When structured cards/tables already render below, remove redundant pipe tables from prose.
 * - Otherwise extract multi-line OR collapsed single-line pipe tables into clean { type: 'table', headers, rows } blocks.
 */
function parseAnswerBlocks(rawText = '', hasStructuredView = false) {
  if (!rawText) return [];

  const expanded = rawText.replace(/\|\s+\|(?=[-\s:|A-Za-z0-9₹+])/g, '|\n|');
  const lines = expanded.split('\n');
  const blocks = [];
  let proseBuf = [];
  let idx = 0;

  const flushProse = () => {
    const joined = proseBuf.join('\n').trim();
    if (joined) blocks.push({ type: 'markdown', content: joined });
    proseBuf = [];
  };

  const isSeparatorLine = (line) =>
    /^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$/.test(line);

  const parsePipeRow = (line) =>
    line
      .trim()
      .replace(/^\|/, '')
      .replace(/\|$/, '')
      .split('|')
      .map((cell) => cell.trim());

  while (idx < lines.length) {
    const cur = lines[idx];
    const next = lines[idx + 1];
    if (cur && cur.includes('|') && next && isSeparatorLine(next)) {
      flushProse();
      const headers = parsePipeRow(cur);
      idx += 2;
      const rows = [];
      while (idx < lines.length && lines[idx].trim().startsWith('|')) {
        rows.push(parsePipeRow(lines[idx]));
        idx += 1;
      }
      if (!hasStructuredView && headers.length > 0 && rows.length > 0) {
        blocks.push({ type: 'table', headers, rows });
      }
      continue;
    }
    proseBuf.push(cur);
    idx += 1;
  }
  flushProse();
  return blocks;
}

function getHeroMetricDisplay(calc, appliedFilters) {
  if (!calc || calc.result === null || calc.result === undefined) return null;
  if (calc.operation === 'compare') return null;

  const op = calc.operation;
  const currency = calc.currency || 'INR';
  const groupBy = appliedFilters?.group_by;

  if (op === 'count') {
    const unit = groupBy ? `${groupBy}(s)` : calc.matching_records === 1 ? 'record' : 'records';
    return {
      label: groupBy ? `Qualifying ${groupBy}s` : 'Matching Records',
      value: `${formatNumber(calc.result)} ${unit}`,
    };
  }
  if (op === 'list') {
    return {
      label: 'Matching Records',
      value: `${formatNumber(calc.matching_records)} ${calc.matching_records === 1 ? 'record' : 'records'}`,
    };
  }
  if (typeof calc.result === 'string') {
    return {
      label: groupBy ? `Top ${groupBy}` : 'Result',
      value: calc.result,
    };
  }

  const labelMap = {
    sum: 'Total Profit',
    average: 'Average Profit',
    min: 'Minimum Profit',
    max: 'Maximum Profit',
    group_sum: 'Combined Profit',
    growth: 'Total Profit',
    explain: 'Total Profit',
  };

  return {
    label: labelMap[op] || 'Verified Profit',
    value: formatCurrency(calc.result, currency),
  };
}

function GroupedBreakdownTable({ items, groupBy, currency, metricFocus = 'total' }) {
  if (!items || items.length === 0) return null;

  const groupLabel = groupBy
    ? groupBy.charAt(0).toUpperCase() + groupBy.slice(1)
    : 'Group';
  const showGrowth = items.some((g) => g.growth_percent !== null && g.growth_percent !== undefined);
  const peakVal =
    items.length > 1 ? Math.max(...items.map((g) => Number(g.total_profit) || 0)) : null;

  const totalRecords = items.reduce((acc, g) => acc + (Number(g.record_count) || 0), 0);
  const combinedTotal = items.reduce((acc, g) => acc + (Number(g.total_profit) || 0), 0);
  const overallAvg = totalRecords > 0 ? combinedTotal / totalRecords : 0;

  return (
    <div className="mt-4 overflow-hidden rounded-xl border border-slate-300/85 bg-white shadow-xs dark:border-white/[0.1] dark:bg-[#0b101b]">
      <div className="flex items-center justify-between border-b border-slate-300/80 bg-slate-100 px-4 py-2.5 dark:border-white/[0.08] dark:bg-white/[0.04]">
        <span className="text-xs font-bold tracking-tight text-slate-800 dark:text-slate-100">
          {groupLabel} Breakdown
        </span>
        <span className="rounded-md bg-white px-2 py-0.5 text-[11px] font-semibold text-slate-700 ring-1 ring-slate-300/70 dark:bg-white/[0.06] dark:text-slate-300 dark:ring-white/[0.08]">
          {items.length} {items.length === 1 ? groupLabel.toLowerCase() : `${groupLabel.toLowerCase()}s`}
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-slate-200 text-[13px] dark:divide-white/[0.07]">
          <thead>
            <tr className="bg-slate-100/75 text-left text-[11px] font-bold uppercase tracking-wider text-slate-700 dark:bg-white/[0.025] dark:text-slate-300">
              <th className="px-4 py-2.5">{groupLabel}</th>
              <th className="px-4 py-2.5 text-right">Records</th>
              <th className="px-4 py-2.5 text-right">Daily Avg</th>
              {showGrowth && <th className="px-4 py-2.5 text-right">MoM</th>}
              <th className="px-4 py-2.5 text-right">Total Profit</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200/80 dark:divide-white/[0.05]">
            {items.map((row) => {
              const isPeak = peakVal !== null && Number(row.total_profit) === peakVal;
              const pct = row.growth_percent;
              return (
                <tr
                  key={row.key}
                  className="odd:bg-white even:bg-slate-50/75 transition-colors hover:bg-indigo-50/50 dark:odd:bg-transparent dark:even:bg-white/[0.015] dark:hover:bg-white/[0.04]"
                >
                  <td className="px-4 py-2.5 font-semibold text-slate-900 dark:text-slate-100">
                    <div className="flex items-center gap-2">
                      <span>{row.key}</span>
                      {isPeak && (
                        <span className="rounded-md border border-emerald-200 bg-emerald-100/80 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-800 dark:border-emerald-500/25 dark:bg-emerald-500/15 dark:text-emerald-300">
                          Peak
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-2.5 text-right font-medium tabular-nums text-slate-700 dark:text-slate-300">
                    {formatNumber(row.record_count)}
                  </td>
                  <td
                    className={`px-4 py-2.5 text-right tabular-nums ${
                      metricFocus === 'average'
                        ? 'font-bold text-slate-950 dark:text-white'
                        : 'font-medium text-slate-700 dark:text-slate-300'
                    }`}
                  >
                    {formatCurrency(row.average_profit, currency)}
                  </td>
                  {showGrowth && (
                    <td className="px-4 py-2.5 text-right tabular-nums">
                      {pct === null || pct === undefined ? (
                        <span className="text-slate-500 dark:text-slate-500">—</span>
                      ) : (
                        <span
                          className={`inline-flex items-center gap-0.5 text-xs font-semibold ${
                            pct >= 0
                              ? 'text-emerald-700 dark:text-emerald-400'
                              : 'text-rose-700 dark:text-rose-400'
                          }`}
                        >
                          {pct >= 0 ? (
                            <ArrowUpRight className="h-3 w-3" />
                          ) : (
                            <ArrowDownRight className="h-3 w-3" />
                          )}
                          {pct >= 0 ? `+${pct.toFixed(1)}%` : `${pct.toFixed(1)}%`}
                        </span>
                      )}
                    </td>
                  )}
                  <td className="px-4 py-2.5 text-right font-bold tabular-nums text-slate-950 dark:text-white">
                    {formatCurrency(row.total_profit, currency)}
                  </td>
                </tr>
              );
            })}
          </tbody>
          {items.length > 1 && (
            <tfoot>
              <tr className="border-t-2 border-slate-300 bg-slate-100 font-bold text-slate-950 dark:border-white/[0.12] dark:bg-white/[0.04] dark:text-white">
                <td className="px-4 py-2.5">Total</td>
                <td className="px-4 py-2.5 text-right tabular-nums">{formatNumber(totalRecords)}</td>
                <td className="px-4 py-2.5 text-right font-semibold tabular-nums text-slate-800 dark:text-slate-200">
                  {formatCurrency(overallAvg, currency)}
                </td>
                {showGrowth && <td className="px-4 py-2.5 text-right text-slate-500">—</td>}
                <td className="px-4 py-2.5 text-right tabular-nums">
                  {formatCurrency(combinedTotal, currency)}
                </td>
              </tr>
            </tfoot>
          )}
        </table>
      </div>
    </div>
  );
}

function ComparisonCards({ items, summary, currency }) {
  if (!items || items.length === 0) return null;
  const highestLabel = summary?.higher_period;

  return (
    <div className="mt-4 space-y-2.5">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {items.map((item) => {
          const isLeader = highestLabel && item.label === highestLabel;
          return (
            <div
              key={item.label}
              className={`rounded-xl border p-4 ${
                isLeader
                  ? 'border-indigo-300 bg-indigo-50/75 dark:border-indigo-500/30 dark:bg-indigo-500/[0.08]'
                  : 'border-slate-300/85 bg-slate-100/80 dark:border-white/[0.08] dark:bg-[#0b101b]'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
                  {item.label}
                </span>
                {isLeader && (
                  <span className="rounded-md bg-indigo-600 px-2 py-0.5 text-[10px] font-semibold text-white dark:bg-indigo-500/30 dark:text-indigo-200">
                    Higher
                  </span>
                )}
              </div>
              <p className="mt-1.5 text-xl font-bold tracking-tight tabular-nums text-slate-950 dark:text-white">
                {formatCurrency(item.total_profit, item.currency || currency)}
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs font-medium text-slate-700 dark:text-slate-300">
                <span className="tabular-nums">{item.record_count} records</span>
                <span className="text-slate-400">·</span>
                <span className="tabular-nums">
                  Avg {formatCurrency(item.average_profit, item.currency || currency)}
                </span>
                <span className="text-slate-400">·</span>
                <span className="tabular-nums">
                  Range {item.min_profit}–{item.max_profit}
                </span>
              </div>
            </div>
          );
        })}
      </div>

      {summary && summary.difference !== undefined && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-300/80 bg-slate-100 px-4 py-2.5 text-xs dark:border-white/[0.08] dark:bg-[#0b101b]">
          <span className="font-semibold text-slate-700 dark:text-slate-300">
            Variance ({summary.target_label} vs {summary.baseline_label}):
          </span>
          <span className="font-bold tabular-nums text-slate-950 dark:text-white">
            {Number(summary.difference) >= 0 ? '+' : ''}
            {formatCurrency(summary.difference, currency)}
            {summary.percent_change !== null && summary.percent_change !== undefined && (
              <span
                className={`ml-1.5 ${
                  Number(summary.percent_change) >= 0
                    ? 'text-emerald-700 dark:text-emerald-400'
                    : 'text-rose-700 dark:text-rose-400'
                }`}
              >
                ({Number(summary.percent_change) >= 0 ? '+' : ''}
                {summary.percent_change}%)
              </span>
            )}
          </span>
        </div>
      )}
    </div>
  );
}

function InlineRecordListTable({ records, totalCount }) {
  if (!records || records.length === 0) return null;
  const shown = records.slice(0, 10);

  return (
    <div className="mt-4 overflow-hidden rounded-xl border border-slate-300/85 bg-white shadow-xs dark:border-white/[0.1] dark:bg-[#0b101b]">
      <div className="flex items-center justify-between border-b border-slate-300/80 bg-slate-100 px-4 py-2.5 dark:border-white/[0.08] dark:bg-white/[0.04]">
        <span className="text-xs font-bold tracking-tight text-slate-800 dark:text-slate-100">
          Matching Profit Records
        </span>
        <span className="rounded-md bg-white px-2 py-0.5 text-[11px] font-semibold text-slate-700 ring-1 ring-slate-300/70 dark:bg-white/[0.06] dark:text-slate-300 dark:ring-white/[0.08]">
          Showing {shown.length} of {formatNumber(totalCount || records.length)}
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-slate-200 text-[13px] dark:divide-white/[0.07]">
          <thead>
            <tr className="bg-slate-100/75 text-left text-[11px] font-bold uppercase tracking-wider text-slate-700 dark:bg-white/[0.025] dark:text-slate-300">
              <th className="px-4 py-2.5">Record</th>
              <th className="px-4 py-2.5">Date</th>
              <th className="px-4 py-2.5">Day</th>
              <th className="px-4 py-2.5">Category</th>
              <th className="px-4 py-2.5 text-right">Profit</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200/80 dark:divide-white/[0.05]">
            {shown.map((rec) => (
              <tr
                key={rec.record_id}
                className="odd:bg-white even:bg-slate-50/75 transition-colors hover:bg-indigo-50/50 dark:odd:bg-transparent dark:even:bg-white/[0.015] dark:hover:bg-white/[0.04]"
              >
                <td className="px-4 py-2 font-mono text-xs font-semibold text-indigo-700 dark:text-indigo-400">
                  {rec.record_id}
                </td>
                <td className="px-4 py-2 font-medium tabular-nums text-slate-900 dark:text-slate-100">
                  {rec.date}
                </td>
                <td className="px-4 py-2 text-slate-700 dark:text-slate-300">{rec.day}</td>
                <td className="px-4 py-2 text-slate-700 dark:text-slate-300">{rec.category}</td>
                <td className="px-4 py-2 text-right font-bold tabular-nums text-slate-950 dark:text-white">
                  {formatCurrency(rec.profit, rec.currency)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function ChatMessage({ item }) {
  const [activeTab, setActiveTab] = useState(null);
  const [copied, setCopied] = useState(false);
  const isUser = item.role === 'user';

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-gradient-to-br from-indigo-600 to-indigo-500 px-4 py-3 text-[15px] font-medium leading-relaxed text-white shadow-sm shadow-indigo-500/20 sm:max-w-xl">
          {item.content}
        </div>
      </div>
    );
  }

  const calc = item.calculation_result;
  const appliedFilters = item.applied_filters || calc?.applied_filters || {};
  const filterChips = buildFilterChips(appliedFilters);
  const groupedResults = calc?.grouped_results || [];
  const comparisonResults = calc?.comparison_results || [];
  const comparisonSummary = calc?.comparison_summary || null;
  const sourceRecords = item.source_records || calc?.records_preview || [];
  const sourceIds = item.source_record_ids || calc?.record_ids || [];
  const totalSourceRecords =
    item.total_source_records ?? calc?.total_record_ids_count ?? sourceIds.length;
  const retrieval = item.retrieval_trace;
  const tokenUsage = item.token_usage;
  const latencies = item.latencies;

  const hasGroupedTable = groupedResults.length > 0;
  const hasComparisonCards = comparisonResults.length > 0;
  const hasInlineListTable = calc?.operation === 'list' && sourceRecords.length > 0;
  const hasStructuredView = hasGroupedTable || hasComparisonCards || hasInlineListTable;

  const heroMetric = getHeroMetricDisplay(calc, appliedFilters);
  const contentBlocks = parseAnswerBlocks(item.content, hasStructuredView);

  const hasSources = sourceIds.length > 0 || sourceRecords.length > 0;
  const hasCalc = Boolean(calc || Object.keys(appliedFilters).length > 0);
  const hasDetails = Boolean(tokenUsage || latencies || retrieval);

  const toggleTab = (tab) => setActiveTab((prev) => (prev === tab ? null : tab));

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(item.content || '');
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard unavailable in insecure context
    }
  };

  const pillClass = (tab) =>
    `inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition-colors ${
      activeTab === tab
        ? 'bg-indigo-600 text-white shadow-xs dark:bg-indigo-500/25 dark:text-indigo-200 dark:ring-1 dark:ring-indigo-400/35'
        : 'text-slate-700 hover:bg-slate-200/75 hover:text-slate-950 dark:text-slate-300 dark:hover:bg-white/[0.08] dark:hover:text-white'
    }`;

  return (
    <div className="flex items-start gap-3">
      <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-indigo-200 bg-indigo-100 text-indigo-700 dark:border-indigo-400/25 dark:bg-indigo-500/20 dark:text-indigo-300">
        <Sparkles className="h-4 w-4" />
      </div>

      <div className="min-w-0 flex-1 rounded-2xl border border-slate-300/90 bg-white px-5 py-4 shadow-sm dark:border-white/[0.09] dark:bg-[#0f1624]">
        {/* Section 1: Highlighted Metric Banner */}
        {heroMetric && (
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-indigo-200/90 border-l-4 border-l-indigo-600 bg-indigo-50/70 px-4 py-3 dark:border-white/[0.08] dark:border-l-indigo-500 dark:bg-indigo-500/[0.08]">
            <div className="flex flex-wrap items-baseline gap-2.5">
              <span className="text-[11px] font-bold uppercase tracking-wider text-indigo-800 dark:text-indigo-300">
                {heroMetric.label}
              </span>
              <span className="text-lg font-bold tracking-tight tabular-nums text-slate-950 dark:text-white">
                {heroMetric.value}
              </span>
            </div>
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-700 dark:text-slate-300">
              {!(calc.operation === 'count' && !appliedFilters.group_by) && (
                <span className="rounded-md bg-white/85 px-2 py-0.5 tabular-nums ring-1 ring-indigo-200/80 dark:bg-white/[0.06] dark:ring-white/[0.08]">
                  {formatNumber(calc.matching_records)} records
                </span>
              )}
              {item.source?.worksheet && (
                <span className="hidden text-slate-600 dark:text-slate-400 sm:inline">
                  {item.source.worksheet}
                </span>
              )}
            </div>
          </div>
        )}

        {/* Section 2: Executive Prose Summary + Fallback Pipe Tables */}
        <div className="markdown-body text-[15px] text-slate-900 dark:text-slate-100">
          {contentBlocks.map((block, bIdx) =>
            block.type === 'table' ? (
              <div
                key={`tbl-${bIdx}`}
                className="my-4 overflow-hidden rounded-xl border border-slate-300/85 bg-white dark:border-white/[0.08] dark:bg-[#0b101b]"
              >
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-[13px] dark:divide-white/[0.07]">
                    <thead>
                      <tr className="bg-slate-100 text-left text-[11px] font-bold uppercase tracking-wider text-slate-700 dark:bg-white/[0.04] dark:text-slate-300">
                        {block.headers.map((h, hIdx) => (
                          <th key={`h-${hIdx}`} className="px-4 py-2.5">
                            {h}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200/80 dark:divide-white/[0.05]">
                      {block.rows.map((cells, rIdx) => (
                        <tr
                          key={`r-${rIdx}`}
                          className="odd:bg-white even:bg-slate-50/75 dark:odd:bg-transparent dark:even:bg-white/[0.015]"
                        >
                          {cells.map((cell, cIdx) => (
                            <td
                              key={`c-${cIdx}`}
                              className="px-4 py-2.5 font-medium tabular-nums text-slate-900 dark:text-slate-100"
                            >
                              {cell}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <ReactMarkdown key={`md-${bIdx}`}>{block.content}</ReactMarkdown>
            ),
          )}
        </div>

        {/* Section 3: Structured Financial Breakdown / Comparison / List */}
        {hasGroupedTable && (
          <GroupedBreakdownTable
            items={groupedResults}
            groupBy={appliedFilters.group_by}
            currency={calc?.currency || 'INR'}
            metricFocus={appliedFilters.group_metric || 'total'}
          />
        )}

        {hasComparisonCards && (
          <ComparisonCards
            items={comparisonResults}
            summary={comparisonSummary}
            currency={calc?.currency || 'INR'}
          />
        )}

        {hasInlineListTable && (
          <InlineRecordListTable records={sourceRecords} totalCount={totalSourceRecords} />
        )}

        {/* Section 4: Utility Action Footer */}
        {(hasSources || hasCalc || hasDetails || item.content) && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-3 dark:border-white/[0.07]">
            <div className="flex flex-wrap items-center gap-1.5">
              {hasSources && (
                <button
                  type="button"
                  onClick={() => toggleTab('sources')}
                  className={pillClass('sources')}
                >
                  <FileSpreadsheet className="h-3.5 w-3.5" />
                  <span>Sources ({totalSourceRecords})</span>
                </button>
              )}

              {hasCalc && (
                <button
                  type="button"
                  onClick={() => toggleTab('calc')}
                  className={pillClass('calc')}
                >
                  <Calculator className="h-3.5 w-3.5" />
                  <span>Calculation</span>
                </button>
              )}

              {hasDetails && (
                <button
                  type="button"
                  onClick={() => toggleTab('details')}
                  className={pillClass('details')}
                >
                  <Info className="h-3.5 w-3.5" />
                  <span>Details</span>
                </button>
              )}
            </div>

            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-semibold text-slate-600 transition-colors hover:bg-slate-200/75 hover:text-slate-950 dark:text-slate-400 dark:hover:bg-white/[0.06] dark:hover:text-white"
              title="Copy answer"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                  <span className="text-emerald-700 dark:text-emerald-400">Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" />
                  <span>Copy</span>
                </>
              )}
            </button>
          </div>
        )}

        {/* Expandable Sub-Panels with Distinct Inset Background */}
        {activeTab === 'sources' && hasSources && (
          <div className="mt-3 space-y-3 rounded-xl border border-slate-300/80 bg-slate-100/90 p-3.5 text-xs dark:border-white/[0.08] dark:bg-[#080c14]/75">
            {item.source && (
              <p className="font-medium text-slate-700 dark:text-slate-300">
                Workbook:{' '}
                <span className="font-bold text-slate-900 dark:text-white">
                  {item.source.filename}
                </span>{' '}
                · Sheet:{' '}
                <span className="font-mono font-semibold text-slate-900 dark:text-slate-200">
                  {item.source.worksheet}
                </span>
              </p>
            )}

            {sourceIds.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {sourceIds.slice(0, 24).map((rid) => (
                  <span
                    key={rid}
                    className="rounded-md border border-slate-300 bg-white px-2 py-0.5 font-mono text-[11px] font-medium text-slate-800 dark:border-white/[0.08] dark:bg-[#0f1624] dark:text-slate-200"
                  >
                    {rid}
                  </span>
                ))}
                {totalSourceRecords > 24 && (
                  <span className="px-1.5 py-0.5 text-[11px] font-medium text-slate-600 dark:text-slate-400">
                    +{totalSourceRecords - 24} more
                  </span>
                )}
              </div>
            )}

            {sourceRecords.length > 0 && (
              <div className="overflow-x-auto rounded-lg border border-slate-300 bg-white dark:border-white/[0.08] dark:bg-[#0f1624]">
                <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-white/[0.08]">
                  <thead className="bg-slate-100 dark:bg-white/[0.04]">
                    <tr className="text-left text-[11px] font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
                      <th className="px-3 py-2">Record ID</th>
                      <th className="px-3 py-2">Date</th>
                      <th className="px-3 py-2">Day</th>
                      <th className="px-3 py-2">Month</th>
                      <th className="px-3 py-2 text-right">Profit</th>
                      <th className="px-3 py-2">Category</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200/75 dark:divide-white/[0.06]">
                    {sourceRecords.map((rec) => (
                      <tr key={rec.record_id} className="even:bg-slate-50/75 dark:even:bg-transparent">
                        <td className="px-3 py-2 font-mono font-semibold text-indigo-700 dark:text-indigo-400">
                          {rec.record_id}
                        </td>
                        <td className="px-3 py-2 font-medium tabular-nums text-slate-900 dark:text-slate-100">
                          {rec.date}
                        </td>
                        <td className="px-3 py-2 text-slate-700 dark:text-slate-300">{rec.day}</td>
                        <td className="px-3 py-2 text-slate-700 dark:text-slate-300">{rec.month}</td>
                        <td className="px-3 py-2 text-right font-bold tabular-nums text-slate-950 dark:text-white">
                          {formatCurrency(rec.profit, rec.currency)}
                        </td>
                        <td className="px-3 py-2 text-slate-700 dark:text-slate-300">{rec.category}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {activeTab === 'calc' && hasCalc && (
          <div className="mt-3 space-y-3 rounded-xl border border-slate-300/80 bg-slate-100/90 p-3.5 text-xs dark:border-white/[0.08] dark:bg-[#080c14]/75">
            {calc && (
              <>
                <div className="flex flex-wrap items-center gap-4 text-slate-800 dark:text-slate-200">
                  <span>
                    Operation: <strong className="capitalize">{calc.operation}</strong>
                  </span>
                  <span>
                    Records: <strong className="tabular-nums">{calc.matching_records}</strong>
                  </span>
                  <span>
                    Coverage:{' '}
                    {calc.data_quality?.is_complete ? (
                      <span className="inline-flex items-center gap-1 font-semibold text-emerald-700 dark:text-emerald-400">
                        <CheckCircle2 className="h-3.5 w-3.5" /> Complete
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 font-semibold text-amber-700 dark:text-amber-400">
                        <AlertTriangle className="h-3.5 w-3.5" /> Partial
                      </span>
                    )}
                  </span>
                </div>

                {calc.calculation_breakdown && (
                  <div className="rounded-lg border border-slate-300 bg-white p-2.5 font-mono text-[11px] font-medium text-slate-800 dark:border-white/[0.08] dark:bg-[#0f1624] dark:text-slate-200">
                    {calc.calculation_breakdown}
                  </div>
                )}

                {calc.data_quality?.warnings?.length > 0 && (
                  <p className="font-medium text-amber-800 dark:text-amber-300">
                    {calc.data_quality.warnings.join(' ')}
                  </p>
                )}
              </>
            )}

            <div>
              <span className="mb-1.5 block font-bold text-slate-700 dark:text-slate-300">
                Scope Applied
              </span>
              {filterChips.length === 0 ? (
                <span className="font-medium text-slate-700 dark:text-slate-400">
                  Entire dataset (all matching dates included).
                </span>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {filterChips.map((chip, i) => (
                    <span
                      key={`${chip.label}-${i}`}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-[11px] dark:border-white/[0.08] dark:bg-[#0f1624]"
                    >
                      <span className="font-medium text-slate-600 dark:text-slate-400">
                        {chip.label}:
                      </span>
                      <span className="font-bold text-slate-900 dark:text-slate-100">
                        {chip.value}
                      </span>
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {activeTab === 'details' && hasDetails && (
          <div className="mt-3 grid grid-cols-1 gap-3 rounded-xl border border-slate-300/80 bg-slate-100/90 p-3.5 text-xs dark:border-white/[0.08] dark:bg-[#080c14]/75 sm:grid-cols-2">
            {tokenUsage && (
              <div className="space-y-1 rounded-lg border border-slate-200 bg-white p-3 dark:border-white/[0.06] dark:bg-[#0f1624]">
                <div className="flex items-center gap-1.5 font-bold text-slate-800 dark:text-slate-100">
                  <Cpu className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
                  <span>Model & Tokens</span>
                </div>
                {tokenUsage.available ? (
                  <p className="font-medium text-slate-700 dark:text-slate-300">
                    <span className="font-mono">{tokenUsage.groq_model}</span> ·{' '}
                    <strong className="tabular-nums text-slate-900 dark:text-white">
                      {tokenUsage.input_tokens}
                    </strong>{' '}
                    in /{' '}
                    <strong className="tabular-nums text-slate-900 dark:text-white">
                      {tokenUsage.output_tokens}
                    </strong>{' '}
                    out (
                    <strong className="tabular-nums text-slate-900 dark:text-white">
                      {tokenUsage.total_tokens}
                    </strong>{' '}
                    total)
                  </p>
                ) : (
                  <p className="font-medium text-slate-600 dark:text-slate-400">
                    {tokenUsage.note || 'Cached / direct calculation'}
                  </p>
                )}
              </div>
            )}

            {latencies && (
              <div className="space-y-1 rounded-lg border border-slate-200 bg-white p-3 dark:border-white/[0.06] dark:bg-[#0f1624]">
                <div className="flex items-center gap-1.5 font-bold text-slate-800 dark:text-slate-100">
                  <Clock className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                  <span>Response Time</span>
                </div>
                <p className="font-medium text-slate-700 dark:text-slate-300">
                  Total{' '}
                  <strong className="tabular-nums text-slate-900 dark:text-white">
                    {formatMs(latencies.total_ms)}
                  </strong>{' '}
                  (Search {formatMs(latencies.retrieval_ms)} · Math{' '}
                  {formatMs(latencies.calculation_ms)} · Summary{' '}
                  {formatMs(latencies.llm_response_ms)})
                </p>
              </div>
            )}

            {retrieval && (
              <div className="sm:col-span-2">
                <span className="font-medium text-slate-700 dark:text-slate-300">
                  Matched records: {retrieval.final_selected_count} exact ·{' '}
                  {retrieval.semantic_results?.length || 0} semantic ·{' '}
                  {retrieval.bm25_results?.length || 0} keyword
                </span>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
