"""Natural-language query parser combining deterministic NLP rules and Groq structured output."""

from datetime import date
import difflib
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple, Union

from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from app.config import Settings
from app.models.schemas import ComparisonPeriod, ParsedQuery, ProfitCondition
from app.services.dataset_store import DatasetStore
from app.services.token_tracker import TokenTracker, extract_groq_usage
from app.utils.date_utils import (
    MONTH_NAMES,
    MONTH_NAME_TO_NUMBER,
    WEEKDAY_NAMES,
    normalize_month_name,
    normalize_weekday_name,
    parse_iso_date,
    resolve_first_n_days,
    resolve_half_range,
    resolve_last_n_days,
    resolve_month_range,
    resolve_quarter_range,
)

logger = logging.getLogger(__name__)

RECORD_ID_PATTERN = re.compile(r"\bPROFIT-\d+\b", re.IGNORECASE)
ISO_DATE_PATTERN = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
DAY_MONTH_PATTERN = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?("
    + "|".join(MONTH_NAME_TO_NUMBER.keys())
    + r")(?:\s*,?\s*(\d{4}))?\b",
    re.IGNORECASE,
)
MONTH_DAY_PATTERN = re.compile(
    r"\b(" + "|".join(MONTH_NAME_TO_NUMBER.keys()) + r")\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s*,?\s*(\d{4}))?\b",
    re.IGNORECASE,
)
YEAR_PATTERN = re.compile(r"\b(19\d{2}|20\d{2})\b")
FIRST_N_DAYS_PATTERN = re.compile(r"\bfirst\s+(\d+)\s+days?\b", re.IGNORECASE)
LAST_N_DAYS_PATTERN = re.compile(r"\blast\s+(\d+)\s+days?\b", re.IGNORECASE)

ORDINAL_TO_MONTH_NUM: Dict[str, int] = {
    "1st": 1, "first": 1, "1": 1,
    "2nd": 2, "second": 2, "2": 2,
    "3rd": 3, "third": 3, "3": 3,
    "4th": 4, "fourth": 4, "4": 4,
    "5th": 5, "fifth": 5, "5": 5,
    "6th": 6, "sixth": 6, "6": 6,
    "7th": 7, "seventh": 7, "7": 7,
    "8th": 8, "eighth": 8, "8": 8,
    "9th": 9, "ninth": 9, "9": 9,
    "10th": 10, "tenth": 10, "10": 10,
    "11th": 11, "eleventh": 11, "11": 11,
    "12th": 12, "twelfth": 12, "12": 12,
}

ORDINAL_TOKEN_PATTERN = "|".join(
    sorted(ORDINAL_TO_MONTH_NUM.keys(), key=len, reverse=True)
)
ORDINAL_MONTH_PHRASE_PATTERN = re.compile(
    rf"\b((?:{ORDINAL_TOKEN_PATTERN})(?:\s*(?:,|and|&|to|-)\s*(?:the\s+)?(?:{ORDINAL_TOKEN_PATTERN}))*)\s+(?:months?|moths?)\b",
    re.IGNORECASE,
)
MONTH_NUMBER_PHRASE_PATTERN = re.compile(
    rf"\bmonths?\s+((?:{ORDINAL_TOKEN_PATTERN})(?:\s*(?:,|and|&|to|-)\s*(?:{ORDINAL_TOKEN_PATTERN}))*)\b",
    re.IGNORECASE,
)

FUZZY_STOPWORDS = {
    "month", "months", "moth", "moths", "profit", "profilt", "profits",
    "total", "average", "compare", "first", "second", "third", "fourth",
    "sales", "record", "records", "which", "highest", "lowest", "between",
    "during", "quarter", "monday", "sunday", "today", "there", "their",
    "these", "those", "about", "calculate", "explain", "trend", "growth",
    "ruppess", "rupees", "rupee", "more", "than", "that", "greater",
    "above", "below", "under", "least", "most", "equals", "many", "have",
    "days", "with", "from", "where", "what", "when", "only", "year",
}

_NUM_PAT = r"(\d+(?:,\d+)*(?:\.\d+)?)"
_CURR_PRE = r"(?:(?:inr|rs\.?|₹)\s*)?"
_CURR_POST = r"(?:\s*(?:inr|rs\.?|rupp?e+s?))?"

