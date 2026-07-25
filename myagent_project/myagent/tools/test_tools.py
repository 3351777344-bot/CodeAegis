"""测试工具 —— run_test。

内部调用 execute_command() 复用第二棒的 Harness 安全通道。
不做裸 subprocess 调用，确保所有安全策略（命令检查、人工审批、审计日志）生效。
"""


def run_test(test_command: str = "python -m pytest") -> dict:
    """执行测试命令并返回结构化结果。

    内部委托 execute_command() 执行，复用 Harness 安全通道。
    默认命令为 "pytest"，会自动发现项目中的测试文件。

    Args:
        test_command: 要执行的测试命令（默认 "python -m pytest"）。

    Returns:
        {
            "success": bool,          # True = 测试全部通过
            "exit_code": int,         # 进程退出码
            "stdout": str,            # 标准输出
            "stderr": str,            # 标准错误
            "raw_output": str,        # 完整原始输出（供 failure_analyzer 使用）
            "summary": str,           # 一行摘要（通过/失败统计）
        }
    """
    from myagent.tools.exec_tools import execute_command

    raw_result = execute_command(test_command)

    # ── 解析 execute_command 的返回格式 ──────────────────────────
    # execute_command 返回格式：
    #   📍 工作目录: ...
    #   📝 命令: ...
    #   🔢 退出码: N
    #   📤 stdout:
    #   ...
    #   ⚠ stderr:
    #   ...

    exit_code = _parse_exit_code(raw_result)
    stdout, stderr = _parse_output_parts(raw_result)

    # ── 构建 summary ───────────────────────────────────────────
    if exit_code == 0:
        summary = "✅ 测试全部通过"
    elif exit_code == 1:
        summary = "❌ 测试运行完成，有失败用例"
    elif exit_code == 2:
        summary = "⚠️  测试中断（如 Ctrl+C 或键盘中断）"
    elif exit_code == 5:
        summary = "⚠️  未发现测试文件"
    else:
        summary = f"❌ 测试异常退出 (exit_code={exit_code})"

    # ── 从 stdout 中提取更精确的通过/失败统计 ──────────────────
    passed, failed, total = _parse_pytest_summary(stdout)
    if total:
        summary = f"{'✅' if failed == 0 else '❌'} 测试: {passed} passed / {failed} failed (共 {total})"

    return {
        "success": exit_code == 0,
        "exit_code": exit_code,
        "stdout": stdout,
        "stderr": stderr,
        "raw_output": raw_result,
        "summary": summary,
    }


# ---------------------------------------------------------------------------
# 内部辅助
# ---------------------------------------------------------------------------

def _parse_exit_code(raw: str) -> int:
    """从 execute_command 输出中提取退出码。"""
    for line in raw.splitlines():
        if "退出码:" in line:
            parts = line.split("退出码:")
            if len(parts) > 1:
                try:
                    return int(parts[1].strip())
                except ValueError:
                    pass
    return -1


def _parse_output_parts(raw: str) -> tuple[str, str]:
    """从 execute_command 输出中分离 stdout 和 stderr。"""
    stdout_parts: list[str] = []
    stderr_parts: list[str] = []
    current_section: str | None = None

    for line in raw.splitlines():
        if line.startswith("📤 stdout:"):
            current_section = "stdout"
            continue
        elif line.startswith("⚠ stderr:"):
            current_section = "stderr"
            continue
        elif (
            line.startswith("📍 ")
            or line.startswith("🧱 ")
            or line.startswith("📝 ")
            or line.startswith("🔢 ")
            or line.startswith("⏱️ ")
            or line.startswith("⏰ ")
        ):
            # 头信息，跳过
            continue
        elif line.startswith("(无输出)"):
            continue

        if current_section == "stdout":
            stdout_parts.append(line)
        elif current_section == "stderr":
            stderr_parts.append(line)

    return "\n".join(stdout_parts), "\n".join(stderr_parts)


def _parse_pytest_summary(stdout: str) -> tuple[int, int, int]:
    """从 pytest stdout 中提取通过/失败/总数统计。

    匹配格式:
        "= 3 passed, 2 failed in 0.45s ="
        "= 5 passed in 0.12s ="
        "= 1 failed in 0.03s ="
        "= 2 passed, 1 error in 0.5s ="
    """
    import re
    for line in stdout.splitlines():
        if "passed" not in line and "failed" not in line and "error" not in line:
            continue
        # 用 findall 提取所有 (数字, 状态) 对
        pairs = re.findall(r"(\d+)\s+(passed|failed|error)", line)
        if not pairs:
            continue
        passed = failed = errors = 0
        for count_str, status in pairs:
            count = int(count_str)
            if status == "passed":
                passed += count
            elif status == "failed":
                failed += count
            elif status == "error":
                errors += count
        total = passed + failed + errors
        if total > 0:
            return passed, failed + errors, total
    return 0, 0, 0
