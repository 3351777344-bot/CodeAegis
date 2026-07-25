"""Load allowlisted external MCP tools into the CodeAegis tool registry."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from harness.classifier import SecurityLevel, TOOL_SECURITY_LEVELS, register_tool
from harness.sandbox import harness_protect
from myagent.mcp_host.client import call_tool, discover_tools
from myagent.mcp_host.models import MCPServerConfig
from myagent.tools import tools as CODEAEGIS_TOOLS


_REGISTERED_EXTERNAL_TOOLS: set[str] = set()
_VALID_TOOL_NAME = re.compile(r"[^a-zA-Z0-9_-]+")


def load_external_mcp_tools(
    project_root: str | Path,
    *,
    enabled: bool,
    config_file: str = ".codeaegis/mcp.json",
    timeout: int = 30,
) -> tuple[list[str], list[str]]:
    """Discover and register explicitly allowlisted external MCP tools."""
    _clear_previous_tools()
    if not enabled:
        return [], []

    root = Path(project_root).resolve()
    config_path = (root / config_file).resolve()
    if not _is_within(root, config_path):
        return [], [f"MCP 配置路径越界: {config_file}"]
    if not config_path.is_file():
        return [], [f"MCP 已启用，但配置文件不存在: {config_path}"]

    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        servers_raw = raw.get("servers", {})
        if not isinstance(servers_raw, dict):
            raise ValueError("servers 必须是对象")
    except Exception as exc:
        return [], [f"MCP 配置读取失败: {exc}"]

    registered: list[str] = []
    warnings: list[str] = []
    for server_name, server_raw in servers_raw.items():
        try:
            if not isinstance(server_raw, dict):
                raise ValueError("server 配置必须是对象")
            server = MCPServerConfig.from_dict(str(server_name), server_raw)
            available = {
                item.name: item
                for item in discover_tools(server, timeout=timeout)
            }
        except Exception as exc:
            warnings.append(f"MCP server {server_name!r} 加载失败: {exc}")
            continue

        for remote_name, risk in server.tools.items():
            if risk == "forbidden":
                continue
            remote_tool = available.get(remote_name)
            if remote_tool is None:
                warnings.append(
                    f"MCP tool {server.name}.{remote_name} 不存在或未被服务端公开"
                )
                continue
            local_name = _local_tool_name(server.name, remote_name)
            if local_name in CODEAEGIS_TOOLS:
                warnings.append(f"MCP tool 名称冲突，已跳过: {local_name}")
                continue
            _register_external_tool(
                local_name=local_name,
                remote_name=remote_name,
                remote_tool=remote_tool,
                server=server,
                risk=risk,
                timeout=timeout,
            )
            registered.append(local_name)

    return registered, warnings


def _register_external_tool(
    *,
    local_name: str,
    remote_name: str,
    remote_tool: Any,
    server: MCPServerConfig,
    risk: str,
    timeout: int,
) -> None:
    level = (
        SecurityLevel.SAFE
        if risk == "safe"
        else SecurityLevel.DANGEROUS
    )
    register_tool(local_name, level)

    def invoke(**arguments: Any) -> str:
        return call_tool(
            server,
            remote_name,
            arguments,
            timeout=timeout,
        )

    description = getattr(remote_tool, "description", None) or (
        f"External MCP tool {server.name}.{remote_name}"
    )
    input_schema = getattr(remote_tool, "inputSchema", None) or {
        "type": "object",
        "properties": {},
    }
    CODEAEGIS_TOOLS[local_name] = {
        "func": harness_protect(local_name)(invoke),
        "schema": {
            "name": local_name,
            "description": f"[MCP:{server.name}] {description}",
            "parameters": input_schema,
        },
        "source": {
            "kind": "mcp",
            "server": server.name,
            "remote_tool": remote_name,
            "risk": risk,
        },
    }
    _REGISTERED_EXTERNAL_TOOLS.add(local_name)


def _clear_previous_tools() -> None:
    for name in _REGISTERED_EXTERNAL_TOOLS:
        CODEAEGIS_TOOLS.pop(name, None)
        TOOL_SECURITY_LEVELS.pop(name, None)
    _REGISTERED_EXTERNAL_TOOLS.clear()


def _local_tool_name(server: str, tool: str) -> str:
    value = f"mcp_{server}_{tool}"
    value = _VALID_TOOL_NAME.sub("_", value).strip("_")
    return value[:64]


def _is_within(root: Path, target: Path) -> bool:
    try:
        target.relative_to(root)
        return True
    except ValueError:
        return False
