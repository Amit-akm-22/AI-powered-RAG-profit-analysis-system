"""BM25 keyword retrieval service using rank_bm25."""

import logging
import re
import threading
from typing import Dict, List, Optional, Sequence

from rank_bm25 import BM25Okapi

from app.config import Settings
from app.models.records import ProfitRecord
from app.models.schemas import RetrievedRecordItem

logger = logging.getLogger(__name__)


def tokenize_text(text: str) -> List[str]:
    """Tokenize text while preserving compound identifiers like PROFIT-002 and 2025-01-02."""
    lowered = text.lower()
    raw_tokens = re.findall(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", lowered)
    expanded: List[str] = []
    for tok in raw_tokens:
        expanded.append(tok)
        if "-" in tok or "_" in tok:
            parts = [p for p in re.split(r"[-_]", tok) if p]
            expanded.extend(parts)
    return expanded


class BM25Service:
    """In-memory BM25 inverted keyword index built from ProfitRecord text representations."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._lock = threading.RLock()
        self._records: List[ProfitRecord] = []
        self._documents: List[str] = []
        self._tokenized_corpus: List[List[str]] = []
        self._bm25: Optional[BM25Okapi] = None

    def count(self) -> int:
        with self._lock:
            return len(self._records)

    def build_index(self, records: Sequence[ProfitRecord]) -> int:
        """Build or rebuild BM25 index from validated records."""
        with self._lock:
            self._records = list(records)
            self._documents = [rec.to_document_text() for rec in self._records]
            self._tokenized_corpus = [tokenize_text(doc) for doc in self._documents]
            if self._tokenized_corpus:
                self._bm25 = BM25Okapi(self._tokenized_corpus)
            else:
                self._bm25 = None

            logger.info(
                "BM25 index rebuilt",
                extra={"extra_data": {"indexed_records": len(self._records)}},
            )
            return len(self._records)

    def search(
        self,
        query: str,
        *,
        top_k: Optional[int] = None,
        allowed_record_ids: Optional[set[str]] = None,
    ) -> List[RetrievedRecordItem]:
        """Run BM25 keyword search over indexed record representations."""
        with self._lock:
            if not self._bm25 or not self._records or not query.strip():
                return []

            query_tokens = tokenize_text(query)
            if not query_tokens:
                return []

            scores = self._bm25.get_scores(query_tokens)
            scored_indices: List[tuple[int, float]] = []
            for idx, score in enumerate(scores):
                rec = self._records[idx]
                if allowed_record_ids is not None and rec.record_id not in allowed_record_ids:
                    continue
                if float(score) > 0.0:
                    scored_indices.append((idx, float(score)))

            # Deterministic tie-breaking by date & record_id when scores match
            scored_indices.sort(
                key=lambda item: (-item[1], self._records[item[0]].date, self._records[item[0]].record_id)
            )
            limit = top_k or self._settings.bm25_top_k
            selected = scored_indices[:limit]

            results: List[RetrievedRecordItem] = []
            for rank_idx, (idx, score) in enumerate(selected, start=1):
                rec = self._records[idx]
                results.append(
                    RetrievedRecordItem(
                        record_id=rec.record_id,
                        date=rec.date,
                        day=rec.day,
                        month=rec.month,
                        profit=rec.profit_clean,
                        currency=rec.currency,
                        category=rec.category,
                        bm25_rank=rank_idx,
                        bm25_score=round(score, 6),
                        document_text=self._documents[idx],
                    )
                )
            return results
