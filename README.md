# 编程课程智能助教与代码评测平台

## 一、 项目定位与技术栈选型

### 1.1 项目核心定位
本项目旨在开发一个工作流类似于 ClaudeCode 的本地优先 CLI/TUI Coding Agent 平台。它不是一个简单的聊天机器人，而是一个运行在受控、可审查、可验证的安全执行环境（Harness Engineering）中的“自主 Debug 智能体”。

### 1.2 核心开发工作流
系统将严格执行以下标准软工闭环工作流：

```text
理解项目上下文 ➔ 制定计划 ➔ 读取相关文件 ➔ 搜索代码 ➔ 生成修改方案 (Diff) ➔ 用户确认 ➔ 写入文件 ➔ 运行测试 ➔ 分析错误 (Failure Signal Attribution) ➔ 继续修复 (Self-Healing Loop) ➔ 输出总结
```

### 1.3 核心技术栈
- **核心语言**：Python 3.11+
- **CLI/TUI 界面库**：Rich（用于 CLI 样式美化）、Textual（用于 TUI 界面开发）
- **大模型框架**：LangChain / LangGraph（用于后续 DeepAgentsRuntime 状态机控制）
- **数据库**：SQLite（用于会话持久化与状态恢复）
- **执行与评测环境**：开发期可使用本地执行；不可信学生代码与共享评测环境应通过可插拔 Docker Backend 隔离

## 二、 方案 B 架构设计与解耦原则

为了防止项目深度绑定具体框架导致底层不可控，本项目坚决采用 **方案 B 架构（可插拔 Coding Agent 平台）**：

```text
┌────────────────────────────────────────────────────────┐
│                        CLI / TUI                       │
│  (用户交互、任务输入、diff 展示、确认操作、状态显示)   │
└───────────────────────────┬────────────────────────────┘
                            ▼
┌────────────────────────────────────────────────────────┐
│             Product Harness Control Plane              │
│  (权限策略、路径安全、审计日志、Git 策略、配置管理)    │
└───────────────────────────┬────────────────────────────┘
                            ▼
┌────────────────────────────────────────────────────────┐
│                Agent Runtime Interface                 │
│               (可插拔代理运行时抽象层)                 │
└───────────────────────────┬────────────────────────────┘
              ┌─────────────┴─────────────┐
              ▼                           ▼
┌───────────────────────────┐   ┌───────────────────────────┐
│        SelfRuntime        │   │     DeepAgentsRuntime     │
│(自研教学型最小 Agent 运行时)│   │   (框架增强型运行时)      │
└───────────────────────────┘   └───────────────────────────┘
```

- **安全控制层（Product Harness）** 拥有绝对的控制权，负责拦截高危动作；
- **Agent 运行时（Runtime）** 仅负责长程规划与生成解决策略；两者通过标准 API 桥接。

## 三、 四人串行流水线接力分工蓝图

为了适应“依靠 Agent 干活”且缺乏多人大型协作经验的团队现状，系统将平台功能严格划分为四个串行接力阶段：

| 棒次 | 负责人 | 核心目标 | 对应冻结版本 | 交付物/接力契约 |
| --- | --- | --- | --- | --- |
| 🏁 **第一棒** | 组员 A | 骨架搭建与数据扫描 | 对标 **v0.1** | CLI 入口调通，能正常和大模型对话，且能安全执行只读文件操作。 |
| 🛡️ **第二棒** | 组员 B | 注入安全控制沙箱 (Harness) | 对标 **v0.2** | 构建起完整的“权限拦截安全阀门”，危险工具调用必须通过用户批准。 |
| 🪄 **第三棒** | 组员 C | 补丁修改与测试自愈闭环 | 对标 **v0.3** | **核心 MVP 完工！** 支持 Unified Diff 渲染，能自动跑测试并自主修复 Bug。 |
| 🎨 **第四棒** | 组员 D | 记忆持久化与精美 TUI 大屏 | 对标 **v0.4** | **V0.4 完整交付！** 具备 SQLite 会话管理，支持 Self/DeepAgents 双运行时和 Textual 大屏。 |

## 四、 串行接力模块详细设计与 Handoff Contract

### 🏁 【第一棒】组员 A：骨架搭建与数据扫描 (对标 v0.1)

