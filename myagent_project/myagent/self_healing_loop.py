"""自愈闭环协调器 (Self-Healing Loop)。

轻量协调器，每轮调用 run_agent_loop() 驱动 LLM 自主完成：
  读文件 → 生成 diff → apply_patch → run_test → 分析失败 → 重试

不绕过 run_agent_loop()，不自行调用 LLM Provider。
"""

import ast
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

from myagent.agent_loop import run_agent_loop
from myagent.providers.base import BaseProvider
from myagent.runtimes.base import (
    EventSink,
    LifecycleStage,
    RuntimeEventKind,
    emit_event,
)

console = Console()


# ── Provider 适配器：兼容严格 API（如 DeepSeek） ──────────────
# 不修改 agent_loop.py 和 providers/deepseek.py，在此处拦截修复。

class _ProviderAdapter(BaseProvider):
    """Provider 包装器。

    在调用真正 Provider 前修复消息格式，在返回后修复响应格式。
    修复内容：
      - assistant 消息补上 tool_calls 字段（某些 API 严格要求）
      - tool_call 每个条目补上 type="function"
    """

    def __init__(self, inner: BaseProvider) -> None:
        self._inner = inner
        # 缓存上一轮返回的 tool_calls，用于恢复缺失的 tool_calls 字段
        self._tool_call_cache: dict[str, dict] = {}

    def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
    ) -> dict:
        # ── 修复发送的消息 ──────────────────────────────────────
        messages = _fix_messages(messages, self._tool_call_cache)

        # ── 调用真正 Provider ───────────────────────────────────
        response = self._inner.chat(messages, tools)

        # ── 修复返回的响应 ──────────────────────────────────────
        if response.get("tool_calls"):
            for tc in response["tool_calls"]:
                # 补上 type="function"
                if "type" not in tc:
                    tc["type"] = "function"
                # 缓存起来，后续用于恢复历史消息中的 tool_calls
                self._tool_call_cache[tc["id"]] = dict(tc)

        return response


def _fix_messages(messages: list[dict], cache: dict[str, dict]) -> list[dict]:
    """修复消息列表中的格式问题。

    1. 给后跟 tool 消息的 assistant 消息补上 tool_calls 字段
    2. 给 tool 消息中的 tool_call_id 确保存在（不影响正常流程）
    """
    fixed: list[dict] = []
    i = 0
    while i < len(messages):
        msg = dict(messages[i])  # 浅拷贝，避免修改原始数据

        # 如果 assistant 消息缺少 tool_calls，但后面有 tool 消息
        if msg.get("role") == "assistant" and "tool_calls" not in msg:
            # 查找紧跟着的 tool 消息
            tool_ids: list[str] = []
            j = i + 1
            while j < len(messages) and messages[j].get("role") == "tool":
                tid = messages[j].get("tool_call_id", "")
                if tid:
                    tool_ids.append(tid)
                j += 1

            if tool_ids:
                msg["tool_calls"] = [
                    cache.get(tid, {
                        "id": tid,
                        "type": "function",
                        "function": {"name": "unknown", "arguments": "{}"},
                    })
                    for tid in tool_ids
                ]

        fixed.append(msg)
        i += 1

    return fixed


# ── 自愈 System Prompt ─────────────────────────────────────────────
SYSTEM_PROMPT = """你是 CodeAegis 自动修复引擎 v0.3。

你的任务：修复用户指定的代码问题，并通过测试验证。

可用工具：
- list_files / read_file / search_text  — 探索项目和阅读代码
- apply_patch({diff_content})           — 应用 unified diff 格式的补丁
- run_test({test_command})              — 执行测试（默认 python -m pytest）

工作流程（请自主完成以下步骤）：
1. 使用 read_file 阅读相关源文件，理解代码逻辑
2. 使用 read_file 阅读测试文件，理解测试预期
3. 使用 search_text / list_files 探索相关代码
4. 分析和定位问题原因
5. 调用 apply_patch 应用修复补丁（参数为 unified diff 字符串）
6. 调用 run_test 运行测试验证

Unified Diff 格式示例：
--- a/src/calculator.py
+++ b/src/calculator.py
@@ -1,2 +1,4 @@
 def divide(x, y):
+    if y == 0:
+        return "cannot divide by zero"
     return x / y

请在调用 apply_patch 时将完整的 diff 字符串作为 diff_content 参数传入。

注意：
- 请务必在调用 apply_patch 之前先阅读目标文件，确保 diff 匹配当前文件内容
- 如果测试失败，下一轮我会告诉你具体的错误信息，你继续修复
- 你有最多 3 次修复机会，请仔细分析后再修改
"""


