"""CLI 主入口 —— Typer 应用，提供 myagent chat 交互式对话。

用法:
    myagent chat                    进入交互式对话
    myagent chat --message "..."    单次问答
    myagent chat --path /path       指定项目根目录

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
from rich.text import Text

from myagent.config import get_settings
from myagent.providers.deepseek import DeepSeekProvider
from myagent.agent_loop import run_agent_loop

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

    # ── 单次问答模式 ───────────────────────────────────────────
    if message:
        _single_shot(provider, message)
        return

    # ── 交互式对话模式 ─────────────────────────────────────────
    _interactive_loop(provider)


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
    console.print(f"\n[bold cyan]🔧 CodeAegis 自动修复引擎 v0.3[/]")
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

    result = run_self_healing(provider, task, settings.project_root, max_attempts)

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
# 子模式
# ═══════════════════════════════════════════════════════════════════════

def _single_shot(provider: DeepSeekProvider, message: str) -> None:
    """单次问答：发送消息 -> 打印结果 -> 退出。"""
    console.print(f"\n[dim]👤 {message}[/]\n")
    run_agent_loop(provider, message)


def _interactive_loop(provider: DeepSeekProvider) -> None:
    """交互式对话循环：readline 风格，支持 /exit、/clear 命令。"""
    history: list[dict[str, object]] = []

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
            history.clear()
            console.print("[dim]🧹 对话历史已清空。[/]\n")
            continue

        # 正常对话
        try:
            history = run_agent_loop(provider, user_input, conversation_history=history)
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


# ═══════════════════════════════════════════════════════════════════════
# 标准入口
# ═══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    app()
