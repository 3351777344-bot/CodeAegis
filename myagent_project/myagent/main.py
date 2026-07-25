"""CodeAegis CLI entry point for chat, repair, resume, and the V0.4 TUI."""

from __future__ import annotations

import os
import sys
from typing import Any, Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from myagent.config import get_settings
from myagent.providers.deepseek import DeepSeekProvider
from myagent.runtimes import AgentRuntime, RuntimeUnavailableError, create_runtime
from myagent.sessions import (
    AmbiguousSessionError,
    SessionNotFoundError,
    SessionStore,
    SessionSummary,
    activate_session,
)


app = typer.Typer(
    name="myagent",
    help="编程课程智能助教与代码评测平台",
    add_completion=False,
)

if (sys.stdout.encoding or "").upper() != "UTF-8":
    sys.stdout.reconfigure(encoding="utf-8")

console = Console()


@app.callback(invoke_without_command=True)
def _app_callback() -> None:
    """Keep Typer in group mode so subcommand routing remains stable."""


@app.command(name="chat")
def chat(
    message: Optional[str] = typer.Option(
        None,
        "--message", "-m",
        help="单次问答内容（不指定则进入交互模式）",
    ),
    path: Optional[str] = typer.Option(
        None,
        "--path", "-p",
        help="项目根目录路径（覆盖 PROJECT_ROOT 环境变量）",
    ),
    runtime_name: str = typer.Option(
        "self",
        "--runtime", "-r",
        help="代理运行时：self 或 deepagents",
    ),
) -> None:
    """启动交互式对话或单次问答。"""
    _set_project_path(path)
    settings = get_settings()
    _prepare_external_tools(settings)
    _print_welcome(settings)
    runtime = _create_cli_runtime(runtime_name, settings)

    store = SessionStore(project_root=settings.project_root)
    session_id = store.create_session(
        title=message or "交互式对话",
        mode=f"chat:{runtime.name}",
    )
    _print_session_location(store, session_id)

    if message:
        _single_shot(runtime, message, store=store, session_id=session_id)
        return
    _interactive_loop(runtime, store=store, session_id=session_id)


@app.command(name="run")
def run(
    task: str = typer.Argument(
        ...,
        help="要执行的修复任务描述，如 '修复 calculator.py 的除零错误'",
    ),
    path: Optional[str] = typer.Option(
        None,
        "--path", "-p",
        help="项目根目录路径（覆盖 PROJECT_ROOT 环境变量）",
    ),
    max_attempts: int = typer.Option(
        3,
        "--max-attempts", "-a",
        min=1,
        max=20,
        help="SelfRuntime 最大修复轮次（默认 3）",
    ),
    runtime_name: str = typer.Option(
        "self",
        "--runtime", "-r",
        help="代理运行时：self 或 deepagents",
    ),
) -> None:
    """执行代码理解、补丁、测试与自愈闭环。"""
    _set_project_path(path)
    settings = get_settings()
    _prepare_external_tools(settings)
    runtime = _create_cli_runtime(runtime_name, settings)
    console.print("\n[bold cyan]◆ CodeAegis 修复任务[/]")
    console.print(
        f"[dim]运行时: {runtime.display_name}  |  项目: {settings.project_root}[/]"
    )

    store = SessionStore(project_root=settings.project_root)
    session_id = store.create_session(title=task, mode=f"run:{runtime.name}")
    _print_session_location(store, session_id)
    try:
        with activate_session(session_id, store):
            result = runtime.execute(
                task,
                repair=True,
                max_attempts=max_attempts,
                render=True,
            )
    except RuntimeUnavailableError as exc:
        console.print(Text(f"❌ {exc}", style="bold red"))
        raise typer.Exit(code=1)

    store.sync_history(session_id, result.history)
    if result.success:
        console.print(
            f"\n[bold green]✅ Successfully patched and verified![/]  "
            f"(修复轮次: {result.attempts})"
        )
    else:
        console.print(
            f"\n[bold red]❌ Failed after {result.attempts} attempts.[/]"
        )


