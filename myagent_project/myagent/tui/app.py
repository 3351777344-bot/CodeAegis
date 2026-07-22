"""CodeAegis V0.4 Textual mission-control application."""

from __future__ import annotations

import json
from datetime import datetime, timezone, tzinfo
from pathlib import Path
from threading import Event, Lock
from typing import Any

from harness.approval import activate_approval_handler
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.css.query import NoMatches
from textual.events import Resize
from textual.message import Message
from textual.screen import ModalScreen
from textual.theme import Theme
from textual.widgets import Button, Footer, Input, Label, RichLog, Select, Static

from myagent.runtimes import (
    AgentRuntime,
    LifecycleStage,
    RuntimeEvent,
    RuntimeEventKind,
    RuntimeResult,
    create_runtime,
)
from myagent.sessions import SessionStore, activate_session
from myagent.tui.widgets import DiffViewer, EvidenceRail, MissionHeader, ProjectTree


CLAUDE_CODE_THEME = Theme(
    name="codeaegis-warm",
    primary="#D97757",
    secondary="#B8A88A",
    warning="#D6A15D",
    error="#D36B5D",
    success="#A6B68F",
    accent="#C78764",
    foreground="#E8E3DA",
    background="#1C1B19",
    surface="#211F1C",
    panel="#292622",
    boost="#F2EDE5",
    dark=True,
)


class RuntimeSignal(Message):
    def __init__(self, event: RuntimeEvent) -> None:
        self.event = event
        super().__init__()


class RuntimeFinished(Message):
    def __init__(self, result: RuntimeResult) -> None:
        self.result = result
        super().__init__()


class RuntimeCrashed(Message):
    def __init__(self, error: Exception) -> None:
        self.error = error
        super().__init__()


class RuntimeCancelled(Message):
    """The running task reached a cooperative cancellation point."""


class TaskCancelled(RuntimeError):
    """Stop a runtime at the next emitted event without killing the UI thread."""


class PendingApproval:
    """Thread-safe bridge between a runtime worker and the Textual UI."""

    def __init__(self, tool_name: str, arguments: dict[str, Any]) -> None:
        self.tool_name = tool_name
        self.arguments = dict(arguments)
        self._event = Event()
        self._lock = Lock()
        self._approved: bool | None = None

    def resolve(self, approved: bool) -> None:
        with self._lock:
            if self._event.is_set():
                return
            self._approved = approved
            self._event.set()

    def wait(self, cancel_event: Event) -> bool:
        while not self._event.wait(0.1):
            if cancel_event.is_set():
                self.resolve(False)
        return bool(self._approved)


class ApprovalRequested(Message):
    def __init__(self, request: PendingApproval) -> None:
        self.request = request
        super().__init__()


