"""Phase 4.2.2: explicitly authorized continuation of the archived partial run."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

import httpx

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.config import RAGSettings
from literature_eval.rag_client import (
    DEFAULT_ATTEMPT_LEDGER,
    GLOBAL_REQUEST_CAP,
    CumulativeRequestBudget,
    LiteratureExplorerClient,
    PersistentRequestBudget,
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
from literature_eval.system_functionality import (
    FATAL,
    ROOT,
    STOP,
    classify,
    fingerprint,
    protocol,
    verify_inputs,
)

DIRECTORY = ROOT / "data/private/experiments/phase4.2/functionality-continuation-v1"
START = 204
EXPERIMENT = "phase4.2.2-functionality-continuation-v1"
TRIAL = "continuation-01"
TARGET_ID = "literatureexplorer"
PARENT_PROTOCOL = "f29f34286ae251f7a01a36aa030fb7afc2a05f861fb09f1851fffe201617c645"
PINS = {
    "functionality_config.json": "e347e4e4110d5a2a8d601606bc33c83b4ec60d98f3662e4afd1d4c94b067aee0",
    "functionality_http_events.jsonl": "92d4e069b59e089105526f945f066b2e398aaa92ec41e972b21ef038972c94b8",
    "functionality_raw_responses.jsonl": "e503f8670a9cdd2fb26e90925edd67395fcf7f77bfa0d9ee0a39cde754efbb3e",
    "functionality_results.jsonl": "7dad421c535ad17abdac3545818bc5312d182c99139d76428b082a8f75a4e45b",
    "functionality_summary.json": "e53b8e40532bc25eb9524ddba0a39aef568ccb395d10c4883deac79168adb797",
}
BLANK_ERROR = (
    "upstream error: ValidationException: An error occurred (ValidationException) "
    "when calling the Retrieve operation: Query text must not be blank when no image is provided."
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def verify_prior(root: Path = ROOT) -> dict[str, int]:
    """Independently pin all five reviewed artifacts; derive the four reservation IDs."""
    artifacts = verify_snapshot(root / "review/phase4.2.1")
    require(set(artifacts) == set(PINS), "Unexpected prior snapshot artifact set")
    for name, digest in PINS.items():
        require(artifacts[name].sha256 == digest, f"Prior archive fingerprint mismatch: {name}")
    config = json.loads(artifacts["functionality_config.json"].data)
    summary = json.loads(artifacts["functionality_summary.json"].data)
    require(
        config["protocol"] == protocol()
        and fingerprint(config["protocol"]) == config["protocol_sha256"] == PARENT_PROTOCOL
        and config["target_service_identity"] == TARGET_ID,
        "Original protocol or target mismatch",
    )
    require(
        summary["accounting_reconciled"] is True
        and summary["project_wide_cumulative_reserved_attempts"] == START
        and summary["recorded_cases"] == 3
        and summary["unmatched_started_attempt_ids"] == []
        and summary["stop_reason"] == "unresolved_transient_or_server_failure"
        and summary["unexecuted_cases"] == [
            {"case_id": case["case_id"], "endpoint": case["endpoint"]}
            for case in protocol()["cases"][3:]
        ],
        "Original partial result mismatch",
    )
    events = [
        json.loads(line)
        for line in artifacts["functionality_http_events.jsonl"].data.decode().split("\n")
        if line.strip()
    ]
    starts = [row for row in events if row["event_kind"] == "http_attempt_started"]
    finishes = [row for row in events if row["event_kind"] == "http_attempt_finished"]
    reservations = {row["event_id"]: row["cumulative_attempt_number"] for row in starts}
    require(
        len(starts) == len(finishes) == len(reservations) == 4
        and set(reservations.values()) == set(range(201, 205))
        and set(reservations) == {row["event_id"] for row in finishes},
        "Original journal mismatch",
    )
    return reservations


def plan() -> dict[str, Any]:
    cases = protocol()["cases"][3:]
    return {
        "phase": "4.2.2",
        "experiment_id": EXPERIMENT,
        "trial_id": TRIAL,
        "parent_protocol_sha256": PARENT_PROTOCOL,
        "prior_archive_sha256": PINS,
        "cases": cases,
        "planned_requests": len(cases),
        "required_ledger_at_start": START,
        "cumulative_attempt_stop": STOP,
        "maximum_concurrent_requests": 1,
        "timeout_seconds": 60,
        "maximum_retries": 1,
        "whitespace_retrieval_maximum_retries": 0,
        "exception_to_stop_policy": "exact archived blank-query 502 on F-002 retrieval only",
        "use_cache": False,
        "resume": False,
    }


def ledger_reservations(budget: PersistentRequestBudget) -> dict[str, int]:
    # The existing budget reader validates the complete header and sequence.
    used = budget.used
    rows = load_jsonl(budget.path)[1:]
    result = {row["attempt_id"]: row["cumulative_attempt_number"] for row in rows}
    require(len(rows) == len(result) == used - 200, "Ledger changed or is inconsistent")
    return result


def check_start(
    budget: CumulativeRequestBudget | PersistentRequestBudget,
    prior: dict[str, int],
) -> None:
    require(budget.used == START and budget.maximum_attempts == STOP, "Expected ledger 204, cap 212")
    require(
        len(prior) == 4 and set(prior.values()) == set(range(201, 205)),
        "Prior reservations are incomplete",
    )
    if isinstance(budget, PersistentRequestBudget):
        require(ledger_reservations(budget) == prior, "Ledger IDs do not match archived attempts")


def known_blank_failure(case: dict[str, Any], status: int | None, body: str | None) -> bool:
    if (
        status != 502
        or case["case_id"] != "F-002"
        or case["endpoint"] != "retrieval"
        or case["question"] != "   "
        or not isinstance(body, str)
    ):
        return False
    try:
        value = json.loads(body)
    except ValueError:
        return False
    return value == {"error": {"message": BLANK_ERROR}}


def summarize(
    directory: Path,
    config: dict[str, Any],
    budget: CumulativeRequestBudget | PersistentRequestBudget,
    prior: dict[str, int],
    results: list[dict[str, Any]],
    reason: str | None,
) -> dict[str, Any]:
    events = load_jsonl(directory / "functionality_http_events.jsonl")
    starts = [row for row in events if row["event_kind"] == "http_attempt_started"]
    finishes = [row for row in events if row["event_kind"] == "http_attempt_finished"]
    started = {row["event_id"]: row["cumulative_attempt_number"] for row in starts}
    finished = {row["event_id"] for row in finishes}
    used = budget.used
    reconciled = (
        len(starts) == len(started) == budget.new_attempts == used - START
        and len(finishes) == len(finished)
        and finished <= started.keys()
        and not (prior.keys() & started.keys())
        and set(started.values()) == set(range(START + 1, used + 1))
    )
    if isinstance(budget, PersistentRequestBudget):
        reconciled = reconciled and ledger_reservations(budget) == (prior | started)
    attempted = {(row["question_id"], row["endpoint"]) for row in starts}
    recorded = {(row["case_id"], row["endpoint"]) for row in results}
    selected = {(row["case_id"], row["endpoint"]) for row in config["protocol"]["cases"]}
    complete = (
        reason is None
        and reconciled
        and finished == started.keys()
        and attempted == recorded == selected
        and len(results) == 5
    )
    return {
        "phase": "4.2.2",
        "status": "executed_pending_semantic_review" if complete else "stopped_or_incomplete",
        "protocol_sha256": config["protocol_sha256"],
        "parent_protocol_sha256": PARENT_PROTOCOL,
        "target_service_identity": config["target_service_identity"],
        "prior_reserved_attempts": len(prior),
        "planned_cases": len(selected),
        "attempted_cases": len(attempted),
        "recorded_cases": len(recorded),
        "combined_recorded_cases": 3 + len(recorded),
        "unexecuted_cases": [
            {"case_id": row["case_id"], "endpoint": row["endpoint"]}
            for row in config["protocol"]["cases"]
            if (row["case_id"], row["endpoint"]) not in attempted
        ],
        "attempted_without_result": [
            {"case_id": case_id, "endpoint": endpoint}
            for case_id, endpoint in sorted(attempted - recorded)
        ],
        "experiment_reserved_attempts": budget.new_attempts,
        "combined_reserved_attempts": len(prior) + budget.new_attempts,
        "journal_started_attempts": len(starts),
        "journal_finished_attempts": len(finishes),
        "unmatched_started_attempt_ids": sorted(started.keys() - finished),
        "accounting_reconciled": reconciled,
        "project_wide_cumulative_reserved_attempts": used,
        "remaining_global_budget": GLOBAL_REQUEST_CAP - used,
        "cumulative_attempt_stop": STOP,
        "stop_reason": reason,
        "new_judge_requests": 0,
        "cases": [
            {
                "case_id": row["case_id"],
                "endpoint": row["endpoint"],
                "status_code": row["status_code"],
                "outcome": row["outcome"],
                "application_success": row["application_success"],
                "parse_status": row["parse_status"],
                "attempts": row["request_attempts"],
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
    prior = verify_prior()
    if not isinstance(transport, httpx.MockTransport):
        require(
            directory == DIRECTORY
            and isinstance(budget, PersistentRequestBudget)
            and budget.path == DEFAULT_ATTEMPT_LEDGER.absolute(),
            "Live continuation requires the fixed workspace and authoritative ledger",
        )
    check_start(budget, prior)
    require(settings.service_identity == TARGET_ID, "Target identity changed")
    require(
        not any(path.is_symlink() for path in (directory, *directory.parents)),
        "Unsafe experiment directory ancestry",
    )
    with experiment_output_lock(directory):
        check_start(budget, prior)
        require(
            not any(path.name != ".experiment.lock" for path in directory.iterdir()),
            "Continuation output already exists; preserve and reconcile it",
        )
        spec = plan()
        config = {
            "protocol": spec,
            "protocol_sha256": fingerprint(spec),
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
            event_journal=RequestEventJournal(events),
            raw_recorder=AppendOnlyJsonl(raw).append,
            experiment_id=EXPERIMENT,
            trial_id=TRIAL,
            transport=transport,
            sleep=sleep,
        )
        try:
            async with client:
                for case in spec["cases"]:
                    if budget.used != START + budget.new_attempts:
                        reason = "unexpected_concurrent_reservations"
                        break
                    # Do not retry the whitespace probe: the prior upstream validation
                    # failure is already evidenced. Other cases retain bounded retries.
                    client.retry_policy = RetryPolicy(
                        maximum_retries=0 if case["case_id"] == "F-002" else 1
                    )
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
                        break
                    normalized = normalize_endpoint(response)
                    known = known_blank_failure(
                        case, response.status_code, response.raw_body_text
                    )
                    row = {
                        **case,
                        **normalized,
                        "outcome": "misclassified_input_validation_failure"
                        if known
                        else classify(normalized),
                    }
                    writer.append(row)
                    results.append(row)
                    status = response.status_code
                    if not known and (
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
            summary = summarize(directory, config, budget, prior, results, reason)
            atomic_write(directory / "functionality_summary.json", summary)
        return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    verify_inputs()
    prior = verify_prior()
    budget = PersistentRequestBudget(DEFAULT_ATTEMPT_LEDGER, STOP)
    if args.dry_run:
        eligible = True
        blocker = None
        try:
            check_start(budget, prior)
            require(not DIRECTORY.exists(), "Continuation output already exists")
        except ValueError as error:
            eligible = False
            blocker = str(error)
        print(
            json.dumps(
                {
                    "protocol": plan(),
                    "protocol_sha256": fingerprint(plan()),
                    "ledger_used": budget.used,
                    "prior_archive_verified": True,
                    "eligible_for_live_run": eligible,
                    "blocker": blocker,
                    "new_requests": 0,
                },
                indent=2,
            )
        )
        return
    check_start(budget, prior)
    require(not DIRECTORY.exists(), "Continuation output already exists")
    summary = asyncio.run(run(DIRECTORY, RAGSettings.from_env(), budget))
    print(json.dumps(summary, indent=2, sort_keys=True))
    if summary["status"] != "executed_pending_semantic_review":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
