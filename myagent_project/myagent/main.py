"""CLI 主入口 —— Typer 应用，提供 chat/run/resume 工作流。

用法:
    myagent chat                    进入交互式对话
    myagent chat --message "..."    单次问答
    myagent chat --path /path       指定项目根目录
    myagent resume                  列出并恢复持久化会话

配置通过环境变量 / .env 文件设置:
    API_KEY      - LLM API 密钥
    BASE_URL     - LLM API Base URL (默认 DeepSeek)
    MODEL_NAME   - 模型名称 (默认 deepseek-chat)
    PROJECT_ROOT - 项目根目录 (默认当前目录)
"""

import os
import sys
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from myagent.config import get_settings
from myagent.providers.deepseek import DeepSeekProvider
from myagent.agent_loop import run_agent_loop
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

# 强制 stdout 使用 UTF-8 编码，防止 Windows GBK 终端下 emoji 导致崩溃
if sys.stdout.encoding.upper() != "UTF-8":
    sys.stdout.reconfigure(encoding="utf-8")

console = Console()


# ═══════════════════════════════════════════════════════════════════════
# 应用级回调 —— 强制 Typer 进入 Group 模式，使子命令路由生效
# ═══════════════════════════════════════════════════════════════════════

@app.callback(invoke_without_command=True)
def _app_callback() -> None:
    """无子命令时显示帮助。invoke_without_command=True 保证子命令路由正常。"""


# ═══════════════════════════════════════════════════════════════════════
# chat 子命令
# ═══════════════════════════════════════════════════════════════════════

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
) -> None:
    """启动交互式对话（默认）或单次问答。"""

    # ── 项目根目录 ─────────────────────────────────────────────
    if path:
        os.environ["PROJECT_ROOT"] = os.path.abspath(path)

    settings = get_settings()
    _print_welcome(settings)

    # ── 初始化 Provider ────────────────────────────────────────
    try:
        provider = DeepSeekProvider()
    except Exception as exc:
        console.print(f"[bold red]❌ 初始化 LLM Provider 失败:[/] {exc}")
        raise typer.Exit(code=1)

    store = SessionStore(project_root=settings.project_root)
    session_id = store.create_session(
        title=message or "交互式对话",
        mode="chat",
    )
    _print_session_location(store, session_id)

    # ── 单次问答模式 ───────────────────────────────────────────
    if message:
        _single_shot(provider, message, store=store, session_id=session_id)
        return

    # ── 交互式对话模式 ─────────────────────────────────────────
    _interactive_loop(provider, store=store, session_id=session_id)


# ═══════════════════════════════════════════════════════════════════════
# run 子命令 — 自动修复与自愈闭环（v0.3）
# ═══════════════════════════════════════════════════════════════════════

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
        help="最大修复轮次（默认 3）",
    ),
) -> None:
    """启动自动修复与自愈闭环流程（v0.3 核心功能）。

    系统会自动分析代码 → 生成补丁 → 应用修改 → 运行测试 →
    如果测试失败则分析错误并再次修复，最多重试 max-attempts 次。
    """
    # ── 项目根目录 ─────────────────────────────────────────────
    if path:
        os.environ["PROJECT_ROOT"] = os.path.abspath(path)

    settings = get_settings()
    console.print("\n[bold cyan]🔧 CodeAegis 自动修复引擎 v0.3[/]")
    console.print(f"[dim]模型: {settings.model_name}[/]")
    console.print(f"[dim]项目: {settings.project_root}[/]")
    console.print(f"[dim]最大修复轮次: {max_attempts}[/]\n")

    # ── 初始化 Provider ────────────────────────────────────────
    try:
        provider = DeepSeekProvider()
    except Exception as exc:
        console.print(f"[bold red]❌ 初始化 LLM Provider 失败:[/] {exc}")
        raise typer.Exit(code=1)

    # ── 执行自愈闭环 ───────────────────────────────────────────
    from myagent.self_healing_loop import run_self_healing

    store = SessionStore(project_root=settings.project_root)
    session_id = store.create_session(title=task, mode="run")
    _print_session_location(store, session_id)
    with activate_session(session_id, store):
        result = run_self_healing(provider, task, settings.project_root, max_attempts)
    history = result.get("history") or []
    store.sync_history(session_id, history)

    # ── 输出结果 ──────────────────────────────────────────────
    if result["success"]:
        console.print(
            f"\n[bold green]✅ Successfully patched and verified![/]  "
            f"(修复轮次: {result['attempts']})"
        )
    else:
        console.print(
            f"\n[bold red]❌ Failed after {max_attempts} attempts.[/]"
        )