class ApprovalModal(ModalScreen[bool]):
    """Warm, keyboard-friendly change gate for dangerous tool calls."""

    CSS = """
    ApprovalModal {
        align: center middle;
        background: #11100F 82%;
    }

    #approval-dialog {
        width: 88;
        max-width: 92%;
        height: auto;
        max-height: 82%;
        padding: 1 2;
        background: #292622;
        border-left: thick #D97757;
        border-top: solid #514A42;
        border-right: solid #514A42;
        border-bottom: solid #514A42;
    }

    #approval-title {
        height: 1;
        color: #D6A15D;
        text-style: bold;
    }

    #approval-tool {
        height: 2;
        padding-top: 1;
        color: #E8E3DA;
        text-style: bold;
    }

    #approval-copy {
        height: 2;
        color: #A49B8D;
    }

    #approval-preview {
        height: auto;
        max-height: 18;
        padding: 1;
        margin-bottom: 1;
        overflow-y: auto;
        background: #211F1C;
        color: #E8E3DA;
        border: solid #413C36;
        scrollbar-color: #8C503C;
        scrollbar-background: #24211E;
    }

    #approval-actions {
        height: 3;
        align: right middle;
    }

    #approval-hint {
        width: 1fr;
        color: #726C63;
        content-align: left middle;
    }

    #approval-deny,
    #approval-approve {
        min-width: 12;
        margin-left: 1;
    }

    #approval-deny {
        background: #35312C;
        color: #E8E3DA;
        border: tall #59544C;
    }

    #approval-approve {
        background: #D97757;
        color: #1C1B19;
        border: tall #E29A7F;
        text-style: bold;
    }

    ApprovalModal.narrow #approval-dialog {
        width: 94%;
        max-width: 94%;
        max-height: 96%;
        padding: 0 1;
    }

    ApprovalModal.narrow #approval-title {
        height: 2;
        content-align: left middle;
    }

    ApprovalModal.narrow #approval-tool,
    ApprovalModal.narrow #approval-copy {
        height: 1;
        padding-top: 0;
    }

    ApprovalModal.narrow #approval-preview {
        max-height: 12;
        padding: 0 1;
        margin-bottom: 0;
    }

    ApprovalModal.narrow #approval-hint {
        display: none;
    }

    ApprovalModal.narrow #approval-deny,
    ApprovalModal.narrow #approval-approve {
        width: 1fr;
        min-width: 10;
    }
    """

    BINDINGS = [
        Binding("escape", "deny", "DENY"),
        Binding("n", "deny", "DENY", show=False),
        Binding("y", "approve", "APPROVE", show=False),
    ]

    def __init__(self, request: PendingApproval) -> None:
        super().__init__()
        self.request = request

    def on_mount(self) -> None:
        self._apply_responsive_class(self.size.width)

    def on_resize(self, event: Resize) -> None:
        self._apply_responsive_class(event.size.width)

    def _apply_responsive_class(self, width: int) -> None:
        self.set_class(width < 76, "narrow")

    def compose(self) -> ComposeResult:
        with Vertical(id="approval-dialog"):
            yield Label("CHANGE GATE  ·  REVIEW REQUIRED", id="approval-title")
            yield Label(f"TOOL  {self.request.tool_name}", id="approval-tool")
            yield Label(
                "Review the requested change before it runs.",
                id="approval-copy",
            )
            yield Static(
                _approval_preview(self.request.arguments),
                markup=False,
                id="approval-preview",
            )
            with Horizontal(id="approval-actions"):
                yield Label("Esc / N deny  ·  Y approve", id="approval-hint")
                yield Button("DENY", id="approval-deny")
                yield Button("APPROVE", id="approval-approve")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "approval-approve":
            self.dismiss(True)
        elif event.button.id == "approval-deny":
            self.dismiss(False)

    def action_approve(self) -> None:
        self.dismiss(True)

    def action_deny(self) -> None:
        self.dismiss(False)


