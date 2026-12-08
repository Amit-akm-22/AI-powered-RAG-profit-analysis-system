"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed application settings backed by environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "AI-Powered RAG Profit Analysis Platform"
    app_env: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    frontend_url: str = "http://localhost:5173"

    # Groq LLM
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_parser_model: str = "openai/gpt-oss-120b"
    groq_temperature: float = 0.0
    groq_timeout_seconds: int = 30
    query_parser_mode: str = "hybrid"

    # Google Drive OAuth 2.0
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/drive/callback"
    google_drive_file_id: str = ""
    google_drive_filename: str = "profit_data.xlsx"
    google_drive_worksheet: str = "Profit Records"
    google_drive_scopes: str = "https://www.googleapis.com/auth/drive.readonly"
    token_encryption_key: str = ""

    # Excel expectations
    expected_dataset_year: int = 2025
    expected_currency: str = "INR"
    expected_category: str = "Sales"
    expected_record_count: int = 365

    # Storage & ChromaDB
    data_dir: str = str(BACKEND_DIR / "data")
    chroma_persist_dir: str = str(BACKEND_DIR / "chroma_db")
    chroma_collection_name: str = "profit_records"
    embedding_provider: str = "auto"
    ollama_base_url: str = "http://localhost:11434"
    embedding_model: str = "nomic-embed-text"
    st_model: str = "all-mpnet-base-v2"
    embedding_dimension: int = Field(default=768, ge=64, le=4096)

    @property
    def embedding_model_name(self) -> str:
        provider = self.embedding_provider.strip().lower()
        if provider == "ollama":
            return self.embedding_model
        if provider in ("sentence_transformer", "sentence_transformers", "huggingface"):
            return self.st_model
        if provider == "chromadb_default":
            return "all-MiniLM-L6-v2"
        return self.embedding_model

    # Hybrid Search & RRF
    semantic_weight: float = Field(default=0.5, ge=0.0, le=10.0)
    bm25_weight: float = Field(default=0.5, ge=0.0, le=10.0)
    rrf_k: int = Field(default=60, ge=1)
    semantic_top_k: int = Field(default=15, ge=1, le=200)
    bm25_top_k: int = Field(default=15, ge=1, le=200)
    hybrid_top_k: int = Field(default=15, ge=1, le=200)

    # Conversation & Caching
    conversation_max_history: int = Field(default=12, ge=1, le=100)
    calculation_cache_ttl_seconds: int = Field(default=3600, ge=0)

    @field_validator("data_dir", "chroma_persist_dir", mode="before")
    @classmethod
    def _resolve_relative_path(cls, value: str) -> str:
        path = Path(value)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        return str(path)

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def google_scopes_list(self) -> List[str]:
        return [s.strip() for s in self.google_drive_scopes.split(",") if s.strip()]

    @property
    def data_path(self) -> Path:
        path = Path(self.data_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def chroma_path(self) -> Path:
        path = Path(self.chroma_persist_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def drive_token_path(self) -> Path:
        return self.data_path / "drive_token.json"

    @property
    def drive_sync_state_path(self) -> Path:
        return self.data_path / "drive_sync_state.json"

    @property
    def active_dataset_path(self) -> Path:
        return self.data_path / "active_dataset.json"

    @property
    def conversations_path(self) -> Path:
        return self.data_path / "conversations.json"


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