# ═══════════════════════════════════════════════════════════════════════
# resume 子命令 — SQLite 会话恢复（v0.4）
# ═══════════════════════════════════════════════════════════════════════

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
) -> None:
    """列出并恢复持久化会话（v0.4）。"""
    if path:
        os.environ["PROJECT_ROOT"] = os.path.abspath(path)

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

    try:
        provider = DeepSeekProvider()
    except Exception as exc:
        console.print(f"[bold red]❌ 初始化 LLM Provider 失败:[/] {exc}")
        raise typer.Exit(code=1)

    _print_welcome(settings)
    console.print(
        f"[green]↩ 已恢复会话[/] [bold]{session.id}[/] — {session.title} "
        f"[dim]({session.message_count} 条消息)[/]"
    )

    if message:
        _single_shot(
            provider,
            message,
            history=history,
            store=store,
            session_id=session.id,
        )
        return

    _interactive_loop(
        provider,
        history=history,
        store=store,
        session_id=session.id,
    )


# ═══════════════════════════════════════════════════════════════════════
# 子模式
# ═══════════════════════════════════════════════════════════════════════

def _single_shot(
    provider: DeepSeekProvider,
    message: str,
    *,
    history: Optional[list[dict[str, object]]] = None,
    store: Optional[SessionStore] = None,
    session_id: Optional[str] = None,
) -> None:
    """单次问答：发送消息 -> 打印结果 -> 退出。"""
    console.print(f"\n[dim]👤 {message}[/]\n")
    if store is not None and session_id is not None:
        with activate_session(session_id, store):
            updated_history = run_agent_loop(
                provider,
                message,
                conversation_history=history,
            )
        store.sync_history(session_id, updated_history)
    else:
        run_agent_loop(provider, message, conversation_history=history)


def _interactive_loop(
    provider: DeepSeekProvider,
    *,
    history: Optional[list[dict[str, object]]] = None,
    store: Optional[SessionStore] = None,
    session_id: Optional[str] = None,
) -> None:
    """交互式对话循环：readline 风格，支持 /exit、/clear 命令。"""
    current_history: list[dict[str, object]] = list(history or [])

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

        # 内置命令
        if user_input.lower() in ("/exit", "/quit", "/q"):
            console.print("[dim]👋 再见！[/]")
            break

        if user_input.lower() in ("/clear", "/c"):
            current_history.clear()
            if store is not None and session_id is not None:
                store.clear_history(session_id)
            console.print("[dim]🧹 对话历史已清空。[/]\n")
            continue

        # 正常对话
        try:
            if store is not None and session_id is not None:
                with activate_session(session_id, store):
                    current_history = run_agent_loop(
                        provider,
                        user_input,
                        conversation_history=current_history,
                    )
                store.sync_history(session_id, current_history)
            else:
                current_history = run_agent_loop(
                    provider,
                    user_input,
                    conversation_history=current_history,
                )
        except Exception as exc:
            console.print(f"[bold red]❌ 对话异常:[/] {exc}")
            console.print("[dim]对话历史已保留，可以继续。[/]")


# ═══════════════════════════════════════════════════════════════════════
# 欢迎横幅
# ═══════════════════════════════════════════════════════════════════════

def _print_welcome(settings: object) -> None:
    """打印启动横幅与关键配置信息。"""
    title = Text("🧠  CodeAegis — 编程课程智能助教", style="bold cyan")
    info = (
        f"模型: [bold]{settings.model_name}[/]  |  "
        f"Base URL: [dim]{settings.base_url}[/]\n"
        f"项目根目录: [dim]{settings.project_root}[/]  |  "
        f"最大轮次: [bold]{settings.max_turns}[/]"
    )
    console.print(Panel(info, title=title, border_style="cyan"))


def _print_session_location(store: SessionStore, session_id: str) -> None:
    """Show the resume token without exposing conversation contents."""
    console.print(
        f"[dim]会话 ID: [bold]{session_id}[/]  |  "
        f"持久化: {store.db_path}[/]"
    )


def _print_session_table(sessions: list[SessionSummary]) -> None:
    """Render resumable sessions for humans and CLI demos."""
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
        updated = session.updated_at[:19].replace("T", " ")
        table.add_row(
            session.id,
            session.mode,
            session.title,
            str(session.message_count),
            updated,
        )
    console.print(table)


# ═══════════════════════════════════════════════════════════════════════
# 标准入口
# ═══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    app()
