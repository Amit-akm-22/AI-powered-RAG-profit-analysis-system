"""Groq-powered RAG response generator using LangChain ChatPromptTemplate."""

import json
import logging
from typing import Any, Dict, List, Optional

from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from app.config import Settings
from app.models.schemas import CalculationResult, ParsedQuery
from app.services.token_tracker import TokenTracker, extract_groq_usage

logger = logging.getLogger(__name__)

RESPONSE_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a senior financial analyst presenting verified profit insights from an Excel workbook.\n"
            "STRICT GROUNDING & ACCURACY RULES:\n"
            "1. Use ONLY the verified numbers, totals, averages, dates, and Record IDs provided in the Python calculation context.\n"
            "2. NEVER recalculate, estimate, round differently, or invent any number or Record ID.\n"
            "3. Lead directly with a crisp 1–2 sentence executive summary containing the verified result in **bold** (with currency for monetary totals like **INR 18,531**, or exact count units like **185 days** / **12 months**).\n"
            "4. When `Operation` is `count`: if `Grouped Breakdown` is `None`, `Verified Result` is already the exact count of matching records after all filters were applied in Python; if `Grouped Breakdown` is provided, `Verified Result` is the exact count of qualifying groups—state that count upfront and mention key qualifying highlights.\n"
            "5. When `Grouped Breakdown` or `Comparison Summary` is provided (non-None), the UI ALREADY displays the full structured table or comparison cards directly beneath your reply. Therefore NEVER print Markdown pipe tables (`|---|---|`) and NEVER list every single month/row in prose—instead give a brief, insightful 1–2 sentence takeaway (such as peak/lowest periods or variance).\n"
            "6. If comparison results are present, state which period performed higher, both totals briefly, the exact difference, and percentage change cleanly in prose.\n"
            "7. Describe the matching record count and period scope in natural plain English (for example, 'across 31 records in December 2025 from Profit Records'). NEVER print raw filter keys or JSON syntax like `start_date =`, `months = [...]`, or debug strings.\n"
            "8. Mention `data_quality` only if data is incomplete or has warnings; omit boilerplate 'no missing dates' filler when complete.\n"
            "9. Keep the tone classic, executive, and uncluttered—detailed tables and source rows appear automatically in the structured UI panels below.",
        ),
        (
            "human",
            "User Question: {question}\n\n"
            "Recent Conversation Context:\n{conversation_history}\n\n"
            "Verified Python Calculation Output:\n"
            "- Source: {source_filename} (Worksheet: {worksheet})\n"
            "- Operation: {operation}\n"
            "- Verified Result: {verified_result} {currency}\n"
            "- Matching Records Count: {matching_records_count}\n"
            "- Applied Filters: {applied_filters}\n"
            "- Calculation Breakdown: {calculation_breakdown}\n"
            "- Grouped Breakdown: {grouped_summary}\n"
            "- Comparison Summary: {comparison_summary}\n"
            "- Data Quality Notes: {data_quality_notes}\n"
            "- Sample Verified Records: {sample_records}",
        ),
    ]
)


