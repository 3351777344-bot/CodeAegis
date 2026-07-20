"""文件系统访问边界控制 (Filesystem Access Boundary Control)

拦截任何试图越出当前项目根目录的文件读写操作。
采用路径规范化 + 前缀匹配策略，防止 ../ 路径穿越攻击。
"""

import os
from pathlib import Path

from myagent.config import get_settings


def _get_project_root() -> Path:
    """获取规范化的项目根目录（每次实时读取，支持运行时切换）。"""
    return Path(get_settings().project_root).resolve()


def is_path_safe(path: str) -> bool:
    """检查给定相对路径经过规范化后是否仍在项目根目录内。

    原理：将 '项目根目录' + '用户给定相对路径' 拼接后调用 resolve()，
    再检查结果是否以项目根目录为前缀。

    Args:
        path: 用户（或大模型）提交的文件相对路径。

    Returns:
        True 表示路径安全，False 表示路径越界。
    """
    root = _get_project_root()

    try:
        target = (root / path).resolve()
    except (OSError, ValueError):
        # 路径包含非法字符或操作系统无法解析
        return False

    # 统一使用 os.path.commonpath 做前缀判断，比字符串比较更可靠
    try:
        common = os.path.commonpath([str(root), str(target)])
        return common == str(root)
    except (ValueError, OSError):
        return False


def validate_path(path: str) -> None:
    """验证路径安全性。不通过则抛出 PermissionError。

    Raises:
        PermissionError: 当路径越界时。
    """
    if not is_path_safe(path):
        root = _get_project_root()
        raise PermissionError(
            f"🚫 文件系统访问越界！\n"
            f"   请求路径: {path}\n"
            f"   项目边界: {root}\n"
            f"   此操作已被安全沙箱阻断。"
        )
