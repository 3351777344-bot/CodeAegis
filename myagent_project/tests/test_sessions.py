import json

import pytest

from harness.audit import write_audit_log
from myagent.config import get_settings
from myagent.sessions import SessionNotFoundError, SessionStore, activate_session


def _history_with_tool_call() -> list[dict]:
    return [
        {"role": "system", "content": "system"},
        {"role": "user", "content": "inspect files"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call-1",
                    "type": "function",
                    "function": {
                        "name": "list_files",
                        "arguments": '{"path":"."}',
                    },
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call-1", "content": "a.py"},
        {"role": "assistant", "content": "Found one file."},
    ]


def test_session_history_and_tool_traces_round_trip(tmp_path):
    store = SessionStore(project_root=tmp_path)
    session_id = store.create_session("Trace session")
    history = _history_with_tool_call()

    assert store.sync_history(session_id, history) == len(history)
    assert store.sync_history(session_id, history) == 0
    assert store.load_history(session_id[:6]) == history

    summary = store.get_session(session_id)
    assert summary.title == "Trace session"
    assert summary.message_count == len(history)
    assert summary.project_root == str(tmp_path.resolve())

    traces = store.list_tool_traces(session_id)
    assert len(traces) == 1
    assert traces[0]["tool_name"] == "list_files"
    assert traces[0]["result"] == "a.py"
    assert traces[0]["status"] == "completed"

    with pytest.raises(SessionNotFoundError, match="无效的会话 ID"):
        store.get_session("%")


def test_clear_history_keeps_session_and_approvals(tmp_path):
    store = SessionStore(project_root=tmp_path)
    session_id = store.create_session("Clear me")
    store.sync_history(session_id, _history_with_tool_call())
    store.record_approval(
        session_id,
        "execute_command",
        {"command": "pytest", "token": "sensitive"},
        "approved",
    )

    approval = store.list_approvals(session_id)[0]
    arguments = json.loads(approval["arguments_json"])
    assert arguments["command"] == "pytest"
    assert arguments["token"] == "***REDACTED***"

    store.clear_history(session_id)
    assert store.load_history(session_id) == []
    assert store.list_tool_traces(session_id) == []
    assert len(store.list_approvals(session_id)) == 1
    assert store.get_session(session_id).message_count == 0


def test_harness_audit_is_mirrored_to_active_session(tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_ROOT", str(tmp_path))
    get_settings.cache_clear()
    store = SessionStore(project_root=tmp_path)
    session_id = store.create_session("Audit session")

    with activate_session(session_id, store):
        write_audit_log(
            "write_file",
            {"path": "answer.py", "api_key": "do-not-store"},
            "rejected",
            "user rejected",
        )

    approvals = store.list_approvals(session_id)
    assert len(approvals) == 1
    assert approvals[0]["tool_name"] == "write_file"
    assert approvals[0]["status"] == "rejected"
    assert json.loads(approvals[0]["arguments_json"])["api_key"] == "***REDACTED***"
    assert (tmp_path / "audit.log").exists()
    get_settings.cache_clear()
