"""只读文件工具 —— list_files, read_file。"""

import os
from pathlib import Path

from myagent.config import get_settings


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------

def _project_root() -> Path:
    return Path(get_settings().project_root).resolve()


# ---------------------------------------------------------------------------
# list_files
# ---------------------------------------------------------------------------

def list_files() -> str:
    """列出项目根目录下的所有文件和文件夹结构（树状，跳过硬编码忽略目录）。

    Returns:
        格式化的树状目录字符串。
    """
    root = _project_root()
    if not root.exists():
        return f"[错误] 项目根目录不存在: {root}"

    # 第二阶段可能会扩展为 config 里的忽略列表，这里先硬编码常见忽略目录
    IGNORE = {
        ".git", "__pycache__", ".venv", "venv", "node_modules",
        ".idea", ".vscode", ".mypy_cache", ".pytest_cache",
        "dist", "build", "*.egg-info",
    }

    lines: list[str] = [f"项目根目录: {root}"]

    for dirpath, dirnames, filenames in os.walk(root):
        # 原地修改 dirnames 跳过忽略目录
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORE and not d.startswith("."))

        depth = len(Path(dirpath).relative_to(root).parts)
        indent = "    " * depth
        folder_name = Path(dirpath).name

        if depth == 0:
            lines.append(f"{indent}{folder_name}/")
        else:
            lines.append(f"{indent}├── {folder_name}/")

        for fname in sorted(filenames):
            if fname.startswith("."):
                continue
            lines.append(f"{indent}    ├── {fname}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# read_file
# ---------------------------------------------------------------------------

def read_file(path: str) -> str:
    """读取指定相对路径文件的完整内容。

    Args:
        path: 文件相对路径（相对于项目根目录）。

    Returns:
        文件内容，或错误信息字符串。
    """
    root = _project_root()
    target = (root / path).resolve()

    # 安全检查：不允许读取项目根目录之外的文件
    if not str(target).startswith(str(root)):
        return f"[安全限制] 不允许读取项目根目录之外的文件: {path}"

    if not target.exists():
        return f"[错误] 文件不存在: {path}"

    if target.is_dir():
        return f"[提示] 这是一个目录而非文件: {path}。请使用 list_files 查看其内容。"

    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        try:
            content = target.read_text(encoding="gbk")
        except Exception as exc:
            return f"[错误] 无法解码文件内容 (utf-8/gbk 均失败): {exc}"
    except Exception as exc:
        return f"[错误] 读取文件失败: {exc}"

    # 添加行号前缀，便于大模型理解
    numbered = []
    lines = content.splitlines()
    
    # 增加大文件保护，防止撑爆上下文 Token
    MAX_LINES = 800
    is_truncated = len(lines) > MAX_LINES
    
    for i, line in enumerate(lines[:MAX_LINES], start=1):
        numbered.append(f"{i:>6}│ {line}")

    if is_truncated:
        numbered.append(f"      │ ... (文件超过 {MAX_LINES} 行，已截断显示)")

    header = f"文件: {path}  (共 {len(lines)} 行)"
    return header + "\n" + "\n".join(numbered)
