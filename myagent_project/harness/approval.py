"""人工介入式变更审批 (Human-in-the-Loop Change Approval)

当大模型请求调用危险工具时，在终端弹出审批提示，
要求用户确认后才能继续执行。CLI 默认读取 y/n；TUI 等宿主可在当前
执行上下文中注入自己的审批界面，避免多个组件争抢标准输入。
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from rich.console import Console
from rich.panel import Panel

console = Console()

ApprovalHandler = Callable[[str, dict], bool]
_approval_handler: ContextVar[ApprovalHandler | None] = ContextVar(
    "codeaegis_approval_handler",
    default=None,
)


@contextmanager
def activate_approval_handler(handler: ApprovalHandler) -> Iterator[None]:
    """Temporarily route dangerous-tool approvals to ``handler``.

    Context-local routing keeps the existing CLI prompt intact while allowing a
    Textual worker to wait on a modal decision without reading from stdin.
    """
    token = _approval_handler.set(handler)
    try:
        yield
    finally:
        _approval_handler.reset(token)


def _truncate_value(value: str, max_len: int = 200) -> str:
    """截断过长的参数值，避免审批面板内容爆炸。"""
    s = str(value)
    if len(s) > max_len:
        return s[:max_len] + f"\n... (共 {len(s)} 字符，已截断)"
    return s


def prompt_user_for_approval(tool_name: str, arguments: dict) -> bool:
    """在终端显示危险工具拦截警告，并等待用户确认。

    Args:
        tool_name: 被拦截的工具名称。
        arguments: 工具调用参数。

    Returns:
        True 表示用户批准执行，False 表示用户拒绝。
    """
    handler = _approval_handler.get()
    if handler is not None:
        return bool(handler(tool_name, arguments))

    # ── 格式化参数 ──────────────────────────────────────────────
    if arguments:
        args_lines = []
        for k, v in arguments.items():
            truncated = _truncate_value(v)
            args_lines.append(f"  • [bold]{k}[/]: {truncated}")
        args_display = "\n".join(args_lines)
    else:
        args_display = "  (无参数)"

    # ── 渲染审批面板 ────────────────────────────────────────────
    console.print()
    console.print(Panel(
        f"[bold yellow]⚠ 危险工具调用拦截[/]\n\n"
        f"[bold]工具:[/] [cyan]{tool_name}[/]\n"
        f"[bold]参数:[/]\n{args_display}",
        title="🛡️  Security Harness — 安全审批",
        border_style="red",
    ))

    # ── 等待输入 ────────────────────────────────────────────────
    while True:
        try:
            response = console.input(
                r"[bold red]是否允许执行？[/] \[y/n]: "
            ).strip().lower()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]输入中断，默认拒绝。[/]")
            return False

        if response in ("y", "yes"):
            console.print("[green]✅ 已批准，继续执行...[/]\n")
            return True
        elif response in ("n", "no"):
            console.print("[yellow]⛔ 已拒绝。[/]\n")
            return False
        else:
            console.print("[dim]请输入 y (是) 或 n (否)[/]")
