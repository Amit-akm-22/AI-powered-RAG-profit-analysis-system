"""Date parsing, calendar normalization, and dataset-anchored range utilities."""

import calendar
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple


MONTH_NAMES: List[str] = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

MONTH_NAME_TO_NUMBER: Dict[str, int] = {
    **{name.lower(): idx + 1 for idx, name in enumerate(MONTH_NAMES)},
    **{name[:3].lower(): idx + 1 for idx, name in enumerate(MONTH_NAMES)},
    "sept": 9,
}

WEEKDAY_NAMES: List[str] = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

WEEKDAY_ORDER: Dict[str, int] = {name: idx for idx, name in enumerate(WEEKDAY_NAMES)}

WEEKDAY_ALIASES: Dict[str, str] = {
    "monday": "Monday",
    "mon": "Monday",
    "tuesday": "Tuesday",
    "tue": "Tuesday",
    "tues": "Tuesday",
    "wednesday": "Wednesday",
    "wed": "Wednesday",
    "thursday": "Thursday",
    "thu": "Thursday",
    "thur": "Thursday",
    "thurs": "Thursday",
    "friday": "Friday",
    "fri": "Friday",
    "saturday": "Saturday",
    "sat": "Saturday",
    "sunday": "Sunday",
    "sun": "Sunday",
}

DATE_STRING_FORMATS: Tuple[str, ...] = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%d %B %Y",
    "%d %b %Y",
    "%B %d, %Y",
    "%b %d, %Y",
    "%B %d %Y",
    "%b %d %Y",
)


def parse_excel_date(value: Any) -> date:
    """Parse an Excel cell value (datetime, date, serial number, or string) into a date."""
    if value is None or isinstance(value, bool):
        raise ValueError(f"Invalid date value: {value!r}")

    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    # Excel serial date number (1899-12-30 origin accounts for Excel 1900 leap-year quirk)
    if isinstance(value, (int, float)):
        if value <= 0 or value > 100000:
            raise ValueError(f"Excel serial date out of reasonable range: {value}")
        excel_epoch = date(1899, 12, 30)
        return excel_epoch + timedelta(days=int(round(float(value))))

    raw = str(value).strip()
    if not raw:
        raise ValueError("Empty date string")

    # Handle ISO timestamps with fractional seconds or timezone suffix
    if "T" in raw and len(raw) >= 10:
        iso_candidate = raw[:10]
        try:
            return datetime.strptime(iso_candidate, "%Y-%m-%d").date()
        except ValueError:
            pass

    for fmt in DATE_STRING_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue

    raise ValueError(f"Unrecognized date format: {raw!r}")


def parse_iso_date(value: str) -> date:
    """Strictly parse YYYY-MM-DD ISO string."""
    return datetime.strptime(value.strip(), "%Y-%m-%d").date()


def normalize_month_name(value: Any) -> Optional[str]:
    """Normalize full or abbreviated month string to canonical title-case name."""
    if value is None:
        return None
    key = str(value).strip().lower()
    month_num = MONTH_NAME_TO_NUMBER.get(key)
    if month_num is None:
        return None
    return MONTH_NAMES[month_num - 1]


def month_name_to_number(value: str) -> Optional[int]:
    """Convert month name or abbreviation to 1-12."""
    return MONTH_NAME_TO_NUMBER.get(value.strip().lower())


def normalize_weekday_name(value: Any) -> Optional[str]:
    """Normalize weekday string or plural (e.g., 'Thursdays') to canonical weekday."""
    if value is None:
        return None
    key = str(value).strip().lower()
    if key.endswith("s") and key[:-1] in WEEKDAY_ALIASES:
        key = key[:-1]
    return WEEKDAY_ALIASES.get(key)


def expected_weekday_for_date(d: date) -> str:
    """Return canonical weekday name for a date."""
    return WEEKDAY_NAMES[d.weekday()]


def expected_month_for_date(d: date) -> str:
    """Return canonical month name for a date."""
    return MONTH_NAMES[d.month - 1]


def resolve_month_range(month_name: str, year: int) -> Tuple[str, str]:
    """Return inclusive ISO (start_date, end_date) for a month in a given year."""
    canonical = normalize_month_name(month_name)
    if not canonical:
        raise ValueError(f"Unknown month name: {month_name!r}")
    month_num = MONTH_NAME_TO_NUMBER[canonical.lower()]
    _, last_day = calendar.monthrange(year, month_num)
    return (
        date(year, month_num, 1).isoformat(),
        date(year, month_num, last_day).isoformat(),
    )


def resolve_quarter_range(quarter: int, year: int) -> Tuple[str, str]:
    """Return inclusive ISO (start_date, end_date) for quarter 1..4."""
    if quarter not in (1, 2, 3, 4):
        raise ValueError(f"Quarter must be 1..4, got {quarter}")
    start_month = (quarter - 1) * 3 + 1
    end_month = start_month + 2
    _, last_day = calendar.monthrange(year, end_month)
    return (
        date(year, start_month, 1).isoformat(),
        date(year, end_month, last_day).isoformat(),
    )


def resolve_half_range(half: int, year: int) -> Tuple[str, str]:
    """Return inclusive ISO (start_date, end_date) for H1 or H2."""
    if half == 1:
        return (date(year, 1, 1).isoformat(), date(year, 6, 30).isoformat())
    if half == 2:
        return (date(year, 7, 1).isoformat(), date(year, 12, 31).isoformat())
    raise ValueError(f"Half must be 1 or 2, got {half}")


def resolve_first_n_days(n: int, min_date_iso: str, max_date_iso: str) -> Tuple[str, str]:
    """Anchor 'first N days' to dataset min_date."""
    if n < 1:
        raise ValueError("N must be >= 1")
    min_d = parse_iso_date(min_date_iso)
    max_d = parse_iso_date(max_date_iso)
    end_d = min(min_d + timedelta(days=n - 1), max_d)
    return (min_d.isoformat(), end_d.isoformat())


def resolve_last_n_days(n: int, min_date_iso: str, max_date_iso: str) -> Tuple[str, str]:
    """Anchor 'last N days' to dataset max_date."""
    if n < 1:
        raise ValueError("N must be >= 1")
    min_d = parse_iso_date(min_date_iso)
    max_d = parse_iso_date(max_date_iso)
    start_d = max(max_d - timedelta(days=n - 1), min_d)
    return (start_d.isoformat(), max_d.isoformat())


def expected_dates_between(start_date_iso: str, end_date_iso: str) -> List[str]:
    """Generate inclusive list of ISO dates between start_date and end_date."""
    start_d = parse_iso_date(start_date_iso)
    end_d = parse_iso_date(end_date_iso)
    if end_d < start_d:
        return []
    days = (end_d - start_d).days + 1
    return [(start_d + timedelta(days=offset)).isoformat() for offset in range(days)]
