"""Unit tests for document representation, ChromaDB, BM25, Hybrid RRF, and metadata filtering."""

from typing import List

from app.container import AppContainer
from app.models.records import ProfitRecord
from app.models.schemas import ParsedQuery
from app.utils.metadata_filters import filter_records_by_parsed_query


def test_document_text_representation(sample_records: List[ProfitRecord]) -> None:
    rec = sample_records[1]  # PROFIT-002
    text = rec.to_document_text()
    expected = (
        "Record ID: PROFIT-002\n"
        "Date: 2025-01-02\n"
        "Day: Thursday\n"
        "Month: January\n"
        "Month Number: 1\n"
        "Profit: 2 INR\n"
        "Category: Sales"
    )
    assert text == expected


def test_incremental_chromadb_indexing_skips_unchanged(
    test_container: AppContainer,
    sample_records: List[ProfitRecord],
) -> None:
    # First sync embeds all 365 records
    first_count = test_container.embedding_service.sync_records(sample_records)
    assert first_count == 365
    assert test_container.embedding_service.count() == 365

    # Repeated sync with unchanged records skips generating embeddings
    second_count = test_container.embedding_service.sync_records(sample_records)
    assert second_count == 0

    # Modifying a single record only updates that single record
    modified = list(sample_records)
    modified[1] = modified[1].model_copy(update={"profit": 999})
    third_count = test_container.embedding_service.sync_records(modified)
    assert third_count == 1


def test_bm25_semantic_and_hybrid_rrf_retrieval(populated_container: AppContainer) -> None:
    # BM25 exact identifier match
    bm25_hits = populated_container.bm25_service.search("PROFIT-002 Thursday January", top_k=5)
    assert len(bm25_hits) > 0
    assert bm25_hits[0].record_id == "PROFIT-002"

    # Semantic search
    semantic_hits = populated_container.embedding_service.search("Thursday January 2025-01-02", top_k=5)
    assert len(semantic_hits) == 5

    # Hybrid RRF retrieval deduplicates and ranks combined results
    trace = populated_container.hybrid_retriever.retrieve("PROFIT-002 Thursday January", hybrid_top_k=10)
    assert len(trace.hybrid_results) <= 10
    hybrid_ids = [r.record_id for r in trace.hybrid_results]
    assert len(hybrid_ids) == len(set(hybrid_ids))
    assert "PROFIT-002" in hybrid_ids
    assert all(r.rrf_score is not None and r.rrf_score > 0 for r in trace.hybrid_results)


def test_exact_metadata_filtering(sample_records: List[ProfitRecord]) -> None:
    parsed = ParsedQuery(
        operation="list",
        start_date="2025-01-01",
        end_date="2025-01-31",
        months=["January"],
        weekdays=["Thursday"],
        currencies=["INR"],
        categories=["Sales"],
    )
    matched = filter_records_by_parsed_query(sample_records, parsed)
    # January 2025 Thursdays: Jan 2, 9, 16, 23, 30
    assert [r.date for r in matched] == [
        "2025-01-02",
        "2025-01-09",
        "2025-01-16",
        "2025-01-23",
        "2025-01-30",
    ]


def test_configurable_embedding_provider_auto_and_ollama(tmp_settings, monkeypatch) -> None:
    from app.services.embedding_service import (
        OllamaEmbeddingFunction,
        build_embedding_function,
    )

    auto_settings = tmp_settings.model_copy(
        update={
            "embedding_provider": "auto",
            "embedding_model": "nomic-embed-text",
            "st_model": "all-mpnet-base-v2",
            "embedding_dimension": 768,
        }
    )

    # When Ollama is ready, auto picks Ollama nomic-embed-text
    monkeypatch.setattr(OllamaEmbeddingFunction, "is_server_ready", staticmethod(lambda _u, _m: True))
    fn, prov, mod = build_embedding_function(auto_settings)
    assert prov == "ollama"
    assert mod == "nomic-embed-text"
    assert isinstance(fn, OllamaEmbeddingFunction)

    # When neither Ollama nor sentence-transformers is installed, auto uses instant 768d local dense fallback
    monkeypatch.setattr(OllamaEmbeddingFunction, "is_server_ready", staticmethod(lambda _u, _m: False))
    import importlib.util
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)
    fn2, prov2, mod2 = build_embedding_function(auto_settings)
    assert prov2 == "local_dense"
    assert "768d" in mod2
    vectors = fn2(["Record ID: PROFIT-001\nMonth: January\nProfit: 1 INR"])
    assert len(vectors) == 1
    assert len(vectors[0]) == 768
