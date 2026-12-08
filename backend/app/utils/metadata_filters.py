"""Deterministic metadata filtering over authoritative validated records."""

from typing import Any, Dict, Iterable, List, Optional

from app.models.records import ProfitRecord
from app.models.schemas import AppliedFilters, ParsedQuery, ProfitCondition
from app.utils.date_utils import normalize_month_name, normalize_weekday_name

_OP_SYMBOL = {
    "gt": ">",
    "gte": ">=",
    "lt": "<",
    "lte": "<=",
    "eq": "=",
}


def matches_profit_condition(value: float, condition: Optional[ProfitCondition]) -> bool:
    """Evaluate a numeric threshold predicate against a single profit or aggregate value."""
    if condition is None:
        return True
    op = condition.operator
    target = float(condition.value)
    if op == "gt":
        return value > target
    if op == "gte":
        return value >= target
    if op == "lt":
        return value < target
    if op == "lte":
        return value <= target
    if op == "eq":
        return value == target
    if op == "between":
        upper = float(condition.upper_value if condition.upper_value is not None else target)
        low, high = (target, upper) if target <= upper else (upper, target)
        return low <= value <= high
    return True


def format_profit_condition(condition: Optional[ProfitCondition]) -> str:
    """Format a ProfitCondition cleanly for explanations and breakdowns."""
    if condition is None:
        return ""
    val = int(condition.value) if float(condition.value).is_integer() else condition.value
    if condition.operator == "between":
        upper_raw = condition.upper_value if condition.upper_value is not None else condition.value
        upper = int(upper_raw) if float(upper_raw).is_integer() else upper_raw
        return f"between {val:,} and {upper:,}"
    sym = _OP_SYMBOL.get(condition.operator, condition.operator)
    return f"{sym} {val:,}"


def filter_records(
    records: Iterable[ProfitRecord],
    *,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    months: Optional[List[str]] = None,
    month_numbers: Optional[List[int]] = None,
    weekdays: Optional[List[str]] = None,
    categories: Optional[List[str]] = None,
    currencies: Optional[List[str]] = None,
    record_ids: Optional[List[str]] = None,
    profit_filter: Optional[ProfitCondition] = None,
) -> List[ProfitRecord]:
    """Deterministically filter validated records by exact metadata and profit criteria."""
    norm_months = {
        (normalize_month_name(m) or m).strip().lower()
        for m in (months or [])
        if m and str(m).strip()
    }
    norm_month_nums = set(month_numbers or [])
    norm_weekdays = {
        (normalize_weekday_name(w) or w).strip().lower()
        for w in (weekdays or [])
        if w and str(w).strip()
    }
    norm_categories = {c.strip().lower() for c in (categories or []) if c and str(c).strip()}
    norm_currencies = {c.strip().upper() for c in (currencies or []) if c and str(c).strip()}
    norm_record_ids = {r.strip().upper() for r in (record_ids or []) if r and str(r).strip()}

    matched: List[ProfitRecord] = []
    for rec in records:
        if start_date and rec.date < start_date:
            continue
        if end_date and rec.date > end_date:
            continue
        if norm_months and rec.month.strip().lower() not in norm_months:
            continue
        if norm_month_nums and rec.month_number not in norm_month_nums:
            continue
        if norm_weekdays and rec.day.strip().lower() not in norm_weekdays:
            continue
        if norm_categories and rec.category.strip().lower() not in norm_categories:
            continue
        if norm_currencies and rec.currency.strip().upper() not in norm_currencies:
            continue
        if norm_record_ids and rec.record_id.strip().upper() not in norm_record_ids:
            continue
        if profit_filter and not matches_profit_condition(float(rec.profit), profit_filter):
            continue
        matched.append(rec)

    matched.sort(key=lambda r: (r.date, r.record_id))
    return matched


def filter_records_by_parsed_query(
    records: Iterable[ProfitRecord], parsed: ParsedQuery
) -> List[ProfitRecord]:
    """Apply ParsedQuery filters deterministically to validated records."""
    return filter_records(
        records,
        start_date=parsed.start_date,
        end_date=parsed.end_date,
        months=parsed.months,
        month_numbers=parsed.month_numbers,
        weekdays=parsed.weekdays,
        categories=parsed.categories,
        currencies=parsed.currencies,
        record_ids=parsed.record_ids,
        profit_filter=parsed.profit_filter,
    )


def build_applied_filters_dict(parsed: ParsedQuery) -> Dict[str, Any]:
    """Return a clean dictionary of active filters for display and caching."""
    applied = AppliedFilters(
        start_date=parsed.start_date,
        end_date=parsed.end_date,
        months=parsed.months,
        month_numbers=parsed.month_numbers,
        weekdays=parsed.weekdays,
        categories=parsed.categories,
        currencies=parsed.currencies,
        record_ids=parsed.record_ids,
        profit_filter=parsed.profit_filter,
        group_by=parsed.group_by,
        group_filter=parsed.group_filter,
        group_metric=parsed.group_metric,
        compare_periods=parsed.compare_periods,
    )
    return {
        k: v
        for k, v in applied.model_dump().items()
        if v is not None and v != [] and v != {}
    }
