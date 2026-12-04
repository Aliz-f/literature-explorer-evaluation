"""Phase 4.3: fixed title-targeted retrieval probes, no generation calls."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from collections import Counter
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
from literature_eval.system_analysis import (
    ROOT,
    context_details,
    distribution,
    ratio,
    read_pinned,
    require,
    rows,
    source_index,
)
from literature_eval.system_functionality import (
    BASELINE_REPORT_SHA256,
    FATAL,
    fingerprint,
    verify_inputs,
)
from literature_eval.system_functionality_continuation import (
    TARGET_ID,
    ledger_reservations,
    verify_prior,
)

START = 209
STOP = 259
EXPERIMENT = "phase4.3-document-retrievability-v1"
TRIAL = "trial-01"
DIRECTORY = ROOT / "data/private/experiments/phase4.3/retrievability-v1"
CASE_FILE = "docs/retrievability-filename-title-cases.json"
CONTINUATION_PROTOCOL = "1852f06a9e0c7e673084c6a7eb89e114069962b033c5577da3a7aa13a3223081"
CONTINUATION_PINS = {
    "functionality_config.json": "bf4f807305d6263bfbd0b81246f909985a39b7ad48f3c5cf2d69705a12a0fa3a",
    "functionality_http_events.jsonl": "a311d484cba5a52509f1fab51c9d8b2f22bacf509dc0a0f6b4092446a1359a8f",
    "functionality_raw_responses.jsonl": "28e9512c39bfb36f19abd99d6648ae9bf6957354fb1bbed8872a6298b3302f45",
    "functionality_results.jsonl": "f42d1f1404a47f144d8584c9cf3d16762397d9799577d95b69ece321af282999",
    "functionality_summary.json": "b471fad6aeb135a976f2ca96789c850bca8f207951ed2cc869e5a1c2bab5fda8",
}


def build_cases(dataset: list[dict[str, Any]]) -> list[dict[str, str]]:
    documents: dict[str, str] = {}
    for question in dataset:
        for doc in question["source_documents"]:
            identity, path = doc["document_id"], doc["canonical_pdf_path"]
            require(documents.setdefault(identity, path) == path, "Conflicting document paths")
    require(len(documents) == len(set(documents.values())) == 40, "Expected 40 unique documents")
    cases = []
    for number, (identity, path) in enumerate(
        sorted(documents.items(), key=lambda item: item[1]), start=1
    ):
        match = re.fullmatch(r"\d{3} - (.+)\.pdf", path)
        require(match is not None, "Unexpected canonical filename")
        title = match.group(1)
        cases.append(
            {
                "case_id": f"R-{number:03d}",
                "document_id": identity,
                "canonical_pdf_path": path,
                "question": f'What is the main contribution of the paper "{title}"?',
                "endpoint": "retrieval",
            }
        )
    require(len({case["question"] for case in cases}) == 40, "Duplicate query")
    return cases


def verify_previous(root: Path = ROOT) -> dict[str, int]:
    prior = verify_prior(root)
    artifacts = verify_snapshot(root / "review/phase4.2.2")
    require(set(artifacts) == set(CONTINUATION_PINS), "Unexpected continuation artifacts")
    for name, digest in CONTINUATION_PINS.items():
        require(artifacts[name].sha256 == digest, f"Continuation fingerprint mismatch: {name}")
    config = json.loads(artifacts["functionality_config.json"].data)
    summary = json.loads(artifacts["functionality_summary.json"].data)
    require(
        fingerprint(config["protocol"]) == config["protocol_sha256"] == CONTINUATION_PROTOCOL
        and config["target_service_identity"] == TARGET_ID
        and summary["accounting_reconciled"] is True
        and summary["status"] == "executed_pending_semantic_review"
        and summary["project_wide_cumulative_reserved_attempts"] == START
        and summary["combined_recorded_cases"] == 8
        and summary["combined_reserved_attempts"] == 9
        and summary["unexecuted_cases"] == []
        and summary["unmatched_started_attempt_ids"] == [],
        "Continuation provenance mismatch",
    )
    events = rows(artifacts["functionality_http_events.jsonl"])
    starts = [row for row in events if row["event_kind"] == "http_attempt_started"]
    finishes = [row for row in events if row["event_kind"] == "http_attempt_finished"]
    current = {row["event_id"]: row["cumulative_attempt_number"] for row in starts}
    require(
        len(starts) == len(finishes) == len(current) == 5
        and set(current.values()) == set(range(205, 210))
        and set(current) == {row["event_id"] for row in finishes}
        and not (prior.keys() & current.keys()),
        "Continuation journal mismatch",
    )
    return prior | current


def load_design(root: Path = ROOT):
    dataset = rows(read_pinned(root)["final_evaluation_dataset.jsonl"])
    cases = build_cases(dataset)
    require(
        json.loads((root / CASE_FILE).read_text(encoding="utf-8")) == cases,
        "Frozen query file differs from deterministic design",
    )
    aliases, selected = source_index(dataset)
    artifact = verify_snapshot(root / "review/phase4.1")["baseline_system_analysis.json"]
    require(artifact.sha256 == BASELINE_REPORT_SHA256, "Baseline report fingerprint mismatch")
    report = json.loads(artifact.data)
    baseline = {
        row["document_id"]
        for row in report["document_coverage"]["retrieval"]
        if row["questions_with_source"] > 0
    }
    require(baseline <= selected and len(baseline) == 37, "Baseline coverage mismatch")
    return cases, aliases, baseline


def plan(cases: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "phase": "4.3",
        "experiment_id": EXPERIMENT,
        "trial_id": TRIAL,
        "cases": cases,
        "prior_protocol_sha256": CONTINUATION_PROTOCOL,
        "prior_archive_sha256": CONTINUATION_PINS,
        "required_ledger_at_start": START,
        "cumulative_attempt_stop": STOP,
        "planned_requests": 40,
        "maximum_concurrent_requests": 1,
        "timeout_seconds": 60,
        "maximum_retries": 1,
        "use_cache": False,
        "resume": False,
        "query_design": "uniform canonical filename-derived title; no reference answers",
        "success_measure": "unique exact expected source match in returned retrieval contexts",
    }


def check_start(budget, prior: dict[str, int]) -> None:
    require(
        budget.used == START and budget.maximum_attempts == STOP, "Expected ledger 209 and cap 259"
    )
    require(
        len(prior) == 9 and set(prior.values()) == set(range(201, 210)),
        "Prior reservations incomplete",
    )
    if isinstance(budget, PersistentRequestBudget):
        require(ledger_reservations(budget) == prior, "Ledger IDs differ from archived attempts")


def summarize(directory, config, budget, prior, results, reason, baseline):
    spec = config["protocol"]
    start = spec["required_ledger_at_start"]
    planned = spec["planned_requests"]
    events = load_jsonl(directory / "retrievability_http_events.jsonl")
    starts = [row for row in events if row["event_kind"] == "http_attempt_started"]
    finishes = [row for row in events if row["event_kind"] == "http_attempt_finished"]
    start_ids = {row["event_id"]: row["cumulative_attempt_number"] for row in starts}
    finish_ids = {row["event_id"] for row in finishes}
    used = budget.used
    reconciled = (
        len(starts) == len(start_ids) == budget.new_attempts == used - start
        and len(finishes) == len(finish_ids)
        and finish_ids <= start_ids.keys()
        and not (prior.keys() & start_ids.keys())
        and set(start_ids.values()) == set(range(start + 1, used + 1))
    )
    if isinstance(budget, PersistentRequestBudget):
        reconciled = reconciled and ledger_reservations(budget) == (prior | start_ids)
    attempted = {row["question_id"] for row in starts}
    recorded = {row["case_id"] for row in results}
    selected = {row["case_id"] for row in config["protocol"]["cases"]}
    valid = [row for row in results if row["source_diagnostic"] is not None]
    hits = [row for row in valid if row["source_diagnostic"]["expected_document_hits"] == 1]
    observed = {
        doc for row in valid for doc in row["source_diagnostic"]["matched_selected_document_ids"]
    }
    targeted_hits = {row["document_id"] for row in hits}
    complete = (
        reason is None
        and reconciled
        and finish_ids == start_ids.keys()
        and attempted == recorded == selected
        and len(results) == planned
    )
    return {
        "phase": spec["phase"],
        "status": "executed_pending_review" if complete else "stopped_or_incomplete",
        "protocol_sha256": config["protocol_sha256"],
        "planned_cases": planned,
        "attempted_cases": len(attempted),
        "recorded_cases": len(recorded),
        "valid_retrieval_responses": len(valid),
        "target_source_hits": len(hits),
        "target_source_misses_among_valid": len(valid) - len(hits),
        "target_hit_rate_valid_responses": ratio(len(hits), len(valid)),
        "target_hit_rate_all_planned": ratio(len(hits), planned),
        "first_target_rank_counts": dict(
            sorted(
                Counter(
                    row["source_diagnostic"]["first_expected_source_rank"] for row in hits
                ).items()
            )
        ),
        "mean_reciprocal_rank_valid": ratio(
            sum(1 / row["source_diagnostic"]["first_expected_source_rank"] for row in hits),
            len(valid),
        ),
        "selected_documents_observed_any_query": len(observed),
        "baseline_selected_documents_observed": len(baseline),
        "baseline_unobserved_target_hits": sorted(targeted_hits - baseline),
        "baseline_unobserved_seen_any_query": sorted(observed - baseline),
        "combined_selected_document_coverage": len(observed | baseline),
        "missing_source_chunks": sum(
            row["source_diagnostic"]["missing_source_chunks"] for row in valid
        ),
        "unmatched_source_chunks": sum(
            row["source_diagnostic"]["unmatched_source_chunks"] for row in valid
        ),
        "ambiguous_source_chunks": sum(
            row["source_diagnostic"]["ambiguous_source_chunks"] for row in valid
        ),
        "duplicate_text_excess": sum(
            row["source_diagnostic"]["duplicate_text_excess"] for row in valid
        ),
        "valid_response_chunk_counts": distribution(
            [row["source_diagnostic"]["chunk_count"] for row in valid]
        ),
        "observed_response_latency_seconds": distribution(
            [row["latency_seconds"] for row in results if row["latency_seconds"] is not None]
        ),
        "unexecuted_case_ids": sorted(selected - attempted),
        "attempted_without_result": sorted(attempted - recorded),
        "http_status_counts": dict(
            sorted(Counter(str(row["status_code"]) for row in results).items())
        ),
        "experiment_reserved_attempts": budget.new_attempts,
        "journal_started_attempts": len(starts),
        "journal_finished_attempts": len(finishes),
        "unmatched_started_attempt_ids": sorted(start_ids.keys() - finish_ids),
        "accounting_reconciled": reconciled,
        "project_wide_cumulative_reserved_attempts": used,
        "remaining_global_budget": GLOBAL_REQUEST_CAP - used,
        "cumulative_attempt_stop": spec["cumulative_attempt_stop"],
        "stop_reason": reason,
        "new_judge_requests": 0,
    }


async def run(
    directory: Path,
    settings: RAGSettings,
    budget: CumulativeRequestBudget | PersistentRequestBudget,
    *,
    transport=None,
    sleep=asyncio.sleep,
):
    prior = verify_previous()
    design = load_design()
    return await _run_probes(
        directory,
        settings,
        budget,
        prior,
        design,
        plan(design[0]),
        DIRECTORY,
        transport=transport,
        sleep=sleep,
    )


async def _run_probes(
    directory,
    settings,
    budget,
    prior,
    design,
    spec,
    expected_directory,
    *,
    transport=None,
    sleep=asyncio.sleep,
):
    cases, aliases, baseline = design
    start, stop = spec["required_ledger_at_start"], spec["cumulative_attempt_stop"]
    require(
        spec["cases"] == cases and spec["planned_requests"] == len(cases), "Probe design mismatch"
    )
    from literature_eval.system_consistency import check_start as check_ledger

    if not isinstance(transport, httpx.MockTransport):
        require(
            directory == expected_directory
            and isinstance(budget, PersistentRequestBudget)
            and budget.path == DEFAULT_ATTEMPT_LEDGER.absolute(),
            "Live execution requires fixed workspace and authoritative ledger",
        )
    check_ledger(budget, prior, start=start, stop=stop)
    require(settings.service_identity == TARGET_ID, "Target identity changed")
    require(
        not any(path.is_symlink() for path in (directory, *directory.parents)),
        "Unsafe experiment directory ancestry",
    )
    with experiment_output_lock(directory):
        check_ledger(budget, prior, start=start, stop=stop)
        require(
            not any(path.name != ".experiment.lock" for path in directory.iterdir()),
            "Retrievability output already exists; preserve and reconcile it",
        )
        config = {
            "protocol": spec,
            "protocol_sha256": fingerprint(spec),
            "target_service_identity": settings.service_identity,
        }
        atomic_write(directory / "retrievability_config.json", config)
        events = directory / "retrievability_http_events.jsonl"
        raw = directory / "retrievability_raw_responses.jsonl"
        records = directory / "retrievability_results.jsonl"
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
            experiment_id=spec["experiment_id"],
            trial_id=spec["trial_id"],
            transport=transport,
            sleep=sleep,
        )
        try:
            async with client:
                for case in cases:
                    if budget.used != start + budget.new_attempts:
                        reason = "unexpected_concurrent_reservations"
                        break
                    try:
                        response = await client.request(
                            endpoint="retrieval",
                            question_id=case["case_id"],
                            question=case["question"],
                            logical_test_case_id=case["case_id"],
                            use_cache=False,
                        )
                    except FATAL as error:
                        reason = type(error).__name__
                        break
                    normalized = normalize_endpoint(response)
                    contexts = normalized.get("retrieved_contexts")
                    diagnostic = (
                        context_details(contexts, aliases, {case["document_id"]})
                        if normalized.get("application_success") is True
                        and normalized.get("parse_status") in {"parsed", "parsed_empty"}
                        and isinstance(contexts, list)
                        else None
                    )
                    row = {
                        **case,
                        **normalized,
                        "source_diagnostic": diagnostic,
                        "baseline_document_observed": case["document_id"] in baseline,
                    }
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
            summary = summarize(directory, config, budget, prior, results, reason, baseline)
            atomic_write(directory / "retrievability_summary.json", summary)
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    verify_inputs()
    prior = verify_previous()
    cases, _, _ = load_design()
    budget = PersistentRequestBudget(DEFAULT_ATTEMPT_LEDGER, STOP)
    if args.dry_run:
        blocker = None
        try:
            check_start(budget, prior)
            require(not DIRECTORY.exists(), "Retrievability output already exists")
        except ValueError as error:
            blocker = str(error)
        print(
            json.dumps(
                {
                    "protocol": plan(cases),
                    "protocol_sha256": fingerprint(plan(cases)),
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
    check_start(budget, prior)
    require(not DIRECTORY.exists(), "Retrievability output already exists")
    summary = asyncio.run(run(DIRECTORY, RAGSettings.from_env(), budget))
    print(json.dumps(summary, indent=2, sort_keys=True))
    if summary["status"] != "executed_pending_review":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
