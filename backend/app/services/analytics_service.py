"""Analytics service generating chart-ready JSON datasets from validated records."""

from typing import List, Optional

import pandas as pd

from app.models.records import ProfitRecord, format_numeric_value
from app.models.schemas import (
    AnalyticsSummaryResponse,
    CategoryAnalyticsPoint,
    CategoryAnalyticsResponse,
    DailyAnalyticsPoint,
    DailyAnalyticsResponse,
    MonthlyAnalyticsPoint,
    MonthlyAnalyticsResponse,
    WeekdayAnalyticsPoint,
    WeekdayAnalyticsResponse,
)
from app.services.dataset_store import DatasetStore
from app.utils.date_utils import MONTH_NAMES, WEEKDAY_NAMES, WEEKDAY_ORDER
from app.utils.metadata_filters import filter_records


class AnalyticsService:
    """Computes summary, monthly, daily, weekday, and category analytics using Pandas."""

    def __init__(self, dataset_store: DatasetStore) -> None:
        self._dataset_store = dataset_store

    @staticmethod
    def _to_df(records: List[ProfitRecord]) -> pd.DataFrame:
        if not records:
            return pd.DataFrame()
        return pd.DataFrame([r.model_dump() for r in records])

    @staticmethod
    def _resolve_currency(records: List[ProfitRecord]) -> str:
        currencies = sorted({r.currency for r in records})
        if len(currencies) == 1:
            return currencies[0]
        return "INR" if not currencies else "MIXED"

    def get_summary(self) -> AnalyticsSummaryResponse:
        records = self._dataset_store.get_records()
        if not records:
            return AnalyticsSummaryResponse(has_data=False)

        df = self._to_df(records)
        currency = self._resolve_currency(records)
        total_profit = format_numeric_value(float(df["profit"].sum()))
        avg_profit = round(float(df["profit"].mean()), 2)

        max_idx = df["profit"].idxmax()
        min_idx = df["profit"].idxmin()
        max_row = df.loc[max_idx]
        min_row = df.loc[min_idx]

        month_totals = df.groupby("month", as_index=False)["profit"].sum()
        best_month_row = month_totals.loc[month_totals["profit"].idxmax()]

        weekday_totals = df.groupby("day", as_index=False)["profit"].sum()
        best_weekday_row = weekday_totals.loc[weekday_totals["profit"].idxmax()]

        return AnalyticsSummaryResponse(
            has_data=True,
            total_profit=total_profit,
            total_records=len(records),
            average_profit=avg_profit,
            highest_profit=format_numeric_value(float(max_row["profit"])),
            highest_profit_date=str(max_row["date"]),
            highest_profit_record_id=str(max_row["record_id"]),
            lowest_profit=format_numeric_value(float(min_row["profit"])),
            lowest_profit_date=str(min_row["date"]),
            lowest_profit_record_id=str(min_row["record_id"]),
            best_month=str(best_month_row["month"]),
            best_month_profit=format_numeric_value(float(best_month_row["profit"])),
            best_weekday=str(best_weekday_row["day"]),
            best_weekday_profit=format_numeric_value(float(best_weekday_row["profit"])),
            currency=currency,
            date_range_start=records[0].date,
            date_range_end=records[-1].date,
        )

    def get_monthly(self) -> MonthlyAnalyticsResponse:
        records = self._dataset_store.get_records()
        if not records:
            return MonthlyAnalyticsResponse(items=[])

        df = self._to_df(records)
        currency = self._resolve_currency(records)
        grouped = (
            df.groupby(["month_number", "month"], as_index=False)["profit"]
            .agg(
                total_profit="sum",
                average_profit="mean",
                record_count="count",
                min_profit="min",
                max_profit="max",
            )
            .sort_values("month_number")
        )

        items: List[MonthlyAnalyticsPoint] = []
        prev_total: Optional[float] = None
        for _, row in grouped.iterrows():
            tot = float(row["total_profit"])
            mom_change = None
            mom_pct = None
            if prev_total is not None:
                diff = tot - prev_total
                mom_change = format_numeric_value(diff)
                mom_pct = round((diff / prev_total) * 100.0, 2) if prev_total != 0 else None
            prev_total = tot
            items.append(
                MonthlyAnalyticsPoint(
                    month=str(row["month"]),
                    month_number=int(row["month_number"]),
                    total_profit=format_numeric_value(tot),
                    average_profit=round(float(row["average_profit"]), 2),
                    record_count=int(row["record_count"]),
                    min_profit=format_numeric_value(float(row["min_profit"])),
                    max_profit=format_numeric_value(float(row["max_profit"])),
                    mom_change=mom_change,
                    mom_growth_percent=mom_pct,
                )
            )
        return MonthlyAnalyticsResponse(currency=currency, items=items)

    def get_daily(
        self,
        *,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        month: Optional[str] = None,
    ) -> DailyAnalyticsResponse:
        records = self._dataset_store.get_records()
        if not records:
            return DailyAnalyticsResponse(items=[])

        filtered = filter_records(
            records,
            start_date=start_date,
            end_date=end_date,
            months=[month] if month else None,
        )
        currency = self._resolve_currency(filtered or records)
        items = [
            DailyAnalyticsPoint(
                record_id=r.record_id,
                date=r.date,
                day=r.day,
                month=r.month,
                profit=r.profit_clean,
                currency=r.currency,
                category=r.category,
            )
            for r in filtered
        ]
        return DailyAnalyticsResponse(currency=currency, items=items)

    def get_weekday(self) -> WeekdayAnalyticsResponse:
        records = self._dataset_store.get_records()
        if not records:
            return WeekdayAnalyticsResponse(items=[])

        df = self._to_df(records)
        currency = self._resolve_currency(records)
        grouped = (
            df.groupby("day", as_index=False)["profit"]
            .agg(total_profit="sum", average_profit="mean", record_count="count")
        )
        grouped["day_order"] = grouped["day"].map(lambda d: WEEKDAY_ORDER.get(d, 99))
        grouped = grouped.sort_values("day_order")

        items = [
            WeekdayAnalyticsPoint(
                day=str(row["day"]),
                day_order=int(row["day_order"]),
                total_profit=format_numeric_value(float(row["total_profit"])),
                average_profit=round(float(row["average_profit"]), 2),
                record_count=int(row["record_count"]),
            )
            for _, row in grouped.iterrows()
        ]
        return WeekdayAnalyticsResponse(currency=currency, items=items)

    def get_category(self) -> CategoryAnalyticsResponse:
        records = self._dataset_store.get_records()
        if not records:
            return CategoryAnalyticsResponse(items=[])

        df = self._to_df(records)
        currency = self._resolve_currency(records)
        grand_total = float(df["profit"].sum())
        grouped = (
            df.groupby("category", as_index=False)["profit"]
            .agg(total_profit="sum", average_profit="mean", record_count="count")
            .sort_values("total_profit", ascending=False)
        )

        items = []
        for _, row in grouped.iterrows():
            tot = float(row["total_profit"])
            share = round((tot / grand_total) * 100.0, 2) if grand_total != 0 else 0.0
            items.append(
                CategoryAnalyticsPoint(
                    category=str(row["category"]),
                    total_profit=format_numeric_value(tot),
                    average_profit=round(float(row["average_profit"]), 2),
                    record_count=int(row["record_count"]),
                    share_percent=share,
                )
            )
        return CategoryAnalyticsResponse(currency=currency, items=items)
