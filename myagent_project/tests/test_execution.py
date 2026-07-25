import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from myagent.execution import (
    DockerExecutionBackend,
    ExecutionBackendUnavailable,
    ExecutionResult,
    LocalExecutionBackend,
    create_execution_backend,
)


def test_local_backend_runs_in_project_root(tmp_path):
    backend = LocalExecutionBackend()
    command = f'"{sys.executable}" -c "from pathlib import Path; print(Path.cwd().name)"'

    result = backend.run(command, project_root=tmp_path, timeout=10)

    assert result.exit_code == 0
    assert result.backend == "local"
    assert result.stdout.strip() == tmp_path.name


def test_execution_backend_factory_uses_settings():
    settings = SimpleNamespace(
        execution_backend="docker",
        docker_image="python:3.11-slim",
        docker_memory="256m",
        docker_cpus="0.5",
        docker_pids_limit=64,
    )

    backend = create_execution_backend(settings=settings)

    assert isinstance(backend, DockerExecutionBackend)
    assert backend.memory == "256m"
    assert backend.pids_limit == 64


def test_docker_backend_defaults_to_project_execution_image():
    backend = DockerExecutionBackend()

    assert backend.image == "codeaegis-execution:0.9.1"


def test_docker_backend_fails_closed_when_cli_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr("myagent.execution.docker.shutil.which", lambda _name: None)
    backend = DockerExecutionBackend()

    with pytest.raises(ExecutionBackendUnavailable, match="Docker CLI"):
        backend.run("python -V", project_root=tmp_path, timeout=5)


def test_docker_backend_applies_security_flags(tmp_path, monkeypatch):
    (tmp_path / "test_sample.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        return subprocess.CompletedProcess(args, 0, "ok\n", "")

    monkeypatch.setattr(
        "myagent.execution.docker.shutil.which",
        lambda _name: "/usr/bin/docker",
    )
    monkeypatch.setattr("myagent.execution.docker.subprocess.run", fake_run)
    backend = DockerExecutionBackend(memory="256m", cpus="0.5", pids_limit=64)

    result = backend.run("python -m pytest -q", project_root=tmp_path, timeout=10)

    args = captured["args"]
    assert result.exit_code == 0
    assert "--network" in args and args[args.index("--network") + 1] == "none"
    assert "--read-only" in args
    assert "--cap-drop" in args and args[args.index("--cap-drop") + 1] == "ALL"
    assert "no-new-privileges" in args
    assert args[args.index("--memory") + 1] == "256m"
    assert args[args.index("--cpus") + 1] == "0.5"
    assert args[args.index("--pids-limit") + 1] == "64"
    assert args[-3:] == ["/bin/sh", "-lc", "python -m pytest -q"]


def test_execute_command_uses_normalized_backend_result(tmp_path, monkeypatch):
    from myagent.tools import exec_tools

    class FakeBackend:
        def run(self, command, *, project_root: Path, timeout: int):
            return ExecutionResult(
                command=command,
                backend="fake",
                exit_code=0,
                stdout="done",
                duration_seconds=0.25,
            )

    settings = SimpleNamespace(
        project_root=str(tmp_path),
        execution_timeout=12,
        execution_backend="fake",
    )
    monkeypatch.setattr(exec_tools, "get_settings", lambda: settings)
    monkeypatch.setattr(exec_tools, "create_execution_backend", lambda **_kwargs: FakeBackend())

    output = exec_tools.execute_command("check")

    assert "执行后端: fake" in output
    assert "退出码: 0" in output
    assert "done" in output
