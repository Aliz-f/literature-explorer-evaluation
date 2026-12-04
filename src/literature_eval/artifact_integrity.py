"""Strict verification and safe restoration of tracked review snapshots."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from literature_eval.historical_paths import archive_identity, archive_path


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class VerifiedArtifact:
    name: str
    data: bytes
    sha256: str
    source: str
    snapshot: str
    sanitized_review_copy: bool


def _object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def verify_snapshot(directory: Path) -> dict[str, VerifiedArtifact]:
    """Verify every declared part and reconstructed artifact, rejecting unsafe manifests."""
    directory = archive_path(directory)
    if directory.is_symlink():
        raise ValueError(f"Unsafe review snapshot directory: {directory.name}")
    directory = directory.resolve()
    manifest_path = directory / "manifest.json"
    if directory.is_symlink() or manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError(f"Unsafe or missing review manifest: {directory.name}")
    manifest = _object(manifest_path)
    entries = manifest.get("artifacts")
    if not isinstance(entries, list):
        raise ValueError(f"Invalid artifacts list: {directory.name}")
    output: dict[str, VerifiedArtifact] = {}
    seen_parts: set[str] = set()
    identity = archive_identity(directory.name)
    sanitized = identity.startswith("phase2.")
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError(f"Invalid artifact entry: {directory.name}")
        name = entry.get("artifact")
        if not isinstance(name, str) or Path(name).name != name or name.startswith("."):
            raise ValueError(f"Unsafe artifact name in {directory.name}")
        if name in output:
            raise ValueError(f"Duplicate artifact identity: {directory.name}/{name}")
        parts = entry.get("parts")
        if not isinstance(parts, list) or not parts:
            raise ValueError(f"Missing artifact parts: {directory.name}/{name}")
        chunks = []
        for part in parts:
            if not isinstance(part, dict):
                raise ValueError(f"Invalid part entry: {directory.name}/{name}")
            filename = part.get("file")
            if not isinstance(filename, str) or Path(filename).name != filename:
                raise ValueError(f"Unsafe manifest part path: {directory.name}/{name}")
            if filename in seen_parts:
                raise ValueError(f"Duplicate manifest part: {directory.name}/{filename}")
            seen_parts.add(filename)
            path = directory / filename
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Missing or unsafe part: {directory.name}/{filename}")
            data = path.read_bytes()
            if len(data) != part.get("bytes") or sha256_bytes(data) != part.get("sha256"):
                raise ValueError(f"Part integrity mismatch: {directory.name}/{filename}")
            chunks.append(data)
        data = b"".join(chunks)
        if len(data) != entry.get("bytes") or sha256_bytes(data) != entry.get("sha256"):
            raise ValueError(f"Artifact integrity mismatch: {directory.name}/{name}")
        output[name] = VerifiedArtifact(
            name=name,
            data=data,
            sha256=sha256_bytes(data),
            source=str(entry.get("source", "")),
            snapshot=identity,
            sanitized_review_copy=sanitized,
        )
    return output


def safe_destination(root: Path) -> Path:
    """Require a direct, non-symlinked destination that is not the project root."""
    root = root.absolute()
    if root == Path.cwd().resolve() or root == Path(root.anchor):
        raise ValueError("Destination must be a dedicated subdirectory")
    current = root
    while not current.exists():
        if current == current.parent:
            break
        current = current.parent
    if current.is_symlink():
        raise ValueError("Destination ancestry must not contain a symlink")
    if root.exists() and (root.is_symlink() or not root.is_dir()):
        raise ValueError("Destination must be a non-symlinked directory")
    return root


def restore_artifact(
    artifact: VerifiedArtifact,
    destination: Path,
    *,
    verify_only: bool = False,
) -> str:
    """Restore atomically; identical files are idempotent and conflicts are refused."""
    destination = safe_destination(destination)
    target = destination / artifact.name
    if target.parent != destination or target.is_symlink():
        raise ValueError(f"Unsafe restoration target: {artifact.name}")
    if target.exists():
        if not target.is_file() or sha256_bytes(target.read_bytes()) != artifact.sha256:
            raise FileExistsError(f"Conflicting destination file: {target}")
        return "identical"
    if verify_only:
        return "verified"
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=destination, prefix=f".{artifact.name}.", delete=False
    ) as out:
        temporary = Path(out.name)
        out.write(artifact.data)
        out.flush()
        os.fsync(out.fileno())
    temporary.chmod(0o600)
    try:
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return "restored"
