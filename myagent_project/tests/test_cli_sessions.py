from typer.testing import CliRunner

from myagent import main
from myagent.config import get_settings
from myagent.sessions import SessionStore


runner = CliRunner()


def _fake_agent_loop(provider, user_message, *, conversation_history=None):
    history = list(conversation_history or [{"role": "system", "content": "system"}])
    history.append({"role": "user", "content": user_message})
    history.append({"role": "assistant", "content": f"answer: {user_message}"})
    return history


def test_chat_persists_and_resume_continues_session(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DeepSeekProvider", lambda: object())
    monkeypatch.setattr(main, "run_agent_loop", _fake_agent_loop)
    get_settings.cache_clear()

    first = runner.invoke(
        main.app,
        ["chat", "--message", "first", "--path", str(tmp_path)],
    )
    assert first.exit_code == 0, first.output

    store = SessionStore(project_root=tmp_path)
    sessions = store.list_sessions()
    assert len(sessions) == 1
    session_id = sessions[0].id
    assert [m["role"] for m in store.load_history(session_id)] == [
        "system",
        "user",
        "assistant",
    ]

    resumed = runner.invoke(
        main.app,
        [
            "resume",
            session_id[:6],
            "--message",
            "second",
            "--path",
            str(tmp_path),
        ],
    )
    assert resumed.exit_code == 0, resumed.output
    history = store.load_history(session_id)
    assert [m.get("content") for m in history if m["role"] == "user"] == [
        "first",
        "second",
    ]

    listed = runner.invoke(
        main.app,
        ["resume", "--list", "--path", str(tmp_path)],
    )
    assert listed.exit_code == 0, listed.output
    assert session_id in listed.output
    assert "first" in listed.output
    get_settings.cache_clear()


def test_run_history_is_persisted_as_run_session(tmp_path, monkeypatch):
    from myagent import self_healing_loop

    monkeypatch.setattr(main, "DeepSeekProvider", lambda: object())
    monkeypatch.setattr(
        self_healing_loop,
        "run_self_healing",
        lambda provider, task, project_root, max_attempts: {
            "success": True,
            "attempts": 1,
            "history": [
                {"role": "system", "content": "repair"},
                {"role": "user", "content": task},
                {"role": "assistant", "content": "fixed"},
            ],
        },
    )
    get_settings.cache_clear()

    result = runner.invoke(
        main.app,
        ["run", "fix bug", "--path", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output

    sessions = SessionStore(project_root=tmp_path).list_sessions()
    assert len(sessions) == 1
    assert sessions[0].mode == "run"
    assert sessions[0].message_count == 3
    get_settings.cache_clear()
