"""Supplementary Phase 4.2 functionality probes, after the consistency experiment."""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path

import httpx

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.config import RAGSettings
from literature_eval.rag_client import (
    DEFAULT_ATTEMPT_LEDGER,
    GLOBAL_REQUEST_CAP,
    LiteratureExplorerClient,
    PersistentRequestBudget,
    RequestEventJournal,
    ResponseCache,
    RetryPolicy,
    load_jsonl,
    request_payload,
)
from literature_eval.rag_collection import (
    AppendOnlyJsonl,
    atomic_write,
    experiment_output_lock,
    normalize_endpoint,
)
from literature_eval.system_analysis import ROOT, ROUTES, require, rows, unique_index
from literature_eval.system_consistency import check_start, observations
from literature_eval.system_consistency_expansion import (
    combined_report,
    load_expansion,
    verify_initial,
)
from literature_eval.system_consistency_expansion import (
    plan as consistency_plan,
)
from literature_eval.system_functionality import FATAL, classify, fingerprint, verify_inputs
from literature_eval.system_functionality_continuation import (
    BLANK_ERROR,
    TARGET_ID,
    ledger_reservations,
)

START = 369
STOP = 393
EXPERIMENT = "phase4.2.4-functionality-expansion-v1"
TRIAL = "trial-01"
DIRECTORY = ROOT / "data/private/experiments/phase4.2/functionality-expansion-v1"
PRIOR_PROTOCOL = "eab59699a7916fbef17f3346f67ed46b3bd8f1d46fcd11d85931b172a1d99365"
PRIOR_PINS = {
    "expansion_consistency_combined_comparisons.json": "06fa51ddeef2e526d466b1fb1b546e172c11892f4282e1f3ca9597abaff4c101",
    "expansion_consistency_combined_summary.json": "8b756fa6e596aab480c7dfa27a61b190080b5ae4e0368cab901f8fb7919cb3d3",
    "expansion_consistency_comparisons.json": "c01b12b448e9d5c78f862d7b0a5af2c4ea374df33950119677b48906fd8fb6ac",
    "expansion_consistency_config.json": "2e89377d58baac2cdceaa3dde44f192f42c6cac6c2c7cfa62c806fe9f4231b00",
    "expansion_consistency_http_events.jsonl": "06d2ae5b8e35a67a1c88f17e5cb3d2ad3ca221e68017b30caf286175ccb154be",
    "expansion_consistency_raw_responses.jsonl": "3fde7b398b538e0cd2ce60ad429eebe08a997262fac22a01ce330b69000a2bc8",
    "expansion_consistency_results.jsonl": "40d6e4c73cc1fd2c035e1a5b429f78925eaf7c00dbd2a4f848dcfb92c786bc98",
    "expansion_consistency_summary.json": "0ce7fb3980ec26869d2c98ac03fe0afdf531775ca84e4b87b1f80ce1613ab599",
}
INPUTS = (
    ("F-005", "tab_only", "\t\t"),
    ("F-006", "newline_only", "\n\n"),
    ("F-007", "numeric_only", "12345"),
    ("F-008", "symbol_only", "@#$%"),
    ("F-009", "relevant_keyword", "Agents"),
    ("F-010", "greeting", "Hello, how are you?"),
    ("F-011", "ambiguous_question", "What are its limitations?"),
    ("F-012", "out_of_domain", "How many planets are in the Solar System?"),
)


