import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowUp, Loader2, Sparkles, TrendingUp } from 'lucide-react';
import { analyticsApi, chatApi, driveApi, extractApiError } from '../services/api';
import { useSession } from '../context/SessionContext';
import { ChatShell } from '../components/layout/ChatShell';
import { ChatMessage } from '../components/chat/ChatMessage';
import { SuggestedQuestions } from '../components/chat/SuggestedQuestions';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { formatNumber } from '../utils/formatters';

function hydrateHistoryMessages(rawMessages = []) {
  return rawMessages.map((msg) => {
    if (msg.role !== 'assistant' || !msg.metadata) {
      return msg;
    }
    const m = msg.metadata;
    return {
      role: 'assistant',
      content: msg.content,
      timestamp: msg.timestamp,
      applied_filters: m.applied_filters || {},
      source: m.source || null,
      source_records: m.records_preview || [],
      source_record_ids: m.source_record_ids || [],
      total_source_records: m.total_source_records ?? 0,
      token_usage: m.token_usage || null,
      latencies: m.latencies || null,
      calculation_result:
        m.operation !== undefined
          ? {
              operation: m.operation,
              result: m.result,
              currency: m.currency || 'INR',
              matching_records: m.matching_records ?? 0,
              applied_filters: m.applied_filters || {},
              calculation_breakdown: m.calculation_breakdown || null,
              record_ids: m.source_record_ids || [],
              total_record_ids_count: m.total_source_records ?? 0,
              grouped_results: m.grouped_results || [],
              comparison_results: m.comparison_results || [],
              comparison_summary: m.comparison_summary || null,
              records_preview: m.records_preview || [],
              data_quality: { is_complete: true, warnings: [] },
            }
          : null,
    };
  });
}

