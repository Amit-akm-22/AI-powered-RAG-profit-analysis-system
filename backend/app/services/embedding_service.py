"""ChromaDB vector indexing and configurable embedding service (Ollama, Sentence-Transformers, Local Dense, ONNX)."""

import hashlib
import importlib.util
import logging
import math
import re
import threading
from typing import Any, Dict, List, Optional, Sequence, Tuple

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from chromadb.utils import embedding_functions
import httpx

from app.config import Settings
from app.models.records import ProfitRecord, format_numeric_value
from app.models.schemas import RetrievedRecordItem

logger = logging.getLogger(__name__)


class DeterministicHashEmbeddingFunction(EmbeddingFunction[Documents]):
    """Zero-download dense n-gram & token projection embedding function."""

    def __init__(self, dimension: int = 768) -> None:
        self._dimension = dimension

    @staticmethod
    def name() -> str:
        return "local_dense_ngram"

    def get_config(self) -> Dict[str, Any]:
        return {"dimension": self._dimension}

    @classmethod
    def build_from_config(cls, config: Dict[str, Any]) -> "DeterministicHashEmbeddingFunction":
        return cls(dimension=int(config.get("dimension", 768)))

    def __call__(self, input: Documents) -> Embeddings:
        vectors: Embeddings = []
        for text in input:
            vec = [0.0] * self._dimension
            words = re.findall(r"[a-z0-9]+", text.lower())
            features: List[Tuple[str, float]] = [(f"w:{w}", 2.0) for w in words]
            for i in range(len(words) - 1):
                features.append((f"bi:{words[i]}_{words[i + 1]}", 1.5))
            for w in words:
                if len(w) >= 3:
                    for j in range(len(w) - 2):
                        features.append((f"tri:{w[j:j + 3]}", 0.75))

            for feat, weight in features:
                digest = hashlib.sha256(feat.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "big") % self._dimension
                sign = 1.0 if (digest[4] % 2 == 0) else -1.0
                vec[idx] += sign * weight

            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


class OllamaEmbeddingFunction(EmbeddingFunction[Documents]):
    """Embedding function backed by Ollama (e.g., nomic-embed-text, 768d)."""

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:11434",
        model: str = "nomic-embed-text",
        dimension: int = 768,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._dimension = dimension

    @staticmethod
    def name() -> str:
        return "ollama_embeddings"

    def get_config(self) -> Dict[str, Any]:
        return {
            "base_url": self._base_url,
            "model": self._model,
            "dimension": self._dimension,
        }

    @classmethod
    def build_from_config(cls, config: Dict[str, Any]) -> "OllamaEmbeddingFunction":
        return cls(
            base_url=str(config.get("base_url", "http://localhost:11434")),
            model=str(config.get("model", "nomic-embed-text")),
            dimension=int(config.get("dimension", 768)),
        )

    @staticmethod
    def is_server_ready(base_url: str, model: str) -> bool:
        try:
            with httpx.Client(trust_env=False, timeout=1.5) as client:
                resp = client.get(f"{base_url.rstrip('/')}/api/tags")
                if resp.status_code != 200:
                    return False
                models = [m.get("name", "") for m in resp.json().get("models", [])]
                return any(m == model or m.startswith(f"{model}:") for m in models)
        except Exception:
            return False

    def __call__(self, input: Documents) -> Embeddings:
        texts = list(input)
        if not texts:
            return []
        with httpx.Client(trust_env=False, timeout=httpx.Timeout(15.0, read=120.0)) as client:
            resp = client.post(
                f"{self._base_url}/api/embed",
                json={"model": self._model, "input": texts},
            )
            if resp.status_code == 200:
                embeddings = resp.json().get("embeddings", [])
                if embeddings:
                    return embeddings

            vectors: Embeddings = []
            for text in texts:
                single = client.post(
                    f"{self._base_url}/api/embeddings",
                    json={"model": self._model, "prompt": text},
                )
                single.raise_for_status()
                vectors.append(single.json()["embedding"])
            return vectors


