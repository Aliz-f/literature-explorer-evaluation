"""Phase 4.7: source-explicit variants of 20 frozen questions."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
from pathlib import Path

from literature_eval.config import RAGSettings
from literature_eval.archive_approval import load_approved_archive, verify_trial_archive
from literature_eval.rag_client import (
    DEFAULT_ATTEMPT_LEDGER,
    GLOBAL_REQUEST_CAP,
    PersistentRequestBudget,
)
from literature_eval.rag_collection import atomic_write
from literature_eval.system_analysis import (
    ROOT,
    ROUTES,
    distribution,
    ratio,
    read_pinned,
    require,
    rows,
    unique_index,
)
from literature_eval.system_consistency import _run_trials, check_start, load_selected_baseline
from literature_eval.system_consistency_expansion import build_expansion
from literature_eval.system_functionality import fingerprint, verify_inputs
from literature_eval.system_multilingual import (
    QUERY_FIELDS as MULTILINGUAL_QUERY_FIELDS,
)
from literature_eval.system_multilingual import (
    load_design as load_multilingual_design,
)
from literature_eval.system_multilingual import (
    plan as multilingual_plan,
)
from literature_eval.system_multilingual import (
    verify_previous as verify_pre_multilingual,
)

EXPERIMENT = "phase4.7-source-explicit-v1"
TRIALS = ("source-explicit-01",)
DIRECTORY = ROOT / "data/private/experiments/phase4.7/source-explicit-v1"
CASE_FILE = "docs/phase4-source-explicit-cases.json"
CASE_SHA256 = "41cd4c0095e098248ad9c75000620c2863e5c1b3e5b0000972ee9a4f721e64eb"
MANDATORY_IDS = {"Q-053", "Q-060", "Q-063", "Q-082", "Q-083", "Q-089", "Q-090"}


def _numbers(text: str) -> list[str]:
    return re.findall(r"\d+(?:\.\d+)?", text)


def selected_questions(dataset):
    by_id = unique_index(dataset, lambda row: row["question_id"])
    expansion = build_expansion(dataset)
    fillers = [row["question_id"] for row in expansion if row["question_id"] not in MANDATORY_IDS][
        :13
    ]
    ids = sorted(MANDATORY_IDS | set(fillers))
    require(len(ids) == 20, "Source-explicit selection coverage mismatch")
    return [
        {key: by_id[qid][key] for key in ("question_id", "question_type", "difficulty", "question")}
        for qid in ids
    ]


def load_design(root: Path = ROOT):
    artifacts = read_pinned(root)
    dataset = rows(artifacts["final_evaluation_dataset.jsonl"])
    by_id = unique_index(dataset, lambda row: row["question_id"])
    selected = selected_questions(dataset)
    data = (root / CASE_FILE).read_bytes()
    require(hashlib.sha256(data).hexdigest() == CASE_SHA256, "Source-explicit case file changed")
    cases = json.loads(data)
    require(len(cases) == len(selected) == 20, "Source-explicit coverage mismatch")
    for case, original in zip(cases, selected, strict=True):
        expected_titles = list(
            dict.fromkeys(
                item["paper_title"] for item in by_id[case["question_id"]]["supporting_evidence"]
            )
        )
        require(
            set(case) == set(original) | {"source_titles", "source_explicit"}
            and all(case[key] == value for key, value in original.items())
            and case["source_titles"] == expected_titles
            and all(title in case["source_explicit"] for title in expected_titles)
            and case["source_explicit"] != case["question"]
            and _numbers(case["source_explicit"]) == _numbers(case["question"])
            and by_id[case["question_id"]]["question_type"] != "unanswerable",
            f"Invalid source-explicit case: {case.get('question_id')}",
        )
    require(MANDATORY_IDS <= {case["question_id"] for case in cases}, "Mandatory cases missing")
    return load_selected_baseline(artifacts, dataset, cases)


def verify_previous(root: Path = ROOT):
    prior = verify_pre_multilingual(root)
    design = load_multilingual_design(root)
    spec = multilingual_plan(design[0])
    artifacts, approval = load_approved_archive(root, "4.6")
    reservations, summary, _ = verify_trial_archive(
        artifacts,
        prior,
        spec,
        design[0],
        prefix="multilingual",
        query_fields=MULTILINGUAL_QUERY_FIELDS,
        expected_start=525,
    )
    require(
        summary["experiment_reserved_attempts"] <= 100
        and summary["project_wide_cumulative_reserved_attempts"] <= 625,
        "Phase 4.6 experiment bounds changed",
    )
    return reservations, summary["project_wide_cumulative_reserved_attempts"], approval


def plan(cases, start, approval):
    stop = start + 50
    require(stop <= GLOBAL_REQUEST_CAP, "Source-explicit bound exceeds project safeguard")
    return {
        "phase": "4.7",
        "experiment_id": EXPERIMENT,
        "trials": list(TRIALS),
        "endpoints": list(ROUTES),
        "cases": cases,
        "case_file_sha256": CASE_SHA256,
        "dispatch_order": "ascending question ID, generation then retrieval",
        "dispatched_query_field": "source_explicit",
        "selection_rule": (
            "seven predeclared IDs plus the lowest 13 non-mandatory IDs from the deterministic "
            "Phase 4.6 cohort; all cases must have answer-bearing expected papers"
        ),
        "mandatory_question_ids": sorted(MANDATORY_IDS),
        "required_ledger_at_start": start,
        "cumulative_attempt_stop": stop,
        "planned_requests": 40,
        "maximum_concurrent_requests": 1,
        "maximum_retries": 1,
        "timeout_seconds": 60,
        "use_cache": False,
        "resume": False,
        "metrics": (
            "frozen-baseline paired lexical answer/context comparisons, expected-source hits/ranks, "
            "source overlap and observed latency; no judges"
        ),
        "prior_archive_approval": {
            "phase": approval["phase"],
            "manifest_sha256": approval["manifest_sha256"],
            "artifact_sha256": approval["artifact_sha256"],
        },
    }


def source_explicit_report(comparisons, summary):
    source_pairs = {route: [] for route in ROUTES}
    latency = {route: [] for route in ROUTES}
    for row in comparisons:
        route = row["endpoint"]
        left = row["versions"]["baseline"]
        right = row["versions"][TRIALS[0]]
        if left["source_diagnostic"] is not None and right["source_diagnostic"] is not None:
            source_pairs[route].append((left["source_diagnostic"], right["source_diagnostic"]))
        if left["latency_seconds"] is not None and right["latency_seconds"] is not None:
            latency[route].append(right["latency_seconds"] - left["latency_seconds"])
    paired = {}
    for route in ROUTES:
        pairs = source_pairs[route]
        paired[route] = {
            "planned_pairs": 20,
            "comparable_expected_source_pairs": len(pairs),
            "baseline_any_source_hit_rate": ratio(
                sum(left["expected_document_hits"] > 0 for left, _ in pairs), len(pairs)
            ),
            "source_explicit_any_source_hit_rate": ratio(
                sum(right["expected_document_hits"] > 0 for _, right in pairs), len(pairs)
            ),
            "baseline_all_source_hit_rate": ratio(
                sum(
                    left["expected_document_hits"] == left["expected_document_count"]
                    for left, _ in pairs
                ),
                len(pairs),
            ),
            "source_explicit_all_source_hit_rate": ratio(
                sum(
                    right["expected_document_hits"] == right["expected_document_count"]
                    for _, right in pairs
                ),
                len(pairs),
            ),
            "paired_observed_latency_delta_seconds": distribution(latency[route]),
        }
    return {
        "phase": "4.7",
        "execution_status": summary["status"],
        "protocol_sha256": summary["protocol_sha256"],
        "experiment_denominator": {"questions": 20, "endpoints": 2, "planned_requests": 40},
        "paired_metrics": paired,
        "baseline_comparisons": summary["comparisons"],
        "missing_responses": summary["unexecuted_cases"] + summary["attempted_without_result"],
        "causal_limitation": (
            "Source naming is a wording intervention; observed differences do not prove why retrieval or answers changed."
        ),
        "new_judge_requests": 0,
    }


async def run(directory, settings, budget, *, transport=None, sleep=asyncio.sleep):
    prior, start, approval = verify_previous()
    design = load_design()
    spec = plan(design[0], start, approval)
    summary = await _run_trials(
        directory,
        settings,
        budget,
        prior,
        design,
        spec,
        DIRECTORY,
        transport=transport,
        sleep=sleep,
        trials=TRIALS,
        artifact_prefix="source_explicit",
        query_field="source_explicit",
    )
    comparisons = json.loads((directory / "source_explicit_comparisons.json").read_text())
    atomic_write(
        directory / "source_explicit_paired_summary.json",
        source_explicit_report(comparisons, summary),
    )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    verify_inputs()
    prior, start, approval = verify_previous()
    cases, _, _, _ = load_design()
    spec = plan(cases, start, approval)
    stop = spec["cumulative_attempt_stop"]
    budget = PersistentRequestBudget(DEFAULT_ATTEMPT_LEDGER, stop)
    if args.dry_run:
        blocker = None
        try:
            check_start(budget, prior, start=start, stop=stop)
            require(not DIRECTORY.exists(), "Source-explicit output already exists")
        except ValueError as error:
            blocker = str(error)
        print(
            json.dumps(
                {
                    "protocol": spec,
                    "protocol_sha256": fingerprint(spec),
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
    check_start(budget, prior, start=start, stop=stop)
    require(not DIRECTORY.exists(), "Source-explicit output already exists")
    summary = asyncio.run(run(DIRECTORY, RAGSettings.from_env(), budget))
    print(json.dumps(summary, indent=2, sort_keys=True))
    print((DIRECTORY / "source_explicit_paired_summary.json").read_text())
    if summary["status"] != "executed_pending_review":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
