"""Shared contracts for interchangeable CodeAegis runtimes."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Mapping, Sequence


class LifecycleStage(str, Enum):
    """The five evidence stages shown in the V0.4 mission-control UI."""

    UNDERSTAND = "understand"
    MODIFY = "modify"
    DIFF = "diff"
    TEST = "test"
    HEAL = "heal"


class RuntimeEventKind(str, Enum):
    RUNTIME_STARTED = "runtime_started"
    THINKING = "thinking"
    MESSAGE = "message"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    DIFF = "diff"
    TEST_RESULT = "test_result"
    RETRY = "retry"
    APPROVAL = "approval"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class RuntimeEvent:
    """A runtime-neutral event that can be persisted or rendered by a TUI."""

    kind: RuntimeEventKind
    stage: LifecycleStage
    message: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


EventSink = Callable[[RuntimeEvent], None]


@dataclass
class RuntimeResult:
    """Normalized result returned by every runtime."""

    success: bool
    history: list[dict[str, Any]]
    attempts: int = 1
    summary: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class RuntimeUnavailableError(RuntimeError):
    """A selected optional runtime cannot be constructed in this environment."""


class AgentRuntime(ABC):
    """Runtime interface consumed by CLI commands and the Textual application."""

    name: str
    display_name: str

    @abstractmethod
    def execute(
        self,
        task: str,
        *,
        history: Sequence[Mapping[str, Any]] | None = None,
        repair: bool = False,
        max_attempts: int = 3,
        event_sink: EventSink | None = None,
        render: bool = False,
    ) -> RuntimeResult:
        """Run a chat or repair task and return normalized state."""


def emit_event(
    sink: EventSink | None,
    kind: RuntimeEventKind,
    stage: LifecycleStage,
    message: str,
    payload: Mapping[str, Any] | None = None,
) -> None:
    """Deliver an event without allowing a presentation failure to stop work."""
    if sink is None:
        return
    try:
        sink(RuntimeEvent(kind, stage, message, payload or {}))
    except Exception:
        # A runtime must not fail because an optional observer disconnected.
        return


def stage_for_tool(tool_name: str) -> LifecycleStage:
    if tool_name in {"list_files", "read_file", "search_text"}:
        return LifecycleStage.UNDERSTAND
    if tool_name in {"write_file", "execute_command"}:
        return LifecycleStage.MODIFY
    if tool_name == "apply_patch":
        return LifecycleStage.DIFF
    if tool_name == "run_test":
        return LifecycleStage.TEST
    return LifecycleStage.UNDERSTAND


def last_assistant_text(history: Sequence[Mapping[str, Any]]) -> str:
    for message in reversed(history):
        if message.get("role") == "assistant" and message.get("content"):
            return str(message["content"])
    return ""
