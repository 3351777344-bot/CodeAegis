"""基础 ReAct (Reasoning + Acting) 循环。

纯原生 Python 实现，不使用任何第三方 Agent 框架。
"""

import json
from typing import Any

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule

from myagent.config import get_settings
from myagent.providers.base import BaseProvider
from myagent.tools import tools as TOOLS

console = Console()


# ---------------------------------------------------------------------------
# 公开入口
# ---------------------------------------------------------------------------

def run_agent_loop(
    provider: BaseProvider,
    user_message: str,
    *,
    conversation_history: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """执行 ReAct 循环，返回更新后的对话历史。

    Args:
        provider: LLM 适配器实例。
        user_message: 用户本次输入。
        conversation_history: 已有的对话历史（可选），新消息会追加到末尾。

    Returns:
        完整的对话历史（包含本次 user + assistant 消息和所有 tool 往返）。
    """
    settings = get_settings()
    history: list[dict[str, Any]] = list(conversation_history) if conversation_history else []

    # 追加用户消息
    history.append({"role": "user", "content": user_message})

    # 构建 tools schema 列表（OpenAI function-calling 格式）
    tool_schemas = _build_tool_schemas()

    for turn in range(1, settings.max_turns + 1):
        # ── 调用 LLM ──────────────────────────────────────────
        try:
            response = provider.chat(history, tools=tool_schemas if tool_schemas else None)
        except RuntimeError as exc:
            console.print(f"[bold red]❌ LLM 调用失败 (第 {turn} 轮):[/] {exc}")
            break

        # ── 追加助手消息 ──────────────────────────────────────
        assistant_msg: dict[str, Any] = {"role": "assistant", "content": response.get("content")}
        history.append(assistant_msg)

        # ── 没有 tool_calls → 最终回答 ───────────────────────
        tool_calls = response.get("tool_calls")
        if not tool_calls:
            _render_assistant(response.get("content") or "")
            break

        # ── 有 tool_calls → 执行工具并追加结果 ───────────────
        _render_tool_calls(tool_calls)

        for tc in tool_calls:
            tool_name = tc["function"]["name"]
            tool_args_str = tc["function"]["arguments"]

            # 解析参数
            try:
                tool_args = json.loads(tool_args_str) if tool_args_str else {}
            except json.JSONDecodeError:
                tool_result = f"[错误] 工具参数 JSON 解析失败: {tool_args_str}"
            else:
                tool_result = _dispatch_tool(tool_name, tool_args)

            # 追加 tool 结果消息
            history.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": str(tool_result),
            })

            _render_tool_result(tool_name, str(tool_result))
    else:
        # 达到最大轮次仍未停止
        console.print(
            f"\n[bold yellow]⚠ 已达到最大轮次 ({settings.max_turns})，强制终止。[/]\n"
            f"[dim]提示: 可通过环境变量 MAX_TURNS 调大上限。[/]"
        )

    return history


# ---------------------------------------------------------------------------
# 内部辅助
# ---------------------------------------------------------------------------

def _build_tool_schemas() -> list[dict[str, Any]]:
    """从 tools 字典提取 OpenAI function-calling 格式的 schema 列表。"""
    schemas: list[dict[str, Any]] = []
    for tool_def in TOOLS.values():
        schema = tool_def["schema"]
        schemas.append({
            "type": "function",
            "function": {
                "name": schema["name"],
                "description": schema["description"],
                "parameters": schema["parameters"],
            },
        })
    return schemas


def _dispatch_tool(name: str, args: dict[str, Any]) -> str:
    """根据 name 查找本地工具函数并执行，返回字符串结果。"""
    tool_def = TOOLS.get(name)
    if tool_def is None:
        return f"[错误] 未知工具: {name}"

    try:
        func = tool_def["func"]
        # 根据工具名传递正确的参数
        if name == "list_files":
            return func()
        elif name == "read_file":
            return func(args.get("path", ""))
        elif name == "search_text":
            return func(args.get("keyword", ""))
        else:
            return func(**args)
    except Exception as exc:
        return f"[错误] 工具执行异常 ({name}): {exc}"


# ---------------------------------------------------------------------------
# Rich 渲染
# ---------------------------------------------------------------------------

def _render_assistant(content: str) -> None:
    """渲染模型的最终回答。"""
    console.print()
    console.print(Panel(
        Markdown(content),
        title="🤖 Assistant",
        border_style="green",
    ))


def _render_tool_calls(tool_calls: list[dict[str, Any]]) -> None:
    """渲染工具调用摘要。"""
    names = [tc["function"]["name"] for tc in tool_calls]
    console.print()
    console.print(Rule(f"🔧 调用工具: {', '.join(names)}", style="cyan"))


def _render_tool_result(name: str, result: str) -> None:
    """渲染工具执行结果（精简显示，避免刷屏）。"""
    # 截断过长结果
    if len(result) > 1200:
        preview = result[:1200] + f"\n... (共 {len(result)} 字符，已截断)"
    else:
        preview = result

    console.print(Panel(
        preview,
        title=f"📋 {name} 结果",
        border_style="blue",
        title_align="left",
    ))
