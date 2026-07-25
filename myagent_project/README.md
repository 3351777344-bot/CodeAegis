# 🧠 CodeAegis — 编程课程智能助教与代码评测平台

> **v0.9 Multi-language AST** — 本地优先、可审计、可恢复的 CLI/TUI Coding Agent 平台

CodeAegis 是一个面向编程课程教学的智能助教平台。经过增量交付，当前已具备安全 Harness、补丁与测试自愈闭环、SQLite 会话持久化、Self/DeepAgents 可插拔运行时、Textual 任务控制大屏，以及只读 AST/MCP 代码理解能力。

---

## ✨ 当前已实现功能（v0.9）

| 模块 | 功能 | 说明 |
|------|------|------|
| 🤖 **ReAct 循环** | Reasoning + Acting 自主决策 | SelfRuntime 由纯原生 Python 实现；可按需切换 DeepAgentsRuntime |
| 📁 **list_files** | 列出项目文件结构 | 树状展示，自动跳过 `.git`、`__pycache__` 等无关目录 |
| 📖 **read_file** | 读取文件内容 | 支持 UTF-8/GBK 编码，带行号显示，含路径穿越安全防护 |
| 🔍 **search_text** | 关键字全文搜索 | 递归搜索项目内所有文本文件，大小写不敏感，按文件分组展示匹配行 |
| 🌳 **Python AST** | 结构分析与符号查找 | 不导入、不执行目标模块，提取类、函数、参数、装饰器、导入与源码位置 |
| 🔗 **MCP Tools** | 标准 stdio 工具服务 | 复用 Harness 导出 7 个只读工具，可接入支持 MCP 的 Host |
| 📦 **ExecutionBackend** | Local / Docker 可插拔执行 | 可信项目可本地运行；未知代码可在一次性受限容器中测试 |
| 🔌 **MCP Host** | 外部 stdio / HTTP 工具接入 | 默认关闭、逐工具白名单、风险映射、命名空间隔离和 Harness 审批 |
| ☁️ **Cloud Execution** | 云 Docker Job API 与参考 Worker | 脱敏项目快照、HTTPS/Bearer 鉴权、轮询/取消和远端容器执行 |
| 🌐 **多语言 AST** | Tree-sitter 统一结构契约 | Python、JS/TS、Java、C/C++ 的符号、导入、语法错误和跨语言检索 |
| 🔌 **多模型适配** | Provider 抽象层 | 基于 OpenAI SDK，默认对接 DeepSeek，通过环境变量一键切换至 Qwen/GPT 等兼容模型 |
| 🎨 **Rich 美化输出** | 彩色控制台渲染 | Markdown 渲染、Panel 气泡面板、Rule 分隔线、工具调用实时展示 |
| ⚙️ **配置管理** | pydantic-settings + .env | API Key / Base URL / 模型名 / 项目根目录 / 最大轮次 均可配置 |
| 🛡️ **安全 Harness** | 分级策略 + 路径边界 + 人工审批 | 危险写入/命令执行必须通过策略检查并留下审计记录 |
| 💾 **SQLite 会话** | 对话状态持久化 | 自动保存 chat/run 消息，支持跨进程恢复 |
| 🔎 **Trace 与审批审计** | 工具调用、结果与审批入库 | 保留完整 provider 消息，同时提供结构化查询表 |
| ↩️ **resume** | 历史会话续接 | 支持会话列表、完整 ID 或唯一前缀恢复 |
| 🔌 **双 Runtime** | Self / DeepAgents 可插拔运行时 | CLI 与 TUI 使用统一事件、历史和结果契约；DeepAgents 为可选依赖 |
| 🖥️ **Textual TUI** | 四窗格任务控制大屏 | 项目树、任务流、验证反馈与 Diff 审查同屏联动，危险操作在原生弹窗中审批 |
| 🧭 **证据链** | 理解 → 修改 → Diff → 测试 → 自愈 | Runtime 事件实时驱动阶段状态，宽屏与窄屏均可操作 |

---

## 🏗️ 技术栈

