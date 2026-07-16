"""搜索工具 —— search_text（关键字检索）。"""

import os
from pathlib import Path

from myagent.config import get_settings


def search_text(keyword: str) -> str:
    """在项目中递归搜索包含指定关键字的文本文件。

    忽略二进制文件、隐藏目录、以及常见非源码目录。

    Args:
        keyword: 搜索关键字（大小写不敏感）。

    Returns:
        格式化的匹配结果，显示文件路径、行号和匹配行内容。
    """
    if not keyword.strip():
        return "[提示] 搜索关键字不能为空。"

    root = Path(get_settings().project_root).resolve()
    if not root.exists():
        return f"[错误] 项目根目录不存在: {root}"

    IGNORE_DIRS = {
        ".git", "__pycache__", ".venv", "venv", "node_modules",
        ".idea", ".vscode", ".mypy_cache", ".pytest_cache",
        "dist", "build",
    }

    # 常见的文本文件扩展名；也尝试无扩展名的文件（如 Makefile, Dockerfile）
    TEXT_EXTENSIONS = {
        ".py", ".toml", ".yaml", ".yml", ".json", ".md", ".txt",
        ".cfg", ".ini", ".env", ".sh", ".bat", ".js", ".ts",
        ".html", ".css", ".xml", ".csv", ".rst", ".sql",
        ".c", ".h", ".cpp", ".hpp", ".java", ".go", ".rs",
    }

    keyword_lower = keyword.lower()
    results: list[str] = []
    matched_files = 0
    matched_lines_total = 0

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORE_DIRS and not d.startswith("."))

        for fname in sorted(filenames):
            filepath = Path(dirpath) / fname
            suffix = filepath.suffix.lower()

            # 跳过明显非文本文件
            if suffix and suffix not in TEXT_EXTENSIONS:
                continue

            try:
                content = filepath.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue  # 无法读取，跳过

            matched_in_file: list[str] = []
            for line_no, line in enumerate(content.splitlines(), start=1):
                if keyword_lower in line.lower():
                    matched_in_file.append(f"      {line_no:>5}│ {line.strip()[:200]}")

            if matched_in_file:
                matched_files += 1
                matched_lines_total += len(matched_in_file)
                rel_path = filepath.relative_to(root)
                results.append(f"  📄 {rel_path}  ({len(matched_in_file)} 处匹配)")
                results.extend(matched_in_file)
                results.append("")  # 空行分隔文件

    if not results:
        return f"未找到包含 \"{keyword}\" 的文件。"

    header = (
        f"搜索: \"{keyword}\"  →  共 {matched_files} 个文件，"
        f"{matched_lines_total} 处匹配\n"
        f"{'─' * 60}"
    )
    return header + "\n" + "\n".join(results)
