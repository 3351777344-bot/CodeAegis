import io
import tarfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from myagent.cloud_worker import (
    CloudWorkerHandler,
    JobManager,
    WorkerLimits,
    extract_workspace_archive,
    validate_job_payload,
)
from myagent.execution.base import ExecutionResult
from myagent.execution.cloud import CloudExecutionBackend
from myagent.execution.workspace import build_workspace_archive


def test_worker_validates_and_extracts_workspace(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "app.py").write_text("print('ok')\n", encoding="utf-8")
    archive = build_workspace_archive(source, max_bytes=1024 * 1024)
    payload = {
        "api_version": "v1",
        "command": "python app.py",
        "timeout_seconds": 10,
        "workspace": {
            "format": "tar.gz",
            "content_base64": __import__("base64").b64encode(archive.content).decode(),
            "sha256": archive.sha256,
        },
    }

    command, timeout, content = validate_job_payload(payload, WorkerLimits())
    destination = tmp_path / "destination"
    destination.mkdir()
    extract_workspace_archive(
        content,
        destination,
        max_source_bytes=1024 * 1024,
    )

    assert command == "python app.py"
    assert timeout == 10
    assert (destination / "app.py").read_text(encoding="utf-8") == "print('ok')\n"


def test_worker_rejects_archive_path_traversal(tmp_path):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        content = b"escape"
        info = tarfile.TarInfo("../escape.txt")
        info.size = len(content)
        archive.addfile(info, io.BytesIO(content))

    destination = tmp_path / "destination"
    destination.mkdir()
    with pytest.raises(ValueError, match="越界"):
        extract_workspace_archive(
            buffer.getvalue(),
            destination,
            max_source_bytes=1024,
        )


def test_cloud_client_and_reference_worker_end_to_end(tmp_path):
    class FakeDockerBackend:
        def run(self, command, *, project_root: Path, timeout: int):
            assert (project_root / "app.py").is_file()
            return ExecutionResult(
                command=command,
                backend="docker",
                exit_code=0,
                stdout="remote ok",
                duration_seconds=0.1,
            )

    CloudWorkerHandler.manager = JobManager(
        backend=FakeDockerBackend(),
        limits=WorkerLimits(max_workers=1),
    )
    CloudWorkerHandler.token = "test-token"
    server = ThreadingHTTPServer(("127.0.0.1", 0), CloudWorkerHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    (tmp_path / "app.py").write_text("print('ok')\n", encoding="utf-8")

    try:
        backend = CloudExecutionBackend(
            endpoint=f"http://127.0.0.1:{server.server_port}",
            token="test-token",
            poll_interval=0.1,
        )
        result = backend.run("python app.py", project_root=tmp_path, timeout=5)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert result.exit_code == 0
    assert result.stdout == "remote ok"
