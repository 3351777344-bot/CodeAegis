"""Pluggable command execution backends."""

from myagent.execution.base import (
    ExecutionBackend,
    ExecutionBackendUnavailable,
    ExecutionResult,
)
from myagent.execution.cloud import CloudExecutionBackend
from myagent.execution.docker import DockerExecutionBackend
from myagent.execution.factory import create_execution_backend
from myagent.execution.local import LocalExecutionBackend

__all__ = [
    "DockerExecutionBackend",
    "CloudExecutionBackend",
    "ExecutionBackend",
    "ExecutionBackendUnavailable",
    "ExecutionResult",
    "LocalExecutionBackend",
    "create_execution_backend",
]
