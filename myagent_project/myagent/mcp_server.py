"""Read-only MCP adapter for CodeAegis tools.

The MCP layer is intentionally thin: every request is dispatched to the
existing Harness-wrapped tool registry.  Mutating and command-execution tools
are not exported because an MCP stdio process cannot safely reuse the current
interactive y/n approval channel without interfering with protocol I/O.
"""

from __future__ import annotations

from typing import Any

from myagent.tools import tools as CODEAEGIS_TOOLS


MCP_TOOL_NAMES = (
    "list_files",
    "read_file",
    "search_text",
    "analyze_python_ast",
    "find_python_symbol",
    "analyze_code_structure",
    "find_code_symbol",
)


def _dispatch(name: str, **arguments: Any) -> str:
    tool = CODEAEGIS_TOOLS[name]
    return str(tool["func"](**arguments))


def mcp_list_files() -> str:
    """列出受控项目根目录下的文件树。"""
    return _dispatch("list_files")


def mcp_read_file(path: str) -> str:
    """读取项目内文件并附加行号；越界路径会被 Harness 阻断。"""
    return _dispatch("read_file", path=path)


def mcp_search_text(keyword: str) -> str:
    """在项目文本文件中执行大小写不敏感的关键词搜索。"""
    return _dispatch("search_text", keyword=keyword)


def mcp_analyze_python_ast(path: str) -> str:
    """解析 Python 文件结构，不导入或执行目标代码。"""
    return _dispatch("analyze_python_ast", path=path)


def mcp_find_python_symbol(
    symbol: str,
    path: str = "",
    include_references: bool = False,
) -> str:
    """精确查找 Python 类/函数定义及可选引用。"""
    return _dispatch(
        "find_python_symbol",
        symbol=symbol,
        path=path,
        include_references=include_references,
    )


def mcp_analyze_code_structure(path: str, language: str = "") -> str:
    """使用统一 Tree-sitter 契约分析多语言源代码。"""
    return _dispatch("analyze_code_structure", path=path, language=language)


def mcp_find_code_symbol(
    symbol: str,
    path: str = "",
    language: str = "",
) -> str:
    """跨支持语言精确查找符号定义。"""
    return _dispatch(
        "find_code_symbol",
        symbol=symbol,
        path=path,
        language=language,
    )


def create_server():
    """Create the FastMCP server, keeping the SDK an optional dependency."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError(
            'MCP 依赖未安装，请运行: pip install -e ".[mcp]"'
        ) from exc

    server = FastMCP(
        "CodeAegis",
        instructions=(
            "CodeAegis 项目只读分析服务。所有工具均复用本地路径边界、"
            "风险分级和审计 Harness。"
        ),
    )
    server.add_tool(mcp_list_files, name="list_files")
    server.add_tool(mcp_read_file, name="read_file")
    server.add_tool(mcp_search_text, name="search_text")
    server.add_tool(mcp_analyze_python_ast, name="analyze_python_ast")
    server.add_tool(mcp_find_python_symbol, name="find_python_symbol")
    server.add_tool(mcp_analyze_code_structure, name="analyze_code_structure")
    server.add_tool(mcp_find_code_symbol, name="find_code_symbol")
    return server


def main() -> None:
    """Run the local MCP server over stdio."""
    create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
