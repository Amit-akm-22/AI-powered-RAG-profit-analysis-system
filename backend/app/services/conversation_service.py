"""Session-based conversation memory and compact follow-up context tracking."""

from datetime import datetime, timezone
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import Settings
from app.models.schemas import ChatHistoryMessage, ChatHistoryResponse


class ConversationService:
    """Manages session-scoped chat history and structured follow-up query state."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._lock = threading.RLock()
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._load()

    @staticmethod
    def _atomic_write(path: Path, data: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=path.stem + "_", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except Exception:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def _load(self) -> None:
        with self._lock:
            path = self._settings.conversations_path
            if path.exists():
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        self._sessions = raw
                except Exception:
                    self._sessions = {}

    def _save(self) -> None:
        self._atomic_write(self._settings.conversations_path, self._sessions)

    def _ensure_session(self, session_id: str) -> Dict[str, Any]:
        if session_id not in self._sessions:
            self._sessions[session_id] = {
                "messages": [],
                "last_context": {
                    "last_parsed_query": None,
                    "last_applied_filters": {},
                    "last_operation": None,
                    "last_result_summary": None,
                    "last_record_ids": [],
                    "recent_periods": [],
                },
            }
        return self._sessions[session_id]

    def get_history(self, session_id: str = "default") -> ChatHistoryResponse:
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return ChatHistoryResponse(session_id=session_id, messages=[], last_context=None)
            messages = [ChatHistoryMessage(**m) for m in session.get("messages", [])]
            return ChatHistoryResponse(
                session_id=session_id,
                messages=messages,
                last_context=session.get("last_context"),
            )

    def get_last_context(self, session_id: str = "default") -> Dict[str, Any]:
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return {}
            return dict(session.get("last_context") or {})

    def get_compact_history(self, session_id: str = "default", limit: int = 4) -> List[Dict[str, str]]:
        """Return only the most recent compact user/assistant turns for LLM context."""
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return []
            msgs = session.get("messages", [])[-limit:]
            return [{"role": m["role"], "content": m["content"][:500]} for m in msgs]

    def append_turn(
        self,
        session_id: str,
        user_query: str,
        assistant_answer: str,
        *,
        assistant_metadata: Optional[Dict[str, Any]] = None,
        parsed_query: Optional[Dict[str, Any]] = None,
        applied_filters: Optional[Dict[str, Any]] = None,
        operation: Optional[str] = None,
        result_summary: Optional[str] = None,
        record_ids: Optional[List[str]] = None,
        period_slice: Optional[Dict[str, Any]] = None,
    ) -> None:
        with self._lock:
            session = self._ensure_session(session_id)
            now_iso = datetime.now(timezone.utc).isoformat()
            messages: List[Dict[str, Any]] = session["messages"]
            messages.append(
                ChatHistoryMessage(role="user", content=user_query, timestamp=now_iso).model_dump()
            )
            messages.append(
                ChatHistoryMessage(
                    role="assistant",
                    content=assistant_answer,
                    timestamp=now_iso,
                    metadata=assistant_metadata,
                ).model_dump()
            )

            max_msgs = self._settings.conversation_max_history * 2
            if len(messages) > max_msgs:
                session["messages"] = messages[-max_msgs:]

            ctx = session["last_context"]
            if parsed_query is not None:
                ctx["last_parsed_query"] = parsed_query
            if applied_filters is not None:
                ctx["last_applied_filters"] = applied_filters
            if operation is not None:
                ctx["last_operation"] = operation
            if result_summary is not None:
                ctx["last_result_summary"] = result_summary
            if record_ids is not None:
                ctx["last_record_ids"] = record_ids[:500]
            if period_slice is not None:
                recent: List[Dict[str, Any]] = list(ctx.get("recent_periods") or [])
                if not recent or recent[-1].get("label") != period_slice.get("label"):
                    recent.append(period_slice)
                ctx["recent_periods"] = recent[-4:]

            self._save()

    def clear_history(self, session_id: str = "default") -> bool:
        with self._lock:
            existed = session_id in self._sessions
            self._sessions.pop(session_id, None)
            self._save()
            return existed