class CodeAegisApp(App[None]):
    """Evidence-first dashboard for local coding agent demonstrations."""

    CSS_PATH = "codeaegis.tcss"
    TITLE = "CodeAegis Mission Control"
    SUB_TITLE = "V0.4 · auditable local coding agent"
    ENABLE_COMMAND_PALETTE = False

    BINDINGS = [
        Binding("ctrl+q", "quit", "QUIT", priority=True),
        Binding("ctrl+r", "rerun", "RERUN"),
        Binding("ctrl+l", "clear_evidence", "CLEAR"),
        Binding("ctrl+x", "cancel_task", "CANCEL", priority=True),
        Binding("f12", "screenshot", "SNAPSHOT"),
    ]

    def __init__(
        self,
        *,
        project_root: str | Path,
        runtime_name: str = "self",
        session_id: str | None = None,
        runtime: AgentRuntime | None = None,
    ) -> None:
        super().__init__()
        self.register_theme(CLAUDE_CODE_THEME)
        self.theme = CLAUDE_CODE_THEME.name
        self.project_root = Path(project_root).expanduser().resolve()
        self.store = SessionStore(project_root=self.project_root)
        if session_id:
            self.session_id = self.store.resolve_session_id(session_id)
            self.history = self.store.load_history(self.session_id)
        else:
            self.session_id = self.store.create_session(
                "TUI mission control",
                mode=f"tui:{runtime_name}",
            )
            self.history: list[dict[str, Any]] = []
        self.runtime_name = runtime_name
        self._runtime = runtime
        self._runtime_is_injected = runtime is not None
        self._task_running = False
        self._task_worker: Any = None
        self._cancel_requested = Event()
        self._pending_approval: PendingApproval | None = None
        self._repair_mode = True
        self._last_task = ""

    def compose(self) -> ComposeResult:
        yield MissionHeader(id="mission-header")
        yield EvidenceRail(id="evidence-rail")
        with Container(id="workspace"):
            with Container(id="project-pane", classes="panel"):
                yield Label("PROJECT  //  SOURCE MAP", classes="panel-title")
                yield ProjectTree(self.project_root, id="project-tree")
            with Container(id="task-pane", classes="panel"):
                yield Label("TASK STREAM  //  LIVE TRACE", classes="panel-title")
                yield RichLog(
                    wrap=True,
                    markup=False,
                    highlight=False,
                    max_lines=800,
                    id="task-log",
                )
            with Container(id="verify-pane", classes="panel"):
                yield Label("VERIFY  //  TEST + POLICY", classes="panel-title")
                yield RichLog(
                    wrap=True,
                    markup=False,
                    highlight=False,
                    max_lines=400,
                    id="verify-log",
                )
            with Container(id="diff-pane", classes="panel"):
                yield Label("DIFF REVIEW  //  CHANGE EVIDENCE", classes="panel-title")
                yield DiffViewer(id="diff-viewer")
        with Horizontal(id="command-bar"):
            yield Label("TASK ›", id="task-prompt")
            yield Select(
                [("SELF", "self"), ("DEEP AGENTS", "deepagents")],
                value=self.runtime_name,
                allow_blank=False,
                compact=True,
                id="runtime-select",
            )
            yield Select(
                [("AUTO FIX", "repair"), ("ASK", "chat")],
                value="repair",
                allow_blank=False,
                compact=True,
                id="mode-select",
            )
            yield Input(
                placeholder="Describe a code task to inspect, patch, and verify...",
                id="task-input",
            )
        yield Static("READY  ·  waiting for a task", id="status-line")
        yield Footer(compact=True)

    def on_mount(self) -> None:
        self._update_header("READY")
        self.query_one("#diff-viewer", DiffViewer).show_empty()
        task_log = self.query_one("#task-log", RichLog)
        verify_log = self.query_one("#verify-log", RichLog)
        task_log.write(
            Text(
                "Run a task to build a reviewable trail of every agent step.",
                style="dim #A49B8D",
            )
        )
        verify_log.write(
            Text(
                "Tests not run yet. Policy decisions and results stay pinned here.",
                style="dim #A49B8D",
            )
        )
        for message in self.history[-12:]:
            role = str(message.get("role", "event")).upper()
            content = str(message.get("content") or "")
            if content:
                task_log.write(Text(f"{role:<9} {content}", style="#A49B8D"))
        self.query_one("#task-input", Input).focus()
        self._apply_responsive_classes(self.size.width)

    def on_resize(self, event: Resize) -> None:
        self._apply_responsive_classes(event.size.width)

    def _apply_responsive_classes(self, width: int) -> None:
        try:
            workspace = self.query_one("#workspace", Container)
            command_bar = self.query_one("#command-bar", Horizontal)
        except NoMatches:
            return
        for node in (workspace, command_bar):
            node.set_class(width < 110, "compact")
            node.set_class(width < 76, "narrow")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "task-input":
            return
        task = event.value.strip()
        if not task:
            self.notify("Enter a concrete task.", severity="warning")
            return
        event.input.value = ""
        self._start_task(task)

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.value is Select.NULL:
            return
        if event.select.id == "runtime-select":
            self.runtime_name = str(event.value)
            if not self._runtime_is_injected:
                self._runtime = None
            self._update_header("READY")
        elif event.select.id == "mode-select":
            self._repair_mode = event.value == "repair"

    def _start_task(self, task: str) -> None:
        if self._task_running:
            self.notify("A task is already running.", severity="warning")
            return
        self._task_running = True
        self._cancel_requested.clear()
        self._last_task = task
        self.query_one("#evidence-rail", EvidenceRail).reset()
        self.query_one("#task-log", RichLog).write(
            Text.assemble(("USER  ", "bold #D97757"), (task, "#E8E3DA"))
        )
        self._set_controls_disabled(True)
        self._set_status("RUNNING  ·  building evidence trail", "active")
        self._update_header("RUNNING")
        self._task_worker = self.execute_task(task, self._repair_mode)

    @work(
        thread=True,
        exclusive=True,
        group="agent-runtime",
        exit_on_error=False,
    )
    def execute_task(self, task: str, repair: bool) -> None:
        try:
            runtime = self._get_runtime()
            with (
                activate_session(self.session_id, self.store),
                activate_approval_handler(self._request_approval),
            ):
                result = runtime.execute(
                    task,
                    history=self.history,
                    repair=repair,
                    event_sink=self._forward_runtime_event,
                    render=False,
                )
            if self._cancel_requested.is_set():
                self.post_message(RuntimeCancelled())
            else:
                self.post_message(RuntimeFinished(result))
        except TaskCancelled:
            self.post_message(RuntimeCancelled())
        except Exception as exc:
            if self._cancel_requested.is_set():
                self.post_message(RuntimeCancelled())
            else:
                self.post_message(RuntimeCrashed(exc))

    def _forward_runtime_event(self, event: RuntimeEvent) -> None:
        if self._cancel_requested.is_set():
            raise TaskCancelled
        self.post_message(RuntimeSignal(event))

    def _request_approval(self, tool_name: str, arguments: dict) -> bool:
        if self._cancel_requested.is_set():
            return False
        request = PendingApproval(tool_name, arguments)
        self.post_message(ApprovalRequested(request))
        return request.wait(self._cancel_requested)

    def _get_runtime(self) -> AgentRuntime:
        if self._runtime is None:
            self._runtime = create_runtime(self.runtime_name, self.project_root)
        return self._runtime

    def on_runtime_signal(self, message: RuntimeSignal) -> None:
        event = message.event
        self.query_one("#evidence-rail", EvidenceRail).observe(event)
        timestamp = _format_event_time(event.timestamp)
        style = {
            RuntimeEventKind.FAILED: "bold #D36B5D",
            RuntimeEventKind.COMPLETED: "bold #A6B68F",
            RuntimeEventKind.TEST_RESULT: "#D6A15D",
            RuntimeEventKind.DIFF: "#D97757",
        }.get(event.kind, "#E8E3DA")
        self.query_one("#task-log", RichLog).write(
            Text.assemble((f"{timestamp}  ", "dim #726C63"), (event.message, style))
        )

        if event.kind is RuntimeEventKind.DIFF:
            diff_content = _extract_diff(event.payload)
            if diff_content:
                self.query_one("#diff-viewer", DiffViewer).show_diff(diff_content)
        if event.kind in {
            RuntimeEventKind.TEST_RESULT,
            RuntimeEventKind.APPROVAL,
            RuntimeEventKind.RETRY,
            RuntimeEventKind.FAILED,
        }:
            detail = _event_detail(event)
            self.query_one("#verify-log", RichLog).write(
                Text.assemble((f"{timestamp}  ", "dim #726C63"), (detail, style))
            )

    def on_approval_requested(self, message: ApprovalRequested) -> None:
        request = message.request
        if self._cancel_requested.is_set():
            request.resolve(False)
            return
        if self._pending_approval is not None:
            request.resolve(False)
            return
        self._pending_approval = request
        event = RuntimeEvent(
            RuntimeEventKind.APPROVAL,
            LifecycleStage.MODIFY,
            f"等待审批 · {request.tool_name}",
            {"tool": request.tool_name, "arguments": request.arguments},
        )
        self.query_one("#evidence-rail", EvidenceRail).observe(event)
        self.query_one("#verify-log", RichLog).write(
            Text.assemble(
                (f"{_format_event_time(event.timestamp)}  ", "dim #726C63"),
                (f"APPROVAL  {request.tool_name} awaiting decision", "bold #D6A15D"),
            )
        )
        if request.tool_name == "apply_patch":
            diff_content = _extract_diff({"arguments": request.arguments})
            if diff_content:
                self.query_one("#diff-viewer", DiffViewer).show_diff(diff_content)
        self._set_status(
            f"APPROVAL  ·  review {request.tool_name} before it runs",
            "warning",
        )
        self._update_header("APPROVAL")
        self.push_screen(ApprovalModal(request), self._approval_decided)

    def _approval_decided(self, approved: bool | None) -> None:
        request = self._pending_approval
        if request is None:
            return
        self._pending_approval = None
        decision = bool(approved) and not self._cancel_requested.is_set()
        request.resolve(decision)
        label = "APPROVED" if decision else "DENIED"
        style = "bold #A6B68F" if decision else "bold #D36B5D"
        self.query_one("#verify-log", RichLog).write(
            Text(f"{label}  {request.tool_name}", style=style)
        )
        if self._task_running and not self._cancel_requested.is_set():
            self._set_status("RUNNING  ·  approval recorded; resuming task", "active")
            self._update_header("RUNNING")

    def on_runtime_finished(self, message: RuntimeFinished) -> None:
        result = message.result
        try:
            self.store.sync_history(self.session_id, result.history)
        except Exception as exc:
            self.on_runtime_crashed(RuntimeCrashed(exc))
            return
        self.history = result.history
        self.query_one("#evidence-rail", EvidenceRail).finish(result.success)
        if result.summary:
            self.query_one("#task-log", RichLog).write(
                Text.assemble(
                    ("AGENT  ", "bold #A6B68F"),
                    (result.summary, "#E8E3DA"),
                )
            )
        state = "PASS" if result.success else "FAILED"
        tone = "passed" if result.success else "failed"
        self._set_status(
            f"{state}  ·  {result.attempts} attempt(s)  ·  session {self.session_id}",
            tone,
        )
        self._finish_task(state)

    def on_runtime_crashed(self, message: RuntimeCrashed) -> None:
        self.query_one("#evidence-rail", EvidenceRail).finish(False)
        self.query_one("#verify-log", RichLog).write(
            Text(f"Runtime failed: {message.error}", style="bold #D36B5D")
        )
        self._set_status(f"FAILED  ·  {message.error}", "failed")
        self._finish_task("FAILED")

    def on_runtime_cancelled(self, _message: RuntimeCancelled) -> None:
        self.query_one("#evidence-rail", EvidenceRail).finish(False)
        self.query_one("#verify-log", RichLog).write(
            Text("CANCELLED  Task stopped by user.", style="bold #D6A15D")
        )
        self._set_status("CANCELLED  ·  task stopped at a safe boundary", "warning")
        self._finish_task("CANCELLED")

    def _finish_task(self, state: str) -> None:
        self._task_running = False
        self._pending_approval = None
        self._set_controls_disabled(False)
        self._update_header(state)
        self.query_one("#task-input", Input).focus()

    def _set_controls_disabled(self, disabled: bool) -> None:
        self.query_one("#task-input", Input).disabled = disabled
        self.query_one("#runtime-select", Select).disabled = disabled
        self.query_one("#mode-select", Select).disabled = disabled

    def _set_status(self, text: str, tone: str) -> None:
        widget = self.query_one("#status-line", Static)
        widget.update(text)
        widget.set_classes(f"tone-{tone}")

    def _update_header(self, state: str) -> None:
        self.query_one("#mission-header", MissionHeader).set_context(
            runtime_name=self.runtime_name,
            session_id=self.session_id,
            project_root=str(self.project_root),
            state=state,
        )

    def action_rerun(self) -> None:
        if not self._last_task:
            self.notify("There is no task to rerun yet.", severity="warning")
            return
        self._start_task(self._last_task)

    def action_clear_evidence(self) -> None:
        self.query_one("#task-log", RichLog).clear()
        self.query_one("#verify-log", RichLog).clear()
        self.query_one("#diff-viewer", DiffViewer).show_empty()
        self.query_one("#evidence-rail", EvidenceRail).reset()
        self._set_status("READY  ·  panels cleared; session history retained", "ready")

    def action_cancel_task(self) -> None:
        if not self._task_running:
            self.notify("There is no running task to cancel.", severity="warning")
            return
        self._cancel_requested.set()
        if self._pending_approval is not None:
            self._pending_approval.resolve(False)
        if isinstance(self.screen, ApprovalModal):
            self.screen.dismiss(False)
        self._set_status(
            "CANCELLING  ·  waiting for the current API/tool call to return",
            "warning",
        )
        self._update_header("CANCELLING")

    def action_quit(self) -> None:
        self._cancel_requested.set()
        if self._pending_approval is not None:
            self._pending_approval.resolve(False)
        self.exit()

    def action_screenshot(self) -> None:
        screenshot_dir = self.project_root / ".codeaegis" / "screenshots"
        screenshot_dir.mkdir(parents=True, exist_ok=True)
        filename = self.save_screenshot(path=str(screenshot_dir))
        self.notify(f"Saved SVG: {filename}")


