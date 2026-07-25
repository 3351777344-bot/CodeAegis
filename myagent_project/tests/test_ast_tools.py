import json

from harness.classifier import SecurityLevel, get_tool_security_level
from myagent.config import get_settings
from myagent.tools import tools
from myagent.tools.ast_tools import analyze_python_ast, find_python_symbol


def _set_project(monkeypatch, project_root):
    monkeypatch.setenv("PROJECT_ROOT", str(project_root))
    get_settings.cache_clear()


def test_analyze_python_ast_returns_structural_outline(tmp_path, monkeypatch):
    source = tmp_path / "sample.py"
    source.write_text(
        '"""demo module"""\n'
        "from pathlib import Path\n\n"
        "class Greeter:\n"
        "    def hello(self, name: str) -> str:\n"
        '        return f"Hello {name}"\n',
        encoding="utf-8",
    )
    _set_project(monkeypatch, tmp_path)

    result = json.loads(analyze_python_ast("sample.py"))

    assert result["ok"] is True
    assert result["module_docstring"] == "demo module"
    assert result["imports"][0]["module"] == "pathlib"
    assert [item["qualified_name"] for item in result["symbols"]] == [
        "Greeter",
        "Greeter.hello",
    ]
    assert result["symbols"][1]["parameters"] == ["self", "name"]
    get_settings.cache_clear()


def test_find_python_symbol_scans_definitions_and_references(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text(
        "def calculate(value):\n    return value\n\ncalculate(1)\n",
        encoding="utf-8",
    )
    _set_project(monkeypatch, tmp_path)

    result = json.loads(find_python_symbol("calculate", include_references=True))

    assert any(item["kind"] == "definition" for item in result["results"])
    assert any(item["kind"] == "reference" for item in result["results"])
    get_settings.cache_clear()


def test_ast_tools_are_registered_as_harness_safe():
    assert "analyze_python_ast" in tools
    assert "find_python_symbol" in tools
    assert get_tool_security_level("analyze_python_ast") is SecurityLevel.SAFE
    assert get_tool_security_level("find_python_symbol") is SecurityLevel.SAFE
