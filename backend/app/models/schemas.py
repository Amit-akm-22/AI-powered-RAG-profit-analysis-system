"""Pydantic request and response schemas for APIs, RAG, and agent state."""

from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field

from app.models.records import ProfitRecord, ValidationReport


# ---------------------------------------------------------------------------
# Query Parsing, Filtering, and Calculation Schemas
# ---------------------------------------------------------------------------


class ProfitCondition(BaseModel):
    """Numeric threshold predicate for record-level or group-level profit filtering."""

    operator: Literal["gt", "gte", "lt", "lte", "eq", "between"]
    value: Union[int, float]
    upper_value: Optional[Union[int, float]] = None


class ComparisonPeriod(BaseModel):
    """A labeled filter slice used for comparison queries."""

    label: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    months: Optional[List[str]] = None
    weekdays: Optional[List[str]] = None
    categories: Optional[List[str]] = None
    currencies: Optional[List[str]] = None


class ParsedQuery(BaseModel):
    """Structured query parameters produced by the NLP query parser."""

    intent: Literal[
        "calculation",
        "retrieval",
        "grouped_analytics",
        "comparison",
        "explanation",
        "clarification_needed",
        "out_of_scope",
    ] = "calculation"
    operation: Literal[
        "sum",
        "average",
        "min",
        "max",
        "count",
        "list",
        "group_sum",
        "compare",
        "growth",
        "explain",
    ] = "sum"
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    months: Optional[List[str]] = None
    month_numbers: Optional[List[int]] = None
    weekdays: Optional[List[str]] = None
    categories: Optional[List[str]] = None
    currencies: Optional[List[str]] = None
    record_ids: Optional[List[str]] = None
    profit_filter: Optional[ProfitCondition] = None
    group_by: Optional[Literal["month", "weekday", "category", "quarter", "date"]] = None
    group_filter: Optional[ProfitCondition] = None
    group_metric: Optional[Literal["total", "average", "min", "max", "count"]] = None
    compare_periods: Optional[List[ComparisonPeriod]] = None
    limit: Optional[int] = None
    sort_order: Optional[Literal["asc", "desc"]] = None
    relative_range: Optional[str] = None
    follow_up_mode: Literal[
        "none",
        "replace_month",
        "compare_with_previous",
        "reuse_filters",
        "explain_previous",
        "show_previous_sources",
    ] = "none"
    needs_clarification: bool = False
    clarification_question: Optional[str] = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    parser_source: Literal["groq", "deterministic", "hybrid"] = "deterministic"


class AppliedFilters(BaseModel):
    """Normalized metadata filters actually applied during calculation/retrieval."""

    start_date: Optional[str] = None
    end_date: Optional[str] = None
    months: Optional[List[str]] = None
    month_numbers: Optional[List[int]] = None
    weekdays: Optional[List[str]] = None
    categories: Optional[List[str]] = None
    currencies: Optional[List[str]] = None
    record_ids: Optional[List[str]] = None
    profit_filter: Optional[ProfitCondition] = None
    group_by: Optional[str] = None
    group_filter: Optional[ProfitCondition] = None
    group_metric: Optional[str] = None
    compare_periods: Optional[List[ComparisonPeriod]] = None


class SourceInfo(BaseModel):
    """Workbook source metadata."""

    filename: str
    worksheet: str


class DataQualityReport(BaseModel):
    """Completeness and integrity check for records entering a calculation."""

    is_complete: bool = True
    expected_dates_count: Optional[int] = None
    actual_dates_count: Optional[int] = None
    missing_dates: List[str] = Field(default_factory=list)
    duplicate_records: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class GroupedCalculationItem(BaseModel):
    """Single row of a grouped aggregation result."""

    key: str
    total_profit: Union[int, float]
    average_profit: Union[int, float]
    min_profit: Union[int, float]
    max_profit: Union[int, float]
    record_count: int
    growth_absolute: Optional[Union[int, float]] = None
    growth_percent: Optional[float] = None


class ComparisonItem(BaseModel):
    """Result slice for one side of a comparison query."""

    label: str
    total_profit: Union[int, float]
    average_profit: Union[int, float]
    min_profit: Union[int, float]
    max_profit: Union[int, float]
    record_count: int
    currency: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    record_ids: List[str] = Field(default_factory=list)


class CalculationResult(BaseModel):
    """Authoritative Python calculation output."""

    operation: str
    result: Optional[Union[int, float, str]] = None
    currency: str = "INR"
    matching_records: int = 0
    applied_filters: Dict[str, Any] = Field(default_factory=dict)
    source: SourceInfo
    record_ids: List[str] = Field(default_factory=list)
    total_record_ids_count: int = 0
    records_preview: List[ProfitRecord] = Field(default_factory=list)
    grouped_results: List[GroupedCalculationItem] = Field(default_factory=list)
    comparison_results: List[ComparisonItem] = Field(default_factory=list)
    comparison_summary: Optional[Dict[str, Any]] = None
    calculation_breakdown: Optional[str] = None
    data_quality: DataQualityReport = Field(default_factory=DataQualityReport)
    cached: bool = False


