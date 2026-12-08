"""Tests for NLP query parsing, LangGraph orchestration, Groq token tracking, and follow-up memory."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.container import AppContainer
from app.models.schemas import ParsedQuery


def test_query_parser_and_langgraph_calculations(populated_container: AppContainer) -> None:
    wf = populated_container.workflow

    res1 = wf.run(query="What was the total profit during the first 7 days?", session_id="s1")
    assert res1.calculation_result is not None
    assert res1.calculation_result.result == 28
    assert res1.source_record_ids == [f"PROFIT-00{i}" for i in range(1, 8)]
    assert res1.token_usage.available is False

    res2 = wf.run(query="What is the total profit in January?", session_id="s2")
    assert res2.calculation_result is not None
    assert res2.calculation_result.result == 496

    res3 = wf.run(query="What was the average profit during the first 15 days?", session_id="s3")
    assert res3.calculation_result is not None
    assert res3.calculation_result.result == 8.0

    res4 = wf.run(query="Show all Thursday records in January.", session_id="s4")
    assert res4.calculation_result is not None
    assert res4.calculation_result.matching_records == 5
    assert all(r.day == "Thursday" and r.month == "January" for r in res4.source_records)

    res5 = wf.run(query="Which month performed the best?", session_id="s5")
    assert res5.calculation_result is not None
    assert res5.calculation_result.grouped_results[0].key == "December"

    res6 = wf.run(query="What is the total profit from 1 March to 15 March?", session_id="s6")
    assert res6.calculation_result is not None
    assert res6.calculation_result.matching_records == 15
    assert res6.calculation_result.applied_filters["start_date"] == "2025-03-01"
    assert res6.calculation_result.applied_filters["end_date"] == "2025-03-15"


def test_conversational_follow_up_memory(populated_container: AppContainer) -> None:
    wf = populated_container.workflow
    sid = "follow-up-session"

    r1 = wf.run(query="What is the total profit in January?", session_id=sid)
    assert r1.calculation_result.result == 496

    r2 = wf.run(query="What about February?", session_id=sid)
    assert r2.calculation_result.result == 1274

    r3 = wf.run(query="Compare both.", session_id=sid)
    assert r3.calculation_result.operation == "compare"
    assert len(r3.calculation_result.comparison_results) == 2
    assert r3.calculation_result.comparison_summary["difference"] == 778

    r4 = wf.run(query="Show the records responsible for this calculation.", session_id=sid)
    assert r4.calculation_result.operation == "list"
    assert r4.calculation_result.matching_records == 59  # 31 Jan + 28 Feb


def test_out_of_range_and_ambiguous_queries_request_clarification(populated_container: AppContainer) -> None:
    wf = populated_container.workflow

    r_year = wf.run(query="What is the total profit in 2024?", session_id="clarify-1")
    assert r_year.needs_clarification is True
    assert "2025" in r_year.answer

    r_ambig = wf.run(query="Compare both.", session_id="clarify-fresh")
    assert r_ambig.needs_clarification is True


def test_mocked_groq_llm_explanation_and_token_tracking(populated_container: AppContainer) -> None:
    populated_container.settings.groq_api_key = "gsk_test_mock_key_123456"
    populated_container.settings.query_parser_mode = "groq"

    mock_parsed = ParsedQuery(
        intent="calculation",
        operation="sum",
        start_date="2025-01-01",
        end_date="2025-01-07",
        confidence=1.0,
        parser_source="groq",
    )
    mock_parser_raw = SimpleNamespace(
        usage_metadata={"input_tokens": 110, "output_tokens": 35, "total_tokens": 145}
    )
    mock_answer_msg = SimpleNamespace(
        content="The total profit for 1 January to 7 January 2025 is **INR 28** across 7 records.",
        usage_metadata={"input_tokens": 210, "output_tokens": 25, "total_tokens": 235},
    )

    mock_structured = MagicMock()
    mock_structured.invoke.return_value = {"parsed": mock_parsed, "raw": mock_parser_raw}

    mock_llm_instance = MagicMock()
    mock_llm_instance.with_structured_output.return_value = mock_structured
    mock_llm_instance.invoke.return_value = mock_answer_msg

    with (
        patch("app.services.query_parser.ChatGroq", return_value=mock_llm_instance),
        patch("app.services.rag_service.ChatGroq", return_value=mock_llm_instance),
    ):
        resp = populated_container.workflow.run(
            query="Calculate the total profit from 1 January to 7 January.",
            session_id="groq-mock-session",
        )

    assert resp.calculation_result is not None
    assert resp.calculation_result.result == 28
    assert "INR 28" in resp.answer
    assert resp.token_usage.available is True
    assert resp.token_usage.input_tokens == 320
    assert resp.token_usage.output_tokens == 60
    assert resp.token_usage.total_tokens == 380


def test_ordinal_months_typos_and_category_sanitization(populated_container: AppContainer) -> None:
    wf = populated_container.workflow

    # "1st month" -> January only (496 across 31 records)
    r_first = wf.run(query="profit of the 1st month", session_id="ord-1")
    assert r_first.calculation_result is not None
    assert r_first.calculation_result.result == 496
    assert r_first.calculation_result.matching_records == 31
    assert r_first.applied_filters["months"] == ["January"]

    # "1st and 2nd month" -> January + February grouped & combined (496 + 1274 = 1770)
    r_two = wf.run(query="profit of the 1st and 2nd month", session_id="ord-2")
    assert r_two.calculation_result is not None
    assert r_two.calculation_result.result == 1770
    assert r_two.calculation_result.matching_records == 59
    assert [g.key for g in r_two.calculation_result.grouped_results] == ["January", "February"]
    assert r_two.calculation_result.grouped_results[0].total_profit == 496
    assert r_two.calculation_result.grouped_results[1].total_profit == 1274

    # Minor typos ("profilt of the january moth", "janury") still resolve cleanly
    r_typo = wf.run(query="profilt of the january moth", session_id="typo-1")
    assert r_typo.calculation_result is not None
    assert r_typo.calculation_result.result == 496
    assert r_typo.calculation_result.matching_records == 31

    r_fuzzy = wf.run(query="total profit in janury", session_id="typo-2")
    assert r_fuzzy.calculation_result is not None
    assert r_fuzzy.calculation_result.result == 496

    # Post-validation strips hallucinated categories like "profit"
    raw_llm = ParsedQuery(
        intent="calculation",
        operation="sum",
        months=["January"],
        categories=["profit"],
        parser_source="groq",
    )
    sanitized = populated_container.query_parser._post_validate_parsed_query(
        raw_llm, populated_container.query_parser._dataset_context()
    )
    assert sanitized.categories is None
    assert sanitized.start_date == "2025-01-01"
    assert sanitized.end_date == "2025-01-31"


def test_profit_thresholds_and_grouped_threshold_counts(populated_container: AppContainer) -> None:
    wf = populated_container.workflow

    # Record-level count with typo tolerance ("more that 50 ruppess"): days 51..365 = 315
    r_days = wf.run(
        query="total days which has the profit more that 50 ruppess",
        session_id="thresh-1",
    )
    assert r_days.calculation_result is not None
    assert r_days.calculation_result.operation == "count"
    assert r_days.calculation_result.result == 315
    assert r_days.calculation_result.matching_records == 315
    assert r_days.calculation_result.data_quality.is_complete is True
    assert "315" in r_days.answer

    # Month + day-level threshold combination without false missing-date warnings
    r_jan_gt = wf.run(
        query="how many days in January have profit > 20",
        session_id="thresh-2",
    )
    assert r_jan_gt.calculation_result is not None
    assert r_jan_gt.calculation_result.operation == "count"
    assert r_jan_gt.calculation_result.result == 11
    assert r_jan_gt.calculation_result.data_quality.is_complete is True

    # Range predicate ("between 40 and 60" inclusive -> 21 records) and sum predicate
    r_between = wf.run(
        query="how many days have profit between 40 and 60",
        session_id="thresh-3",
    )
    assert r_between.calculation_result is not None
    assert r_between.calculation_result.result == 21

    r_sum_lte = wf.run(
        query="total profit of days with profit <= 10",
        session_id="thresh-4",
    )
    assert r_sum_lte.calculation_result is not None
    assert r_sum_lte.calculation_result.operation == "sum"
    assert r_sum_lte.calculation_result.result == 55

    # Group-level threshold count ("how many months ... total profit of more that 1000")
    # In sample_records, Jan = 496 and Feb..Dec are all > 1000 -> 11 months
    r_months = wf.run(
        query="how many months are their which has the total profit of more that 1000",
        session_id="thresh-5",
    )
    assert r_months.calculation_result is not None
    assert r_months.calculation_result.operation == "count"
    assert r_months.calculation_result.result == 11
    assert len(r_months.calculation_result.grouped_results) == 11
    assert "January" not in [g.key for g in r_months.calculation_result.grouped_results]
    assert r_months.calculation_result.matching_records == 334
    assert "11" in r_months.answer

    # Which months have total profit below 1500 -> January (496) & February (1274)
    r_which_months = wf.run(
        query="which months have total profit below 1500?",
        session_id="thresh-6",
    )
    assert r_which_months.calculation_result is not None
    assert [g.key for g in r_which_months.calculation_result.grouped_results] == ["January", "February"]
    assert r_which_months.calculation_result.result == 1770

    # Group-level average threshold ("how many months have average profit above 100") -> Apr..Dec (9 months)
    r_avg_months = wf.run(
        query="how many months have average profit above 100",
        session_id="thresh-7",
    )
    assert r_avg_months.calculation_result is not None
    assert r_avg_months.calculation_result.operation == "count"
    assert r_avg_months.calculation_result.result == 9
    assert r_avg_months.calculation_result.grouped_results[0].key == "April"

    # Monthly profit breakdown returns chronological Jan..Dec with MoM growth and persists in history
    r_monthly = wf.run(
        query="Monthly profit breakdown",
        session_id="monthly-chron-1",
    )
    assert r_monthly.calculation_result is not None
    assert [g.key for g in r_monthly.calculation_result.grouped_results] == [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ]
    hist = populated_container.conversation_service.get_history("monthly-chron-1")
    assert len(hist.messages[-1].metadata.get("grouped_results", [])) == 12
