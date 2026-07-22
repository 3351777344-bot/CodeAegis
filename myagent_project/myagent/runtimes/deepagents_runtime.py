"""Optional Deep Agents adapter constrained by the CodeAegis Harness."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from pydantic import create_model

from myagent.config import get_settings
from myagent.runtimes.base import (
    AgentRuntime,
    EventSink,
    LifecycleStage,
    RuntimeEventKind,
    RuntimeResult,
    RuntimeUnavailableError,
    emit_event,
    last_assistant_text,
    stage_for_tool,
)
from myagent.tools import tools as CODEAEGIS_TOOLS


DEEP_SYSTEM_PROMPT = """You are the Deep Agents runtime inside CodeAegis.
Use only the tools supplied by CodeAegis. Every write, patch, command, and test is
guarded by the Product Harness and may require explicit human approval. Inspect
the repository before editing, present a unified diff, run tests, and report the
evidence for every change. Never attempt to bypass the supplied tools."""


class DeepAgentsRuntime(AgentRuntime):
    """Long-horizon runtime backed by the optional ``deepagents`` package."""

    name = "deepagents"
    display_name = "Deep Agents Runtime"

    def __init__(
        self,
        project_root: str | Path,
        *,
        agent_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.project_root = str(Path(project_root).expanduser().resolve())
        self._agent_factory = agent_factory
        self._agent: Any | None = None

    @classmethod
    def is_available(cls) -> bool:
        return (
            importlib.util.find_spec("deepagents") is not None
            and importlib.util.find_spec("langchain_openai") is not None
        )

    def _get_agent(self) -> Any:
        if self._agent is not None:
            return self._agent
        if self._agent_factory is not None:
            self._agent = self._agent_factory()
            return self._agent
        if not self.is_available():
            raise RuntimeUnavailableError(
                "Deep Agents Runtime 未安装。请运行 "
                "`pip install -e \".[deepagents]\"` 后重试。"
            )

        from deepagents import create_deep_agent
        from langchain_openai import ChatOpenAI

        settings = get_settings()
        model = ChatOpenAI(
            model=settings.model_name,
            api_key=settings.api_key,
            base_url=settings.base_url,
            timeout=settings.request_timeout,
        )
        self._agent = create_deep_agent(
            model=model,
            tools=_build_langchain_tools(),
            system_prompt=DEEP_SYSTEM_PROMPT,
        )
        return self._agent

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
        del max_attempts, render  # Deep Agents owns its planning horizon and rendering.
        emit_event(
            event_sink,
            RuntimeEventKind.RUNTIME_STARTED,
            LifecycleStage.UNDERSTAND,
            f"{self.display_name} 已接管任务",
            {"repair": repair},
        )
        agent = self._get_agent()

        system_messages = [
            dict(message) for message in history or [] if message.get("role") == "system"
        ]
        input_messages = [
            dict(message) for message in history or [] if message.get("role") != "system"
        ]
        input_messages.append({"role": "user", "content": task})

        emit_event(
            event_sink,
            RuntimeEventKind.THINKING,
            LifecycleStage.UNDERSTAND,
            "正在规划长程任务与子任务",
        )
        try:
            state = agent.invoke({"messages": input_messages})
        except Exception as exc:
            emit_event(
                event_sink,
                RuntimeEventKind.FAILED,
                LifecycleStage.HEAL,
                f"Deep Agents 执行失败: {exc}",
            )
            return RuntimeResult(
                success=False,
                history=system_messages + input_messages,
                summary=str(exc),
                metadata={"runtime": self.name, "error": str(exc)},
            )

        converted = [_to_openai_message(message) for message in state.get("messages", [])]
        result_history = system_messages + converted
        _emit_history_evidence(converted[len(input_messages):], event_sink)
        summary = last_assistant_text(result_history)
        success = bool(summary)
        emit_event(
            event_sink,
            RuntimeEventKind.COMPLETED if success else RuntimeEventKind.FAILED,
            LifecycleStage.TEST if repair else LifecycleStage.UNDERSTAND,
            "Deep Agents 任务完成" if success else "Deep Agents 未返回最终答复",
        )
        return RuntimeResult(
            success=success,
            history=result_history,
            summary=summary,
            metadata={"runtime": self.name, "repair": repair},
        )


def _build_langchain_tools() -> list[Any]:
    """Convert only Harness-protected tools to LangChain StructuredTool objects."""
    try:
        from langchain_core.tools import StructuredTool
    except ImportError as exc:
        raise RuntimeUnavailableError(
            "缺少 langchain-core；请安装 `pip install -e \".[deepagents]\"`。"
        ) from exc

    result: list[Any] = []
    type_map: dict[str, type[Any]] = {
        "string": str,
        "integer": int,
        "number": float,
        "boolean": bool,
        "object": dict,
        "array": list,
    }
    for name, definition in CODEAEGIS_TOOLS.items():
        schema = definition["schema"]
        parameters = schema.get("parameters", {})
        properties = parameters.get("properties", {})
        required = set(parameters.get("required", []))
        fields: dict[str, tuple[Any, Any]] = {}
        for field_name, field_schema in properties.items():
            field_type = type_map.get(field_schema.get("type", "string"), Any)
            fields[field_name] = (
                (field_type, ...) if field_name in required else (field_type | None, None)
            )
        model_name = re.sub(r"[^A-Za-z0-9]", "", name.title()) + "Input"
        args_model = create_model(model_name, **fields)
        protected_func = definition["func"]

        def invoke(_func: Callable[..., Any] = protected_func, **kwargs: Any) -> Any:
            return _func(**kwargs)

        result.append(
            StructuredTool.from_function(
                func=invoke,
                name=name,
                description=schema["description"],
                args_schema=args_model,
            )
        )
    return result


def _to_openai_message(message: Any) -> dict[str, Any]:
    if isinstance(message, Mapping):
        return dict(message)

    message_type = str(getattr(message, "type", "assistant"))
    role = {
        "human": "user",
        "ai": "assistant",
        "tool": "tool",
        "system": "system",
    }.get(message_type, message_type)
    converted: dict[str, Any] = {
        "role": role,
        "content": getattr(message, "content", ""),
    }
    tool_calls = getattr(message, "tool_calls", None)
    if tool_calls:
        converted["tool_calls"] = tool_calls
    tool_call_id = getattr(message, "tool_call_id", None)
    if tool_call_id:
        converted["tool_call_id"] = tool_call_id
    return converted


def _emit_history_evidence(
    messages: Sequence[Mapping[str, Any]],
    event_sink: EventSink | None,
) -> None:
    for message in messages:
        for tool_call in message.get("tool_calls") or []:
            function = tool_call.get("function", tool_call) if isinstance(tool_call, Mapping) else {}
            tool_name = str(function.get("name", "tool"))
            arguments = function.get("arguments", function.get("args", {}))
            stage = stage_for_tool(tool_name)
            kind = RuntimeEventKind.DIFF if tool_name == "apply_patch" else RuntimeEventKind.TOOL_CALL
            emit_event(
                event_sink,
                kind,
                stage,
                f"调用 {tool_name}",
                {"tool": tool_name, "arguments": arguments},
            )
        if message.get("role") == "tool":
            emit_event(
                event_sink,
                RuntimeEventKind.TOOL_RESULT,
                LifecycleStage.TEST,
                "工具返回结果",
                {"result": message.get("content", "")},
            )
        if message.get("role") == "assistant" and message.get("content"):
            emit_event(
                event_sink,
                RuntimeEventKind.MESSAGE,
                LifecycleStage.UNDERSTAND,
                str(message["content"]),
            )
