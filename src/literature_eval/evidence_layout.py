"""Stable descriptive names for the immutable experiment snapshots."""

from __future__ import annotations

import json

from literature_eval.evidence_consolidation import LIVE

EXPERIMENT_PATHS = {
    "2.3": "baseline",
    "4.2.1": "functionality/initial",
    "4.2.2": "functionality/continuation",
    "4.2.4": "functionality/expanded",
    "4.3": "retrievability/filename-title",
    "4.3.2": "retrievability/metadata-topic",
    "4.4.1": "repeatability/initial",
    "4.4.4": "repeatability/expanded",
    "4.5": "paraphrase",
    "4.6": "multilingual",
    "4.7": "source-explicit",
}

SOURCES = (("2.3", "rag", 200),) + tuple(
    (phase, prefix, attempts) for phase, prefix, attempts, _cases in LIVE
)

PROTOCOLS = {
    "phase4-retrievability-cases.json": "retrievability/filename-title",
    "phase4-retrievability-expansion-cases.json": "retrievability/metadata-topic",
    "phase4-consistency-cases.json": "repeatability/initial",
    "phase4-consistency-expansion-cases.json": "repeatability/expanded",
    "phase4-paraphrase-cases.json": "paraphrase",
    "phase4-multilingual-cases.json": "multilingual",
    "phase4-source-explicit-cases.json": "source-explicit",
}


RESULT_PATHS = {
    "baseline_questions.jsonl": "linked-baseline.jsonl",
    "canonical_scores.jsonl": "canonical-scores.jsonl",
    "functionality_cases.jsonl": "functionality-cases.jsonl",
    "retrievability_probes.jsonl": "retrievability-probes.jsonl",
    "robustness_pairs.jsonl": "robustness-pairs.jsonl",
    "robustness_trials.jsonl": "robustness-trials.jsonl",
    "phase5_evidence_manifest.json": "evidence-manifest.json",
    "phase5_judge_agreement.jsonl": "judge-agreement.jsonl",
    "phase5_judge_pairs.jsonl": "judge-pairs.jsonl",
    "phase5_metric_overall.jsonl": "metric-overall.jsonl",
    "phase5_metric_subgroups.jsonl": "metric-subgroups.jsonl",
    "phase5_statistics_summary.json": "statistics-summary.json",
    "phase5_chart_data.json": "chart-data.json",
    "phase5_failure_cases.jsonl": "failure-cases.jsonl",
    "phase5_final_analysis_manifest.json": "analysis-manifest.json",
    "phase5_readiness.json": "readiness.json",
    "phase5_system_analysis.json": "system-analysis.json",
}


def rows(data):
    return [json.loads(line) for line in data.decode("utf-8").split("\n") if line.strip()]


def request_view(data):
    """Preserve exact request payloads and attempt identifiers, not inferred question text."""
    result = []
    for row in rows(data):
        request = row["request"]
        result.append(
            {
                "record_id": row["record_id"],
                "question_id": row["question_id"],
                "endpoint": row["endpoint"],
                "retry_index": row["retry_index"],
                "provenance": row.get("provenance"),
                "request": request,
            }
        )
    return "".join(
        json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
        for row in result
    ).encode("utf-8")


def experiment_files(phase, prefix, artifacts):
    """Reconstruct exact archived bytes under stable, descriptive filenames."""
    stem = "rag_collection" if phase == "2.3" else prefix
    mapping = {
        "raw_responses.jsonl": f"{prefix}_raw_responses.jsonl",
        "normalized_responses.jsonl": f"{stem}_results.jsonl",
        "http_events.jsonl": f"{prefix}_http_events.jsonl",
        "configuration.json": f"{stem}_config.json",
        "summary.json": f"{stem}_summary.json",
    }
    result = {name: artifacts[original].data for name, original in mapping.items()}
    result["requests.jsonl"] = request_view(result["raw_responses.jsonl"])
    return result
