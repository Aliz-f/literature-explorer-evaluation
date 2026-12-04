"""Phase 4.4: two fresh trials of ten fixed frozen questions."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from collections import Counter
from itertools import combinations
from pathlib import Path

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
    _application_validation,
    load_jsonl,
)
from literature_eval.rag_collection import (
    AppendOnlyJsonl,
    atomic_write,
    experiment_output_lock,
    normalize_endpoint,
    parse_generation_response,
    parse_retrieval_response,
)
from literature_eval.system_analysis import (
    ROOT,
    ROUTES,
    context_details,
    distribution,
    normalized_contexts,
    ratio,
    read_pinned,
    require,
    rows,
    source_index,
    source_key,
    unique_index,
)
from literature_eval.system_functionality import FATAL, fingerprint, verify_inputs
from literature_eval.system_functionality_continuation import TARGET_ID, ledger_reservations
from literature_eval.system_retrievability import verify_previous as verify_functionality

START = 249
STOP = 299
EXPERIMENT = "phase4.4-response-consistency-v1"
TRIALS = ("trial-01", "trial-02")
DIRECTORY = ROOT / "data/private/experiments/phase4.4/consistency-v1"
CASE_FILE = "docs/repeatability-initial-cases.json"
PRIOR_PROTOCOL = "8da55b986d68ed90c61854dfba650b94d5c36666caa694220f225ddd166c7283"
PRIOR_PINS = {
    "retrievability_config.json": "da1b43bf0d3c816060293bf824e62e42b88dda541fa56f10c0fb7b9b4df70448",
    "retrievability_http_events.jsonl": "2dfb315d2aacd07f7fe51377b965971021ce8610a2a4a0222401e57c4f91cf55",
    "retrievability_raw_responses.jsonl": "8ff779092328b54392b2cbcf177780c5f39393b0223698042addace091e2983b",
    "retrievability_results.jsonl": "8d32b3f865df15c2c5c34b0bec63ad6ff530fdcc7598cab4a42b9ca61f394e85",
    "retrievability_summary.json": "eee755c43500bb62fdc6f90d6ccacb865037431002205d40111c0f24732d751f",
}
STRATA = (
    ("conceptual", "easy"),
    ("conceptual", "medium"),
    ("paper_specific", "easy"),
    ("paper_specific", "hard"),
    ("comparative", "medium"),
    ("comparative", "hard"),
    ("multi_hop", "medium"),
    ("numerical_technical", "easy"),
    ("numerical_technical", "medium"),
    ("unanswerable", "hard"),
)


def build_cases(dataset):
    cases = []
    for question_type, difficulty in STRATA:
        candidates = sorted(
            (
                q
                for q in dataset
                if q["question_type"] == question_type and q["difficulty"] == difficulty
            ),
            key=lambda q: q["question_id"],
        )
        require(bool(candidates), "Missing selected stratum")
        q = candidates[(len(candidates) - 1) // 2]
        cases.append(
            {key: q[key] for key in ("question_id", "question_type", "difficulty", "question")}
        )
    return sorted(cases, key=lambda row: row["question_id"])


def verify_previous(root: Path = ROOT) -> dict[str, int]:
    prior = verify_functionality(root)
    artifacts = verify_snapshot(root / "review/phase4.3")
    require(set(artifacts) == set(PRIOR_PINS), "Unexpected retrievability artifact set")
    for name, digest in PRIOR_PINS.items():
        require(artifacts[name].sha256 == digest, f"Prior archive mismatch: {name}")
    cfg = json.loads(artifacts["retrievability_config.json"].data)
    summary = json.loads(artifacts["retrievability_summary.json"].data)
    require(
        fingerprint(cfg["protocol"]) == cfg["protocol_sha256"] == PRIOR_PROTOCOL
        and cfg["target_service_identity"] == TARGET_ID
        and summary["accounting_reconciled"] is True
        and summary["status"] == "executed_pending_review"
        and summary["recorded_cases"] == 40
        and summary["project_wide_cumulative_reserved_attempts"] == START
        and summary["unmatched_started_attempt_ids"] == [],
        "Prior retrievability summary mismatch",
    )
    ev = rows(artifacts["retrievability_http_events.jsonl"])
    starts = [r for r in ev if r["event_kind"] == "http_attempt_started"]
    finishes = [r for r in ev if r["event_kind"] == "http_attempt_finished"]
    current = {r["event_id"]: r["cumulative_attempt_number"] for r in starts}
    require(
        len(starts) == len(finishes) == len(current) == 40
        and set(current.values()) == set(range(210, 250))
        and set(current) == {r["event_id"] for r in finishes}
        and not (prior.keys() & current.keys()),
        "Prior journal mismatch",
    )
    return prior | current


def adapt_frozen_response(row, raw, route):
    """Derive modern success status from the pinned historical raw response."""
    require(
        row["endpoint"] == raw["endpoint"] == route
        and row["raw_response_record_reference"] == raw["record_id"]
        and row["cache_key"] == raw["cache_key"]
        and row["status_code"] == raw["response"]["status_code"],
        "Frozen response provenance mismatch",
    )
    body = raw["response"]["body_text"]
    valid = (
        isinstance(body, str)
        and row.get("http_success") is True
        and 200 <= row["status_code"] < 300
        and row.get("parse_status") in {"parsed", "parsed_empty"}
        and row.get("application_success") is not False
        and _application_validation(route, body)["application_success"] is True
    )
    if valid:
        parsed = (
            parse_generation_response(body)
            if route == "generation"
            else parse_retrieval_response(body)
        )
        fields = (
            ("generated_answer", "generation_contexts", "actual_generation_contexts_exposed")
            if route == "generation"
            else ("retrieved_contexts",)
        )
        require(
            parsed["parse_status"] == row["parse_status"]
            and all(parsed.get(field) == row.get(field) for field in fields),
            "Frozen response content differs from raw reparse",
        )
    return {**row, "application_success": bool(valid)}


def load_design(root: Path = ROOT):
    artifacts = read_pinned(root)
    dataset = rows(artifacts["final_evaluation_dataset.jsonl"])
    cases = build_cases(dataset)
    require(
        json.loads((root / CASE_FILE).read_text(encoding="utf-8")) == cases,
        "Frozen consistency case file mismatch",
    )
    return load_selected_baseline(artifacts, dataset, cases)


def load_selected_baseline(artifacts, dataset, cases):
    baseline = unique_index(
        rows(artifacts["rag_collection_results.jsonl"]), lambda r: r["question_id"]
    )
    by_id = unique_index(dataset, lambda r: r["question_id"])
    raw_by_id = unique_index(rows(artifacts["rag_raw_responses.jsonl"]), lambda r: r["record_id"])
    for case in cases:
        qid = case["question_id"]
        require(baseline[qid]["question"] == case["question"], "Baseline question mismatch")
        updated = dict(baseline[qid])
        for route in ROUTES:
            part = updated[route]
            raw = raw_by_id[part["raw_response_record_reference"]]
            require(raw["question_id"] == qid, "Frozen raw question mismatch")
            updated[route] = adapt_frozen_response(part, raw, route)
            require(
                updated[route]["application_success"], f"Selected baseline invalid: {qid}/{route}"
            )
        baseline[qid] = updated
    aliases, _ = source_index(dataset)
    return cases, baseline, by_id, aliases


def plan(cases):
    return {
        "phase": "4.4",
        "experiment_id": EXPERIMENT,
        "trials": list(TRIALS),
        "cases": cases,
        "endpoints": list(ROUTES),
        "dispatch_order": "trial, ascending question ID, generation then retrieval",
        "selection_rule": "lower median question ID in each of ten fixed type/difficulty strata",
        "prior_protocol_sha256": PRIOR_PROTOCOL,
        "prior_archive_sha256": PRIOR_PINS,
        "required_ledger_at_start": START,
        "cumulative_attempt_stop": STOP,
        "planned_requests": 40,
        "maximum_concurrent_requests": 1,
        "maximum_retries": 1,
        "timeout_seconds": 60,
        "use_cache": False,
        "resume": False,
        "metrics": "answer exact whitespace-normalized equality, token-set Jaccard, ordered context text/source equality, context text/source Jaccard, expected source hits, observed latency; claim differences reviewed offline",
    }


def check_start(budget, prior, *, start=START, stop=STOP):
    require(
        budget.used == start and budget.maximum_attempts == stop,
        f"Expected ledger {start} and cap {stop}",
    )
    require(
        len(prior) == start - 200 and set(prior.values()) == set(range(201, start + 1)),
        "Prior reservations incomplete",
    )
    if isinstance(budget, PersistentRequestBudget):
        require(ledger_reservations(budget) == prior, "Ledger IDs differ from archived attempts")


def jaccard(left, right):
    if left is None or right is None:
        return None
    union = left | right
    return len(left & right) / len(union) if union else 1.0


def answer_text(row):
    if row is None or row.get("application_success") is not True:
        return None
    value = row.get("generated_answer")
    return " ".join(value.split()) if isinstance(value, str) else None


def context_view(row, route):
    if row is None or row.get("application_success") is not True:
        return None
    contexts = normalized_contexts(row, route)
    if contexts is None:
        return None
    return [(" ".join(c["text"].split()), source_key(c.get("source_identifier"))) for c in contexts]


def compare(left, right, route):
    a, b = context_view(left, route), context_view(right, route)
    output = {
        "ordered_text_source_equal": a == b if a is not None and b is not None else None,
        "context_text_jaccard": jaccard(
            {t for t, _ in a if t} if a is not None else None,
            {t for t, _ in b if t} if b is not None else None,
        ),
        "source_identifier_jaccard": jaccard(
            {s for _, s in a if s is not None} if a is not None else None,
            {s for _, s in b if s is not None} if b is not None else None,
        ),
    }
    if route == "generation":
        x, y = answer_text(left), answer_text(right)
        output.update(
            {
                "answer_exact_equal": x == y if x is not None and y is not None else None,
                "answer_token_jaccard": jaccard(
                    set(re.findall(r"\w+", x.casefold())) if x is not None else None,
                    set(re.findall(r"\w+", y.casefold())) if y is not None else None,
                ),
            }
        )
    return output


def observations(cases, baseline, records, by_id, aliases, *, trials=TRIALS):
    index = unique_index(records, lambda r: (r["trial_id"], r["question_id"], r["endpoint"]))
    result = []
    for case in cases:
        qid = case["question_id"]
        expected = (
            set(by_id[qid]["source_document_ids"])
            if case["question_type"] != "unanswerable"
            else set()
        )
        for route in ROUTES:
            versions = {
                "baseline": baseline[qid][route],
                **{t: index.get((t, qid, route)) for t in trials},
            }
            details = {}
            for trial, row in versions.items():
                contexts = (
                    normalized_contexts(row, route)
                    if row is not None and row.get("application_success") is True
                    else None
                )
                details[trial] = {
                    "status_code": row.get("status_code") if row is not None else None,
                    "application_success": row.get("application_success")
                    if row is not None
                    else None,
                    "raw_response_record_reference": row.get("raw_response_record_reference")
                    if row is not None
                    else None,
                    "latency_seconds": row.get("latency_seconds") if row is not None else None,
                    "answer": answer_text(row) if route == "generation" else None,
                    "source_diagnostic": context_details(contexts, aliases, expected)
                    if contexts is not None
                    else None,
                }
            pairs = {}
            for left, right in combinations(versions, 2):
                pairs[f"{left}__{right}"] = compare(versions[left], versions[right], route)
            result.append({**case, "endpoint": route, "versions": details, "comparisons": pairs})
    return result


def comparison_metrics(comparisons):
    metrics = {}
    for route in ROUTES:
        metrics[route] = {}
        for pair in comparisons[0]["comparisons"]:
            selected = [r["comparisons"][pair] for r in comparisons if r["endpoint"] == route]
            metrics[route][pair] = {}
            for key in selected[0]:
                values = [r[key] for r in selected if r[key] is not None]
                metrics[route][pair][key] = {
                    "comparable": len(values),
                    "mean": ratio(sum(values), len(values)),
                    **({"equal_count": sum(values)} if key.endswith("_equal") else {}),
                }
    return metrics


def summarize(
    directory,
    spec,
    budget,
    prior,
    records,
    reason,
    comparisons,
    *,
    trials=TRIALS,
    artifact_prefix="consistency",
):
    start = spec["required_ledger_at_start"]
    ev = load_jsonl(directory / f"{artifact_prefix}_http_events.jsonl")
    starts = [r for r in ev if r["event_kind"] == "http_attempt_started"]
    finishes = [r for r in ev if r["event_kind"] == "http_attempt_finished"]
    start_ids = {r["event_id"]: r["cumulative_attempt_number"] for r in starts}
    finish_ids = {r["event_id"] for r in finishes}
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

    def identity(r):
        return r["trial_id"], r["question_id"], r["endpoint"]

    planned = {
        (t, c["question_id"], route) for t in trials for c in spec["cases"] for route in ROUTES
    }
    attempted = {identity(r) for r in starts}
    recorded = {identity(r) for r in records}
    complete = (
        reason is None
        and reconciled
        and finish_ids == start_ids.keys()
        and attempted == recorded == planned
        and len(records) == spec["planned_requests"]
    )
    metrics = comparison_metrics(comparisons)
    return {
        "phase": spec["phase"],
        "status": "executed_pending_review" if complete else "stopped_or_incomplete",
        "protocol_sha256": fingerprint(spec),
        "planned_cases": spec["planned_requests"],
        "attempted_cases": len(attempted),
        "recorded_cases": len(recorded),
        "unexecuted_cases": sorted(planned - attempted),
        "attempted_without_result": sorted(attempted - recorded),
        "http_status_counts": dict(sorted(Counter(str(r["status_code"]) for r in records).items())),
        "application_success_by_route": {
            route: sum(r["application_success"] is True for r in records if r["endpoint"] == route)
            for route in ROUTES
        },
        "comparisons": metrics,
        "new_latency_seconds_by_route": {
            route: distribution(
                [
                    r["latency_seconds"]
                    for r in records
                    if r["endpoint"] == route and r["latency_seconds"] is not None
                ]
            )
            for route in ROUTES
        },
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
    return await _run_trials(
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


async def _run_trials(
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
    trials=TRIALS,
    artifact_prefix="consistency",
    query_field="question",
):
    cases, baseline, by_id, aliases = design
    start, stop = spec["required_ledger_at_start"], spec["cumulative_attempt_stop"]
    query_fields = (
        {trial: query_field for trial in trials}
        if isinstance(query_field, str)
        else dict(query_field)
    )
    require(
        spec["cases"] == cases
        and spec["trials"] == list(trials)
        and spec["endpoints"] == list(ROUTES)
        and spec["planned_requests"] == len(cases) * len(trials) * len(ROUTES)
        and len(trials) == len(set(trials)) > 0
        and "baseline" not in trials
        and set(query_fields) == set(trials)
        and all(
            isinstance(field, str)
            and all(isinstance(c.get(field), str) and c[field].strip() for c in cases)
            for field in query_fields.values()
        ),
        "Trial design mismatch",
    )
    if not isinstance(transport, httpx.MockTransport):
        require(
            directory == expected_directory
            and isinstance(budget, PersistentRequestBudget)
            and budget.path == DEFAULT_ATTEMPT_LEDGER.absolute(),
            "Live run requires authoritative workspace",
        )
    check_start(budget, prior, start=start, stop=stop)
    require(settings.service_identity == TARGET_ID, "Target identity changed")
    require(not any(p.is_symlink() for p in (directory, *directory.parents)), "Unsafe directory")
    with experiment_output_lock(directory):
        check_start(budget, prior, start=start, stop=stop)
        require(
            not any(p.name != ".experiment.lock" for p in directory.iterdir()),
            "Consistency output already exists",
        )
        atomic_write(
            directory / f"{artifact_prefix}_config.json",
            {
                "protocol": spec,
                "protocol_sha256": fingerprint(spec),
                "target_service_identity": settings.service_identity,
            },
        )
        events = directory / f"{artifact_prefix}_http_events.jsonl"
        raw = directory / f"{artifact_prefix}_raw_responses.jsonl"
        path = directory / f"{artifact_prefix}_results.jsonl"
        for p in (events, raw, path):
            p.touch(mode=0o600, exist_ok=False)
        writer = AppendOnlyJsonl(path)
        records = []
        reason = None
        try:
            for trial in trials:
                client = LiteratureExplorerClient(
                    settings,
                    ResponseCache(directory / ".rag_response_cache"),
                    budget,
                    dataset_fingerprint=fingerprint(spec),
                    maximum_concurrent_requests=1,
                    timeout_seconds=60,
                    retry_policy=RetryPolicy(maximum_retries=1),
                    event_journal=RequestEventJournal(events),
                    raw_recorder=AppendOnlyJsonl(raw).append,
                    experiment_id=spec["experiment_id"],
                    trial_id=trial,
                    transport=transport,
                    sleep=sleep,
                )
                async with client:
                    for case in cases:
                        for route in ROUTES:
                            if budget.used != start + budget.new_attempts:
                                reason = "unexpected_concurrent_reservations"
                                break
                            try:
                                response = await client.request(
                                    endpoint=route,
                                    question_id=case["question_id"],
                                    question=case[query_fields[trial]],
                                    logical_test_case_id=case["question_id"],
                                    use_cache=False,
                                )
                            except FATAL as error:
                                reason = type(error).__name__
                                break
                            row = {**case, **normalize_endpoint(response), "trial_id": trial}
                            writer.append(row)
                            records.append(row)
                            status = response.status_code
                            if (
                                status is None
                                or status in {408, 425, 429}
                                or status >= 500
                                or response.error_type == "RetryDelayExceeded"
                            ):
                                reason = "unresolved_transient_or_server_failure"
                                break
                        if reason:
                            break
                if reason:
                    break
        except asyncio.CancelledError:
            reason = "interrupted"
            raise
        except Exception as error:
            reason = type(error).__name__
            raise
        finally:
            comparisons = observations(cases, baseline, records, by_id, aliases, trials=trials)
            atomic_write(directory / f"{artifact_prefix}_comparisons.json", comparisons)
            summary = summarize(
                directory,
                spec,
                budget,
                prior,
                records,
                reason,
                comparisons,
                trials=trials,
                artifact_prefix=artifact_prefix,
            )
            atomic_write(directory / f"{artifact_prefix}_summary.json", summary)
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    verify_inputs()
    prior = verify_previous()
    cases, _, _, _ = load_design()
    budget = PersistentRequestBudget(DEFAULT_ATTEMPT_LEDGER, STOP)
    if args.dry_run:
        blocker = None
        try:
            check_start(budget, prior)
            require(not DIRECTORY.exists(), "Consistency output already exists")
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
    require(not DIRECTORY.exists(), "Consistency output already exists")
    summary = asyncio.run(run(DIRECTORY, RAGSettings.from_env(), budget))
    print(json.dumps(summary, indent=2, sort_keys=True))
    if summary["status"] != "executed_pending_review":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
