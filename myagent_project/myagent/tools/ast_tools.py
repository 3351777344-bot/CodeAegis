"""Python AST tools for structural code inspection.

The functions in this module are deliberately read-only.  They use Python's
standard-library ``ast`` parser, never import or execute the inspected module,
and apply the same project-root boundary used by the rest of CodeAegis.
"""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
from typing import Any, Iterable

from myagent.config import get_settings


IGNORE_DIRS = {
    ".git",
    ".idea",
    ".mypy_cache",
    ".pytest_cache",
    ".venv",
    ".vscode",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "venv",
}
MAX_SOURCE_BYTES = 2 * 1024 * 1024
MAX_SYMBOLS = 300
MAX_RESULTS = 200


def _project_root() -> Path:
    return Path(get_settings().project_root).resolve()


def _resolve_in_project(path: str, *, require_python_file: bool = False) -> Path:
    root = _project_root()
    target = (root / path).resolve() if path else root
    try:
        common = os.path.commonpath([str(root), str(target)])
    except (OSError, ValueError) as exc:
        raise ValueError(f"无法解析路径: {path}") from exc
    if common != str(root):
        raise PermissionError(f"路径越界: {path}")
    if not target.exists():
        raise FileNotFoundError(f"路径不存在: {path}")
    if require_python_file and (not target.is_file() or target.suffix.lower() != ".py"):
        raise ValueError(f"AST 分析仅支持 Python 文件 (.py): {path}")
    return target


def _read_python_source(target: Path) -> str:
    if target.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError(
            f"文件超过 AST 分析上限 {MAX_SOURCE_BYTES // 1024 // 1024} MiB: {target.name}"
        )
    try:
        return target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return target.read_text(encoding="gbk")


def _parse_file(target: Path) -> ast.Module:
    source = _read_python_source(target)
    return ast.parse(source, filename=str(target), type_comments=True)


def _safe_unparse(node: ast.AST) -> str:
    try:
        return ast.unparse(node)
    except Exception:
        return node.__class__.__name__


def _truncate(text: str | None, limit: int = 240) -> str | None:
    if text is None or len(text) <= limit:
        return text
    return text[:limit] + "…"


def _parameter_names(arguments: ast.arguments) -> list[str]:
    parameters: list[str] = []
    parameters.extend(arg.arg for arg in arguments.posonlyargs)
    parameters.extend(arg.arg for arg in arguments.args)
    if arguments.vararg:
        parameters.append(f"*{arguments.vararg.arg}")
    parameters.extend(arg.arg for arg in arguments.kwonlyargs)
    if arguments.kwarg:
        parameters.append(f"**{arguments.kwarg.arg}")
    return parameters


class _SymbolCollector(ast.NodeVisitor):
    def __init__(self) -> None:
        self.scope: list[str] = []
        self.symbols: list[dict[str, Any]] = []

    def _append(self, node: ast.AST, *, name: str, kind: str, **extra: Any) -> None:
        qualified_name = ".".join([*self.scope, name])
        self.symbols.append(
            {
                "name": name,
                "qualified_name": qualified_name,
                "kind": kind,
                "line": getattr(node, "lineno", None),
                "end_line": getattr(node, "end_lineno", None),
                **extra,
            }
        )

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._append(
            node,
            name=node.name,
            kind="class",
            bases=[_safe_unparse(base) for base in node.bases],
            decorators=[_safe_unparse(item) for item in node.decorator_list],
            docstring=_truncate(ast.get_docstring(node, clean=True)),
        )
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node, kind="function")

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node, kind="async_function")

    def _visit_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        *,
        kind: str,
    ) -> None:
        self._append(
            node,
            name=node.name,
            kind=kind,
            parameters=_parameter_names(node.args),
            returns=_safe_unparse(node.returns) if node.returns else None,
            decorators=[_safe_unparse(item) for item in node.decorator_list],
            docstring=_truncate(ast.get_docstring(node, clean=True)),
        )
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()


def _imports(tree: ast.Module) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            results.append(
                {
                    "kind": "import",
                    "modules": [
                        {"name": alias.name, "as": alias.asname} for alias in node.names
                    ],
                    "line": node.lineno,
                }
            )
        elif isinstance(node, ast.ImportFrom):
            results.append(
                {
                    "kind": "from",
                    "module": "." * node.level + (node.module or ""),
                    "names": [
                        {"name": alias.name, "as": alias.asname} for alias in node.names
                    ],
                    "line": node.lineno,
                }
            )
    return sorted(results, key=lambda item: item["line"])


