"""Configuration models for external MCP servers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


ALLOWED_RISK_LEVELS = {"safe", "dangerous", "forbidden"}


@dataclass(slots=True)
class MCPServerConfig:
    name: str
    transport: str
    tools: dict[str, str]
    command: str | None = None
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    url: str | None = None

    @classmethod
    def from_dict(cls, name: str, raw: dict[str, Any]) -> "MCPServerConfig":
        transport = str(raw.get("transport", "stdio")).strip().lower()
        if transport not in {"stdio", "streamable-http"}:
            raise ValueError(
                f"MCP server {name!r} transport 必须是 stdio 或 streamable-http"
            )

        tools_raw = raw.get("tools", {})
        if not isinstance(tools_raw, dict) or not tools_raw:
            raise ValueError(f"MCP server {name!r} 必须配置非空 tools 白名单")
        tools: dict[str, str] = {}
        for tool_name, risk in tools_raw.items():
            level = str(risk).strip().lower()
            if level not in ALLOWED_RISK_LEVELS:
                raise ValueError(
                    f"MCP tool {name}.{tool_name} 风险等级无效: {risk!r}"
                )
            tools[str(tool_name)] = level

        command = raw.get("command")
        url = raw.get("url")
        if transport == "stdio" and not command:
            raise ValueError(f"MCP stdio server {name!r} 缺少 command")
        if transport == "streamable-http" and not url:
            raise ValueError(f"MCP HTTP server {name!r} 缺少 url")

        args = raw.get("args", [])
        env = raw.get("env", {})
        if not isinstance(args, list) or not all(isinstance(item, str) for item in args):
            raise ValueError(f"MCP server {name!r} args 必须是字符串数组")
        if not isinstance(env, dict):
            raise ValueError(f"MCP server {name!r} env 必须是对象")

        return cls(
            name=name,
            transport=transport,
            tools=tools,
            command=str(command) if command else None,
            args=list(args),
            env={str(key): str(value) for key, value in env.items()},
            url=str(url) if url else None,
        )
