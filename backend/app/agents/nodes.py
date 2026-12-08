"""12 modular LangGraph nodes for RAG query understanding, retrieval, and exact calculation."""

from datetime import datetime, timezone
import time
from typing import Any, Dict, List

from app.agents.state import QueryAgentState
from app.config import Settings
from app.models.schemas import ChatResponse, ParsedQuery, SourceInfo
from app.services.calculation_engine import CalculationEngine
from app.services.conversation_service import ConversationService
from app.services.dataset_store import DatasetStore
from app.services.hybrid_retriever import HybridRetriever
from app.services.query_parser import QueryParser
from app.services.query_planner import QueryPlanner
from app.services.rag_service import RAGService
from app.utils.date_utils import parse_iso_date
from app.utils.metadata_filters import build_applied_filters_dict, filter_records_by_parsed_query


class WorkflowNodes:
    """Encapsulates the 12 deterministic and AI nodes of the profit analysis LangGraph."""

    def __init__(
        self,
        settings: Settings,
        dataset_store: DatasetStore,
        conversation_service: ConversationService,
        query_parser: QueryParser,
        query_planner: QueryPlanner,
        hybrid_retriever: HybridRetriever,
        calculation_engine: CalculationEngine,
        rag_service: RAGService,
    ) -> None:
        self._settings = settings
        self._dataset_store = dataset_store
        self._conversation_service = conversation_service
        self._query_parser = query_parser
        self._query_planner = query_planner
        self._hybrid_retriever = hybrid_retriever
        self._calculation_engine = calculation_engine
        self._rag_service = rag_service

    def query_input(self, state: QueryAgentState) -> Dict[str, Any]:
        """Node 1: Normalize raw query and load compact session history."""
        session_id = state.get("session_id") or "default"
        cleaned = " ".join(state["raw_query"].strip().split())
        last_context = self._conversation_service.get_last_context(session_id)
        compact_history = self._conversation_service.get_compact_history(session_id, limit=4)
        return {
            "session_id": session_id,
            "cleaned_query": cleaned,
            "last_context": last_context,
            "compact_history": compact_history,
        }

    def intent_classification(self, state: QueryAgentState) -> Dict[str, Any]:
        """Node 2: Fast preliminary intent classification."""
        q = state["cleaned_query"].lower()
        if any(k in q for k in ("compare", "versus", " vs ")):
            intent = "comparison"
        elif any(k in q for k in ("explain", "trend", "why", "growth")):
            intent = "explanation"
        elif any(k in q for k in ("which month", "which weekday", "by category", "by weekday", "by month")):
            intent = "grouped_analytics"
        elif any(k in q for k in ("show ", "list ", "display ", "records responsible", "find ")):
            intent = "retrieval"
        else:
            intent = "calculation"
        return {"preliminary_intent": intent}

    def query_parsing(self, state: QueryAgentState) -> Dict[str, Any]:
        """Node 3: Convert natural-language query + session context into ParsedQuery."""
        t0 = time.perf_counter()
        parsed = self._query_parser.parse(
            state["cleaned_query"],
            last_context=state.get("last_context"),
            token_tracker=state.get("token_tracker"),
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if "timer" in state:
            state["timer"].add("query_parsing_ms", elapsed_ms)
        return {"parsed_query": parsed}

    def query_validation(self, state: QueryAgentState) -> Dict[str, Any]:
        """Node 4: Validate parsed dates, ranges, and query clarity against active dataset."""
        parsed = state["parsed_query"]
        if not self._dataset_store.has_data():
            return {
                "validation_ok": False,
                "validation_message": (
                    "No Excel dataset is currently loaded. Please connect Google Drive and synchronize "
                    "`profit_data.xlsx` first."
                ),
            }

        if parsed.needs_clarification or parsed.intent == "clarification_needed":
            return {
                "validation_ok": False,
                "validation_message": parsed.clarification_question
                or "Could you clarify the timeframe, month, weekday, or metric you want to analyze?",
            }

        bounds = self._dataset_store.get_date_bounds()
        if bounds:
            min_d, max_d = bounds["min_date"], bounds["max_date"]
            for field_name, val in (("start_date", parsed.start_date), ("end_date", parsed.end_date)):
                if val:
                    try:
                        parse_iso_date(val)
                    except ValueError:
                        return {
                            "validation_ok": False,
                            "validation_message": f"Invalid date format for {field_name}: '{val}'.",
                        }
            if parsed.start_date and parsed.end_date and parsed.start_date > parsed.end_date:
                return {
                    "validation_ok": False,
                    "validation_message": (
                        f"Start date ({parsed.start_date}) cannot be after end date ({parsed.end_date})."
                    ),
                }
            if parsed.end_date and parsed.end_date < min_d:
                return {
                    "validation_ok": False,
                    "validation_message": (
                        f"Requested range ends on {parsed.end_date}, before the dataset start date ({min_d})."
                    ),
                }
            if parsed.start_date and parsed.start_date > max_d:
                return {
                    "validation_ok": False,
                    "validation_message": (
                        f"Requested range starts on {parsed.start_date}, after the dataset end date ({max_d})."
                    ),
                }

        return {"validation_ok": True, "validation_message": None}

    def query_planning(self, state: QueryAgentState) -> Dict[str, Any]:
        """Node 5: Decide which downstream execution stages are required."""
        parsed = state["parsed_query"]
        if not state.get("validation_ok", True):
            parsed = parsed.model_copy(update={"needs_clarification": True, "intent": "clarification_needed"})
        plan = self._query_planner.create_plan(
            parsed,
            has_dataset=self._dataset_store.has_data(),
            has_groq_key=self._rag_service.has_groq_configured(),
        )
        return {
            "parsed_query": parsed,
            "execution_plan": plan,
            "answer_text": state.get("validation_message") or "",
        }

    def retrieval(self, state: QueryAgentState) -> Dict[str, Any]:
        """Node 6: Run Hybrid Search (ChromaDB semantic + BM25 + RRF)."""
        t0 = time.perf_counter()
        parsed = state["parsed_query"]
        applied = build_applied_filters_dict(parsed)

        # Build Chroma-compatible filter subset
        chroma_filters = {
            k: v
            for k, v in applied.items()
            if k in ("start_date", "end_date", "months", "weekdays", "categories", "currencies")
        }
        trace = self._hybrid_retriever.retrieve(
            state["cleaned_query"],
            metadata_filters=chroma_filters,
        )
        trace.parsed_query = parsed
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if "timer" in state:
            state["timer"].add("retrieval_ms", elapsed_ms)
        return {"retrieval_trace": trace, "applied_filters": applied}

    def metadata_filtering(self, state: QueryAgentState) -> Dict[str, Any]:
        """Node 7: Authoritative deterministic metadata filtering over validated records."""
        t0 = time.perf_counter()
        parsed = state["parsed_query"]
        all_records = self._dataset_store.get_records()

        if parsed.operation == "compare" and parsed.compare_periods:
            # Comparison handles per-period filtering inside CalculationEngine
            filtered = all_records
        else:
            filtered = filter_records_by_parsed_query(all_records, parsed)

        trace = state.get("retrieval_trace")
        if trace is not None:
            trace.applied_filters = state.get("applied_filters") or build_applied_filters_dict(parsed)
            if parsed.operation == "compare" and parsed.compare_periods:
                selected_ids: List[str] = []
                for p in parsed.compare_periods:
                    sub = filter_records_by_parsed_query(
                        all_records,
                        ParsedQuery(
                            start_date=p.start_date,
                            end_date=p.end_date,
                            months=p.months,
                            weekdays=p.weekdays,
                            categories=p.categories,
                            currencies=p.currencies,
                        ),
                    )
                    selected_ids.extend(r.record_id for r in sub)
                trace.final_selected_record_ids = selected_ids
                trace.final_selected_count = len(selected_ids)
            else:
                trace.final_selected_record_ids = [r.record_id for r in filtered]
                trace.final_selected_count = len(filtered)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if "timer" in state:
            state["timer"].add("filtering_ms", elapsed_ms)
        return {"filtered_records": filtered, "retrieval_trace": trace}

    def calculation(self, state: QueryAgentState) -> Dict[str, Any]:
        """Node 8: Exact Python & Pandas calculation on validated filtered records."""
        t0 = time.perf_counter()
        parsed = state["parsed_query"]
        pre_filtered = None if (parsed.operation == "compare" and parsed.compare_periods) else state.get("filtered_records")
        calc_res = self._calculation_engine.execute(parsed, pre_filtered_records=pre_filtered)
        trace = state.get("retrieval_trace")
        if trace is not None and parsed.group_filter is not None:
            trace.final_selected_record_ids = list(calc_res.record_ids)
            trace.final_selected_count = calc_res.matching_records
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if "timer" in state:
            state["timer"].add("calculation_ms", elapsed_ms)
        return {"calculation_result": calc_res, "retrieval_trace": trace}

    def result_validation(self, state: QueryAgentState) -> Dict[str, Any]:
        """Node 9: Verify numerical consistency and construct fallback deterministic text."""
        calc = state.get("calculation_result")
        parsed = state["parsed_query"]
        plan = state["execution_plan"]

        if calc is None:
            return {"result_valid": False, "answer_text": "Unable to compute calculation result."}

        # Pre-populate deterministic answer if LLM explanation is skipped
        answer = state.get("answer_text") or ""
        if not plan.run_llm_explanation:
            answer = self._rag_service.build_deterministic_answer(state["cleaned_query"], parsed, calc)

        return {"result_valid": True, "answer_text": answer}

    def llm_response_generation(self, state: QueryAgentState) -> Dict[str, Any]:
        """Node 10: Generate grounded natural-language explanation via Groq."""
        t0 = time.perf_counter()
        calc = state["calculation_result"]
        assert calc is not None
        answer = self._rag_service.generate_explanation(
            state["cleaned_query"],
            state["parsed_query"],
            calc,
            compact_history=state.get("compact_history"),
            token_tracker=state.get("token_tracker"),
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if "timer" in state:
            state["timer"].add("llm_response_ms", elapsed_ms)
        return {"answer_text": answer}

    def source_attribution(self, state: QueryAgentState) -> Dict[str, Any]:
        """Node 11: Attach exact source workbook, worksheet, records, and Record IDs."""
        source_dict = self._dataset_store.get_source_info()
        source_info = SourceInfo(**source_dict)
        calc = state.get("calculation_result")
        if calc is None:
            return {
                "source_info": source_info,
                "source_records": [],
                "source_record_ids": [],
                "applied_filters": state.get("applied_filters") or {},
            }
        return {
            "source_info": calc.source,
            "source_records": calc.records_preview,
            "source_record_ids": calc.record_ids,
            "applied_filters": calc.applied_filters,
        }

    def final_response(self, state: QueryAgentState) -> Dict[str, Any]:
        """Node 12: Persist session turn and return complete ChatResponse."""
        parsed = state["parsed_query"]
        calc = state.get("calculation_result")
        timer = state["timer"]
        token_tracker = state["token_tracker"]
        answer = state.get("answer_text") or "No response generated."

        response = ChatResponse(
            session_id=state["session_id"],
            query=state["cleaned_query"],
            answer=answer,
            intent=parsed.intent,
            needs_clarification=parsed.needs_clarification,
            calculation_result=calc,
            calculation_breakdown=calc.calculation_breakdown if calc else None,
            applied_filters=state.get("applied_filters") or {},
            source=state.get("source_info"),
            source_records=state.get("source_records") or [],
            source_record_ids=state.get("source_record_ids") or [],
            total_source_records=calc.total_record_ids_count if calc else 0,
            retrieval_trace=state.get("retrieval_trace") if state.get("include_retrieval_trace", True) else None,
            token_usage=token_tracker.summary(),
            latencies=timer.build_latencies(),
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

        # Build compact period slice for follow-up comparisons ("Compare both")
        period_slice = None
        if calc and calc.matching_records > 0 and parsed.operation != "compare":
            if parsed.months and len(parsed.months) == 1:
                period_slice = {
                    "label": parsed.months[0],
                    "start_date": parsed.start_date,
                    "end_date": parsed.end_date,
                    "months": parsed.months,
                    "weekdays": parsed.weekdays,
                    "categories": parsed.categories,
                    "currencies": parsed.currencies,
                }
            elif parsed.start_date and parsed.end_date:
                period_slice = {
                    "label": f"{parsed.start_date} to {parsed.end_date}",
                    "start_date": parsed.start_date,
                    "end_date": parsed.end_date,
                    "weekdays": parsed.weekdays,
                    "categories": parsed.categories,
                    "currencies": parsed.currencies,
                }

        self._conversation_service.append_turn(
            state["session_id"],
            state["cleaned_query"],
            answer,
            assistant_metadata={
                "intent": parsed.intent,
                "operation": parsed.operation,
                "result": calc.result if calc else None,
                "currency": calc.currency if calc else None,
                "matching_records": calc.matching_records if calc else 0,
                "calculation_breakdown": calc.calculation_breakdown if calc else None,
                "applied_filters": response.applied_filters,
                "source": calc.source.model_dump() if calc else None,
                "grouped_results": [g.model_dump() for g in calc.grouped_results] if calc else [],
                "comparison_results": [
                    c.model_dump(exclude={"record_ids"}) for c in calc.comparison_results
                ]
                if calc
                else [],
                "comparison_summary": calc.comparison_summary if calc else None,
                "records_preview": [r.model_dump() for r in calc.records_preview[:15]] if calc else [],
                "source_record_ids": response.source_record_ids[:50],
                "total_source_records": response.total_source_records,
                "token_usage": response.token_usage.model_dump(),
                "latencies": response.latencies.model_dump(),
            },
            parsed_query=parsed.model_dump() if not parsed.needs_clarification else None,
            applied_filters=response.applied_filters if not parsed.needs_clarification else None,
            operation=parsed.operation if not parsed.needs_clarification else None,
            result_summary=str(calc.result) if calc and calc.result is not None else None,
            record_ids=response.source_record_ids if not parsed.needs_clarification else None,
            period_slice=period_slice,
        )
        return {"chat_response": response}
