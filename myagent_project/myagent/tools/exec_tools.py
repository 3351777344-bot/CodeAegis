"""命令执行工具 —— execute_command。

属于 dangerous 级别工具，会触发安全沙箱审批流程。
此外，harness 还会对命令内容做模式匹配，拦截危险命令。
"""

import subprocess
from pathlib import Path

from myagent.config import get_settings


# ── 命令执行超时（秒）─────────────────────────────────────────────
DEFAULT_TIMEOUT = 30


def execute_command(command: str) -> str:
    """在项目根目录下执行 shell 命令并返回结果。

    注意：此工具已被 harness 标记为 dangerous，
    执行前必须通过安全策略检查（路径边界 + 命令模式 + 人工审批）。

    Args:
        command: 要执行的 shell 命令字符串。

    Returns:
        命令执行结果，包含退出码、stdout 和 stderr。
    """
    root = Path(get_settings().project_root).resolve()

    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=DEFAULT_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return (
            f"[错误] 命令执行超时（{DEFAULT_TIMEOUT} 秒）\n"
            f"   命令: {command}"
        )
    except FileNotFoundError:
        return (
            f"[错误] 命令未找到，请检查是否已安装相应程序。\n"
            f"   命令: {command}"
        )
    except Exception as exc:
        return f"[错误] 命令执行异常: {exc}"

    # ── 构建输出 ──────────────────────────────────────────────
    lines = [
        f"📍 工作目录: {root}",
        f"📝 命令: {command}",
        f"🔢 退出码: {result.returncode}",
    ]

    has_output = False

    if result.stdout:
        stdout_text = result.stdout.strip()
        # 限制输出长度，防止撑爆上下文
        if len(stdout_text) > 3000:
            stdout_text = stdout_text[:3000] + f"\n... (共 {len(stdout_text)} 字符，已截断)"
        lines.append(f"📤 stdout:\n{stdout_text}")
        has_output = True

    if result.stderr:
        stderr_text = result.stderr.strip()
        if len(stderr_text) > 2000:
            stderr_text = stderr_text[:2000] + f"\n... (共 {len(stderr_text)} 字符，已截断)"
        lines.append(f"⚠ stderr:\n{stderr_text}")
        has_output = True

    if not has_output:
        lines.append("📤 (无输出)")

    return "\n".join(lines)
