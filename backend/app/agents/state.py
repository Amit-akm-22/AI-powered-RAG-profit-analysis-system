"""Typed state passed through the 12-node LangGraph query workflow."""

from typing import Any, Dict, List, Optional, TypedDict

from app.models.records import ProfitRecord
from app.models.schemas import (
    CalculationResult,
    ChatResponse,
    ParsedQuery,
    RetrievalTrace,
    SourceInfo,
)
from app.services.query_planner import ExecutionPlan
from app.services.token_tracker import StageTimer, TokenTracker


class QueryAgentState(TypedDict, total=False):
    """Mutable workflow state for one user chat turn."""

    session_id: str
    raw_query: str
    cleaned_query: str
    include_retrieval_trace: bool

    # Session memory
    last_context: Dict[str, Any]
    compact_history: List[Dict[str, str]]

    # Query understanding & planning
    preliminary_intent: str
    parsed_query: ParsedQuery
    validation_ok: bool
    validation_message: Optional[str]
    execution_plan: ExecutionPlan

    # Retrieval, filtering & calculation
    retrieval_trace: Optional[RetrievalTrace]
    filtered_records: List[ProfitRecord]
    calculation_result: Optional[CalculationResult]
    result_valid: bool

    # Response & citations
    answer_text: str
    applied_filters: Dict[str, Any]
    source_info: Optional[SourceInfo]
    source_records: List[ProfitRecord]
    source_record_ids: List[str]
    chat_response: ChatResponse

    # Telemetry
    timer: StageTimer
    token_tracker: TokenTracker
