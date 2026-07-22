"""SQLite-backed persistent sessions for CodeAegis.

The storage layer is deliberately independent from an agent runtime.  It stores
OpenAI-compatible message dictionaries losslessly as JSON while also projecting
tool calls and approval decisions into queryable tables for audit/TUI consumers.
"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence


SCHEMA_VERSION = 1
_SENSITIVE_KEYS = {"api_key", "authorization", "password", "secret", "token"}


class SessionNotFoundError(LookupError):
    """Raised when a session id or id prefix does not exist."""


class AmbiguousSessionError(LookupError):
    """Raised when a session id prefix resolves to more than one session."""


@dataclass(frozen=True)
class SessionSummary:
    """Compact session metadata returned by query operations."""

    id: str
    title: str
    mode: str
    project_root: str
    created_at: str
    updated_at: str
    message_count: int


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_dumps(value: Any) -> str:
    """Serialize provider payloads without dropping non-standard scalar values."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def _display_content(content: Any) -> str | None:
    if content is None:
        return None
    if isinstance(content, str):
        return content
    return _json_dumps(content)


def _redact_arguments(arguments: Mapping[str, Any]) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    for key, value in arguments.items():
        if str(key).lower() in _SENSITIVE_KEYS:
            safe[str(key)] = "***REDACTED***"
        else:
            text = str(value)
            safe[str(key)] = text[:500] + "..." if len(text) > 500 else text
    return safe


def default_database_path(project_root: str | Path | None = None) -> Path:
    """Return the per-project CodeAegis database path."""
    if project_root is None:
        from myagent.config import get_settings

        project_root = get_settings().project_root
    return Path(project_root).expanduser().resolve() / ".codeaegis" / "sessions.db"


