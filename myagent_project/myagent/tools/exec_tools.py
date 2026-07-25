"""命令执行工具 —— 通过可插拔 ExecutionBackend 运行。"""

from pathlib import Path

from myagent.config import get_settings
from myagent.execution import (
    ExecutionBackendUnavailable,
    ExecutionResult,
    create_execution_backend,
)


def execute_command(command: str) -> str:
    """在项目根目录下执行 shell 命令并返回结果。

    注意：此工具已被 harness 标记为 dangerous，
    执行前必须通过安全策略检查（路径边界 + 命令模式 + 人工审批）。

    Args:
        command: 要执行的 shell 命令字符串。

    Returns:
        命令执行结果，包含退出码、stdout 和 stderr。
    """
    settings = get_settings()
    root = Path(settings.project_root).resolve()
    try:
        backend = create_execution_backend(settings=settings)
        result = backend.run(
            command,
            project_root=root,
            timeout=settings.execution_timeout,
        )
    except ExecutionBackendUnavailable as exc:
        result = ExecutionResult(
            command=command,
            backend=settings.execution_backend,
            exit_code=127,
            stderr=str(exc),
        )
    except Exception as exc:
        result = ExecutionResult(
            command=command,
            backend=settings.execution_backend,
            exit_code=-1,
            stderr=f"执行后端异常: {exc}",
        )
    return _format_result(result, root)


def _format_result(result: ExecutionResult, root: Path) -> str:
    lines = [
        f"📍 工作目录: {root}",
        f"🧱 执行后端: {result.backend}",
        f"📝 命令: {result.command}",
        f"🔢 退出码: {result.exit_code}",
        f"⏱️ 耗时: {result.duration_seconds:.3f}s",
    ]
    if result.stdout:
        stdout_text = result.stdout.strip()
        if len(stdout_text) > 3000:
            stdout_text = stdout_text[:3000] + f"\n... (共 {len(stdout_text)} 字符，已截断)"
        lines.append(f"📤 stdout:\n{stdout_text}")

    if result.stderr:
        stderr_text = result.stderr.strip()
        if len(stderr_text) > 2000:
            stderr_text = stderr_text[:2000] + f"\n... (共 {len(stderr_text)} 字符，已截断)"
        lines.append(f"⚠ stderr:\n{stderr_text}")

    if result.timed_out:
        lines.append("⏰ 命令执行超时，已终止。")
    if not result.stdout and not result.stderr:
        lines.append("📤 (无输出)")
    return "\n".join(lines)
