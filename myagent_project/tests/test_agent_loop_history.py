from types import SimpleNamespace

from myagent import agent_loop


class ToolCallingProvider:
    def __init__(self) -> None:
        self.calls: list[list[dict]] = []

    def chat(self, messages, tools=None):
        self.calls.append([dict(message) for message in messages])
        if len(self.calls) == 1:
            return {
                "content": None,
                "tool_calls": [
                    {
                        "id": "call-42",
                        "function": {"name": "echo", "arguments": '{"value":"ok"}'},
                    }
                ],
            }
        return {"content": "done"}


def test_agent_history_preserves_provider_tool_calls(monkeypatch):
    monkeypatch.setattr(agent_loop, "get_settings", lambda: SimpleNamespace(max_turns=3))
    monkeypatch.setattr(
        agent_loop,
        "TOOLS",
        {
            "echo": {
                "schema": {
                    "name": "echo",
                    "description": "echo a value",
                    "parameters": {
                        "type": "object",
                        "properties": {"value": {"type": "string"}},
                    },
                },
                "func": lambda value: value,
            }
        },
    )
    provider = ToolCallingProvider()

    history = agent_loop.run_agent_loop(provider, "hello")

    assistant_call = history[2]
    assert assistant_call["role"] == "assistant"
    assert assistant_call["tool_calls"][0]["id"] == "call-42"
    assert assistant_call["tool_calls"][0]["type"] == "function"
    assert history[3] == {
        "role": "tool",
        "tool_call_id": "call-42",
        "content": "ok",
    }
    assert provider.calls[1][2]["tool_calls"][0]["type"] == "function"
