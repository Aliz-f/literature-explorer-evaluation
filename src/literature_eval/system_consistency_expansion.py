"""Supplementary Phase 4.4: 20 additional questions; no repeat of the initial ten."""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.config import RAGSettings
from literature_eval.rag_client import DEFAULT_ATTEMPT_LEDGER, PersistentRequestBudget
from literature_eval.rag_collection import atomic_write
from literature_eval.system_analysis import ROOT, ROUTES, read_pinned, require, rows
from literature_eval.system_consistency import (
    TRIALS,
    _run_trials,
    build_cases,
    check_start,
    comparison_metrics,
    load_design,
    load_selected_baseline,
    verify_previous,
)
from literature_eval.system_consistency_reanalysis import PROTOCOL, correct, verify_run
from literature_eval.system_functionality import fingerprint, verify_inputs

START = 289
STOP = 389
EXPERIMENT = "phase4.4-consistency-expansion-v1"
DIRECTORY = ROOT / "data/private/experiments/phase4.4/consistency-expansion-v1"
CASE_FILE = "docs/phase4-consistency-expansion-cases.json"
ORIGINAL_PINS = {
    "consistency_comparisons.json": "db4d95b4cac470ea2c0bd698a37eca952dda4f97e160fbff3d0f0d97434a21d6",
    "consistency_config.json": "9f511baf4ef39cb0d865ce115d031c0e84ad8b3df06c6f996330f1cc56f0ead8",
    "consistency_http_events.jsonl": "7d8dba0b8d07df15fe08d07a68cfe6a54e1f85c5c8f2f08124231cb2482aac49",
    "consistency_raw_responses.jsonl": "07ff41fa75f73d4d766ee554b259886d4cc0893bc28e6935a8d039189eb715a3",
    "consistency_results.jsonl": "f099ca7d8e0bfb470dd56559e13b4838974279c012dc07fd1febdf69b2db1036",
    "consistency_summary.json": "fb86e29f8781f71cbdbee0fda24deeda0b4c9d102c07d899978b5a3eb3f41632",
}
CORRECTED_PINS = {
    "consistency_comparisons_corrected.json": "5b133f0b242dda1112a1c43fad44d380b94f357ed2956bc03e01cf3fc6557f37",
    "consistency_summary_corrected.json": "8548fe3170099aa4f6050e1004f5dea76e7d88dff43f835d166d9f28b0b04d7b",
}
QUOTAS = (
    ("conceptual", "easy", 2),
    ("conceptual", "medium", 3),
    ("conceptual", "hard", 1),
    ("paper_specific", "easy", 4),
    ("paper_specific", "medium", 2),
    ("paper_specific", "hard", 1),
    ("comparative", "medium", 3),
    ("comparative", "hard", 3),
    ("multi_hop", "medium", 2),
    ("multi_hop", "hard", 2),
    ("numerical_technical", "easy", 2),
    ("numerical_technical", "medium", 1),
    ("numerical_technical", "hard", 1),
    ("unanswerable", "easy", 1),
    ("unanswerable", "medium", 1),
    ("unanswerable", "hard", 1),
)


