"""Excel workbook processing and multi-stage data validation service."""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

import openpyxl
import pandas as pd

from app.config import Settings
from app.models.records import ProfitRecord, ValidationIssue, ValidationReport
from app.utils.date_utils import (
    expected_dates_between,
    expected_month_for_date,
    expected_weekday_for_date,
    normalize_month_name,
    normalize_weekday_name,
    parse_excel_date,
)

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS: Tuple[str, ...] = (
    "Record ID",
    "Date",
    "Day",
    "Month",
    "Month Number",
    "Profit",
    "Currency",
    "Category",
)


@dataclass
class ExcelProcessingResult:
    """Container returned by ExcelProcessor.process_file."""

    records: List[ProfitRecord]
    dataframe: pd.DataFrame
    validation_report: ValidationReport


class ExcelProcessor:
    """Loads, normalizes, and strictly validates the Profit Records Excel worksheet."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @staticmethod
    def _is_blank(value: Any) -> bool:
        if value is None:
            return True
        if isinstance(value, str) and value.strip() == "":
            return True
        return False

    @staticmethod
    def _parse_int(value: Any) -> Optional[int]:
        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            if math.isnan(value) or math.isinf(value) or not value.is_integer():
                return None
            return int(value)
        raw = str(value).strip()
        if not raw:
            return None
        try:
            f_val = float(raw)
            if not f_val.is_integer():
                return None
            return int(f_val)
        except ValueError:
            return None

    @staticmethod
    def _parse_float(value: Any) -> Optional[float]:
        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            f_val = float(value)
            if math.isnan(f_val) or math.isinf(f_val):
                return None
            return f_val
        raw = str(value).strip().replace(",", "")
        if not raw:
            return None
        try:
            f_val = float(raw)
            if math.isnan(f_val) or math.isinf(f_val):
                return None
            return f_val
        except ValueError:
            return None

    def process_file(
        self,
        file_path: Union[str, Path],
        *,
        filename: Optional[str] = None,
        worksheet_name: Optional[str] = None,
    ) -> ExcelProcessingResult:
        """Read and validate an Excel workbook without modifying the source file."""
        path = Path(file_path)
        display_filename = filename or path.name or self._settings.google_drive_filename
        target_sheet = worksheet_name or self._settings.google_drive_worksheet
        now_iso = datetime.now(timezone.utc).isoformat()

        critical_errors: List[ValidationIssue] = []
        warnings: List[ValidationIssue] = []

        if not path.exists() or not path.is_file():
            critical_errors.append(
                ValidationIssue(
                    row_number=None,
                    record_id=None,
                    column="Workbook",
                    invalid_value=str(path),
                    description="Excel workbook file does not exist or cannot be read.",
                    severity="critical",
                )
            )
            return ExcelProcessingResult(
                records=[],
                dataframe=pd.DataFrame(columns=REQUIRED_COLUMNS),
                validation_report=ValidationReport(
                    filename=display_filename,
                    worksheet=target_sheet,
                    status="failed",
                    critical_error_count=len(critical_errors),
                    critical_errors=critical_errors,
                    validated_at=now_iso,
                ),
            )

        workbook = None
        try:
            workbook = openpyxl.load_workbook(path, data_only=True, read_only=False)
        except Exception as exc:
            logger.exception("Failed to open Excel workbook")
            critical_errors.append(
                ValidationIssue(
                    row_number=None,
                    record_id=None,
                    column="Workbook",
                    invalid_value=display_filename,
                    description=f"Corrupted or unreadable Excel workbook: {exc}",
                    severity="critical",
                )
            )
            return ExcelProcessingResult(
                records=[],
                dataframe=pd.DataFrame(columns=REQUIRED_COLUMNS),
                validation_report=ValidationReport(
                    filename=display_filename,
                    worksheet=target_sheet,
                    status="failed",
                    critical_error_count=len(critical_errors),
                    critical_errors=critical_errors,
                    validated_at=now_iso,
                ),
            )

        try:
            if target_sheet not in workbook.sheetnames:
                critical_errors.append(
                    ValidationIssue(
                        row_number=None,
                        record_id=None,
                        column="Worksheet",
                        invalid_value=target_sheet,
                        description=(
                            f"Required worksheet '{target_sheet}' not found. "
                            f"Available sheets: {', '.join(workbook.sheetnames)}"
                        ),
                        severity="critical",
                    )
                )
                return ExcelProcessingResult(
                    records=[],
                    dataframe=pd.DataFrame(columns=REQUIRED_COLUMNS),
                    validation_report=ValidationReport(
                        filename=display_filename,
                        worksheet=target_sheet,
                        status="failed",
                        critical_error_count=len(critical_errors),
                        critical_errors=critical_errors,
                        validated_at=now_iso,
                    ),
                )

            sheet = workbook[target_sheet]
            header_cells = [cell.value for cell in sheet[1]] if sheet.max_row >= 1 else []
            # Trim trailing completely empty columns caused by Excel formatting
            while header_cells and self._is_blank(header_cells[-1]):
                header_cells.pop()

            headers = [str(h).strip() if h is not None else "" for h in header_cells]
            col_map: Dict[str, int] = {}
            duplicate_headers: List[str] = []
            for idx, name in enumerate(headers):
                if not name:
                    critical_errors.append(
                        ValidationIssue(
                            row_number=1,
                            record_id=None,
                            column=f"Column {idx + 1}",
                            invalid_value="",
                            description="Blank header column detected inside schema range.",
                            severity="critical",
                        )
                    )
                    continue
                if name in col_map:
                    duplicate_headers.append(name)
                else:
                    col_map[name] = idx

            if duplicate_headers:
                critical_errors.append(
                    ValidationIssue(
                        row_number=1,
                        record_id=None,
                        column="Header",
                        invalid_value=", ".join(duplicate_headers),
                        description=f"Duplicate column headers found: {', '.join(duplicate_headers)}",
                        severity="critical",
                    )
                )

            missing_cols = [c for c in REQUIRED_COLUMNS if c not in col_map]
            extra_cols = [c for c in headers if c and c not in REQUIRED_COLUMNS]

            if missing_cols:
                critical_errors.append(
                    ValidationIssue(
                        row_number=1,
                        record_id=None,
                        column="Header",
                        invalid_value=", ".join(headers),
                        description=f"Missing required column(s): {', '.join(missing_cols)}",
                        severity="critical",
                    )
                )
            if extra_cols:
                critical_errors.append(
                    ValidationIssue(
                        row_number=1,
                        record_id=None,
                        column="Header",
                        invalid_value=", ".join(extra_cols),
                        description=(
                            f"Workbook must contain exactly 8 columns; unexpected column(s): "
                            f"{', '.join(extra_cols)}"
                        ),
                        severity="critical",
                    )
                )

            if critical_errors:
                return ExcelProcessingResult(
                    records=[],
                    dataframe=pd.DataFrame(columns=REQUIRED_COLUMNS),
                    validation_report=ValidationReport(
                        filename=display_filename,
                        worksheet=target_sheet,
                        status="failed",
                        critical_error_count=len(critical_errors),
                        critical_errors=critical_errors,
                        validated_at=now_iso,
                    ),
                )

            total_rows_scanned = 0
            ignored_empty_rows = 0
            rejected_records_count = 0
            candidate_rows: List[Tuple[int, ProfitRecord]] = []

            seen_record_ids: Dict[str, int] = {}
            seen_dates: Dict[str, int] = {}
            dup_record_ids: Set[str] = set()
            dup_dates: Set[str] = set()

            width = len(headers)
            for row_idx in range(2, sheet.max_row + 1):
                raw_values = [sheet.cell(row=row_idx, column=c + 1).value for c in range(width)]

                if all(self._is_blank(val) for val in raw_values):
                    ignored_empty_rows += 1
                    continue

                total_rows_scanned += 1
                row_crit: List[ValidationIssue] = []
                row_warn: List[ValidationIssue] = []

                def val_for(col_name: str) -> Any:
                    return raw_values[col_map[col_name]]

                raw_record_id = val_for("Record ID")
                record_id_str = str(raw_record_id).strip() if not self._is_blank(raw_record_id) else None

                # Check partially empty fields
                for col_name in REQUIRED_COLUMNS:
                    cell_val = val_for(col_name)
                    if self._is_blank(cell_val):
                        row_crit.append(
                            ValidationIssue(
                                row_number=row_idx,
                                record_id=record_id_str,
                                column=col_name,
                                invalid_value=None,
                                description=f"Missing required value in column '{col_name}'.",
                                severity="critical",
                            )
                        )

                # Validate Record ID uniqueness
                if record_id_str is not None:
                    norm_id = record_id_str.upper()
                    if norm_id in seen_record_ids:
                        dup_record_ids.add(record_id_str)
                        row_crit.append(
                            ValidationIssue(
                                row_number=row_idx,
                                record_id=record_id_str,
                                column="Record ID",
                                invalid_value=record_id_str,
                                description=(
                                    f"Duplicate Record ID '{record_id_str}' "
                                    f"(first seen at Row {seen_record_ids[norm_id]})."
                                ),
                                severity="critical",
                            )
                        )
                    else:
                        seen_record_ids[norm_id] = row_idx

                # Validate Date
                parsed_date = None
                raw_date = val_for("Date")
                if not self._is_blank(raw_date):
                    try:
                        parsed_date = parse_excel_date(raw_date)
                        iso_date = parsed_date.isoformat()
                        if iso_date in seen_dates:
                            dup_dates.add(iso_date)
                            row_crit.append(
                                ValidationIssue(
                                    row_number=row_idx,
                                    record_id=record_id_str,
                                    column="Date",
                                    invalid_value=iso_date,
                                    description=(
                                        f"Duplicate Date '{iso_date}' "
                                        f"(first seen at Row {seen_dates[iso_date]})."
                                    ),
                                    severity="critical",
                                )
                            )
                        else:
                            seen_dates[iso_date] = row_idx

                        if parsed_date.year != self._settings.expected_dataset_year:
                            row_warn.append(
                                ValidationIssue(
                                    row_number=row_idx,
                                    record_id=record_id_str,
                                    column="Date",
                                    invalid_value=iso_date,
                                    description=(
                                        f"Date '{iso_date}' falls outside expected year "
                                        f"{self._settings.expected_dataset_year}."
                                    ),
                                    severity="warning",
                                )
                            )
                    except ValueError as exc:
                        row_crit.append(
                            ValidationIssue(
                                row_number=row_idx,
                                record_id=record_id_str,
                                column="Date",
                                invalid_value=str(raw_date),
                                description=f"Invalid date value '{raw_date}': {exc}",
                                severity="critical",
                            )
                        )

                # Validate Day (weekday consistency)
                raw_day = val_for("Day")
                norm_day = None
                if not self._is_blank(raw_day):
                    norm_day = normalize_weekday_name(raw_day)
                    if norm_day is None:
                        row_crit.append(
                            ValidationIssue(
                                row_number=row_idx,
                                record_id=record_id_str,
                                column="Day",
                                invalid_value=str(raw_day),
                                description=f"Unrecognized weekday '{raw_day}'.",
                                severity="critical",
                            )
                        )
                    elif parsed_date is not None:
                        expected_day = expected_weekday_for_date(parsed_date)
                        if norm_day != expected_day:
                            row_crit.append(
                                ValidationIssue(
                                    row_number=row_idx,
                                    record_id=record_id_str,
                                    column="Day",
                                    invalid_value=str(raw_day),
                                    description=f"Expected {expected_day}, received {str(raw_day).strip()}",
                                    severity="critical",
                                )
                            )

                # Validate Month consistency
                raw_month = val_for("Month")
                norm_month = None
                if not self._is_blank(raw_month):
                    norm_month = normalize_month_name(raw_month)
                    if norm_month is None:
                        row_crit.append(
                            ValidationIssue(
                                row_number=row_idx,
                                record_id=record_id_str,
                                column="Month",
                                invalid_value=str(raw_month),
                                description=f"Unrecognized month '{raw_month}'.",
                                severity="critical",
                            )
                        )
                    elif parsed_date is not None:
                        expected_month = expected_month_for_date(parsed_date)
                        if norm_month != expected_month:
                            row_crit.append(
                                ValidationIssue(
                                    row_number=row_idx,
                                    record_id=record_id_str,
                                    column="Month",
                                    invalid_value=str(raw_month),
                                    description=f"Expected {expected_month}, received {str(raw_month).strip()}",
                                    severity="critical",
                                )
                            )

                # Validate Month Number consistency
                raw_month_num = val_for("Month Number")
                parsed_month_num = None
                if not self._is_blank(raw_month_num):
                    parsed_month_num = self._parse_int(raw_month_num)
                    if parsed_month_num is None or not (1 <= parsed_month_num <= 12):
                        row_crit.append(
                            ValidationIssue(
                                row_number=row_idx,
                                record_id=record_id_str,
                                column="Month Number",
                                invalid_value=str(raw_month_num),
                                description=f"Month Number must be an integer 1-12, received '{raw_month_num}'.",
                                severity="critical",
                            )
                        )
                    elif parsed_date is not None and parsed_month_num != parsed_date.month:
                        row_crit.append(
                            ValidationIssue(
                                row_number=row_idx,
                                record_id=record_id_str,
                                column="Month Number",
                                invalid_value=str(raw_month_num),
                                description=f"Expected {parsed_date.month}, received {parsed_month_num}",
                                severity="critical",
                            )
                        )

                # Validate Profit
                raw_profit = val_for("Profit")
                parsed_profit = None
                if not self._is_blank(raw_profit):
                    parsed_profit = self._parse_float(raw_profit)
                    if parsed_profit is None:
                        row_crit.append(
                            ValidationIssue(
                                row_number=row_idx,
                                record_id=record_id_str,
                                column="Profit",
                                invalid_value=str(raw_profit),
                                description=f"Invalid numeric profit value '{raw_profit}'.",
                                severity="critical",
                            )
                        )
                    elif parsed_profit < 0:
                        row_warn.append(
                            ValidationIssue(
                                row_number=row_idx,
                                record_id=record_id_str,
                                column="Profit",
                                invalid_value=str(raw_profit),
                                description=f"Negative profit amount ({parsed_profit}).",
                                severity="warning",
                            )
                        )

                # Validate Currency
                raw_currency = val_for("Currency")
                currency_str = None
                if not self._is_blank(raw_currency):
                    currency_str = str(raw_currency).strip().upper()
                    if not currency_str.isalpha() or len(currency_str) != 3:
                        row_crit.append(
                            ValidationIssue(
                                row_number=row_idx,
                                record_id=record_id_str,
                                column="Currency",
                                invalid_value=str(raw_currency),
                                description=f"Invalid currency code '{raw_currency}'. Expected 3-letter ISO code.",
                                severity="critical",
                            )
                        )
                    elif (
                        self._settings.expected_currency
                        and currency_str != self._settings.expected_currency.upper()
                    ):
                        row_warn.append(
                            ValidationIssue(
                                row_number=row_idx,
                                record_id=record_id_str,
                                column="Currency",
                                invalid_value=currency_str,
                                description=(
                                    f"Expected currency '{self._settings.expected_currency.upper()}', "
                                    f"received '{currency_str}'."
                                ),
                                severity="warning",
                            )
                        )

                # Validate Category
                raw_category = val_for("Category")
                category_str = None
                if not self._is_blank(raw_category):
                    category_str = str(raw_category).strip()
                    if (
                        self._settings.expected_category
                        and category_str.lower() != self._settings.expected_category.lower()
                    ):
                        row_warn.append(
                            ValidationIssue(
                                row_number=row_idx,
                                record_id=record_id_str,
                                column="Category",
                                invalid_value=category_str,
                                description=(
                                    f"Expected category '{self._settings.expected_category}', "
                                    f"received '{category_str}'."
                                ),
                                severity="warning",
                            )
                        )

                critical_errors.extend(row_crit)
                warnings.extend(row_warn)

                if row_crit:
                    rejected_records_count += 1
                    continue

                assert record_id_str is not None
                assert parsed_date is not None
                assert norm_day is not None
                assert norm_month is not None
                assert parsed_month_num is not None
                assert parsed_profit is not None
                assert currency_str is not None
                assert category_str is not None

                candidate_rows.append(
                    (
                        row_idx,
                        ProfitRecord(
                            record_id=record_id_str,
                            date=parsed_date.isoformat(),
                            day=norm_day,
                            month=norm_month,
                            month_number=parsed_month_num,
                            profit=parsed_profit,
                            currency=currency_str,
                            category=category_str,
                        ),
                    )
                )

            if total_rows_scanned == 0:
                critical_errors.append(
                    ValidationIssue(
                        row_number=None,
                        record_id=None,
                        column="Dataset",
                        invalid_value="0",
                        description="Worksheet contains no data rows.",
                        severity="critical",
                    )
                )

            records = [rec for _, rec in candidate_rows]
            df = pd.DataFrame([r.model_dump() for r in records]) if records else pd.DataFrame(
                columns=["record_id", "date", "day", "month", "month_number", "profit", "currency", "category"]
            )

            missing_dates: List[str] = []
            date_range_start: Optional[str] = None
            date_range_end: Optional[str] = None

            if not df.empty:
                df = df.sort_values(by=["date", "record_id"]).reset_index(drop=True)
                unique_dates = sorted(df["date"].unique().tolist())
                date_range_start = unique_dates[0]
                date_range_end = unique_dates[-1]

                # Check internal gaps between min and max date present
                present_set = set(unique_dates)
                internal_expected = expected_dates_between(date_range_start, date_range_end)
                internal_missing = [d for d in internal_expected if d not in present_set]
                missing_dates.extend(internal_missing)
                for md in internal_missing:
                    warnings.append(
                        ValidationIssue(
                            row_number=None,
                            record_id=None,
                            column="Date",
                            invalid_value=md,
                            description=f"Missing date in sequence between {date_range_start} and {date_range_end}: {md}",
                            severity="warning",
                        )
                    )

                # Also compare against expected full calendar year if records belong to expected year
                exp_year = self._settings.expected_dataset_year
                exp_start = f"{exp_year}-01-01"
                exp_end = f"{exp_year}-12-31"
                if any(d.startswith(f"{exp_year}-") for d in unique_dates):
                    full_year_expected = expected_dates_between(exp_start, exp_end)
                    outside_missing = [
                        d for d in full_year_expected
                        if d not in present_set and d not in missing_dates
                    ]
                    if outside_missing:
                        # Record boundary / incomplete-year missing dates
                        missing_dates.extend(outside_missing)
                        warnings.append(
                            ValidationIssue(
                                row_number=None,
                                record_id=None,
                                column="Date",
                                invalid_value=f"{len(outside_missing)} missing day(s)",
                                description=(
                                    f"Dataset has {len(unique_dates)} unique date(s); missing {len(outside_missing)} "
                                    f"date(s) from expected {exp_start}..{exp_end} range "
                                    f"(e.g., {', '.join(outside_missing[:5])})."
                                ),
                                severity="warning",
                            )
                        )

            # Check duplicate counts via Pandas as cross-check
            if not df.empty:
                id_counts = Counter(df["record_id"].tolist())
                for k, cnt in id_counts.items():
                    if cnt > 1:
                        dup_record_ids.add(k)

            if critical_errors:
                status = "failed"
            elif warnings:
                status = "valid_with_warnings"
            else:
                status = "valid"

            report = ValidationReport(
                filename=display_filename,
                worksheet=target_sheet,
                status=status,
                total_rows_scanned=total_rows_scanned,
                valid_records_count=len(records),
                rejected_records_count=rejected_records_count,
                ignored_empty_rows=ignored_empty_rows,
                critical_error_count=len(critical_errors),
                warning_count=len(warnings),
                critical_errors=critical_errors,
                warnings=warnings,
                missing_dates=sorted(set(missing_dates)),
                duplicate_record_ids=sorted(dup_record_ids),
                duplicate_dates=sorted(dup_dates),
                date_range_start=date_range_start,
                date_range_end=date_range_end,
                validated_at=now_iso,
            )

            logger.info(
                "Excel validation completed",
                extra={
                    "extra_data": {
                        "filename": display_filename,
                        "status": status,
                        "valid_records": len(records),
                        "rejected_records": rejected_records_count,
                        "critical_errors": len(critical_errors),
                        "warnings": len(warnings),
                    }
                },
            )
            return ExcelProcessingResult(records=records, dataframe=df, validation_report=report)
        finally:
            if workbook is not None:
                workbook.close()
