import base64
import io
import json
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from myagent.execution.cloud import CloudExecutionBackend
from myagent.execution.workspace import build_workspace_archive


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.payload


def test_workspace_archive_excludes_secrets_and_symlinks(tmp_path):
    (tmp_path / "main.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / ".env").write_text("TOKEN=secret\n", encoding="utf-8")
    (tmp_path / "private.pem").write_text("secret\n", encoding="utf-8")
    archive = build_workspace_archive(tmp_path, max_bytes=1024 * 1024)

    with tarfile.open(fileobj=io.BytesIO(archive.content), mode="r:gz") as tar:
        names = tar.getnames()

    assert names == ["main.py"]
    assert archive.file_count == 1
    assert len(archive.sha256) == 64


def test_cloud_backend_requires_https_and_token():
    with pytest.raises(ValueError, match="HTTPS"):
        CloudExecutionBackend(endpoint="http://runner.example.com", token="token")
    with pytest.raises(ValueError, match="TOKEN"):
        CloudExecutionBackend(endpoint="https://runner.example.com", token="")


def test_cloud_backend_submits_filtered_workspace(tmp_path, monkeypatch):
    (tmp_path / "test_app.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
    requests = []

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        return FakeResponse(
            {
                "job_id": "job_1",
                "status": "completed",
                "exit_code": 0,
                "stdout": "1 passed",
                "stderr": "",
                "duration_seconds": 0.4,
            }
        )

    monkeypatch.setattr("myagent.execution.cloud.urllib.request.urlopen", fake_urlopen)
    backend = CloudExecutionBackend(
        endpoint="https://runner.example.com",
        token="secret-token",
    )

    result = backend.run(
        "python -m pytest -q",
        project_root=tmp_path,
        timeout=10,
    )

    request, timeout = requests[0]
    payload = json.loads(request.data)
    uploaded = base64.b64decode(payload["workspace"]["content_base64"])
    assert result.exit_code == 0
    assert result.backend == "cloud"
    assert request.full_url == "https://runner.example.com/jobs"
    assert request.headers["Authorization"] == "Bearer secret-token"
    assert payload["api_version"] == "v1"
    assert uploaded.startswith(b"\x1f\x8b")
    assert timeout > 0
