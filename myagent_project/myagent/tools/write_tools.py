"""写文件工具 —— write_file。

属于 dangerous 级别工具，会触发安全沙箱审批流程。
"""

from pathlib import Path

from myagent.config import get_settings


def write_file(path: str, content: str) -> str:
    """向指定相对路径写入（或覆盖）文件内容。

    如果父目录不存在会自动创建。

    Args:
        path: 文件相对路径（相对于项目根目录）。
        content: 要写入的文本内容。

    Returns:
        成功/失败信息字符串。
    """
    root = Path(get_settings().project_root).resolve()
    target = (root / path).resolve()

    # ── 确保父目录存在 ────────────────────────────────────────
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return f"[错误] 无法创建父目录: {exc}"

    # ── 写入文件 ──────────────────────────────────────────────
    try:
        # 如果文件已存在，先记录原有大小
        old_size = target.stat().st_size if target.exists() else 0
        target.write_text(content, encoding="utf-8")
        new_size = len(content.encode("utf-8"))

        if old_size > 0:
            return (
                f"✅ 成功覆盖文件: {path}\n"
                f"   原有大小: {old_size} 字节 → 新大小: {new_size} 字节"
            )
        else:
            return f"✅ 成功创建文件: {path} ({new_size} 字节)"
    except UnicodeEncodeError:
        return f"[错误] 内容包含无法以 UTF-8 编码的字符: {path}"
    except PermissionError:
        return f"[错误] 没有权限写入文件: {path}"
    except Exception as exc:
        return f"[错误] 写入文件失败 ({path}): {exc}"