# ---------------------------------------------------------------------------
# Retrieval & Observability Schemas
# ---------------------------------------------------------------------------


class RetrievedRecordItem(BaseModel):
    """Single ranked record returned by Semantic, BM25, or Hybrid RRF retrieval."""

    record_id: str
    date: str
    day: str
    month: str
    profit: Union[int, float]
    currency: str
    category: str
    semantic_rank: Optional[int] = None
    semantic_score: Optional[float] = None
    bm25_rank: Optional[int] = None
    bm25_score: Optional[float] = None
    rrf_score: Optional[float] = None
    document_text: Optional[str] = None


class RetrievalTrace(BaseModel):
    """Full hybrid retrieval & filtering trace for transparency and debugging."""

    user_query: str
    parsed_query: Optional[ParsedQuery] = None
    semantic_results: List[RetrievedRecordItem] = Field(default_factory=list)
    bm25_results: List[RetrievedRecordItem] = Field(default_factory=list)
    hybrid_results: List[RetrievedRecordItem] = Field(default_factory=list)
    applied_filters: Dict[str, Any] = Field(default_factory=dict)
    final_selected_record_ids: List[str] = Field(default_factory=list)
    final_selected_count: int = 0
    rrf_k: int = 60
    semantic_weight: float = 0.5
    bm25_weight: float = 0.5


class TokenUsageMetrics(BaseModel):
    """Actual Groq API token metadata and indexing metrics."""

    available: bool = False
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    groq_model: Optional[str] = None
    parser_tokens_input: Optional[int] = None
    parser_tokens_output: Optional[int] = None
    response_tokens_input: Optional[int] = None
    response_tokens_output: Optional[int] = None
    embedding_provider: Optional[str] = None
    embedding_model: Optional[str] = None
    note: Optional[str] = None


class StageLatencies(BaseModel):
    """Per-stage latency measurements in milliseconds."""

    query_parsing_ms: float = 0.0
    retrieval_ms: float = 0.0
    filtering_ms: float = 0.0
    calculation_ms: float = 0.0
    llm_response_ms: float = 0.0
    total_ms: float = 0.0


# ---------------------------------------------------------------------------
# Chat API Schemas
# ---------------------------------------------------------------------------


class ChatRequest(BaseModel):
    """Chat endpoint input payload."""

    query: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default="default", min_length=1, max_length=128)
    include_retrieval_trace: bool = True


class ChatResponse(BaseModel):
    """Structured AI response with calculation proof, citations, and telemetry."""

    session_id: str
    query: str
    answer: str
    intent: str
    needs_clarification: bool = False
    calculation_result: Optional[CalculationResult] = None
    calculation_breakdown: Optional[str] = None
    applied_filters: Dict[str, Any] = Field(default_factory=dict)
    source: Optional[SourceInfo] = None
    source_records: List[ProfitRecord] = Field(default_factory=list)
    source_record_ids: List[str] = Field(default_factory=list)
    total_source_records: int = 0
    retrieval_trace: Optional[RetrievalTrace] = None
    token_usage: TokenUsageMetrics = Field(default_factory=TokenUsageMetrics)
    latencies: StageLatencies = Field(default_factory=StageLatencies)
    timestamp: str


class ChatHistoryMessage(BaseModel):
    """Stored message inside a conversation session."""

    role: Literal["user", "assistant"]
    content: str
    timestamp: str
    metadata: Optional[Dict[str, Any]] = None


class ChatHistoryResponse(BaseModel):
    """Conversation history returned by GET /api/chat/history."""

    session_id: str
    messages: List[ChatHistoryMessage] = Field(default_factory=list)
    last_context: Optional[Dict[str, Any]] = None


class ClearChatResponse(BaseModel):
    """Response after clearing session history."""

    session_id: str
    cleared: bool
    message: str


# ---------------------------------------------------------------------------
# Google Drive API Schemas
# ---------------------------------------------------------------------------


class DriveConnectResponse(BaseModel):
    """Initiates Google OAuth 2.0 flow."""

    connected: bool
    auth_url: Optional[str] = None
    state: Optional[str] = None
    message: str


class DriveDisconnectResponse(BaseModel):
    """Disconnects Google Drive OAuth credentials."""

    connected: bool
    message: str


class DriveSyncRequest(BaseModel):
    """Optional sync options."""

    force: bool = False


