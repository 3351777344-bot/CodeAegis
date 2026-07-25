"""Reference Cloud Execution API worker backed by disposable Docker containers.

This standard-library HTTP server is intentionally small and suitable for a
private worker behind an HTTPS reverse proxy.  Public/multi-tenant deployments
should place the same job contract behind a production API gateway and durable
queue.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import tarfile
import tempfile
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlparse

from myagent.execution import DockerExecutionBackend


@dataclass(slots=True)
class WorkerLimits:
    max_archive_bytes: int = 25 * 1024 * 1024
    max_source_bytes: int = 100 * 1024 * 1024
    max_timeout: int = 120
    max_workers: int = 2


class JobManager:
    def __init__(
        self,
        *,
        backend: DockerExecutionBackend,
        limits: WorkerLimits,
    ) -> None:
        self.backend = backend
        self.limits = limits
        self._executor = ThreadPoolExecutor(
            max_workers=limits.max_workers,
            thread_name_prefix="codeaegis-worker",
        )
        self._jobs: dict[str, dict[str, Any]] = {}
        self._futures: dict[str, Future] = {}
        self._lock = threading.Lock()

    def submit(self, payload: dict[str, Any]) -> dict[str, Any]:
        command, timeout, archive = validate_job_payload(payload, self.limits)
        job_id = f"job_{uuid.uuid4().hex}"
        with self._lock:
            self._jobs[job_id] = {
                "job_id": job_id,
                "status": "queued",
                "exit_code": None,
                "stdout": "",
                "stderr": "",
                "duration_seconds": 0.0,
                "timed_out": False,
            }
            self._futures[job_id] = self._executor.submit(
                self._run_job,
                job_id,
                command,
                timeout,
                archive,
            )
        return self.get(job_id)

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            return dict(job)

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            future = self._futures.get(job_id)
            if future is not None and future.cancel():
                job["status"] = "cancelled"
                job["stderr"] = "任务在进入执行队列前被取消"
            elif job["status"] not in {"completed", "failed", "cancelled"}:
                job["cancel_requested"] = True
            return dict(job)

    def _run_job(
        self,
        job_id: str,
        command: str,
        timeout: int,
        archive: bytes,
    ) -> None:
        with self._lock:
            if self._jobs[job_id]["status"] == "cancelled":
                return
            self._jobs[job_id]["status"] = "running"

        try:
            with tempfile.TemporaryDirectory(prefix="codeaegis-worker-") as temp:
                workspace = Path(temp) / "workspace"
                workspace.mkdir()
                extract_workspace_archive(
                    archive,
                    workspace,
                    max_source_bytes=self.limits.max_source_bytes,
                )
                result = self.backend.run(
                    command,
                    project_root=workspace,
                    timeout=timeout,
                )
            update = {
                "status": "completed" if result.exit_code == 0 else "failed",
                "exit_code": result.exit_code,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "duration_seconds": result.duration_seconds,
                "timed_out": result.timed_out,
            }
        except Exception as exc:
            update = {
                "status": "failed",
                "exit_code": -1,
                "stderr": str(exc),
            }

        with self._lock:
            self._jobs[job_id].update(update)
            if self._jobs[job_id].pop("cancel_requested", False):
                self._jobs[job_id]["status"] = "cancelled"


def validate_job_payload(
    payload: dict[str, Any],
    limits: WorkerLimits,
) -> tuple[str, int, bytes]:
    if payload.get("api_version") != "v1":
        raise ValueError("api_version 必须是 v1")
    command = payload.get("command")
    if not isinstance(command, str) or not command.strip():
        raise ValueError("command 必须是非空字符串")
    timeout = int(payload.get("timeout_seconds", 0))
    if timeout < 1 or timeout > limits.max_timeout:
        raise ValueError(f"timeout_seconds 必须在 1..{limits.max_timeout} 范围内")

    workspace = payload.get("workspace")
    if not isinstance(workspace, dict) or workspace.get("format") != "tar.gz":
        raise ValueError("workspace.format 必须是 tar.gz")
    try:
        archive = base64.b64decode(
            str(workspace.get("content_base64", "")),
            validate=True,
        )
    except Exception as exc:
        raise ValueError("workspace.content_base64 无效") from exc
    if len(archive) > limits.max_archive_bytes:
        raise ValueError("压缩工作区超过 Worker 上限")
    expected_hash = str(workspace.get("sha256", ""))
    actual_hash = hashlib.sha256(archive).hexdigest()
    if not hmac.compare_digest(expected_hash, actual_hash):
        raise ValueError("工作区 SHA-256 校验失败")
    return command, timeout, archive


def extract_workspace_archive(
    archive: bytes,
    destination: Path,
    *,
    max_source_bytes: int,
) -> None:
    """Extract regular files only, rejecting traversal, links and tar bombs."""
    import io

    total = 0
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for member in tar.getmembers():
            relative = PurePosixPath(member.name)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"归档路径越界: {member.name}")
            if member.isdir():
                (destination / Path(*relative.parts)).mkdir(
                    parents=True,
                    exist_ok=True,
                )
                continue
            if not member.isfile():
                raise ValueError(f"归档包含不允许的文件类型: {member.name}")
            total += member.size
            if total > max_source_bytes:
                raise ValueError("解压后工作区超过 Worker 上限")
            target = destination / Path(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            source = tar.extractfile(member)
            if source is None:
                raise ValueError(f"无法读取归档成员: {member.name}")
            with source, target.open("wb") as output:
                while chunk := source.read(1024 * 1024):
                    output.write(chunk)


class CloudWorkerHandler(BaseHTTPRequestHandler):
    server_version = "CodeAegisCloudWorker/1"
    manager: JobManager
    token: str

    def do_POST(self) -> None:
        if not self._authorize():
            return
        if self.path != "/jobs":
            self._send_json(404, {"error": "not_found"})
            return
        try:
            payload = self._read_json()
            result = self.manager.submit(payload)
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        self._send_json(202, result)

    def do_GET(self) -> None:
        if not self._authorize():
            return
        job_id = _job_id_from_path(self.path)
        if job_id is None:
            self._send_json(404, {"error": "not_found"})
            return
        try:
            result = self.manager.get(job_id)
        except KeyError:
            self._send_json(404, {"error": "job_not_found"})
            return
        self._send_json(200, result)

    def do_DELETE(self) -> None:
        if not self._authorize():
            return
        job_id = _job_id_from_path(self.path)
        if job_id is None:
            self._send_json(404, {"error": "not_found"})
            return
        try:
            result = self.manager.cancel(job_id)
        except KeyError:
            self._send_json(404, {"error": "job_not_found"})
            return
        self._send_json(200, result)

    def log_message(self, format: str, *args: Any) -> None:
        print(f"[cloud-worker] {self.address_string()} {format % args}")

    def _authorize(self) -> bool:
        supplied = self.headers.get("Authorization", "")
        expected = f"Bearer {self.token}"
        if not self.token or not hmac.compare_digest(supplied, expected):
            self._send_json(401, {"error": "unauthorized"})
            return False
        return True

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        max_body = self.manager.limits.max_archive_bytes * 2
        if length < 1 or length > max_body:
            raise ValueError("请求体大小无效")
        payload = json.loads(self.rfile.read(length))
        if not isinstance(payload, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return payload

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)


def main() -> None:
    token = os.getenv("CODEAEGIS_WORKER_TOKEN", "")
    if not token:
        raise SystemExit("必须设置 CODEAEGIS_WORKER_TOKEN")
    host = os.getenv("CODEAEGIS_WORKER_HOST", "127.0.0.1")
    port = int(os.getenv("CODEAEGIS_WORKER_PORT", "8765"))
    limits = WorkerLimits(
        max_archive_bytes=int(os.getenv("CODEAEGIS_WORKER_MAX_ARCHIVE_MB", "25"))
        * 1024
        * 1024,
        max_source_bytes=int(os.getenv("CODEAEGIS_WORKER_MAX_SOURCE_MB", "100"))
        * 1024
        * 1024,
        max_timeout=int(os.getenv("CODEAEGIS_WORKER_MAX_TIMEOUT", "120")),
        max_workers=int(os.getenv("CODEAEGIS_WORKER_CONCURRENCY", "2")),
    )
    backend = DockerExecutionBackend(
        image=os.getenv("DOCKER_IMAGE", "python:3.11-slim"),
        memory=os.getenv("DOCKER_MEMORY", "512m"),
        cpus=os.getenv("DOCKER_CPUS", "1.0"),
        pids_limit=int(os.getenv("DOCKER_PIDS_LIMIT", "128")),
    )
    CloudWorkerHandler.manager = JobManager(backend=backend, limits=limits)
    CloudWorkerHandler.token = token
    server = ThreadingHTTPServer((host, port), CloudWorkerHandler)
    print(f"CodeAegis Cloud Worker listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def _job_id_from_path(path: str) -> str | None:
    parsed = urlparse(path)
    parts = parsed.path.strip("/").split("/")
    if len(parts) == 2 and parts[0] == "jobs" and parts[1].startswith("job_"):
        return parts[1]
    return None


if __name__ == "__main__":
    main()
