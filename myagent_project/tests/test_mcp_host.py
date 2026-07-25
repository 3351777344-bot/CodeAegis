import json
from types import SimpleNamespace

import pytest

from harness.classifier import SecurityLevel, get_tool_security_level
from myagent.mcp_host.models import MCPServerConfig
from myagent.mcp_host.registry import load_external_mcp_tools
from myagent.tools import tools


def test_mcp_server_config_requires_explicit_tool_allowlist():
    with pytest.raises(ValueError, match="tools 白名单"):
        MCPServerConfig.from_dict(
            "unsafe",
            {"transport": "stdio", "command": "server", "tools": {}},
        )


def test_mcp_server_config_rejects_unknown_risk():
    with pytest.raises(ValueError, match="风险等级无效"):
        MCPServerConfig.from_dict(
            "unsafe",
            {
                "transport": "stdio",
                "command": "server",
                "tools": {"do_work": "automatic"},
            },
        )


def test_external_mcp_tools_are_namespaced_and_governed(tmp_path, monkeypatch):
    config_dir = tmp_path / ".codeaegis"
    config_dir.mkdir()
    (config_dir / "mcp.json").write_text(
        json.dumps(
            {
                "servers": {
                    "demo": {
                        "transport": "stdio",
                        "command": "demo-server",
                        "tools": {
                            "read_data": "safe",
                            "write_data": "dangerous",
                            "delete_all": "forbidden",
                        },
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    discovered = [
        SimpleNamespace(
            name="read_data",
            description="read",
            inputSchema={"type": "object", "properties": {}},
        ),
        SimpleNamespace(
            name="write_data",
            description="write",
            inputSchema={
                "type": "object",
                "properties": {"value": {"type": "string"}},
            },
        ),
        SimpleNamespace(
            name="delete_all",
            description="delete",
            inputSchema={"type": "object", "properties": {}},
        ),
    ]
    monkeypatch.setattr(
        "myagent.mcp_host.registry.discover_tools",
        lambda _server, timeout: discovered,
    )

    registered, warnings = load_external_mcp_tools(tmp_path, enabled=True)

    assert warnings == []
    assert registered == ["mcp_demo_read_data", "mcp_demo_write_data"]
    assert "mcp_demo_delete_all" not in tools
    assert get_tool_security_level("mcp_demo_read_data") is SecurityLevel.SAFE
    assert get_tool_security_level("mcp_demo_write_data") is SecurityLevel.DANGEROUS
    assert tools["mcp_demo_read_data"]["source"]["kind"] == "mcp"

    load_external_mcp_tools(tmp_path, enabled=False)
    assert "mcp_demo_read_data" not in tools


def test_mcp_config_path_cannot_escape_project(tmp_path):
    registered, warnings = load_external_mcp_tools(
        tmp_path,
        enabled=True,
        config_file="../mcp.json",
    )

    assert registered == []
    assert "越界" in warnings[0]
