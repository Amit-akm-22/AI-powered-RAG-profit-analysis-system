"""System health and diagnostics endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app.container import AppContainer, get_container
from app.models.schemas import HealthResponse, SystemStatusResponse

router = APIRouter(prefix="/api", tags=["System"])


@router.get("/health", response_model=HealthResponse)
def health_check(container: AppContainer = Depends(get_container)) -> HealthResponse:
    """Lightweight liveness check."""
    return HealthResponse(
        status="ok",
        service=container.settings.app_name,
        version="1.0.0",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@router.get("/system/status", response_model=SystemStatusResponse)
def system_status(container: AppContainer = Depends(get_container)) -> SystemStatusResponse:
    """Detailed non-secret system readiness and index status."""
    has_data = container.dataset_store.has_data()
    sync_state = container.dataset_store.get_sync_state()
    return SystemStatusResponse(
        status="ready" if has_data else "awaiting_sync",
        dataset_loaded=has_data,
        record_count=len(container.dataset_store.get_records()),
        dataset_version=container.dataset_store.get_dataset_version(),
        drive_connected=container.google_drive_service.is_connected(),
        groq_configured=container.rag_service.has_groq_configured(),
        groq_model=container.settings.groq_model,
        embedding_provider=container.embedding_service.active_provider,
        embedding_model=container.embedding_service.active_model,
        chromadb_count=container.embedding_service.count(),
        bm25_count=container.bm25_service.count(),
        cache_entries=container.cache.size(),
        last_sync_time=sync_state.get("last_sync_time"),
    )
