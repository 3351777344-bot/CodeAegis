"""Create bounded, secret-filtered workspace archives for remote execution."""

from __future__ import annotations

import hashlib
import io
import os
import tarfile
from dataclasses import dataclass
from pathlib import Path


IGNORE_DIRS = {
    ".codeaegis",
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
}
SECRET_NAMES = {
    ".env",
    ".env.local",
    ".env.production",
    "id_ed25519",
    "id_rsa",
}
SECRET_SUFFIXES = {".key", ".p12", ".pfx", ".pem"}


@dataclass(frozen=True, slots=True)
class WorkspaceArchive:
    content: bytes
    sha256: str
    file_count: int
    source_bytes: int


def build_workspace_archive(
    project_root: Path,
    *,
    max_bytes: int,
) -> WorkspaceArchive:
    """Build a deterministic tar.gz without local secrets or symlinks."""
    root = project_root.resolve()
    if not root.is_dir():
        raise ValueError(f"项目根目录不存在: {root}")

    files: list[tuple[Path, str, int]] = []
    source_bytes = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in IGNORE_DIRS and not name.endswith(".egg-info")
        )
        directory = Path(dirpath)
        for filename in sorted(filenames):
            path = directory / filename
            if _is_secret(path) or path.is_symlink() or not path.is_file():
                continue
            resolved = path.resolve()
            try:
                relative = resolved.relative_to(root).as_posix()
            except ValueError:
                continue
            size = resolved.stat().st_size
            source_bytes += size
            if source_bytes > max_bytes:
                raise ValueError(
                    f"云执行工作区超过上传上限 {max_bytes // 1024 // 1024} MiB"
                )
            files.append((resolved, relative, size))

    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz", format=tarfile.PAX_FORMAT) as archive:
        for path, relative, _size in files:
            info = archive.gettarinfo(str(path), arcname=relative)
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            info.mtime = 0
            with path.open("rb") as stream:
                archive.addfile(info, stream)

    content = buffer.getvalue()
    return WorkspaceArchive(
        content=content,
        sha256=hashlib.sha256(content).hexdigest(),
        file_count=len(files),
        source_bytes=source_bytes,
    )


def _is_secret(path: Path) -> bool:
    name = path.name.lower()
    return (
        name in SECRET_NAMES
        or name.startswith(".env.")
        or path.suffix.lower() in SECRET_SUFFIXES
    )
