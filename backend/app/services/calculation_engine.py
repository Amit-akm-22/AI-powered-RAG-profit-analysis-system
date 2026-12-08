"""Authoritative Python & Pandas calculation engine for exact profit analytics."""

from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from app.models.records import ProfitRecord, format_numeric_value
from app.models.schemas import (
    CalculationResult,
    ComparisonItem,
    ComparisonPeriod,
    DataQualityReport,
    GroupedCalculationItem,
    ParsedQuery,
    SourceInfo,
)
from app.services.dataset_store import DatasetStore
from app.utils.cache import CalculationCache
from app.utils.date_utils import (
    MONTH_NAMES,
    WEEKDAY_ORDER,
    expected_dates_between,
    expected_weekday_for_date,
    parse_iso_date,
    resolve_month_range,
)
from app.utils.metadata_filters import (
    build_applied_filters_dict,
    filter_records,
    format_profit_condition,
    matches_profit_condition,
)


class CalculationEngine:
    """Performs deterministic, traceable calculations strictly on validated Excel records."""

    def __init__(self, dataset_store: DatasetStore, cache: CalculationCache) -> None:
        self._dataset_store = dataset_store
        self._cache = cache

    @staticmethod
    def _records_to_df(records: Sequence[ProfitRecord]) -> pd.DataFrame:
        if not records:
            return pd.DataFrame(
                columns=["record_id", "date", "day", "month", "month_number", "profit", "currency", "category"]
            )
        return pd.DataFrame([r.model_dump() for r in records])

    @staticmethod
    def _assess_data_quality(
        records: Sequence[ProfitRecord],
        *,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        weekdays: Optional[List[str]] = None,
        months: Optional[List[str]] = None,
        record_ids: Optional[List[str]] = None,
    ) -> DataQualityReport:
        warnings: List[str] = []
        id_counts = Counter(r.record_id for r in records)
        date_counts = Counter(r.date for r in records)
        duplicate_records = sorted(
            [rid for rid, cnt in id_counts.items() if cnt > 1]
            + [f"date:{dt}" for dt, cnt in date_counts.items() if cnt > 1]
        )
        if duplicate_records:
            warnings.append(f"Duplicate entries detected in calculation set: {', '.join(duplicate_records[:10])}")

        currencies = sorted({r.currency for r in records})
        if len(currencies) > 1:
            warnings.append(f"Mixed currencies present in result set: {', '.join(currencies)}")

        missing_dates: List[str] = []
        expected_count: Optional[int] = None
        actual_dates = {r.date for r in records}
        actual_count = len(actual_dates)

        # Verify expected calendar completeness when evaluating contiguous date spans or months
        if not record_ids:
            check_ranges: List[Tuple[str, str]] = []
            if start_date and end_date:
                check_ranges.append((start_date, end_date))
            elif months and records:
                year = int(records[0].date[:4])
                for m in months:
                    check_ranges.append(resolve_month_range(m, year))

            if check_ranges:
                expected_all: List[str] = []
                norm_weekdays = {w.strip().lower() for w in (weekdays or []) if w.strip()}
                for r_start, r_end in check_ranges:
                    for iso_d in expected_dates_between(r_start, r_end):
                        if norm_weekdays:
                            wd = expected_weekday_for_date(parse_iso_date(iso_d)).lower()
                            if wd not in norm_weekdays:
                                continue
                        expected_all.append(iso_d)

                expected_unique = sorted(set(expected_all))
                expected_count = len(expected_unique)
                missing_dates = [d for d in expected_unique if d not in actual_dates]
                if missing_dates:
                    warnings.append(
                        f"Incomplete date coverage: expected {expected_count} date(s), found {actual_count}; "
                        f"missing {', '.join(missing_dates[:10])}"
                        + ("..." if len(missing_dates) > 10 else "")
                    )

        is_complete = len(missing_dates) == 0 and len(duplicate_records) == 0
        return DataQualityReport(
            is_complete=is_complete,
            expected_dates_count=expected_count,
            actual_dates_count=actual_count,
            missing_dates=missing_dates,
            duplicate_records=duplicate_records,
            warnings=warnings,
        )

    @staticmethod
    def _determine_currency(records: Sequence[ProfitRecord]) -> str:
        currencies = sorted({r.currency for r in records})
        if len(currencies) == 1:
            return currencies[0]
        if not currencies:
            return "INR"
        return "MIXED"

    @staticmethod
    def _build_sum_breakdown(records: Sequence[ProfitRecord], total: float) -> str:
        clean_total = format_numeric_value(total)
        if not records:
            return "No matching records."
        if len(records) <= 20:
            terms = " + ".join(str(r.profit_clean) for r in records)
            return f"{terms} = {clean_total}"
        first_vals = ", ".join(str(r.profit_clean) for r in records[:3])
        last_vals = ", ".join(str(r.profit_clean) for r in records[-2:])
        return (
            f"Sum of {len(records)} records ({records[0].date} to {records[-1].date}; "
            f"[{first_vals}, ..., {last_vals}]) = {clean_total}"
        )

    def _compute_grouped(
        self, df: pd.DataFrame, group_by: str, sort_order: Optional[str] = None
    ) -> List[GroupedCalculationItem]:
        if df.empty:
            return []

        work = df.copy()
        if group_by == "quarter":
            work["quarter"] = work["month_number"].apply(lambda m: f"Q{((int(m) - 1) // 3) + 1}")
            group_col = "quarter"
        elif group_by == "weekday":
            group_col = "day"
        elif group_by == "month":
            group_col = "month"
        elif group_by == "category":
            group_col = "category"
        else:
            group_col = "date"

        agg = (
            work.groupby(group_col, as_index=False)["profit"]
            .agg(total_profit="sum", average_profit="mean", min_profit="min", max_profit="max", record_count="count")
        )

        # Logical ordering before computing MoM growth
        if group_by == "month":
            month_rank = {name: idx for idx, name in enumerate(MONTH_NAMES)}
            agg["_order"] = agg["month"].map(lambda x: month_rank.get(x, 99))
            agg = agg.sort_values("_order")
        elif group_by == "weekday":
            agg["_order"] = agg["day"].map(lambda x: WEEKDAY_ORDER.get(x, 99))
            agg = agg.sort_values("_order")
        elif group_by == "quarter":
            agg["_order"] = agg["quarter"].map(lambda q: int(q[1:]))
            agg = agg.sort_values("_order")
        else:
            agg = agg.sort_values(group_col)

        items: List[GroupedCalculationItem] = []
        prev_total: Optional[float] = None
        for _, row in agg.iterrows():
            tot = float(row["total_profit"])
            growth_abs: Optional[float] = None
            growth_pct: Optional[float] = None
            if prev_total is not None:
                growth_abs = tot - prev_total
                growth_pct = round((growth_abs / prev_total) * 100.0, 2) if prev_total != 0 else None
            prev_total = tot
            items.append(
                GroupedCalculationItem(
                    key=str(row[group_col]),
                    total_profit=format_numeric_value(tot),
                    average_profit=round(float(row["average_profit"]), 2),
                    min_profit=format_numeric_value(float(row["min_profit"])),
                    max_profit=format_numeric_value(float(row["max_profit"])),
                    record_count=int(row["record_count"]),
                    growth_absolute=format_numeric_value(growth_abs) if growth_abs is not None else None,
                    growth_percent=growth_pct,
                )
            )

        if sort_order == "desc":
            items.sort(key=lambda x: float(x.total_profit), reverse=True)
        elif sort_order == "asc":
            items.sort(key=lambda x: float(x.total_profit))

        return items

    @staticmethod
    def _record_group_key(rec: ProfitRecord, group_by: str) -> str:
        if group_by == "quarter":
            return f"Q{((int(rec.month_number) - 1) // 3) + 1}"
        if group_by == "weekday":
            return rec.day
        if group_by == "month":
            return rec.month
        if group_by == "category":
            return rec.category
        return rec.date

    @staticmethod
    def _group_metric_value(item: GroupedCalculationItem, metric_name: str) -> float:
        if metric_name == "average":
            return float(item.average_profit)
        if metric_name == "min":
            return float(item.min_profit)
        if metric_name == "max":
            return float(item.max_profit)
        if metric_name == "count":
            return float(item.record_count)
        return float(item.total_profit)

    def _compute_comparison(
        self,
        all_records: Sequence[ProfitRecord],
        periods: List[ComparisonPeriod],
    ) -> Tuple[List[ComparisonItem], Dict[str, Any], List[ProfitRecord]]:
        comp_items: List[ComparisonItem] = []
        all_matched: List[ProfitRecord] = []
        seen_ids: set[str] = set()

        for period in periods:
            subset = filter_records(
                all_records,
                start_date=period.start_date,
                end_date=period.end_date,
                months=period.months,
                weekdays=period.weekdays,
                categories=period.categories,
                currencies=period.currencies,
            )
            for rec in subset:
                if rec.record_id not in seen_ids:
                    seen_ids.add(rec.record_id)
                    all_matched.append(rec)

            df = self._records_to_df(subset)
            total = float(df["profit"].sum()) if not df.empty else 0.0
            avg = float(df["profit"].mean()) if not df.empty else 0.0
            mn = float(df["profit"].min()) if not df.empty else 0.0
            mx = float(df["profit"].max()) if not df.empty else 0.0
            comp_items.append(
                ComparisonItem(
                    label=period.label,
                    total_profit=format_numeric_value(total),
                    average_profit=round(avg, 2),
                    min_profit=format_numeric_value(mn),
                    max_profit=format_numeric_value(mx),
                    record_count=len(subset),
                    currency=self._determine_currency(subset),
                    start_date=subset[0].date if subset else period.start_date,
                    end_date=subset[-1].date if subset else period.end_date,
                    record_ids=[r.record_id for r in subset],
                )
            )

        summary: Dict[str, Any] = {}
        if len(comp_items) >= 2:
            a, b = comp_items[0], comp_items[1]
            diff = float(b.total_profit) - float(a.total_profit)
            pct = round((diff / float(a.total_profit)) * 100.0, 2) if float(a.total_profit) != 0 else None
            best = max(comp_items, key=lambda c: float(c.total_profit))
            summary = {
                "baseline_label": a.label,
                "target_label": b.label,
                "difference": format_numeric_value(diff),
                "percent_change": pct,
                "higher_period": best.label,
                "higher_profit": best.total_profit,
            }

        all_matched.sort(key=lambda r: (r.date, r.record_id))
        return comp_items, summary, all_matched

    def execute(
        self,
        parsed: ParsedQuery,
        *,
        pre_filtered_records: Optional[List[ProfitRecord]] = None,
        preview_limit: int = 25,
    ) -> CalculationResult:
        """Execute deterministic calculation using validated Excel dataset."""
        dataset_version = self._dataset_store.get_dataset_version() or "empty"
        source_dict = self._dataset_store.get_source_info()
        source = SourceInfo(**source_dict)
        applied_filters = build_applied_filters_dict(parsed)

        cache_payload = {
            "parsed": parsed.model_dump(exclude={"parser_source", "confidence"}),
            "preview_limit": preview_limit,
        }
        cache_key = self._cache.build_key(dataset_version, cache_payload)
        cached_val = self._cache.get(cache_key)
        if cached_val is not None:
            result_copy: CalculationResult = cached_val.model_copy(deep=True)
            result_copy.cached = True
            return result_copy

        all_records = self._dataset_store.get_records()
        if not all_records:
            return CalculationResult(
                operation=parsed.operation,
                result=None,
                matching_records=0,
                applied_filters=applied_filters,
                source=source,
                data_quality=DataQualityReport(
                    is_complete=False,
                    warnings=["No validated Excel dataset is currently loaded."],
                ),
            )

        # Comparison queries compare multiple filter slices
        if parsed.operation == "compare" and parsed.compare_periods:
            comp_items, comp_summary, matched_records = self._compute_comparison(
                all_records, parsed.compare_periods
            )
            quality = self._assess_data_quality(matched_records)
            res = CalculationResult(
                operation="compare",
                result=comp_summary.get("difference") if comp_summary else None,
                currency=self._determine_currency(matched_records),
                matching_records=len(matched_records),
                applied_filters=applied_filters,
                source=source,
                record_ids=[r.record_id for r in matched_records],
                total_record_ids_count=len(matched_records),
                records_preview=matched_records[:preview_limit],
                comparison_results=comp_items,
                comparison_summary=comp_summary,
                calculation_breakdown=(
                    " vs ".join(f"{c.label}: {c.currency} {c.total_profit}" for c in comp_items)
                ),
                data_quality=quality,
                cached=False,
            )
            self._cache.set(cache_key, res)
            return res

        matched = (
            pre_filtered_records
            if pre_filtered_records is not None
            else filter_records(
                all_records,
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
        )

        # When a numeric profit threshold filters out individual days, assess calendar completeness
        # against the underlying calendar slice rather than mistaking filtered days for missing Excel rows.
        quality_records = (
            filter_records(
                all_records,
                start_date=parsed.start_date,
                end_date=parsed.end_date,
                months=parsed.months,
                month_numbers=parsed.month_numbers,
                weekdays=parsed.weekdays,
                categories=parsed.categories,
                currencies=parsed.currencies,
                record_ids=parsed.record_ids,
            )
            if parsed.profit_filter is not None
            else matched
        )

        quality = self._assess_data_quality(
            quality_records,
            start_date=parsed.start_date,
            end_date=parsed.end_date,
            weekdays=parsed.weekdays,
            months=parsed.months,
            record_ids=parsed.record_ids,
        )
        currency = self._determine_currency(matched if matched else all_records)
        df = self._records_to_df(matched)
        record_ids = [r.record_id for r in matched]

        if df.empty:
            res = CalculationResult(
                operation=parsed.operation,
                result=0 if parsed.operation == "count" else None,
                currency=currency,
                matching_records=0,
                applied_filters=applied_filters,
                source=source,
                record_ids=[],
                total_record_ids_count=0,
                records_preview=[],
                calculation_breakdown="0 matching records found for the requested filters.",
                data_quality=quality,
                cached=False,
            )
            self._cache.set(cache_key, res)
            return res

        op = parsed.operation
        result_value: Any = None
        grouped_items: List[GroupedCalculationItem] = []
        breakdown: Optional[str] = None
        preview_records = matched[:preview_limit]

        if parsed.group_by:
            group_by = parsed.group_by
            grouped_items = self._compute_grouped(df, group_by, sort_order=parsed.sort_order)
            metric_name = parsed.group_metric or "total"

            if parsed.group_filter is not None:
                grouped_items = [
                    g
                    for g in grouped_items
                    if matches_profit_condition(
                        self._group_metric_value(g, metric_name), parsed.group_filter
                    )
                ]
                qualifying_keys = {g.key for g in grouped_items}
                matched = [
                    r for r in matched if self._record_group_key(r, group_by) in qualifying_keys
                ]
                record_ids = [r.record_id for r in matched]
                preview_records = matched[:preview_limit]

                cond_text = format_profit_condition(parsed.group_filter)
                metric_label = f"{metric_name} profit" if metric_name != "count" else "record count"
                group_preview = ", ".join(
                    f"{g.key} ({currency} {g.average_profit if metric_name == 'average' else g.total_profit:,})"
                    if metric_name != "average"
                    else f"{g.key} (avg {currency} {g.average_profit})"
                    for g in grouped_items[:12]
                )
                if op == "count":
                    result_value = len(grouped_items)
                    breakdown = (
                        f"{len(grouped_items)} {group_by}(s) matched {metric_label} {cond_text}"
                        + (f": {group_preview}" if group_preview else ".")
                    )
                elif grouped_items and parsed.sort_order in ("asc", "desc") and parsed.limit == 1:
                    top_group = grouped_items[0]
                    result_value = f"{top_group.key} ({currency} {top_group.total_profit})"
                    breakdown = (
                        f"Top {group_by} matching {metric_label} {cond_text}: "
                        f"{top_group.key} with {currency} {top_group.total_profit}"
                    )
                else:
                    tot = sum(float(g.total_profit) for g in grouped_items)
                    result_value = format_numeric_value(tot)
                    breakdown = (
                        f"{len(grouped_items)} {group_by}(s) matched {metric_label} {cond_text}; "
                        f"combined profit = {currency} {result_value}"
                        + (f" ({group_preview})" if group_preview else "")
                    )
            elif op == "count":
                result_value = len(grouped_items)
                breakdown = f"Count of distinct {group_by}(s) = {len(grouped_items)}"
            elif grouped_items:
                if parsed.sort_order in ("asc", "desc") and parsed.limit == 1:
                    top_group = grouped_items[0]
                    result_value = f"{top_group.key} ({currency} {top_group.total_profit})"
                    breakdown = (
                        f"Top {group_by}: {top_group.key} with total {currency} {top_group.total_profit} "
                        f"across {top_group.record_count} records"
                    )
                else:
                    tot = float(df["profit"].sum())
                    result_value = format_numeric_value(tot)
                    breakdown = (
                        f"Grouped {len(matched)} records by {group_by} across {len(grouped_items)} group(s); "
                        f"combined total = {currency} {result_value}"
                    )
        elif op == "sum":
            tot = float(df["profit"].sum())
            result_value = format_numeric_value(tot)
            breakdown = self._build_sum_breakdown(matched, tot)
        elif op == "average":
            tot = float(df["profit"].sum())
            avg = float(df["profit"].mean())
            result_value = round(avg, 2)
            breakdown = f"{format_numeric_value(tot)} / {len(matched)} records = {result_value}"
        elif op == "min":
            mn = float(df["profit"].min())
            result_value = format_numeric_value(mn)
            min_records = [r for r in matched if r.profit == mn]
            preview_records = min_records[:preview_limit]
            record_ids = [r.record_id for r in min_records]
            breakdown = (
                f"Minimum across {len(matched)} records: {result_value} "
                f"on {', '.join(r.date for r in min_records[:5])}"
            )
        elif op == "max":
            mx = float(df["profit"].max())
            result_value = format_numeric_value(mx)
            max_records = [r for r in matched if r.profit == mx]
            preview_records = max_records[:preview_limit]
            record_ids = [r.record_id for r in max_records]
            breakdown = (
                f"Maximum across {len(matched)} records: {result_value} "
                f"on {', '.join(r.date for r in max_records[:5])}"
            )
        elif op == "count":
            result_value = len(matched)
            cond_suffix = (
                f" with profit {format_profit_condition(parsed.profit_filter)}"
                if parsed.profit_filter is not None
                else ""
            )
            breakdown = f"Count of matching records{cond_suffix} = {len(matched)}"
        elif op in ("group_sum", "growth", "explain"):
            group_by = parsed.group_by or "month"
            grouped_items = self._compute_grouped(df, group_by, sort_order=parsed.sort_order)
            if grouped_items:
                if parsed.sort_order in ("asc", "desc") and parsed.limit == 1:
                    top_group = grouped_items[0]
                    result_value = f"{top_group.key} ({currency} {top_group.total_profit})"
                    breakdown = (
                        f"Top {group_by}: {top_group.key} with total {currency} {top_group.total_profit} "
                        f"across {top_group.record_count} records"
                    )
                else:
                    tot = float(df["profit"].sum())
                    result_value = format_numeric_value(tot)
                    breakdown = (
                        f"Grouped {len(matched)} records by {group_by} across {len(grouped_items)} group(s); "
                        f"combined total = {currency} {result_value}"
                    )
        elif op == "list":
            tot = float(df["profit"].sum())
            result_value = len(matched)
            if parsed.sort_order == "desc":
                matched_sorted = sorted(matched, key=lambda r: (-r.profit, r.date))
            elif parsed.sort_order == "asc":
                matched_sorted = sorted(matched, key=lambda r: (r.profit, r.date))
            else:
                matched_sorted = matched
            limit = parsed.limit or preview_limit
            preview_records = matched_sorted[:limit]
            breakdown = (
                f"Returned {len(matched)} matching record(s) with combined profit "
                f"{currency} {format_numeric_value(tot)}"
            )

        res = CalculationResult(
            operation=op,
            result=result_value,
            currency=currency,
            matching_records=len(matched),
            applied_filters=applied_filters,
            source=source,
            record_ids=record_ids,
            total_record_ids_count=len(record_ids),
            records_preview=preview_records,
            grouped_results=grouped_items,
            calculation_breakdown=breakdown,
            data_quality=quality,
            cached=False,
        )
        self._cache.set(cache_key, res)
        return res
