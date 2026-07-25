import json

from myagent.config import get_settings
from myagent.mcp_server import MCP_TOOL_NAMES, mcp_analyze_python_ast


def test_mcp_surface_is_read_only():
    assert "analyze_python_ast" in MCP_TOOL_NAMES
    assert "find_python_symbol" in MCP_TOOL_NAMES
    assert "analyze_code_structure" in MCP_TOOL_NAMES
    assert "find_code_symbol" in MCP_TOOL_NAMES
    assert "write_file" not in MCP_TOOL_NAMES
    assert "execute_command" not in MCP_TOOL_NAMES
    assert "run_test" not in MCP_TOOL_NAMES


def test_mcp_adapter_reuses_registered_ast_tool(tmp_path, monkeypatch):
    (tmp_path / "module.py").write_text("def answer():\n    return 42\n", encoding="utf-8")
    monkeypatch.setenv("PROJECT_ROOT", str(tmp_path))
    get_settings.cache_clear()

    result = json.loads(mcp_analyze_python_ast("module.py"))

    assert result["ok"] is True
    assert result["symbols"][0]["name"] == "answer"
    get_settings.cache_clear()