#### 1. 核心职责与标准正名
- **命令行代理入口 (Command-Line Agent Interface)**：完成 `myagent` 主入口及交互式 `myagent chat` 的路由。
- **多模型供应商适配层 (Multi-Provider Adapter Layer)**：接入 DeepSeek / QWEN 等标准 API，确保底层可无缝切换。
- **受控文件内容检索 (Controlled File Content Retrieval)**：编写 `read_file` 和 `list_files` 基础文件扫描工具。
- **语义与关键词混合检索 (Hybrid Semantic / Keyword Retrieval)**：编写 `search_text` 文件检索工具。

#### 2. 底层架构目录结构 (Handoff 目录基准)
```text
myagent_project/
├── myagent/
│   ├── __init__.py
│   ├── main.py                 # 命令行主入口 (Command-Line Agent Interface)
│   ├── config.py               # 配置加载
│   ├── providers/
│   │   ├── __init__.py
│   │   ├── base.py             # 多模型适配层抽象基类
│   │   └── deepseek.py         # 默认大模型 Provider 实现
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── file_tools.py       # list_files, read_file
│   │   └── search_tools.py     # search_text
│   └── agent_loop.py           # 基础 ReAct 循环或最简 Prompt 交互
└── pyproject.toml
```

#### 3. 接力交付契约 (Handoff Contract)
- **API 契约**：所有的 Tools 必须统一导出为标准字典格式，如：
```python
tools = {
    "list_files": {"func": list_files, "schema": {...}},
    "read_file": {"func": read_file, "schema": {...}}
}
```
- **运行验证**：在终端输入 `myagent chat` ，可以成功和大模型对话，且大模型能够自主调用 `list_files` 打印当前项目树，调用 `read_file` 读取文件。**此阶段系统不具备任何写文件的能力。**

### 🛡️ 【第二棒】组员 B：安全控制沙箱 Harness (对标 v0.2)

#### 1. 核心职责与标准正名
- **风险分层工具治理 (Risk-Tiered Tool Governance)**：注册工具并分类。
  - `safe`: `read_file`, `list_files`, `search_text`（默认放行）
  - `dangerous`: `write_file`, `execute_command`（必须弹窗人工审批）
  - `forbidden`: `rm -rf`, `curl` 网络外访等（直接拦截阻断）
- **人工介入式变更审批 (Human-in-the-Loop Change Approval)**：设计终端审批拦截器。
- **文件系统访问边界控制 (Filesystem Access Boundary Control)**：拦截任何试图越出当前项目根目录的文件读写。
- **可追溯代理执行轨迹 (Auditable Agent Execution Trace)**：每一步工具调用与审批动作，强制写入 `audit.log` 审计文件。

#### 2. 底层挂载逻辑
组员 B 必须在不修改组员 A 的 `agent_loop.py` 主体的前提下，采用“拦截器/装饰器”模式介入工具链：
```python
# myagent/harness/policy_engine.py
def enforce_security_policy(tool_name, arguments):
    # 1. 路径边界检查 (Filesystem Access Boundary Control)
    if "path" in arguments and not is_path_safe(arguments["path"]):
        raise PermissionError("Access blocked: Path is outside of repository boundary!")
        
    # 2. 权限分层治理 (Risk-Tiered Tool Governance)
    level = get_tool_security_level(tool_name)
    if level == "forbidden":
        return {"status": "blocked", "error": "This tool invocation is strictly forbidden."}
    elif level == "dangerous":
        # 3. 人工审批 (Human-in-the-Loop)
        approved = prompt_user_for_approval(tool_name, arguments)
        if not approved:
            return {"status": "rejected", "error": "User rejected this execution."}
            
    # 允许执行，写审计日志 (Auditable Agent Execution Trace)
    write_audit_log(tool_name, arguments)
    return {"status": "approved"}
```

#### 3. 接力交付契约 (Handoff Contract)
- **运行验证**：在大模型试图查看越界文件时（如 `/etc/passwd`），会被直接拦截阻断；在大模型试图调用任何写操作时，终端必须显示拦截警告，并要求输入 `y/n` 才能继续。

### 🪄 【第三棒】组员 C：代码补丁与自愈闭环 (对标 v0.3)

