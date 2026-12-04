"""Verify or safely restore artifacts from approved tracked review snapshots."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from literature_eval.artifact_integrity import restore_artifact, safe_destination, verify_snapshot
from literature_eval.historical_paths import ARCHIVE_NAMES, archive_identity

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SNAPSHOTS = tuple(
    ARCHIVE_NAMES[identity]
    for identity in (
        "phase1.8",
        "phase2.3",
        "phase3.2",
        "phase3.5.1",
        "phase3.6.1",
        "phase3.7.3.1",
        "phase3.7.3.3",
        "phase3.7.3.4",
    )
)


def restore(
    review: Path,
    destination: Path,
    snapshots: list[str],
    *,
    verify_only: bool,
) -> dict[str, object]:
    destination = safe_destination(destination)
    snapshot_counts: dict[str, int] = {}
    statuses = {}
    for snapshot_name in snapshots:
        identity = archive_identity(snapshot_name)
        if Path(snapshot_name).name != snapshot_name or not identity.startswith("phase"):
            raise ValueError(f"Unsafe snapshot identity: {snapshot_name}")
        artifacts = verify_snapshot(review / snapshot_name)
        snapshot_counts[snapshot_name] = len(artifacts)
        for name, artifact in artifacts.items():
            snapshot_destination = destination / ARCHIVE_NAMES.get(identity, identity)
            statuses[f"{snapshot_name}/{name}"] = restore_artifact(
                artifact, snapshot_destination, verify_only=verify_only
            )
    return {
        "status": "verified" if verify_only else "restored",
        "destination": str(destination),
        "snapshots": snapshot_counts,
        "artifact_count": len(statuses),
        "artifact_statuses": statuses,
        "review_copy_notice": (
            "Phase 2 response artifacts are sanitized review copies, not the original private "
            "raw-response files. They are restored only to the selected destination."
        ),
        "unavailable": [
            "original source PDFs",
            "private credentials",
            "untracked generation caches",
            "original unsanitized Phase 2 raw responses",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, default=ROOT / "review")
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument(
        "--snapshot", action="append", dest="snapshots", help="Archive directory name"
    )
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = restore(
        args.review,
        args.destination,
        args.snapshots or list(DEFAULT_SNAPSHOTS),
        verify_only=args.verify_only,
    )
    encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(encoded, encoding="utf-8")
    print(encoded, end="")


if __name__ == "__main__":
    main()