class DriveSyncResponse(BaseModel):
    """Result of Google Drive smart synchronization."""

    success: bool
    sync_status: Literal[
        "synced",
        "unchanged",
        "validation_failed",
        "error",
        "not_connected",
    ]
    downloaded: bool = False
    preserved_previous_dataset: bool = False
    filename: Optional[str] = None
    worksheet: Optional[str] = None
    drive_file_id: Optional[str] = None
    drive_modified_time: Optional[str] = None
    drive_version: Optional[str] = None
    last_sync_time: Optional[str] = None
    validation_status: Literal["valid", "valid_with_warnings", "failed", "not_synced"] = "not_synced"
    imported_records: int = 0
    rejected_records: int = 0
    embedded_records_updated: int = 0
    validation_report: Optional[ValidationReport] = None
    message: str


class DriveStatusResponse(BaseModel):
    """Current Google Drive connection and dataset sync status."""

    connected: bool
    oauth_configured: bool
    drive_file_id_configured: bool
    filename: str
    worksheet: str
    drive_file_id: Optional[str] = None
    last_sync_time: Optional[str] = None
    last_checked_time: Optional[str] = None
    sync_status: str = "never_synced"
    validation_status: str = "not_synced"
    dataset_version: Optional[str] = None
    drive_modified_time: Optional[str] = None
    drive_version: Optional[str] = None
    imported_records: int = 0
    rejected_records: int = 0
    sync_in_progress: bool = False
    last_error: Optional[str] = None
    validation_report: Optional[ValidationReport] = None


# ---------------------------------------------------------------------------
# Documents API Schemas
# ---------------------------------------------------------------------------


class DocumentListResponse(BaseModel):
    """Paginated, filtered records response."""

    items: List[ProfitRecord] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 25
    total_pages: int = 0
    available_months: List[str] = Field(default_factory=list)
    available_weekdays: List[str] = Field(default_factory=list)
    available_categories: List[str] = Field(default_factory=list)
    available_currencies: List[str] = Field(default_factory=list)


class DocumentSearchResponse(BaseModel):
    """Hybrid search response over records."""

    query: str
    results: List[RetrievedRecordItem] = Field(default_factory=list)
    semantic_count: int = 0
    bm25_count: int = 0
    hybrid_count: int = 0
    retrieval_trace: Optional[RetrievalTrace] = None


# ---------------------------------------------------------------------------
# Analytics API Schemas
# ---------------------------------------------------------------------------


class AnalyticsSummaryResponse(BaseModel):
    """Top-level KPI summary computed directly from active records."""

    has_data: bool = False
    total_profit: Union[int, float] = 0
    total_records: int = 0
    average_profit: Union[int, float] = 0
    highest_profit: Union[int, float] = 0
    highest_profit_date: Optional[str] = None
    highest_profit_record_id: Optional[str] = None
    lowest_profit: Union[int, float] = 0
    lowest_profit_date: Optional[str] = None
    lowest_profit_record_id: Optional[str] = None
    best_month: Optional[str] = None
    best_month_profit: Optional[Union[int, float]] = None
    best_weekday: Optional[str] = None
    best_weekday_profit: Optional[Union[int, float]] = None
    currency: str = "INR"
    date_range_start: Optional[str] = None
    date_range_end: Optional[str] = None


class MonthlyAnalyticsPoint(BaseModel):
    month: str
    month_number: int
    total_profit: Union[int, float]
    average_profit: Union[int, float]
    record_count: int
    min_profit: Union[int, float]
    max_profit: Union[int, float]
    mom_change: Optional[Union[int, float]] = None
    mom_growth_percent: Optional[float] = None


class MonthlyAnalyticsResponse(BaseModel):
    currency: str = "INR"
    items: List[MonthlyAnalyticsPoint] = Field(default_factory=list)


class DailyAnalyticsPoint(BaseModel):
    record_id: str
    date: str
    day: str
    month: str
    profit: Union[int, float]
    currency: str
    category: str


class DailyAnalyticsResponse(BaseModel):
    currency: str = "INR"
    items: List[DailyAnalyticsPoint] = Field(default_factory=list)


class WeekdayAnalyticsPoint(BaseModel):
    day: str
    day_order: int
    total_profit: Union[int, float]
    average_profit: Union[int, float]
    record_count: int


class WeekdayAnalyticsResponse(BaseModel):
    currency: str = "INR"
    items: List[WeekdayAnalyticsPoint] = Field(default_factory=list)


class CategoryAnalyticsPoint(BaseModel):
    category: str
    total_profit: Union[int, float]
    average_profit: Union[int, float]
    record_count: int
    share_percent: float


class CategoryAnalyticsResponse(BaseModel):
    currency: str = "INR"
    items: List[CategoryAnalyticsPoint] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# System & Error Schemas
# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    timestamp: str


class SystemStatusResponse(BaseModel):
    status: Literal["ready", "awaiting_sync", "degraded"]
    dataset_loaded: bool
    record_count: int
    dataset_version: Optional[str] = None
    drive_connected: bool
    groq_configured: bool
    groq_model: str
    embedding_provider: str
    embedding_model: str
    chromadb_count: int
    bm25_count: int
    cache_entries: int
    last_sync_time: Optional[str] = None


class ErrorResponse(BaseModel):
    error: str
    detail: str
    code: str