#### 1. 核心职责与标准正名
- **原子化代码片段注入与修补 (Atomic Patching / Diffing)**：模型不执行全文件覆盖，而是利用 `unified diff` 产生精准补丁。
- **人类可审查变更呈现 (Human-Reviewable Change Presentation)**：在写入文件前，用终端高亮渲染展示 Diff。
- **验证反馈回路 (Verification Feedback Loop)**：封装 `run_test` 工具，自动执行本地测试命令（如 `pytest`）。
- **失败信号归因分析 (Failure Signal Attribution)**：抓取测试报错的堆栈信息（Traceback），提炼出错误原因，重新塞入模型上下文。
- **闭环式错误回溯与代码自愈 (Self-Healing Loops)**：模型读取报错并重新设计修补方案，形成“修改 -> 测试 -> 报错 -> 再修改”的闭环，最大循环 3 次，防止 Token 耗尽。

#### 2. 自愈循环控制代码示例
```python
# myagent/agent_loop.py (由组员 C 重构，引入修复回路)
def run_self_healing_loop(task_description):
    turn_limit = 3
    turn = 0
    while turn < turn_limit:
        # 1. 生成修复计划与 Patch
        plan, patch = agent.generate_fix(task_description)
        
        # 2. 呈现 Diff 并由 Harness 拦截确认
        show_diff_to_user(patch) # Human-Reviewable Change Presentation
        if not request_user_approval():
            break
            
        # 3. 应用变更并跑测试 (Verification Feedback Loop)
        apply_patch(patch)
        test_results = run_local_tests()
        
        if test_results["all_passed"]:
            print("Successfully patched and verified!")
            break
            
        # 4. 测试失败，提取报错 (Failure Signal Attribution)
        error_context = extract_failure_signals(test_results["stderr"])
        task_description = f"The previous patch failed. Error details:\n{error_context}. Please generate a new fix."
        turn += 1
```

#### 3. 接力交付契约 (Handoff Contract)
- **运行验证**：创建一个包含 Bug 的 Python 文件，运行 `myagent run "修复此文件的Bug并验证"`。系统能够自动跑测试发现报错，自动拦截展示 Diff 补丁，用户确认后自动修改，并在测试跑通后完美退出。**至此，核心功能闭环已 100% 调通！**

### 🎨 【第四棒】组员 D：持久化会话、运行时与 TUI 大屏 (对标 v0.4)

#### 1. 核心职责与标准正名
- **持久化会话状态存储 (Persistent Session State Storage)**：基于 SQLite 设计，记录所有对话、工具调用轨迹（Trace）和审批日志，支持 `myagent resume`。
- **可插拔代理运行时抽象 (Pluggable Agent Runtime Abstraction)**：设计 Runtime 基类，隔离出 SelfRuntime（前三棒实现的轻量闭环）和 DeepAgentsRuntime（接入外部复杂框架）。
- **终端文本应用界面 (Terminal User Interface)**：使用 Textual/Rich 库开发多窗格终端交互界面。

#### v0.4 冻结状态（组员 D）
- [x] SQLite 持久化会话、完整消息与工具调用 Trace
- [x] Harness 审批日志镜像入库（敏感参数脱敏）
- [x] `myagent resume` 会话列表、ID 前缀解析与跨进程续接
- [x] `chat` / `run` 自动落盘与回归测试
- [x] SelfRuntime / DeepAgentsRuntime 抽象与统一生命周期事件
- [x] Textual 多窗格 TUI、证据轨、后台 Worker 与窄终端响应式布局
- [x] TUI 原生危险操作审批、协作取消与本地时区事件显示

#### 2. TUI 主界面布局设计
组员 D 负责把前三棒实现的底层接口包装进精美的 TUI 面板中：
```text
┌────────────────────────────────────────────────────────────────────────┐
│                           myagent TUI 交互控制大屏                     │
├───────────────────────┬────────────────────────────────────────────────┤
│                       │                                                │
│  [项目结构可视化导航] │               [任务交互流面板]                 │
│                       │                                                │
│   - src/              │ User: 帮我修复 `calculator.py` 中的除零错误。  │
│     - calc.py         │                                                │
│     - test_calc.py    │ Agent: 正在分析代码库并制定计划...             │
│                       │                                                │
├───────────────────────┼────────────────────────────────────────────────┤
│     [验证反馈面板]    │              [变更审查面板 (Diff)]             │
│                       │                                                │
│ pytest results:       │ -  return x / y                                │
│ FAILED (1/10 cases)   │ +  if y == 0: raise ValueError("Div by zero")  │
│ ZeroDivisionError     │ +  return x / y                                │
│                       │                                                │
└───────────────────────┴────────────────────────────────────────────────┘
```

