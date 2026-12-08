"""Unit tests for exact Python/Pandas calculation engine and expected 2025 targets."""

from typing import List

from app.container import AppContainer
from app.models.records import ProfitRecord
from app.models.schemas import ComparisonPeriod, ParsedQuery


def test_expected_2025_profit_targets(populated_container: AppContainer) -> None:
    engine = populated_container.calculation_engine

    # First 7 days: 1+2+3+4+5+6+7 = 28
    r7 = engine.execute(ParsedQuery(operation="sum", start_date="2025-01-01", end_date="2025-01-07"))
    assert r7.result == 28
    assert r7.matching_records == 7
    assert r7.data_quality.is_complete is True
    assert r7.calculation_breakdown == "1 + 2 + 3 + 4 + 5 + 6 + 7 = 28"

    # January: 1..31 = 496
    r_jan = engine.execute(
        ParsedQuery(operation="sum", start_date="2025-01-01", end_date="2025-01-31", months=["January"])
    )
    assert r_jan.result == 496
    assert r_jan.matching_records == 31

    # First 10 days: 1..10 = 55
    r10 = engine.execute(ParsedQuery(operation="sum", start_date="2025-01-01", end_date="2025-01-10"))
    assert r10.result == 55

    # First 15 days: 1..15 = 120
    r15 = engine.execute(ParsedQuery(operation="sum", start_date="2025-01-01", end_date="2025-01-15"))
    assert r15.result == 120

    # Full year: 365 * 366 / 2 = 66795
    r_all = engine.execute(ParsedQuery(operation="sum", start_date="2025-01-01", end_date="2025-12-31"))
    assert r_all.result == 66795
    assert r_all.matching_records == 365
    assert r_all.data_quality.is_complete is True


def test_aggregations_grouping_and_comparison(populated_container: AppContainer) -> None:
    engine = populated_container.calculation_engine

    avg_res = engine.execute(ParsedQuery(operation="average"))
    assert avg_res.result == 183.0

    min_res = engine.execute(ParsedQuery(operation="min"))
    assert min_res.result == 1
    assert min_res.record_ids == ["PROFIT-001"]

    max_res = engine.execute(ParsedQuery(operation="max"))
    assert max_res.result == 365
    assert max_res.record_ids == ["PROFIT-365"]

    cnt_res = engine.execute(ParsedQuery(operation="count", months=["February"]))
    assert cnt_res.result == 28

    # Monthly grouping
    monthly = engine.execute(ParsedQuery(operation="group_sum", group_by="month"))
    assert len(monthly.grouped_results) == 12
    assert monthly.grouped_results[0].key == "January"
    assert monthly.grouped_results[0].total_profit == 496
    assert monthly.grouped_results[1].key == "February"
    assert monthly.grouped_results[1].total_profit == 1274

    # Weekday grouping ordered Monday -> Sunday
    weekday = engine.execute(ParsedQuery(operation="group_sum", group_by="weekday"))
    assert [w.key for w in weekday.grouped_results] == [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ]

    # Date-range comparison (January vs February)
    cmp_res = engine.execute(
        ParsedQuery(
            operation="compare",
            compare_periods=[
                ComparisonPeriod(label="January", start_date="2025-01-01", end_date="2025-01-31"),
                ComparisonPeriod(label="February", start_date="2025-02-01", end_date="2025-02-28"),
            ],
        )
    )
    assert len(cmp_res.comparison_results) == 2
    assert cmp_res.comparison_summary["difference"] == 778
    assert cmp_res.comparison_summary["higher_period"] == "February"

    # Cache hit on repeat identical query
    cmp_cached = engine.execute(
        ParsedQuery(
            operation="compare",
            compare_periods=[
                ComparisonPeriod(label="January", start_date="2025-01-01", end_date="2025-01-31"),
                ComparisonPeriod(label="February", start_date="2025-02-01", end_date="2025-02-28"),
            ],
        )
    )
    assert cmp_cached.cached is True


def test_missing_date_reported_in_calculation(
    test_container: AppContainer,
    sample_records: List[ProfitRecord],
) -> None:
    # Remove 2025-01-04 from Jan 1..7 slice
    incomplete = [r for r in sample_records[:7] if r.date != "2025-01-04"]
    test_container.dataset_store.save_active_dataset(incomplete, "profit_data.xlsx", "Profit Records")

    res = test_container.calculation_engine.execute(
        ParsedQuery(operation="sum", start_date="2025-01-01", end_date="2025-01-07")
    )
    assert res.matching_records == 6
    assert res.result == 24
    assert res.data_quality.is_complete is False
    assert res.data_quality.expected_dates_count == 7
    assert res.data_quality.actual_dates_count == 6
    assert res.data_quality.missing_dates == ["2025-01-04"]
