"""Atomic Patching / Diffing 工具 —— apply_patch。

解析 unified diff 并做行级精准修改（非全文件覆盖）。
使用 unidiff 库接管 diff 解析，避免自写正则的边界错误。
"""

from pathlib import Path
from unidiff import PatchSet

from myagent.config import get_settings


def apply_patch(diff_content: str) -> dict:
    """解析并应用 unified diff 补丁，做行级精准修改。

    处理流程：
      1. 先用 unidiff 解析；若失败则用正则后备解析器
      2. render_diff() 高亮展示给用户（审批已通过后的展示）
      3. 逐个文件应用 hunk（从后往前避免行号偏移）
      4. 新文件自动创建，已有文件行级替换

    Args:
        diff_content: unified format 的补丁字符串。

    Returns:
        {"success": bool, "applied_files": list[str], "error": str}
    """
    # ── 容错预处理：修复 LLM 生成 diff 的常见格式问题 ──────────
    diff_content = _normalize_diff(diff_content)

    # ── 解析 diff（unidiff 优先，失败则用正则后备） ──────────
    try:
        patch = PatchSet(diff_content)
        fallback_patch = None
    except Exception:
        patch = None
        fallback_patch = _parse_diff_fallback(diff_content)
        if not fallback_patch:
            return {"success": False, "applied_files": [], "error": "diff 解析失败：unidiff 和正则后备均无法解析"}

    if patch is not None and not patch:
        return {"success": False, "applied_files": [], "error": "diff 内容为空"}

    # ── 展示 diff 给用户（已通过 Harness 审批，此时是确认后的预览）─
    from myagent.tools.diff_renderer import render_diff
    render_diff(diff_content)

    # ── 逐个文件应用 ──────────────────────────────────────────
    root = Path(get_settings().project_root).resolve()
    applied_files: list[str] = []

    if patch is not None:
        # ── unidiff 路径 ────────────────────────────────────
        for patched_file in patch:
            target_path = (root / patched_file.path).resolve()
            _check_path_safe(target_path, root, patched_file.path, applied_files)

            # 读取原始文件
            original_lines = _read_target_file(target_path, patched_file.path)
            if isinstance(original_lines, dict):
                return original_lines  # 错误 dict

            # 应用所有 hunk（从后往前）
            result_lines = list(original_lines)
            for hunk in reversed(list(patched_file)):
                try:
                    result_lines = _apply_hunk(result_lines, hunk)
                except ValueError as exc:
                    return {
                        "success": False,
                        "applied_files": applied_files,
                        "error": f"hunk 应用失败 ({patched_file.path}): {exc}",
                    }

            # 写入文件
            err = _write_target_file(target_path, patched_file.path, result_lines)
            if err:
                return err
            applied_files.append(patched_file.path)
    else:
        # ── 正则后备路径 ────────────────────────────────────
        for entry in fallback_patch:
            target_path = (root / entry["path"]).resolve()
            _check_path_safe(target_path, root, entry["path"], applied_files)

            original_lines = _read_target_file(target_path, entry["path"])
            if isinstance(original_lines, dict):
                return original_lines

            result_lines = list(original_lines)
            for hunk in reversed(entry["hunks"]):
                try:
                    result_lines = _apply_hunk_flat(result_lines, hunk)
                except ValueError as exc:
                    return {
                        "success": False,
                        "applied_files": applied_files,
                        "error": f"hunk 应用失败 ({entry['path']}): {exc}",
                    }

            err = _write_target_file(target_path, entry["path"], result_lines)
            if err:
                return err
            applied_files.append(entry["path"])

    return {"success": True, "applied_files": applied_files, "error": ""}


# ---------------------------------------------------------------------------
# 内部辅助：单 hunk 应用
# ---------------------------------------------------------------------------

def _apply_hunk(lines: list[str], hunk) -> list[str]:
    """将单个 hunk 应用到行列表中，返回新列表。

    Args:
        lines: 当前文件行列表（带换行符）。
        hunk: unidiff Hunk 对象。

    Returns:
        应用 hunk 后的新行列表。

    Raises:
        ValueError: 上下文行不匹配或行号越界时。
    """
    start = hunk.source_start - 1  # 转为 0-index
    count = hunk.source_length

    # ── 构建替换块 ────────────────────────────────────────────
    replacement: list[str] = []
    source_idx = start  # 当前指向的原始行号

    for line in hunk:
        if line.is_context or line.is_removed:
            # 校验行内容：确保原始文件匹配（防 diff 版本错位）
            if source_idx >= len(lines):
                raise ValueError(
                    f"行号越界: 需要第 {source_idx + 1} 行，但文件只有 {len(lines)} 行"
                )
            expected = lines[source_idx].rstrip("\n").rstrip("\r")
            actual = line.value.rstrip("\n").rstrip("\r")
            if expected != actual:
                # 尝试容错：允许尾随空格差异
                if expected.strip() != actual.strip():
                    raise ValueError(
                        f"文件内容与 diff 上下文不匹配 (第 {source_idx + 1} 行)\n"
                        f"  文件内容: {expected!r}\n"
                        f"  diff 预期: {actual!r}\n"
                        f"  文件可能已被修改，补丁无法应用。"
                    )
            if line.is_context:
                replacement.append(lines[source_idx])  # 保留原始内容（含原有换行符）
            # 删除行：跳过，不加入 replacement
            source_idx += 1
        elif line.is_added:
            # 新增行：直接加入
            replacement.append(line.value)

    # ── 执行替换 ──────────────────────────────────────────────
    if count == 0 and start == 0 and not lines:
        # 空文件 / 新文件：直接设为 replacement
        return replacement
    elif count == 0:
        # 插入（不删除任何行）
        lines[start:start] = replacement
        return lines
    else:
        lines[start:start + count] = replacement
        return lines