| 组件 | 选型 | 用途 |
|------|------|------|
| **语言** | Python 3.11+ | — |
| **CLI 框架** | [Typer](https://typer.tiangolo.com/) | 命令行入口，自动生成 help |
| **LLM SDK** | [OpenAI Python SDK](https://github.com/openai/openai-python) | 调用 DeepSeek/Qwen 等兼容接口 |
| **配置** | [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) + python-dotenv | 类型安全的配置加载 |
| **终端渲染** | [Rich](https://rich.readthedocs.io/) | Markdown 渲染、彩色 Panel、Rule |
| **TUI** | [Textual](https://textual.textualize.io/) | 响应式四窗格界面、Worker 与键盘操作 |
| **增强 Runtime** | [Deep Agents](https://docs.langchain.com/oss/python/deepagents/overview)（可选） | 通过同一安全工具契约接入框架运行时 |
| **持久化** | Python `sqlite3` | 会话、消息、工具 Trace 与审批日志 |
| **AST** | Python `ast` | 无执行式源码结构分析与精确符号检索 |
| **工具协议** | [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)（可选） | 通过 stdio 暴露受控只读工具 |
| **隔离执行** | Docker CLI（可选） | 非 root、断网、只读根文件系统和资源配额的一次性容器 |

---

## 📂 项目目录结构

```
myagent_project/
├── pyproject.toml               # 项目配置、依赖管理与 CLI 入口定义
├── README.md                    # 本文件
├── docs/architecture-v0.5.md   # Docker、AST 与 MCP 安全边界决策
├── harness/                     # 安全策略、边界、审批与审计
├── tests/                       # 会话、Runtime、CLI 与 TUI 回归测试
└── myagent/
    ├── __init__.py              # 包初始化，版本号
    ├── main.py                  # CLI 主入口 (chat / run / resume / tui)
    ├── config.py                # 配置加载 (环境变量 / .env 读取)
    ├── sessions.py              # SQLite 会话与 Trace/审批持久化
    ├── self_healing_loop.py     # v0.3 自动修复与测试闭环
    ├── mcp_server.py            # v0.5 只读 MCP stdio 适配层
    ├── mcp_host/                # v0.7 外部 MCP Client、配置与工具注册
    ├── execution/               # v0.6 Local / Docker 执行后端
    ├── cloud_worker.py          # v0.8 云 Docker Job API 参考 Worker
    ├── runtimes/                # 统一契约、SelfRuntime 与 DeepAgentsRuntime
    ├── tui/                     # Textual 应用、组件与响应式样式
    ├── providers/
    │   ├── __init__.py          # Provider 包导出
    │   ├── base.py              # BaseProvider 抽象基类
    │   └── deepseek.py          # DeepSeek Provider (默认实现)
    ├── tools/
    │   ├── __init__.py          # 统一导出 tools 字典（遵循 Handoff Contract）
    │   ├── file_tools.py        # list_files / read_file 只读文件工具
    │   ├── search_tools.py      # search_text 关键字搜索工具
    │   ├── ast_tools.py         # AST 结构分析与符号检索
    │   ├── syntax_tools.py      # Tree-sitter 多语言结构与符号工具
    │   ├── patch_tools.py       # Unified Diff 补丁应用
    │   └── test_tools.py        # 测试执行与结果解析
    └── agent_loop.py            # 基础 ReAct 循环 (Reasoning + Acting)
```

---

## 🚀 快速开始

### 1. 安装

> [!TIP]
> 建议在安装前创建并激活虚拟环境，以避免与全局 Python 环境冲突或出现 `pip` 找不到的情况。
> ```bash
> python -m venv venv
> .\venv\Scripts\Activate.ps1   # Windows (PowerShell)
> # source venv/bin/activate    # Linux / macOS
> ```

```bash
cd myagent_project
pip install -e .

# 可选：启用 DeepAgentsRuntime
pip install -e ".[deepagents]"

# 可选：启用 MCP Server
pip install -e ".[mcp]"
```

### 启动 MCP Tools

MCP Server 通过环境变量 `PROJECT_ROOT` 限定服务范围，并使用 stdio 传输：

```powershell
$env:PROJECT_ROOT="C:\path\to\student-project"
codeaegis-mcp
```

MCP Host 的等价配置示例：

```json
{
  "mcpServers": {
    "codeaegis": {
      "command": "codeaegis-mcp",
      "env": {
        "PROJECT_ROOT": "C:\\path\\to\\student-project"
      }
    }
  }
}
```

当前开放 `list_files`、`read_file`、`search_text`、`analyze_python_ast`、
`find_python_symbol`、`analyze_code_structure` 和 `find_code_symbol`。
变更、命令和测试工具不会通过 stdio 暴露，避免绕过交互审批。
Docker 适用边界与后续 Execution Backend 方案见
[`docs/architecture-v0.5.md`](docs/architecture-v0.5.md)。

### 选择执行后端

默认使用兼容旧行为的本地后端，仅适合可信项目：

```env
EXECUTION_BACKEND=local
EXECUTION_TIMEOUT=30
```

执行学生提交或未知仓库时，安装 Docker Desktop/Engine 并构建项目专用执行镜像：

```bash
docker build -f Dockerfile.execution -t codeaegis-execution:0.9.1 .
```

然后切换为：

```env
EXECUTION_BACKEND=docker
DOCKER_IMAGE=codeaegis-execution:0.9.1
DOCKER_MEMORY=512m
DOCKER_CPUS=1.0
DOCKER_PIDS_LIMIT=128
```

Docker 后端会复制一份临时工作区，在非 root、断网、只读根文件系统、
能力全部移除且带资源限制的一次性容器中运行；原始项目目录不会被容器写回。

### 接入外部 MCP Tools

外部 MCP 默认关闭。先安装可选依赖并复制配置模板：

```powershell
pip install -e ".[mcp]"
New-Item -ItemType Directory -Force .codeaegis
Copy-Item mcp.example.json .codeaegis/mcp.json
```

每个远端工具必须在配置中显式声明：

```json
{
  "servers": {
    "course_tools": {
      "transport": "stdio",
      "command": "python",
      "args": ["-m", "course_mcp_server"],
      "tools": {
        "lookup_assignment": "safe",
        "publish_grade": "dangerous",
        "delete_course": "forbidden"
      }
    }
  }
}
```

然后启用：

```env
MCP_EXTERNAL_ENABLED=1
MCP_CONFIG_FILE=.codeaegis/mcp.json
MCP_TIMEOUT=30
```

注册后的名称带服务器命名空间，例如
`mcp_course_tools_lookup_assignment`。`dangerous` 工具仍需人工批准，
`forbidden` 工具不会进入模型上下文。启用 stdio Server 会执行配置中的本地
`command`，因此配置文件应视为可执行代码，只能接入可信服务器。

### 使用云 Docker Backend

云执行采用与模型供应商解耦的 Job API。先在安装 Docker 的云主机启动参考 Worker：

```powershell
$env:CODEAEGIS_WORKER_TOKEN="replace-with-long-random-token"
$env:CODEAEGIS_WORKER_HOST="127.0.0.1"
$env:CODEAEGIS_WORKER_PORT="8765"
codeaegis-cloud-worker
```

远程部署必须在 Worker 前配置 HTTPS 反向代理。CodeAegis 客户端配置：

```env
EXECUTION_BACKEND=cloud
CLOUD_EXECUTION_URL=https://runner.example.com
CLOUD_EXECUTION_TOKEN=replace-with-long-random-token
CLOUD_MAX_UPLOAD_MB=20
CLOUD_POLL_INTERVAL=0.5
```

上传前会排除 `.env`、私钥、证书、Git、虚拟环境、运行时状态和符号链接，
并校验源码大小及归档 SHA-256。参考 Worker 仍会把命令放入一次性 Docker
容器，不会在 HTTP API 进程中直接执行。完整协议见
[`docs/cloud-execution-api.md`](docs/cloud-execution-api.md)。

### 启用多语言 AST

Python 专用 `analyze_python_ast` / `find_python_symbol` 使用标准库，始终可用。
多语言工具需要安装官方 Tree-sitter 及各语言预编译解析器：

```powershell
pip install -e ".[syntax]"
```

新增工具：

- `analyze_code_structure(path, language="")`
- `find_code_symbol(symbol, path="", language="")`

支持 `.py`、`.js/.jsx/.mjs/.cjs`、`.ts/.tsx`、`.java`、`.c/.h` 和
`.cc/.cpp/.cxx/.hpp`。所有语言返回统一的
`language/symbols/imports/syntax_errors/has_errors` 契约。`.h` 默认按 C
解析，C++ 头文件可以显式传入 `language="cpp"`。

### 2. 配置 API Key

方式一：环境变量（推荐）

```bash
$env:API_KEY="sk-your-deepseek-api-key"
```

方式二：在项目根目录创建 `.env` 文件

```env
API_KEY=sk-your-deepseek-api-key
BASE_URL=https://api.deepseek.com/v1
MODEL_NAME=deepseek-v4-flash
```

> 💡 使用其他模型只需修改 `BASE_URL` 和 `MODEL_NAME`，例如切换到 Qwen：
> ```env
> BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
> MODEL_NAME=qwen-plus
> ```

### 3. 启动

```bash
# 交互式对话 (默认模式)
myagent chat

# 单次问答
myagent chat -m "请分析这个项目的代码架构"

# 指定项目目录
myagent chat -p /path/to/student/homework

# 列出指定项目最近的持久化会话
myagent resume --list -p /path/to/student/homework

# 恢复会话（支持唯一 ID 前缀）
myagent resume a1b2c3 -p /path/to/student/homework

# 恢复后发送单条消息并退出
myagent resume a1b2c3 -m "继续刚才的修复" -p /path/to/student/homework

# 启动 V0.4 四窗格任务大屏
myagent tui -p /path/to/student/homework

# CLI 或 TUI 选择 DeepAgentsRuntime（需安装可选依赖）
myagent run -r deepagents -p /path/to/student/homework "修复失败测试"
myagent tui -r deepagents -p /path/to/student/homework
```

### 4. 交互命令

| 命令 | 功能 |
|------|------|
| `/exit` 或 `/quit` | 退出程序 |
| `/clear` | 清空当前对话历史 |

---

## 🔄 ReAct 循环工作流程

```
用户输入 → 追加到对话历史
    ↓
┌─────────────────────────────────┐
│  将 history + tools schema     │
│  发送给 LLM (DeepSeek)          │
└─────────────┬───────────────────┘
              ↓
     ┌──── 有 tool_calls? ────┐
     ↓ 是                     ↓ 否
  执行本地工具           渲染最终回答
  (list_files/              → 结束
   read_file/
   search_text)
     ↓
  工具结果追加到 history
     ↓
  循环 (最多 15 轮)
```

---

## 🤝 Handoff Contract（接力契约）

为保障团队协作的顺畅衔接，工具层严格遵循以下契约格式。**第二棒组员**可直接基于此字典进行装饰器拦截或权限扩展：

```python
tools = {
    "list_files": {
        "func": list_files,        # 可调用对象
        "schema": {                # OpenAI function-calling schema
            "name": "list_files",
            "description": "...",
            "parameters": {"type": "object", "properties": {}}
        }
    },
    "read_file": { ... },
    "search_text": { ... },
}
```

### 契约约束

1. **只读限制**：本阶段严禁提供任何写文件（`write_file`）或执行系统命令的工具
2. **统一导出格式**：所有工具通过 `myagent/tools/__init__.py` 的 `tools` 字典统一暴露
3. **扩展方式**：第二棒只需在 `tools` 字典中新增条目并实现对应的 `func`，无需改动其他模块

---

## ⚙️ 完整配置项

| 环境变量 | 默认值 | 说明 |
|----------|--------|------|
| `API_KEY` | — | LLM API 密钥 (**必填**) |
| `BASE_URL` | `https://api.deepseek.com/v1` | API Base URL |
| `MODEL_NAME` | `deepseek-v4-flash` | 模型名称 |
| `PROJECT_ROOT` | 当前工作目录 | 项目根目录路径 |
| `MAX_TURNS` | `15` | ReAct 最大推理轮次 |
| `EXECUTION_BACKEND` | `local` | 命令与测试执行后端：`local` / `docker` / `cloud` |
| `EXECUTION_TIMEOUT` | `30` | 单次执行超时秒数 |
| `DOCKER_IMAGE` | `codeaegis-execution:0.9.1` | Docker 执行镜像（使用 `Dockerfile.execution` 构建） |
| `MCP_EXTERNAL_ENABLED` | `false` | 是否加载项目内外部 MCP 配置 |
| `MCP_CONFIG_FILE` | `.codeaegis/mcp.json` | MCP Server 与工具白名单配置 |
| `MCP_TIMEOUT` | `30` | MCP 发现和调用超时秒数 |
| `CLOUD_EXECUTION_URL` | 空 | 云 Worker HTTPS 地址 |
| `CLOUD_EXECUTION_TOKEN` | 空 | 云 Worker Bearer Token |
| `CLOUD_MAX_UPLOAD_MB` | `20` | 上传前源码总大小限制 |

---

## 🛡️ 安全设计

- **只读沙箱**：v0.1 阶段仅开放 `list_files`、`read_file`、`search_text` 三把只读工具，绝无写文件或命令执行能力
- **路径穿越防护**：`read_file` 会验证目标路径是否在项目根目录之内，越界访问将被拒绝
- **编码容错**：自动回退编码（UTF-8 → GBK），避免因编码问题导致读取失败
- **结果截断**：单次工具返回超过 1200 字符时自动截断，防止 LLM 上下文爆炸



## 👥 团队协作

本项目采用**接力开发**模式，每位组员负责一个功能冲刺。开发时请注意：

- **严格遵循目录结构约束**，不要随意新增顶层模块
- **Handoff Contract 格式不可破坏**：`tools` 字典的 `{func, schema}` 结构是第二棒的接口基础
- **提交前运行语法检查**：`python -m py_compile myagent/**/*.py`
- **不要引入第三方 Agent 框架**：ReAct 循环保持纯原生实现

---

## 📄 License

MIT License

---

# 📌 版本增量更新

> 以下内容为 v0.2 / v0.3 / v0.4 增量追加。

---

## v0.2 增量 — 安全控制沙箱 Harness

> **概要**: 实现方案 B 架构中的 Product Harness Control Plane（安全控制层），在 Agent 运行时与底层工具之间建立完整安全阀门。

### 新增 Harness 包 (`harness/`)

全新安全控制层，与 `myagent/` 平级：

| 文件 | 职责 |
|------|------|
| `classifier.py` | 风险分层工具治理（三级：SAFE / DANGEROUS / FORBIDDEN） |
| `boundary.py` | 文件系统边界控制（`Path.resolve()` + `commonpath()` 防路径穿越） |
| `approval.py` | 人工介入审批（CLI Rich y/n + TUI 可注入审批处理器） |
| `audit.py` | 审计日志（JSONL，敏感字段自动脱敏） |
| `policy_engine.py` | 安全策略引擎（五关聚合入口） |
| `sandbox.py` | 装饰器包装器（工具拦截注入） |

### 新增工具

| 工具 | 安全等级 | 文件 |
|------|----------|------|
| `write_file` | 🔴 dangerous | `myagent/tools/write_tools.py` |
| `execute_command` | 🔴 dangerous | `myagent/tools/exec_tools.py` |

### 五道安全关卡

```text
1. 文件系统边界控制  ← 路径越界直接阻断
2. 命令内容检查      ← 19 条高危模式永久阻断（rm -rf, curl, ssh...）
3. 权限分级治理      ← forbidden→阻断 / dangerous→审批 / safe→放行
4. 人工审批          ← CLI Rich y/n / TUI CHANGE GATE 原生弹窗
5. 审计日志记录      ← JSONL 写入 audit.log
```

### 集成方式

不修改 `agent_loop.py`，通过 `tools/__init__.py` 中的装饰器注入：

```python
# tools/__init__.py
from harness.sandbox import harness_protect

tools["write_file"] = {
    "func": harness_protect("write_file")(write_file),
    "schema": { "name": "write_file", ... },
}
```

---

## v0.3 增量 — 自愈闭环

> **概要**: 代码补丁与自愈闭环 — 行级精准补丁应用、测试执行与失败归因分析、自动修复循环。

### 新增模块

| 文件 | 职责 |
|------|------|
| `myagent/self_healing_loop.py` | 自愈闭环协调器（最多 3 轮自动修复） |
| `myagent/tools/patch_tools.py` | `apply_patch` — 行级精准补丁（unidiff） |
| `myagent/tools/test_tools.py` | `run_test` — 测试执行与结构化结果解析 |
| `myagent/tools/diff_renderer.py` | Unified Diff 高亮终端渲染 |
| `myagent/tools/failure_analyzer.py` | 测试失败归因分析（错误类型/位置提取） |

### 新增 CLI 子命令

```bash
myagent run "修复 calculator.py 的除零错误"
# 启动自愈闭环：读代码 → 生成 diff → apply_patch → run_test → 归因 → 重试
```

### 快速上手：在项目中使用自愈闭环

> 以下演示如何对第三方项目（如学生作业）执行自动修复。

#### 1. 目标项目结构要求

自愈闭环依赖测试驱动，被测项目需满足：

```
target_project/
├── calculator.py            # 待修复源码（含 Bug）
└── test_calculator.py       # pytest 测试（v0.3 自动发现并执行）
```

> 测试文件命名需遵循 `test_*.py` 或 `*_test.py` 模式，由 pytest 自动收集。

#### 2. 运行自愈修复

```bash
# 方式一：直接传入问题描述，Agent 自动分析项目源码
myagent run "修复除法逻辑，当除数为零时应返回 '除数不能为零'"

# 方式二：指定待修复项目目录（不指定则默认 README 中的 PROJECT_ROOT）
myagent run -p /path/to/student/homework "修复所有失败的测试用例"

# 方式三：指定最大修复轮次（默认 3 轮）
myagent run -a 5 "修复所有失败的测试用例"
```

#### 3. 自愈流程详解

```
$ myagent run "修复 calculator.py 的除零错误"

🔍 第 1 轮 ──────────────────────────────
  ① LLM 阅读 calculator.py + test_calculator.py
  ② 生成 unified diff 补丁
  ③ apply_patch 写入补丁
  ④ run_test 执行 pytest
  ── 失败 ❌  → failure_analyzer 归因分析
     提取错误类型、断言位置、期望值 vs 实际值

🔄 第 2 轮 ──────────────────────────────
  ① 携带第 1 轮的失败上下文继续修复
  ② 重新生成补丁
  ③ apply_patch + run_test
  ── 通过 ✅ → 输出最终 diff 摘要
```

> 最多自愈 3 轮。3 轮后仍未通过则输出失败报告，不继续死循环。

#### 4. 相关配置项

在 `.env` 或环境变量中可配置自愈闭环相关参数：

| 环境变量 | 默认值 | 说明 |
|----------|--------|------|
| `MYAGENT_BYPASS_PROXY` | `true` | 是否绕过代理直连 LLM API（默认跳过系统代理） |
| `REQUEST_TIMEOUT` | `60` | LLM 请求超时秒数 |

#### 5. 完整示例

```bash
# 1️⃣ 准备一个带缺陷的项目
mkdir -p /tmp/demo_project
cat > /tmp/demo_project/calculator.py << 'EOF'
def divide(a, b):
    return a / b
EOF

cat > /tmp/demo_project/test_calculator.py << 'EOF'
def test_divide_by_zero():
    try:
        divide(1, 0)
        assert False, "应该抛出异常"
    except ZeroDivisionError:
        pass
EOF

# 2️⃣ 启动自愈修复
myagent run -p /tmp/demo_project "让 divide 函数在除零时返回 '除数不能为零'，而非抛出异常"

# 3️⃣ 观察输出 — Agent 会：读源码 → 读测试 → 生成补丁 → 应用 → 验证
```

### 变更文件

| 文件 | 变更 |
|------|------|
| `myagent/__init__.py` | v0.1.0 → **v0.3.0** |
| `myagent/main.py` | 新增 `run` 子命令 |
| `myagent/tools/__init__.py` | 注册 `apply_patch` + `run_test`，调用 `register_tool()` |
| `myagent/config.py` | *(前两棒已有 `BYPASS_PROXY`/`TIMEOUT`，v0.3 未修改)* |
| `pyproject.toml` | 新增 `unidiff` 依赖，版本 → 0.3.0 |

### 技术要点

#### 补丁应用容错

- **零上下文 Hunk 回退**：当 LLM 生成的 diff 包含无上下文行的 hunk（如 `@@ -10,1 +11,1 @@`），`unidiff` 解析失败时，`patch_tools.py` 自动降级为正则后备解析器 `_parse_diff_fallback()`，确保补丁仍可应用
- **尾随上下文截断**：后备解析器通过 `_source_consumed` 计数器严格遵循 hunk 头中的 `source_length`，防止额外尾随行导致写入重复代码
- **上下文行模糊匹配**：允许头尾空白差异，防止因注释/空格不一致导致补丁拒绝

#### API 兼容性适配

- **Provider 适配器** `_ProviderAdapter`（位于 `self_healing_loop.py`）：在调用真正 Provider 前拦截消息，自动给 assistant 消息补上 `tool_calls` 字段、给 tool_call 条目补上 `type:"function"`，兼容 DeepSeek 等对格式严格的 API
- 适配器缓存上一轮的工具调用记录，即使历史消息中缺失也能恢复
- 不修改 `agent_loop.py` 或 `providers/deepseek.py`，所有兼容逻辑收口在第三棒范围内

#### 自愈流程鲁棒性

- **LLM API 失败即终止**：当 `run_agent_loop()` 返回的历史最后一条是 user 消息（表示 LLM 无响应），自愈循环立即退出，不再浪费重试轮次
- **测试结果精确提取**：`_extract_test_result()` 只匹配含 `exit_code` 的 `run_test` 结果，不再误将 `apply_patch` 的失败当测试失败
- **最多 3 轮自动重试**：每轮携带上一轮的失败归因上下文（错误类型、出错文件行号），引导 LLM 精准修复

#### 自愈闭环工作流程

```
第 1 轮修复 → LLM 阅读源码 + 测试
           → 生成 unified diff 补丁
           → apply_patch 应用
           → run_test 验证
           → 通过？✅ 结束
           → 失败 → failure_analyzer 归因
第 2 轮修复 → 携带错误上下文继续...
```

---

## v0.4 完整交付 — 持久化、双运行时与 Textual 任务大屏

### 能力范围

- `myagent chat` 和 `myagent run` 启动时自动创建会话，并打印可恢复的 12 位会话 ID。
- provider 兼容消息以 JSON 原样保存；assistant 的 `tool_calls` 与 tool 结果可跨进程继续发送给模型。
- 工具调用轨迹投影到 `tool_traces` 表，Harness 的 approved/blocked/rejected 决策同步镜像到 `approvals` 表。
- `myagent resume --list` 列出最近会话，`myagent resume <ID或唯一前缀>` 恢复并继续对话。
- `/clear` 同时清除当前会话的持久化消息与工具轨迹，但保留会话元数据和审批审计。

### 数据位置与隐私

每个被操作项目拥有独立数据库：

```text
<PROJECT_ROOT>/.codeaegis/sessions.db
```

`.codeaegis/`、SQLite WAL 文件和 `.env` 已加入 `.gitignore`，防止私密对话、审批参数或密钥被意外提交。审批参数中的 `api_key`、`token`、`password`、`secret` 与 `authorization` 会在入库前脱敏。

### 数据模型

| 表 | 用途 |
|----|------|
| `sessions` | 会话标题、模式（chat/run）、项目路径与时间戳 |
| `messages` | 按序保存完整 provider 消息 JSON |
| `tool_traces` | 工具名、参数、执行结果及状态 |
| `approvals` | Harness 审批/阻断/拒绝记录 |

### v0.4 变更文件

| 文件 | 变更 |
|------|------|
| `myagent/sessions.py` | SQLite schema、会话 API、Trace 投影和活动会话上下文 |
| `myagent/main.py` | chat/run 自动落盘，新增 `resume` 子命令 |
| `myagent/agent_loop.py` | 完整保留 assistant `tool_calls`，保证恢复后的协议兼容性 |
| `harness/audit.py` | best-effort 镜像审批日志到当前 SQLite 会话 |
| `tests/` | 持久化、CLI 恢复、审计镜像与消息协议回归测试 |
| `pyproject.toml` | 版本更新为 0.4.0（SQLite 使用 Python 标准库，无新增依赖） |

---

### 双运行时与 Textual 任务大屏

### 统一 Runtime 契约

- `SelfRuntime` 适配既有 ReAct 与自愈闭环，保持默认行为和前序工具契约。
- `DeepAgentsRuntime` 使用可选依赖；未安装时给出 `pip install -e ".[deepagents]"` 的可操作提示。
- 两个运行时统一产出生命周期事件与 `RuntimeResult`，CLI、TUI 和 SQLite 会话共享同一执行语义。
- DeepAgents 只接收 `CODEAEGIS_TOOLS` 中已经过 Harness 包装的工具，不绕过边界、分级、审批或审计。

### TUI 任务控制大屏

```bash
myagent tui [-p PROJECT] [-r self|deepagents] [-s SESSION_ID]
```

顶部证据轨以 `SCAN → PATCH → DIFF → TEST → HEAL` 呈现“理解 → 修改 → Diff → 测试 → 自愈”，下方四个工作窗格分别展示项目树、任务流、验证反馈和 Diff 审查。Runtime 在线程 Worker 中运行，危险写入和测试通过 `CHANGE GATE` 原生弹窗批准或拒绝，不再读取后台标准输入；事件时间按系统本地时区显示。小于 110 列进入紧凑布局，小于 76 列切换单列滚动布局。

快捷键：`Y` 批准当前弹窗、`N` / `Esc` 拒绝，`Ctrl+X` 安全取消当前任务、`Ctrl+R` 重跑任务、`Ctrl+L` 清空证据面板、`F12` 保存 SVG 截图、`Ctrl+Q` 退出。每次任务沿用同一 SQLite 会话，支持从 CLI 或 `-s` 参数恢复。

### V0.4 扩展变更文件

| 文件 | 变更 |
|------|------|
| `myagent/runtimes/` | Runtime 抽象、事件模型、Self/DeepAgents 适配器与工厂 |
| `myagent/tui/` | Textual 四窗格应用、证据轨、原生审批/取消、项目树、Diff 视图与响应式主题 |
| `harness/approval.py` | 上下文级审批路由，保持 CLI y/n 并为 TUI 提供线程安全接入点 |
| `myagent/main.py` | chat/run/resume 运行时选择与新增 `tui` 子命令 |
| `myagent/agent_loop.py` | 可选事件回调与无渲染执行模式 |
| `myagent/self_healing_loop.py` | 自愈阶段事件、重试反馈与无渲染模式 |
| `tests/` | 双运行时契约、缺依赖降级和 TUI Worker/审批/取消/本地时间/持久化/响应式回归 |
| `pyproject.toml` | 版本 0.4.0、Textual 依赖、DeepAgents 可选依赖与 TUI 样式打包 |

---

## 📦 版本演进

```
v0.1 ── 骨架搭建 ── ReAct 循环 + 只读工具
  │
  ▼
v0.2 ── 安全加固 ── Harness 沙箱 + 写工具 + 命令执行
  │
  ▼
v0.3 ── 自愈闭环 ── 补丁 + 测试 + 自动修复
  │
  ▼
v0.4 ── 第四棒完整交付 ── SQLite + resume + Self/DeepAgents Runtime + Textual TUI + 证据链
  │
  ▼
v0.5.1 ── Python AST + 只读 MCP Server + DeepSeek V4 Flash
  │
  ▼
v0.6 ── Local / Docker ExecutionBackend
  │
  ▼
v0.7 ── 外部 MCP Host + 工具风险治理
  │
  ▼
v0.8 ── CloudExecutionBackend + 云 Docker Worker
  │
  ▼
v0.9 ── Tree-sitter 多语言 AST + 跨语言符号检索
```
