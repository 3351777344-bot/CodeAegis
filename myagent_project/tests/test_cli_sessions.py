from typer.testing import CliRunner

from myagent import main
from myagent.config import get_settings
from myagent.runtimes import RuntimeResult, RuntimeUnavailableError
from myagent.sessions import SessionStore


runner = CliRunner()


class FakeRuntime:
    name = "self"
    display_name = "Fake Self Runtime"

    def execute(self, task, *, history=None, repair=False, **kwargs):
        if repair:
            result_history = [
                {"role": "system", "content": "repair"},
                {"role": "user", "content": task},
                {"role": "assistant", "content": "fixed"},
            ]
        else:
            result_history = list(
                history or [{"role": "system", "content": "system"}]
            )
            result_history.append({"role": "user", "content": task})
            result_history.append(
                {"role": "assistant", "content": f"answer: {task}"}
            )
        return RuntimeResult(
            success=True,
            history=result_history,
            summary=str(result_history[-1]["content"]),
        )


def test_chat_persists_and_resume_continues_session(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DeepSeekProvider", lambda: object())
    monkeypatch.setattr(
        main,
        "create_runtime",
        lambda name, project_root, provider=None: FakeRuntime(),
    )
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
    monkeypatch.setattr(main, "DeepSeekProvider", lambda: object())
    monkeypatch.setattr(
        main,
        "create_runtime",
        lambda name, project_root, provider=None: FakeRuntime(),
    )
    get_settings.cache_clear()

    result = runner.invoke(
        main.app,
        ["run", "fix bug", "--path", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output

    sessions = SessionStore(project_root=tmp_path).list_sessions()
    assert len(sessions) == 1
    assert sessions[0].mode == "run:self"
    assert sessions[0].message_count == 3
    get_settings.cache_clear()


def test_runtime_extra_install_hint_is_not_consumed_as_rich_markup(
    tmp_path, monkeypatch
):
    class UnavailableRuntime:
        name = "deepagents"
        display_name = "Deep Agents Runtime"

        def execute(self, *args, **kwargs):
            raise RuntimeUnavailableError(
                "请运行 `pip install -e \".[deepagents]\"` 后重试。"
            )

    monkeypatch.setattr(main, "DeepSeekProvider", lambda: object())
    monkeypatch.setattr(
        main,
        "create_runtime",
        lambda name, project_root, provider=None: UnavailableRuntime(),
    )
    get_settings.cache_clear()

    result = runner.invoke(
        main.app,
        ["run", "dependency smoke test", "--path", str(tmp_path)],
    )

    assert result.exit_code == 1
    assert 'pip install -e ".[deepagents]"' in result.output
    get_settings.cache_clear()