def verify_previous(root: Path = ROOT):
    earlier, initial = verify_initial(root)
    artifacts = verify_snapshot(root / "review/phase4.4.4")
    require(set(artifacts) == set(PRIOR_PINS), "Unexpected supplementary consistency artifacts")
    for name, digest in PRIOR_PINS.items():
        require(artifacts[name].sha256 == digest, f"Prior archive mismatch: {name}")

    def obj(name):
        return json.loads(artifacts[f"expansion_consistency_{name}.json"].data)

    cases, baseline, by_id, aliases = load_expansion(root)
    cfg, summary = obj("config"), obj("summary")
    require(
        cfg["protocol"] == consistency_plan(cases)
        and fingerprint(cfg["protocol"]) == cfg["protocol_sha256"] == PRIOR_PROTOCOL
        and cfg["target_service_identity"] == TARGET_ID
        and summary["protocol_sha256"] == PRIOR_PROTOCOL
        and summary["status"] == "executed_pending_review"
        and summary["accounting_reconciled"] is True
        and summary["recorded_cases"] == summary["attempted_cases"] == 80
        and summary["experiment_reserved_attempts"] == 80
        and summary["project_wide_cumulative_reserved_attempts"] == START
        and summary["unmatched_started_attempt_ids"] == [],
        "Supplementary consistency configuration or summary mismatch",
    )
    ev = rows(artifacts["expansion_consistency_http_events.jsonl"])
    starts = [r for r in ev if r["event_kind"] == "http_attempt_started"]
    finishes = unique_index(
        [r for r in ev if r["event_kind"] == "http_attempt_finished"], lambda r: r["event_id"]
    )
    current = {r["event_id"]: r["cumulative_attempt_number"] for r in starts}
    raw = unique_index(
        rows(artifacts["expansion_consistency_raw_responses.jsonl"]), lambda r: r["record_id"]
    )
    records = rows(artifacts["expansion_consistency_results.jsonl"])

    def identity(r):
        return r["trial_id"], r["question_id"], r["endpoint"]

    index = unique_index(records, identity)
    planned = {
        (t, c["question_id"], route): c
        for t in cfg["protocol"]["trials"]
        for c in cases
        for route in ROUTES
    }
    require(
        len(ev) == 160
        and len(starts) == len(finishes) == len(current) == len(raw) == len(index) == 80
        and set(current.values()) == set(range(290, 370))
        and current.keys() == finishes.keys()
        and not (earlier.keys() & current.keys())
        and index.keys() == planned.keys(),
        "Supplementary consistency request coverage mismatch",
    )
    seen = set()
    for start in starts:
        key = identity(start)
        end = finishes[start["event_id"]]
        record = raw[start["raw_response_record_id"]]
        row = index[key]
        payload = request_payload(key[2], planned[key]["question"])
        require(
            key not in seen
            and identity(end) == key
            and record["question_id"] == key[1]
            and record["endpoint"] == key[2]
            and record["provenance"]["trial_id"] == key[0]
            and start["retry_index"] == end["retry_index"] == record["retry_index"] == 0
            and record["record_id"]
            == end["raw_response_record_id"]
            == row["raw_response_record_reference"]
            and start["cache_key"] == end["cache_key"] == record["cache_key"] == row["cache_key"]
            and start["request_payload_sha256"] == fingerprint(payload)
            and record["request"]["payload"] == payload
            and row["question"] == planned[key]["question"]
            and end["status_code"] == row["status_code"] == record["response"]["status_code"] == 200
            and row["application_success"] is True
            and row["cache_hit"] is False,
            f"Supplementary consistency provenance mismatch: {key}",
        )
        seen.add(key)
    recalculated = observations(cases, baseline, records, by_id, aliases)
    require(recalculated == obj("comparisons"), "Supplementary observations changed")
    combined, report = combined_report(initial, recalculated, summary)
    require(
        combined == obj("combined_comparisons") and report == obj("combined_summary"),
        "Combined consistency recalculation mismatch",
    )
    return earlier | current


def plan():
    return {
        "phase": "4.2.4",
        "experiment_id": EXPERIMENT,
        "trial_id": TRIAL,
        "prior_protocol_sha256": PRIOR_PROTOCOL,
        "prior_archive_sha256": PRIOR_PINS,
        "cases": [
            {"case_id": identifier, "category": category, "question": question, "endpoint": route}
            for identifier, category, question in INPUTS
            for route in ROUTES
        ],
        "planned_requests": 16,
        "required_ledger_at_start": START,
        "cumulative_attempt_stop": STOP,
        "maximum_concurrent_requests": 1,
        "timeout_seconds": 60,
        "maximum_retries": 1,
        "blank_input_maximum_retries": 0,
        "exception_to_stop_policy": "only F-005/F-006 exact known blank-query 502 on either endpoint",
        "use_cache": False,
        "resume": False,
    }


def known_blank_failure(case, status, body):
    if (
        case["case_id"] not in {"F-005", "F-006"}
        or case["question"] not in {"\t\t", "\n\n"}
        or status != 502
        or not isinstance(body, str)
    ):
        return False
    try:
        return json.loads(body) == {"error": {"message": BLANK_ERROR}}
    except ValueError:
        return False


