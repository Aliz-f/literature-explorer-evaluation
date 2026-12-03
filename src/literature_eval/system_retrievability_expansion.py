"""Supplementary retrieval probes: one metadata and one topic query per selected paper."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.config import RAGSettings
from literature_eval.rag_client import (
    DEFAULT_ATTEMPT_LEDGER,
    PersistentRequestBudget,
    load_jsonl,
    request_payload,
)
from literature_eval.rag_collection import atomic_write
from literature_eval.system_analysis import ROOT, ratio, read_pinned, require, rows, unique_index
from literature_eval.system_consistency import check_start
from literature_eval.system_functionality import fingerprint, verify_inputs
from literature_eval.system_functionality_continuation import TARGET_ID
from literature_eval.system_functionality_expansion import plan as functionality_plan
from literature_eval.system_functionality_expansion import verify_previous as verify_consistency
from literature_eval.system_retrievability import _run_probes, load_design

START = 385
STOP = 485
EXPERIMENT = "phase4.3.2-retrievability-expansion-v1"
DIRECTORY = ROOT / "data/private/experiments/phase4.3/retrievability-expansion-v1"
CASE_FILE = "docs/phase4-retrievability-expansion-cases.json"
TOPIC_FILE = "docs/phase4-retrievability-topic-evidence.json"
PRIOR_PROTOCOL = "f456b20d4c6a91f9cda588c8ab27a60e99f162758c1e5ca15804ca089120f53c"
PRIOR_PINS = {
    "expansion_functionality_config.json": "f4e69d2607000316484d7966ba6f51985d29c935b72713db57ac775f3ae6002c",
    "expansion_functionality_http_events.jsonl": "510be3ca0a9807f1e2c664a93723b137247351c2acf07d7625f8ced0a2aefd68",
    "expansion_functionality_raw_responses.jsonl": "75703f343f414f9ec582e21a382319249eab9126d064e1f8b51f84880be67c3e",
    "expansion_functionality_results.jsonl": "9454997f9db1aa879479d2dffb5d8eda95193492feab1d57d78e382ccb52ae92",
    "expansion_functionality_summary.json": "d92b168ab80f4cae6bb6918f2c3d5805df6b8f1b40b8135e363d81e603be0f48",
}
ORIGINAL_RESULTS_PIN = "8d32b3f865df15c2c5c34b0bec63ad6ff530fdcc7598cab4a42b9ca61f394e85"


def verify_previous(root: Path = ROOT):
    earlier = verify_consistency(root)
    artifacts = verify_snapshot(root / "review/phase4.2.4")
    require(set(artifacts) == set(PRIOR_PINS), "Unexpected functionality archive")
    for name, digest in PRIOR_PINS.items():
        require(artifacts[name].sha256 == digest, f"Prior archive mismatch: {name}")
    cfg = json.loads(artifacts["expansion_functionality_config.json"].data)
    summary = json.loads(artifacts["expansion_functionality_summary.json"].data)
    require(
        cfg["protocol"] == functionality_plan()
        and fingerprint(cfg["protocol"]) == cfg["protocol_sha256"] == PRIOR_PROTOCOL
        and cfg["target_service_identity"] == TARGET_ID
        and summary["protocol_sha256"] == PRIOR_PROTOCOL
        and summary["status"] == "executed_pending_semantic_review"
        and summary["accounting_reconciled"] is True
        and summary["recorded_cases"] == summary["attempted_cases"] == 16
        and summary["experiment_reserved_attempts"] == 16
        and summary["project_wide_cumulative_reserved_attempts"] == START
        and summary["unmatched_started_attempt_ids"] == [],
        "Prior functionality summary mismatch",
    )
    ev = rows(artifacts["expansion_functionality_http_events.jsonl"])
    starts = [r for r in ev if r["event_kind"] == "http_attempt_started"]
    ends = unique_index(
        [r for r in ev if r["event_kind"] == "http_attempt_finished"], lambda r: r["event_id"]
    )
    current = {r["event_id"]: r["cumulative_attempt_number"] for r in starts}
    raw = unique_index(
        rows(artifacts["expansion_functionality_raw_responses.jsonl"]), lambda r: r["record_id"]
    )
    records = unique_index(
        rows(artifacts["expansion_functionality_results.jsonl"]),
        lambda r: (r["case_id"], r["endpoint"]),
    )
    require(
        len(ev) == 32
        and len(starts) == len(ends) == len(current) == len(raw) == len(records) == 16
        and current.keys() == ends.keys()
        and set(current.values()) == set(range(370, 386))
        and not (earlier.keys() & current.keys()),
        "Prior functionality journal mismatch",
    )
    for n, (start, case) in enumerate(zip(starts, cfg["protocol"]["cases"], strict=True)):
        end = ends[start["event_id"]]
        record = raw[start["raw_response_record_id"]]
        row = records[(case["case_id"], case["endpoint"])]
        payload = request_payload(case["endpoint"], case["question"])
        require(
            start["cumulative_attempt_number"] == 370 + n
            and start["question_id"]
            == end["question_id"]
            == record["question_id"]
            == case["case_id"]
            and start["endpoint"] == end["endpoint"] == record["endpoint"] == case["endpoint"]
            and start["retry_index"] == end["retry_index"] == record["retry_index"] == 0
            and record["record_id"]
            == end["raw_response_record_id"]
            == row["raw_response_record_reference"]
            and start["cache_key"] == end["cache_key"] == record["cache_key"] == row["cache_key"]
            and start["request_payload_sha256"] == fingerprint(payload)
            and record["request"]["payload"] == payload
            and row["question"] == case["question"]
            and end["status_code"] == row["status_code"] == record["response"]["status_code"]
            and row["cache_hit"] is False,
            "Prior functionality request provenance mismatch",
        )
    return earlier | current


def load_expansion(root: Path = ROOT):
    original, aliases, baseline = load_design(root)
    dataset = rows(read_pinned(root)["final_evaluation_dataset.jsonl"])
    by_id = unique_index(dataset, lambda r: r["question_id"])
    evidence = json.loads((root / TOPIC_FILE).read_text(encoding="utf-8"))
    require(len(evidence) == 40, "Expected forty evidence records")
    cases = []
    for strategy, prefix in (("metadata", "M"), ("topic", "T")):
        for i, (item, orig) in enumerate(zip(evidence, original, strict=True), start=1):
            require(
                all(
                    item[key] == orig[key]
                    for key in (
                        "case_id",
                        "document_id",
                        "canonical_pdf_path",
                        "question",
                        "endpoint",
                    )
                ),
                "Original document identity mismatch",
            )
            q = by_id[item["source_question_id"]]
            require(
                q["source_document_ids"] == [orig["document_id"]]
                and q["question_type"] != "unanswerable",
                "Evidence question not single-source answerable",
            )
            doc = next(d for d in q["source_documents"] if d["document_id"] == orig["document_id"])
            support = next(
                e
                for e in q["supporting_evidence"]
                if e["evidence_id"] == item["source_evidence_id"]
                and e["document_id"] == orig["document_id"]
            )
            require(
                doc["canonical_pdf_path"] == item["canonical_pdf_path"]
                and doc["categories"] == item["categories"]
                and support["paper_title"] == item["paper_title"],
                "Metadata differs from frozen evidence",
            )
            require(bool(item["topic"].strip()), "Empty topic")
            question = (
                f'Find the research paper titled "{item["paper_title"]}" in the subject area {"; ".join(item["categories"])}.'
                if strategy == "metadata"
                else f"Which research paper investigates {item['topic']}?"
            )
            cases.append(
                {
                    "case_id": f"{prefix}-{i:03d}",
                    "original_case_id": orig["case_id"],
                    "document_id": orig["document_id"],
                    "canonical_pdf_path": orig["canonical_pdf_path"],
                    "question": question,
                    "endpoint": "retrieval",
                    "strategy": strategy,
                    "source_question_id": item["source_question_id"],
                    "source_evidence_id": item["source_evidence_id"],
                }
            )
    require(len({c["question"] for c in cases + original}) == 120, "Duplicate query wording")
    require(
        json.loads((root / CASE_FILE).read_text(encoding="utf-8")) == cases,
        "Literal case file mismatch",
    )
    return cases, aliases, baseline


def plan(cases):
    return {
        "phase": "4.3.2",
        "experiment_id": EXPERIMENT,
        "trial_id": "trial-01",
        "cases": cases,
        "prior_protocol_sha256": PRIOR_PROTOCOL,
        "prior_archive_sha256": PRIOR_PINS,
        "original_results_sha256": ORIGINAL_RESULTS_PIN,
        "required_ledger_at_start": START,
        "cumulative_attempt_stop": STOP,
        "planned_requests": 80,
        "maximum_concurrent_requests": 1,
        "timeout_seconds": 60,
        "maximum_retries": 1,
        "use_cache": False,
        "resume": False,
        "query_design": "full evidence title plus catalog category; separately authored topic descriptions grounded in frozen single-source questions; no reference answers",
        "success_measure": "unique exact expected source match in returned retrieval contexts",
    }


def original_records(root: Path = ROOT):
    artifact = verify_snapshot(root / "review/phase4.3")["retrievability_results.jsonl"]
    require(artifact.sha256 == ORIGINAL_RESULTS_PIN, "Original retrieval results changed")
    result = rows(artifact)
    require(
        len(result) == len({r["document_id"] for r in result}) == 40, "Original results incomplete"
    )
    return [{**r, "strategy": "filename_title"} for r in result]


def strategy_metrics(records, planned):
    valid = [r for r in records if r["source_diagnostic"] is not None]
    hits = [r for r in valid if r["source_diagnostic"]["expected_document_hits"] == 1]
    observed = {
        doc for r in valid for doc in r["source_diagnostic"]["matched_selected_document_ids"]
    }
    return {
        "planned": planned,
        "recorded": len(records),
        "valid_responses": len(valid),
        "hits": len(hits),
        "misses_among_valid": len(valid) - len(hits),
        "hit_rate_valid": ratio(len(hits), len(valid)),
        "hit_rate_all_planned": ratio(len(hits), planned),
        "mean_reciprocal_rank_valid": ratio(
            sum(1 / r["source_diagnostic"]["first_expected_source_rank"] for r in hits), len(valid)
        ),
        "target_documents_hit": sorted({r["document_id"] for r in hits}),
        "observed_document_ids": sorted(observed),
    }


def combined_report(original, supplementary, baseline):
    strategies = ("filename_title", "metadata", "topic")
    records = original + supplementary
    index = unique_index(records, lambda r: (r["document_id"], r["strategy"]))
    docs = sorted({r["document_id"] for r in original})
    require(
        len(docs) == 40
        and all(r["document_id"] in docs and r["strategy"] in strategies for r in supplementary),
        "Combined scope mismatch",
    )
    metrics = {
        s: strategy_metrics([r for r in records if r["strategy"] == s], 40) for s in strategies
    }
    details = []
    for doc in docs:
        row = {
            "document_id": doc,
            "canonical_pdf_path": index[(doc, "filename_title")]["canonical_pdf_path"],
            "baseline_observed": doc in baseline,
        }
        for s in strategies:
            record = index.get((doc, s))
            diagnostic = record["source_diagnostic"] if record is not None else None
            row[s] = {
                "status": "unrecorded"
                if record is None
                else "invalid"
                if diagnostic is None
                else "hit"
                if diagnostic["expected_document_hits"]
                else "miss",
                "first_rank": diagnostic["first_expected_source_rank"]
                if diagnostic is not None
                else None,
            }
        details.append(row)
    targeted = {doc for s in strategies for doc in metrics[s]["target_documents_hit"]}
    observed = {doc for s in strategies for doc in metrics[s]["observed_document_ids"]}
    return {
        "phase": "4.3.3",
        "strategies": metrics,
        "combined_probe_metrics": strategy_metrics(records, 120),
        "unique_documents_hit_by_any_targeted_probe": len(targeted),
        "selected_documents_observed_any_probe": len(observed),
        "combined_with_baseline_observed_count": len(observed | baseline),
        "previously_unobserved_target_hits": sorted(targeted - baseline),
        "previously_unobserved_seen_any_probe": sorted(observed - baseline),
        "documents_never_hit_by_targeted_probe": sorted(set(docs) - targeted),
        "per_document": details,
    }


async def run(directory, settings, budget, *, transport=None, sleep=asyncio.sleep):
    prior = verify_previous()
    design = load_expansion()
    original = original_records()
    summary = await _run_probes(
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
    records = load_jsonl(directory / "retrievability_results.jsonl")
    combined = combined_report(original, records, design[2])
    combined.update(
        {
            "execution_status": summary["status"],
            "supplementary_protocol_sha256": summary["protocol_sha256"],
            "project_wide_cumulative_reserved_attempts": summary[
                "project_wide_cumulative_reserved_attempts"
            ],
            "new_judge_requests": 0,
        }
    )
    atomic_write(directory / "retrievability_combined_summary.json", combined)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    verify_inputs()
    prior = verify_previous()
    cases, _, _ = load_expansion()
    original_records()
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
    print((DIRECTORY / "retrievability_combined_summary.json").read_text())
    if summary["status"] != "executed_pending_review":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
