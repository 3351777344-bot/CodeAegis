import json

import pytest

pytest.importorskip("tree_sitter")

from myagent.config import get_settings
from myagent.tools.syntax_tools import analyze_code_structure, find_code_symbol


def _set_project(monkeypatch, root):
    monkeypatch.setenv("PROJECT_ROOT", str(root))
    get_settings.cache_clear()


@pytest.mark.parametrize(
    ("filename", "source", "language", "expected"),
    [
        (
            "app.js",
            'import x from "m";\nclass Greeter { hello(name) { return name; } }\n'
            "function answer() { return 42; }\n",
            "javascript",
            {"Greeter", "hello", "answer"},
        ),
        (
            "App.java",
            "package demo;\nimport java.util.List;\n"
            "class App { App() {} int answer() { return 42; } }\n",
            "java",
            {"App", "answer"},
        ),
        (
            "calc.c",
            "#include <stdio.h>\nstruct Point { int x; };\n"
            "int add(int a, int b) { return a + b; }\n",
            "c",
            {"Point", "add"},
        ),
        (
            "service.ts",
            'import { X } from "m";\ninterface Service {}\n'
            "const run = (value: number) => value;\n",
            "typescript",
            {"Service", "run"},
        ),
    ],
)
def test_multilanguage_structure_contract(
    tmp_path,
    monkeypatch,
    filename,
    source,
    language,
    expected,
):
    (tmp_path / filename).write_text(source, encoding="utf-8")
    _set_project(monkeypatch, tmp_path)

    result = json.loads(analyze_code_structure(filename))

    assert result["ok"] is True
    assert result["language"] == language
    assert expected <= {item["name"] for item in result["symbols"]}
    assert {"symbols", "imports", "syntax_errors", "has_errors"} <= result.keys()
    get_settings.cache_clear()


def test_find_code_symbol_scans_across_languages(tmp_path, monkeypatch):
    (tmp_path / "one.js").write_text("function shared() {}\n", encoding="utf-8")
    (tmp_path / "Two.java").write_text(
        "class Two { int shared() { return 1; } }\n",
        encoding="utf-8",
    )
    _set_project(monkeypatch, tmp_path)

    result = json.loads(find_code_symbol("shared"))

    assert result["result_count"] == 2
    assert {item["language"] for item in result["results"]} == {
        "javascript",
        "java",
    }
    get_settings.cache_clear()
