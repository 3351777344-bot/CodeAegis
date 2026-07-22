"""失败归因分析 —— 从测试失败输出中提取结构化错误信息。

解析 pytest 的标准输出格式，定位失败测试、错误类型和出错的源代码位置。
不注册到 tools 字典，由 self_healing_loop.py 直接导入调用。
"""

import re
from typing import Any


def analyze_test_failure(raw_output: str) -> dict:
    """解析 pytest 测试输出，提取失败归因信息。

    Args:
        raw_output: execute_command 返回的完整原始输出。

    Returns:
        {
            "has_failure": bool,              # 是否有失败
            "test_summary": {
                "total": int,                 # 总用例数
                "passed": int,                # 通过数
                "failed": int,                # 失败数
                "errors": int,                # 错误数
            },
            "failures": [
                {
                    "test_name": str,         # 失败测试函数名
                    "error_type": str,        # 异常类型 (如 ZeroDivisionError)
                    "error_message": str,     # 异常信息
                    "traceback": list[str],   # Traceback 行
                    "culprit_file": str,      # 出错源文件（可能为空）
                    "culprit_line": int,      # 出错行号（可能为 0）
                }
            ],
            "raw_sections": {                 # 原始文本分段
                "failures_section": str,      # FAILURES 段落
                "errors_section": str,        # ERRORS 段落
                "short_summary": str,         # 末尾的简短摘要
            },
        }
    """
    result: dict[str, Any] = {
        "has_failure": False,
        "test_summary": {"total": 0, "passed": 0, "failed": 0, "errors": 0},
        "failures": [],
        "raw_sections": {},
    }

    if not raw_output or not raw_output.strip():
        return result

    # ── 提取各段落 ──────────────────────────────────────────
    sections = _split_pytest_output(raw_output)
    result["raw_sections"] = sections

    # ── 解析 total/passed/failed/errors ─────────────────────
    summary = _extract_short_summary(sections.get("short_summary", ""))
    result["test_summary"] = summary

    # ── 解析单个失败 ────────────────────────────────────────
    parsed_failures: list[dict] = []

    for section_key in ("failures_section", "errors_section"):
        section_text = sections.get(section_key, "")
        if not section_text.strip():
            continue

        # 按 "_____________________________ " 分割各个测试
        blocks = _split_failure_blocks(section_text)
        for block in blocks:
            failure = _parse_single_failure(block)
            if failure:
                parsed_failures.append(failure)

    result["failures"] = parsed_failures
    result["has_failure"] = len(parsed_failures) > 0 or summary["failed"] > 0

    return result


# ---------------------------------------------------------------------------
# 内部辅助
# ---------------------------------------------------------------------------

def _split_pytest_output(raw: str) -> dict[str, str]:
    """将 pytest 输出拆分为 FAILURES / ERRORS / short summary 段落。"""
    result: dict[str, str] = {
        "failures_section": "",
        "errors_section": "",
        "short_summary": "",
    }

    # 提取 short summary（末尾的 "= N passed/X failed in X.XXs =")
    summary_match = re.search(
        r"={3,}\s+.*\d+\s+(?:passed|failed|error).*=+\s*$",
        raw,
        re.MULTILINE,
    )
    if summary_match:
        result["short_summary"] = summary_match.group(0)

    # 提取 FAILURES 段落
    failures_match = re.search(
        r"={3,}\s*FAILURES\s*={3,}(.*?)(?=\n={3,}\s*(?:ERRORS|short test summary)|\Z)",
        raw,
        re.DOTALL,
    )
    if failures_match:
        result["failures_section"] = failures_match.group(1).strip()

    # 提取 ERRORS 段落
    errors_match = re.search(
        r"={3,}\s*ERRORS\s*={3,}(.*?)(?=\n={3,}\s*(?:short test summary)|\Z)",
        raw,
        re.DOTALL,
    )
    if errors_match:
        result["errors_section"] = errors_match.group(1).strip()

    return result


