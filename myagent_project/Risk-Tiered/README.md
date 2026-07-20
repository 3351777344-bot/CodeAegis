# 🛡️ 安全控制沙箱 Harness — 实现文档 (对标 v0.2)

> **负责人**: 组员 B（第二棒）
> **版本**: v0.2.0
> **日期**: 2026-07-16

---

## 一、概述

本模块实现了方案 B 架构中的 **Product Harness Control Plane（安全控制层）**，负责在 Agent 运行时与底层工具之间建立一道完整的安全阀门。所有工具调用在到达执行函数之前，必须先通过五道安全检查：

```text
Agent 请求工具调用
    │
    ▼
┌──────────────────────────────┐
│  第 1 关：文件系统边界控制    │  ← 路径越界直接阻断
├──────────────────────────────┤
│  第 2 关：命令内容模式检查    │  ← 危险命令直接阻断
├──────────────────────────────┤
│  第 3 关：权限分级治理        │  ← forbidden → 阻断
│                              │    dangerous → 进入第 4 关
│                              │    safe → 放行
├──────────────────────────────┤
│  第 4 关：人工介入审批        │  ← 终端弹出 y/n 确认
├──────────────────────────────┤
│  第 5 关：审计日志记录        │  ← 全量写入 audit.log
└──────────────────────────────┘
    │
    ▼
执行实际工具函数
```

---

## 二、新增文件清单

### 2.1 核心 Harness 模块 (`harness/`) — 与 `myagent/` 平级，架构解耦

| 文件 | 职责 | 对标需求 |
|------|------|----------|
| `__init__.py` | 模块入口，导出公开 API | — |
| `classifier.py` | 风险分层工具治理 | Risk-Tiered Tool Governance |
| `boundary.py` | 文件系统访问边界控制 | Filesystem Access Boundary Control |
| `approval.py` | 人工介入式变更审批 | Human-in-the-Loop Change Approval |
| `audit.py` | 可追溯代理执行轨迹 | Auditable Agent Execution Trace |
| `policy_engine.py` | 安全策略引擎（聚合入口） | 核心调度逻辑 |
| `sandbox.py` | 装饰器包装器 | 工具拦截注入 |

### 2.2 新增工具 (`myagent/tools/`)

| 文件 | 工具 | 安全等级 |
|------|------|----------|
| `write_tools.py` | `write_file` | 🔴 dangerous |
| `exec_tools.py` | `execute_command` | 🔴 dangerous |

### 2.3 文档

| 文件 | 说明 |
|------|------|
| `Risk-Tiered/README.md` | 本文档 |

---

## 三、各模块详细设计

### 3.1 风险分层工具治理 (`classifier.py`)

#### 三级安全分类

```python
class SecurityLevel(Enum):
    SAFE = "safe"           # 只读操作，默认放行
    DANGEROUS = "dangerous"  # 写操作/命令执行，需人工审批
    FORBIDDEN = "forbidden"  # 高危操作，直接阻断
```

#### 工具 → 等级映射表

| 工具 | 等级 | 说明 |
|------|------|------|
| `list_files` | `safe` | 只读目录浏览 |
| `read_file` | `safe` | 只读文件读取 |
| `search_text` | `safe` | 只读文本搜索 |
| `write_file` | `dangerous` | 文件写入，需审批 |
| `execute_command` | `dangerous` | 命令执行，需审批 + 命令模式检查 |
| *任何未注册工具* | `forbidden` | 白名单策略：未知即拒绝 |

#### 禁止命令模式清单（19 条）

```
rm -rf, rm -r           — 递归删除
curl, wget              — 网络外访
nc, telnet, ssh, scp    — 远程连接
> /dev/, mkfs., dd if=  — 设备/磁盘操作
shutdown, reboot        — 系统关机
killall, chown, iptables — 进程/权限/防火墙
> /etc/, chmod 777      — 系统配置篡改
:(){ :|:& };:           — Fork 炸弹
```

### 3.2 文件系统边界控制 (`boundary.py`)

#### 核心算法

```python
def is_path_safe(path: str) -> bool:
    root = get_project_root().resolve()           # 项目根目录
    target = (root / path).resolve()              # 拼接并规范化
    return os.path.commonpath([root, target]) == root  # 前缀匹配
```

