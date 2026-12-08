"""Structured logging configuration with credential redaction."""

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict


SECRET_PATTERNS = [
    re.compile(r"(gsk_[A-Za-z0-9_-]{8,})"),
    re.compile(r"(ya29\.[A-Za-z0-9._-]+)"),
    re.compile(r'("?(?:access_token|refresh_token|client_secret|api_key)"?\s*[:=]\s*"?)([^"\s,}]+)', re.IGNORECASE),
]


def redact_secrets(message: str) -> str:
    """Redact API keys, OAuth tokens, and secrets from log strings."""
    redacted = message
    for pattern in SECRET_PATTERNS:
        if pattern.groups == 2:
            redacted = pattern.sub(r"\1[REDACTED]", redacted)
        else:
            redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line structured JSON with secret redaction."""

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        if hasattr(record, "extra_data") and isinstance(record.extra_data, dict):
            safe_extra = {
                k: redact_secrets(str(v)) if isinstance(v, str) else v
                for k, v in record.extra_data.items()
            }
            payload["context"] = safe_extra
        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    """Configure root and application loggers."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(StructuredJsonFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(numeric_level)

    # Suppress overly verbose third-party access/token logs
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("chromadb").setLevel(logging.WARNING)
    logging.getLogger("googleapiclient.discovery_cache").setLevel(logging.ERROR)
