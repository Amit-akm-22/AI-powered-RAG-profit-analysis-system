"""Tracks actual Groq API token usage and per-stage execution latencies."""

import time
from typing import Any, Dict, Optional

from app.models.schemas import StageLatencies, TokenUsageMetrics


def extract_groq_usage(response: Any) -> Dict[str, Optional[int]]:
    """Extract real token counts from LangChain AIMessage or Groq SDK response.

    Returns None values when usage metadata is absent; never estimates or fabricates counts.
    """
    if response is None:
        return {"input_tokens": None, "output_tokens": None, "total_tokens": None}

    # LangChain AIMessage.usage_metadata
    usage_meta = getattr(response, "usage_metadata", None)
    if isinstance(usage_meta, dict) and (
        "input_tokens" in usage_meta or "output_tokens" in usage_meta
    ):
        in_tok = usage_meta.get("input_tokens")
        out_tok = usage_meta.get("output_tokens")
        tot_tok = usage_meta.get("total_tokens")
        if tot_tok is None and in_tok is not None and out_tok is not None:
            tot_tok = int(in_tok) + int(out_tok)
        return {
            "input_tokens": int(in_tok) if in_tok is not None else None,
            "output_tokens": int(out_tok) if out_tok is not None else None,
            "total_tokens": int(tot_tok) if tot_tok is not None else None,
        }

    # LangChain response_metadata["token_usage"]
    resp_meta = getattr(response, "response_metadata", None)
    if isinstance(resp_meta, dict):
        token_usage = resp_meta.get("token_usage") or resp_meta.get("usage")
        if isinstance(token_usage, dict):
            in_tok = token_usage.get("prompt_tokens", token_usage.get("input_tokens"))
            out_tok = token_usage.get("completion_tokens", token_usage.get("output_tokens"))
            tot_tok = token_usage.get("total_tokens")
            if tot_tok is None and in_tok is not None and out_tok is not None:
                tot_tok = int(in_tok) + int(out_tok)
            return {
                "input_tokens": int(in_tok) if in_tok is not None else None,
                "output_tokens": int(out_tok) if out_tok is not None else None,
                "total_tokens": int(tot_tok) if tot_tok is not None else None,
            }

    # Direct Groq SDK ChatCompletion.usage
    sdk_usage = getattr(response, "usage", None)
    if sdk_usage is not None:
        in_tok = getattr(sdk_usage, "prompt_tokens", None)
        out_tok = getattr(sdk_usage, "completion_tokens", None)
        tot_tok = getattr(sdk_usage, "total_tokens", None)
        return {
            "input_tokens": int(in_tok) if in_tok is not None else None,
            "output_tokens": int(out_tok) if out_tok is not None else None,
            "total_tokens": int(tot_tok) if tot_tok is not None else None,
        }

    return {"input_tokens": None, "output_tokens": None, "total_tokens": None}


class StageTimer:
    """Context manager / helper to accumulate per-stage latency in milliseconds."""

    def __init__(self) -> None:
        self._start = time.perf_counter()
        self.stages: Dict[str, float] = {
            "query_parsing_ms": 0.0,
            "retrieval_ms": 0.0,
            "filtering_ms": 0.0,
            "calculation_ms": 0.0,
            "llm_response_ms": 0.0,
        }

    def add(self, stage_name: str, elapsed_ms: float) -> None:
        self.stages[stage_name] = round(self.stages.get(stage_name, 0.0) + elapsed_ms, 2)

    def build_latencies(self) -> StageLatencies:
        total_ms = round((time.perf_counter() - self._start) * 1000.0, 2)
        return StageLatencies(
            query_parsing_ms=self.stages.get("query_parsing_ms", 0.0),
            retrieval_ms=self.stages.get("retrieval_ms", 0.0),
            filtering_ms=self.stages.get("filtering_ms", 0.0),
            calculation_ms=self.stages.get("calculation_ms", 0.0),
            llm_response_ms=self.stages.get("llm_response_ms", 0.0),
            total_ms=total_ms,
        )


class TokenTracker:
    """Aggregates real token usage across query parsing and answer generation stages."""

    def __init__(self, groq_model: str, embedding_provider: str, embedding_model: str) -> None:
        self._groq_model = groq_model
        self._embedding_provider = embedding_provider
        self._embedding_model = embedding_model
        self.parser_in: Optional[int] = None
        self.parser_out: Optional[int] = None
        self.response_in: Optional[int] = None
        self.response_out: Optional[int] = None
        self.note: Optional[str] = None

    def record_parser_usage(self, usage: Dict[str, Optional[int]]) -> None:
        if usage.get("input_tokens") is not None:
            self.parser_in = (self.parser_in or 0) + int(usage["input_tokens"])
        if usage.get("output_tokens") is not None:
            self.parser_out = (self.parser_out or 0) + int(usage["output_tokens"])

    def record_response_usage(self, usage: Dict[str, Optional[int]]) -> None:
        if usage.get("input_tokens") is not None:
            self.response_in = (self.response_in or 0) + int(usage["input_tokens"])
        if usage.get("output_tokens") is not None:
            self.response_out = (self.response_out or 0) + int(usage["output_tokens"])

    def set_note(self, note: str) -> None:
        self.note = note

    def summary(self) -> TokenUsageMetrics:
        parts_in = [v for v in (self.parser_in, self.response_in) if v is not None]
        parts_out = [v for v in (self.parser_out, self.response_out) if v is not None]
        available = bool(parts_in or parts_out)
        total_in = sum(parts_in) if parts_in else None
        total_out = sum(parts_out) if parts_out else None
        total = (
            (total_in or 0) + (total_out or 0)
            if available
            else None
        )
        return TokenUsageMetrics(
            available=available,
            input_tokens=total_in,
            output_tokens=total_out,
            total_tokens=total,
            groq_model=self._groq_model,
            parser_tokens_input=self.parser_in,
            parser_tokens_output=self.parser_out,
            response_tokens_input=self.response_in,
            response_tokens_output=self.response_out,
            embedding_provider=self._embedding_provider,
            embedding_model=self._embedding_model,
            note=self.note or (
                None if available else "Token usage unavailable (no Groq LLM tokens reported for this turn)."
            ),
        )
