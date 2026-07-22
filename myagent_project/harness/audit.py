"""可追溯代理执行轨迹 (Auditable Agent Execution Trace)

每一步工具调用与审批动作，强制写入 audit.log 审计文件。
日志采用 JSONL（每行一个 JSON 对象）格式，便于后续检索与分析。
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _get_audit_log_path() -> Path:
    """返回 audit.log 的完整路径（项目根目录下）。

    每次实时读取 settings，确保 PROJECT_ROOT 变更后路径正确。
    """
    from myagent.config import get_settings
    return Path(get_settings().project_root) / "audit.log"


def write_audit_log(
    tool_name: str,
    arguments: dict[str, Any],
    status: str,
    detail: str = "",
) -> None:
    """向 audit.log 追加一条审计记录。

    格式（JSONL）:
        {"timestamp":"...", "tool":"write_file", "arguments":{...},
         "status":"approved|blocked|rejected", "detail":"..."}

    Args:
        tool_name: 工具名称。
        arguments: 工具调用参数（会脱敏处理敏感值）。
        status: 审批结果 —— approved / blocked / rejected。
        detail: 附加说明（如拦截原因）。
    """
    log_path = _get_audit_log_path()

    # ── 参数脱敏：API Key 等敏感字段不写入审计日志 ─────────────
    safe_args = {}
    SENSITIVE_KEYS = {"api_key", "password", "token", "secret", "authorization"}
    for k, v in arguments.items():
        if k.lower() in SENSITIVE_KEYS:
            safe_args[k] = "***REDACTED***"
        else:
            # 长内容截断存储
            sv = str(v)
            safe_args[k] = sv[:500] + "..." if len(sv) > 500 else sv

    entry: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tool": tool_name,
        "arguments": safe_args,
        "status": status,
        "detail": detail,
    }

    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception as exc:
        # 审计日志写入失败不应中断主流程，但输出警告到 stderr
        import sys
        print(
            f"[harness] ⚠ 审计日志写入失败: {exc}\n"
            f"  日志路径: {log_path}",
            file=sys.stderr,
        )

    # v0.4: 当调用发生在持久化会话中时，同步镜像到 SQLite。
    # 动态导入保持 Harness 与未来 Agent Runtime 解耦；镜像失败不得影响安全决策。
    try:
        from myagent.sessions import record_active_approval

        record_active_approval(tool_name, arguments, status, detail)
    except Exception as exc:
        import sys
        print(f"[harness] ⚠ SQLite 审计镜像失败: {exc}", file=sys.stderr)


def read_audit_log(max_lines: int = 50) -> list[dict[str, Any]]:
    """读取最近的 audit.log 记录（用于调试/审查）。

    Args:
        max_lines: 最多返回的行数。

    Returns:
        审计记录列表（最新的在前）。
    """
    log_path = _get_audit_log_path()
    if not log_path.exists():
        return []

    entries: list[dict[str, Any]] = []
    try:
        with open(log_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    except Exception:
        return []

    # 取最后 max_lines 条，反转使最新在前
    return list(reversed(entries[-max_lines:]))


def get_audit_summary() -> str:
    """生成审计摘要（用于 TUI 面板或调试）。"""
    entries = read_audit_log(max_lines=100)
    if not entries:
        return "暂无审计记录。"

    approved = sum(1 for e in entries if e["status"] == "approved")
    blocked = sum(1 for e in entries if e["status"] == "blocked")
    rejected = sum(1 for e in entries if e["status"] == "rejected")

    lines = [
        f"审计记录总数 (最近100条): {len(entries)}",
        f"  ✅ 已批准: {approved}",
        f"  🚫 已阻断: {blocked}",
        f"  ⛔ 已拒绝: {rejected}",
        "─" * 40,
        "最近 10 条:",
    ]
    for e in entries[:10]:
        ts = e["timestamp"][:19].replace("T", " ")
        lines.append(f"  [{ts}] {e['tool']} → {e['status']}")

    return "\n".join(lines)
