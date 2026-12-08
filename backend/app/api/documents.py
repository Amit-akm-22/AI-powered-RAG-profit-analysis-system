"""Document explorer and hybrid search endpoints."""

import math
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.container import AppContainer, get_container
from app.models.records import ProfitRecord
from app.models.schemas import DocumentListResponse, DocumentSearchResponse
from app.utils.date_utils import MONTH_NAMES, WEEKDAY_ORDER
from app.utils.metadata_filters import build_applied_filters_dict, filter_records, filter_records_by_parsed_query

router = APIRouter(prefix="/api/documents", tags=["Documents"])


@router.get("", response_model=DocumentListResponse)
def list_documents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
    search: Optional[str] = Query(default=None),
    sort_by: str = Query(default="date"),
    sort_order: str = Query(default="asc", pattern="^(asc|desc)$"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    month: Optional[str] = Query(default=None),
    weekday: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    currency: Optional[str] = Query(default=None),
    container: AppContainer = Depends(get_container),
) -> DocumentListResponse:
    """List validated Excel records with filtering, global search, sorting, and pagination."""
    all_records = container.dataset_store.get_records()

    filtered = filter_records(
        all_records,
        start_date=start_date,
        end_date=end_date,
        months=[month] if month else None,
        weekdays=[weekday] if weekday else None,
        categories=[category] if category else None,
        currencies=[currency] if currency else None,
    )

    if search and search.strip():
        needle = search.strip().lower()
        filtered = [
            rec
            for rec in filtered
            if (
                needle in rec.record_id.lower()
                or needle in rec.date.lower()
                or needle in rec.day.lower()
                or needle in rec.month.lower()
                or needle in str(rec.profit_clean).lower()
                or needle in rec.currency.lower()
                or needle in rec.category.lower()
            )
        ]

    valid_sort_fields = {
        "record_id": lambda r: r.record_id,
        "date": lambda r: r.date,
        "day": lambda r: (WEEKDAY_ORDER.get(r.day, 99), r.date),
        "month": lambda r: (r.month_number, r.date),
        "month_number": lambda r: (r.month_number, r.date),
        "profit": lambda r: r.profit,
        "currency": lambda r: r.currency,
        "category": lambda r: r.category,
    }
    key_fn = valid_sort_fields.get(sort_by)
    if key_fn is None:
        raise HTTPException(status_code=400, detail=f"Unsupported sort_by field: '{sort_by}'.")

    filtered.sort(key=key_fn, reverse=(sort_order == "desc"))

    total = len(filtered)
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    offset = (page - 1) * page_size
    page_items = filtered[offset : offset + page_size]

    available_months = sorted(
        {r.month for r in all_records},
        key=lambda m: MONTH_NAMES.index(m) if m in MONTH_NAMES else 99,
    )
    available_weekdays = sorted(
        {r.day for r in all_records},
        key=lambda d: WEEKDAY_ORDER.get(d, 99),
    )
    available_categories = sorted({r.category for r in all_records})
    available_currencies = sorted({r.currency for r in all_records})

    return DocumentListResponse(
        items=page_items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        available_months=available_months,
        available_weekdays=available_weekdays,
        available_categories=available_categories,
        available_currencies=available_currencies,
    )


@router.get("/search", response_model=DocumentSearchResponse)
def search_documents(
    query: str = Query(..., min_length=1, max_length=1000),
    top_k: int = Query(default=15, ge=1, le=100),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    month: Optional[str] = Query(default=None),
    weekday: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    currency: Optional[str] = Query(default=None),
    parse_nl: bool = Query(default=True),
    container: AppContainer = Depends(get_container),
) -> DocumentSearchResponse:
    """Run hybrid Semantic + BM25 + RRF search and return full inspection trace."""
    all_records = container.dataset_store.get_records()
    if not all_records:
        return DocumentSearchResponse(query=query, results=[])

    parsed = container.query_parser.parse(query) if parse_nl else None

    explicit_filters = {
        k: v
        for k, v in {
            "start_date": start_date,
            "end_date": end_date,
            "months": [month] if month else None,
            "weekdays": [weekday] if weekday else None,
            "categories": [category] if category else None,
            "currencies": [currency] if currency else None,
        }.items()
        if v is not None
    }

    if explicit_filters:
        filtered = filter_records(
            all_records,
            start_date=start_date,
            end_date=end_date,
            months=[month] if month else None,
            weekdays=[weekday] if weekday else None,
            categories=[category] if category else None,
            currencies=[currency] if currency else None,
        )
        applied_filters = explicit_filters
    elif parsed is not None and not parsed.needs_clarification:
        filtered = filter_records_by_parsed_query(all_records, parsed)
        applied_filters = build_applied_filters_dict(parsed)
    else:
        filtered = all_records
        applied_filters = {}

    chroma_filters = {
        k: v
        for k, v in applied_filters.items()
        if k in ("start_date", "end_date", "months", "weekdays", "categories", "currencies")
    }

    trace = container.hybrid_retriever.retrieve(
        query,
        hybrid_top_k=top_k,
        metadata_filters=chroma_filters,
    )
    trace.parsed_query = parsed
    trace.applied_filters = applied_filters
    trace.final_selected_record_ids = [r.record_id for r in filtered]
    trace.final_selected_count = len(filtered)

    return DocumentSearchResponse(
        query=query,
        results=trace.hybrid_results,
        semantic_count=len(trace.semantic_results),
        bm25_count=len(trace.bm25_results),
        hybrid_count=len(trace.hybrid_results),
        retrieval_trace=trace,
    )


@router.get("/{record_id}", response_model=ProfitRecord)
def get_document_by_id(
    record_id: str,
    container: AppContainer = Depends(get_container),
) -> ProfitRecord:
    """Retrieve a single validated record by Record ID."""
    record = container.dataset_store.get_record_by_id(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Record '{record_id}' not found.")
    return record
