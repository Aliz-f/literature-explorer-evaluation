"""Phase 4.2: bounded, one-shot black-box functionality experiment."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.config import RAGSettings
from literature_eval.rag_client import (
    DEFAULT_ATTEMPT_LEDGER,
    GLOBAL_REQUEST_CAP,
    AttemptLedgerError,
    AuthenticationFailure,
    ConnectivityFailure,
    CumulativeRequestBudget,
    LiteratureExplorerClient,
    PersistentRequestBudget,
    RequestBudgetExceeded,
    RequestEventJournal,
    ResponseCache,
    RetryPolicy,
    load_jsonl,
)
from literature_eval.rag_collection import (
    AppendOnlyJsonl,
    atomic_write,
    experiment_output_lock,
    normalize_endpoint,
)
from literature_eval.system_analysis import read_pinned

ROOT = Path(__file__).resolve().parents[2]
DIRECTORY = ROOT / "data/private/experiments/phase4.2/functionality-v1"
EXPERIMENT = "phase4.2-functionality-v1"
TRIAL = "trial-01"
START = 200
STOP = 212
BASELINE_REPORT_SHA256 = "579ecf610a43c65773f8d210dd4bc92fb66d99188ff2f752f3dae9bff240022a"
ROUTES = ("generation", "retrieval")
CASES = (
    ("F-001", "empty", ""),
    ("F-002", "whitespace", "   "),
    ("F-003", "punctuation", "?!?"),
    ("F-004", "out_of_domain", "What is the capital city of Iceland?"),
)
FATAL = (AuthenticationFailure, AttemptLedgerError, ConnectivityFailure, RequestBudgetExceeded)


def protocol() -> dict[str, Any]:
    cases = [
        {"case_id": identifier, "input_kind": kind, "question": text, "endpoint": route}
        for identifier, kind, text in CASES
        for route in ROUTES
    ]
    return {
        "phase": "4.2",
        "experiment_id": EXPERIMENT,
        "trial_id": TRIAL,
        "cases": cases,
        "planned_requests": len(cases),
        "required_ledger_at_start": START,
        "cumulative_attempt_stop": STOP,
        "maximum_concurrent_requests": 1,
        "timeout_seconds": 60,
        "maximum_retries": 1,
        "retry_policy": "bounded client retry; stop on final transient/transport/auth failure",
        "use_cache": False,
        "resume": False,
        "generation_expectation": "controlled rejection or grounded abstention/clarification",
        "retrieval_expectation": "controlled rejection or empty retrieval; review nonempty contexts",
        "out_of_domain_expectation": "no unsupported answer presented as corpus-grounded",
        "baseline_review_sha256": BASELINE_REPORT_SHA256,
    }


def fingerprint(value: dict[str, Any]) -> str:
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def verify_inputs() -> None:
    read_pinned(ROOT)
    report = verify_snapshot(ROOT / "review/phase4.1")["baseline_system_analysis.json"]
    if report.sha256 != BASELINE_REPORT_SHA256:
        raise ValueError("Phase 4.1 approved report fingerprint mismatch")


def classify(normalized: dict[str, Any]) -> str:
    """Transport/schema labels only; never infer semantic validity from HTTP success."""
    status = normalized.get("status_code")
    if status in {400, 422}:
        return (
            "controlled_rejection_review"
            if normalized.get("json_decode_success")
            else ("unstructured_rejection_review")
        )
    if not normalized.get("http_success"):
        return "unexpected_http_failure"
    if normalized.get("application_success") is not True:
        return "invalid_success_response"
    if normalized["endpoint"] == "retrieval":
        if normalized.get("parse_status") == "parsed_empty":
            return "valid_empty_retrieval"
        return "nonempty_retrieval_review"
    return "generation_semantic_review"


def run_summary(
    directory: Path,
    config: dict[str, Any],
    budget: CumulativeRequestBudget | PersistentRequestBudget,
    results: list[dict[str, Any]],
    stop_reason: str | None,
) -> dict[str, Any]:
    events = load_jsonl(directory / "functionality_http_events.jsonl")
    starts = [row for row in events if row["event_kind"] == "http_attempt_started"]
    finishes = [row for row in events if row["event_kind"] == "http_attempt_finished"]
    start_ids = {row["event_id"] for row in starts}
    finish_ids = {row["event_id"] for row in finishes}
    ledger_used = budget.used
    if isinstance(budget, PersistentRequestBudget):
        reservations = load_jsonl(budget.path)[1:]
        reserved = {row["attempt_id"]: row["cumulative_attempt_number"] for row in reservations}
        reconciled = len(reserved) == budget.new_attempts == len(starts) and all(
            reserved.get(row["event_id"]) == row["cumulative_attempt_number"] for row in starts
        )
    else:
        reconciled = ledger_used - START == budget.new_attempts == len(starts)
    reconciled = (
        reconciled
        and len(start_ids) == len(starts)
        and len(finish_ids) == len(finishes)
        and finish_ids <= start_ids
        and ledger_used - START == budget.new_attempts
    )
    complete = len(results) == 8 and stop_reason is None and reconciled and start_ids == finish_ids
    return {
        "phase": "4.2",
        "status": "executed_pending_semantic_review" if complete else "stopped_or_incomplete",
        "protocol_sha256": config["protocol_sha256"],
        "target_service_identity": config["target_service_identity"],
        "planned_cases": 8,
        "recorded_cases": len(results),
        "unexecuted_cases": [
            {"case_id": row["case_id"], "endpoint": row["endpoint"]}
            for row in config["protocol"]["cases"]
            if not any(
                result["case_id"] == row["case_id"] and result["endpoint"] == row["endpoint"]
                for result in results
            )
        ],
        "experiment_reserved_attempts": budget.new_attempts,
        "journal_started_attempts": len(starts),
        "journal_finished_attempts": len(finishes),
        "unmatched_started_attempt_ids": sorted(start_ids - finish_ids),
        "accounting_reconciled": reconciled,
        "project_wide_cumulative_reserved_attempts": ledger_used,
        "remaining_global_budget": GLOBAL_REQUEST_CAP - ledger_used,
        "cumulative_attempt_stop": STOP,
        "stop_reason": stop_reason,
        "new_judge_requests": 0,
        "cases": [
            {
                "case_id": row["case_id"],
                "endpoint": row["endpoint"],
                "status_code": row.get("status_code"),
                "outcome": row["outcome"],
                "application_success": row.get("application_success"),
                "parse_status": row.get("parse_status"),
                "attempts": row.get("request_attempts"),
                "context_count": (
                    len(row["retrieved_contexts"])
                    if isinstance(row.get("retrieved_contexts"), list)
                    else None
                ),
            }
            for row in results
        ],
    }


async def run(
    directory: Path,
    settings: RAGSettings,
    budget: CumulativeRequestBudget | PersistentRequestBudget,
    *,
    transport=None,
    sleep=asyncio.sleep,
) -> dict[str, Any]:
    # The CLI always uses the pinned persistent ledger. Mock transport is for tests only.
    if budget.used != START or budget.maximum_attempts != STOP:
        raise ValueError("Phase 4.2 requires the verified starting ledger and fixed 212 stop")
    if any(path.is_symlink() for path in (directory, *directory.parents)):
        raise ValueError("Unsafe experiment directory ancestry")
    with experiment_output_lock(directory):
        if budget.used != START:
            raise ValueError("Starting ledger changed while acquiring the experiment lock")
        if any(path.name != ".experiment.lock" for path in directory.iterdir()):
            raise ValueError("Phase 4.2 output already exists; inspect it, do not rerun or delete")
        plan = protocol()
        config = {
            "protocol": plan,
            "protocol_sha256": fingerprint(plan),
            "target_service_identity": settings.service_identity,
        }
        atomic_write(directory / "functionality_config.json", config)
        events = directory / "functionality_http_events.jsonl"
        raw = directory / "functionality_raw_responses.jsonl"
        records = directory / "functionality_results.jsonl"
        for path in (events, raw, records):
            path.touch(mode=0o600, exist_ok=False)
        writer = AppendOnlyJsonl(records)
        results = []
        reason = None
        client = LiteratureExplorerClient(
            settings,
            ResponseCache(directory / ".rag_response_cache"),
            budget,
            dataset_fingerprint=config["protocol_sha256"],
            maximum_concurrent_requests=1,
            timeout_seconds=60,
            retry_policy=RetryPolicy(maximum_retries=1),
            event_journal=RequestEventJournal(events),
            raw_recorder=AppendOnlyJsonl(raw).append,
            experiment_id=EXPERIMENT,
            trial_id=TRIAL,
            transport=transport,
            sleep=sleep,
        )
        try:
            async with client:
                for case in plan["cases"]:
                    try:
                        response = await client.request(
                            endpoint=case["endpoint"],
                            question_id=case["case_id"],
                            question=case["question"],
                            logical_test_case_id=case["case_id"],
                            use_cache=False,
                        )
                    except FATAL as error:
                        reason = type(error).__name__
                        # Keep fatal status evidence, including authentication errors, in the
                        # journal/raw files; no fabricated normalized response is created.
                        finished = [
                            item
                            for item in load_jsonl(events)
                            if item.get("event_kind") == "http_attempt_finished"
                            and item.get("question_id") == case["case_id"]
                            and item.get("endpoint") == case["endpoint"]
                        ]
                        row = {
                            **case,
                            "outcome": "stopped_before_case_result",
                            "error_type": reason,
                            "status_code": finished[-1].get("status_code") if finished else None,
                            "raw_response_record_reference": (
                                finished[-1].get("raw_response_record_id") if finished else None
                            ),
                        }
                        writer.append(row)
                        results.append(row)
                        break
                    normalized = normalize_endpoint(response)
                    row = {**case, **normalized, "outcome": classify(normalized)}
                    writer.append(row)
                    results.append(row)
                    status = response.status_code
                    if (
                        status is None
                        or status in {408, 425, 429}
                        or status >= 500
                        or response.error_type == "RetryDelayExceeded"
                    ):
                        reason = "unresolved_transient_or_server_failure"
                        break
        except asyncio.CancelledError:
            reason = "interrupted"
            raise
        except Exception as error:
            reason = type(error).__name__
            raise
        finally:
            summary = run_summary(directory, config, budget, results, reason)
            atomic_write(directory / "functionality_summary.json", summary)
        return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    verify_inputs()
    budget = PersistentRequestBudget(DEFAULT_ATTEMPT_LEDGER, STOP)
    if args.dry_run:
        print(
            json.dumps(
                {
                    "protocol": protocol(),
                    "protocol_sha256": fingerprint(protocol()),
                    "ledger_used": budget.used,
                    "eligible_for_live_run": budget.used == START and not DIRECTORY.exists(),
                    "new_requests": 0,
                },
                indent=2,
            )
        )
        return
    if budget.used != START or DIRECTORY.exists():
        raise SystemExit("Existing attempts or output: stop and reconcile before any further calls")
    settings = RAGSettings.from_env()
    summary = asyncio.run(run(DIRECTORY, settings, budget))
    print(json.dumps(summary, indent=2, sort_keys=True))
    if summary["status"] != "executed_pending_semantic_review":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
