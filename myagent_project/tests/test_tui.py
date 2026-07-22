import asyncio
from datetime import timedelta, timezone

from textual.widgets import Button, Input

from harness.approval import prompt_user_for_approval
from myagent.runtimes import (
    LifecycleStage,
    RuntimeEvent,
    RuntimeEventKind,
    RuntimeResult,
    RuntimeUnavailableError,
)
from myagent.sessions import SessionStore
from myagent.tui.app import (
    ApprovalModal,
    CodeAegisApp,
    _approval_preview,
    _format_event_time,
)
from myagent.tui.widgets import DiffViewer, EvidenceRail


DIFF = """--- a/calculator.py
+++ b/calculator.py
@@ -1 +1,2 @@
-return a / b
+if b == 0: raise ValueError("division by zero")
+return a / b
"""


class FakeRuntime:
    name = "self"
    display_name = "Fake Runtime"

    def execute(self, task, *, history=None, event_sink=None, **kwargs):
        events = [
            RuntimeEvent(
                RuntimeEventKind.RUNTIME_STARTED,
                LifecycleStage.UNDERSTAND,
                "开始理解代码",
            ),
            RuntimeEvent(
                RuntimeEventKind.DIFF,
                LifecycleStage.DIFF,
                "生成补丁",
                {"arguments": {"diff_content": DIFF}},
            ),
            RuntimeEvent(
                RuntimeEventKind.TEST_RESULT,
                LifecycleStage.TEST,
                "测试通过",
                {"result": "3 passed"},
            ),
            RuntimeEvent(
                RuntimeEventKind.COMPLETED,
                LifecycleStage.TEST,
                "任务完成",
            ),
        ]
        for event in events:
            if event_sink:
                event_sink(event)
        result_history = list(
            history or [{"role": "system", "content": "system"}]
        )
        result_history.extend(
            [
                {"role": "user", "content": task},
                {"role": "assistant", "content": "修复并验证完成"},
            ]
        )
        return RuntimeResult(
            success=True,
            history=result_history,
            summary="修复并验证完成",
        )


class UnavailableRuntime:
    name = "deepagents"
    display_name = "Deep Agents Runtime"

    def execute(self, task, *, event_sink=None, **kwargs):
        if event_sink:
            event_sink(
                RuntimeEvent(
                    RuntimeEventKind.RUNTIME_STARTED,
                    LifecycleStage.UNDERSTAND,
                    "启动运行时",
                )
            )
        raise RuntimeUnavailableError("install the optional runtime")


class ApprovalRuntime:
    name = "self"
    display_name = "Approval Runtime"

    def __init__(self):
        self.approved = None

    def execute(self, task, *, history=None, event_sink=None, **kwargs):
        if event_sink:
            event_sink(
                RuntimeEvent(
                    RuntimeEventKind.RUNTIME_STARTED,
                    LifecycleStage.UNDERSTAND,
                    "开始生成补丁",
                )
            )
        self.approved = prompt_user_for_approval(
            "apply_patch",
            {"diff_content": DIFF},
        )
        if event_sink:
            event_sink(
                RuntimeEvent(
                    RuntimeEventKind.COMPLETED,
                    LifecycleStage.DIFF,
                    "审批流程结束",
                )
            )
        result_history = list(history or [{"role": "system", "content": "system"}])
        result_history.extend(
            [
                {"role": "user", "content": task},
                {
                    "role": "assistant",
                    "content": "approved" if self.approved else "denied",
                },
            ]
        )
        return RuntimeResult(
            success=bool(self.approved),
            history=result_history,
            summary=result_history[-1]["content"],
        )


def test_tui_executes_task_persists_and_responds_to_resize(tmp_path):
    async def scenario():
        app = CodeAegisApp(project_root=tmp_path, runtime=FakeRuntime())
        async with app.run_test(size=(140, 45)) as pilot:
            task_input = app.query_one("#task-input", Input)
            task_input.value = "修复除零错误"
            task_input.focus()
            await pilot.pause()
            assert app.focused is task_input
            await pilot.press("enter")
            for _ in range(50):
                await pilot.pause(0.02)
                if app._task_worker is not None and app._task_worker.is_finished:
                    break
            assert app._task_worker is not None
            assert app._task_worker.is_finished, str(app._task_worker.state)
            assert app._task_worker.error is None
            await pilot.pause()
            assert app._task_running is False

            assert app.query_one("#diff-viewer", DiffViewer).last_diff == DIFF
            rail = app.query_one("#evidence-rail", EvidenceRail)
            assert rail.statuses[LifecycleStage.DIFF] == "passed"
            assert rail.statuses[LifecycleStage.TEST] == "passed"
            assert task_input.disabled is False

            history = SessionStore(project_root=tmp_path).load_history(app.session_id)
            assert history[-2]["content"] == "修复除零错误"
            assert history[-1]["content"] == "修复并验证完成"

            await pilot.resize_terminal(70, 30)
            await pilot.pause()
            classes = app.query_one("#workspace").classes
            assert "compact" in classes
            assert "narrow" in classes
            command_classes = app.query_one("#command-bar").classes
            assert "compact" in command_classes
            assert "narrow" in command_classes
            assert "CODEAEGIS" in app.export_screenshot()

    asyncio.run(scenario())


