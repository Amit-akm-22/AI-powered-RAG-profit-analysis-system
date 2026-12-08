"""Application service container wiring dependencies cleanly."""

from typing import Any, Callable, Optional

from fastapi import Request

from app.agents.graph import ProfitAnalysisWorkflow
from app.agents.nodes import WorkflowNodes
from app.config import Settings, get_settings
from app.services.analytics_service import AnalyticsService
from app.services.bm25_service import BM25Service
from app.services.calculation_engine import CalculationEngine
from app.services.conversation_service import ConversationService
from app.services.dataset_store import DatasetStore
from app.services.embedding_service import EmbeddingService
from app.services.excel_processor import ExcelProcessor
from app.services.google_drive import GoogleDriveService
from app.services.hybrid_retriever import HybridRetriever
from app.services.query_parser import QueryParser
from app.services.query_planner import QueryPlanner
from app.services.rag_service import RAGService
from app.utils.cache import CalculationCache


class AppContainer:
    """Holds singleton service instances for the application lifecycle."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        *,
        chroma_client: Optional[Any] = None,
        embedding_function: Optional[Any] = None,
        drive_client_factory: Optional[Callable[[Any], Any]] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.cache = CalculationCache(ttl_seconds=self.settings.calculation_cache_ttl_seconds)
        self.dataset_store = DatasetStore(self.settings)
        self.excel_processor = ExcelProcessor(self.settings)
        self.embedding_service = EmbeddingService(
            self.settings,
            client=chroma_client,
            embedding_function=embedding_function,
        )
        self.bm25_service = BM25Service(self.settings)
        self.hybrid_retriever = HybridRetriever(
            self.settings,
            self.embedding_service,
            self.bm25_service,
        )
        self.google_drive_service = GoogleDriveService(
            self.settings,
            self.dataset_store,
            self.excel_processor,
            self.embedding_service,
            self.bm25_service,
            self.cache,
            drive_client_factory=drive_client_factory,
        )
        self.calculation_engine = CalculationEngine(self.dataset_store, self.cache)
        self.analytics_service = AnalyticsService(self.dataset_store)
        self.conversation_service = ConversationService(self.settings)
        self.query_parser = QueryParser(self.settings, self.dataset_store)
        self.query_planner = QueryPlanner()
        self.rag_service = RAGService(self.settings)

        self.workflow_nodes = WorkflowNodes(
            settings=self.settings,
            dataset_store=self.dataset_store,
            conversation_service=self.conversation_service,
            query_parser=self.query_parser,
            query_planner=self.query_planner,
            hybrid_retriever=self.hybrid_retriever,
            calculation_engine=self.calculation_engine,
            rag_service=self.rag_service,
        )
        self.workflow = ProfitAnalysisWorkflow(
            self.settings,
            self.workflow_nodes,
            embedding_provider=self.embedding_service.active_provider,
            embedding_model=self.embedding_service.active_model,
        )

        # Hydrate in-memory BM25 (and verify ChromaDB) from persisted active dataset on startup
        if self.dataset_store.has_data():
            records = self.dataset_store.get_records()
            self.bm25_service.build_index(records)
            if self.embedding_service.count() != len(records):
                self.embedding_service.sync_records(records)


def get_container(request: Request) -> AppContainer:
    """FastAPI dependency returning active AppContainer, lazy-initializing if needed."""
    container = getattr(request.app.state, "container", None)
    if container is None:
        container = AppContainer(get_settings())
        request.app.state.container = container
    return container