def build_expansion(dataset):
    original = build_cases(dataset)
    original_ids = {q["question_id"] for q in original}
    added = []
    for kind, difficulty, total in QUOTAS:
        previous = sum(
            q["question_type"] == kind and q["difficulty"] == difficulty for q in original
        )
        available = sorted(
            (
                q
                for q in dataset
                if q["question_type"] == kind
                and q["difficulty"] == difficulty
                and q["question_id"] not in original_ids
            ),
            key=lambda q: q["question_id"],
        )
        count = total - previous
        require(0 <= count <= len(available), "Invalid expansion quota")
        for i in range(count):
            q = available[(2 * i + 1) * len(available) // (2 * count)]
            added.append(
                {key: q[key] for key in ("question_id", "question_type", "difficulty", "question")}
            )
    require(
        len(added) == len({q["question_id"] for q in added}) == 20, "Expansion coverage mismatch"
    )
    require(not (original_ids & {q["question_id"] for q in added}), "Repeated initial question")
    return sorted(added, key=lambda q: q["question_id"])


def verify_pins(root, path, pins):
    artifacts = verify_snapshot(root / path)
    require(set(artifacts) == set(pins), f"Unexpected artifacts: {path}")
    for name, digest in pins.items():
        require(artifacts[name].sha256 == digest, f"Archive mismatch: {path}/{name}")
    return artifacts


def verify_initial(root: Path = ROOT):
    earlier = verify_previous(root)
    original = verify_pins(root, "review/phase4.4.1", ORIGINAL_PINS)
    corrected = verify_pins(root, "review/phase4.4.2", CORRECTED_PINS)
    journal = rows(original["consistency_http_events.jsonl"])
    current = {
        r["event_id"]: r["cumulative_attempt_number"]
        for r in journal
        if r["event_kind"] == "http_attempt_started"
    }
    require(len(current) == 40 and not (earlier.keys() & current.keys()), "Initial ledger mismatch")
    reservations = earlier | current
    cases, baseline, by_id, aliases = load_design(root)
    records, old, summary = verify_run(original, cases, earlier, reservations)
    comparison, expected = correct(cases, baseline, records, by_id, aliases, old, summary)
    expected["original_archive_sha256"] = ORIGINAL_PINS
    require(
        comparison == json.loads(corrected["consistency_comparisons_corrected.json"].data)
        and expected == json.loads(corrected["consistency_summary_corrected.json"].data),
        "Corrected archive differs from recalculation",
    )
    return reservations, comparison


def load_expansion(root: Path = ROOT):
    artifacts = read_pinned(root)
    dataset = rows(artifacts["final_evaluation_dataset.jsonl"])
    cases = build_expansion(dataset)
    require(
        json.loads((root / CASE_FILE).read_text(encoding="utf-8")) == cases,
        "Frozen expansion queries mismatch",
    )
    return load_selected_baseline(artifacts, dataset, cases)


def plan(cases):
    return {
        "phase": "4.4.4",
        "experiment_id": EXPERIMENT,
        "trials": list(TRIALS),
        "endpoints": list(ROUTES),
        "cases": cases,
        "dispatch_order": "trial, ascending question ID, generation then retrieval",
        "selection_rule": "post-initial-result expansion; fixed combined quotas, evenly spaced IDs among remaining questions",
        "combined_quotas": [list(q) for q in QUOTAS],
        "prior_protocol_sha256": PROTOCOL,
        "original_archive_sha256": ORIGINAL_PINS,
        "corrected_archive_sha256": CORRECTED_PINS,
        "required_ledger_at_start": START,
        "cumulative_attempt_stop": STOP,
        "planned_requests": 80,
        "maximum_concurrent_requests": 1,
        "maximum_retries": 1,
        "timeout_seconds": 60,
        "use_cache": False,
        "resume": False,
        "metrics": "same corrected Phase 4.4 comparison metrics; no judge calls",
    }


def combined_report(initial, expansion, summary):
    initial_ids = {r["question_id"] for r in initial}
    expansion_ids = {r["question_id"] for r in expansion}
    require(
        len(initial_ids) == 10 and len(expansion_ids) == 20 and not (initial_ids & expansion_ids),
        "Combined question coverage mismatch",
    )
    combined = sorted(initial + expansion, key=lambda r: (r["question_id"], r["endpoint"]))
    require(
        len(combined) == len({(r["question_id"], r["endpoint"]) for r in combined}) == 60,
        "Combined endpoint observations mismatch",
    )
    gen = [r for r in combined if r["endpoint"] == "generation"]
    return combined, {
        "phase": "4.4.5",
        "status": "executed_pending_semantic_review",
        "question_count": 30,
        "initial_questions": 10,
        "supplementary_questions": 20,
        "question_type_counts": dict(sorted(Counter(r["question_type"] for r in gen).items())),
        "difficulty_counts": dict(sorted(Counter(r["difficulty"] for r in gen).items())),
        "initial_metrics": comparison_metrics(initial),
        "supplementary_metrics": comparison_metrics(expansion),
        "combined_metrics": comparison_metrics(combined),
        "initial_live_attempts": 40,
        "supplementary_live_attempts": summary["experiment_reserved_attempts"],
        "combined_live_attempts": 40 + summary["experiment_reserved_attempts"],
        "project_wide_cumulative_reserved_attempts": summary[
            "project_wide_cumulative_reserved_attempts"
        ],
        "remaining_global_budget": summary["remaining_global_budget"],
        "supplementary_protocol_sha256": summary["protocol_sha256"],
        "original_archive_sha256": ORIGINAL_PINS,
        "corrected_archive_sha256": CORRECTED_PINS,
        "new_judge_requests": 0,
    }


async def run(directory, settings, budget, *, transport=None, sleep=asyncio.sleep):
    prior, initial = verify_initial()
    design = load_expansion()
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
    )
    if summary["status"] == "executed_pending_review":
        expansion = json.loads((directory / "consistency_comparisons.json").read_text())
        combined, report = combined_report(initial, expansion, summary)
        atomic_write(directory / "consistency_combined_comparisons.json", combined)
        atomic_write(directory / "consistency_combined_summary.json", report)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    verify_inputs()
    prior, _ = verify_initial()
    cases, _, _, _ = load_expansion()
    budget = PersistentRequestBudget(DEFAULT_ATTEMPT_LEDGER, STOP)
    if args.dry_run:
        blocker = None
        try:
            check_start(budget, prior, start=START, stop=STOP)
            require(not DIRECTORY.exists(), "Expansion output already exists")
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
    require(not DIRECTORY.exists(), "Expansion output already exists")
    summary = asyncio.run(run(DIRECTORY, RAGSettings.from_env(), budget))
    print(json.dumps(summary, indent=2, sort_keys=True))
    if summary["status"] != "executed_pending_review":
        raise SystemExit(2)
    print(
        json.dumps(
            json.loads((DIRECTORY / "consistency_combined_summary.json").read_text()),
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
