"""安全控制沙箱 Harness (Product Harness Control Plane)

本模块实现了方案 B 架构中的安全控制层，作为与 Agent Runtime 平级的独立包。
负责：
  - 风险分层工具治理 (Risk-Tiered Tool Governance)
  - 人工介入式变更审批 (Human-in-the-Loop Change Approval)
  - 文件系统访问边界控制 (Filesystem Access Boundary Control)
  - 可追溯代理执行轨迹 (Auditable Agent Execution Trace)

所有安全检查均通过装饰器/拦截器模式注入工具调用链，
不修改 myagent/ 内部主体逻辑。

架构位置:
    myagent_project/
    ├── harness/          ← 安全控制层（本包，独立于 Agent Runtime）
    └── myagent/          ← Agent 运行时
"""

from harness.sandbox import harness_protect
from harness.policy_engine import enforce_security_policy
from harness.classifier import get_tool_security_level, SecurityLevel
from harness.boundary import is_path_safe, validate_path
from harness.approval import activate_approval_handler

__all__ = [
    "harness_protect",
    "enforce_security_policy",
    "get_tool_security_level",
    "SecurityLevel",
    "is_path_safe",
    "validate_path",
    "activate_approval_handler",
]
