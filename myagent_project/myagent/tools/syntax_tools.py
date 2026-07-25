"""Unified Tree-sitter structural analysis for common teaching languages."""

from __future__ import annotations

import importlib
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

from myagent.config import get_settings


MAX_SOURCE_BYTES = 2 * 1024 * 1024
MAX_SYMBOLS = 300
MAX_ERRORS = 50
MAX_SCAN_RESULTS = 200
MAX_VISITED_NODES = 50_000

EXTENSION_LANGUAGES = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".java": "java",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".hh": "cpp",
    ".hpp": "cpp",
    ".hxx": "cpp",
}
SUPPORTED_LANGUAGES = {
    "python",
    "javascript",
    "typescript",
    "tsx",
    "java",
    "c",
    "cpp",
}
IGNORE_DIRS = {
    ".codeaegis",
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
SYMBOL_TYPES: dict[str, dict[str, str]] = {
    "python": {
        "class_definition": "class",
        "function_definition": "function",
    },
    "javascript": {
        "class_declaration": "class",
        "function_declaration": "function",
        "generator_function_declaration": "function",
        "method_definition": "method",
    },
    "typescript": {
        "class_declaration": "class",
        "interface_declaration": "interface",
        "enum_declaration": "enum",
        "type_alias_declaration": "type",
        "function_declaration": "function",
        "generator_function_declaration": "function",
        "method_definition": "method",
    },
    "tsx": {
        "class_declaration": "class",
        "interface_declaration": "interface",
        "enum_declaration": "enum",
        "type_alias_declaration": "type",
        "function_declaration": "function",
        "method_definition": "method",
    },
    "java": {
        "class_declaration": "class",
        "interface_declaration": "interface",
        "enum_declaration": "enum",
        "record_declaration": "record",
        "annotation_type_declaration": "annotation",
        "method_declaration": "method",
        "constructor_declaration": "constructor",
    },
    "c": {
        "function_definition": "function",
        "struct_specifier": "struct",
        "union_specifier": "union",
        "enum_specifier": "enum",
    },
    "cpp": {
        "function_definition": "function",
        "class_specifier": "class",
        "struct_specifier": "struct",
        "union_specifier": "union",
        "enum_specifier": "enum",
        "namespace_definition": "namespace",
    },
}
IMPORT_TYPES = {
    "python": {"import_statement", "import_from_statement"},
    "javascript": {"import_statement"},
    "typescript": {"import_statement"},
    "tsx": {"import_statement"},
    "java": {"package_declaration", "import_declaration"},
    "c": {"preproc_include"},
    "cpp": {"preproc_include"},
}
IDENTIFIER_TYPES = {
    "identifier",
    "field_identifier",
    "namespace_identifier",
    "property_identifier",
    "type_identifier",
}


def analyze_code_structure(path: str, language: str = "") -> str:
    """Analyze one supported source file and return the unified JSON contract."""
    try:
        target = _resolve_in_project(path, require_file=True)
        selected = _select_language(target, language)
        source = _read_source(target)
        tree = _get_parser(selected).parse(source)
        if tree is None:
            raise RuntimeError("Tree-sitter parser 未返回语法树")
        payload = _analyze_tree(tree.root_node, source, selected)
        payload.update(
            {
                "ok": True,
                "path": target.relative_to(_project_root()).as_posix(),
                "language": selected,
            }
        )
    except Exception as exc:
        payload = {
            "ok": False,
            "path": path,
            "language": language or None,
            "error": type(exc).__name__,
            "message": str(exc),
        }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def find_code_symbol(
    symbol: str,
    path: str = "",
    language: str = "",
) -> str:
    """Find exact symbol definitions across supported source files."""
    if not symbol.strip():
        return json.dumps(
            {"ok": False, "error": "symbol 不能为空"},
            ensure_ascii=False,
            indent=2,
        )
    try:
        scope = _resolve_in_project(path)
        requested = _normalize_language(language)
    except Exception as exc:
        return json.dumps(
            {"ok": False, "symbol": symbol, "error": str(exc)},
            ensure_ascii=False,
            indent=2,
        )

    results: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    root = _project_root()
    for source_file in _source_files(scope, requested):
        try:
            selected = _select_language(source_file, requested)
            source = _read_source(source_file)
            tree = _get_parser(selected).parse(source)
            if tree is None:
                raise RuntimeError("Tree-sitter parser 未返回语法树")
            analysis = _analyze_tree(tree.root_node, source, selected)
            for item in analysis["symbols"]:
                if item["name"] == symbol:
                    results.append(
                        {
                            "path": source_file.relative_to(root).as_posix(),
                            "language": selected,
                            **item,
                        }
                    )
                    if len(results) >= MAX_SCAN_RESULTS:
                        break
        except Exception as exc:
            errors.append(
                {
                    "path": source_file.relative_to(root).as_posix(),
                    "error": str(exc),
                }
            )
        if len(results) >= MAX_SCAN_RESULTS:
            break

    return json.dumps(
        {
            "ok": True,
            "symbol": symbol,
            "scope": path or ".",
            "language": requested or "auto",
            "results": results,
            "result_count": len(results),
            "truncated": len(results) >= MAX_SCAN_RESULTS,
            "parse_errors": errors[:20],
        },
        ensure_ascii=False,
        indent=2,
    )


def _analyze_tree(root_node: Any, source: bytes, language: str) -> dict[str, Any]:
    symbols: list[dict[str, Any]] = []
    imports: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    stack = [root_node]
    visited = 0
    while stack and visited < MAX_VISITED_NODES:
        node = stack.pop()
        visited += 1
        if node.type == "ERROR" or node.is_missing:
            if len(errors) < MAX_ERRORS:
                errors.append(_location(node) | {"type": node.type})

        kind = SYMBOL_TYPES[language].get(node.type)
        if kind and len(symbols) < MAX_SYMBOLS:
            name_node = _name_node(node)
            if name_node is not None:
                symbols.append(
                    {
                        "name": _node_text(name_node, source),
                        "kind": kind,
                        **_location(node),
                        "signature": _signature(node, source),
                    }
                )
        elif (
            language in {"javascript", "typescript", "tsx"}
            and node.type == "variable_declarator"
            and len(symbols) < MAX_SYMBOLS
        ):
            value = node.child_by_field_name("value")
            name_node = node.child_by_field_name("name")
            if (
                value is not None
                and value.type in {"arrow_function", "function_expression"}
                and name_node is not None
            ):
                symbols.append(
                    {
                        "name": _node_text(name_node, source),
                        "kind": "function",
                        **_location(node),
                        "signature": _signature(node, source),
                    }
                )

        if node.type in IMPORT_TYPES[language]:
            imports.append(
                {
                    "text": _node_text(node, source)[:300],
                    **_location(node),
                }
            )
        stack.extend(reversed(node.children))

    return {
        "symbols": symbols,
        "symbol_count": len(symbols),
        "imports": imports[:200],
        "syntax_errors": errors,
        "has_errors": bool(errors) or bool(root_node.has_error),
        "truncated": bool(stack) or len(symbols) >= MAX_SYMBOLS,
        "visited_nodes": visited,
    }


def _name_node(node: Any) -> Any | None:
    direct = node.child_by_field_name("name")
    if direct is not None:
        return direct
    declarator = node.child_by_field_name("declarator")
    if declarator is not None:
        return _identifier_in_declarator(declarator)
    return None


def _identifier_in_declarator(node: Any) -> Any | None:
    named = node.child_by_field_name("name")
    if named is not None:
        return _identifier_in_declarator(named) or named
    declarator = node.child_by_field_name("declarator")
    if declarator is not None:
        return _identifier_in_declarator(declarator)
    if node.type in IDENTIFIER_TYPES:
        return node
    for child in reversed(node.named_children):
        found = _identifier_in_declarator(child)
        if found is not None:
            return found
    return None


def _signature(node: Any, source: bytes) -> str:
    body = node.child_by_field_name("body")
    end_byte = body.start_byte if body is not None else node.end_byte
    text = source[node.start_byte:end_byte].decode("utf-8", errors="replace")
    return " ".join(text.split())[:400]


def _location(node: Any) -> dict[str, int]:
    return {
        "line": node.start_point.row + 1,
        "column": node.start_point.column + 1,
        "end_line": node.end_point.row + 1,
    }


def _node_text(node: Any, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


@lru_cache(maxsize=None)
def _language_object(language: str):
    try:
        from tree_sitter import Language
    except ImportError as exc:
        raise RuntimeError(
            '多语言 AST 依赖未安装，请运行: pip install -e ".[syntax]"'
        ) from exc

    modules = {
        "python": ("tree_sitter_python", "language"),
        "javascript": ("tree_sitter_javascript", "language"),
        "typescript": ("tree_sitter_typescript", "language_typescript"),
        "tsx": ("tree_sitter_typescript", "language_tsx"),
        "java": ("tree_sitter_java", "language"),
        "c": ("tree_sitter_c", "language"),
        "cpp": ("tree_sitter_cpp", "language"),
    }
    module_name, factory_name = modules[language]
    try:
        module = importlib.import_module(module_name)
    except ImportError as exc:
        raise RuntimeError(
            f"{language} parser 未安装，请运行: pip install -e \".[syntax]\""
        ) from exc
    return Language(getattr(module, factory_name)())


def _get_parser(language: str):
    from tree_sitter import Parser

    return Parser(_language_object(language))


def _select_language(path: Path, requested: str) -> str:
    selected = _normalize_language(requested)
    if not selected:
        selected = EXTENSION_LANGUAGES.get(path.suffix.lower(), "")
    if selected not in SUPPORTED_LANGUAGES:
        raise ValueError(
            f"不支持的语言或文件扩展名: {requested or path.suffix}；"
            f"支持 {', '.join(sorted(SUPPORTED_LANGUAGES))}"
        )
    return selected


def _normalize_language(requested: str) -> str:
    selected = requested.strip().lower()
    aliases = {
        "js": "javascript",
        "ts": "typescript",
        "c++": "cpp",
    }
    selected = aliases.get(selected, selected)
    if selected and selected not in SUPPORTED_LANGUAGES:
        raise ValueError(
            f"不支持的语言: {requested}；"
            f"支持 {', '.join(sorted(SUPPORTED_LANGUAGES))}"
        )
    return selected


def _project_root() -> Path:
    return Path(get_settings().project_root).resolve()


def _resolve_in_project(path: str, *, require_file: bool = False) -> Path:
    root = _project_root()
    target = (root / path).resolve() if path else root
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise PermissionError(f"路径越界: {path}") from exc
    if not target.exists():
        raise FileNotFoundError(f"路径不存在: {path}")
    if require_file and not target.is_file():
        raise ValueError(f"必须指定源代码文件: {path}")
    return target


def _read_source(path: Path) -> bytes:
    if path.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError(f"文件超过分析上限 2 MiB: {path.name}")
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8").encode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("gbk").encode("utf-8")


def _source_files(scope: Path, requested_language: str) -> Iterable[Path]:
    if scope.is_file():
        yield scope
        return
    allowed_extensions = {
        extension
        for extension, language in EXTENSION_LANGUAGES.items()
        if not requested_language
        or language == requested_language
        or (requested_language == "javascript" and language == "javascript")
    }
    for dirpath, dirnames, filenames in os.walk(scope):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in IGNORE_DIRS and not name.startswith(".")
        )
        for filename in sorted(filenames):
            path = Path(dirpath) / filename
            if path.suffix.lower() in allowed_extensions:
                yield path
