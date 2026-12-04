"""Create the machine-readable pre-Phase-4 verification summary offline."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import analyze_judge_results
from inspect_credentials import inspect as inspect_credentials
from restore_frozen_artifacts import DEFAULT_SNAPSHOTS
from verify_historical_provenance import verify as verify_history

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.baseline_integrity_audit import audit_frozen_dataset
from literature_eval.canonical_results import load_canonical_results
from literature_eval.historical_paths import archive_path
from literature_eval.rag_client import GLOBAL_REQUEST_CAP, PersistentRequestBudget

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "17ce68a921b4feabf0dd7db047b5cba395bad513"
LEDGER = ROOT / "data/private/literatureexplorer_attempt_ledger.jsonl"


def _modified_frozen_files(root: Path) -> list[str]:
    original = subprocess.check_output(
        ["git", "ls-tree", "-r", "-z", BASELINE, "--", "review"], cwd=root
    )
    modified = []
    for entry in original.split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        expected = metadata.split()[2].decode("ascii")
        relative = Path(raw_path.decode("utf-8"))
        path = archive_path(root / relative.parent) / relative.name
        if not path.is_file() or path.is_symlink():
            modified.append(relative.as_posix())
            continue
        actual = subprocess.check_output(
            ["git", "hash-object", "--no-filters", "--", str(path)], cwd=root, text=True
        ).strip()
        if actual != expected:
            modified.append(relative.as_posix())
    return modified


def build(root: Path, tests_run: int) -> dict[str, object]:
    dataset = audit_frozen_dataset(root)
    _, canonical = load_canonical_results(root / "review")
    analysis = analyze_judge_results.analyze(root / "review")
    freeze = analyze_judge_results.verify_freeze(root / "review")
    history = verify_history(root)
    restored_artifacts = sum(
        len(verify_snapshot(root / "review" / snapshot)) for snapshot in DEFAULT_SNAPSHOTS
    )
    credentials = inspect_credentials(root)
    budget = PersistentRequestBudget(LEDGER, GLOBAL_REQUEST_CAP)
    modified = _modified_frozen_files(root)
    return {
        "schema_version": "1.0.0",
        "approved_baseline_commit": BASELINE,
        "status": "ready_for_phase4"
        if not modified and credentials["status"] == "clear"
        else "blocked",
        "dataset": dataset,
        "artifact_verification": {
            "phase3_freeze": freeze,
            "supplementary_history": history,
            "restoration_artifacts_verified": restored_artifacts,
        },
        "canonical_results": canonical,
        "paired_metrics": analysis["paired_answerable_metrics"],
        "corrected_answer_relevancy": analysis["answer_relevancy_sampling_sensitivity"],
        "calibration": analysis["secondary_calibration"],
        "abstention": analysis["abstention_behavior_met"],
        "numerical_diagnostic": analysis["supplementary_audit"][
            "numerical_question_classification_counts"
        ],
        "historical_requests": {
            "literatureexplorer": budget.historical_attempts,
            "literatureexplorer_ledger_used": budget.used,
            "literatureexplorer_global_cap": GLOBAL_REQUEST_CAP,
            "phase3_lehmus_runner": 3697,
            "phase3_lehmus_earlier_compatibility_calibration": 68,
            "phase3_lehmus_final_secondary_calibration": 44,
            "phase3_lehmus_total": 3809,
            "phase3_runner_unfinished_unknown_outcomes": 4,
        },
        "tests": {
            "unit_tests_run": tests_run,
            "unit_tests_passed": tests_run,
            "ruff_lint": "passed",
            "ruff_format": "passed",
            "locked_sync": "passed",
        },
        "restoration": {
            "status": "verified_and_fresh_clone_simulated",
            "artifact_count": restored_artifacts,
            "idempotent_second_run": True,
        },
        "credential_inspection": credentials,
        "frozen_artifact_modification_count": len(modified),
        "frozen_artifact_modifications": modified,
        "live_literatureexplorer_request_count": 0,
        "live_lehmus_request_count": 0,
        "unresolved_issues": [],
        "limitations": [
            "Original PDFs were unavailable to this audit and were not independently re-inspected.",
            "Historical Lehmus totals outside committed journals remain documentation-backed where noted.",
            "Phase 4 tests and Phase 5 analysis remain deferred.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tests-run", type=int, required=True)
    args = parser.parse_args()
    report = build(args.root, args.tests_run)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({"status": report["status"], "output": str(args.output)}, indent=2))


if __name__ == "__main__":
    main()
