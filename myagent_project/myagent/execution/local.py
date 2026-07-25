"""Trusted local subprocess execution backend."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from myagent.execution.base import ExecutionResult


class LocalExecutionBackend:
    """Run commands on the host. This backend is for trusted projects only."""

    name = "local"

    def run(
        self,
        command: str,
        *,
        project_root: Path,
        timeout: int,
    ) -> ExecutionResult:
        started = time.monotonic()
        try:
            completed = subprocess.run(
                command,
                shell=True,
                cwd=str(project_root),
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            return ExecutionResult(
                command=command,
                backend=self.name,
                exit_code=124,
                stdout=_decode_timeout_stream(exc.stdout),
                stderr=_decode_timeout_stream(exc.stderr),
                duration_seconds=time.monotonic() - started,
                timed_out=True,
            )
        except FileNotFoundError as exc:
            return ExecutionResult(
                command=command,
                backend=self.name,
                exit_code=127,
                stderr=str(exc),
                duration_seconds=time.monotonic() - started,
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


def _decode_timeout_stream(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value
