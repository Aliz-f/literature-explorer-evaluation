"""Verify supplementary Phase 1.7 and 2.2 provenance without changing the Phase 3 freeze."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.historical_paths import archive_identity, archive_path

ROOT = Path(__file__).resolve().parents[1]


def verify(root: Path = ROOT) -> dict[str, object]:
    provenance = json.loads((root / "docs/historical-provenance.json").read_text())
    verified = {}
    for expected in provenance["snapshots"]:
        directory = archive_path(root / expected["directory"])
        manifest = directory / "manifest.json"
        if hashlib.sha256(manifest.read_bytes()).hexdigest() != expected["manifest_sha256"]:
            raise ValueError(f"Historical manifest mismatch: {directory.name}")
        artifacts = verify_snapshot(directory)
        part_count = sum(
            len(item["parts"])
            for item in json.loads(manifest.read_text(encoding="utf-8"))["artifacts"]
        )
        if len(artifacts) != expected["artifact_count"] or part_count != expected["part_count"]:
            raise ValueError(f"Historical snapshot scope mismatch: {directory.name}")
        verified[archive_identity(directory.name)] = {
            "artifacts": len(artifacts),
            "parts": part_count,
        }
    return {"status": "verified", "snapshots": verified}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, sort_keys=True))