def _extract_diff(payload: Any) -> str:
    arguments = payload.get("arguments", {}) if isinstance(payload, dict) else {}
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return arguments if arguments.lstrip().startswith("---") else ""
    if isinstance(arguments, dict):
        return str(arguments.get("diff_content", ""))
    return ""


def _format_event_time(value: str, local_tz: tzinfo | None = None) -> str:
    """Render a RuntimeEvent ISO timestamp in the system's local timezone."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(local_tz).strftime("%H:%M:%S")
    except (TypeError, ValueError):
        return value[11:19] if len(value) >= 19 else value


def _approval_preview(arguments: dict[str, Any], max_length: int = 3200) -> Text:
    """Build a bounded, markup-safe argument preview for the change gate."""
    sensitive = {"api_key", "authorization", "password", "secret", "token"}
    lines: list[str] = []
    for key, raw_value in arguments.items():
        value = "***REDACTED***" if key.lower() in sensitive else str(raw_value)
        lines.append(f"{key}\n{value}")
    preview = "\n\n".join(lines) if lines else "No arguments"
    if len(preview) > max_length:
        preview = f"{preview[:max_length]}\n\n… preview truncated ({len(preview)} chars)"
    return Text(preview, style="#E8E3DA")


def _event_detail(event: RuntimeEvent) -> str:
    if event.kind is RuntimeEventKind.TEST_RESULT:
        result = event.payload.get("result") or event.payload.get("failure_info")
        return f"TEST  {str(result)[:1600]}"
    if event.kind is RuntimeEventKind.RETRY:
        return f"HEAL  {event.message}"
    return event.message