def build_embedding_function(settings: Settings) -> Tuple[EmbeddingFunction[Any], str, str]:
    """Resolve embedding function along with (active_provider, active_model_label)."""
    provider = settings.embedding_provider.strip().lower()

    if provider == "ollama":
        return (
            OllamaEmbeddingFunction(
                base_url=settings.ollama_base_url,
                model=settings.embedding_model,
                dimension=settings.embedding_dimension,
            ),
            "ollama",
            settings.embedding_model,
        )

    if provider in ("sentence_transformer", "sentence_transformers", "huggingface"):
        return (
            embedding_functions.SentenceTransformerEmbeddingFunction(model_name=settings.st_model),
            "sentence_transformer",
            settings.st_model,
        )

    if provider == "chromadb_default":
        return embedding_functions.DefaultEmbeddingFunction(), "chromadb_default", "all-MiniLM-L6-v2"

    if provider in ("deterministic_hash", "local_dense"):
        return (
            DeterministicHashEmbeddingFunction(dimension=settings.embedding_dimension),
            "local_dense",
            f"local-ngram-{settings.embedding_dimension}d",
        )

    if provider == "auto":
        if OllamaEmbeddingFunction.is_server_ready(settings.ollama_base_url, settings.embedding_model):
            logger.info(
                "Using Ollama embeddings",
                extra={"extra_data": {"model": settings.embedding_model, "url": settings.ollama_base_url}},
            )
            return (
                OllamaEmbeddingFunction(
                    base_url=settings.ollama_base_url,
                    model=settings.embedding_model,
                    dimension=settings.embedding_dimension,
                ),
                "ollama",
                settings.embedding_model,
            )

        if importlib.util.find_spec("sentence_transformers") is not None:
            logger.info(
                "Using Sentence-Transformers embeddings",
                extra={"extra_data": {"model": settings.st_model}},
            )
            return (
                embedding_functions.SentenceTransformerEmbeddingFunction(model_name=settings.st_model),
                "sentence_transformer",
                settings.st_model,
            )

        logger.info(
            "Ollama and sentence-transformers unavailable; using instant local dense embeddings",
            extra={"extra_data": {"dimension": settings.embedding_dimension}},
        )
        return (
            DeterministicHashEmbeddingFunction(dimension=settings.embedding_dimension),
            "local_dense",
            f"local-ngram-{settings.embedding_dimension}d",
        )

    raise ValueError(f"Unsupported embedding_provider: {settings.embedding_provider}")


