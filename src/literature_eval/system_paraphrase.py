"""Phase 4.5: paired black-box paraphrase experiment on the frozen consistency cohort."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from pathlib import Path

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.config import RAGSettings
from literature_eval.rag_client import (
    DEFAULT_ATTEMPT_LEDGER,
    PersistentRequestBudget,
    ResponseCache,
    request_payload,
)
from literature_eval.rag_collection import atomic_write
from literature_eval.system_analysis import (
    ROOT,
    ROUTES,
    context_details,
    distribution,
    ratio,
    read_pinned,
    require,
    rows,
    unique_index,
)
from literature_eval.system_consistency import (
    _run_trials,
    adapt_frozen_response,
    build_cases,
    check_start,
    load_selected_baseline,
)
from literature_eval.system_consistency_expansion import build_expansion, verify_pins
from literature_eval.system_functionality import fingerprint, verify_inputs
from literature_eval.system_functionality_continuation import TARGET_ID
from literature_eval.system_retrievability_expansion import EXPERIMENT as RETRIEVAL_EXPERIMENT
from literature_eval.system_retrievability_expansion import (
    combined_report,
    load_expansion,
    original_records,
)
from literature_eval.system_retrievability_expansion import plan as retrieval_plan
from literature_eval.system_retrievability_expansion import verify_previous as verify_earlier

START = 465
STOP = 545
EXPERIMENT = "phase4.5-paraphrase-v1"
TRIALS = ("paraphrase-01",)
DIRECTORY = ROOT / "data/private/experiments/phase4.5/paraphrase-v1"
CASE_FILE = "docs/phase4-paraphrase-cases.json"
CASE_SHA256 = "c62b505cee963952da1e1c11de8512d2e00cc84fcdf489b90ae1c7242722cf7f"
PRIOR_PROTOCOL = "3be892750fb2d20ce75a2bf9e2adf68a56b88077dbf05c7cf203ccf8aa3f539c"
PREFIX = "expansion_retrievability_"
PRIOR_PINS = {
    "expansion_retrievability_combined_summary.json": "d99bed9a6d78b43844fafe5a8d95e8be58cdaef5fbc6843778d10465f1689ab1",
    "expansion_retrievability_config.json": "3aad855f12316c456ab1e8784c1655dc91ea14d9ca9cf36e4993ad15f62ad445",
    "expansion_retrievability_http_events.jsonl": "fc923ba687421aebcc3ec9f5cbaf1cd9694468796f20cf8e0f1af91fd03fb246",
    "expansion_retrievability_raw_responses.jsonl": "79aa636330d12cfb444828299e6e62019ab8a1cc0a5a268e6f7b27672022cf68",
    "expansion_retrievability_results.jsonl": "fff244b2792ef972cda228396164f6838ab881a3e5b214b4e916e9c84d8faaec",
    "expansion_retrievability_summary.json": "686346fbf2a1249062ec8e0e2aee1655b825c49355d11d437fa5e302f61ea76c",
}
REPEAT_SUMMARY_PIN = "8b756fa6e596aab480c7dfa27a61b190080b5ae4e0368cab901f8fb7919cb3d3"


def verify_previous(root: Path = ROOT):
    earlier = verify_earlier(root)
    artifacts = verify_pins(root, "review/phase4.3.2", PRIOR_PINS)
    cases, aliases, baseline = load_expansion(root)
    config = json.loads(artifacts[PREFIX + "config.json"].data)
    summary = json.loads(artifacts[PREFIX + "summary.json"].data)
    require(
        config["protocol"] == retrieval_plan(cases)
        and fingerprint(config["protocol"]) == config["protocol_sha256"] == PRIOR_PROTOCOL
        and config["target_service_identity"] == TARGET_ID
        and summary["protocol_sha256"] == PRIOR_PROTOCOL
        and summary["status"] == "executed_pending_review"
        and summary["accounting_reconciled"] is True
        and summary["recorded_cases"] == summary["attempted_cases"] == 80
        and summary["experiment_reserved_attempts"] == 80
        and summary["project_wide_cumulative_reserved_attempts"] == START
        and summary["unmatched_started_attempt_ids"] == [],
        "Prior supplementary retrievability protocol or accounting mismatch",
    )
    journal = rows(artifacts[PREFIX + "http_events.jsonl"])
    starts = [r for r in journal if r["event_kind"] == "http_attempt_started"]
    finishes = unique_index(
        [r for r in journal if r["event_kind"] == "http_attempt_finished"],
        lambda r: r["event_id"],
    )
    reservations = unique_index(starts, lambda r: r["event_id"])
    current = {i: row["cumulative_attempt_number"] for i, row in reservations.items()}
    raw = unique_index(rows(artifacts[PREFIX + "raw_responses.jsonl"]), lambda r: r["record_id"])
    records = rows(artifacts[PREFIX + "results.jsonl"])
    index = unique_index(records, lambda r: r["case_id"])
    require(
        len(journal) == 160
        and len(starts) == len(finishes) == len(current) == len(raw) == len(index) == 80
        and current.keys() == finishes.keys()
        and set(current.values()) == set(range(386, START + 1))
        and not (earlier.keys() & current.keys())
        and set(index) == {c["case_id"] for c in cases},
        "Prior retrieval archive journal or coverage mismatch",
    )
    seen_raw = set()
    for number, (start, case) in enumerate(zip(starts, cases, strict=True), start=386):
        end = finishes[start["event_id"]]
        response = raw[start["raw_response_record_id"]]
        row = index[case["case_id"]]
        payload = request_payload("retrieval", case["question"])
        expected_cache = ResponseCache.key(
            PRIOR_PROTOCOL,
            "retrieval",
            case["question"],
            payload,
            experiment_id=RETRIEVAL_EXPERIMENT,
            logical_test_case_id=case["case_id"],
            trial_id="trial-01",
            target_service_identity=TARGET_ID,
        )
        provenance = response["provenance"]
        require(
            start["cumulative_attempt_number"] == number
            and all(row.get(k) == v for k, v in case.items())
            and start["question_id"]
            == end["question_id"]
            == response["question_id"]
            == case["case_id"]
            and start["endpoint"] == end["endpoint"] == response["endpoint"] == "retrieval"
            and start["logical_test_case_id"]
            == end["logical_test_case_id"]
            == provenance["logical_test_case_id"]
            == case["case_id"]
            and start["experiment_id"]
            == end["experiment_id"]
            == provenance["experiment_id"]
            == RETRIEVAL_EXPERIMENT
            and start["trial_id"] == end["trial_id"] == provenance["trial_id"] == "trial-01"
            and start["target_service_identity"]
            == end["target_service_identity"]
            == provenance["target_service_identity"]
            == TARGET_ID
            and start["retry_index"] == end["retry_index"] == response["retry_index"] == 0
            and response["record_id"] not in seen_raw
            and end["raw_response_record_id"]
            == response["record_id"]
            == row["raw_response_record_reference"]
            and start["cache_key"]
            == end["cache_key"]
            == response["cache_key"]
            == row["cache_key"]
            == expected_cache
            and start["request_payload_sha256"]
            == end["request_payload_sha256"]
            == fingerprint(payload)
            and response["request"]["payload"] == payload
            and response["request"]["route"] == "/v1/context"
            and response["request"]["method"] == "POST"
            and start["request_started_at"]
            == end["request_started_at"]
            == response["request"]["started_at"]
            and end["request_finished_at"] == response["request"]["finished_at"]
            and end["status_code"]
            == row["status_code"]
            == response["response"]["status_code"]
            == 200
            and row["cache_hit"] is False
            and row["request_attempts"] == 1
            and adapt_frozen_response(row, response, "retrieval")["application_success"] is True
            and row["source_diagnostic"]
            == context_details(row["retrieved_contexts"], aliases, {case["document_id"]})
            and row["baseline_document_observed"] == (case["document_id"] in baseline),
            f"Prior supplementary retrieval provenance mismatch: {case['case_id']}",
        )
        seen_raw.add(response["record_id"])
    require(seen_raw == raw.keys(), "Unreferenced supplementary raw responses")
    combined = combined_report(original_records(root), records, baseline)
    combined.update(
        {
            "execution_status": summary["status"],
            "supplementary_protocol_sha256": PRIOR_PROTOCOL,
            "project_wide_cumulative_reserved_attempts": START,
            "new_judge_requests": 0,
        }
    )
    require(
        combined == json.loads(artifacts[PREFIX + "combined_summary.json"].data),
        "Combined retrievability recalculation differs from archive",
    )
    return earlier | current


def load_design(root: Path = ROOT):
    artifacts = read_pinned(root)
    dataset = rows(artifacts["final_evaluation_dataset.jsonl"])
    selected = sorted(
        build_cases(dataset) + build_expansion(dataset), key=lambda q: q["question_id"]
    )
    data = (root / CASE_FILE).read_bytes()
    require(hashlib.sha256(data).hexdigest() == CASE_SHA256, "Paraphrase case file changed")
    cases = json.loads(data)
    require(len(cases) == len(selected) == 30, "Paraphrase coverage mismatch")
    original_questions = {q["question"] for q in dataset}
    for case, original in zip(cases, selected, strict=True):
        require(
            set(case) == set(original) | {"paraphrase"}
            and all(case[k] == v for k, v in original.items())
            and isinstance(case["paraphrase"], str)
            and bool(case["paraphrase"].strip())
            and case["paraphrase"] not in original_questions,
            "Invalid paraphrase question identity or unchanged wording",
        )
    require(len({c["paraphrase"] for c in cases}) == 30, "Duplicate paraphrase")
    return load_selected_baseline(artifacts, dataset, cases)


def plan(cases):
    return {
        "phase": "4.5",
        "experiment_id": EXPERIMENT,
        "trials": list(TRIALS),
        "endpoints": list(ROUTES),
        "cases": cases,
        "case_file_sha256": CASE_SHA256,
        "dispatch_order": "ascending question ID, generation then retrieval",
        "dispatched_query_field": "paraphrase",
        "selection_rule": "reuse the 30-question Phase 4.4 quota cohort; no outcome selection",
        "prior_protocol_sha256": PRIOR_PROTOCOL,
        "prior_archive_sha256": PRIOR_PINS,
        "ordinary_repeat_summary_sha256": REPEAT_SUMMARY_PIN,
        "required_ledger_at_start": START,
        "cumulative_attempt_stop": STOP,
        "planned_requests": 60,
        "maximum_concurrent_requests": 1,
        "maximum_retries": 1,
        "timeout_seconds": 60,
        "use_cache": False,
        "resume": False,
        "metrics": (
            "paired lexical answer/context metrics, source overlap, expected source hits/ranks, "
            "observed latency; reference-based semantic inspection offline, no judge calls"
        ),
    }


def paired_metrics(comparisons):
    """Report source transitions only where both contexts are observable and expected."""
    result = {}
    for route in ROUTES:
        items = [r for r in comparisons if r["endpoint"] == route]
        paired = []
        latency = []
        for row in items:
            a = row["versions"]["baseline"]
            b = row["versions"][TRIALS[0]]
            left, right = a["source_diagnostic"], b["source_diagnostic"]
            if left is not None and right is not None and left["expected_document_count"] > 0:
                require(
                    left["expected_document_count"] == right["expected_document_count"],
                    "Expected source scope changed",
                )
                paired.append((left, right))
            if (
                a["application_success"] is True
                and b["application_success"] is True
                and a["latency_seconds"] is not None
                and b["latency_seconds"] is not None
            ):
                latency.append(b["latency_seconds"] - a["latency_seconds"])
        transitions = {"both_hit": 0, "baseline_only": 0, "paraphrase_only": 0, "neither_hit": 0}
        for a, b in paired:
            before, after = bool(a["expected_document_hits"]), bool(b["expected_document_hits"])
            if before and after:
                key = "both_hit"
            elif before:
                key = "baseline_only"
            elif after:
                key = "paraphrase_only"
            else:
                key = "neither_hit"
            transitions[key] += 1
        result[route] = {
            "planned_pairs": len(items),
            "answerable_pairs": sum(r["question_type"] != "unanswerable" for r in items),
            "comparable_expected_source_pairs": len(paired),
            "any_expected_source_transitions": transitions,
            "baseline_any_hit_rate": ratio(
                sum(a["expected_document_hits"] > 0 for a, _ in paired), len(paired)
            ),
            "paraphrase_any_hit_rate": ratio(
                sum(b["expected_document_hits"] > 0 for _, b in paired), len(paired)
            ),
            "baseline_all_hit_rate": ratio(
                sum(a["expected_document_hits"] == a["expected_document_count"] for a, _ in paired),
                len(paired),
            ),
            "paraphrase_all_hit_rate": ratio(
                sum(b["expected_document_hits"] == b["expected_document_count"] for _, b in paired),
                len(paired),
            ),
            "baseline_mrr": ratio(
                sum(
                    1 / a["first_expected_source_rank"]
                    for a, _ in paired
                    if a["first_expected_source_rank"] is not None
                ),
                len(paired),
            ),
            "paraphrase_mrr": ratio(
                sum(
                    1 / b["first_expected_source_rank"]
                    for _, b in paired
                    if b["first_expected_source_rank"] is not None
                ),
                len(paired),
            ),
            "paired_observed_latency_delta_seconds": distribution(latency),
        }
    return result


def repeat_metrics(root: Path = ROOT):
    artifact = verify_snapshot(root / "review/phase4.4.4")[
        "expansion_consistency_combined_summary.json"
    ]
    require(artifact.sha256 == REPEAT_SUMMARY_PIN, "Same-wording comparison archive changed")
    summary = json.loads(artifact.data)
    require(summary["question_count"] == 30, "Same-wording cohort changed")
    return summary["combined_metrics"]


async def run(directory, settings, budget, *, transport=None, sleep=asyncio.sleep):
    prior = verify_previous()
    design = load_design()
    ordinary = repeat_metrics()
    summary = await _run_trials(
        directory,
        settings,
        budget,
        prior,
        design,
        plan(design[0]),
        DIRECTORY,
        transport=transport,
        sleep=sleep,
        trials=TRIALS,
        artifact_prefix="paraphrase",
        query_field="paraphrase",
    )
    comparisons = json.loads((directory / "paraphrase_comparisons.json").read_text())
    atomic_write(
        directory / "paraphrase_paired_summary.json",
        {
            "phase": "4.5",
            "execution_status": summary["status"],
            "protocol_sha256": summary["protocol_sha256"],
            "paired_metrics": paired_metrics(comparisons),
            "paraphrase_comparisons": summary["comparisons"],
            "ordinary_repeat_comparisons": ordinary,
            "ordinary_repeat_summary_sha256": REPEAT_SUMMARY_PIN,
            "semantic_review_status": "pending_reference_review",
            "new_judge_requests": 0,
        },
    )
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
    repeat_metrics()
    budget = PersistentRequestBudget(DEFAULT_ATTEMPT_LEDGER, STOP)
    if args.dry_run:
        blocker = None
        try:
            check_start(budget, prior, start=START, stop=STOP)
            require(not DIRECTORY.exists(), "Paraphrase output already exists")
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
    check_start(budget, prior, start=START, stop=STOP)
    require(not DIRECTORY.exists(), "Paraphrase output already exists")
    summary = asyncio.run(run(DIRECTORY, RAGSettings.from_env(), budget))
    print(json.dumps(summary, indent=2, sort_keys=True))
    print((DIRECTORY / "paraphrase_paired_summary.json").read_text())
    if summary["status"] != "executed_pending_review":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
