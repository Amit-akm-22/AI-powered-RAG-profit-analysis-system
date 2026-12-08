"""Unit tests for Excel processing and multi-stage data validation."""

from datetime import date, datetime
from pathlib import Path

import openpyxl

from app.config import Settings
from app.services.excel_processor import ExcelProcessor


def _make_workbook(path: Path, sheet_name: str, headers: list, rows: list) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    if headers is not None:
        ws.append(headers)
    for row in rows:
        ws.append(row)
    wb.save(path)
    wb.close()
    return path


VALID_HEADERS = [
    "Record ID",
    "Date",
    "Day",
    "Month",
    "Month Number",
    "Profit",
    "Currency",
    "Category",
]


def test_valid_365_day_workbook(tmp_settings: Settings, sample_excel_path: Path) -> None:
    processor = ExcelProcessor(tmp_settings)
    res = processor.process_file(sample_excel_path)
    rep = res.validation_report

    assert rep.status == "valid"
    assert not rep.has_critical_errors
    assert rep.valid_records_count == 365
    assert rep.rejected_records_count == 0
    assert rep.date_range_start == "2025-01-01"
    assert rep.date_range_end == "2025-12-31"
    assert res.records[0].record_id == "PROFIT-001"
    assert res.records[0].profit == 1
    assert res.records[-1].record_id == "PROFIT-365"
    assert res.records[-1].profit == 365


def test_missing_worksheet_detected(tmp_settings: Settings, tmp_path: Path) -> None:
    wb_path = _make_workbook(
        tmp_path / "bad_sheet.xlsx",
        "Wrong Sheet",
        VALID_HEADERS,
        [["PROFIT-001", "2025-01-01", "Wednesday", "January", 1, 1, "INR", "Sales"]],
    )
    res = ExcelProcessor(tmp_settings).process_file(wb_path)
    assert res.validation_report.has_critical_errors
    assert res.validation_report.status == "failed"
    assert any(e.column == "Worksheet" for e in res.validation_report.critical_errors)


def test_column_schema_validation(tmp_settings: Settings, tmp_path: Path) -> None:
    wb_path = _make_workbook(
        tmp_path / "bad_cols.xlsx",
        "Profit Records",
        ["Record ID", "Date", "Profit", "Extra Col"],
        [["PROFIT-001", "2025-01-01", 10, "oops"]],
    )
    res = ExcelProcessor(tmp_settings).process_file(wb_path)
    assert res.validation_report.has_critical_errors
    msgs = " ".join(e.description for e in res.validation_report.critical_errors)
    assert "Missing required column(s)" in msgs
    assert "unexpected column(s)" in msgs


def test_excel_date_cells_and_strings_normalized(tmp_settings: Settings, tmp_path: Path) -> None:
    wb_path = _make_workbook(
        tmp_path / "date_types.xlsx",
        "Profit Records",
        VALID_HEADERS,
        [
            ["PROFIT-001", date(2025, 1, 1), "Wednesday", "January", 1, 10, "INR", "Sales"],
            ["PROFIT-002", datetime(2025, 1, 2, 14, 30), "Thursday", "January", 1, 20, "INR", "Sales"],
            ["PROFIT-003", "03-01-2025", "Friday", "January", 1, 30, "INR", "Sales"],
        ],
    )
    res = ExcelProcessor(tmp_settings).process_file(wb_path)
    assert not res.validation_report.has_critical_errors
    assert [r.date for r in res.records] == ["2025-01-01", "2025-01-02", "2025-01-03"]


def test_weekday_month_and_month_number_mismatches(tmp_settings: Settings, tmp_path: Path) -> None:
    wb_path = _make_workbook(
        tmp_path / "mismatches.xlsx",
        "Profit Records",
        VALID_HEADERS,
        [
            ["PROFIT-001", "2025-01-02", "Friday", "February", 2, 2, "INR", "Sales"],
        ],
    )
    res = ExcelProcessor(tmp_settings).process_file(wb_path)
    rep = res.validation_report
    assert rep.has_critical_errors
    assert rep.rejected_records_count == 1
    formatted = " | ".join(e.formatted_message for e in rep.critical_errors)
    assert "Row 2 | PROFIT-001 | Day | Expected Thursday, received Friday" in formatted
    assert "Expected January, received February" in formatted
    assert "Expected 1, received 2" in formatted


def test_duplicate_ids_and_dates_detected(tmp_settings: Settings, tmp_path: Path) -> None:
    wb_path = _make_workbook(
        tmp_path / "dups.xlsx",
        "Profit Records",
        VALID_HEADERS,
        [
            ["PROFIT-001", "2025-01-01", "Wednesday", "January", 1, 1, "INR", "Sales"],
            ["PROFIT-001", "2025-01-01", "Wednesday", "January", 1, 2, "INR", "Sales"],
        ],
    )
    res = ExcelProcessor(tmp_settings).process_file(wb_path)
    rep = res.validation_report
    assert rep.has_critical_errors
    assert "PROFIT-001" in rep.duplicate_record_ids
    assert "2025-01-01" in rep.duplicate_dates


def test_invalid_profit_and_partial_vs_empty_rows(tmp_settings: Settings, tmp_path: Path) -> None:
    wb_path = _make_workbook(
        tmp_path / "empty_and_bad.xlsx",
        "Profit Records",
        VALID_HEADERS,
        [
            [None, None, None, None, None, None, None, None],  # completely empty -> ignored
            ["PROFIT-001", "2025-01-01", "Wednesday", "January", 1, "not-a-number", "INR", "Sales"],
            ["PROFIT-002", "2025-01-02", "Thursday", "January", 1, 2, None, "Sales"],  # partially empty
        ],
    )
    res = ExcelProcessor(tmp_settings).process_file(wb_path)
    rep = res.validation_report
    assert rep.ignored_empty_rows == 1
    assert rep.rejected_records_count == 2
    assert rep.has_critical_errors
    cols = {e.column for e in rep.critical_errors}
    assert "Profit" in cols
    assert "Currency" in cols


def test_missing_date_sequence_detected(tmp_settings: Settings, tmp_path: Path) -> None:
    wb_path = _make_workbook(
        tmp_path / "gap.xlsx",
        "Profit Records",
        VALID_HEADERS,
        [
            ["PROFIT-001", "2025-01-01", "Wednesday", "January", 1, 1, "INR", "Sales"],
            ["PROFIT-003", "2025-01-03", "Friday", "January", 1, 3, "INR", "Sales"],
        ],
    )
    res = ExcelProcessor(tmp_settings).process_file(wb_path)
    rep = res.validation_report
    assert not rep.has_critical_errors
    assert "2025-01-02" in rep.missing_dates
    assert rep.status == "valid_with_warnings"