def analyze_python_ast(path: str) -> str:
    """Return a JSON structural outline for one Python source file."""
    try:
        target = _resolve_in_project(path, require_python_file=True)
        tree = _parse_file(target)
    except SyntaxError as exc:
        return json.dumps(
            {
                "ok": False,
                "path": path,
                "error": "syntax_error",
                "message": exc.msg,
                "line": exc.lineno,
                "offset": exc.offset,
            },
            ensure_ascii=False,
            indent=2,
        )
    except Exception as exc:
        return json.dumps(
            {"ok": False, "path": path, "error": type(exc).__name__, "message": str(exc)},
            ensure_ascii=False,
            indent=2,
        )

    collector = _SymbolCollector()
    collector.visit(tree)
    symbols = collector.symbols[:MAX_SYMBOLS]
    payload = {
        "ok": True,
        "path": str(target.relative_to(_project_root())),
        "module_docstring": _truncate(ast.get_docstring(tree, clean=True), 500),
        "imports": _imports(tree),
        "symbols": symbols,
        "symbol_count": len(collector.symbols),
        "truncated": len(collector.symbols) > len(symbols),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _python_files(scope: Path) -> Iterable[Path]:
    if scope.is_file():
        if scope.suffix.lower() == ".py":
            yield scope
        return
    for dirpath, dirnames, filenames in os.walk(scope):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in IGNORE_DIRS and not name.startswith(".")
        )
        for filename in sorted(filenames):
            if filename.endswith(".py"):
                yield Path(dirpath) / filename


def _definition_matches(tree: ast.Module, symbol: str) -> list[ast.AST]:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == symbol
    ]


def _reference_matches(tree: ast.Module, symbol: str) -> list[ast.AST]:
    matches: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == symbol:
            matches.append(node)
        elif isinstance(node, ast.Attribute) and node.attr == symbol:
            matches.append(node)
    return matches


def find_python_symbol(
    symbol: str,
    path: str = "",
    include_references: bool = False,
) -> str:
    """Find exact Python symbol definitions and optional references in a scope."""
    if not symbol.isidentifier():
        return json.dumps(
            {
                "ok": False,
                "symbol": symbol,
                "error": "symbol 必须是合法的 Python 标识符",
            },
            ensure_ascii=False,
            indent=2,
        )

    try:
        scope = _resolve_in_project(path)
    except Exception as exc:
        return json.dumps(
            {"ok": False, "symbol": symbol, "error": str(exc)},
            ensure_ascii=False,
            indent=2,
        )

    results: list[dict[str, Any]] = []
    parse_errors: list[dict[str, Any]] = []
    root = _project_root()
    for python_file in _python_files(scope):
        try:
            tree = _parse_file(python_file)
        except (OSError, UnicodeError, ValueError, SyntaxError) as exc:
            parse_errors.append(
                {"path": str(python_file.relative_to(root)), "error": str(exc)}
            )
            continue

        for node in _definition_matches(tree, symbol):
            results.append(
                {
                    "path": str(python_file.relative_to(root)),
                    "kind": "definition",
                    "node_type": node.__class__.__name__,
                    "line": getattr(node, "lineno", None),
                    "end_line": getattr(node, "end_lineno", None),
                }
            )
        if include_references:
            for node in _reference_matches(tree, symbol):
                results.append(
                    {
                        "path": str(python_file.relative_to(root)),
                        "kind": "reference",
                        "node_type": node.__class__.__name__,
                        "line": getattr(node, "lineno", None),
                        "column": getattr(node, "col_offset", None),
                    }
                )
        if len(results) >= MAX_RESULTS:
            break

    limited_results = results[:MAX_RESULTS]
    return json.dumps(
        {
            "ok": True,
            "symbol": symbol,
            "scope": path or ".",
            "include_references": include_references,
            "results": limited_results,
            "result_count": len(limited_results),
            "truncated": len(results) > len(limited_results),
            "parse_errors": parse_errors[:20],
        },
        ensure_ascii=False,
        indent=2,
    )
