"""Execution backend factory."""

from __future__ import annotations

from myagent.config import Settings, get_settings
from myagent.execution.base import ExecutionBackend
from myagent.execution.docker import DockerExecutionBackend
from myagent.execution.local import LocalExecutionBackend


def create_execution_backend(
    name: str | None = None,
    *,
    settings: Settings | None = None,
) -> ExecutionBackend:
    config = settings or get_settings()
    selected = (name or config.execution_backend).strip().lower()
    if selected in {"local", "host"}:
        return LocalExecutionBackend()
    if selected in {"docker", "container"}:
        return DockerExecutionBackend(
            image=config.docker_image,
            memory=config.docker_memory,
            cpus=config.docker_cpus,
            pids_limit=config.docker_pids_limit,
        )
    raise ValueError(
        f"未知执行后端: {selected}。当前支持 local、docker。"
    )