@app.command(name="resume")
def resume(
    session_id: Optional[str] = typer.Argument(
        None,
        help="要恢复的会话 ID（支持唯一前缀；省略时显示列表并提示选择）",
    ),
    message: Optional[str] = typer.Option(
        None,
        "--message", "-m",
        help="恢复后发送一条消息并退出（不指定则进入交互模式）",
    ),
    path: Optional[str] = typer.Option(
        None,
        "--path", "-p",
        help="项目根目录路径（会话数据库位于该项目的 .codeaegis 目录）",
    ),
    list_only: bool = typer.Option(
        False,
        "--list", "-l",
        help="仅列出最近会话，不进入对话",
    ),
    limit: int = typer.Option(
        20,
        "--limit",
        min=1,
        max=200,
        help="最多列出的会话数",
    ),
    runtime_name: str = typer.Option(
        "self",
        "--runtime", "-r",
        help="恢复会话使用的运行时：self 或 deepagents",
    ),
) -> None:
    """列出并恢复持久化会话。"""
    _set_project_path(path)
    settings = get_settings()
    store = SessionStore(project_root=settings.project_root)

    if session_id is None or list_only:
        sessions = store.list_sessions(limit=limit)
        _print_session_table(sessions)
        if list_only or not sessions:
            return
        try:
            session_id = console.input(
                "[bold cyan]输入要恢复的会话 ID（可输入前缀）:[/] "
            ).strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]已取消恢复。[/]")
            return

    try:
        session = store.get_session(session_id or "")
        history = store.load_history(session.id)
    except (SessionNotFoundError, AmbiguousSessionError) as exc:
        console.print(f"[bold red]❌ {exc}[/]")
        raise typer.Exit(code=1)

    _prepare_external_tools(settings)
    runtime = _create_cli_runtime(runtime_name, settings)
    _print_welcome(settings)
    console.print(
        f"[green]↩ 已恢复会话[/] [bold]{session.id}[/] — {session.title} "
        f"[dim]({session.message_count} 条消息)[/]"
    )
    if message:
        _single_shot(
            runtime,
            message,
            history=history,
            store=store,
            session_id=session.id,
        )
        return
    _interactive_loop(
        runtime,
        history=history,
        store=store,
        session_id=session.id,
    )


@app.command(name="tui")
def tui(
    path: Optional[str] = typer.Option(
        None,
        "--path", "-p",
        help="项目根目录路径（覆盖 PROJECT_ROOT 环境变量）",
    ),
    runtime_name: str = typer.Option(
        "self",
        "--runtime", "-r",
        help="初始代理运行时：self 或 deepagents",
    ),
    session_id: Optional[str] = typer.Option(
        None,
        "--session", "-s",
        help="在 TUI 中恢复指定会话 ID",
    ),
) -> None:
    """启动 V0.4 Textual 任务控制大屏。"""
    _set_project_path(path)
    settings = get_settings()
    _prepare_external_tools(settings)
    try:
        from myagent.tui.app import CodeAegisApp
    except ImportError as exc:
        console.print(
            "[bold red]❌ Textual TUI 未安装。请运行 `pip install -e .`。[/]"
        )
        raise typer.Exit(code=1) from exc

    CodeAegisApp(
        project_root=settings.project_root,
        runtime_name=runtime_name,
        session_id=session_id,
    ).run()


def _single_shot(
    runtime: AgentRuntime,
    message: str,
    *,
    history: Optional[list[dict[str, Any]]] = None,
    store: Optional[SessionStore] = None,
    session_id: Optional[str] = None,
) -> None:
    """Send one message through a runtime and persist the normalized result."""
    console.print(f"\n[dim]👤 {message}[/]\n")
    try:
        if store is not None and session_id is not None:
            with activate_session(session_id, store):
                result = runtime.execute(message, history=history, render=True)
            store.sync_history(session_id, result.history)
        else:
            runtime.execute(message, history=history, render=True)
    except RuntimeUnavailableError as exc:
        console.print(Text(f"❌ {exc}", style="bold red"))
        raise typer.Exit(code=1)


