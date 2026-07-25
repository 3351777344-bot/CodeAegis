"""Short-lived MCP client sessions used for discovery and tool calls."""

from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from myagent.mcp_host.models import MCPServerConfig


def discover_tools(server: MCPServerConfig, *, timeout: int) -> list[Any]:
    return _run_sync(_discover_tools(server, timeout=timeout))


def call_tool(
    server: MCPServerConfig,
    tool_name: str,
    arguments: dict[str, Any],
    *,
    timeout: int,
) -> str:
    return _run_sync(
        _call_tool(server, tool_name, arguments, timeout=timeout)
    )


async def _discover_tools(
    server: MCPServerConfig,
    *,
    timeout: int,
) -> list[Any]:
    async with _open_session(server, timeout=timeout) as session:
        result = await asyncio.wait_for(session.list_tools(), timeout=timeout)
        return list(result.tools)


async def _call_tool(
    server: MCPServerConfig,
    tool_name: str,
    arguments: dict[str, Any],
    *,
    timeout: int,
) -> str:
    async with _open_session(server, timeout=timeout) as session:
        result = await asyncio.wait_for(
            session.call_tool(tool_name, arguments),
            timeout=timeout,
        )
        return _render_tool_result(result)


@asynccontextmanager
async def _open_session(
    server: MCPServerConfig,
    *,
    timeout: int,
) -> AsyncIterator[Any]:
    try:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        from mcp.client.streamable_http import streamable_http_client
    except ImportError as exc:
        raise RuntimeError(
            'MCP Client 依赖未安装，请运行: pip install -e ".[mcp]"'
        ) from exc

    if server.transport == "stdio":
        environment = dict(os.environ)
        environment.update(_resolve_environment(server.env))
        parameters = StdioServerParameters(
            command=server.command or "",
            args=server.args,
            env=environment,
        )
        async with stdio_client(parameters) as (read_stream, write_stream):
            async with ClientSession(
                read_stream,
                write_stream,
                read_timeout_seconds=_timeout_delta(timeout),
            ) as session:
                await asyncio.wait_for(session.initialize(), timeout=timeout)
                yield session
        return

    async with streamable_http_client(server.url or "") as (
        read_stream,
        write_stream,
        _session_id,
    ):
        async with ClientSession(
            read_stream,
            write_stream,
            read_timeout_seconds=_timeout_delta(timeout),
        ) as session:
            await asyncio.wait_for(session.initialize(), timeout=timeout)
            yield session


def _run_sync(coroutine):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    coroutine.close()
    raise RuntimeError(
        "同步 Agent 执行线程中检测到活动事件循环，无法安全调用 MCP；"
        "请在线程 Worker 中执行 Runtime。"
    )


def _resolve_environment(values: dict[str, str]) -> dict[str, str]:
    resolved: dict[str, str] = {}
    for key, value in values.items():
        if value.startswith("${") and value.endswith("}"):
            variable = value[2:-1]
            if variable not in os.environ:
                raise RuntimeError(f"MCP 环境变量未设置: {variable}")
            resolved[key] = os.environ[variable]
        else:
            resolved[key] = value
    return resolved


def _timeout_delta(timeout: int):
    from datetime import timedelta

    return timedelta(seconds=timeout)


def _render_tool_result(result: Any) -> str:
    payload: dict[str, Any] = {
        "is_error": bool(getattr(result, "isError", False)),
        "content": [],
    }
    structured = getattr(result, "structuredContent", None)
    if structured is not None:
        payload["structured_content"] = structured
    for block in getattr(result, "content", []):
        text = getattr(block, "text", None)
        if text is not None:
            payload["content"].append(text)
        elif hasattr(block, "model_dump"):
            payload["content"].append(block.model_dump(mode="json"))
        else:
            payload["content"].append(str(block))
    return json.dumps(payload, ensure_ascii=False, indent=2)
