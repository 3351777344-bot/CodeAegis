# CodeAegis v0.5：Docker、AST 与 MCP Tools 架构决策

## 结论

Docker **不作为 CodeAegis CLI/TUI、AST 分析或只读 MCP 服务的强制依赖**。这些能力在宿主机运行更轻量，也更适合课堂开发环境。

但当 CodeAegis 执行来源不可信的学生代码、测试或模型生成命令时，Docker（或同等级别的进程隔离机制）应视为生产/评测环境的必要能力。现有 Harness 提供工具白名单、路径校验、人工审批和审计，但它不是操作系统安全边界：

- `execute_command` 使用宿主机 shell，子进程继承当前用户权限；
- `run_test` 执行的测试代码可以直接访问宿主文件、网络和进程；
- 路径参数校验无法约束命令或测试运行后的任意系统调用；
- 命令字符串黑名单无法覆盖编码、间接调用和依赖脚本等绕过方式。

因此，不应简单地“把整个 CodeAegis 放进 Docker”，而应把 **Execution Backend** 做成可插拔层，只隔离需要执行代码的工具。

## 决策矩阵

| 场景 | Docker 必要性 | 建议 |
| --- | --- | --- |
| CLI/TUI 与模型对话 | 低 | 宿主机运行 |
| 文件读取、文本搜索 | 低 | Harness 路径边界即可 |
| Python AST 解析 | 低 | 使用标准库 `ast`，不导入目标模块 |
| 本地 stdio MCP 只读工具 | 低 | 宿主机运行，仅暴露 safe 工具 |
| 团队自有、可信仓库的测试 | 中 | 开发期可使用 Local Backend，并明确标记 trusted-only |
| 学生提交、第三方仓库、未知依赖 | 高 | 默认使用 Docker Backend |
| 公网或多人共享评测服务 | 必须 | Docker 仍需配合宿主加固、配额和作业队列 |

## 推荐演进

### 阶段 1（本次 v0.5）

- 新增 `analyze_python_ast` 与 `find_python_symbol` 两个只读工具；
- 所有 AST 请求继续经过 Harness 路径边界和审计；
- 新增 stdio MCP Server，仅导出 safe 工具；
- MCP 适配层调用现有工具注册表，不复制业务逻辑。

### 阶段 2（已在 v0.6 实现）

在 `myagent/execution/` 引入统一接口：

```python
class ExecutionBackend(Protocol):
    def run(self, command: list[str], *, timeout: int) -> ExecutionResult: ...
```

已提供：

- `LocalExecutionBackend`：仅用于明确可信的本地开发；
- `DockerExecutionBackend`：学生代码与共享评测环境的推荐后端。

`execute_command` 和 `run_test` 已通过此接口执行，Harness 仍在后端之前进行审批和审计。

### Docker Backend 最低安全基线

- 每次任务创建一次性容器，结束后销毁；
- 使用固定、最小化、非 root 镜像；
- `--network none`（确需下载依赖时采用独立受控阶段）；
- `--read-only` 根文件系统，只给工作目录最小写权限；
- `--cap-drop ALL`、`no-new-privileges`；
- 限制 CPU、内存、PID 数、输出大小和执行时间；
- 不挂载 Docker socket，不挂载用户主目录和密钥；
- 将待测项目复制到临时工作区，避免直接读写原仓库；
- 镜像和依赖缓存需要版本固定、漏洞扫描与定期更新。

Docker 能显著降低风险，但不等于完整的恶意代码沙箱。公网多租户场景还应增加专用 Worker、宿主机隔离、任务队列和监控告警。

## MCP 安全边界

当前 MCP Server 只导出：

- `list_files`
- `read_file`
- `search_text`
- `analyze_python_ast`
- `find_python_symbol`
- `analyze_code_structure`
- `find_code_symbol`

没有导出 `write_file`、`apply_patch`、`execute_command` 和 `run_test`。原因是现有危险工具使用交互式 y/n 审批，而 stdio 同时承载 MCP 协议，直接弹出终端审批既可能破坏协议，也无法证明批准来自正确的 MCP 用户。

未来如需开放变更型 MCP Tools，应先实现与 MCP Host 身份绑定的非交互审批通道、调用级授权和审计关联，再按工具逐项开放。
