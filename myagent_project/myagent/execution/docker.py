"""Ephemeral Docker execution backend for untrusted project code."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from myagent.execution.base import ExecutionBackendUnavailable, ExecutionResult


COPY_IGNORE = shutil.ignore_patterns(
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
    "*.egg-info",
    ".codeaegis",
)


class DockerExecutionBackend:
    """Run a command in a hardened, disposable Linux container."""

    name = "docker"

    def __init__(
        self,
        *,
        image: str = "codeaegis-execution:0.9.1",
        memory: str = "512m",
        cpus: str = "1.0",
        pids_limit: int = 128,
    ) -> None:
        if not image.strip() or image.startswith("-"):
            raise ValueError(f"非法 Docker 镜像名称: {image!r}")
        self.image = image
        self.memory = memory
        self.cpus = cpus
        self.pids_limit = pids_limit

    def run(
        self,
        command: str,
        *,
        project_root: Path,
        timeout: int,
    ) -> ExecutionResult:
        docker = shutil.which("docker")
        if docker is None:
            raise ExecutionBackendUnavailable(
                "Docker CLI 未安装或不在 PATH 中；请安装 Docker Desktop/Engine，"
                "或将 EXECUTION_BACKEND 设置为 local（仅限可信项目）。"
            )

        root = project_root.resolve()
        if not root.is_dir():
            raise ValueError(f"项目根目录不存在: {root}")

        started = time.monotonic()
        container_name = f"codeaegis-{uuid.uuid4().hex[:12]}"
        with tempfile.TemporaryDirectory(prefix="codeaegis-run-") as temp_dir:
            workspace = Path(temp_dir) / "workspace"
            shutil.copytree(root, workspace, ignore=COPY_IGNORE)
            _make_workspace_accessible(workspace)
            docker_command = self._build_command(
                docker=docker,
                container_name=container_name,
                workspace=workspace,
                command=command,
            )

            try:
                completed = subprocess.run(
                    docker_command,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
            except subprocess.TimeoutExpired as exc:
                _remove_container(docker, container_name)
                return ExecutionResult(
                    command=command,
                    backend=self.name,
                    exit_code=124,
                    stdout=_decode_timeout_stream(exc.stdout),
                    stderr=_decode_timeout_stream(exc.stderr),
                    duration_seconds=time.monotonic() - started,
                    timed_out=True,
                )
            except Exception as exc:
                return ExecutionResult(
                    command=command,
                    backend=self.name,
                    exit_code=-1,
                    stderr=str(exc),
                    duration_seconds=time.monotonic() - started,
                )

        return ExecutionResult(
            command=command,
            backend=self.name,
            exit_code=completed.returncode,
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
            duration_seconds=time.monotonic() - started,
        )

    def _build_command(
        self,
        *,
        docker: str,
        container_name: str,
        workspace: Path,
        command: str,
    ) -> list[str]:
        mount = f"type=bind,source={workspace.resolve()},target=/workspace"
        return [
            docker,
            "run",
            "--rm",
            "--name",
            container_name,
            "--init",
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--pids-limit",
            str(self.pids_limit),
            "--memory",
            self.memory,
            "--cpus",
            self.cpus,
            "--user",
            "65532:65532",
            "--env",
            "HOME=/tmp",
            "--workdir",
            "/workspace",
            "--mount",
            mount,
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            self.image,
            "/bin/sh",
            "-lc",
            command,
        ]


def _make_workspace_accessible(workspace: Path) -> None:
    """Allow the fixed non-root container user to work in the temporary copy."""
    if os.name == "nt":
        return
    for directory, dirnames, filenames in os.walk(workspace):
        Path(directory).chmod(0o777)
        for dirname in dirnames:
            (Path(directory) / dirname).chmod(0o777)
        for filename in filenames:
            path = Path(directory) / filename
            try:
                executable_bits = path.stat().st_mode & 0o111
                path.chmod(0o666 | executable_bits)
            except OSError:
                continue


def _remove_container(docker: str, container_name: str) -> None:
    """Best-effort cleanup of the exact disposable container created above."""
    try:
        subprocess.run(
            [docker, "rm", "-f", container_name],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except Exception:
        pass


def _decode_timeout_stream(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value
