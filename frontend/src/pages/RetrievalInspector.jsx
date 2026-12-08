import React, { useState } from 'react';
import { Loader2, Search } from 'lucide-react';
import { documentsApi, extractApiError } from '../services/api';
import { CollapsibleSection } from '../components/chat/CollapsibleSection';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { formatCurrency } from '../utils/formatters';

function RetrievalTable({ items = [], mode }) {
  if (!items.length) {
    return <p className="text-xs text-slate-500">No matching records returned in this stage.</p>;
  }
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
      <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
        <thead className="bg-slate-100 dark:bg-slate-950">
          <tr className="text-left text-[11px] font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
            <th className="px-4 py-2.5">Record ID</th>
            <th className="px-4 py-2.5">Date</th>
            <th className="px-4 py-2.5">Day</th>
            <th className="px-4 py-2.5">Month</th>
            <th className="px-4 py-2.5 text-right">Profit</th>
            {mode !== 'bm25' && <th className="px-4 py-2.5 text-right">Vector Score</th>}
            {mode !== 'semantic' && <th className="px-4 py-2.5 text-right">Keyword Score</th>}
            {mode === 'hybrid' && <th className="px-4 py-2.5 text-right">RRF Score</th>}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200/80 dark:divide-slate-800">
          {items.map((item) => (
            <tr key={item.record_id} className="odd:bg-white even:bg-slate-50/75 dark:odd:bg-transparent dark:even:bg-slate-900/40">
              <td className="px-4 py-2.5 font-mono font-semibold text-indigo-700 dark:text-indigo-400">
                {item.record_id}
              </td>
              <td className="px-4 py-2.5 font-medium text-slate-900 dark:text-slate-200">{item.date}</td>
              <td className="px-4 py-2.5 text-slate-700 dark:text-slate-300">{item.day}</td>
              <td className="px-4 py-2.5 text-slate-700 dark:text-slate-300">{item.month}</td>
              <td className="px-4 py-2.5 text-right font-bold tabular-nums text-slate-950 dark:text-slate-100">
                {formatCurrency(item.profit, item.currency)}
              </td>
              {mode !== 'bm25' && (
                <td className="px-4 py-2.5 text-right font-mono">
                  {item.semantic_score !== null && item.semantic_score !== undefined
                    ? `#${item.semantic_rank} (${item.semantic_score})`
                    : '—'}
                </td>
              )}
              {mode !== 'semantic' && (
                <td className="px-4 py-2.5 text-right font-mono">
                  {item.bm25_score !== null && item.bm25_score !== undefined
                    ? `#${item.bm25_rank} (${item.bm25_score})`
                    : '—'}
                </td>
              )}
              {mode === 'hybrid' && (
                <td className="px-4 py-2.5 text-right font-mono font-semibold text-emerald-600 dark:text-emerald-400">
                  {item.rrf_score}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function RetrievalInspector() {
  const [query, setQuery] = useState('Show all Thursday records in January');
  const [topK, setTopK] = useState(10);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [trace, setTrace] = useState(null);

  const runInspection = async (e) => {
    e?.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await documentsApi.search({ query: query.trim(), top_k: topK, parse_nl: true });
      setTrace(res.retrieval_trace);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <ErrorBanner message={error} />

      <form
        onSubmit={runInspection}
        className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-300/85 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="relative min-w-[240px] flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Test a search query or Record ID (e.g., PROFIT-002)..."
            className="w-full rounded-lg border border-slate-300 bg-slate-50/70 py-2 pl-9 pr-3 text-sm font-medium text-slate-950 placeholder-slate-500 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
          />
        </div>

        <select
          value={topK}
          onChange={(e) => setTopK(Number(e.target.value))}
          className="rounded-lg border border-slate-300 bg-slate-50/70 px-3 py-2 text-sm font-semibold text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
        >
          {[5, 10, 15, 25].map((k) => (
            <option key={k} value={k}>
              Top {k}
            </option>
          ))}
        </select>

        <button
          type="submit"
          disabled={loading || !query.trim()}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {loading && <Loader2 className="h-4 w-4 animate-spin" />}
          Run Inspection
        </button>
      </form>

      {trace && (
        <div className="space-y-4">
          <CollapsibleSection title="Parsed Query Parameters" defaultOpen>
            <pre className="overflow-x-auto rounded-lg bg-slate-100 p-3 font-mono text-xs text-slate-800 dark:bg-slate-950 dark:text-slate-200">
              {JSON.stringify(trace.parsed_query, null, 2)}
            </pre>
          </CollapsibleSection>

          <CollapsibleSection
            title="Applied Metadata Filters & Selected Records"
            badge={`${trace.final_selected_count} selected`}
            defaultOpen
          >
            <div className="space-y-3">
              <div>
                <p className="mb-1.5 font-medium text-slate-600 dark:text-slate-300">
                  Metadata Filters
                </p>
                <pre className="overflow-x-auto rounded-lg bg-slate-100 p-2.5 font-mono text-xs dark:bg-slate-950">
                  {JSON.stringify(trace.applied_filters, null, 2)}
                </pre>
              </div>
              <div>
                <p className="mb-1.5 font-medium text-slate-600 dark:text-slate-300">
                  Selected Record IDs ({trace.final_selected_count})
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {(trace.final_selected_record_ids || []).slice(0, 60).map((rid) => (
                    <span
                      key={rid}
                      className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[11px] dark:border-slate-700 dark:bg-slate-800"
                    >
                      {rid}
                    </span>
                  ))}
                  {trace.final_selected_count > 60 && (
                    <span className="text-xs text-slate-500">
                      +{trace.final_selected_count - 60} more
                    </span>
                  )}
                </div>
              </div>
            </div>
          </CollapsibleSection>

          <CollapsibleSection
            title="Hybrid Ranking (Reciprocal Rank Fusion)"
            badge={`${trace.hybrid_results?.length || 0} fused (k=${trace.rrf_k})`}
            defaultOpen
          >
            <RetrievalTable items={trace.hybrid_results} mode="hybrid" />
          </CollapsibleSection>

          <CollapsibleSection
            title="Vector Search Results"
            badge={`${trace.semantic_results?.length || 0} hits`}
          >
            <RetrievalTable items={trace.semantic_results} mode="semantic" />
          </CollapsibleSection>

          <CollapsibleSection
            title="Keyword Search Results (BM25)"
            badge={`${trace.bm25_results?.length || 0} hits`}
          >
            <RetrievalTable items={trace.bm25_results} mode="bm25" />
          </CollapsibleSection>
        </div>
      )}
    </div>
  );
}
