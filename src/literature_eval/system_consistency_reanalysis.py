"""Offline-only Phase 4.4 correction; preserve the original live archive."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from literature_eval.artifact_integrity import VerifiedArtifact, restore_artifact, verify_snapshot
from literature_eval.rag_client import (
    DEFAULT_ATTEMPT_LEDGER,
    PersistentRequestBudget,
    request_payload,
)
from literature_eval.rag_collection import parse_generation_response, parse_retrieval_response
from literature_eval.system_analysis import ROOT, ROUTES, require, rows, unique_index
from literature_eval.system_consistency import (
    EXPERIMENT,
    TRIALS,
    comparison_metrics,
    load_design,
    observations,
    plan,
    verify_previous,
)
from literature_eval.system_functionality import fingerprint, verify_inputs
from literature_eval.system_functionality_continuation import TARGET_ID, ledger_reservations

PROTOCOL = "190d99844fb6576ecb25d688e2641402a3ac0b00ea5cb62d38902d0768c896d4"
ARCHIVE = "review/phase4.4.1"
NAMES = {
    "consistency_config.json",
    "consistency_http_events.jsonl",
    "consistency_raw_responses.jsonl",
    "consistency_results.jsonl",
    "consistency_comparisons.json",
    "consistency_summary.json",
}


def identity(row):
    return row["trial_id"], row["question_id"], row["endpoint"]


def verify_run(artifacts, cases, prior, ledger):
    require(set(artifacts) == NAMES, "Unexpected original archive artifact set")
    cfg = json.loads(artifacts["consistency_config.json"].data)
    summary = json.loads(artifacts["consistency_summary.json"].data)
    original = json.loads(artifacts["consistency_comparisons.json"].data)
    require(
        cfg["protocol"] == plan(cases)
        and fingerprint(cfg["protocol"]) == cfg["protocol_sha256"] == PROTOCOL
        and cfg["target_service_identity"] == TARGET_ID,
        "Original protocol mismatch",
    )
    require(
        summary["status"] == "executed_pending_review"
        and summary["protocol_sha256"] == PROTOCOL
        and summary["accounting_reconciled"] is True
        and summary["recorded_cases"] == summary["attempted_cases"] == 40
        and summary["experiment_reserved_attempts"] == 40
        and summary["project_wide_cumulative_reserved_attempts"] == 289
        and summary["unmatched_started_attempt_ids"] == [],
        "Original completion/accounting mismatch",
    )
    ev = rows(artifacts["consistency_http_events.jsonl"])
    starts = unique_index(
        [r for r in ev if r["event_kind"] == "http_attempt_started"], lambda r: r["event_id"]
    )
    finishes = unique_index(
        [r for r in ev if r["event_kind"] == "http_attempt_finished"], lambda r: r["event_id"]
    )
    raw = unique_index(rows(artifacts["consistency_raw_responses.jsonl"]), lambda r: r["record_id"])
    records = rows(artifacts["consistency_results.jsonl"])
    by_case = unique_index(records, identity)
    planned = {(t, c["question_id"], route): c for t in TRIALS for c in cases for route in ROUTES}
    reservations = {i: r["cumulative_attempt_number"] for i, r in starts.items()}
    require(
        len(ev) == 80
        and len(starts) == len(finishes) == len(raw) == len(records) == 40
        and starts.keys() == finishes.keys()
        and set(reservations.values()) == set(range(250, 290))
        and not (prior.keys() & reservations.keys())
        and ledger == prior | reservations
        and by_case.keys() == planned.keys(),
        "Original journal/ledger/coverage mismatch",
    )
    seen = set()
    for event_id, start in starts.items():
        end = finishes[event_id]
        key = identity(start)
        case = planned[key]
        row = by_case[key]
        response = raw[start["raw_response_record_id"]]
        payload = request_payload(key[2], case["question"])
        require(
            identity(end) == key
            and key not in seen
            and response["question_id"] == key[1]
            and response["endpoint"] == key[2]
            and response["provenance"]["trial_id"] == key[0]
            and start["experiment_id"]
            == end["experiment_id"]
            == response["provenance"]["experiment_id"]
            == EXPERIMENT
            and start["target_service_identity"]
            == end["target_service_identity"]
            == response["provenance"]["target_service_identity"]
            == TARGET_ID
            and start["retry_index"] == end["retry_index"] == response["retry_index"] == 0
            and end["raw_response_record_id"]
            == row["raw_response_record_reference"]
            == response["record_id"]
            and start["cache_key"] == end["cache_key"] == response["cache_key"] == row["cache_key"]
            and row["question"] == case["question"]
            and response["request"]["payload"] == payload
            and start["request_payload_sha256"] == fingerprint(payload)
            and end["status_code"]
            == row["status_code"]
            == response["response"]["status_code"]
            == 200
            and row["application_success"] is True
            and row["cache_hit"] is False,
            f"Original response provenance mismatch: {key}",
        )
        body = response["response"]["body_text"]
        parsed = (
            parse_generation_response(body)
            if key[2] == "generation"
            else parse_retrieval_response(body)
        )
        fields = (
            ("generated_answer", "generation_contexts", "actual_generation_contexts_exposed")
            if key[2] == "generation"
            else ("retrieved_contexts",)
        )
        require(
            parsed["parse_status"] == row["parse_status"]
            and all(parsed.get(field) == row.get(field) for field in fields),
            f"Raw reparse mismatch: {key}",
        )
        seen.add(key)
    require(len(seen) == 40, "Missing planned trial identities")
    return records, original, summary


def correct(cases, baseline, records, by_id, aliases, original, summary):
    updated = observations(cases, baseline, records, by_id, aliases)
    prior = unique_index(original, lambda r: (r["question_id"], r["endpoint"]))
    require(len(prior) == len(updated) == 20, "Original comparisons incomplete")
    for row in updated:
        old = prior[(row["question_id"], row["endpoint"])]
        require(
            row["comparisons"]["trial-01__trial-02"] == old["comparisons"]["trial-01__trial-02"]
            and all(row["versions"][trial] == old["versions"][trial] for trial in TRIALS),
            "Fresh trial observations changed unexpectedly",
        )
    metrics = comparison_metrics(updated)
    for route in ROUTES:
        require(
            metrics[route]["trial-01__trial-02"]
            == summary["comparisons"][route]["trial-01__trial-02"],
            "Fresh trial aggregate changed",
        )
        for pair in ("baseline__trial-01", "baseline__trial-02"):
            require(
                all(value["comparable"] == 10 for value in metrics[route][pair].values()),
                f"Incomplete corrected baseline comparisons: {route}/{pair}",
            )
    result = {
        **summary,
        "comparisons": metrics,
        "analysis_revision": "legacy_baseline_schema_v2",
        "original_live_requests": 40,
        "new_target_requests": 0,
        "new_judge_requests": 0,
    }
    return updated, result


def write_immutable(destination: Path, name: str, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    artifact = VerifiedArtifact(
        name=name,
        data=data,
        sha256=hashlib.sha256(data).hexdigest(),
        source="offline Phase 4.4 correction",
        snapshot="phase4.4.2",
        sanitized_review_copy=False,
    )
    restore_artifact(artifact, destination)


def main():
    verify_inputs()
    prior = verify_previous()
    cases, baseline, by_id, aliases = load_design()
    artifacts = verify_snapshot(ROOT / ARCHIVE)
    budget = PersistentRequestBudget(DEFAULT_ATTEMPT_LEDGER)
    require(budget.used == 289, "Expected current ledger 289")
    ledger = ledger_reservations(budget)
    records, original, summary = verify_run(artifacts, cases, prior, ledger)
    updated, result = correct(cases, baseline, records, by_id, aliases, original, summary)
    result["original_archive_sha256"] = {name: a.sha256 for name, a in sorted(artifacts.items())}
    destination = ROOT / "results/private"
    write_immutable(destination, "consistency_comparisons_corrected.json", updated)
    write_immutable(destination, "consistency_summary_corrected.json", result)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