class EmbeddingService:
    """Manages ChromaDB persistent collection and semantic similarity retrieval."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: Optional[Any] = None,
        embedding_function: Optional[EmbeddingFunction[Any]] = None,
    ) -> None:
        self._settings = settings
        self._lock = threading.RLock()
        self._client = client or chromadb.PersistentClient(path=str(settings.chroma_path))
        if embedding_function is not None:
            self._embedding_function = embedding_function
            self.active_provider = settings.embedding_provider
            self.active_model = settings.embedding_model_name
        else:
            fn, active_prov, active_mod = build_embedding_function(settings)
            self._embedding_function = fn
            self.active_provider = active_prov
            self.active_model = active_mod

        self._signature = f"{self.active_provider}:{self.active_model}:{settings.embedding_dimension}"
        self._collection = self._get_or_create_collection()

    def _get_or_create_collection(self) -> Any:
        try:
            existing_meta_only = self._client.get_collection(
                name=self._settings.chroma_collection_name,
            )
            meta = existing_meta_only.metadata or {}
            if meta.get("embedding_signature") == self._signature:
                return self._client.get_collection(
                    name=self._settings.chroma_collection_name,
                    embedding_function=self._embedding_function,
                )
            # Embedding provider/model/dimension changed: drop stale collection cleanly
            self._client.delete_collection(name=self._settings.chroma_collection_name)
        except ValueError:
            # Persisted embedding function config conflicts with configured provider
            try:
                self._client.delete_collection(name=self._settings.chroma_collection_name)
            except Exception:
                pass
        except Exception:
            pass

        return self._client.get_or_create_collection(
            name=self._settings.chroma_collection_name,
            embedding_function=self._embedding_function,
            metadata={"hnsw:space": "cosine", "embedding_signature": self._signature},
        )

    def count(self) -> int:
        with self._lock:
            return int(self._collection.count())

    def sync_records(self, records: Sequence[ProfitRecord]) -> int:
        """Incrementally synchronize ChromaDB records using content_hash diffing.

        Returns the number of records embedded/upserted. Unchanged records are skipped
        to avoid unnecessary embedding computation during repeated synchronizations.
        """
        with self._lock:
            existing = self._collection.get(include=["metadatas"])
            existing_ids: List[str] = existing.get("ids") or []
            existing_metas: List[Dict[str, Any]] = existing.get("metadatas") or []
            existing_hashes: Dict[str, str] = {}
            for rec_id, meta in zip(existing_ids, existing_metas):
                if isinstance(meta, dict) and "content_hash" in meta:
                    existing_hashes[rec_id] = str(meta["content_hash"])

            incoming_map = {rec.record_id: rec for rec in records}
            stale_ids = [rec_id for rec_id in existing_ids if rec_id not in incoming_map]
            if stale_ids:
                self._collection.delete(ids=stale_ids)

            to_upsert: List[ProfitRecord] = []
            for rec in records:
                new_hash = rec.content_hash()
                if existing_hashes.get(rec.record_id) != new_hash:
                    to_upsert.append(rec)

            batch_size = 100
            for start in range(0, len(to_upsert), batch_size):
                batch = to_upsert[start : start + batch_size]
                self._collection.upsert(
                    ids=[r.record_id for r in batch],
                    documents=[r.to_document_text() for r in batch],
                    metadatas=[r.to_chroma_metadata() for r in batch],
                )

            logger.info(
                "ChromaDB sync completed",
                extra={
                    "extra_data": {
                        "total_records": len(records),
                        "upserted_embeddings": len(to_upsert),
                        "deleted_stale": len(stale_ids),
                    }
                },
            )
            return len(to_upsert)

    def rebuild_index(self, records: Sequence[ProfitRecord]) -> int:
        """Drop and rebuild the ChromaDB collection cleanly."""
        with self._lock:
            try:
                self._client.delete_collection(name=self._settings.chroma_collection_name)
            except Exception:
                pass
            self._collection = self._get_or_create_collection()
            return self.sync_records(records)

    @staticmethod
    def _build_where_clause(filters: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not filters:
            return None
        conditions: List[Dict[str, Any]] = []
        if filters.get("start_date"):
            conditions.append({"date_int": {"$gte": int(str(filters["start_date"]).replace("-", ""))}})
        if filters.get("end_date"):
            conditions.append({"date_int": {"$lte": int(str(filters["end_date"]).replace("-", ""))}})
        if filters.get("months"):
            months = filters["months"]
            conditions.append({"month": {"$in": months}} if len(months) > 1 else {"month": months[0]})
        if filters.get("weekdays"):
            days = filters["weekdays"]
            conditions.append({"day": {"$in": days}} if len(days) > 1 else {"day": days[0]})
        if filters.get("categories"):
            cats = filters["categories"]
            conditions.append({"category": {"$in": cats}} if len(cats) > 1 else {"category": cats[0]})
        if filters.get("currencies"):
            curs = filters["currencies"]
            conditions.append({"currency": {"$in": curs}} if len(curs) > 1 else {"currency": curs[0]})

        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    def search(
        self,
        query: str,
        *,
        top_k: Optional[int] = None,
        metadata_filters: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievedRecordItem]:
        """Run semantic vector similarity search over ChromaDB."""
        with self._lock:
            total_docs = self._collection.count()
            if total_docs == 0 or not query.strip():
                return []

            limit = min(top_k or self._settings.semantic_top_k, total_docs)
            where = self._build_where_clause(metadata_filters)

            query_kwargs: Dict[str, Any] = {
                "query_texts": [query],
                "n_results": limit,
                "include": ["documents", "metadatas", "distances"],
            }
            if where:
                query_kwargs["where"] = where

            try:
                raw = self._collection.query(**query_kwargs)
            except Exception:
                # If filtered chroma query matches zero documents, retry unfiltered or return empty
                if where:
                    return []
                raise

            ids = (raw.get("ids") or [[]])[0]
            docs = (raw.get("documents") or [[]])[0]
            metas = (raw.get("metadatas") or [[]])[0]
            dists = (raw.get("distances") or [[]])[0]

            results: List[RetrievedRecordItem] = []
            for rank_idx, (rec_id, doc, meta, dist) in enumerate(zip(ids, docs, metas, dists), start=1):
                similarity = max(0.0, round(1.0 - float(dist), 6))
                results.append(
                    RetrievedRecordItem(
                        record_id=str(meta.get("record_id", rec_id)),
                        date=str(meta.get("date", "")),
                        day=str(meta.get("day", "")),
                        month=str(meta.get("month", "")),
                        profit=format_numeric_value(float(meta.get("profit", 0.0))),
                        currency=str(meta.get("currency", "")),
                        category=str(meta.get("category", "")),
                        semantic_rank=rank_idx,
                        semantic_score=similarity,
                        document_text=doc,
                    )
                )
            return results