def summarize(directory, config, budget, prior, results, reason):
    ev = load_jsonl(directory / "functionality_http_events.jsonl")
    starts = [r for r in ev if r["event_kind"] == "http_attempt_started"]
    finishes = [r for r in ev if r["event_kind"] == "http_attempt_finished"]
    started = {r["event_id"]: r["cumulative_attempt_number"] for r in starts}
    finished = {r["event_id"] for r in finishes}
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
    attempted = {(r["question_id"], r["endpoint"]) for r in starts}
    recorded = {(r["case_id"], r["endpoint"]) for r in results}
    selected = {(r["case_id"], r["endpoint"]) for r in config["protocol"]["cases"]}
    complete = (
        reason is None
        and reconciled
        and finished == started.keys()
        and attempted == recorded == selected
        and len(results) == 16
    )
    return {
        "phase": "4.2.4",
        "status": "executed_pending_semantic_review" if complete else "stopped_or_incomplete",
        "protocol_sha256": config["protocol_sha256"],
        "planned_cases": 16,
        "attempted_cases": len(attempted),
        "recorded_cases": len(recorded),
        "combined_recorded_cases": 8 + len(recorded),
        "unexecuted_cases": sorted(selected - attempted),
        "attempted_without_result": sorted(attempted - recorded),
        "experiment_reserved_attempts": budget.new_attempts,
        "combined_functionality_attempts": 9 + budget.new_attempts,
        "journal_started_attempts": len(starts),
        "journal_finished_attempts": len(finishes),
        "unmatched_started_attempt_ids": sorted(started.keys() - finished),
        "accounting_reconciled": reconciled,
        "project_wide_cumulative_reserved_attempts": used,
        "remaining_global_budget": GLOBAL_REQUEST_CAP - used,
        "cumulative_attempt_stop": STOP,
        "stop_reason": reason,
        "new_judge_requests": 0,
        "status_counts": dict(sorted(Counter(str(r["status_code"]) for r in results).items())),
        "cases": [
            {
                "case_id": r["case_id"],
                "endpoint": r["endpoint"],
                "status_code": r["status_code"],
                "outcome": r["outcome"],
                "application_success": r["application_success"],
                "parse_status": r["parse_status"],
                "attempts": r["request_attempts"],
                "context_count": len(r["retrieved_contexts"])
                if isinstance(r.get("retrieved_contexts"), list)
                else None,
            }
            for r in results
        ],
    }


async def run(directory, settings, budget, *, transport=None, sleep=asyncio.sleep):
    prior = verify_previous()
    if not isinstance(transport, httpx.MockTransport):
        require(
            directory == DIRECTORY
            and isinstance(budget, PersistentRequestBudget)
            and budget.path == DEFAULT_ATTEMPT_LEDGER.absolute(),
            "Live run requires authoritative workspace",
        )
    check_start(budget, prior, start=START, stop=STOP)
    require(settings.service_identity == TARGET_ID, "Target identity changed")
    require(not any(p.is_symlink() for p in (directory, *directory.parents)), "Unsafe directory")
    with experiment_output_lock(directory):
        check_start(budget, prior, start=START, stop=STOP)
        require(
            not any(p.name != ".experiment.lock" for p in directory.iterdir()),
            "Functionality expansion output already exists",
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
        path = directory / "functionality_results.jsonl"
        for p in (events, raw, path):
            p.touch(mode=0o600, exist_ok=False)
        writer = AppendOnlyJsonl(path)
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
                    client.retry_policy = RetryPolicy(
                        maximum_retries=0 if case["case_id"] in {"F-005", "F-006"} else 1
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
                    known = known_blank_failure(case, response.status_code, response.raw_body_text)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    verify_inputs()
    prior = verify_previous()
    budget = PersistentRequestBudget(DEFAULT_ATTEMPT_LEDGER, STOP)
    if args.dry_run:
        blocker = None
        try:
            check_start(budget, prior, start=START, stop=STOP)
            require(not DIRECTORY.exists(), "Functionality expansion output already exists")
        except ValueError as error:
            blocker = str(error)
        print(
            json.dumps(
                {
                    "protocol": plan(),
                    "protocol_sha256": fingerprint(plan()),
                    "ledger_used": budget.used,
                    "prior_archives_verified": True,
                    "eligible_for_live_run": blocker is None,
                    "blocker": blocker,
                    "new_requests": 0,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return
    check_start(budget, prior, start=START, stop=STOP)
    require(not DIRECTORY.exists(), "Functionality expansion output already exists")
    summary = asyncio.run(run(DIRECTORY, RAGSettings.from_env(), budget))
    print(json.dumps(summary, indent=2, sort_keys=True))
    if summary["status"] != "executed_pending_semantic_review":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
