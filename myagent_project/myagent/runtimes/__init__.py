"""Pluggable agent runtime implementations."""

from myagent.runtimes.base import (
    AgentRuntime,
    EventSink,
    LifecycleStage,
    RuntimeEvent,
    RuntimeEventKind,
    RuntimeResult,
    RuntimeUnavailableError,
)

__all__ = [
    "AgentRuntime",
    "EventSink",
    "LifecycleStage",
    "RuntimeEvent",
    "RuntimeEventKind",
    "RuntimeResult",
    "RuntimeUnavailableError",
    "create_runtime",
]


def create_runtime(*args, **kwargs):
    """Import the factory lazily to keep base-event imports cycle-free."""
    from myagent.runtimes.factory import create_runtime as _create_runtime

    return _create_runtime(*args, **kwargs)
