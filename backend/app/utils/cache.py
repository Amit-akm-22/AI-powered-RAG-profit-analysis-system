"""Thread-safe TTL cache keyed by dataset version for deterministic calculations."""

import hashlib
import json
import threading
import time
from typing import Any, Dict, Optional, Tuple


class CalculationCache:
    """In-memory TTL cache invalidated automatically when dataset_version changes."""

    def __init__(self, ttl_seconds: int = 3600) -> None:
        self._ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._store: Dict[str, Tuple[float, Any]] = {}

    @staticmethod
    def build_key(dataset_version: str, payload: Dict[str, Any]) -> str:
        serialized = json.dumps(
            {"dataset_version": dataset_version, "payload": payload},
            sort_keys=True,
            default=str,
        )
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    def get(self, key: str) -> Optional[Any]:
        if self._ttl_seconds <= 0:
            return None
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            expires_at, value = entry
            if now >= expires_at:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any) -> None:
        if self._ttl_seconds <= 0:
            return
        expires_at = time.monotonic() + self._ttl_seconds
        with self._lock:
            self._store[key] = (expires_at, value)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def size(self) -> int:
        now = time.monotonic()
        with self._lock:
            expired = [k for k, (exp, _) in self._store.items() if now >= exp]
            for k in expired:
                self._store.pop(k, None)
            return len(self._store)
