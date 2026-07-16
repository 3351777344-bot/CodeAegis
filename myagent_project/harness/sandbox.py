"""沙箱包装器 (Sandbox Wrapper)

通过装饰器模式将安全策略注入工具调用链。
每个被包装的工具函数在被调用前会先经过安全策略引擎的检查，
只有通过全部检查后才会执行原始函数。

使用方式:
    from harness import harness_protect

    safe_write_file = harness_protect("write_file")(write_file)
    result = safe_write_file(path="test.py", content="print('hello')")
"""

from functools import wraps
from typing import Any, Callable

from harness.policy_engine import enforce_security_policy


def harness_protect(tool_name: str) -> Callable:
    """生成安全装饰器，为工具函数添加完整安全策略拦截。

    装饰器在工具函数执行前调用 enforce_security_policy，根据返回结果：
      - "approved"  → 放行，调用原始函数
      - "blocked"   → 返回错误信息字符串（不调用原始函数）
      - "rejected"  → 返回用户拒绝信息字符串（不调用原始函数）

    Args:
        tool_name: 工具名称（用于安全策略查询和审计日志）。

    Returns:
        装饰器函数。

    Example:
        >>> @harness_protect("write_file")
        ... def write_file(path: str, content: str) -> str:
        ...     with open(path, "w") as f:
        ...         f.write(content)
        ...     return "done"
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(**kwargs: Any) -> str:
            # ── 执行安全策略检查 ────────────────────────────
            try:
                policy_result = enforce_security_policy(tool_name, kwargs)
            except Exception as exc:
                # 策略引擎本身异常 → 安全起见，阻止执行
                return (
                    f"🚫 安全策略引擎异常，操作已阻止。\n"
                    f"   工具: {tool_name}\n"
                    f"   错误: {exc}"
                )

            # ── 未通过 → 返回拒绝信息，不调用原函数 ─────────
            if policy_result["status"] != "approved":
                return policy_result.get("error", "操作被安全策略阻止。")

            # ── 已通过 → 执行原函数 ────────────────────────
            try:
                result = func(**kwargs)
                # 防御：如果工具返回 None，转为空字符串而非 "None"
                return str(result) if result is not None else ""
            except Exception as exc:
                return f"[错误] 工具执行异常 ({tool_name}): {exc}"

        return wrapper
    return decorator
