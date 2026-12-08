"""Google Drive OAuth 2.0 integration and smart workbook synchronization service."""

from datetime import datetime, timezone
import io
import json
import logging
import os
from pathlib import Path
import secrets
import tempfile
import threading
from typing import Any, Callable, Dict, Optional

from cryptography.fernet import Fernet, InvalidToken
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload

from app.config import Settings
from app.models.schemas import (
    DriveConnectResponse,
    DriveDisconnectResponse,
    DriveStatusResponse,
    DriveSyncResponse,
)
from app.services.bm25_service import BM25Service
from app.services.dataset_store import DatasetStore
from app.services.embedding_service import EmbeddingService
from app.services.excel_processor import ExcelProcessor
from app.utils.cache import CalculationCache

logger = logging.getLogger(__name__)


class DriveSyncConflictError(RuntimeError):
    """Raised when a synchronization is already in progress."""


class DriveConfigurationError(RuntimeError):
    """Raised when Google OAuth or Drive file configuration is missing."""


class GoogleDriveService:
    """Handles secure backend-only OAuth 2.0 and smart Drive Excel synchronization."""

    def __init__(
        self,
        settings: Settings,
        dataset_store: DatasetStore,
        excel_processor: ExcelProcessor,
        embedding_service: EmbeddingService,
        bm25_service: BM25Service,
        cache: CalculationCache,
        *,
        drive_client_factory: Optional[Callable[[Credentials], Any]] = None,
    ) -> None:
        self._settings = settings
        self._dataset_store = dataset_store
        self._excel_processor = excel_processor
        self._embedding_service = embedding_service
        self._bm25_service = bm25_service
        self._cache = cache
        self._drive_client_factory = drive_client_factory
        self._sync_lock = threading.Lock()
        self._pending_states: Dict[str, str] = {}

    def _get_fernet(self) -> Optional[Fernet]:
        key = self._settings.token_encryption_key.strip()
        if not key:
            return None
        return Fernet(key.encode("utf-8"))

    def is_oauth_configured(self) -> bool:
        return bool(
            self._settings.google_client_id.strip()
            and self._settings.google_client_secret.strip()
            and "your_google_" not in self._settings.google_client_id.lower()
            and "your_google_" not in self._settings.google_client_secret.lower()
        )

    def is_file_id_configured(self) -> bool:
        fid = self._settings.google_drive_file_id.strip()
        return bool(fid and "your_google_drive_" not in fid.lower())

    def _client_config(self) -> Dict[str, Any]:
        return {
            "web": {
                "client_id": self._settings.google_client_id,
                "client_secret": self._settings.google_client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [self._settings.google_redirect_uri],
            }
        }

    def _build_oauth_flow(self, state: Optional[str] = None) -> Flow:
        flow = Flow.from_client_config(
            self._client_config(),
            scopes=self._settings.google_scopes_list,
            state=state,
        )
        flow.redirect_uri = self._settings.google_redirect_uri
        return flow

    def _save_credentials(self, creds: Credentials) -> None:
        token_payload = creds.to_json()
        fernet = self._get_fernet()
        content = fernet.encrypt(token_payload.encode("utf-8")).decode("utf-8") if fernet else token_payload
        path = self._settings.drive_token_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def _load_credentials(self) -> Optional[Credentials]:
        path = self._settings.drive_token_path
        if not path.exists():
            return None
        raw = path.read_text(encoding="utf-8")
        fernet = self._get_fernet()
        if fernet:
            try:
                raw = fernet.decrypt(raw.encode("utf-8")).decode("utf-8")
            except InvalidToken:
                logger.warning("Stored Drive token failed decryption; clearing stale token.")
                return None

        info = json.loads(raw)
        creds = Credentials.from_authorized_user_info(info, self._settings.google_scopes_list)
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(GoogleAuthRequest())
                self._save_credentials(creds)
            except RefreshError as exc:
                logger.warning("Failed to refresh Google Drive OAuth token; reconnection required: %s", exc)
                return None
        return creds

    def is_connected(self) -> bool:
        try:
            creds = self._load_credentials()
            return creds is not None and (creds.valid or bool(creds.refresh_token))
        except Exception:
            return False

    def initiate_connect(self) -> DriveConnectResponse:
        """Start Google OAuth 2.0 consent flow and return authorization URL."""
        if self.is_connected():
            return DriveConnectResponse(
                connected=True,
                message="Google Drive is already connected.",
            )
        if not self.is_oauth_configured():
            raise DriveConfigurationError(
                "Google OAuth credentials (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET) are not configured on the backend."
            )

        state = secrets.token_urlsafe(32)
        flow = self._build_oauth_flow(state=state)
        auth_url, created_state = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            prompt="consent",
        )
        self._pending_states[created_state] = datetime.now(timezone.utc).isoformat()
        return DriveConnectResponse(
            connected=False,
            auth_url=auth_url,
            state=created_state,
            message="Authorize Google Drive access using the provided URL.",
        )

    def handle_oauth_callback(self, code: str, state: Optional[str]) -> DriveConnectResponse:
        """Exchange OAuth authorization code for backend-only tokens."""
        if not self.is_oauth_configured():
            raise DriveConfigurationError("Google OAuth credentials are not configured.")
        if state and self._pending_states and state not in self._pending_states:
            raise ValueError("Invalid or expired OAuth state parameter.")
        if state:
            self._pending_states.pop(state, None)

        flow = self._build_oauth_flow(state=state)
        flow.fetch_token(code=code)
        creds = flow.credentials
        self._save_credentials(creds)

        logger.info("Google Drive OAuth 2.0 connection established cleanly.")
        return DriveConnectResponse(
            connected=True,
            message="Google Drive connected successfully.",
        )

    def disconnect(self) -> DriveDisconnectResponse:
        """Remove stored Google OAuth credentials from the backend."""
        path = self._settings.drive_token_path
        if path.exists():
            path.unlink()
        self._pending_states.clear()
        logger.info("Google Drive disconnected; backend OAuth credentials removed.")
        return DriveDisconnectResponse(
            connected=False,
            message="Google Drive disconnected. Cached active dataset remains available until next sync.",
        )

    def _build_drive_client(self, creds: Credentials) -> Any:
        if self._drive_client_factory is not None:
            return self._drive_client_factory(creds)
        return build("drive", "v3", credentials=creds, cache_discovery=False)

    def _download_drive_file(self, service: Any, file_id: str, target_path: Path) -> None:
        request = service.files().get_media(fileId=file_id, supportsAllDrives=True)
        with io.FileIO(str(target_path), mode="wb") as file_handle:
            downloader = MediaIoBaseDownload(file_handle, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()

    def sync_now(self, *, force: bool = False) -> DriveSyncResponse:
        """Execute smart Drive synchronization with metadata diffing and atomic swap."""
        if not self._sync_lock.acquire(blocking=False):
            raise DriveSyncConflictError("A Google Drive synchronization is already in progress.")

        now_iso = datetime.now(timezone.utc).isoformat()
        try:
            creds = self._load_credentials()
            if creds is None or (not creds.valid and not creds.refresh_token):
                return DriveSyncResponse(
                    success=False,
                    sync_status="not_connected",
                    preserved_previous_dataset=self._dataset_store.has_data(),
                    filename=self._settings.google_drive_filename,
                    worksheet=self._settings.google_drive_worksheet,
                    message="Google Drive is not connected. Please authorize Google Drive first.",
                )

            if not self.is_file_id_configured():
                raise DriveConfigurationError(
                    "GOOGLE_DRIVE_FILE_ID is not configured in backend environment variables."
                )

            file_id = self._settings.google_drive_file_id.strip()
            drive_service = self._build_drive_client(creds)

            try:
                metadata = (
                    drive_service.files()
                    .get(
                        fileId=file_id,
                        fields="id,name,mimeType,modifiedTime,md5Checksum,version,size,headRevisionId",
                        supportsAllDrives=True,
                    )
                    .execute()
                )
            except HttpError as exc:
                status_code = getattr(getattr(exc, "resp", None), "status", None)
                reason = exc._get_reason() if hasattr(exc, "_get_reason") else str(exc)
                err_msg = f"Google Drive API error (HTTP {status_code}): {reason}"
                logger.error(
                    "Google Drive metadata fetch failed",
                    extra={"extra_data": {"file_id": file_id, "http_status": status_code, "reason": reason}},
                )
                self._dataset_store.update_sync_state(
                    {
                        "last_checked_time": now_iso,
                        "sync_status": "error",
                        "last_error": err_msg,
                    }
                )
                return DriveSyncResponse(
                    success=False,
                    sync_status="error",
                    preserved_previous_dataset=self._dataset_store.has_data(),
                    drive_file_id=file_id,
                    filename=self._settings.google_drive_filename,
                    worksheet=self._settings.google_drive_worksheet,
                    message=err_msg,
                )

            remote_name = metadata.get("name") or self._settings.google_drive_filename
            remote_modified = metadata.get("modifiedTime")
            remote_version = str(metadata.get("version")) if metadata.get("version") is not None else None
            remote_md5 = metadata.get("md5Checksum")
            remote_head_rev = metadata.get("headRevisionId")
            mime_type = metadata.get("mimeType", "")

            if mime_type == "application/vnd.google-apps.spreadsheet":
                return DriveSyncResponse(
                    success=False,
                    sync_status="error",
                    preserved_previous_dataset=self._dataset_store.has_data(),
                    drive_file_id=file_id,
                    filename=remote_name,
                    worksheet=self._settings.google_drive_worksheet,
                    message=(
                        "Target file is a native Google Sheet rather than an uploaded .xlsx workbook. "
                        "Please upload profit_data.xlsx as an Excel file."
                    ),
                )

            prev_state = self._dataset_store.get_sync_state()
            same_file = prev_state.get("drive_file_id") == file_id
            same_modified = remote_modified and prev_state.get("drive_modified_time") == remote_modified
            same_version = (
                (remote_version is None and prev_state.get("drive_version") is None)
                or (remote_version is not None and prev_state.get("drive_version") == remote_version)
            )
            same_md5 = (
                (remote_md5 is None and prev_state.get("drive_md5") is None)
                or (remote_md5 is not None and prev_state.get("drive_md5") == remote_md5)
            )
            same_rev = (
                (remote_head_rev is None and prev_state.get("drive_head_revision") is None)
                or (remote_head_rev is not None and prev_state.get("drive_head_revision") == remote_head_rev)
            )

            has_valid_active = (
                self._dataset_store.has_data()
                and self._embedding_service.count() > 0
                and self._bm25_service.count() > 0
            )

            if (
                not force
                and has_valid_active
                and same_file
                and same_modified
                and same_version
                and same_md5
                and same_rev
            ):
                self._dataset_store.update_sync_state(
                    {
                        "last_checked_time": now_iso,
                        "sync_status": "unchanged",
                        "last_error": None,
                    }
                )
                return DriveSyncResponse(
                    success=True,
                    sync_status="unchanged",
                    downloaded=False,
                    preserved_previous_dataset=True,
                    filename=remote_name,
                    worksheet=self._settings.google_drive_worksheet,
                    drive_file_id=file_id,
                    drive_modified_time=remote_modified,
                    drive_version=remote_version,
                    last_sync_time=prev_state.get("last_sync_time"),
                    validation_status=prev_state.get("validation_status", "valid"),
                    imported_records=len(self._dataset_store.get_records()),
                    rejected_records=prev_state.get("rejected_records", 0),
                    embedded_records_updated=0,
                    validation_report=self._dataset_store.get_last_validation_report(),
                    message="Excel workbook has not changed on Google Drive. Existing dataset and indexes preserved.",
                )

            # Download to isolated temp directory so active dataset is never touched mid-flight
            with tempfile.TemporaryDirectory(prefix="profit_drive_sync_") as tmp_dir:
                tmp_file = Path(tmp_dir) / remote_name
                self._download_drive_file(drive_service, file_id, tmp_file)

                processing = self._excel_processor.process_file(
                    tmp_file,
                    filename=remote_name,
                    worksheet_name=self._settings.google_drive_worksheet,
                )
                report = processing.validation_report

                if report.has_critical_errors or not processing.records:
                    self._dataset_store.update_sync_state(
                        {
                            "last_checked_time": now_iso,
                            "sync_status": "validation_failed",
                            "validation_status": "failed",
                            "rejected_records": report.rejected_records_count,
                            "validation_report": report.model_dump(),
                        }
                    )
                    return DriveSyncResponse(
                        success=False,
                        sync_status="validation_failed",
                        downloaded=True,
                        preserved_previous_dataset=self._dataset_store.has_data(),
                        filename=remote_name,
                        worksheet=self._settings.google_drive_worksheet,
                        drive_file_id=file_id,
                        drive_modified_time=remote_modified,
                        drive_version=remote_version,
                        last_sync_time=prev_state.get("last_sync_time"),
                        validation_status="failed",
                        imported_records=0,
                        rejected_records=report.rejected_records_count,
                        embedded_records_updated=0,
                        validation_report=report,
                        message=(
                            f"Validation failed with {report.critical_error_count} critical error(s). "
                            "Previous valid dataset and search indexes were preserved."
                        ),
                    )

                # Update search indexes before committing active dataset
                embedded_updated = self._embedding_service.sync_records(processing.records)
                self._bm25_service.build_index(processing.records)

                dataset_version = self._dataset_store.save_active_dataset(
                    processing.records,
                    filename=remote_name,
                    worksheet=self._settings.google_drive_worksheet,
                )
                self._cache.clear()

                self._dataset_store.update_sync_state(
                    {
                        "drive_file_id": file_id,
                        "filename": remote_name,
                        "worksheet": self._settings.google_drive_worksheet,
                        "drive_modified_time": remote_modified,
                        "drive_version": remote_version,
                        "drive_md5": remote_md5,
                        "drive_head_revision": remote_head_rev,
                        "dataset_version": dataset_version,
                        "last_sync_time": now_iso,
                        "last_checked_time": now_iso,
                        "sync_status": "synced",
                        "validation_status": report.status,
                        "imported_records": len(processing.records),
                        "rejected_records": report.rejected_records_count,
                        "last_error": None,
                        "validation_report": report.model_dump(),
                    }
                )

                return DriveSyncResponse(
                    success=True,
                    sync_status="synced",
                    downloaded=True,
                    preserved_previous_dataset=False,
                    filename=remote_name,
                    worksheet=self._settings.google_drive_worksheet,
                    drive_file_id=file_id,
                    drive_modified_time=remote_modified,
                    drive_version=remote_version,
                    last_sync_time=now_iso,
                    validation_status=report.status,
                    imported_records=len(processing.records),
                    rejected_records=report.rejected_records_count,
                    embedded_records_updated=embedded_updated,
                    validation_report=report,
                    message=(
                        f"Synchronized {len(processing.records)} validated records from '{remote_name}' "
                        f"({embedded_updated} embedding update(s))."
                    ),
                )
        finally:
            self._sync_lock.release()

    def get_status(self) -> DriveStatusResponse:
        state = self._dataset_store.get_sync_state()
        source = self._dataset_store.get_source_info()
        return DriveStatusResponse(
            connected=self.is_connected(),
            oauth_configured=self.is_oauth_configured(),
            drive_file_id_configured=self.is_file_id_configured(),
            filename=state.get("filename") or source.get("filename") or self._settings.google_drive_filename,
            worksheet=state.get("worksheet") or source.get("worksheet") or self._settings.google_drive_worksheet,
            drive_file_id=state.get("drive_file_id") or (
                self._settings.google_drive_file_id if self.is_file_id_configured() else None
            ),
            last_sync_time=state.get("last_sync_time"),
            last_checked_time=state.get("last_checked_time"),
            sync_status=state.get("sync_status", "never_synced"),
            validation_status=state.get("validation_status", "not_synced"),
            dataset_version=self._dataset_store.get_dataset_version(),
            drive_modified_time=state.get("drive_modified_time"),
            drive_version=state.get("drive_version"),
            imported_records=len(self._dataset_store.get_records()),
            rejected_records=state.get("rejected_records", 0),
            sync_in_progress=self._sync_lock.locked(),
            last_error=state.get("last_error"),
            validation_report=self._dataset_store.get_last_validation_report(),
        )