class SessionStore:
    """Persistent conversation, tool trace, and approval repository."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        project_root: str | Path | None = None,
    ) -> None:
        if project_root is None:
            if db_path is None:
                from myagent.config import get_settings

                project_root = get_settings().project_root
            else:
                resolved_db = Path(db_path).expanduser().resolve()
                project_root = (
                    resolved_db.parent.parent
                    if resolved_db.parent.name == ".codeaegis"
                    else Path.cwd()
                )
        self.project_root = Path(project_root).expanduser().resolve()
        self.db_path = (
            Path(db_path).expanduser().resolve()
            if db_path is not None
            else default_database_path(self.project_root)
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            existing_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if existing_version > SCHEMA_VERSION:
                raise RuntimeError(
                    f"会话数据库版本 {existing_version} 高于当前支持版本 "
                    f"{SCHEMA_VERSION}"
                )
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'chat',
                    project_root TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT,
                    tool_call_id TEXT,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE,
                    UNIQUE (session_id, sequence)
                );

                CREATE TABLE IF NOT EXISTS tool_traces (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    tool_call_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    arguments_json TEXT NOT NULL DEFAULT '{}',
                    result TEXT,
                    status TEXT NOT NULL DEFAULT 'requested',
                    created_at TEXT NOT NULL,
                    completed_at TEXT,
                    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE,
                    UNIQUE (session_id, tool_call_id)
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    tool_name TEXT NOT NULL,
                    arguments_json TEXT NOT NULL DEFAULT '{}',
                    status TEXT NOT NULL,
                    detail TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE SET NULL
                );

                CREATE INDEX IF NOT EXISTS idx_sessions_updated
                    ON sessions(updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_messages_session_sequence
                    ON messages(session_id, sequence);
                CREATE INDEX IF NOT EXISTS idx_traces_session
                    ON tool_traces(session_id, id);
                CREATE INDEX IF NOT EXISTS idx_approvals_session
                    ON approvals(session_id, id);
                """
            )
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def create_session(
        self,
        title: str | None = None,
        *,
        mode: str = "chat",
        metadata: Mapping[str, Any] | None = None,
    ) -> str:
        """Create a session and return its short, user-facing id."""
        session_id = uuid.uuid4().hex[:12]
        clean_title = re.sub(r"\s+", " ", title or "新会话").strip()[:120] or "新会话"
        now = _utc_now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO sessions (
                    id, title, mode, project_root, metadata_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    clean_title,
                    mode,
                    str(self.project_root),
                    _json_dumps(dict(metadata or {})),
                    now,
                    now,
                ),
            )
        return session_id

    def resolve_session_id(self, session_id_or_prefix: str) -> str:
        """Resolve an exact id or an unambiguous prefix to a full session id."""
        query = session_id_or_prefix.strip()
        if not query:
            raise SessionNotFoundError("会话 ID 不能为空")
        if re.fullmatch(r"[0-9a-fA-F]{1,12}", query) is None:
            raise SessionNotFoundError(f"无效的会话 ID: {query}")
        query = query.lower()

        with self._connect() as connection:
            exact = connection.execute(
                "SELECT id FROM sessions WHERE id = ?", (query,)
            ).fetchone()
            if exact:
                return str(exact["id"])

            matches = connection.execute(
                "SELECT id FROM sessions WHERE id LIKE ? ORDER BY updated_at DESC LIMIT 2",
                (query + "%",),
            ).fetchall()

        if not matches:
            raise SessionNotFoundError(f"未找到会话: {query}")
        if len(matches) > 1:
            raise AmbiguousSessionError(f"会话 ID 前缀不唯一: {query}")
        return str(matches[0]["id"])

    def get_session(self, session_id_or_prefix: str) -> SessionSummary:
        session_id = self.resolve_session_id(session_id_or_prefix)
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT s.*, COUNT(m.id) AS message_count
                FROM sessions AS s
                LEFT JOIN messages AS m ON m.session_id = s.id
                WHERE s.id = ?
                GROUP BY s.id
                """,
                (session_id,),
            ).fetchone()
        if row is None:  # Defensive against an external concurrent delete.
            raise SessionNotFoundError(f"未找到会话: {session_id}")
        return self._summary_from_row(row)

    def list_sessions(self, limit: int = 20) -> list[SessionSummary]:
        """Return the most recently updated sessions first."""
        safe_limit = max(1, min(int(limit), 200))
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT s.*, COUNT(m.id) AS message_count
                FROM sessions AS s
                LEFT JOIN messages AS m ON m.session_id = s.id
                GROUP BY s.id
                ORDER BY s.updated_at DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [self._summary_from_row(row) for row in rows]

    @staticmethod
    def _summary_from_row(row: sqlite3.Row) -> SessionSummary:
        return SessionSummary(
            id=str(row["id"]),
            title=str(row["title"]),
            mode=str(row["mode"]),
            project_root=str(row["project_root"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
            message_count=int(row["message_count"]),
        )

    def load_history(self, session_id_or_prefix: str) -> list[dict[str, Any]]:
        """Load provider-ready messages in their original order."""
        session_id = self.resolve_session_id(session_id_or_prefix)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT payload_json FROM messages
                WHERE session_id = ? ORDER BY sequence ASC
                """,
                (session_id,),
            ).fetchall()
        return [json.loads(str(row["payload_json"])) for row in rows]

    def sync_history(
        self,
        session_id_or_prefix: str,
        history: Sequence[Mapping[str, Any]],
    ) -> int:
        """Append the not-yet-persisted suffix of an in-memory history.

        Returns the number of newly inserted messages.  A shorter history is
        rejected to guard against accidentally truncating persisted data; use
        :meth:`clear_history` for an intentional reset.
        """
        session_id = self.resolve_session_id(session_id_or_prefix)
        with self._connect() as connection:
            stored_count = int(
                connection.execute(
                    "SELECT COUNT(*) FROM messages WHERE session_id = ?",
                    (session_id,),
                ).fetchone()[0]
            )
            if len(history) < stored_count:
                raise ValueError(
                    "内存历史短于已持久化历史；如需清空，请调用 clear_history()"
                )

            new_messages = history[stored_count:]
            for offset, message in enumerate(new_messages, start=stored_count):
                payload = dict(message)
                now = _utc_now()
                connection.execute(
                    """
                    INSERT INTO messages (
                        session_id, sequence, role, content, tool_call_id,
                        payload_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        session_id,
                        offset,
                        str(payload.get("role", "unknown")),
                        _display_content(payload.get("content")),
                        payload.get("tool_call_id"),
                        _json_dumps(payload),
                        now,
                    ),
                )
                self._project_tool_trace(connection, session_id, payload, now)

            if new_messages:
                connection.execute(
                    "UPDATE sessions SET updated_at = ? WHERE id = ?",
                    (_utc_now(), session_id),
                )
        return len(new_messages)

    @staticmethod
    def _project_tool_trace(
        connection: sqlite3.Connection,
        session_id: str,
        message: Mapping[str, Any],
        timestamp: str,
    ) -> None:
        if message.get("role") == "assistant":
            for tool_call in message.get("tool_calls") or []:
                if not isinstance(tool_call, Mapping):
                    continue
                call_id = str(tool_call.get("id", "")).strip()
                function = tool_call.get("function") or {}
                if not call_id or not isinstance(function, Mapping):
                    continue
                connection.execute(
                    """
                    INSERT INTO tool_traces (
                        session_id, tool_call_id, tool_name, arguments_json,
                        status, created_at
                    ) VALUES (?, ?, ?, ?, 'requested', ?)
                    ON CONFLICT(session_id, tool_call_id) DO UPDATE SET
                        tool_name = excluded.tool_name,
                        arguments_json = excluded.arguments_json
                    """,
                    (
                        session_id,
                        call_id,
                        str(function.get("name", "unknown")),
                        str(function.get("arguments", "{}")),
                        timestamp,
                    ),
                )

        if message.get("role") == "tool":
            call_id = str(message.get("tool_call_id", "")).strip()
            if not call_id:
                return
            result = _display_content(message.get("content")) or ""
            status = "error" if result.startswith("[错误]") else "completed"
            cursor = connection.execute(
                """
                UPDATE tool_traces
                SET result = ?, status = ?, completed_at = ?
                WHERE session_id = ? AND tool_call_id = ?
                """,
                (result, status, timestamp, session_id, call_id),
            )
            if cursor.rowcount == 0:
                connection.execute(
                    """
                    INSERT INTO tool_traces (
                        session_id, tool_call_id, tool_name, arguments_json,
                        result, status, created_at, completed_at
                    ) VALUES (?, ?, ?, '{}', ?, ?, ?, ?)
                    """,
                    (
                        session_id,
                        call_id,
                        str(message.get("name", "unknown")),
                        result,
                        status,
                        timestamp,
                        timestamp,
                    ),
                )

    def clear_history(self, session_id_or_prefix: str) -> None:
        """Clear conversation and tool traces while retaining session metadata."""
        session_id = self.resolve_session_id(session_id_or_prefix)
        with self._connect() as connection:
            connection.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
            connection.execute("DELETE FROM tool_traces WHERE session_id = ?", (session_id,))
            connection.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (_utc_now(), session_id),
            )

    def record_approval(
        self,
        session_id_or_prefix: str,
        tool_name: str,
        arguments: Mapping[str, Any],
        status: str,
        detail: str = "",
    ) -> None:
        """Append a redacted Harness approval/audit decision."""
        session_id = self.resolve_session_id(session_id_or_prefix)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO approvals (
                    session_id, tool_name, arguments_json, status, detail, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    tool_name,
                    _json_dumps(_redact_arguments(arguments)),
                    status,
                    detail,
                    _utc_now(),
                ),
            )

    def list_tool_traces(self, session_id_or_prefix: str) -> list[dict[str, Any]]:
        session_id = self.resolve_session_id(session_id_or_prefix)
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM tool_traces WHERE session_id = ? ORDER BY id",
                (session_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_approvals(self, session_id_or_prefix: str) -> list[dict[str, Any]]:
        session_id = self.resolve_session_id(session_id_or_prefix)
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM approvals WHERE session_id = ? ORDER BY id",
                (session_id,),
            ).fetchall()
        return [dict(row) for row in rows]


_ACTIVE_SESSION: ContextVar[tuple[str, str] | None] = ContextVar(
    "codeaegis_active_session", default=None
)


@contextmanager
def activate_session(session_id: str, store: SessionStore) -> Iterator[None]:
    """Expose the active session to independent audit integrations."""
    token = _ACTIVE_SESSION.set((session_id, str(store.db_path)))
    try:
        yield
    finally:
        _ACTIVE_SESSION.reset(token)


def record_active_approval(
    tool_name: str,
    arguments: Mapping[str, Any],
    status: str,
    detail: str = "",
) -> bool:
    """Mirror a Harness decision when execution is inside an active session."""
    active = _ACTIVE_SESSION.get()
    if active is None:
        return False
    session_id, db_path = active
    store = SessionStore(db_path=db_path)
    store.record_approval(session_id, tool_name, arguments, status, detail)
    return True