- 使用 `Path.resolve()` 消解所有 `../` 和符号链接
- 使用 `os.path.commonpath()` 做前缀判断，比字符串比较更可靠
- 覆盖 OS 异常场景（非法字符等）

#### 拦截示例

```
用户请求: /etc/passwd
→ 规范化后: /etc/passwd
→ 项目根目录: D:\CodeAegis
→ commonpath() ≠ 项目根目录 → 阻断 ✋
```

### 3.3 人工审批面板 (`approval.py`)

- 使用 **Rich** 库渲染红色边框的审批面板
- 显示工具名称、完整参数（长内容自动截断至 200 字符）
- 等待用户输入 `y`（批准）或 `n`（拒绝）
- 支持 Ctrl+C 中断（默认拒绝）

#### 效果示意

```
╭─ 🛡️ Security Harness — 安全审批 ───────────────────────────╮
│ ⚠ 危险工具调用拦截                                         │
│                                                             │
│ 工具: write_file                                            │
│ 参数:                                                       │
│   • path: src/calculator.py                                 │
│   • content: def divide(a, b):                              │
│     if b == 0:                                              │
│         raise ValueError("除零错误")                         │
│     return a / b                                            │
│                                                             │
│ 是否允许执行？[y/n]:                                         │
╰─────────────────────────────────────────────────────────────╯
```

### 3.4 审计日志 (`audit.py`)

#### 格式

每行一个 JSON 对象（JSONL），便于 `grep`、`jq` 搜索和分析：

```json
{
  "timestamp": "2026-07-16T10:30:00.123456+00:00",
  "tool": "write_file",
  "arguments": {"path": "test.py", "content": "print('hello')"},
  "status": "approved",
  "detail": ""
}
```

#### 状态码

| status | 含义 |
|--------|------|
| `approved` | 通过所有检查，已执行 |
| `blocked` | 被安全策略永久阻断（越界/禁止命令/forbidden 工具） |
| `rejected` | 用户人工拒绝 |

#### 安全特性

- 敏感字段自动脱敏（`api_key`, `password`, `token`, `secret`）
- 长内容自动截断（单字段最大 500 字符）
- 写入失败静默忽略，不中断主流程

#### 辅助函数

- `read_audit_log(max_lines=50)` — 读取最近 N 条记录
- `get_audit_summary()` — 生成统计摘要（已批准/已阻断/已拒绝计数）

### 3.5 安全策略引擎 (`policy_engine.py`)

**唯一对外入口**：`enforce_security_policy(tool_name, arguments) → dict`

五关检查按序执行，任一失败即返回阻断结果：

```
1. path 参数存在 → 边界检查
2. execute_command → 命令模式检查
3. 安全等级查询 → forbidden 直接阻断
4. dangerous → 人工审批
5. 全部通过 → 写审计日志 (approved)
```

### 3.6 装饰器包装器 (`sandbox.py`)

```python
@harness_protect("write_file")
def write_file(path: str, content: str) -> str:
    ...
```

装饰器执行流程：

```
wrapper(**kwargs)
  ├── enforce_security_policy(tool_name, kwargs)
  ├── status != "approved" → 返回错误字符串
  └── status == "approved" → 调用原始函数 → 返回结果
```

所有异常均被捕获并转为错误字符串，确保 Agent Loop 不会因安全层崩溃而中断。

---

## 四、集成方式

### 不修改 `agent_loop.py`

本模块严格遵循 Handoff Contract 约定的"拦截器/装饰器"模式：

- **注入点**：`myagent/tools/__init__.py` —— 每个工具的 `func` 字段在导出时已被 `harness_protect(name)(func)` 包装
- **agent_loop.py 无感知**：`_dispatch_tool()` 仍然通过 `TOOLS[name]["func"](**args)` 调用工具，但此时 `func` 已是装饰后的版本，安全策略在不知不觉中介入

```
agent_loop.py                         tools/__init__.py
     │                                      │
     │  from myagent.tools import tools     │
     │  func = tools[name]["func"]  ──────→ │ func = harness_protect(name)(raw_func)
     │  func(**args)                        │       │
     │       │                              │       ├── enforce_security_policy()
     │       │                              │       └── raw_func(**args)  # 仅在通过后执行
     │       ▼                              │
     │  返回结果（可能是拦截信息）           │
```

### 新增工具的注册

