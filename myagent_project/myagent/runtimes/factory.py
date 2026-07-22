"""Runtime selection without importing optional integrations eagerly."""

from __future__ import annotations

from pathlib import Path

from myagent.providers.base import BaseProvider
from myagent.runtimes.base import AgentRuntime
from myagent.runtimes.deepagents_runtime import DeepAgentsRuntime
from myagent.runtimes.self_runtime import SelfRuntime


def create_runtime(
    name: str,
    project_root: str | Path,
    *,
    provider: BaseProvider | None = None,
) -> AgentRuntime:
    normalized = name.strip().lower().replace("_", "-")
    if normalized in {"self", "native", "local"}:
        if provider is None:
            from myagent.providers.deepseek import DeepSeekProvider

            provider = DeepSeekProvider()
        return SelfRuntime(provider, project_root)
    if normalized in {"deep", "deep-agent", "deep-agents", "deepagents"}:
        return DeepAgentsRuntime(project_root)
    raise ValueError(
        f"未知运行时: {name}。可选值: self, deepagents"
    )