def run_self_healing(
    provider: BaseProvider,
    task: str,
    project_root: str,
    max_attempts: int = 3,
    *,
    event_sink: EventSink | None = None,
    render: bool = True,
) -> dict:
    """执行自愈闭环。

    每轮自愈 = 一次 run_agent_loop() 调用。
    LLM 在 ReAct 循环中自主完成工具调用（read_file → apply_patch → run_test）。

    Args:
        provider: LLM Provider 实例。
        task: 用户描述的修复任务。
        project_root: 项目根目录。
        max_attempts: 最大修复轮次（默认 3）。

    Returns:
        {
            "success": bool,
            "attempts": int,
            "history": list | None,
        }
    """
    # ── 初始化对话历史 ──────────────────────────────────────
    history: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]

    if render:
        _print_header(project_root, max_attempts)

    # 用适配器包装 provider，兼容严格 API（如 DeepSeek）的格式要求
    adapted_provider = _ProviderAdapter(provider)
    error_context = ""

    for attempt in range(1, max_attempts + 1):
        if render:
            console.print(Rule(f"[bold cyan]第 {attempt} 轮修复[/]", style="cyan"))
        emit_event(
            event_sink,
            RuntimeEventKind.RETRY if attempt > 1 else RuntimeEventKind.THINKING,
            LifecycleStage.HEAL if attempt > 1 else LifecycleStage.UNDERSTAND,
            f"第 {attempt} 轮修复",
            {"attempt": attempt, "max_attempts": max_attempts},
        )

        # ── 构造本轮用户消息 ────────────────────────────────
        if attempt == 1:
            user_msg = f"请修复以下问题：\n{task}"
        else:
            user_msg = (
                f"第 {attempt - 1} 轮修复后测试未通过。\n\n"
                f"{error_context}\n\n"
                f"请分析失败原因，重新生成修复方案并验证。"
            )

        # ★ 核心：一次完整的 ReAct 循环
        # LLM 在此过程中自主调用 read_file / apply_patch / run_test
        history = run_agent_loop(
            adapted_provider,
            user_msg,
            conversation_history=history,
            event_sink=event_sink,
            render=render,
        )

        # ── 检测 LLM API 调用失败 ────────────────────────────
        # 如果 history 最后一条消息是 user（说明 LLM 没返回任何响应），
        # 意味着 API 调用失败，继续重试无意义，立即终止
        if history and history[-1].get("role") == "user":
            if render:
                console.print(
                    "[bold red]❌ LLM API 调用失败，终止自愈流程。[/]\n"
                    "[dim]请检查网络连接和 API Key 配置。[/]"
                )
            emit_event(
                event_sink,
                RuntimeEventKind.FAILED,
                LifecycleStage.HEAL,
                "LLM API 调用失败，自愈流程终止",
            )
            return {"success": False, "attempts": attempt, "history": history}

        # ── 从 history 中提取测试结果 ──────────────────────
        test_passed, test_output = _extract_test_result(history)

        if test_passed:
            if render:
                console.print()
                console.print(Panel(
                    f"[bold green]✅ 第 {attempt} 轮修复后测试通过！[/]\n\n"
                    f"{test_output}",
                    title="🎉 修复成功",
                    border_style="green",
                ))
            return {"success": True, "attempts": attempt, "history": history}

        # ── 失败：提取错误上下文 ────────────────────────────
        from myagent.tools.failure_analyzer import analyze_test_failure

        failure_info = analyze_test_failure(test_output)
        error_context = _format_error_context(failure_info, attempt)

        # 打印失败信息
        if render:
            console.print()
            console.print(Panel(
                f"[bold red]❌ 测试未通过 ({failure_info['test_summary'].get('failed', '?')} 个失败)[/]\n\n"
                f"{_format_error_summary(failure_info)}",
                title="🔍 错误分析",
                border_style="red",
            ))
        emit_event(
            event_sink,
            RuntimeEventKind.TEST_RESULT,
            LifecycleStage.HEAL,
            f"第 {attempt} 轮测试未通过",
            {"failure_info": failure_info},
        )

    # ── 超过最大轮次 ────────────────────────────────────────
    if render:
        console.print()
        console.print(Panel(
            f"[bold red]❌ 经过 {max_attempts} 轮修复仍未通过所有测试。[/]",
            title="😞 修复失败",
            border_style="red",
        ))
    return {"success": False, "attempts": max_attempts, "history": history}