# ---------------------------------------------------------------------------
# 内部辅助：应用已解析好的 flat hunk（后备解析器使用）
# ---------------------------------------------------------------------------

def _apply_hunk_flat(lines: list[str], hunk: dict) -> list[str]:
    """将正则后备解析的 flat hunk 应用到行列表中。

    hunk 格式:
        {
            "source_start": int,        # 1-indexed
            "source_length": int,
            "new_start": int,
            "new_length": int,
            "lines": list[              # 按原顺序的 hunk 行
                {"op": " "|"+"|"-", "value": str}
            ]
        }

    op 说明:
        " " → 上下文行（保留原文件内容，用于校验）
        "-" → 删除行（跳过）
        "+" → 新增行（加入 replacement）

    Raises:
        ValueError: 上下文行不匹配或行号越界时。
    """
    start = hunk["source_start"] - 1
    count = hunk["source_length"]

    replacement: list[str] = []
    source_idx = start

    for line_entry in hunk["lines"]:
        op = line_entry["op"]
        value = line_entry["value"]

        if op in (" ", "-"):
            if source_idx >= len(lines):
                raise ValueError(
                    f"行号越界: 需要第 {source_idx + 1} 行，但文件只有 {len(lines)} 行"
                )
            if op == " ":
                expected = lines[source_idx].rstrip("\n").rstrip("\r")
                actual = value.rstrip("\n").rstrip("\r")
                if expected != actual:
                    if expected.strip() != actual.strip():
                        raise ValueError(
                            f"文件内容与 diff 上下文不匹配 (第 {source_idx + 1} 行)\n"
                            f"  文件内容: {expected!r}\n"
                            f"  diff 预期: {actual!r}\n"
                            f"  文件可能已被修改，补丁无法应用。"
                        )
                replacement.append(lines[source_idx])
            source_idx += 1
        elif op == "+":
            replacement.append(value)

    if count == 0 and start == 0 and not lines:
        return replacement
    elif count == 0:
        lines[start:start] = replacement
        return lines
    else:
        lines[start:start + count] = replacement
        return lines


def _check_path_safe(target_path: Path, root: Path, rel_path: str, applied_files: list[str]) -> None:
    """检查路径是否越界，越界则抛出 ValueError。"""
    try:
        common = Path(*target_path.parts[:len(root.parts)])
        if common != root:
            raise ValueError(f"路径越界: {rel_path}")
    except Exception:
        raise ValueError(f"路径越界: {rel_path}")


def _read_target_file(target_path: Path, rel_path: str) -> list[str] | dict:
    """读取目标文件，返回行列表。返回 dict 表示错误。"""
    if target_path.exists():
        try:
            return target_path.read_text(encoding="utf-8").splitlines(keepends=True)
        except Exception as exc:
            return {"success": False, "applied_files": [], "error": f"读取文件失败 {rel_path}: {exc}"}
    return []


def _write_target_file(target_path: Path, rel_path: str, result_lines: list[str]) -> dict | None:
    """写入文件，返回 None 表示成功，dict 表示错误。"""
    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text("".join(result_lines), encoding="utf-8")
    except Exception as exc:
        return {"success": False, "applied_files": [], "error": f"写入文件失败 ({rel_path}): {exc}"}
    return None


# ---------------------------------------------------------------------------
# 正则后备解析器：当 unidiff 无法解析零上下文 hunk 时使用
# ---------------------------------------------------------------------------