PROFIT_BETWEEN_PATTERN = re.compile(
    rf"(?:profit\s+(?:is\s+|of\s+)?)?\bbetween\s+{_CURR_PRE}{_NUM_PAT}\s*(?:and|to|-)\s*{_CURR_PRE}{_NUM_PAT}{_CURR_POST}"
    r"(?!\s*(?:st|nd|rd|th)?\s*(?:of\s+)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|days?|months?|quarters?))",
    re.IGNORECASE,
)
PROFIT_GTE_PREFIX_PATTERN = re.compile(
    rf"(?:>=|\bat\s*least\b|\bmin(?:imum)?(?:\s+of)?\b|\bnot\s+less\s+than\b)\s*(?:of\s+)?{_CURR_PRE}{_NUM_PAT}{_CURR_POST}",
    re.IGNORECASE,
)
PROFIT_GTE_SUFFIX_PATTERN = re.compile(
    rf"{_CURR_PRE}{_NUM_PAT}{_CURR_POST}\s+or\s+(?:more|above|higher|greater)\b",
    re.IGNORECASE,
)
PROFIT_LTE_PREFIX_PATTERN = re.compile(
    rf"(?:<=|\bat\s*most\b|\bmax(?:imum)?(?:\s+of)?\b|\bnot\s+more\s+than\b|\bup\s*to\b)\s*(?:of\s+)?{_CURR_PRE}{_NUM_PAT}{_CURR_POST}",
    re.IGNORECASE,
)
PROFIT_LTE_SUFFIX_PATTERN = re.compile(
    rf"{_CURR_PRE}{_NUM_PAT}{_CURR_POST}\s+or\s+(?:less|below|lower|fewer)\b",
    re.IGNORECASE,
)
PROFIT_GT_PATTERN = re.compile(
    rf"(?:>|\bmore\s+(?:than|that)\b|\bgreater\s+(?:than|then)\b|\bhigher\s+(?:than|then)\b|\blarger\s+(?:than|then)\b|\bbigger\s+(?:than|then)\b|\babove\b|\bover\b|\bexceed(?:ing|s)?\b)\s*(?:of\s+)?{_CURR_PRE}{_NUM_PAT}{_CURR_POST}",
    re.IGNORECASE,
)
PROFIT_LT_PATTERN = re.compile(
    rf"(?:<|\bless\s+(?:than|then)\b|\bfewer\s+(?:than|then)\b|\blower\s+(?:than|then)\b|\bsmaller\s+(?:than|then)\b|\bbelow\b|\bunder\b)\s*(?:of\s+)?{_CURR_PRE}{_NUM_PAT}{_CURR_POST}",
    re.IGNORECASE,
)
PROFIT_EQ_PATTERN = re.compile(
    rf"(?:==|=|\bequals?(?:\s+to)?\b|\bexact(?:ly)?\b)\s*{_CURR_PRE}{_NUM_PAT}{_CURR_POST}",
    re.IGNORECASE,
)

COUNT_QUERY_PATTERN = re.compile(
    r"\b(?:how\s+many|count(?:\s+of)?|number\s+of|total\s+(?:number\s+of\s+)?(?:days?|records?|entries|months?|weekdays?|quarters?|categories|dates?|rows?))\b",
    re.IGNORECASE,
)

GROUP_TARGET_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("month", re.compile(r"\b(?:how\s+many|which|list|show|display|find|all|total|count(?:\s+of)?|number\s+of)\s+(?:the\s+|top\s+|best\s+|worst\s+|qualifying\s+|total\s+|average\s+|avg\s+|different\s+|distinct\s+)?months?\b|\bmonthly\s+(?:total\s+|average\s+)?profits?\b", re.IGNORECASE)),
    ("weekday", re.compile(r"\b(?:how\s+many|which|list|show|display|find|all|total|count(?:\s+of)?|number\s+of)\s+(?:the\s+|top\s+|best\s+|worst\s+|qualifying\s+|total\s+|average\s+|avg\s+|different\s+|distinct\s+)?weekdays?\b|\bdays?\s+of\s+(?:the\s+)?week\b", re.IGNORECASE)),
    ("quarter", re.compile(r"\b(?:how\s+many|which|list|show|display|find|all|total|count(?:\s+of)?|number\s+of)\s+(?:the\s+|top\s+|best\s+|worst\s+|qualifying\s+|total\s+|average\s+|avg\s+|different\s+|distinct\s+)?quarters?\b", re.IGNORECASE)),
    ("category", re.compile(r"\b(?:how\s+many|which|list|show|display|find|all|total|count(?:\s+of)?|number\s+of)\s+(?:the\s+|top\s+|best\s+|worst\s+|qualifying\s+|total\s+|average\s+|avg\s+|different\s+|distinct\s+)?categor(?:y|ies)\b", re.IGNORECASE)),
)

PARSER_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a precision NLP query parser for a financial profit Excel dataset.\n"
            "Dataset metadata:\n"
            "- Date range: {min_date} to {max_date} (default year: {year})\n"
            "- Month mapping: 1=January, 2=February, 3=March, 4=April, 5=May, 6=June, "
            "7=July, 8=August, 9=September, 10=October, 11=November, 12=December\n"
            "- Valid Category values: {categories}\n"
            "- Valid Currency values: {currencies}\n\n"
            "Strict parsing rules:\n"
            "1. Use the dataset year ({year}) whenever a year is omitted.\n"
            "2. Convert ordinal/numeric months ('1st month' -> ['January'], '1st and 2nd month' -> ['January', 'February']).\n"
            "3. When 2+ months are requested without 'compare' (e.g. 'profit of 1st and 2nd month'), set intent='grouped_analytics', operation='group_sum', group_by='month', and months=['January', 'February'].\n"
            "4. When comparing 2+ months (e.g. 'Compare January and February'), set intent='comparison', operation='compare', and populate compare_periods.\n"
            "5. Resolve relative ranges ('first 7 days', 'last 10 days', 'Q2', 'first half') against {min_date}..{max_date}, NOT today's calendar date.\n"
            "6. For record-level threshold conditions (e.g. 'how many days have profit > 50', 'total days profit more than 50 rupees'), set `profit_filter` (operator: gt/gte/lt/lte/eq/between, value: number) and `operation='count'` (or `'list'`/`'sum'`/`'average'`).\n"
            "7. For group-level threshold conditions (e.g. 'how many months have total profit more than 1000', 'which months have average profit above 55'), set `group_by` ('month'/'weekday'/'quarter'/'category'), `group_filter`, `group_metric` ('total'/'average'/'min'/'max'/'count'), intent='grouped_analytics', and `operation='count'` (for how many/count) or `'group_sum'` (for which/list).\n"
            "8. NEVER inherit `last_applied_filters` for standalone questions! Only reuse previous filters when the user explicitly writes a follow-up reference ('what about...', 'same period', 'compare both', 'and on Thursdays', 'show those records').\n"
            "9. NEVER put words like 'profit', 'revenue', 'records', or 'total' into `categories`. Only set `categories` to exact values from {categories} when explicitly requested, otherwise leave `categories=null`.\n"
            "10. Only set `currencies` to values from {currencies} when explicitly requested, otherwise leave `currencies=null`.\n"
            "11. Tolerate minor user typos (e.g. 'profilt', 'moth', 'more that 50 ruppess').\n"
            "12. If the user asks about a year/date outside {min_date}..{max_date} or an ambiguous referent with no prior context, set needs_clarification=true.\n\n"
            "Previous conversation context:\n"
            "- last_applied_filters: {last_applied_filters}\n"
            "- last_operation: {last_operation}\n"
            "- recent_periods: {recent_periods}",
        ),
        ("human", "{query}"),
    ]
)