# ---------------------------------------------------------------------------
# 内部辅助
# ---------------------------------------------------------------------------

def _print_header(project_root: str, max_attempts: int) -> None:
    """打印自愈引擎启动横幅。"""
    console.print()
    console.print(Panel(
        f"[bold cyan]🔧 CodeAegis 自动修复引擎 v0.3[/]\n"
        f"[dim]项目: {project_root}[/]\n"
        f"[dim]最大修复轮次: {max_attempts}[/]",
        title="🤖 Self-Healing Loop",
        border_style="cyan",
    ))
    console.print()


def _extract_test_result(history: list[dict]) -> tuple[bool, str]:
    """从对话历史中提取最近的 run_test 工具结果。

    Args:
        history: run_agent_loop 返回的完整对话历史。

    Returns:
        (test_passed, test_output) — test_passed 为 True 表示测试通过，
        test_output 是工具的原始输出字符串。
    """
    # 从后往前扫描 history，只关心 run_test 的结果
    for msg in reversed(history):
        if msg.get("role") == "tool":
            content = msg.get("content", "")
            if not content:
                continue

            # 方式1: 解析结构化返回（run_test 返回的 dict 包含 exit_code）
            try:
                parsed = ast.literal_eval(content)
                if isinstance(parsed, dict) and "exit_code" in parsed:
                    raw = parsed.get("raw_output", content)
                    return parsed["success"], raw
            except (ValueError, SyntaxError):
                pass

            # 方式2: 从原始 execute_command 输出中提取退出码
            if "退出码: 0" in content and ("test" in content.lower() or "pytest" in content.lower()):
                return True, content
            if "退出码:" in content and ("test" in content.lower() or "pytest" in content.lower()):
                return False, content

    # 兜底：没有找到 run_test 结果
    return False, ""


def _format_error_context(failure_info: dict, attempt: int) -> str:
    """将失败分析结果格式化为给 LLM 的错误上下文。"""
    parts: list[str] = []
    parts.append(f"=== 第 {attempt} 轮修复失败 ===")

    summary = failure_info.get("test_summary", {})
    parts.append(
        f"测试结果: {summary.get('passed', 0)} passed, "
        f"{summary.get('failed', 0)} failed, "
        f"{summary.get('errors', 0)} errors"
    )

    for i, failure in enumerate(failure_info.get("failures", []), 1):
        parts.append(f"\n--- 失败 {i}: {failure.get('test_name', '?')} ---")
        if failure.get("error_type"):
            parts.append(f"错误类型: {failure['error_type']}")
        if failure.get("error_message"):
            parts.append(f"错误信息: {failure['error_message']}")
        if failure.get("culprit_file"):
            parts.append(f"出错位置: {failure['culprit_file']}:{failure['culprit_line']}")

    return "\n".join(parts)


def _format_error_summary(failure_info: dict) -> str:
    """格式化错误摘要供终端展示。"""
    lines: list[str] = []
    for i, failure in enumerate(failure_info.get("failures", []), 1):
        lines.append(
            f"  [{i}] [bold]{failure.get('test_name', '?')}[/] — "
            f"{failure.get('error_type', 'Error')}: "
            f"{failure.get('error_message', '?')}"
        )
        if failure.get("culprit_file"):
            lines.append(
                f"      → {failure['culprit_file']}:{failure['culprit_line']}"
            )
    return "\n".join(lines)
