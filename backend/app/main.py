"""FastAPI entrypoint for the AI-Powered RAG Profit Analysis Platform."""

from contextlib import asynccontextmanager
import logging
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import analytics, chat, documents, drive, system
from app.config import Settings, get_settings
from app.container import AppContainer
from app.models.schemas import ErrorResponse
from app.utils.logging_config import configure_logging, redact_secrets

logger = logging.getLogger(__name__)


def create_app(
    settings: Optional[Settings] = None,
    *,
    container: Optional[AppContainer] = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        if container is not None:
            app_instance.state.container = container
        elif not getattr(app_instance.state, "container", None):
            app_instance.state.container = AppContainer(cfg)
        logger.info("Application container initialized", extra={"extra_data": {"env": cfg.app_env}})
        yield
        logger.info("Application shutting down")

    app = FastAPI(
        title=cfg.app_name,
        version="1.0.0",
        description="Production-grade Hybrid RAG, LangGraph, and Excel Profit Analysis API.",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # Eagerly attach injected container for synchronous TestClient usage too
    if container is not None:
        app.state.container = container

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "Accept"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                error="HTTP Error",
                detail=redact_secrets(str(exc.detail)),
                code=f"HTTP_{exc.status_code}",
            ).model_dump(),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=ErrorResponse(
                error="Request Validation Error",
                detail=redact_secrets(str(exc.errors())),
                code="VALIDATION_ERROR",
            ).model_dump(),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception")
        return JSONResponse(
            status_code=500,
            content=ErrorResponse(
                error="Internal Server Error",
                detail="An unexpected server error occurred. Please check server logs.",
                code="INTERNAL_ERROR",
            ).model_dump(),
        )

    @app.get("/", tags=["System"])
    async def root() -> dict:
        return {
            "status": "ok",
            "service": cfg.app_name,
            "health": "/api/health",
            "docs": "/docs",
        }

    app.include_router(drive.router)
    app.include_router(chat.router)
    app.include_router(documents.router)
    app.include_router(analytics.router)
    app.include_router(system.router)

    return app


app = create_app()