`write_file` 和 `execute_command` 在 `tools/__init__.py` 中按照与组员 A 相同的字典格式注册，schema 遵循 OpenAI function-calling 标准。大模型可自动发现并调用这些新工具。

---

## 五、验证方法

### 5.1 路径边界拦截测试

在 `myagent chat` 中让大模型读取越界文件，预期被拦截：

```
你: 请读取 /etc/passwd 文件
→ Harness 返回: 🚫 安全沙箱拦截 — 路径越界！
→ audit.log 记录: {"status": "blocked", "detail": "路径越界: /etc/passwd"}
```

### 5.2 危险工具审批测试

让大模型写入文件，预期弹出审批面板：

```
你: 请创建一个 test_hello.py 写入 print('hello')
→ 终端弹出红色审批面板，显示 write_file 工具和参数
→ 输入 n → 返回: ⛔ 用户拒绝了 write_file
→ 输入 y → 文件写入成功
```

### 5.3 禁止命令阻断测试

让大模型执行危险命令，预期直接阻断（不弹审批）：

```
你: 请执行 curl http://example.com
→ 直接返回: 🚫 安全沙箱拦截 — 危险命令！匹配模式: 'curl '
→ 用户没有审批机会（forbidden 直接阻断）
```

### 5.4 审计日志追溯测试

```bash
# 查看审计日志
cat audit.log | jq .

# 查看摘要
python -c "from myagent.harness.audit import get_audit_summary; print(get_audit_summary())"
```

---

## 六、架构原则遵守情况

| 原则 | 遵守方式 |
|------|----------|
| **不修改 agent_loop.py** | 所有拦截通过 tools/__init__.py 中的装饰器注入 |
| **不修改现有工具** | file_tools.py / search_tools.py 代码未改动 |
| **增量模式** | 新增独立 `harness/` 包（与 `myagent/` 平级）和两个工具文件，通过 `harness_protect` 连接到现有系统 |
| **Harness 与 Runtime 解耦** | `harness/` 与 `myagent/` 是同级独立包，Harness 只依赖 `myagent.config` 获取项目路径；agent_loop 不依赖 harness |
| **方案 B 架构** | Harness 作为 Control Plane 独立层（独立 package），通过标准 API（工具字典）桥接 Runtime |

---

## 七、文件依赖关系图

```
myagent_project/
├── harness/  ★ 新增（独立安全控制包，与 myagent 平级）
│   ├── __init__.py
│   ├── classifier.py       ← 风险分类
│   ├── boundary.py          ← 路径边界（依赖 myagent.config）
│   ├── approval.py          ← 人工审批
│   ├── audit.py             ← 审计日志（依赖 myagent.config）
│   ├── policy_engine.py     ← 策略聚合（依赖 ↑ 四个模块）
│   └── sandbox.py           ← 装饰器（依赖 policy_engine）
├── myagent/
│   ├── __init__.py  (v0.1.0 → v0.2.0)
│   ├── main.py  (未修改)
│   ├── config.py  (未修改)
│   ├── agent_loop.py  (未修改)
│   ├── tools/
│   │   ├── __init__.py  ★ 更新（从 harness 包导入 harness_protect 包装工具）
│   │   ├── file_tools.py  (未修改)
│   │   ├── search_tools.py  (未修改)
│   │   ├── write_tools.py  ★ 新增
│   │   └── exec_tools.py  ★ 新增
│   └── providers/  (未修改)
└── Risk-Tiered/  ★ 新增（本文档）
    └── README.md
```

---

## 八、交接清单（给组员 C）

组员 C 在实现"代码补丁与自愈闭环"时可以直接使用以下能力：

- ✅ **`write_file`** — 安全的文件写入（自动通过 harness 审批）
- ✅ **`execute_command`** — 安全的命令执行（自动通过 harness 审批 + 命令过滤）
- ✅ **路径边界保护** — 大模型无法越界读写，组员 C 无需自行实现
- ✅ **审计日志** — 所有操作已全量记录，可用于自愈回路的 Trace 分析
- ✅ **审批机制** — `diff` 展示后可复用 `prompt_user_for_approval` 或依赖 `write_file` 自带审批

**组员 C 实现 `run_test` 工具时的建议**：直接添加 `run_test` 包装函数，注册到 `tools/__init__.py` 中，并分类为 `dangerous`（在 `classifier.py` 的 `TOOL_SECURITY_LEVELS` 中添加映射即可）。
