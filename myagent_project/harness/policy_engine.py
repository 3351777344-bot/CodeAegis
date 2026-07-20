"""安全策略引擎 (Policy Engine)

聚合所有安全检查逻辑，对外提供统一的 enforce_security_policy() 入口。

检查顺序（按安全优先级）：
  1. 文件系统边界控制  —— 拦截越界路径
  2. 命令内容检查      —— 拦截 execute_command 中的危险命令模式
  3. 权限分层治理      —— 按 safe/dangerous/forbidden 分级处理
  4. 人工审批          —— 对 dangerous 级别工具弹窗确权
  5. 审计记录          —— 全量记录至 audit.log
"""

from harness.classifier import (
    get_tool_security_level,
    is_command_forbidden,
    SecurityLevel,
)
from harness.boundary import is_path_safe
from harness.approval import prompt_user_for_approval
from harness.audit import write_audit_log


def enforce_security_policy(tool_name: str, arguments: dict) -> dict:
    """执行完整的安全策略检查。

    本函数是 Harness 的核心入口。agent_loop 在调用任何工具前，
    必须先通过此函数的检查。

    Args:
        tool_name: 被调用的工具名称。
        arguments: 工具调用参数字典。

    Returns:
        {"status": "approved" | "blocked" | "rejected",
         "error": "..."}  —— status 为 "approved" 时 error 为空字符串。
    """

    # ═══════════════════════════════════════════════════════════════
    # 第 1 关：文件系统访问边界控制
    # ═══════════════════════════════════════════════════════════════
    if "path" in arguments:
        path_val = str(arguments["path"])
        if not is_path_safe(path_val):
            detail = f"路径越界: {path_val}"
            write_audit_log(tool_name, arguments, "blocked", detail)
            return {
                "status": "blocked",
                "error": (
                    f"🚫 安全沙箱拦截 — 路径越界！\n"
                    f"   请求路径: {path_val}\n"
                    f"   此路径不在项目根目录范围内，操作已被阻止。"
                ),
            }

    # ═══════════════════════════════════════════════════════════════
    # 第 2 关：命令内容检查（仅 execute_command）
    # ═══════════════════════════════════════════════════════════════
    if tool_name == "execute_command" and "command" in arguments:
        cmd = str(arguments["command"])
        is_forbidden, matched = is_command_forbidden(cmd)
        if is_forbidden:
            detail = f"禁止命令模式匹配: {matched}"
            write_audit_log(tool_name, arguments, "blocked", detail)
            return {
                "status": "blocked",
                "error": (
                    f"🚫 安全沙箱拦截 — 危险命令！\n"
                    f"   命令: {cmd}\n"
                    f"   匹配禁止模式: '{matched}'\n"
                    f"   此操作已被永久阻断，不可绕过。"
                ),
            }

    # ═══════════════════════════════════════════════════════════════
    # 第 3 关：权限分层治理
    # ═══════════════════════════════════════════════════════════════
    level = get_tool_security_level(tool_name)

    if level == SecurityLevel.FORBIDDEN:
        detail = f"工具 '{tool_name}' 属于 forbidden 级别"
        write_audit_log(tool_name, arguments, "blocked", detail)
        return {
            "status": "blocked",
            "error": (
                f"🚫 安全沙箱拦截 — 禁止工具！\n"
                f"   工具 '{tool_name}' 被安全策略禁止使用。\n"
                f"   此操作已被永久阻断。"
            ),
        }

    # ═══════════════════════════════════════════════════════════════
    # 第 4 关：人工介入式变更审批（仅 dangerous 级别）
    # ═══════════════════════════════════════════════════════════════
    if level == SecurityLevel.DANGEROUS:
        approved = prompt_user_for_approval(tool_name, arguments)
        if not approved:
            write_audit_log(tool_name, arguments, "rejected", "用户拒绝")
            return {
                "status": "rejected",
                "error": f"⛔ 用户拒绝了 '{tool_name}' 的执行请求。",
            }

    # ═══════════════════════════════════════════════════════════════
    # 第 5 关：通过所有检查，记录审计日志
    # ═══════════════════════════════════════════════════════════════
    write_audit_log(tool_name, arguments, "approved", "")
    return {"status": "approved", "error": ""}