def _interactive_loop(
    runtime: AgentRuntime,
    *,
    history: Optional[list[dict[str, Any]]] = None,
    store: Optional[SessionStore] = None,
    session_id: Optional[str] = None,
) -> None:
    """Readline-style conversation loop shared by chat and resume."""
    current_history = list(history or [])
    console.print(
        "\n[dim]输入你的问题，按 Enter 发送。"
        "  [bold]/exit[/] 退出  [bold]/clear[/] 清空历史[/]\n"
    )
    while True:
        try:
            user_input = console.input("[bold cyan]你:[/] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]👋 再见！[/]")
            break
        if not user_input:
            continue
        if user_input.lower() in ("/exit", "/quit", "/q"):
            console.print("[dim]👋 再见！[/]")
            break
        if user_input.lower() in ("/clear", "/c"):
            current_history.clear()
            if store is not None and session_id is not None:
                store.clear_history(session_id)
            console.print("[dim]🧹 对话历史已清空。[/]\n")
            continue

        try:
            if store is not None and session_id is not None:
                with activate_session(session_id, store):
                    result = runtime.execute(
                        user_input,
                        history=current_history,
                        render=True,
                    )
                current_history = result.history
                store.sync_history(session_id, current_history)
            else:
                result = runtime.execute(
                    user_input,
                    history=current_history,
                    render=True,
                )
                current_history = result.history
        except Exception as exc:
            console.print(f"[bold red]❌ 对话异常:[/] {exc}")
            console.print("[dim]对话历史已保留，可以继续。[/]")


def _set_project_path(path: str | None) -> None:
    if path:
        os.environ["PROJECT_ROOT"] = os.path.abspath(path)
        get_settings.cache_clear()


def _create_cli_runtime(runtime_name: str, settings: Any) -> AgentRuntime:
    """Create a selected runtime while preserving the native provider seam."""
    try:
        provider = (
            DeepSeekProvider()
            if runtime_name.strip().lower() in {"self", "native", "local"}
            else None
        )
        return create_runtime(
            runtime_name,
            settings.project_root,
            provider=provider,
        )
    except Exception as exc:
        console.print(f"[bold red]❌ 初始化运行时失败:[/] {exc}")
        raise typer.Exit(code=1)


def _prepare_external_tools(settings: Any) -> None:
    """Load explicitly enabled MCP tools before a Runtime captures the registry."""
    from myagent.mcp_host import load_external_mcp_tools

    registered, warnings = load_external_mcp_tools(
        settings.project_root,
        enabled=settings.mcp_external_enabled,
        config_file=settings.mcp_config_file,
        timeout=settings.mcp_timeout,
    )
    if registered:
        console.print(
            f"[dim]MCP Host: 已注册 {len(registered)} 个外部工具 "
            f"({', '.join(registered)})[/]"
        )
    for warning in warnings:
        console.print(f"[yellow]⚠ {warning}[/]")


def _print_welcome(settings: Any) -> None:
    title = Text("◆  CodeAegis — 编程课程智能助教", style="bold cyan")
    info = (
        f"模型: [bold]{settings.model_name}[/]  |  "
        f"Base URL: [dim]{settings.base_url}[/]\n"
        f"项目根目录: [dim]{settings.project_root}[/]  |  "
        f"最大轮次: [bold]{settings.max_turns}[/]"
    )
    console.print(Panel(info, title=title, border_style="cyan"))


def _print_session_location(store: SessionStore, session_id: str) -> None:
    console.print(
        f"[dim]会话 ID: [bold]{session_id}[/]  |  "
        f"持久化: {store.db_path}[/]"
    )


def _print_session_table(sessions: list[SessionSummary]) -> None:
    if not sessions:
        console.print("[yellow]暂无可恢复的会话。[/]")
        return
    table = Table(title="CodeAegis 持久化会话", border_style="cyan")
    table.add_column("会话 ID", style="bold cyan", no_wrap=True)
    table.add_column("模式", no_wrap=True)
    table.add_column("标题", overflow="fold")
    table.add_column("消息", justify="right")
    table.add_column("最近更新", no_wrap=True)
    for session in sessions:
        table.add_row(
            session.id,
            session.mode,
            session.title,
            str(session.message_count),
            session.updated_at[:19].replace("T", " "),
        )
    console.print(table)


if __name__ == "__main__":
    app()
