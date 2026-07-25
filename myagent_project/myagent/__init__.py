"""myagent — 编程课程智能助教与代码评测平台 v0.9

v0.3 新增:
  - 行级精准补丁应用 (apply_patch / unidiff)
  - Unified Diff 高亮渲染 (diff_renderer)
  - 测试执行与结果解析 (run_test / failure_analyzer)
  - 自愈闭环 (self_healing_loop) —— 自动修 Bug → 跑测试 → 归因 → 再修
  - myagent run 子命令 —— 一键启动自动修复流程

v0.4 新增:
  - SQLite 会话、消息、工具轨迹与审批日志持久化
  - myagent resume 子命令 —— 列出并恢复历史会话
  - chat / run 全流程自动落盘与跨进程续接
  - SelfRuntime / DeepAgentsRuntime 可插拔双运行时
  - RuntimeEvent 五阶段证据链与统一结果契约
  - myagent tui Textual 四窗格任务控制大屏

v0.5.1 新增:
  - Python AST 结构分析与精确符号检索
  - 复用安全 Harness 的只读 MCP Tools 服务
  - Docker 隔离适用边界与后续执行后端决策

v0.6 新增:
  - Local / Docker 可插拔 ExecutionBackend
  - 一次性非 root Docker 工作区、断网、资源与权限限制

v0.7 新增:
  - stdio / Streamable HTTP 外部 MCP Client/Host
  - 外部工具显式白名单、风险映射与 Harness 治理

v0.8 新增:
  - CloudExecutionBackend 与版本化 Job API
  - 脱敏、限额、完整性校验的项目快照上传

v0.9 新增:
  - Tree-sitter 多语言统一结构分析
  - Python、JavaScript/TypeScript、Java、C/C++ 跨语言符号检索

v0.9.1 新增:
  - 可复现的 Docker 执行镜像与容器内测试依赖
  - 默认 Docker 镜像切换为本地构建的 codeaegis-execution
"""

__version__ = "0.9.1"
