"""Approval pins and verification helpers for system experiment archives."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.historical_paths import (
    ARCHIVE_NAMES,
    approval_filename,
    archive_identity,
    archive_manifest,
)
from literature_eval.rag_client import ResponseCache, request_payload
from literature_eval.rag_collection import atomic_write
from literature_eval.system_analysis import ROOT, ROUTES, require, rows, unique_index
from literature_eval.system_functionality import fingerprint
from literature_eval.system_functionality_continuation import TARGET_ID

APPROVABLE_PHASES = {"4.6", "4.7", "4.8", "4.8.1"}


def approval_path(root: Path, phase: str) -> Path:
    return root / "docs" / approval_filename(phase)


def manifest_sha256(root: Path, phase: str) -> str:
    return hashlib.sha256(archive_manifest(root / f"review/phase{phase}").read_bytes()).hexdigest()


def candidate_approval(root: Path, phase: str) -> dict:
    require(phase in APPROVABLE_PHASES, "Unsupported approval phase")
    artifacts = verify_snapshot(root / f"review/phase{phase}")
    return {
        "phase": phase,
        "manifest_sha256": manifest_sha256(root, phase),
        "artifact_sha256": {name: item.sha256 for name, item in sorted(artifacts.items())},
        "approval": "locally inspected and explicitly pinned; approval step made no requests",
    }


def load_approved_archive(root: Path, phase: str):
    path = approval_path(root, phase)
    require(path.is_file() and not path.is_symlink(), f"Phase {phase} archive is not approved")
    approval = json.loads(path.read_text(encoding="utf-8"))
    require(
        approval.get("phase") == phase
        and approval.get("manifest_sha256") == manifest_sha256(root, phase)
        and isinstance(approval.get("artifact_sha256"), dict),
        f"Phase {phase} approval pin mismatch",
    )
    artifacts = verify_snapshot(root / f"review/phase{phase}")
    require(
        set(artifacts) == set(approval["artifact_sha256"])
        and all(
            artifacts[name].sha256 == digest for name, digest in approval["artifact_sha256"].items()
        ),
        f"Phase {phase} approved artifacts changed",
    )
    return artifacts, approval


def verify_trial_archive(
    artifacts,
    prior: dict[str, int],
    spec: dict,
    cases: list[dict],
    *,
    prefix: str,
    query_fields: dict[str, str],
    expected_start: int,
):
    required = {
        f"{prefix}_config.json",
        f"{prefix}_http_events.jsonl",
        f"{prefix}_raw_responses.jsonl",
        f"{prefix}_results.jsonl",
        f"{prefix}_comparisons.json",
        f"{prefix}_summary.json",
    }
    require(required <= set(artifacts), "Experiment archive is missing required artifacts")
    config = json.loads(artifacts[f"{prefix}_config.json"].data)
    summary = json.loads(artifacts[f"{prefix}_summary.json"].data)
    require(
        config["protocol"] == spec
        and config["protocol_sha256"] == summary["protocol_sha256"] == fingerprint(spec)
        and config["target_service_identity"] == TARGET_ID
        and summary["status"] == "executed_pending_review"
        and summary["accounting_reconciled"] is True
        and summary["planned_cases"]
        == summary["attempted_cases"]
        == summary["recorded_cases"]
        == spec["planned_requests"]
        and summary["unexecuted_cases"] == []
        and summary["attempted_without_result"] == []
        and summary["unmatched_started_attempt_ids"] == []
        and summary["new_judge_requests"] == 0,
        "Experiment protocol, completion, or accounting mismatch",
    )
    events = rows(artifacts[f"{prefix}_http_events.jsonl"])
    starts = [row for row in events if row["event_kind"] == "http_attempt_started"]
    finishes = unique_index(
        [row for row in events if row["event_kind"] == "http_attempt_finished"],
        lambda row: row["event_id"],
    )
    reservations = unique_index(starts, lambda row: row["event_id"])
    raw = unique_index(
        rows(artifacts[f"{prefix}_raw_responses.jsonl"]), lambda row: row["record_id"]
    )
    records = rows(artifacts[f"{prefix}_results.jsonl"])
    record_index = unique_index(
        records, lambda row: (row["trial_id"], row["question_id"], row["endpoint"])
    )
    planned = [
        (trial, case, route) for trial in spec["trials"] for case in cases for route in ROUTES
    ]
    planned_identities = [(trial, case["question_id"], route) for trial, case, route in planned]
    case_by_id = {case["question_id"]: case for case in cases}
    collapsed_identities = list(
        dict.fromkeys((row["trial_id"], row["question_id"], row["endpoint"]) for row in starts)
    )
    require(
        len(starts)
        == len(finishes)
        == len(reservations)
        == len(raw)
        == summary["experiment_reserved_attempts"]
        and len(records) == len(planned)
        and collapsed_identities == planned_identities
        and not (prior.keys() & reservations.keys())
        and set(row["cumulative_attempt_number"] for row in starts)
        == set(range(expected_start + 1, summary["project_wide_cumulative_reserved_attempts"] + 1))
        and summary["experiment_reserved_attempts"]
        == summary["project_wide_cumulative_reserved_attempts"] - expected_start,
        "Experiment journal coverage or reservation sequence mismatch",
    )
    seen_raw = set()
    attempts_by_identity = {}
    for start in starts:
        trial, qid, route = start["trial_id"], start["question_id"], start["endpoint"]
        case = case_by_id[qid]
        finish = finishes[start["event_id"]]
        row = record_index[(trial, qid, route)]
        response = raw[start["raw_response_record_id"]]
        question = case[query_fields[trial]]
        payload = request_payload(route, question)
        cache_key = ResponseCache.key(
            fingerprint(spec),
            route,
            question,
            payload,
            experiment_id=spec["experiment_id"],
            logical_test_case_id=case["question_id"],
            trial_id=trial,
            target_service_identity=TARGET_ID,
        )
        provenance = response["provenance"]
        require(
            all(row.get(key) == value for key, value in case.items())
            and start["event_id"] == finish["event_id"]
            and start["question_id"]
            == finish["question_id"]
            == response["question_id"]
            == case["question_id"]
            and start["endpoint"] == finish["endpoint"] == response["endpoint"] == route
            and start["trial_id"] == finish["trial_id"] == provenance["trial_id"] == trial
            and start["experiment_id"]
            == finish["experiment_id"]
            == provenance["experiment_id"]
            == spec["experiment_id"]
            and start["logical_test_case_id"]
            == finish["logical_test_case_id"]
            == provenance["logical_test_case_id"]
            == case["question_id"]
            and start["target_service_identity"]
            == finish["target_service_identity"]
            == provenance["target_service_identity"]
            == TARGET_ID
            and start["cache_key"]
            == finish["cache_key"]
            == response["cache_key"]
            == row["cache_key"]
            == cache_key
            and start["request_payload_sha256"]
            == finish["request_payload_sha256"]
            == fingerprint(payload)
            and response["request"]["payload"] == payload
            and response["request"]["method"] == "POST"
            and response["request"]["route"]
            == ("/v1/chat/completions" if route == "generation" else "/v1/context")
            and finish["raw_response_record_id"] == response["record_id"]
            and response["record_id"] not in seen_raw
            and row["cache_hit"] is False
            and 0 <= start["retry_index"] <= spec["maximum_retries"],
            f"Experiment request provenance mismatch: {trial}/{case['question_id']}/{route}",
        )
        attempts_by_identity.setdefault((trial, qid, route), []).append(start)
        seen_raw.add(response["record_id"])
    require(seen_raw == raw.keys(), "Experiment has unreferenced raw responses")
    for identity, attempts in attempts_by_identity.items():
        row = record_index[identity]
        require(
            [attempt["retry_index"] for attempt in attempts] == list(range(len(attempts)))
            and row["request_attempts"] == len(attempts)
            and row["raw_response_record_reference"] == attempts[-1]["raw_response_record_id"],
            f"Experiment retry provenance mismatch: {identity}",
        )
    current = {row["event_id"]: row["cumulative_attempt_number"] for row in starts}
    return prior | current, summary, records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    identity = parser.add_mutually_exclusive_group(required=True)
    identity.add_argument(
        "--archive", choices=sorted(ARCHIVE_NAMES[f"phase{p}"] for p in APPROVABLE_PHASES)
    )
    identity.add_argument("--phase", choices=sorted(APPROVABLE_PHASES), help="Legacy identifier")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inspect", action="store_true")
    mode.add_argument("--approve", action="store_true")
    parser.add_argument("--expected-manifest-sha256")
    args = parser.parse_args()
    phase = archive_identity(args.archive).removeprefix("phase") if args.archive else args.phase
    candidate = candidate_approval(ROOT, phase)
    if args.inspect:
        print(json.dumps(candidate, indent=2, sort_keys=True))
        return
    require(
        bool(args.expected_manifest_sha256)
        and args.expected_manifest_sha256 == candidate["manifest_sha256"],
        "Approval requires the exact inspected manifest SHA-256",
    )
    path = approval_path(ROOT, phase)
    require(not path.exists(), "Approval pin already exists")
    atomic_write(path, candidate)
    print(f"Pinned approved archive: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
