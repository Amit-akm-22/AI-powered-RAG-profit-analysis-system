"""Shared Pytest fixtures using isolated temporary directories and deterministic embeddings."""

from pathlib import Path
from typing import List
import sys
import uuid

import chromadb
import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import Settings
from app.container import AppContainer
from app.models.records import ProfitRecord
from app.services.embedding_service import DeterministicHashEmbeddingFunction
from app.services.excel_processor import ExcelProcessor
from scripts.generate_sample_excel import create_profit_workbook


@pytest.fixture
def tmp_settings(tmp_path: Path) -> Settings:
    """Create isolated Settings pointing all storage into pytest tmp_path."""
    return Settings(
        app_env="test",
        groq_api_key="",
        google_client_id="test-client-id",
        google_client_secret="test-client-secret",
        google_drive_file_id="test-drive-file-id",
        data_dir=str(tmp_path / "data"),
        chroma_persist_dir=str(tmp_path / "chroma_db"),
        chroma_collection_name=f"profit_records_{uuid.uuid4().hex[:8]}",
        embedding_provider="deterministic_hash",
        query_parser_mode="hybrid",
        expected_dataset_year=2025,
        expected_currency="INR",
        expected_category="Sales",
        expected_record_count=365,
    )


@pytest.fixture
def sample_excel_path(tmp_path: Path) -> Path:
    """Generate a valid 365-row 2025 profit_data.xlsx workbook."""
    path = tmp_path / "profit_data.xlsx"
    return create_profit_workbook(path, days=365, year=2025)


@pytest.fixture
def sample_records(tmp_settings: Settings, sample_excel_path: Path) -> List[ProfitRecord]:
    """Load validated 365 ProfitRecord objects from the generated workbook."""
    processor = ExcelProcessor(tmp_settings)
    result = processor.process_file(sample_excel_path)
    assert not result.validation_report.has_critical_errors
    assert len(result.records) == 365
    return result.records


@pytest.fixture
def test_container(tmp_settings: Settings) -> AppContainer:
    """Create an isolated AppContainer with ephemeral ChromaDB and deterministic embeddings."""
    client = chromadb.EphemeralClient()
    return AppContainer(
        tmp_settings,
        chroma_client=client,
        embedding_function=DeterministicHashEmbeddingFunction(),
    )


@pytest.fixture
def populated_container(
    test_container: AppContainer,
    sample_records: List[ProfitRecord],
) -> AppContainer:
    """AppContainer pre-populated with all 365 validated 2025 records and indexes."""
    test_container.embedding_service.sync_records(sample_records)
    test_container.bm25_service.build_index(sample_records)
    test_container.dataset_store.save_active_dataset(
        sample_records,
        filename="profit_data.xlsx",
        worksheet="Profit Records",
    )
    return test_container
