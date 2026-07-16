"""风险分层工具治理 (Risk-Tiered Tool Governance)

将所有工具按安全风险分为三级：
  - safe:      只读类操作，默认放行（list_files, read_file, search_text）
  - dangerous: 写操作或命令执行，必须经人工审批（write_file, execute_command）
  - forbidden: 高危操作，直接阻断（网络外访、破坏性命令等）
"""

from enum import Enum


class SecurityLevel(Enum):
    """工具安全等级枚举。"""
    SAFE = "safe"
    DANGEROUS = "dangerous"
    FORBIDDEN = "forbidden"


# ── 工具 → 安全等级映射 ──────────────────────────────────────────────────
# 未知工具默认归类为 forbidden（白名单策略）

TOOL_SECURITY_LEVELS: dict[str, SecurityLevel] = {
    # ── safe: 只读操作，默认放行 ──
    "list_files":      SecurityLevel.SAFE,
    "read_file":       SecurityLevel.SAFE,
    "search_text":     SecurityLevel.SAFE,

    # ── dangerous: 写操作 / 命令执行，需人工审批 ──
    "write_file":      SecurityLevel.DANGEROUS,
    "execute_command": SecurityLevel.DANGEROUS,
}

# ── 禁止的命令模式 ──────────────────────────────────────────────────────
# 当工具为 execute_command 且命令匹配以下模式时，直接阻断

FORBIDDEN_COMMAND_PATTERNS: list[str] = [
    "rm -rf",           # 递归强制删除
    "rm -r",            # 递归删除
    "curl ",            # 网络外访
    "wget ",            # 网络外访
    "nc ",              # netcat 网络连接
    "telnet ",          # 远程登录
    "ssh ",             # 远程 shell
    "scp ",             # 远程文件传输
    "> /dev/",          # 写入设备文件
    "mkfs.",            # 格式化文件系统
    "dd if=",           # 磁盘直接读写
    ":(){ :|:& };:",    # fork 炸弹
    "chmod 777",        # 危险权限
    "> /etc/",          # 写入系统配置
    "shutdown",         # 关机
    "reboot",           # 重启
    "killall",          # 杀进程
    "chown ",           # 更改所有权
    "iptables",         # 防火墙操作
]


def get_tool_security_level(tool_name: str) -> SecurityLevel:
    """查询工具的安全等级。未知工具一律返回 FORBIDDEN（默认拒绝）。"""
    return TOOL_SECURITY_LEVELS.get(tool_name, SecurityLevel.FORBIDDEN)


def is_command_forbidden(command: str) -> tuple[bool, str | None]:
    """检查命令字符串是否包含被禁止的危险模式。

    Returns:
        (is_forbidden, matched_pattern) —— 如果安全则返回 (False, None)。
    """
    cmd_lower = command.lower()
    for pattern in FORBIDDEN_COMMAND_PATTERNS:
        if pattern.lower() in cmd_lower:
            return True, pattern
    return False, None


def register_tool(name: str, level: SecurityLevel) -> None:
    """注册（或覆盖）工具的安全等级。用于第三方扩展工具。"""
    TOOL_SECURITY_LEVELS[name] = level