class QueryParser:
    """Converts natural-language questions into validated ParsedQuery parameters."""

    def __init__(self, settings: Settings, dataset_store: DatasetStore) -> None:
        self._settings = settings
        self._dataset_store = dataset_store

    def _dataset_context(self) -> Dict[str, Any]:
        records = self._dataset_store.get_records()
        bounds = self._dataset_store.get_date_bounds()
        categories = sorted({r.category for r in records}) if records else [self._settings.expected_category]
        currencies = sorted({r.currency for r in records}) if records else [self._settings.expected_currency]
        return {
            "year": bounds["year"] if bounds else self._settings.expected_dataset_year,
            "min_date": bounds["min_date"] if bounds else f"{self._settings.expected_dataset_year}-01-01",
            "max_date": bounds["max_date"] if bounds else f"{self._settings.expected_dataset_year}-12-31",
            "categories": categories,
            "currencies": currencies,
        }

    def _extract_explicit_dates(self, query: str, default_year: int) -> Tuple[List[str], Optional[str]]:
        """Extract explicit ISO or natural dates; returns (dates_list, error_message)."""
        found: List[Tuple[int, str]] = []

        for m in ISO_DATE_PATTERN.finditer(query):
            raw = m.group(1)
            try:
                parsed = parse_iso_date(raw)
                found.append((m.start(), parsed.isoformat()))
            except ValueError:
                return [], f"The date '{raw}' is not a valid calendar date."

        for m in DAY_MONTH_PATTERN.finditer(query):
            day_num = int(m.group(1))
            month_name = normalize_month_name(m.group(2))
            year_num = int(m.group(3)) if m.group(3) else default_year
            if not month_name:
                continue
            month_num = MONTH_NAME_TO_NUMBER[month_name.lower()]
            try:
                parsed = date(year_num, month_num, day_num)
                found.append((m.start(), parsed.isoformat()))
            except ValueError:
                return [], f"'{m.group(0)}' is not a valid calendar date."

        for m in MONTH_DAY_PATTERN.finditer(query):
            month_name = normalize_month_name(m.group(1))
            day_num = int(m.group(2))
            year_num = int(m.group(3)) if m.group(3) else default_year
            if not month_name:
                continue
            month_num = MONTH_NAME_TO_NUMBER[month_name.lower()]
            try:
                parsed = date(year_num, month_num, day_num)
                found.append((m.start(), parsed.isoformat()))
            except ValueError:
                return [], f"'{m.group(0)}' is not a valid calendar date."

        found.sort(key=lambda item: item[0])
        ordered: List[str] = []
        for _, iso in found:
            if iso not in ordered:
                ordered.append(iso)
        return ordered, None

    @staticmethod
    def _extract_months(query: str) -> List[str]:
        # Avoid false match on "may" used as modal verb ("may i", "may be")
        cleaned = re.sub(r"\bmay\s+(?:i|we|you|be|have|not|also)\b", " ", query, flags=re.IGNORECASE)
        matches: List[Tuple[int, str]] = []

        # 1. Exact month names and abbreviations
        for token in MONTH_NAME_TO_NUMBER:
            pattern = re.compile(rf"\b{re.escape(token)}\b", re.IGNORECASE)
            for m in pattern.finditer(cleaned):
                canon = normalize_month_name(token)
                if canon:
                    matches.append((m.start(), canon))

        # 2. Ordinal / numeric month phrases ("1st month", "1st and 2nd month", "month 3")
        for regex in (ORDINAL_MONTH_PHRASE_PATTERN, MONTH_NUMBER_PHRASE_PATTERN):
            for m in regex.finditer(cleaned):
                span_text = m.group(1).lower()
                # Check for explicit range like "1st to 3rd month"
                range_match = re.match(
                    rf"^\s*({ORDINAL_TOKEN_PATTERN})\s*(?:to|-)\s*(?:the\s+)?({ORDINAL_TOKEN_PATTERN})\s*$",
                    span_text,
                )
                if range_match:
                    n1 = ORDINAL_TO_MONTH_NUM[range_match.group(1)]
                    n2 = ORDINAL_TO_MONTH_NUM[range_match.group(2)]
                    step = 1 if n2 >= n1 else -1
                    for idx, num in enumerate(range(n1, n2 + step, step)):
                        matches.append((m.start() + idx, MONTH_NAMES[num - 1]))
                else:
                    for sub in re.finditer(rf"\b({ORDINAL_TOKEN_PATTERN})\b", span_text):
                        num = ORDINAL_TO_MONTH_NUM[sub.group(1)]
                        matches.append((m.start() + sub.start(), MONTH_NAMES[num - 1]))

        # 3. Typo-tolerant fuzzy match on longer month names (e.g. "janury", "februry", "decembr")
        # Skip short 3-4 letter month names ("May", "June", "July") to prevent false hits on words like "many".
        if not matches:
            month_lower_map = {name.lower(): name for name in MONTH_NAMES if len(name) >= 5}
            for tok_match in re.finditer(r"\b[a-z]{5,}\b", cleaned.lower()):
                word = tok_match.group(0)
                if word in FUZZY_STOPWORDS or word in MONTH_NAME_TO_NUMBER:
                    continue
                close = difflib.get_close_matches(word, list(month_lower_map.keys()), n=1, cutoff=0.80)
                if close:
                    matches.append((tok_match.start(), month_lower_map[close[0]]))

        matches.sort(key=lambda x: x[0])
        seen: List[str] = []
        for _, name in matches:
            if name not in seen:
                seen.append(name)
        return seen

    @staticmethod
    def _extract_weekdays(query: str) -> List[str]:
        found: List[str] = []
        weekday_lower_map = {name.lower(): name for name in WEEKDAY_NAMES}
        for tok_match in re.finditer(r"\b[A-Za-z]+\b", query):
            tok = tok_match.group(0)
            canon = normalize_weekday_name(tok)
            if not canon and len(tok) >= 5 and tok.lower() not in FUZZY_STOPWORDS:
                base = tok.lower().rstrip("s")
                close = difflib.get_close_matches(base, list(weekday_lower_map.keys()), n=1, cutoff=0.80)
                if close:
                    canon = weekday_lower_map[close[0]]
            if canon and canon not in found:
                found.append(canon)
        return found

    def _parse_follow_up(
        self,
        query: str,
        last_context: Dict[str, Any],
        ctx: Dict[str, Any],
    ) -> Optional[ParsedQuery]:
        q_lower = query.strip().lower()
        last_parsed = last_context.get("last_parsed_query") or {}
        last_filters = last_context.get("last_applied_filters") or {}
        recent_periods: List[Dict[str, Any]] = list(last_context.get("recent_periods") or [])

        # "Show the records responsible for this calculation"
        if any(
            phrase in q_lower
            for phrase in (
                "records responsible",
                "responsible records",
                "show those records",
                "show the records",
                "source records",
                "which records were used",
                "show citations",
            )
        ):
            if not last_context or (not last_filters and not last_context.get("last_record_ids")):
                return ParsedQuery(
                    intent="clarification_needed",
                    operation="list",
                    needs_clarification=True,
                    clarification_question=(
                        "There is no previous calculation in this session yet. "
                        "Ask a profit question first, or specify which dates or months to show."
                    ),
                    follow_up_mode="show_previous_sources",
                    parser_source="deterministic",
                )
            return ParsedQuery(
                intent="retrieval",
                operation="list",
                start_date=last_filters.get("start_date"),
                end_date=last_filters.get("end_date"),
                months=last_filters.get("months"),
                weekdays=last_filters.get("weekdays"),
                categories=last_filters.get("categories"),
                currencies=last_filters.get("currencies"),
                record_ids=last_context.get("last_record_ids") or last_filters.get("record_ids"),
                follow_up_mode="show_previous_sources",
                confidence=1.0,
                parser_source="deterministic",
            )

        # "Compare both" / "Compare them"
        if re.search(r"\bcompare\s+(?:both|them|the\s+two|those)\b", q_lower):
            if len(recent_periods) < 2:
                return ParsedQuery(
                    intent="clarification_needed",
                    operation="compare",
                    needs_clarification=True,
                    clarification_question=(
                        "I need two previous periods to compare. Please specify the two months or date ranges "
                        "(for example: 'Compare January and February')."
                    ),
                    follow_up_mode="compare_with_previous",
                    parser_source="deterministic",
                )
            p1, p2 = recent_periods[-2], recent_periods[-1]
            return ParsedQuery(
                intent="comparison",
                operation="compare",
                compare_periods=[ComparisonPeriod(**p1), ComparisonPeriod(**p2)],
                follow_up_mode="compare_with_previous",
                confidence=1.0,
                parser_source="deterministic",
            )

        # "What about February?" / "How about 2nd month?" / "And on Thursdays?"
        if re.match(r"^(?:what|how)\s+about\b|^and\s+(?:in\s+|on\s+)?", q_lower):
            months = self._extract_months(query)
            weekdays = self._extract_weekdays(query)
            if months and last_parsed:
                start_d, end_d = resolve_month_range(months[0], ctx["year"])
                return ParsedQuery(
                    intent=last_parsed.get("intent", "calculation"),
                    operation=last_parsed.get("operation", "sum"),
                    start_date=start_d if len(months) == 1 else None,
                    end_date=end_d if len(months) == 1 else None,
                    months=months,
                    weekdays=last_filters.get("weekdays"),
                    categories=last_filters.get("categories"),
                    currencies=last_filters.get("currencies"),
                    follow_up_mode="replace_month",
                    confidence=0.95,
                    parser_source="deterministic",
                )
            if weekdays and last_parsed:
                return ParsedQuery(
                    intent=last_parsed.get("intent", "calculation"),
                    operation=last_parsed.get("operation", "sum"),
                    start_date=last_filters.get("start_date"),
                    end_date=last_filters.get("end_date"),
                    months=last_filters.get("months"),
                    weekdays=weekdays,
                    categories=last_filters.get("categories"),
                    currencies=last_filters.get("currencies"),
                    follow_up_mode="reuse_filters",
                    confidence=0.95,
                    parser_source="deterministic",
                )

        if any(p in q_lower for p in ("same period", "that month", "that weekday")):
            months = self._extract_months(query) or last_filters.get("months")
            weekdays = self._extract_weekdays(query) or last_filters.get("weekdays")
            if last_parsed:
                op = self._detect_operation(q_lower, fallback=last_parsed.get("operation", "sum"))
                return ParsedQuery(
                    intent="retrieval" if op == "list" else "calculation",
                    operation=op,  # type: ignore[arg-type]
                    start_date=last_filters.get("start_date"),
                    end_date=last_filters.get("end_date"),
                    months=months,
                    weekdays=weekdays,
                    categories=last_filters.get("categories"),
                    currencies=last_filters.get("currencies"),
                    follow_up_mode="reuse_filters",
                    confidence=0.9,
                    parser_source="deterministic",
                )

        if q_lower in ("explain", "explain why", "explain this", "explain that", "explain the calculation"):
            if last_parsed:
                return ParsedQuery(
                    intent="explanation",
                    operation=last_parsed.get("operation", "sum"),
                    start_date=last_filters.get("start_date"),
                    end_date=last_filters.get("end_date"),
                    months=last_filters.get("months"),
                    weekdays=last_filters.get("weekdays"),
                    categories=last_filters.get("categories"),
                    currencies=last_filters.get("currencies"),
                    group_by=last_filters.get("group_by"),
                    compare_periods=(
                        [ComparisonPeriod(**p) for p in last_filters["compare_periods"]]
                        if last_filters.get("compare_periods")
                        else None
                    ),
                    follow_up_mode="explain_previous",
                    confidence=0.95,
                    parser_source="deterministic",
                )

        return None

    @staticmethod
    def _parse_number(raw: str) -> Union[int, float]:
        val = float(raw.replace(",", ""))
        return int(val) if val.is_integer() else val

    @classmethod
    def _extract_profit_condition(cls, query: str) -> Optional[ProfitCondition]:
        """Extract numeric profit threshold condition such as '> 50', 'more that 1000', or 'between 40 and 60'."""
        # Strip explicit ISO dates and PROFIT-XXX tokens so numbers inside them aren't matched
        cleaned = ISO_DATE_PATTERN.sub(" ", query)
        cleaned = RECORD_ID_PATTERN.sub(" ", cleaned)

        between_m = PROFIT_BETWEEN_PATTERN.search(cleaned)
        if between_m:
            v1 = cls._parse_number(between_m.group(1))
            v2 = cls._parse_number(between_m.group(2))
            low, high = (v1, v2) if v1 <= v2 else (v2, v1)
            return ProfitCondition(operator="between", value=low, upper_value=high)

        for regex in (PROFIT_GTE_PREFIX_PATTERN, PROFIT_GTE_SUFFIX_PATTERN):
            m = regex.search(cleaned)
            if m:
                return ProfitCondition(operator="gte", value=cls._parse_number(m.group(1)))

        for regex in (PROFIT_LTE_PREFIX_PATTERN, PROFIT_LTE_SUFFIX_PATTERN):
            m = regex.search(cleaned)
            if m:
                return ProfitCondition(operator="lte", value=cls._parse_number(m.group(1)))

        m_gt = PROFIT_GT_PATTERN.search(cleaned)
        if m_gt:
            return ProfitCondition(operator="gt", value=cls._parse_number(m_gt.group(1)))

        m_lt = PROFIT_LT_PATTERN.search(cleaned)
        if m_lt:
            return ProfitCondition(operator="lt", value=cls._parse_number(m_lt.group(1)))

        m_eq = PROFIT_EQ_PATTERN.search(cleaned)
        if m_eq:
            return ProfitCondition(operator="eq", value=cls._parse_number(m_eq.group(1)))

        if re.search(r"\b(?:zero|no|0)\s+profit\b|\bprofit\s+(?:is|of)\s+(?:inr|rs\.?|₹)?\s*0\b", cleaned, re.IGNORECASE):
            return ProfitCondition(operator="eq", value=0)

        return None

    @staticmethod
    def _detect_group_condition_target(query: str) -> Optional[str]:
        """Identify whether a threshold question targets grouped months/weekdays/quarters/categories."""
        for target, regex in GROUP_TARGET_PATTERNS:
            if regex.search(query):
                return target
        return None

    @staticmethod
    def _detect_operation(q_lower: str, fallback: str = "sum") -> str:
        if any(w in q_lower for w in ("compare", "versus", " vs ")):
            return "compare"
        if any(w in q_lower for w in ("growth", "trend", "month-over-month", "mom")):
            return "growth"
        if COUNT_QUERY_PATTERN.search(q_lower):
            return "count"
        if any(w in q_lower for w in ("average", "avg", "mean")):
            return "average"
        if any(w in q_lower for w in ("lowest", "minimum", "min ", "worst", "smallest")):
            return "min"
        if any(w in q_lower for w in ("highest", "maximum", "max ", "best", "top", "peak")):
            return "max"
        if re.match(r"^(?:show|list|display|find|get|fetch|give me)\b", q_lower) and "total" not in q_lower and "sum" not in q_lower:
            return "list"
        if any(w in q_lower for w in ("total", "sum", "overall", "combined", "how much")):
            return "sum"
        return fallback

    def _deterministic_parse(
        self,
        query: str,
        last_context: Dict[str, Any],
    ) -> ParsedQuery:
        ctx = self._dataset_context()
        year = ctx["year"]
        min_date = ctx["min_date"]
        max_date = ctx["max_date"]

        follow_up = self._parse_follow_up(query, last_context, ctx)
        if follow_up is not None:
            return follow_up

        q_lower = query.strip().lower()

        # Check explicit out-of-range year mention (e.g., 2024 or 2026)
        explicit_years = [int(y) for y in YEAR_PATTERN.findall(query)]
        out_of_range_years = [y for y in explicit_years if y != year]
        if out_of_range_years:
            return ParsedQuery(
                intent="clarification_needed",
                operation="sum",
                needs_clarification=True,
                clarification_question=(
                    f"The loaded Excel dataset covers {min_date} to {max_date} (year {year}). "
                    f"No records exist for year {out_of_range_years[0]}."
                ),
                confidence=1.0,
                parser_source="deterministic",
            )

        explicit_dates, date_err = self._extract_explicit_dates(query, year)
        if date_err:
            return ParsedQuery(
                intent="clarification_needed",
                operation="sum",
                needs_clarification=True,
                clarification_question=date_err,
                confidence=1.0,
                parser_source="deterministic",
            )

        months = self._extract_months(query)
        weekdays = self._extract_weekdays(query)
        record_ids = [rid.upper() for rid in RECORD_ID_PATTERN.findall(query)]
        categories = [c for c in ctx["categories"] if re.search(rf"\b{re.escape(c.lower())}\b", q_lower)]
        currencies = [c for c in ctx["currencies"] if re.search(rf"\b{re.escape(c.lower())}\b", q_lower)]
        profit_condition = self._extract_profit_condition(query)
        group_cond_target = self._detect_group_condition_target(query) if profit_condition else None

        # Group-level threshold queries:
        # e.g., "how many months are there which has the total profit of more than 1000"
        #       "which months have average profit above 55?"
        if profit_condition and group_cond_target:
            op_detected = self._detect_operation(q_lower, fallback="group_sum")
            if op_detected != "count":
                op_detected = "sum" if ("total profit of months" in q_lower or "sum of profit" in q_lower) else "group_sum"
            metric: str = "average" if any(w in q_lower for w in ("average", "avg", "mean")) else "total"
            return ParsedQuery(
                intent="grouped_analytics",
                operation=op_detected,  # type: ignore[arg-type]
                months=months or None,
                weekdays=weekdays or None,
                categories=categories or None,
                currencies=currencies or None,
                group_by=group_cond_target,  # type: ignore[arg-type]
                group_filter=profit_condition,
                group_metric=metric,  # type: ignore[arg-type]
                confidence=0.96,
                parser_source="deterministic",
            )

        # Check ambiguous comparison without targets
        if "compare" in q_lower and not months and not explicit_dates and not any(
            w in q_lower for w in ("quarter", "q1", "q2", "q3", "q4", "weekday", "day", "category", "categories", "month")
        ):
            return ParsedQuery(
                intent="clarification_needed",
                operation="compare",
                needs_clarification=True,
                clarification_question=(
                    "Please clarify what you would like to compare (e.g., 'Compare January and February', "
                    "'Compare Q1 and Q2', or 'Compare weekday performance')."
                ),
                confidence=0.95,
                parser_source="deterministic",
            )

        # Quarter comparisons (e.g. "Compare the first and second quarters")
        quarter_matches: List[int] = []
        if re.search(r"\b(?:first\s+quarter|1st\s+quarter|q1)\b", q_lower) or ("first" in q_lower and "quarter" in q_lower):
            quarter_matches.append(1)
        if re.search(r"\b(?:second\s+quarter|2nd\s+quarter|q2)\b", q_lower) or ("second" in q_lower and "quarter" in q_lower):
            quarter_matches.append(2)
        if re.search(r"\b(?:third\s+quarter|3rd\s+quarter|q3)\b", q_lower) or ("third" in q_lower and "quarter" in q_lower):
            quarter_matches.append(3)
        if re.search(r"\b(?:fourth\s+quarter|4th\s+quarter|q4)\b", q_lower) or ("fourth" in q_lower and "quarter" in q_lower):
            quarter_matches.append(4)

        if ("compare" in q_lower or "vs" in q_lower) and len(quarter_matches) >= 2:
            periods = []
            for qnum in quarter_matches:
                s, e = resolve_quarter_range(qnum, year)
                periods.append(
                    ComparisonPeriod(
                        label=f"Q{qnum} {year}",
                        start_date=s,
                        end_date=e,
                        categories=categories or None,
                        currencies=currencies or None,
                    )
                )
            return ParsedQuery(
                intent="comparison",
                operation="compare",
                compare_periods=periods,
                categories=categories or None,
                currencies=currencies or None,
                confidence=0.98,
                parser_source="deterministic",
            )

        # Month comparison ("Compare January and February" / "Compare 1st and 2nd month")
        if ("compare" in q_lower or "versus" in q_lower or " vs " in q_lower) and len(months) >= 2:
            periods = []
            for m_name in months:
                s, e = resolve_month_range(m_name, year)
                periods.append(
                    ComparisonPeriod(
                        label=m_name,
                        start_date=s,
                        end_date=e,
                        months=[m_name],
                        weekdays=weekdays or None,
                        categories=categories or None,
                        currencies=currencies or None,
                    )
                )
            return ParsedQuery(
                intent="comparison",
                operation="compare",
                compare_periods=periods,
                weekdays=weekdays or None,
                categories=categories or None,
                currencies=currencies or None,
                confidence=0.98,
                parser_source="deterministic",
            )

        # Multi-month aggregation without explicit date range ("profit of the 1st and 2nd month")
        if len(months) >= 2 and not explicit_dates:
            op = self._detect_operation(q_lower, fallback="sum")
            if op in ("sum", "group_sum"):
                return ParsedQuery(
                    intent="grouped_analytics",
                    operation="group_sum",
                    months=months,
                    weekdays=weekdays or None,
                    categories=categories or None,
                    currencies=currencies or None,
                    profit_filter=profit_condition,
                    group_by="month",
                    confidence=0.96,
                    parser_source="deterministic",
                )

        # Monthly growth / explanation of trend
        if any(w in q_lower for w in ("growth", "trend")) or (
            "explain" in q_lower and "month" in q_lower
        ):
            return ParsedQuery(
                intent="explanation" if "explain" in q_lower else "grouped_analytics",
                operation="growth",
                months=months or None,
                group_by="month",
                categories=categories or None,
                currencies=currencies or None,
                confidence=0.95,
                parser_source="deterministic",
            )

        # Grouped analytics: Which month / which weekday / by category / compare weekdays
        # Only trigger when there isn't a record-level day/record profit threshold filter
        day_level_threshold = bool(
            profit_condition
            and not group_cond_target
            and re.search(r"\b(?:days?|records?|entries|dates?|rows?)\b", q_lower)
        )
        if (
            not day_level_threshold
            and re.search(
                r"\bwhich\s+month\b|\bbest[- ]performing\s+month\b|\bworst[- ]performing\s+month\b|\bby\s+month\b|\bmonthly\s+(?:profit\s+)?(?:breakdown|profits?|summary|overview|report)\b",
                q_lower,
            )
            and not months
        ):
            op = self._detect_operation(q_lower, fallback="group_sum")
            sort_order = "asc" if op == "min" else ("desc" if op == "max" else None)
            limit = 1 if op in ("min", "max") and "which" in q_lower else None
            return ParsedQuery(
                intent="grouped_analytics",
                operation="group_sum",
                group_by="month",
                sort_order=sort_order,
                limit=limit,
                categories=categories or None,
                currencies=currencies or None,
                confidence=0.95,
                parser_source="deterministic",
            )

        if (
            not day_level_threshold
            and re.search(r"\bwhich\s+(?:weekday|day)\b|\bbest[- ]performing\s+(?:weekday|day)\b|\bcompare\s+weekday|\bby\s+(?:weekday|day)\b|\bweekday\s+performance\b", q_lower)
            and not weekdays
        ):
            op = self._detect_operation(q_lower, fallback="max")
            sort_order = "asc" if op == "min" else ("desc" if op == "max" else None)
            limit = 1 if op in ("min", "max") and ("which" in q_lower or "best" in q_lower or "lowest" in q_lower) else None
            return ParsedQuery(
                intent="grouped_analytics",
                operation="group_sum",
                group_by="weekday",
                sort_order=sort_order,
                limit=limit,
                months=months or None,
                categories=categories or None,
                currencies=currencies or None,
                confidence=0.95,
                parser_source="deterministic",
            )

        if re.search(r"\bby\s+category\b|\bcompare\s+(?:different\s+)?categories\b|\bcategory[- ]wise\b", q_lower):
            return ParsedQuery(
                intent="grouped_analytics",
                operation="group_sum",
                group_by="category",
                sort_order="desc",
                months=months or None,
                currencies=currencies or None,
                confidence=0.95,
                parser_source="deterministic",
            )

        # Determine date bounds
        start_date: Optional[str] = None
        end_date: Optional[str] = None
        relative_range: Optional[str] = None

        first_n_match = FIRST_N_DAYS_PATTERN.search(query)
        last_n_match = LAST_N_DAYS_PATTERN.search(query)

        if len(explicit_dates) >= 2:
            start_date, end_date = sorted(explicit_dates[:2])
        elif len(explicit_dates) == 1 and ("between" in q_lower or ("from" in q_lower and "to" in q_lower)):
            start_date = explicit_dates[0]
            end_date = explicit_dates[0]
        elif len(explicit_dates) == 1 and not months:
            start_date = explicit_dates[0]
            end_date = explicit_dates[0]
        elif first_n_match:
            n_days = int(first_n_match.group(1))
            if months:
                m_start, m_end = resolve_month_range(months[0], year)
                start_date, end_date = resolve_first_n_days(n_days, m_start, m_end)
            else:
                start_date, end_date = resolve_first_n_days(n_days, min_date, max_date)
            relative_range = f"first_{n_days}_days"
        elif last_n_match:
            n_days = int(last_n_match.group(1))
            if months:
                m_start, m_end = resolve_month_range(months[0], year)
                start_date, end_date = resolve_last_n_days(n_days, m_start, m_end)
            else:
                start_date, end_date = resolve_last_n_days(n_days, min_date, max_date)
            relative_range = f"last_{n_days}_days"
        elif len(quarter_matches) == 1:
            start_date, end_date = resolve_quarter_range(quarter_matches[0], year)
            relative_range = f"q{quarter_matches[0]}"
        elif re.search(r"\bfirst\s+half\b|\bh1\b", q_lower):
            start_date, end_date = resolve_half_range(1, year)
            relative_range = "h1"
        elif re.search(r"\bsecond\s+half\b|\bh2\b", q_lower):
            start_date, end_date = resolve_half_range(2, year)
            relative_range = "h2"
        elif any(w in q_lower for w in ("full year", "entire year", "whole year", "all year")):
            start_date, end_date = min_date, max_date
            relative_range = "full_year"
        elif len(months) == 1 and not explicit_dates:
            start_date, end_date = resolve_month_range(months[0], year)

        op_fallback = (
            "list"
            if (
                profit_condition
                and re.search(r"^(?:which|what|days?|records?|dates?|entries)\b", q_lower)
            )
            else "sum"
        )
        op = self._detect_operation(q_lower, fallback=op_fallback)
        if op == "list" or (record_ids and op == "sum" and "profit" not in q_lower and "total" not in q_lower):
            intent = "retrieval"
            op = "list"
        else:
            intent = "calculation"

        recognized_signal = bool(
            start_date or end_date or months or weekdays or record_ids or categories or currencies or profit_condition
            or any(w in q_lower for w in ("daily", "single-day", "overall", "full year", "all records", "total profit", "average profit"))
        )
        confidence = 0.94 if (profit_condition or recognized_signal) else 0.45

        return ParsedQuery(
            intent=intent,
            operation=op,  # type: ignore[arg-type]
            start_date=start_date,
            end_date=end_date,
            months=months or None,
            weekdays=weekdays or None,
            categories=categories or None,
            currencies=currencies or None,
            record_ids=record_ids or None,
            profit_filter=profit_condition,
            relative_range=relative_range,
            confidence=confidence,
            parser_source="deterministic",
        )

    @staticmethod
    def _post_validate_parsed_query(parsed: ParsedQuery, ctx: Dict[str, Any]) -> ParsedQuery:
        """Normalize and sanitize LLM-extracted fields against known dataset schema."""
        valid_categories = {c.lower(): c for c in ctx["categories"]}
        valid_currencies = {c.upper(): c for c in ctx["currencies"]}

        if parsed.categories:
            cleaned_cats = [
                valid_categories[c.strip().lower()]
                for c in parsed.categories
                if c and c.strip().lower() in valid_categories
            ]
            parsed.categories = cleaned_cats or None

        if parsed.currencies:
            cleaned_curs = [
                valid_currencies[c.strip().upper()]
                for c in parsed.currencies
                if c and c.strip().upper() in valid_currencies
            ]
            parsed.currencies = cleaned_curs or None

        if parsed.month_numbers and not parsed.months:
            parsed.months = [
                MONTH_NAMES[m - 1]
                for m in parsed.month_numbers
                if isinstance(m, int) and 1 <= m <= 12
            ] or None

        if parsed.months:
            norm_months: List[str] = []
            for m in parsed.months:
                canon = normalize_month_name(m)
                if canon and canon not in norm_months:
                    norm_months.append(canon)
            parsed.months = norm_months or None

        if parsed.weekdays:
            norm_days: List[str] = []
            for d in parsed.weekdays:
                canon = normalize_weekday_name(d)
                if canon and canon not in norm_days:
                    norm_days.append(canon)
            parsed.weekdays = norm_days or None

        if parsed.group_filter and not parsed.group_by:
            parsed.group_by = "month"

        if parsed.months and len(parsed.months) == 1 and not parsed.start_date and not parsed.end_date:
            s, e = resolve_month_range(parsed.months[0], ctx["year"])
            parsed.start_date = s
            parsed.end_date = e

        if parsed.months and len(parsed.months) >= 2 and parsed.operation == "sum" and not parsed.compare_periods:
            parsed.intent = "grouped_analytics"
            parsed.operation = "group_sum"
            parsed.group_by = "month"

        return parsed

    def _groq_parse(
        self,
        query: str,
        last_context: Dict[str, Any],
        token_tracker: Optional[TokenTracker] = None,
    ) -> Optional[ParsedQuery]:
        ctx = self._dataset_context()
        llm = ChatGroq(
            api_key=self._settings.groq_api_key,
            model=self._settings.groq_parser_model,
            temperature=0.0,
            timeout=self._settings.groq_timeout_seconds,
        )
        structured_llm = llm.with_structured_output(ParsedQuery, include_raw=True)
        messages = PARSER_PROMPT.format_messages(
            query=query,
            min_date=ctx["min_date"],
            max_date=ctx["max_date"],
            year=ctx["year"],
            categories=ctx["categories"],
            currencies=ctx["currencies"],
            last_applied_filters=json.dumps(last_context.get("last_applied_filters") or {}),
            last_operation=last_context.get("last_operation"),
            recent_periods=json.dumps(last_context.get("recent_periods") or []),
        )
        response_bundle = structured_llm.invoke(messages)
        raw_msg = response_bundle.get("raw") if isinstance(response_bundle, dict) else None
        parsed_obj = response_bundle.get("parsed") if isinstance(response_bundle, dict) else response_bundle
        if token_tracker is not None and raw_msg is not None:
            token_tracker.record_parser_usage(extract_groq_usage(raw_msg))

        if isinstance(parsed_obj, ParsedQuery):
            parsed_obj.parser_source = "groq"
            return self._post_validate_parsed_query(parsed_obj, ctx)
        return None

    def parse(
        self,
        query: str,
        *,
        last_context: Optional[Dict[str, Any]] = None,
        token_tracker: Optional[TokenTracker] = None,
    ) -> ParsedQuery:
        """Parse natural language query into a validated ParsedQuery."""
        context = last_context or {}
        det_parsed = self._deterministic_parse(query, context)

        mode = self._settings.query_parser_mode.strip().lower()
        has_groq = bool(
            self._settings.groq_api_key.strip()
            and "your_groq_" not in self._settings.groq_api_key.lower()
        )

        should_call_groq = False
        if has_groq:
            if mode == "groq" and det_parsed.follow_up_mode == "none" and not det_parsed.needs_clarification:
                should_call_groq = True
            elif mode == "hybrid" and det_parsed.confidence < 0.85 and not det_parsed.needs_clarification:
                should_call_groq = True

        if should_call_groq:
            try:
                groq_parsed = self._groq_parse(query, context, token_tracker=token_tracker)
                if groq_parsed is not None:
                    return groq_parsed
            except Exception as exc:
                logger.warning(
                    "Groq structured parser failed; falling back to deterministic parser",
                    extra={"extra_data": {"error": str(exc)}},
                )

        return det_parsed