def test_tui_runtime_failure_restores_controls(tmp_path):
    async def scenario():
        app = CodeAegisApp(project_root=tmp_path, runtime=UnavailableRuntime())
        async with app.run_test(size=(100, 35)) as pilot:
            task_input = app.query_one("#task-input", Input)
            task_input.value = "run optional runtime"
            task_input.focus()
            await pilot.pause()
            await pilot.press("enter")
            for _ in range(50):
                await pilot.pause(0.02)
                if app._task_worker is not None and app._task_worker.is_finished:
                    break
            await pilot.pause()

            assert app._task_worker is not None
            assert app._task_worker.error is None
            assert app._task_running is False
            assert task_input.disabled is False
            rail = app.query_one("#evidence-rail", EvidenceRail)
            assert rail.statuses[LifecycleStage.UNDERSTAND] == "failed"

    asyncio.run(scenario())


def test_tui_approval_modal_resumes_worker(tmp_path):
    async def scenario():
        runtime = ApprovalRuntime()
        app = CodeAegisApp(project_root=tmp_path, runtime=runtime)
        async with app.run_test(size=(120, 40)) as pilot:
            task_input = app.query_one("#task-input", Input)
            task_input.value = "创建网页"
            task_input.focus()
            await pilot.press("enter")

            for _ in range(100):
                await pilot.pause(0.01)
                if isinstance(app.screen, ApprovalModal):
                    break
            assert isinstance(app.screen, ApprovalModal)
            assert app.screen.request.tool_name == "apply_patch"
            assert app.query_one("#diff-viewer", DiffViewer).last_diff == DIFF
            assert app.query_one("#status-line").has_class("tone-warning")

            await pilot.resize_terminal(70, 30)
            await pilot.pause()
            approve_button = app.screen.query_one("#approval-approve", Button)
            deny_button = app.screen.query_one("#approval-deny", Button)
            assert approve_button.region.bottom <= app.screen.size.height
            assert deny_button.region.bottom <= app.screen.size.height

            await pilot.press("y")
            for _ in range(100):
                await pilot.pause(0.01)
                if app._task_worker is not None and app._task_worker.is_finished:
                    break
            await pilot.pause()

            assert runtime.approved is True
            assert app._task_running is False
            assert task_input.disabled is False

    asyncio.run(scenario())


def test_tui_cancel_releases_pending_approval(tmp_path):
    async def scenario():
        runtime = ApprovalRuntime()
        app = CodeAegisApp(project_root=tmp_path, runtime=runtime)
        async with app.run_test(size=(100, 35)) as pilot:
            task_input = app.query_one("#task-input", Input)
            task_input.value = "创建网页"
            task_input.focus()
            await pilot.press("enter")

            for _ in range(100):
                await pilot.pause(0.01)
                if isinstance(app.screen, ApprovalModal):
                    break
            assert isinstance(app.screen, ApprovalModal)

            await pilot.press("ctrl+x")
            for _ in range(100):
                await pilot.pause(0.01)
                if app._task_worker is not None and app._task_worker.is_finished:
                    break
            await pilot.pause()

            assert runtime.approved is False
            assert app._task_running is False
            assert task_input.disabled is False
            assert "CANCELLED" in str(app.query_one("#status-line").render())

    asyncio.run(scenario())


def test_tui_formats_utc_events_as_local_time_and_redacts_secrets():
    china = timezone(timedelta(hours=8))
    assert _format_event_time("2026-07-22T08:28:36+00:00", china) == "16:28:36"
    assert _format_event_time("invalid") == "invalid"

    preview = _approval_preview({"api_key": "sk-secret", "path": "index.html"})
    rendered = preview.plain
    assert "sk-secret" not in rendered
    assert "***REDACTED***" in rendered
    assert "index.html" in rendered