def _split_failure_blocks(section_text: str) -> list[str]:
    """将 FAILURES/ERRORS 段落按测试分割为独立块。

    每个块由一行由至少 10 个下划线构成的分隔线隔开，形如:
        _____________________________ test_sub _______________________________
    """
    lines = section_text.splitlines()
    blocks: list[str] = []
    current: list[str] = []

    for line in lines:
        # 分隔线检测：去掉首尾空格后，至少 10 个字符且下划线占比 > 70%
        stripped = line.strip()
        if len(stripped) >= 10:
            underscore_count = sum(1 for c in stripped if c == "_")
            if underscore_count >= len(stripped) * 0.7:
                # 遇到分隔线时，保存当前块并开始新块
                if current:
                    blocks.append("\n".join(current))
                    current = []
                # 从分隔线中提取测试名（去掉首尾的下划线，保留内部的下划线）
                test_name = stripped.strip("_ ").strip()
                if test_name:
                    current.append(test_name)
                continue
        current.append(line)

    if current:
        blocks.append("\n".join(current))

    return [b.strip() for b in blocks if b.strip()]


def _parse_single_failure(block: str) -> dict | None:
    """解析单个失败块，提取 test_name / error_type / culprit 等。"""
    if not block:
        return None

    lines = block.splitlines()
    if not lines:
        return None

    # ── 提取 test_name ──────────────────────────────────────
    test_name = ""
    # 优先取第一行（由 _split_failure_blocks 从分隔线提取的测试名）
    for line in lines[:3]:
        line = line.strip()
        if line and not line.startswith(("def ", "class ", "    ")):
            test_name = line
            break

    # ── 提取 E 开头的行（错误类型和消息） ─────────────────
    error_type = ""
    error_message = ""
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("E "):
            # E       ZeroDivisionError: division by zero
            # E       assert (5 - 3) == 10
            error_line = stripped[2:].strip()
            if ":" in error_line and not error_line.startswith("assert"):
                parts = error_line.split(":", 1)
                error_type = parts[0].strip()
                error_message = parts[1].strip()
            elif not error_type:
                # 可能是 assert 详情行
                error_message = error_line
        elif ":" in stripped and not stripped.startswith((" ", "E", ">", "def", "class", "__")):
            # 从 "src/file.py:N: ErrorType" 提取 error_type
            if not error_type:
                parts = stripped.split(":", 2)
                if len(parts) >= 3:
                    potential_type = parts[-1].strip()
                    if potential_type and potential_type[0].isupper():
                        error_type = potential_type

    # ── 提取 Traceback ─────────────────────────────────────
    tb_lines: list[str] = []
    in_tb = False
    for line in lines:
        if line.strip().startswith("E "):
            in_tb = True
        elif in_tb and not line.strip().startswith("_"):
            tb_lines.append(line)

    # ── 提取 culprit（File "xxx", line N） ────────────────
    culprit_file = ""
    culprit_line = 0

    # 方式1: 从 E 行之后找 "file.py:N: ErrorType" 形式的行
    for line in lines:
        # 匹配 "src/calculator.py:2: ZeroDivisionError"
        m = re.match(r"^\s*(\S+\.py):(\d+):\s*\w+", line)
        if m:
            culprit_file = m.group(1)
            culprit_line = int(m.group(2))
            break

    # 方式2: 如果没找到，从 Traceback 中找 File "..."
    if not culprit_file:
        for line in lines:
            m = re.search(r'File\s+"([^"]+)",\s*line\s+(\d+)', line)
            if m:
                culprit_file = m.group(1)
                culprit_line = int(m.group(2))
                break

    return {
        "test_name": test_name,
        "error_type": error_type,
        "error_message": error_message,
        "traceback": tb_lines,
        "culprit_file": culprit_file,
        "culprit_line": culprit_line,
    }


def _extract_short_summary(summary_line: str) -> dict[str, int]:
    """从 pytest 简短摘要行提取统计数字。

    示例:
        "= 3 passed, 2 failed in 0.45s ="
        "= 5 passed in 0.12s ="
        "= 1 failed in 0.03s ="
    """
    result = {"total": 0, "passed": 0, "failed": 0, "errors": 0}

    if not summary_line:
        return result

    pairs = re.findall(r"(\d+)\s+(passed|failed|error)", summary_line)
    for count_str, status in pairs:
        count = int(count_str)
        if status == "passed":
            result["passed"] = count
        elif status == "failed":
            result["failed"] = count
        elif status == "error":
            result["errors"] = count

    result["total"] = result["passed"] + result["failed"] + result["errors"]
    return result
