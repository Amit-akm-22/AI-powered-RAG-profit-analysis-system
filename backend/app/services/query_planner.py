"""Query planning service deciding retrieval, metadata filtering, calculation, and LLM usage."""

from dataclasses import dataclass
from typing import Any, Dict

from app.models.schemas import ParsedQuery


@dataclass
class ExecutionPlan:
    """Structured execution strategy produced by QueryPlanner."""

    run_hybrid_retrieval: bool
    run_calculation: bool
    run_llm_explanation: bool
    skip_to_clarification: bool
    reason: str


class QueryPlanner:
    """Determines optimal execution stages while avoiding unnecessary LLM or retrieval overhead."""

    def create_plan(self, parsed: ParsedQuery, *, has_dataset: bool, has_groq_key: bool) -> ExecutionPlan:
        if not has_dataset:
            return ExecutionPlan(
                run_hybrid_retrieval=False,
                run_calculation=False,
                run_llm_explanation=False,
                skip_to_clarification=True,
                reason="No Excel dataset has been synchronized yet.",
            )

        if parsed.needs_clarification or parsed.intent == "clarification_needed":
            return ExecutionPlan(
                run_hybrid_retrieval=False,
                run_calculation=False,
                run_llm_explanation=False,
                skip_to_clarification=True,
                reason="Query requires user clarification or dates fall outside dataset bounds.",
            )

        # Follow-up requesting exact source records from prior turn doesn't need Groq generation
        if parsed.follow_up_mode == "show_previous_sources":
            return ExecutionPlan(
                run_hybrid_retrieval=True,
                run_calculation=True,
                run_llm_explanation=False,
                skip_to_clarification=False,
                reason="Direct source record retrieval from previous calculation filters.",
            )

        # Determine whether narrative Groq explanation adds value
        needs_narrative = has_groq_key and (
            parsed.intent in ("explanation", "comparison", "grouped_analytics", "calculation")
            or parsed.operation in ("growth", "compare", "explain")
        )

        # Keep hybrid retrieval enabled for context, citations, and inspector traceability
        return ExecutionPlan(
            run_hybrid_retrieval=True,
            run_calculation=True,
            run_llm_explanation=needs_narrative,
            skip_to_clarification=False,
            reason=f"Execute hybrid retrieval + deterministic {parsed.operation} calculation.",
        )
