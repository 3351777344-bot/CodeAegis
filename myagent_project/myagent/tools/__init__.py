"""工具统一导出 —— 严格遵循 Handoff Contract 格式。

每一把工具导出为:
    { "name": {"func": callable, "schema": OpenAIFunctionSchema} }

所有工具函数均已通过 harness_protect 装饰器包装，
在调用前自动执行安全策略检查（路径边界、权限分级、人工审批、审计记录）。

第二棒新增:
  - write_file      (dangerous) — 写入文件
  - execute_command (dangerous) — 执行 shell 命令
"""

from myagent.tools.file_tools import list_files, read_file
from myagent.tools.search_tools import search_text
from myagent.tools.write_tools import write_file
from myagent.tools.exec_tools import execute_command
from harness.sandbox import harness_protect

tools: dict[str, dict] = {
    # ── safe: 只读操作，默认放行 ──────────────────────────────
    "list_files": {
        "func": harness_protect("list_files")(list_files),
        "schema": {
            "name": "list_files",
            "description": "列出当前项目根目录下的所有文件和文件夹结构",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    "read_file": {
        "func": harness_protect("read_file")(read_file),
        "schema": {
            "name": "read_file",
            "description": "读取指定相对路径文件的完整内容（自动添加行号）",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "文件相对路径（相对于项目根目录）",
                    },
                },
                "required": ["path"],
            },
        },
    },
    "search_text": {
        "func": harness_protect("search_text")(search_text),
        "schema": {
            "name": "search_text",
            "description": "在项目中模糊搜索或关键字搜索包含特定文本的文件",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "搜索的关键字（大小写不敏感）",
                    },
                },
                "required": ["keyword"],
            },
        },
    },

    # ── dangerous: 写操作 / 命令执行，需人工审批 ──────────────
    "write_file": {
        "func": harness_protect("write_file")(write_file),
        "schema": {
            "name": "write_file",
            "description": (
                "向指定相对路径写入文件内容。"
                "如果父目录不存在会自动创建，如果文件已存在则覆盖。"
                "⚠ 此操作需要用户审批。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "文件相对路径（相对于项目根目录）",
                    },
                    "content": {
                        "type": "string",
                        "description": "要写入的文件内容",
                    },
                },
                "required": ["path", "content"],
            },
        },
    },
    "execute_command": {
        "func": harness_protect("execute_command")(execute_command),
        "schema": {
            "name": "execute_command",
            "description": (
                "在项目根目录下执行 shell 命令并返回结果。"
                "支持运行测试、安装依赖等操作。"
                "⚠ 此操作需要用户审批，且危险命令（如 rm -rf、curl 等）会被永久阻断。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "要执行的 shell 命令字符串",
                    },
                },
                "required": ["command"],
            },
        },
    },

    # ── v0.3 新增：补丁与自愈工具 ──────────────────────────
}

# ── v0.3：注册新工具的安全等级（不修改 classifier.py） ──────
from harness.classifier import register_tool, SecurityLevel  # noqa: E402
register_tool("apply_patch", SecurityLevel.DANGEROUS)
register_tool("run_test", SecurityLevel.DANGEROUS)

# ── apply_patch — 应用 unified diff 补丁 ─────────────────────
from myagent.tools.patch_tools import apply_patch  # noqa: E402
tools["apply_patch"] = {
    "func": harness_protect("apply_patch")(apply_patch),
    "schema": {
        "name": "apply_patch",
        "description": "应用 unified diff 格式的代码补丁，做行级精准修改",
        "parameters": {
            "type": "object",
            "properties": {
                "diff_content": {
                    "type": "string",
                    "description": "unified diff 格式的补丁内容",
                },
            },
            "required": ["diff_content"],
        },
    },
}

# ── run_test — 执行测试 ──────────────────────────────────────
from myagent.tools.test_tools import run_test  # noqa: E402
tools["run_test"] = {
    "func": harness_protect("run_test")(run_test),
    "schema": {
        "name": "run_test",
        "description": "执行测试命令（如 'python -m pytest'）并返回结构化结果",
        "parameters": {
            "type": "object",
            "properties": {
                "test_command": {
                    "type": "string",
                    "description": "测试命令，如 'pytest tests/ -v'",
                },
            },
            "required": ["test_command"],
        },
    },
}

# ── v0.5：Python AST 只读语义工具 ───────────────────────────
from myagent.tools.ast_tools import analyze_python_ast, find_python_symbol  # noqa: E402

register_tool("analyze_python_ast", SecurityLevel.SAFE)
register_tool("find_python_symbol", SecurityLevel.SAFE)

tools["analyze_python_ast"] = {
    "func": harness_protect("analyze_python_ast")(analyze_python_ast),
    "schema": {
        "name": "analyze_python_ast",
        "description": (
            "使用 Python 标准库 AST 解析指定 .py 文件，返回导入、类、函数、"
            "参数、装饰器和源码位置；不会导入或执行目标代码"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Python 文件相对路径（相对于项目根目录）",
                },
            },
            "required": ["path"],
        },
    },
}

tools["find_python_symbol"] = {
    "func": harness_protect("find_python_symbol")(find_python_symbol),
    "schema": {
        "name": "find_python_symbol",
        "description": (
            "基于 AST 在 Python 文件或目录中精确查找类/函数定义，"
            "可选返回名称和属性引用"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "要查找的 Python 标识符（精确匹配）",
                },
                "path": {
                    "type": "string",
                    "description": "可选的相对文件或目录范围，默认扫描整个项目",
                    "default": "",
                },
                "include_references": {
                    "type": "boolean",
                    "description": "是否同时返回 Name/Attribute 引用，默认 false",
                    "default": False,
                },
            },
            "required": ["symbol"],
        },
    },
}

# ── v0.9：Tree-sitter 多语言结构工具 ────────────────────────
from myagent.tools.syntax_tools import analyze_code_structure, find_code_symbol  # noqa: E402

register_tool("analyze_code_structure", SecurityLevel.SAFE)
register_tool("find_code_symbol", SecurityLevel.SAFE)

tools["analyze_code_structure"] = {
    "func": harness_protect("analyze_code_structure")(analyze_code_structure),
    "schema": {
        "name": "analyze_code_structure",
        "description": (
            "使用 Tree-sitter 分析 Python、JavaScript/TypeScript、Java、C/C++，"
            "返回统一的符号、导入和语法错误结构；不会执行目标代码"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "项目内源代码文件相对路径",
                },
                "language": {
                    "type": "string",
                    "description": "可选语言覆盖：python/javascript/typescript/tsx/java/c/cpp",
                    "default": "",
                },
            },
            "required": ["path"],
        },
    },
}

tools["find_code_symbol"] = {
    "func": harness_protect("find_code_symbol")(find_code_symbol),
    "schema": {
        "name": "find_code_symbol",
        "description": "跨多种语言精确查找类、接口、函数、方法等符号定义",
        "parameters": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "description": "精确符号名称"},
                "path": {
                    "type": "string",
                    "description": "可选文件或目录范围，默认整个项目",
                    "default": "",
                },
                "language": {
                    "type": "string",
                    "description": "可选语言过滤",
                    "default": "",
                },
            },
            "required": ["symbol"],
        },
    },
}