#### 3. 验收标准
- **运行 `myagent tui` 进入交互界面**，在精美的终端分屏中流畅体验“理解 -> 修改 -> 呈现 Diff -> 跑测试 -> 自动修复”的全生命周期，完美应对实训答辩演示。

## 五、 Vibe Coding 人机协同执行规范

由于本团队高度依赖 Agent 辅助编码，各棒负责人在开发时，必须遵守以下 **Vibe Coding 四工具并行提示词（Prompts）规范**，以保障代码稳定性，杜绝 AI 擅自重构：

```text
========================================================================
【Vibe Coding 任务注入规约（每一棒开头必须向 AI 发送此段声明）】
========================================================================
1. 【安全锚定】：你当前正在实现 Local Coding Agent 平台的第 [X] 棒模块。
2. 【严防破坏】：禁止擅自修改任何现有接口、类名或已由前一棒交付的底层逻辑。
3. 【增量模式】：所有新增功能请通过继承、独立工具函数或配置拦截器的形式实现，不得重构前置代码。
4. 【技术隔离】：Product Harness 的安全检测逻辑不得与 Agent Runtime 逻辑发生交叉耦合。
========================================================================
```

在具体的编码环节中，可以依据各自最顺手的 AI 助手调优发送以下提示词模板：

- **ClaudeCode 提示词**：
  > `Please read the standard interface in 'myagent/tools/file_tools.py' first. Build a new controlled function 'apply_patch(diff_content)' strictly under the rule of schema-driven argument validation. Do not modify other tool schemas.`
- **Codex / ZCode / OpenCode 提示词**：
  > `根据方案 B 架构设计，我需要实现一个前置工具调用拦截器。请在不改动工具执行代码的前提下，用装饰器（Decorator）包裹所有工具方法，如果 tool_name 属于危险工具（dangerous），必须阻塞控制台并等待输入 (y/n) 信号。`

## 六、 审计与最终交付物检查清单

实训最终评分将参考大模型完成的 Vibe Coding 能力辅助评测，提交成果时应包含：
- [x] **标准化代码库**：Git 分支演进干净，提交信息（Commit Messages）清晰，完整体现接力棒开发轨迹。
- [ ] **全量 Prompt 对话日志（Session Logs）**：完整保留组员与 AI（ClaudeCode, Cursor 等）交互的会话日志，作为 Vibe Coding 审计基础。
- [ ] **软著申请草稿**：输出包含完整系统架构设计、安全沙箱保护说明以及 60 页前后端核心源代码文档，彰显工程落地标准。

## 七、 v0.5 升级方向：AST、MCP Tools 与 Docker 边界

- AST 分析采用 Python 标准库 `ast`，只解析源码，不导入或执行目标模块；
- MCP Server 作为现有工具注册表的协议适配层，所有调用继续经过 Product Harness；
- 首期 MCP 仅开放只读 safe 工具，写入、命令与测试工具暂不通过 stdio 暴露；
- Docker 不作为 CLI/TUI、AST 或只读 MCP 的强制依赖，但对不可信代码执行属于必要的进程隔离层；
- v0.6 已将 `execute_command` / `run_test` 抽象为 Local、Docker 与可扩展 Cloud Execution Backend。
- v0.6 已完成 Local / Docker Execution Backend；Docker 后端使用一次性临时工作区、非 root、断网和资源限制。
- v0.7 已完成外部 MCP Host；stdio/Streamable HTTP 工具默认关闭并通过显式白名单映射到 Harness 风险等级。
- v0.8 已完成 CloudExecutionBackend、版本化 Job API 和参考云 Docker Worker，模型供应商与执行基础设施保持解耦。
- v0.9 已完成 Tree-sitter 多语言结构分析，统一支持 Python、JavaScript/TypeScript、Java、C/C++。

详细决策见 `myagent_project/docs/architecture-v0.5.md`。
