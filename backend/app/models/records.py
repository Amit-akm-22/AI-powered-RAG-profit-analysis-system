"""Authoritative structured record and validation models."""

import hashlib
import json
from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field


def format_numeric_value(value: float) -> Union[int, float]:
    """Return int if the float has zero fractional part, else rounded float."""
    if float(value).is_integer():
        return int(value)
    return round(float(value), 4)


class ProfitRecord(BaseModel):
    """Structured representation of one validated Excel row."""

    record_id: str = Field(..., min_length=1)
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    day: str = Field(..., min_length=1)
    month: str = Field(..., min_length=1)
    month_number: int = Field(..., ge=1, le=12)
    profit: float
    currency: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)

    @property
    def profit_clean(self) -> Union[int, float]:
        return format_numeric_value(self.profit)

    def to_document_text(self) -> str:
        """Create searchable text representation for embeddings and BM25 indexing."""
        return (
            f"Record ID: {self.record_id}\n"
            f"Date: {self.date}\n"
            f"Day: {self.day}\n"
            f"Month: {self.month}\n"
            f"Month Number: {self.month_number}\n"
            f"Profit: {self.profit_clean} {self.currency}\n"
            f"Category: {self.category}"
        )

    def content_hash(self) -> str:
        """Deterministic SHA-256 hash of canonical record attributes."""
        canonical = json.dumps(
            {
                "record_id": self.record_id,
                "date": self.date,
                "day": self.day,
                "month": self.month,
                "month_number": self.month_number,
                "profit": self.profit_clean,
                "currency": self.currency,
                "category": self.category,
            },
            sort_keys=True,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_chroma_metadata(self) -> Dict[str, Any]:
        """Flat metadata dictionary compatible with ChromaDB scalar value rules."""
        date_int = int(self.date.replace("-", ""))
        return {
            "record_id": self.record_id,
            "date": self.date,
            "date_int": date_int,
            "day": self.day,
            "month": self.month,
            "month_number": int(self.month_number),
            "profit": float(self.profit),
            "currency": self.currency,
            "category": self.category,
            "content_hash": self.content_hash(),
        }


class ValidationIssue(BaseModel):
    """Single Excel validation error or warning with full traceability."""

    row_number: Optional[int] = None
    record_id: Optional[str] = None
    column: str
    invalid_value: Optional[str] = None
    description: str
    severity: Literal["critical", "warning"]
    formatted_message: str = ""

    def model_post_init(self, __context: Any) -> None:
        if not self.formatted_message:
            row_part = f"Row {self.row_number}" if self.row_number is not None else "Workbook"
            id_part = self.record_id if self.record_id else "N/A"
            self.formatted_message = f"{row_part} | {id_part} | {self.column} | {self.description}"


class ValidationReport(BaseModel):
    """Structured report summarizing Excel validation results."""

    filename: str
    worksheet: str
    status: Literal["valid", "valid_with_warnings", "failed"]
    total_rows_scanned: int = 0
    valid_records_count: int = 0
    rejected_records_count: int = 0
    ignored_empty_rows: int = 0
    critical_error_count: int = 0
    warning_count: int = 0
    critical_errors: List[ValidationIssue] = Field(default_factory=list)
    warnings: List[ValidationIssue] = Field(default_factory=list)
    missing_dates: List[str] = Field(default_factory=list)
    duplicate_record_ids: List[str] = Field(default_factory=list)
    duplicate_dates: List[str] = Field(default_factory=list)
    date_range_start: Optional[str] = None
    date_range_end: Optional[str] = None
    validated_at: str

    @property
    def has_critical_errors(self) -> bool:
        return self.critical_error_count > 0 or len(self.critical_errors) > 0
