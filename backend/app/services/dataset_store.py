"""Atomic active dataset and Drive synchronization state persistence."""

import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import Settings
from app.models.records import ProfitRecord, ValidationReport


class DatasetStore:
    """Thread-safe atomic repository for active validated records and sync state."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._lock = threading.RLock()
        self._records: List[ProfitRecord] = []
        self._dataset_version: Optional[str] = None
        self._source_filename: str = settings.google_drive_filename
        self._worksheet: str = settings.google_drive_worksheet
        self._sync_state: Dict[str, Any] = {}
        self._load_from_disk()

    @staticmethod
    def _atomic_write_json(path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=path.stem + "_", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            os.replace(tmp_name, path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    @staticmethod
    def compute_dataset_version(records: List[ProfitRecord]) -> str:
        hasher = hashlib.sha256()
        for rec in records:
            hasher.update(rec.content_hash().encode("utf-8"))
        return hasher.hexdigest()[:16]

    def _load_from_disk(self) -> None:
        with self._lock:
            if self._settings.active_dataset_path.exists():
                try:
                    raw = json.loads(self._settings.active_dataset_path.read_text(encoding="utf-8"))
                    self._records = [ProfitRecord(**item) for item in raw.get("records", [])]
                    self._dataset_version = raw.get("dataset_version")
                    self._source_filename = raw.get("filename", self._settings.google_drive_filename)
                    self._worksheet = raw.get("worksheet", self._settings.google_drive_worksheet)
                except Exception:
                    self._records = []
                    self._dataset_version = None

            if self._settings.drive_sync_state_path.exists():
                try:
                    self._sync_state = json.loads(
                        self._settings.drive_sync_state_path.read_text(encoding="utf-8")
                    )
                except Exception:
                    self._sync_state = {}

    def has_data(self) -> bool:
        with self._lock:
            return len(self._records) > 0

    def get_records(self) -> List[ProfitRecord]:
        with self._lock:
            return list(self._records)

    def get_record_by_id(self, record_id: str) -> Optional[ProfitRecord]:
        target = record_id.strip().upper()
        with self._lock:
            for rec in self._records:
                if rec.record_id.upper() == target:
                    return rec
            return None

    def get_dataset_version(self) -> Optional[str]:
        with self._lock:
            return self._dataset_version

    def get_source_info(self) -> Dict[str, str]:
        with self._lock:
            return {
                "filename": self._source_filename,
                "worksheet": self._worksheet,
            }

    def get_date_bounds(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not self._records:
                return None
            dates = sorted(rec.date for rec in self._records)
            return {
                "min_date": dates[0],
                "max_date": dates[-1],
                "year": int(dates[0][:4]),
                "count": len(self._records),
            }

    def save_active_dataset(
        self,
        records: List[ProfitRecord],
        filename: str,
        worksheet: str,
    ) -> str:
        """Atomically persist newly validated dataset after indexing succeeds."""
        with self._lock:
            sorted_records = sorted(records, key=lambda r: (r.date, r.record_id))
            version = self.compute_dataset_version(sorted_records)
            payload = {
                "dataset_version": version,
                "filename": filename,
                "worksheet": worksheet,
                "record_count": len(sorted_records),
                "records": [r.model_dump() for r in sorted_records],
            }
            self._atomic_write_json(self._settings.active_dataset_path, payload)
            self._records = sorted_records
            self._dataset_version = version
            self._source_filename = filename
            self._worksheet = worksheet
            return version

    def get_sync_state(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._sync_state)

    def update_sync_state(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            merged = dict(self._sync_state)
            merged.update(updates)
            self._atomic_write_json(self._settings.drive_sync_state_path, merged)
            self._sync_state = merged
            return dict(merged)

    def get_last_validation_report(self) -> Optional[ValidationReport]:
        with self._lock:
            raw = self._sync_state.get("validation_report")
            if not raw:
                return None
            try:
                return ValidationReport(**raw)
            except Exception:
                return None