export default function Chat() {
  const { sessionId, startNewSession } = useSession();
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [error, setError] = useState(null);
  const [datasetStatus, setDatasetStatus] = useState(null);

  const bottomRef = useRef(null);
  const textareaRef = useRef(null);

  const loadDatasetContext = useCallback(async () => {
    const [driveRes, summaryRes] = await Promise.allSettled([
      driveApi.getStatus(),
      analyticsApi.getSummary(),
    ]);
    const drive = driveRes.status === 'fulfilled' ? driveRes.value : null;
    const summary = summaryRes.status === 'fulfilled' ? summaryRes.value : null;
    if (drive || summary) {
      const recordCount = summary?.total_records ?? drive?.imported_records ?? 0;
      setDatasetStatus({
        filename: drive?.filename || 'profit_data.xlsx',
        worksheet: drive?.worksheet || 'Profit Records',
        record_count: recordCount,
        dataset_loaded: Boolean(summary?.has_data || recordCount > 0),
        date_range_start: summary?.date_range_start || null,
        date_range_end: summary?.date_range_end || null,
      });
    }
  }, []);

  const loadHistory = useCallback(async () => {
    setHistoryLoading(true);
    try {
      const res = await chatApi.getHistory(sessionId);
      setMessages(hydrateHistoryMessages(res.messages || []));
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setHistoryLoading(false);
    }
  }, [sessionId]);

  useEffect(() => {
    loadDatasetContext();
  }, [loadDatasetContext]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  const resizeTextarea = (el) => {
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 136)}px`;
  };

  const sendQuery = async (questionText) => {
    const trimmed = questionText.trim();
    if (!trimmed || loading) return;

    setError(null);
    setInput('');
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
    setMessages((prev) => [
      ...prev,
      { role: 'user', content: trimmed, timestamp: new Date().toISOString() },
    ]);
    setLoading(true);

    try {
      const resp = await chatApi.sendMessage(trimmed, sessionId, true);
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: resp.answer,
          timestamp: resp.timestamp,
          calculation_result: resp.calculation_result,
          applied_filters: resp.applied_filters,
          source: resp.source,
          source_records: resp.source_records,
          source_record_ids: resp.source_record_ids,
          total_source_records: resp.total_source_records,
          retrieval_trace: resp.retrieval_trace,
          token_usage: resp.token_usage,
          latencies: resp.latencies,
        },
      ]);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  const handleClear = async () => {
    setError(null);
    try {
      await chatApi.clearHistory(sessionId);
      setMessages([]);
    } catch (err) {
      setError(extractApiError(err));
    }
  };

  const handleNewChat = () => {
    startNewSession();
    setMessages([]);
    setError(null);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendQuery(input);
    }
  };

  return (
    <ChatShell
      datasetStatus={datasetStatus}
      messageCount={messages.length}
      onNewChat={handleNewChat}
      onClear={handleClear}
    >
      {/* Full-viewport Scroller with Clean Edge Scrollbar */}
      <div className="flex-1 overflow-y-auto">
        <div
          className={`mx-auto flex w-full max-w-3xl flex-col px-4 sm:px-6 ${
            messages.length === 0 ? 'min-h-full justify-center py-8 sm:py-12' : 'pb-10 pt-6'
          }`}
        >
          <ErrorBanner message={error} />

          {historyLoading ? (
            <div className="flex items-center justify-center py-20 text-sm font-medium text-slate-700 dark:text-slate-400">
              <Loader2 className="mr-2.5 h-4 w-4 animate-spin text-indigo-600" />
              Loading conversation...
            </div>
          ) : messages.length === 0 ? (
            <div className="flex w-full flex-col items-center">
              {/* Hero Emblem */}
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-600 via-indigo-600 to-violet-600 text-white shadow-lg shadow-indigo-500/25 ring-1 ring-white/20">
                <TrendingUp className="h-7 w-7" />
              </div>

              {/* Dataset Context Pill */}
              {datasetStatus?.dataset_loaded && (
                <div className="mt-5 inline-flex items-center gap-2 rounded-full border border-slate-300 bg-white px-3.5 py-1 text-xs font-semibold text-slate-700 shadow-sm dark:border-white/[0.1] dark:bg-white/[0.05] dark:text-slate-200">
                  <span className="h-2 w-2 rounded-full bg-emerald-600 dark:bg-emerald-400" />
                  <span>{datasetStatus.filename}</span>
                  <span className="text-slate-400 dark:text-slate-600">·</span>
                  <span className="tabular-nums">{formatNumber(datasetStatus.record_count)} records</span>
                  {datasetStatus.date_range_start && datasetStatus.date_range_end && (
                    <>
                      <span className="hidden text-slate-400 dark:text-slate-600 sm:inline">·</span>
                      <span className="hidden tabular-nums text-slate-600 dark:text-slate-400 sm:inline">
                        {datasetStatus.date_range_start} to {datasetStatus.date_range_end}
                      </span>
                    </>
                  )}
                </div>
              )}

              {/* Display Headline */}
              <h1 className="mt-5 text-center text-2xl font-bold tracking-tight text-slate-950 dark:text-white sm:text-3xl">
                Ask anything about your profits
              </h1>
              <p className="mt-2.5 max-w-lg text-center text-sm leading-relaxed text-slate-700 dark:text-slate-300 sm:text-[15px]">
                Ask in plain English for totals, date ranges, weekday insights, or comparisons — calculated directly from your Excel records.
              </p>

              {/* Suggested Starter Prompts */}
              <div className="mt-8 w-full">
                <SuggestedQuestions onSelect={sendQuery} disabled={loading} />
              </div>
            </div>
          ) : (
            <>
              {messages.map((item, index) => (
                <React.Fragment key={`${item.timestamp || index}-${index}`}>
                  {index > 0 && item.role === 'user' && (
                    <div className="my-7 flex items-center gap-3" aria-hidden="true">
                      <div className="h-px flex-1 bg-slate-300/80 dark:bg-white/[0.08]" />
                      <span className="h-1.5 w-1.5 rounded-full bg-slate-300 dark:bg-white/[0.18]" />
                      <div className="h-px flex-1 bg-slate-300/80 dark:bg-white/[0.08]" />
                    </div>
                  )}
                  <div className={item.role === 'assistant' ? 'mt-3.5' : ''}>
                    <ChatMessage item={item} />
                  </div>
                </React.Fragment>
              ))}

              {loading && (
                <div className="mt-3.5 flex items-center gap-3">
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-indigo-200 bg-indigo-100 text-indigo-700 dark:border-indigo-400/25 dark:bg-indigo-500/20 dark:text-indigo-300">
                    <Sparkles className="h-4 w-4 animate-pulse" />
                  </div>
                  <div className="inline-flex items-center gap-2 rounded-2xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 shadow-sm dark:border-white/[0.08] dark:bg-[#0f1624] dark:text-slate-300">
                    <Loader2 className="h-4 w-4 animate-spin text-indigo-600" />
                    <span>Calculating profit insights...</span>
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </>
          )}
        </div>
      </div>

      {/* Floating Bottom Composer Dock */}
      <div className="shrink-0 border-t border-slate-300/75 bg-[#eef2f6]/95 pb-4 pt-3 backdrop-blur-md dark:border-white/[0.07] dark:bg-[#080c14]/95">
        <div className="mx-auto w-full max-w-3xl px-4 sm:px-6">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuery(input);
            }}
            className="flex items-end gap-2 rounded-2xl border border-slate-300 bg-white p-2 shadow-md shadow-slate-900/5 transition-all focus-within:border-indigo-500 focus-within:ring-4 focus-within:ring-indigo-500/15 dark:border-white/[0.12] dark:bg-[#0f1624] dark:shadow-black/40 dark:focus-within:border-indigo-400/60 dark:focus-within:ring-indigo-500/15"
          >
            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={(e) => {
                setInput(e.target.value);
                resizeTextarea(e.target);
              }}
              onKeyDown={handleKeyDown}
              placeholder="Ask your question..."
              className="max-h-36 flex-1 resize-none bg-transparent px-3 py-2 text-[15px] leading-relaxed text-slate-950 placeholder-slate-500 focus:outline-none dark:text-slate-100 dark:placeholder-slate-400"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              aria-label="Send message"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm shadow-indigo-500/25 transition-all hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-45"
            >
              <ArrowUp className="h-4 w-4 stroke-[2.25]" />
            </button>
          </form>

          <div className="mt-2 flex items-center justify-between px-1 text-[11px] font-medium text-slate-600 dark:text-slate-400">
            <span>Verified Excel calculations · Follow-up questions remember context</span>
            <span className="hidden sm:inline">Enter to send</span>
          </div>
        </div>
      </div>
    </ChatShell>
  );
}
