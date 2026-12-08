"""Integration tests for FastAPI endpoints and Google Drive smart synchronization."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from google.oauth2.credentials import Credentials
import openpyxl

from app.config import Settings
from app.container import AppContainer
from app.main import create_app
from app.services.embedding_service import DeterministicHashEmbeddingFunction
import chromadb


class FakeMediaRequest:
    def __init__(self, data: bytes) -> None:
        self._data = data
        self._pos = 0

    def read_chunk(self, chunk_size: int) -> bytes:
        chunk = self._data[self._pos : self._pos + chunk_size]
        self._pos += len(chunk)
        return chunk


class FakeDriveFilesResource:
    def __init__(self, state: dict) -> None:
        self._state = state

    def get(self, fileId: str, fields: str = "", **kwargs):
        state = self._state

        class _Exec:
            def execute(self_inner):
                return dict(state["metadata"])

        return _Exec()

    def get_media(self, fileId: str, **kwargs):
        return FakeMediaRequest(self._state["file_bytes"])


class FakeDriveService:
    def __init__(self, state: dict) -> None:
        self._state = state

    def files(self):
        return FakeDriveFilesResource(self._state)


class FakeMediaDownloader:
    """Drop-in replacement for MediaIoBaseDownload in tests."""

    def __init__(self, fd, request):
        self._fd = fd
        self._req = request

    def next_chunk(self):
        data = self._req._data
        self._fd.write(data)
        self._fd.flush()
        return None, True


def _write_invalid_excel(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Profit Records"
    ws.append(["Record ID", "Date", "Day", "Month", "Month Number", "Profit", "Currency", "Category"])
    ws.append(["PROFIT-001", "2025-01-01", "Friday", "January", 1, "bad", "INR", "Sales"])
    wb.save(path)
    wb.close()
    return path


def test_google_drive_smart_sync_and_validation_preservation(
    tmp_settings: Settings,
    sample_excel_path: Path,
    tmp_path: Path,
    monkeypatch,
) -> None:
    import app.services.google_drive as gd_mod

    monkeypatch.setattr(gd_mod, "MediaIoBaseDownload", FakeMediaDownloader)

    drive_state = {
        "metadata": {
            "id": "test-drive-file-id",
            "name": "profit_data.xlsx",
            "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "modifiedTime": "2025-12-31T10:00:00Z",
            "version": "1",
            "md5Checksum": "abc123",
            "headRevisionId": "rev-1",
        },
        "file_bytes": sample_excel_path.read_bytes(),
    }

    container = AppContainer(
        tmp_settings,
        chroma_client=chromadb.EphemeralClient(),
        embedding_function=DeterministicHashEmbeddingFunction(),
        drive_client_factory=lambda _creds: FakeDriveService(drive_state),
    )
    # Persist backend-only valid Credentials so Drive appears connected
    creds = Credentials(
        token="fake-access-token",
        refresh_token="fake-refresh-token",
        token_uri="https://oauth2.googleapis.com/token",
        client_id="test-client-id",
        client_secret="test-client-secret",
        expiry=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1),
    )
    container.google_drive_service._save_credentials(creds)

    app = create_app(tmp_settings, container=container)
    client = TestClient(app)

    # Ensure tokens are NEVER exposed in status API
    status_resp = client.get("/api/drive/status")
    assert status_resp.status_code == 200
    assert "fake-access-token" not in status_resp.text
    assert "test-client-secret" not in status_resp.text

    # 1. Initial sync downloads & imports 365 records
    sync1 = client.post("/api/drive/sync")
    assert sync1.status_code == 200
    body1 = sync1.json()
    assert body1["sync_status"] == "synced"
    assert body1["downloaded"] is True
    assert body1["imported_records"] == 365
    assert body1["embedded_records_updated"] == 365

    # 2. Second sync with identical Drive metadata avoids download
    sync2 = client.post("/api/drive/sync")
    assert sync2.status_code == 200
    body2 = sync2.json()
    assert body2["sync_status"] == "unchanged"
    assert body2["downloaded"] is False
    assert body2["embedded_records_updated"] == 0

    # 3. Updated file with critical validation errors preserves valid 365-record dataset
    invalid_path = _write_invalid_excel(tmp_path / "broken_profit_data.xlsx")
    drive_state["metadata"]["modifiedTime"] = "2026-01-02T10:00:00Z"
    drive_state["metadata"]["version"] = "2"
    drive_state["metadata"]["md5Checksum"] = "broken999"
    drive_state["file_bytes"] = invalid_path.read_bytes()

    sync3 = client.post("/api/drive/sync")
    assert sync3.status_code == 200
    body3 = sync3.json()
    assert body3["sync_status"] == "validation_failed"
    assert body3["preserved_previous_dataset"] is True
    assert body3["validation_report"]["critical_error_count"] >= 2

    # Confirm active dataset still has all 365 valid records intact!
    summary = client.get("/api/analytics/summary").json()
    assert summary["total_records"] == 365
    assert summary["total_profit"] == 66795

    # 4. Disconnect Drive clears credentials without deleting cached dataset
    disc = client.post("/api/drive/disconnect")
    assert disc.status_code == 200
    assert disc.json()["connected"] is False
    assert client.get("/api/drive/status").json()["connected"] is False
    assert client.get("/api/analytics/summary").json()["total_records"] == 365


def test_full_api_endpoints_workflow(tmp_settings: Settings, populated_container: AppContainer) -> None:
    app = create_app(tmp_settings, container=populated_container)
    client = TestClient(app)

    assert client.get("/api/health").json()["status"] == "ok"
    sys_status = client.get("/api/system/status").json()
    assert sys_status["dataset_loaded"] is True
    assert sys_status["record_count"] == 365

    # Analytics endpoints
    assert client.get("/api/analytics/summary").json()["total_profit"] == 66795
    assert len(client.get("/api/analytics/monthly").json()["items"]) == 12
    assert len(client.get("/api/analytics/daily").json()["items"]) == 365
    assert len(client.get("/api/analytics/weekday").json()["items"]) == 7
    assert client.get("/api/analytics/category").json()["items"][0]["category"] == "Sales"

    # Documents endpoints
    docs = client.get("/api/documents?month=January&weekday=Thursday&page_size=10").json()
    assert docs["total"] == 5
    rec = client.get("/api/documents/PROFIT-002").json()
    assert rec["date"] == "2025-01-02"
    search = client.get("/api/documents/search?query=PROFIT-002").json()
    assert search["hybrid_count"] > 0

    # Chat & history endpoints
    chat_res = client.post(
        "/api/chat",
        json={"query": "What is the total profit in January?", "session_id": "api-test"},
    ).json()
    assert chat_res["calculation_result"]["result"] == 496

    history = client.get("/api/chat/history?session_id=api-test").json()
    assert len(history["messages"]) == 2

    cleared = client.delete("/api/chat/history?session_id=api-test").json()
    assert cleared["cleared"] is True
    assert len(client.get("/api/chat/history?session_id=api-test").json()["messages"]) == 0
