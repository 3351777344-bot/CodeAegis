"""Cloud Job API execution backend."""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from myagent.execution.base import ExecutionBackendUnavailable, ExecutionResult
from myagent.execution.workspace import build_workspace_archive


TERMINAL_STATES = {"completed", "failed", "cancelled"}


class CloudExecutionBackend:
    """Submit a filtered project snapshot to a remote Docker worker."""

    name = "cloud"

    def __init__(
        self,
        *,
        endpoint: str,
        token: str,
        max_upload_bytes: int = 20 * 1024 * 1024,
        poll_interval: float = 0.5,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.token = token
        self.max_upload_bytes = max_upload_bytes
        self.poll_interval = max(0.1, poll_interval)
        self._validate_endpoint()

    def run(
        self,
        command: str,
        *,
        project_root: Path,
        timeout: int,
    ) -> ExecutionResult:
        if not self.endpoint:
            raise ExecutionBackendUnavailable(
                "CLOUD_EXECUTION_URL 未配置，无法使用 cloud 执行后端。"
            )

        started = time.monotonic()
        archive = build_workspace_archive(
            project_root,
            max_bytes=self.max_upload_bytes,
        )
        payload = {
            "api_version": "v1",
            "command": command,
            "timeout_seconds": timeout,
            "workspace": {
                "format": "tar.gz",
                "content_base64": base64.b64encode(archive.content).decode("ascii"),
                "sha256": archive.sha256,
                "file_count": archive.file_count,
                "source_bytes": archive.source_bytes,
            },
        }
        deadline = time.monotonic() + timeout
        response = self._request_json(
            "POST",
            "/jobs",
            payload,
            timeout=_remaining(deadline),
        )
        job_id = str(response.get("job_id", ""))
        status = str(response.get("status", "")).lower()

        while status not in TERMINAL_STATES:
            if not job_id:
                raise RuntimeError("云执行服务未返回 job_id")
            remaining = _remaining(deadline)
            if remaining <= 0:
                self._cancel_job(job_id)
                return ExecutionResult(
                    command=command,
                    backend=self.name,
                    exit_code=124,
                    stderr=f"云执行任务超时: {job_id}",
                    duration_seconds=time.monotonic() - started,
                    timed_out=True,
                )
            time.sleep(min(self.poll_interval, remaining))
            response = self._request_json(
                "GET",
                f"/jobs/{job_id}",
                None,
                timeout=_remaining(deadline),
            )
            status = str(response.get("status", "")).lower()

        exit_code = int(
            response.get(
                "exit_code",
                0 if status == "completed" else 1,
            )
        )
        return ExecutionResult(
            command=command,
            backend=self.name,
            exit_code=exit_code,
            stdout=str(response.get("stdout", "")),
            stderr=str(response.get("stderr", "")),
            duration_seconds=float(
                response.get("duration_seconds", time.monotonic() - started)
            ),
            timed_out=bool(response.get("timed_out", False)),
        )

    def _request_json(
        self,
        method: str,
        path: str,
        payload: dict | None,
        *,
        timeout: float,
    ) -> dict:
        data = (
            json.dumps(payload, ensure_ascii=False).encode("utf-8")
            if payload is not None
            else None
        )
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "CodeAegis-CloudExecution/1",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(
            f"{self.endpoint}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=max(0.1, timeout)) as response:
                body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"云执行服务 HTTP {exc.code}: {detail[:500]}"
            ) from exc
        except urllib.error.URLError as exc:
            raise ExecutionBackendUnavailable(
                f"无法连接云执行服务: {exc.reason}"
            ) from exc
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError as exc:
            raise RuntimeError("云执行服务返回了无效 JSON") from exc
        if not isinstance(parsed, dict):
            raise RuntimeError("云执行服务响应必须是 JSON 对象")
        return parsed

    def _cancel_job(self, job_id: str) -> None:
        try:
            self._request_json("DELETE", f"/jobs/{job_id}", None, timeout=5)
        except Exception:
            pass

    def _validate_endpoint(self) -> None:
        if not self.endpoint:
            return
        parsed = urlparse(self.endpoint)
        if parsed.username or parsed.password:
            raise ValueError("云执行 URL 不允许包含用户名或密码")
        local_hosts = {"localhost", "127.0.0.1", "::1"}
        if parsed.scheme == "http" and parsed.hostname in local_hosts:
            return
        if parsed.scheme != "https":
            raise ValueError("远程云执行服务必须使用 HTTPS")
        if not parsed.hostname:
            raise ValueError("云执行 URL 缺少主机名")
        if not self.token:
            raise ValueError("远程云执行服务必须配置 CLOUD_EXECUTION_TOKEN")


def _remaining(deadline: float) -> float:
    return max(0.0, deadline - time.monotonic())
