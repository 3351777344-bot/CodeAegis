"""Execution backend contracts shared by local, Docker and cloud runners."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class ExecutionBackendUnavailable(RuntimeError):
    """Raised when a configured execution backend cannot be used."""


@dataclass(slots=True)
class ExecutionResult:
    """Normalized command result independent of the execution environment."""

    command: str
    backend: str
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration_seconds: float = 0.0
    timed_out: bool = False


class ExecutionBackend(Protocol):
    """A backend capable of running one command inside a project workspace."""

    name: str

    def run(
        self,
        command: str,
        *,
        project_root: Path,
        timeout: int,
    ) -> ExecutionResult:
        """Execute ``command`` and return a normalized result."""
