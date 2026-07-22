"""Adapter for the native ReAct and self-healing loops."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

from myagent.agent_loop import run_agent_loop
from myagent.providers.base import BaseProvider
from myagent.runtimes.base import (
    AgentRuntime,
    EventSink,
    LifecycleStage,
    RuntimeEventKind,
    RuntimeResult,
    emit_event,
    last_assistant_text,
)
from myagent.self_healing_loop import run_self_healing


class SelfRuntime(AgentRuntime):
    """The lightweight runtime implemented by the first three relay stages."""

    name = "self"
    display_name = "Self Runtime"

    def __init__(self, provider: BaseProvider, project_root: str | Path) -> None:
        self.provider = provider
        self.project_root = str(Path(project_root).expanduser().resolve())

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
        emit_event(
            event_sink,
            RuntimeEventKind.RUNTIME_STARTED,
            LifecycleStage.UNDERSTAND,
            f"{self.display_name} 已接管任务",
            {"repair": repair},
        )

        if repair:
            raw_result = run_self_healing(
                self.provider,
                task,
                self.project_root,
                max_attempts,
                event_sink=event_sink,
                render=render,
            )
            repair_history = list(raw_result.get("history") or [])
            if history:
                result_history = [dict(message) for message in history]
                result_history.extend(
                    message
                    for message in repair_history
                    if message.get("role") != "system"
                )
            else:
                result_history = repair_history
            success = bool(raw_result.get("success"))
            attempts = int(raw_result.get("attempts") or 1)
        else:
            result_history = run_agent_loop(
                self.provider,
                task,
                conversation_history=[dict(message) for message in history or []],
                event_sink=event_sink,
                render=render,
            )
            success = bool(
                result_history
                and result_history[-1].get("role") == "assistant"
            )
            attempts = 1

        summary = last_assistant_text(result_history)
        emit_event(
            event_sink,
            RuntimeEventKind.COMPLETED if success else RuntimeEventKind.FAILED,
            LifecycleStage.TEST if repair else LifecycleStage.UNDERSTAND,
            "任务完成" if success else "任务未完成",
            {"attempts": attempts},
        )
        return RuntimeResult(
            success=success,
            history=result_history,
            attempts=attempts,
            summary=summary,
            metadata={"runtime": self.name, "repair": repair},
        )
