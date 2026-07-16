# 🧠 CodeAegis — 编程课程智能助教与代码评测平台

> **v0.1 骨架搭建与数据扫描** — 本地优先的 CLI/TUI Coding Agent 平台

CodeAegis 是一个面向编程课程教学的智能助教平台，基于 **纯原生 Python** 构建 ReAct（Reasoning + Acting）Agent 循环。它能够在本地项目中执行只读文件操作，并通过大语言模型为学生和教师提供代码理解、分析和答疑服务。本项目为**第一棒（骨架搭建阶段）**，后续将由团队协作完成代码评测、Sandbox 沙箱等高级功能。

---

## ✨ 当前已实现功能（v0.1）

| 模块 | 功能 | 说明 |
|------|------|------|
| 🤖 **ReAct 循环** | Reasoning + Acting 自主决策 | 纯原生 Python 实现，不使用任何第三方 Agent 框架（LangChain/AutoGen 等） |
| 📁 **list_files** | 列出项目文件结构 | 树状展示，自动跳过 `.git`、`__pycache__` 等无关目录 |
| 📖 **read_file** | 读取文件内容 | 支持 UTF-8/GBK 编码，带行号显示，含路径穿越安全防护 |
| 🔍 **search_text** | 关键字全文搜索 | 递归搜索项目内所有文本文件，大小写不敏感，按文件分组展示匹配行 |
| 🔌 **多模型适配** | Provider 抽象层 | 基于 OpenAI SDK，默认对接 DeepSeek，通过环境变量一键切换至 Qwen/GPT 等兼容模型 |
| 🎨 **Rich 美化输出** | 彩色控制台渲染 | Markdown 渲染、Panel 气泡面板、Rule 分隔线、工具调用实时展示 |
| ⚙️ **配置管理** | pydantic-settings + .env | API Key / Base URL / 模型名 / 项目根目录 / 最大轮次 均可配置 |
| 🛡️ **安全限制** | 只读 + 路径约束 | 本阶段严禁任何写文件或系统命令执行，文件读取锁定在项目根目录内 |

---

## 🏗️ 技术栈

| 组件 | 选型 | 用途 |
|------|------|------|
| **语言** | Python 3.11+ | — |
| **CLI 框架** | [Typer](https://typer.tiangolo.com/) | 命令行入口，自动生成 help |
| **LLM SDK** | [OpenAI Python SDK](https://github.com/openai/openai-python) | 调用 DeepSeek/Qwen 等兼容接口 |
| **配置** | [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) + python-dotenv | 类型安全的配置加载 |
| **终端渲染** | [Rich](https://rich.readthedocs.io/) | Markdown 渲染、彩色 Panel、Rule |

---

## 📂 项目目录结构

```
myagent_project/
├── pyproject.toml               # 项目配置、依赖管理与 CLI 入口定义
├── README.md                    # 本文件
└── myagent/
    ├── __init__.py              # 包初始化，版本号
    ├── main.py                  # CLI 主入口 (myagent chat 交互 / 单次问答)
    ├── config.py                # 配置加载 (环境变量 / .env 读取)
    ├── providers/
    │   ├── __init__.py          # Provider 包导出
    │   ├── base.py              # BaseProvider 抽象基类
    │   └── deepseek.py          # DeepSeek Provider (默认实现)
    ├── tools/
    │   ├── __init__.py          # 统一导出 tools 字典（遵循 Handoff Contract）
    │   ├── file_tools.py        # list_files / read_file 只读文件工具
    │   └── search_tools.py      # search_text 关键字搜索工具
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
```

### 2. 配置 API Key

方式一：环境变量（推荐）

```bash
$env:API_KEY="sk-your-deepseek-api-key"
```

方式二：在项目根目录创建 `.env` 文件

```env
API_KEY=sk-your-deepseek-api-key
BASE_URL=https://api.deepseek.com/v1
MODEL_NAME=deepseek-chat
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
| `MODEL_NAME` | `deepseek-chat` | 模型名称 |
| `PROJECT_ROOT` | 当前工作目录 | 项目根目录路径 |
| `MAX_TURNS` | `15` | ReAct 最大推理轮次 |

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
