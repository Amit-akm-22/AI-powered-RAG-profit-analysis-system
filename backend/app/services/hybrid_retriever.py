"""Hybrid search combining ChromaDB semantic retrieval and BM25 via Reciprocal Rank Fusion."""

from typing import Any, Dict, List, Optional

from app.config import Settings
from app.models.schemas import RetrievedRecordItem, RetrievalTrace
from app.services.bm25_service import BM25Service
from app.services.embedding_service import EmbeddingService


class HybridRetriever:
    """Executes Semantic + BM25 search and merges rankings using Reciprocal Rank Fusion (RRF)."""

    def __init__(
        self,
        settings: Settings,
        embedding_service: EmbeddingService,
        bm25_service: BM25Service,
    ) -> None:
        self._settings = settings
        self._embedding_service = embedding_service
        self._bm25_service = bm25_service

    def retrieve(
        self,
        query: str,
        *,
        semantic_top_k: Optional[int] = None,
        bm25_top_k: Optional[int] = None,
        hybrid_top_k: Optional[int] = None,
        semantic_weight: Optional[float] = None,
        bm25_weight: Optional[float] = None,
        rrf_k: Optional[int] = None,
        metadata_filters: Optional[Dict[str, Any]] = None,
        allowed_record_ids: Optional[set[str]] = None,
    ) -> RetrievalTrace:
        """Retrieve semantic, BM25, and fused RRF results."""
        s_weight = self._settings.semantic_weight if semantic_weight is None else semantic_weight
        b_weight = self._settings.bm25_weight if bm25_weight is None else bm25_weight
        k_const = self._settings.rrf_k if rrf_k is None else rrf_k
        h_limit = hybrid_top_k or self._settings.hybrid_top_k

        semantic_results = self._embedding_service.search(
            query,
            top_k=semantic_top_k or self._settings.semantic_top_k,
            metadata_filters=metadata_filters,
        )
        if allowed_record_ids is not None:
            semantic_results = [r for r in semantic_results if r.record_id in allowed_record_ids]
            for idx, item in enumerate(semantic_results, start=1):
                item.semantic_rank = idx

        bm25_results = self._bm25_service.search(
            query,
            top_k=bm25_top_k or self._settings.bm25_top_k,
            allowed_record_ids=allowed_record_ids,
        )

        merged: Dict[str, RetrievedRecordItem] = {}
        rrf_scores: Dict[str, float] = {}

        for item in semantic_results:
            rank = item.semantic_rank or 1
            score_contrib = s_weight * (1.0 / (k_const + rank))
            rrf_scores[item.record_id] = rrf_scores.get(item.record_id, 0.0) + score_contrib
            merged[item.record_id] = item.model_copy()

        for item in bm25_results:
            rank = item.bm25_rank or 1
            score_contrib = b_weight * (1.0 / (k_const + rank))
            rrf_scores[item.record_id] = rrf_scores.get(item.record_id, 0.0) + score_contrib
            if item.record_id in merged:
                existing = merged[item.record_id]
                existing.bm25_rank = item.bm25_rank
                existing.bm25_score = item.bm25_score
            else:
                merged[item.record_id] = item.model_copy()

        hybrid_list: List[RetrievedRecordItem] = []
        for rec_id, item in merged.items():
            item.rrf_score = round(rrf_scores[rec_id], 8)
            hybrid_list.append(item)

        hybrid_list.sort(
            key=lambda x: (
                -(x.rrf_score or 0.0),
                x.semantic_rank if x.semantic_rank is not None else 10**6,
                x.bm25_rank if x.bm25_rank is not None else 10**6,
                x.record_id,
            )
        )
        hybrid_list = hybrid_list[:h_limit]

        return RetrievalTrace(
            user_query=query,
            semantic_results=semantic_results,
            bm25_results=bm25_results,
            hybrid_results=hybrid_list,
            applied_filters=metadata_filters or {},
            final_selected_record_ids=[r.record_id for r in hybrid_list],
            final_selected_count=len(hybrid_list),
            rrf_k=k_const,
            semantic_weight=s_weight,
            bm25_weight=b_weight,
        )
