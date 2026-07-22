from types import SimpleNamespace

import pytest

from myagent.runtimes import (
    LifecycleStage,
    RuntimeEventKind,
    RuntimeUnavailableError,
)
from myagent.runtimes.deepagents_runtime import DeepAgentsRuntime
from myagent.runtimes.factory import create_runtime
from myagent.runtimes.self_runtime import SelfRuntime


class AnswerProvider:
    def chat(self, messages, tools=None):
        return {"content": "native answer"}


def test_self_runtime_normalizes_history_and_events(tmp_path, monkeypatch):
    from myagent import agent_loop

    monkeypatch.setattr(agent_loop, "get_settings", lambda: SimpleNamespace(max_turns=2))
    events = []
    runtime = SelfRuntime(AnswerProvider(), tmp_path)

    result = runtime.execute("hello", event_sink=events.append)

    assert result.success is True
    assert result.summary == "native answer"
    assert [message["role"] for message in result.history] == [
        "system",
        "user",
        "assistant",
    ]
    assert events[0].kind is RuntimeEventKind.RUNTIME_STARTED
    assert events[-1].kind is RuntimeEventKind.COMPLETED
    assert events[-1].stage is LifecycleStage.UNDERSTAND


def test_deepagents_runtime_works_with_injected_agent(tmp_path):
    class FakeDeepAgent:
        def invoke(self, state):
            return {
                "messages": state["messages"]
                + [{"role": "assistant", "content": "deep answer"}]
            }

    events = []
    runtime = DeepAgentsRuntime(tmp_path, agent_factory=FakeDeepAgent)
    result = runtime.execute("plan this", event_sink=events.append)

    assert result.success is True
    assert result.summary == "deep answer"
    assert result.history[-1]["content"] == "deep answer"
    assert events[0].kind is RuntimeEventKind.RUNTIME_STARTED
    assert events[-1].kind is RuntimeEventKind.COMPLETED


def test_deepagents_missing_extra_has_actionable_error(tmp_path, monkeypatch):
    runtime = DeepAgentsRuntime(tmp_path)
    monkeypatch.setattr(runtime, "is_available", lambda: False)

    with pytest.raises(RuntimeUnavailableError, match="pip install -e"):
        runtime.execute("task")


def test_runtime_factory_rejects_unknown_name(tmp_path):
    with pytest.raises(ValueError, match="未知运行时"):
        create_runtime("unknown", tmp_path)