class RAGService:
    """Generates natural-language explanations solely from Python-verified numbers and citations."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def has_groq_configured(self) -> bool:
        key = self._settings.groq_api_key.strip()
        return bool(key and "your_groq_" not in key.lower())

    @staticmethod
    def build_deterministic_answer(
        query: str,
        parsed: ParsedQuery,
        calc: CalculationResult,
    ) -> str:
        """Compose an accurate, transparent markdown answer without inventing numbers."""
        if calc.matching_records == 0:
            if calc.operation == "count":
                if parsed.group_by:
                    return (
                        f"**0** {parsed.group_by}(s) matched the criteria in **{calc.source.filename}** "
                        f"(`{calc.source.worksheet}`)."
                    )
                return (
                    f"**0** records matched the criteria in **{calc.source.filename}** "
                    f"(`{calc.source.worksheet}`)."
                )
            filters_str = json.dumps(calc.applied_filters) if calc.applied_filters else "none"
            return (
                f"No matching records were found in **{calc.source.filename}** "
                f"(worksheet `{calc.source.worksheet}`) for filters `{filters_str}`."
            )

        lines: List[str] = []
        currency = calc.currency

        if calc.operation == "compare" and calc.comparison_results:
            summary = calc.comparison_summary or {}
            parts = [
                f"**{item.label}**: `{item.currency} {item.total_profit:,}` ({item.record_count} records, avg `{item.average_profit}`)"
                for item in calc.comparison_results
            ]
            lines.append("Comparison based on validated Excel records:\n")
            for p in parts:
                lines.append(f"- {p}")
            if summary:
                diff = summary.get("difference")
                pct = summary.get("percent_change")
                pct_str = f" ({pct:+.2f}%)" if pct is not None else ""
                lines.append(
                    f"\n**{summary.get('higher_period')}** generated the higher total profit. "
                    f"Difference (`{summary.get('target_label')} - {summary.get('baseline_label')}`): "
                    f"**{currency} {diff:,}**{pct_str}."
                )
        elif calc.grouped_results and calc.operation == "count":
            group_label = parsed.group_by or "group"
            lines.append(
                f"**{calc.result}** {group_label}(s) matched the condition across **{calc.matching_records}** record(s):\n"
            )
            for item in calc.grouped_results[:12]:
                lines.append(
                    f"- **{item.key}**: `{currency} {item.total_profit:,}` "
                    f"({item.record_count} records, avg `{item.average_profit}`)"
                )
        elif calc.grouped_results:
            group_label = parsed.group_by or "group"
            if parsed.limit == 1:
                top = calc.grouped_results[0]
                verb = "lowest" if parsed.sort_order == "asc" else "highest"
                lines.append(
                    f"The {verb}-performing {group_label} is **{top.key}** with a total profit of "
                    f"**{currency} {top.total_profit:,}** across **{top.record_count}** records "
                    f"(average `{currency} {top.average_profit}`)."
                )
            else:
                lines.append(
                    f"Profit breakdown by **{group_label}** across **{calc.matching_records}** matching records "
                    f"(combined total: **{currency} {calc.result:,}**):\n"
                )
                for item in calc.grouped_results[:12]:
                    growth_txt = (
                        f" | MoM: {item.growth_absolute:+} ({item.growth_percent:+.2f}%)"
                        if item.growth_percent is not None
                        else ""
                    )
                    lines.append(
                        f"- **{item.key}**: `{currency} {item.total_profit:,}` "
                        f"({item.record_count} records, avg `{item.average_profit}`{growth_txt})"
                    )
        elif calc.operation == "list":
            lines.append(
                f"Found **{calc.matching_records}** matching record(s) in **{calc.source.filename}** "
                f"(`{calc.source.worksheet}`)."
            )
            if calc.calculation_breakdown:
                lines.append(f"\n{calc.calculation_breakdown}.")
        else:
            op_label = {
                "sum": "Total profit",
                "average": "Average profit",
                "min": "Minimum profit",
                "max": "Maximum profit",
                "count": "Matching record count",
            }.get(calc.operation, "Result")
            val_fmt = (
                f"{calc.result:,}"
                if isinstance(calc.result, int)
                else (f"{calc.result:,.2f}" if isinstance(calc.result, float) else str(calc.result))
            )
            unit_prefix = "" if calc.operation == "count" else f"{currency} "
            lines.append(
                f"**{op_label}:** **{unit_prefix}{val_fmt}** across **{calc.matching_records}** validated record(s)."
            )
            if calc.calculation_breakdown:
                lines.append(f"\n**Calculation:** `{calc.calculation_breakdown}`")

        if not calc.data_quality.is_complete and calc.data_quality.warnings:
            lines.append("\n> **Data Quality Notice:** " + " ".join(calc.data_quality.warnings))

        return "\n".join(lines)

    @staticmethod
    def _build_prompt_inputs(
        query: str,
        calc: CalculationResult,
        compact_history: Optional[List[Dict[str, str]]],
    ) -> Dict[str, Any]:
        """Prepare strictly bounded template variables (never all 365 records) for Groq."""
        sample_records = [r.model_dump() for r in calc.records_preview[:10]]
        grouped_summary = [g.model_dump() for g in calc.grouped_results[:12]]
        comparison_payload = {
            "periods": [c.model_dump(exclude={"record_ids"}) for c in calc.comparison_results],
            "summary": calc.comparison_summary,
        }
        quality_notes = (
            "Complete dataset coverage; zero missing dates or duplicates."
            if calc.data_quality.is_complete
            else "; ".join(calc.data_quality.warnings)
        )
        return {
            "question": query,
            "conversation_history": json.dumps((compact_history or [])[-2:], ensure_ascii=False)
            if compact_history
            else "None",
            "source_filename": calc.source.filename,
            "worksheet": calc.source.worksheet,
            "operation": calc.operation,
            "verified_result": calc.result,
            "currency": "" if calc.operation == "count" else calc.currency,
            "matching_records_count": calc.matching_records,
            "applied_filters": json.dumps(calc.applied_filters, ensure_ascii=False),
            "calculation_breakdown": calc.calculation_breakdown or "N/A",
            "grouped_summary": json.dumps(grouped_summary, ensure_ascii=False) if grouped_summary else "None",
            "comparison_summary": json.dumps(comparison_payload, ensure_ascii=False)
            if calc.comparison_results
            else "None",
            "data_quality_notes": quality_notes,
            "sample_records": json.dumps(sample_records, ensure_ascii=False),
        }

    def generate_explanation(
        self,
        query: str,
        parsed: ParsedQuery,
        calc: CalculationResult,
        *,
        compact_history: Optional[List[Dict[str, str]]] = None,
        token_tracker: Optional[TokenTracker] = None,
    ) -> str:
        """Generate grounded explanation via Groq ChatPromptTemplate, falling back cleanly if unavailable."""
        if not self.has_groq_configured():
            if token_tracker:
                token_tracker.set_note(
                    "GROQ_API_KEY not configured; returned deterministic Python calculation response."
                )
            return self.build_deterministic_answer(query, parsed, calc)

        prompt_inputs = self._build_prompt_inputs(query, calc, compact_history)

        try:
            llm = ChatGroq(
                api_key=self._settings.groq_api_key,
                model=self._settings.groq_model,
                temperature=self._settings.groq_temperature,
                timeout=self._settings.groq_timeout_seconds,
            )
            messages = RESPONSE_PROMPT.format_messages(**prompt_inputs)
            response = llm.invoke(messages)
            if token_tracker is not None:
                token_tracker.record_response_usage(extract_groq_usage(response))
            text = getattr(response, "content", None)
            if isinstance(text, str) and text.strip():
                return text.strip()
        except Exception as exc:
            logger.warning(
                "Groq response generation failed; returning deterministic answer",
                extra={"extra_data": {"error": str(exc), "model": self._settings.groq_model}},
            )
            if token_tracker is not None:
                token_tracker.set_note(
                    f"Groq API call failed ({type(exc).__name__}: {str(exc)[:120]}); used deterministic explanation."
                )

        return self.build_deterministic_answer(query, parsed, calc)
