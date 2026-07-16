"""人工介入式变更审批 (Human-in-the-Loop Change Approval)

当大模型请求调用危险工具时，在终端弹出审批提示，
要求用户输入 y/n 确认后才能继续执行。
"""

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

console = Console()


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
                "[bold red]是否允许执行？[/] \[y/n]: "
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
