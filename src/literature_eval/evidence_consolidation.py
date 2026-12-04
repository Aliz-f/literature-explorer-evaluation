"""Consolidate linked evaluation evidence from immutable records."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from literature_eval.archive_approval import load_approved_archive
from literature_eval.artifact_integrity import VerifiedArtifact, restore_artifact, verify_snapshot
from literature_eval.canonical_results import load_canonical_results
from literature_eval.historical_paths import archive_path
from literature_eval.system_analysis import (
    ROOT,
    ROUTES,
    analyze,
    require,
    rows,
    unique_index,
)
from literature_eval.system_consistency import load_selected_baseline, observations
from literature_eval.system_experiment_synthesis import build_synthesis
from literature_eval.system_robustness_analysis import build_supplementary

FREEZE_PIN = "be547a8cc58930616a767a879753460cb69c5b29c83eeb1bf84f0f8ddb52c37a"
PHASE4_PINS = {
    "4.1": "3530b6cbd60e17cbb31eaa7e56f1f08ff1a15e72590b85b16df4d52f9be3df31",
    "4.2.1": "572820efe0e486d9f6955684ff9201443928ac39cd3002857d4342f376097020",
    "4.2.2": "49203adcb7ee70656d112a06029724b15a9f1af520d7e0dd8d238a4c531fb38a",
    "4.2.4": "2a3669d88565b21372abba5a4ce512c982f9c4e3879fff016fff4eab994ee0ab",
    "4.3": "5c48bab3bd468d70abfd037305ee24821b572bde4740350f3a70c308a3dff741",
    "4.3.2": "ccbc2f525134408193251948c793794dc77b8c74fd0b213d7501b43d167c7eaa",
    "4.4.1": "8ca90ef514baa04f0c490ca35e36f73970567c4594720083bb25d740f07fa9e0",
    "4.4.2": "521205bdb8be125456d9e9ce97274c74e7230635bbfc6092b7943bff628a4f88",
    "4.4.4": "de41bb6d8cc8e2615990208c670c9b1f0afe8ed505a6ae0304834ba8099c0064",
    "4.5": "6d68c89da08fa1cb034fbc2e78e56d076b32d690223b4c37ddb53916b9f14712",
    "4.6": "17586daf505c06da71d321e38ff81adb7f4584ba1f19b71c55209fa39730d532",
    "4.7": "0059e8c1391e5ea257204dd537f1d8fab63ffd2a1efb42a138e9c84712bc0b8e",
    "4.8": "0a27bc1a5fa6595f9bd3da39d5f3c9bfbe4ec355d3751f1a2c67531a12fdf1a7",
    "4.8.1": "dce8be8d2d9720999a77bae6e62498b7201766ee9e14f8d685588114ab8aae73",
}
LIVE = (
    ("4.2.1", "functionality", 4, 3),
    ("4.2.2", "functionality", 5, 5),
    ("4.3", "retrievability", 40, 40),
    ("4.4.1", "consistency", 40, 40),
    ("4.4.4", "expansion_consistency", 80, 80),
    ("4.2.4", "expansion_functionality", 16, 16),
    ("4.3.2", "expansion_retrievability", 80, 80),
    ("4.5", "paraphrase", 60, 60),
    ("4.6", "multilingual", 80, 80),
    ("4.7", "source_explicit", 40, 40),
)
TRIAL_GROUPS = (
    (
        "consistency",
        "4.4.4",
        "expansion_consistency_combined_comparisons.json",
        ("trial-01", "trial-02"),
        ("4.4.1", "4.4.4"),
        30,
    ),
    ("paraphrase", "4.5", "paraphrase_comparisons.json", ("paraphrase-01",), ("4.5",), 30),
    (
        "multilingual",
        "4.6",
        "multilingual_comparisons.json",
        ("finnish-01", "persian-01"),
        ("4.6",),
        20,
    ),
    (
        "source_explicit",
        "4.7",
        "source_explicit_comparisons.json",
        ("source-explicit-01",),
        ("4.7",),
        20,
    ),
)
QUERY_FIELDS = {
    "paraphrase-01": "paraphrase",
    "finnish-01": "finnish",
    "persian-01": "persian",
    "source-explicit-01": "source_explicit",
}
TABLE_COUNTS = {
    "baseline_questions": 100,
    "canonical_scores": 1113,
    "robustness_trials": 300,
    "robustness_pairs": 400,
    "retrievability_probes": 120,
    "functionality_cases": 24,
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(artifact):
    return json.loads(artifact.data)


def verify_evidence(root):
    freeze_bytes = (root / "docs/judge-results-freeze.json").read_bytes()
    require(digest(freeze_bytes) == FREEZE_PIN, "Phase 3 freeze pin changed")
    freeze = json.loads(freeze_bytes)
    require(freeze["status"] == "approved", "Phase 3 freeze not approved")
    frozen = {}
    count = 0
    for snapshot in freeze["snapshots"]:
        name = Path(snapshot["directory"]).name
        artifacts = verify_snapshot(root / "review" / name)
        expected = {item["artifact"]: item for item in snapshot["artifacts"]}
        require(artifacts.keys() == expected.keys(), f"Frozen scope changed: {name}")
        for key, artifact in artifacts.items():
            require(
                artifact.sha256 == expected[key]["sha256"]
                and len(artifact.data) == expected[key]["bytes"],
                f"Frozen artifact changed: {name}/{key}",
            )
        count += len(artifacts)
        if name in {"phase1.8", "phase2.3"}:
            frozen[name] = artifacts
    require(len(freeze["snapshots"]) == 16 and count == 79, "Freeze scope changed")
    phase4 = {}
    for phase, pin in PHASE4_PINS.items():
        directory = archive_path(root / "review" / f"phase{phase}")
        require(
            digest((directory / "manifest.json").read_bytes()) == pin,
            f"Phase {phase} manifest changed",
        )
        if phase in {"4.6", "4.7", "4.8", "4.8.1"}:
            phase4[phase], _ = load_approved_archive(root, phase)
        else:
            phase4[phase] = verify_snapshot(directory)
    require(sum(map(len, phase4.values())) == 69, "Phase 4 artifact scope changed")
    primary = read_json(phase4["4.8"]["system_experiment_synthesis.json"])
    supplementary = read_json(phase4["4.8.1"]["phase4_supplementary_synthesis.json"])
    require(build_synthesis(root)[0] == primary, "Primary synthesis differs from approval")
    require(build_supplementary(root) == supplementary, "Supplement differs from approval")
    require(
        primary["final_cumulative_reserved_attempts"]
        == supplementary["final_cumulative_target_attempts"]
        == 645,
        "Target accounting changed",
    )
    return frozen, phase4, supplementary


def baseline_tables(root, frozen, phase4):
    artifacts = frozen["phase1.8"] | frozen["phase2.3"]
    dataset = rows(artifacts["final_evaluation_dataset.jsonl"])
    require(len(dataset) == 100, "Baseline question denominator changed")
    _, baseline, by_id, aliases = load_selected_baseline(artifacts, dataset, dataset)
    metrics, metric_summary = load_canonical_results(root / "review")
    report = read_json(phase4["4.1"]["baseline_system_analysis.json"])
    require(analyze(root) == report, "Baseline system analysis differs from approval")
    endpoint_rows = unique_index(
        report["observations"], lambda row: (row["question_id"], row["endpoint"])
    )
    require(
        set(endpoint_rows) == {(qid, route) for qid in by_id for route in ROUTES},
        "Baseline endpoint grid mismatch",
    )
    comparison = unique_index(
        report["context_comparison"]["per_question"], lambda row: row["question_id"]
    )
    grouped = {qid: {} for qid in by_id}
    for score in metrics:
        q = by_id[score["question_id"]]
        for field in ("question_type", "difficulty", "source_document_ids"):
            require(score[field] == q[field], f"Score metadata mismatch: {field}")
        key = f"{score['judge_role']}_{score['metric']}"
        require(key not in grouped[q["question_id"]], "Duplicate baseline score")
        grouped[q["question_id"]][key] = score["score"]
    questions = []
    for qid, q in sorted(by_id.items()):
        endpoints = {}
        for route in ROUTES:
            part = baseline[qid][route]
            obs = endpoint_rows[qid, route]
            require(
                obs["status_code"] == part["status_code"]
                and obs["historical_latency_seconds"] == part["latency_seconds"],
                f"Baseline endpoint mismatch: {qid}/{route}",
            )
            endpoints[route] = {
                **obs,
                "application_success": part["application_success"],
                "raw_response_record_reference": part["raw_response_record_reference"],
                "raw_artifact": "review/phase2.3/rag_raw_responses.jsonl",
                "normalized_artifact": "review/phase2.3/rag_collection_results.jsonl",
                "generated_answer": part.get("generated_answer"),
            }
        questions.append(
            {
                **{
                    key: q[key]
                    for key in (
                        "question_id",
                        "question",
                        "question_type",
                        "question_subtype",
                        "difficulty",
                        "categories",
                        "source_document_ids",
                        "reference_answer",
                        "expected_response_behavior",
                        "answerability_classification",
                        "final_acceptance_status",
                        "essential_reference_claims",
                        "numerical_answer_tolerances",
                    )
                },
                "answerable": q["question_type"] != "unanswerable",
                "dataset_artifact": "review/phase1.8/final_evaluation_dataset.jsonl",
                "endpoints": endpoints,
                "identical_ordered_normalized_contexts": comparison.get(qid, {}).get(
                    "identical_ordered_normalized_contexts"
                ),
                "scores": grouped[qid],
            }
        )
    return questions, metrics, metric_summary, baseline, by_id, aliases


def live_records(frozen, phase4):
    baseline_events = rows(frozen["phase2.3"]["rag_http_events.jsonl"])
    seen = {
        row["event_id"] for row in baseline_events if row["event_kind"] == "http_attempt_started"
    }
    require(len(seen) == 200, "Baseline reservations changed")
    sequence = 200
    output = {}
    for phase, prefix, attempts, cases in LIVE:
        artifacts = phase4[phase]
        journal = rows(artifacts[f"{prefix}_http_events.jsonl"])
        starts = unique_index(
            (row for row in journal if row["event_kind"] == "http_attempt_started"),
            lambda row: row["event_id"],
        )
        finishes = unique_index(
            (row for row in journal if row["event_kind"] == "http_attempt_finished"),
            lambda row: row["event_id"],
        )
        raw = unique_index(
            rows(artifacts[f"{prefix}_raw_responses.jsonl"]), lambda row: row["record_id"]
        )
        records = rows(artifacts[f"{prefix}_results.jsonl"])
        require(
            len(starts) == len(finishes) == len(raw) == attempts
            and starts.keys() == finishes.keys()
            and not (seen & starts.keys())
            and {row["cumulative_attempt_number"] for row in starts.values()}
            == set(range(sequence + 1, sequence + attempts + 1))
            and len(records) == cases,
            f"Live journal or record coverage mismatch: {phase}",
        )
        require(
            {row["raw_response_record_id"] for row in starts.values()} == raw.keys(),
            f"Raw response coverage mismatch: {phase}",
        )
        for record in records:
            response = raw[record["raw_response_record_reference"]]
            require(
                response["endpoint"] == record["endpoint"]
                and response["cache_key"] == record["cache_key"]
                and response["response"]["status_code"] == record["status_code"],
                f"Record/raw identity mismatch: {phase}",
            )
        seen.update(starts)
        sequence += attempts
        output[phase] = (prefix, records)
    require(sequence == len(seen) == 645, "Final reservation mismatch")
    return output


def record_link(phase, prefix, record):
    return {
        "source_phase": phase,
        "normalized_artifact": f"review/phase{phase}/{prefix}_results.jsonl",
        "raw_artifact": f"review/phase{phase}/{prefix}_raw_responses.jsonl",
        "raw_response_record_reference": record["raw_response_record_reference"],
    }


def robustness_tables(phase4, live, baseline, by_id, aliases):
    trials_output, pairs_output = [], []
    for label, phase, artifact, trials, phases, count in TRIAL_GROUPS:
        archived = read_json(phase4[phase][artifact])
        records = [record for source in phases for record in live[source][1]]
        index = unique_index(
            ((source, record) for source in phases for record in live[source][1]),
            lambda item: (item[1]["question_id"], item[1]["endpoint"], item[1]["trial_id"]),
        )
        require(len(index) == count * len(ROUTES) * len(trials), "Trial denominator mismatch")
        cases = [
            {
                key: value
                for key, value in row.items()
                if key not in {"endpoint", "versions", "comparisons"}
            }
            for row in archived
            if row["endpoint"] == "generation"
        ]
        require(len(cases) == count, "Robustness cohort size changed")
        for case in cases:
            q = by_id[case["question_id"]]
            require(
                all(case[key] == q[key] for key in ("question", "question_type", "difficulty")),
                "Robustness metadata changed",
            )
        calculated = observations(cases, baseline, records, by_id, aliases, trials=trials)
        require(calculated == archived, f"Archived comparisons differ: {label}")
        for row in archived:
            qid, route = row["question_id"], row["endpoint"]
            identity = {
                "experiment": label,
                "question_id": qid,
                "endpoint": route,
                "question_type": row["question_type"],
                "difficulty": row["difficulty"],
            }
            for trial in trials:
                source, record = index[qid, route, trial]
                trials_output.append(
                    {
                        **identity,
                        "trial_id": trial,
                        "query": row[QUERY_FIELDS.get(trial, "question")],
                        **row["versions"][trial],
                        "generated_answer": record.get("generated_answer"),
                        **record_link(source, live[source][0], record),
                    }
                )
            for pair, values in row["comparisons"].items():
                left, right = pair.split("__")
                pairs_output.append(
                    {
                        **identity,
                        "left_trial": left,
                        "right_trial": right,
                        "left_raw_reference": row["versions"][left][
                            "raw_response_record_reference"
                        ],
                        "right_raw_reference": row["versions"][right][
                            "raw_response_record_reference"
                        ],
                        "comparison_artifact": f"review/phase{phase}/{artifact}",
                        **values,
                    }
                )
    unique_index(
        trials_output, lambda r: (r["experiment"], r["question_id"], r["endpoint"], r["trial_id"])
    )
    unique_index(
        pairs_output,
        lambda r: (
            r["experiment"],
            r["question_id"],
            r["endpoint"],
            r["left_trial"],
            r["right_trial"],
        ),
    )
    return trials_output, pairs_output


def diagnostic_tables(live):
    functionality, retrieval = [], []
    for phase, prefix, _, _ in LIVE:
        if not (prefix.endswith("functionality") or prefix.endswith("retrievability")):
            continue
        target = functionality if prefix.endswith("functionality") else retrieval
        for record in live[phase][1]:
            item = {
                key: value
                for key, value in record.items()
                if key not in {"generation_contexts", "retrieved_contexts"}
            }
            target.append(
                {
                    **item,
                    **record_link(phase, prefix, record),
                    **(
                        {"strategy": record.get("strategy", "filename_title")}
                        if target is retrieval
                        else {}
                    ),
                }
            )
    unique_index(functionality, lambda row: (row["case_id"], row["endpoint"]))
    unique_index(retrieval, lambda row: (row["document_id"], row["strategy"]))
    require(
        Counter(row["strategy"] for row in retrieval)
        == {"filename_title": 40, "metadata": 40, "topic": 40},
        "Retrievability strategy coverage mismatch",
    )
    return functionality, retrieval


def build_evidence(root=ROOT):
    frozen, phase4, supplementary = verify_evidence(root)
    questions, metrics, metric_summary, baseline, by_id, aliases = baseline_tables(
        root, frozen, phase4
    )
    live = live_records(frozen, phase4)
    trials, pairs = robustness_tables(phase4, live, baseline, by_id, aliases)
    functionality, retrieval = diagnostic_tables(live)
    tables = {
        "baseline_questions": questions,
        "canonical_scores": metrics,
        "robustness_trials": trials,
        "robustness_pairs": pairs,
        "retrievability_probes": retrieval,
        "functionality_cases": functionality,
    }
    counts = {name: len(table) for name, table in tables.items()}
    require(counts == TABLE_COUNTS, "Analysis table coverage mismatch")
    summary = {
        "phase": "5.1",
        "status": "offline_evidence_prepared",
        "schema_version": "1.0.0",
        "row_counts": counts,
        "baseline_answerability": dict(
            Counter("answerable" if q["answerable"] else "unanswerable" for q in questions)
        ),
        "canonical_score_summary": metric_summary,
        "target_attempts": 645,
        "phase4_attempts": 445,
        "chronological_request_accounting": supplementary["chronological_request_accounting"],
        "network_requests": {"target": 0, "judge": 0, "embedding": 0},
        "phase3_freeze_sha256": FREEZE_PIN,
        "phase4_manifest_sha256": PHASE4_PINS,
        "limitations": [
            "Baseline questions, canonical score rows, fresh endpoint trials and pair comparisons "
            "have different statistical units; do not pool their denominators.",
            "Canonical null scores mean not applicable; absent supplementary metric keys are "
            "not assessed. Do not convert either to zero.",
            "Corrected Answer Relevancy is canonical; original scores remain available.",
            "Source identifiers and lexical overlap do not measure semantic correctness.",
            "Historical latencies are observed request timings, not isolated server time.",
            "Artifact links refer to reconstructed logical files in immutable review manifests.",
        ],
    }
    return tables, summary


def serialized_outputs(tables, summary):
    output = {}
    for name, table in tables.items():
        output[f"{name}.jsonl"] = "".join(
            json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
            for row in table
        ).encode("utf-8")
    manifest = {
        **summary,
        "artifacts": [
            {"file": name, "bytes": len(data), "sha256": digest(data)}
            for name, data in sorted(output.items())
        ],
    }
    output["phase5_evidence_manifest.json"] = (
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode("utf-8")
    return output


def write_outputs(root, tables, summary):
    destination = root / "results/private/consolidated-evidence"
    require(
        not any(path.is_symlink() for path in (destination, *destination.parents)),
        "Unsafe evidence output ancestry",
    )
    output = serialized_outputs(tables, summary)
    artifacts = [
        VerifiedArtifact(name, data, digest(data), "offline Phase 5.1", "phase5.1", False)
        for name, data in output.items()
    ]
    for artifact in artifacts:
        restore_artifact(artifact, destination, verify_only=True)
    for artifact in artifacts:
        restore_artifact(artifact, destination)
    return destination


def verify_export(root, tables, summary):
    exported = verify_snapshot(root / "review/phase5.1")
    expected = serialized_outputs(tables, summary)
    require(exported.keys() == expected.keys(), "Phase 5.1 export scope mismatch")
    for name, data in expected.items():
        require(exported[name].data == data, f"Phase 5.1 export differs: {name}")
    return len(exported)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-only", action="store_true")
    mode.add_argument("--verify-export", action="store_true")
    args = parser.parse_args()
    tables, summary = build_evidence()
    exported = verify_export(ROOT, tables, summary) if args.verify_export else None
    output = (
        None
        if args.verify_only or args.verify_export
        else str(write_outputs(ROOT, tables, summary))
    )
    print(
        json.dumps(
            {
                "status": summary["status"],
                "row_counts": summary["row_counts"],
                "target_attempts": summary["target_attempts"],
                "new_requests": 0,
                "verified_export_artifacts": exported,
                "output": output,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