def _parse_diff_fallback(diff_content: str) -> list[dict]:
    """用正则表达式解析 unified diff，不依赖 unidiff。

    支持零上下文 hunk（如 @@ -10,1 +11,1 @@ 仅有变更行无上下文行）。

    Returns:
        [
            {
                "path": "src/gradebook.py",
                "hunks": [
                    {
                        "source_start": 1,
                        "source_length": 3,
                        "new_start": 1,
                        "new_length": 4,
                        "lines": [
                            {"op": " ", "value": "def average(scores):\n"},
                            {"op": " ", "value": "    \"\"\"计算平均分。\"\"\"\n"},
                            {"op": "-", "value": "    return sum(scores) / len(scores)\n"},
                            {"op": "+", "value": "    if len(scores) == 0:\n"},
                            {"op": "+", "value": "        return 0\n"},
                            {"op": "+", "value": "    return sum(scores) / len(scores)\n"},
                        ],
                    },
                ],
            },
        ]
    """
    import re

    lines = diff_content.splitlines(keepends=True) or []
    if not lines:
        return []

    entries: list[dict] = []
    current_entry: dict | None = None
    current_hunk: dict | None = None
    in_hunk = False

    # --- hunk 头正则：@@ -start,count +start,count @@ ---
    hunk_header_re = re.compile(r"^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@")

    for line in lines:
        raw = line

        # 文件头
        if raw.startswith("--- "):
            if current_entry is not None:
                entries.append(current_entry)
            current_entry = {"path": "", "hunks": []}
            continue

        if raw.startswith("+++ "):
            if current_entry is not None:
                # 提取路径（去掉 b/ 前缀）
                path = raw[4:].strip().split("b/", 1)[-1] if "b/" in raw else raw[4:].strip()
                current_entry["path"] = path
            continue

        # hunk 头
        m = hunk_header_re.match(raw)
        if m:
            if current_entry is None:
                current_entry = {"path": "unknown", "hunks": []}
            current_hunk = {
                "source_start": int(m.group(1)),
                "source_length": int(m.group(2)) if m.group(2) else 1,
                "new_start": int(m.group(3)),
                "new_length": int(m.group(4)) if m.group(4) else 1,
                "lines": [],
                "_source_consumed": 0,  # 内部计数器：已消耗的源行数
            }
            current_entry["hunks"].append(current_hunk)
            in_hunk = True
            continue

        # hunk 内的行
        if in_hunk and current_hunk is not None:
            if raw.startswith("+") and not raw.startswith("+++"):
                # 新增行不消耗源行计数
                current_hunk["lines"].append({"op": "+", "value": raw[1:]})
            elif raw.startswith("-") and not raw.startswith("---"):
                # 删除行消耗源行计数
                current_hunk["_source_consumed"] += 1
                current_hunk["lines"].append({"op": "-", "value": raw[1:]})
            elif raw.startswith(" "):
                # 上下文行：只在未超过 source_length 时才加入
                current_hunk["_source_consumed"] += 1
                if current_hunk["_source_consumed"] <= current_hunk["source_length"]:
                    current_hunk["lines"].append({"op": " ", "value": raw[1:]})
                # 超过 source_length 的尾随上下文行 → 忽略，hunk 到此结束
            elif raw.startswith("\\"):  # No newline at end of file
                continue
            else:
                # 非 hunk 内容行 → 退出 hunk 状态
                in_hunk = False

    if current_entry is not None:
        entries.append(current_entry)

    return entries


# ---------------------------------------------------------------------------
# 容错预处理：修复 LLM 生成 diff 的常见格式问题
# ---------------------------------------------------------------------------

def _normalize_diff(diff_content: str) -> str:
    """预处理 diff 内容，自动修复 LLM 常见的 diff 格式错误。

    已知问题:
      1. hunk 中的上下文行缺少前导空格
      2. 文件末尾缺失换行符
      3. hunk 头后立即出现非标准行

    Args:
        diff_content: 原始 diff 字符串。

    Returns:
        规范化后的 diff 字符串。
    """
    lines = diff_content.splitlines()
    if not lines:
        return diff_content

    normalized: list[str] = []
    in_hunk = False

    for line in lines:
        stripped = line

        # 检测 hunk 头：@@ -a,b +c,d @@
        if stripped.startswith("@") and len(stripped) > 4:
            in_hunk = True
            normalized.append(stripped)
            continue

        if not in_hunk:
            normalized.append(stripped)
            continue

        # ── 在 hunk 区域内 ──────────────────────────────────

        # 空行 → 保留
        if not stripped:
            normalized.append(stripped)
            continue

        first_char = stripped[0]

        # 已经是合法前缀 → 保留
        if first_char in (" ", "+", "-", "\\"):
            normalized.append(stripped)
            continue

        # 不合法前缀 → 尝试修复：
        # 如果行以 "--- " 或 "+++ " 开头，这是新文件头，重置 hunk 状态
        if stripped.startswith("--- ") or stripped.startswith("+++ "):
            in_hunk = False
            normalized.append(stripped)
            continue

        # 否则：添加前导空格（视为上下文行）
        normalized.append(" " + stripped)

    return "\n".join(normalized) + "\n"
