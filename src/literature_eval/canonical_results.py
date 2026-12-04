"""Deterministic, offline canonical view of the approved Phase 3 results."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import statistics
import tempfile
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from literature_eval.artifact_integrity import VerifiedArtifact, verify_snapshot

INPUT_FINGERPRINT = "d73774a6743df8b903b0e58af1dedd3f57ae16b0da4a65f4344e60616764caf4"
STANDARD_METRICS = (
    "context_precision_with_reference",
    "context_recall",
    "faithfulness",
    "answer_relevancy",
    "factual_correctness",
)
CONDITIONAL_IDS = {"Q-092", "Q-096", "Q-097"}


def _rows(artifact: VerifiedArtifact) -> list[dict[str, Any]]:
    output = []
    for number, line in enumerate(artifact.data.decode("utf-8").split("\n"), 1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(
                f"Non-object JSONL row in {artifact.snapshot}/{artifact.name}:{number}"
            )
        output.append(value)
    return output


def _json(artifact: VerifiedArtifact) -> dict[str, Any]:
    value = json.loads(artifact.data)
    if not isinstance(value, dict):
        raise ValueError(f"Expected object in {artifact.snapshot}/{artifact.name}")
    return value


def _keyed(
    rows: Iterable[dict[str, Any]], fields: tuple[str, ...]
) -> dict[tuple[Any, ...], dict[str, Any]]:
    output = {}
    for row in rows:
        key = tuple(row.get(field) for field in fields)
        if key in output:
            raise ValueError(f"Duplicate canonical source key: {key}")
        output[key] = row
    return output


def _score(value: Any, metric: str, *, applicable: bool) -> float | None:
    if not applicable:
        if value is not None:
            raise ValueError(f"N/A score must be null: {metric}")
        return None
    if type(value) not in {int, float} or not math.isfinite(value):
        raise ValueError(f"Missing or nonfinite score: {metric}")
    lower = -1.0 if metric == "answer_relevancy" else 0.0
    if not lower - 1e-9 <= float(value) <= 1.0 + 1e-9:
        raise ValueError(f"Unexpected score range: {metric}")
    return float(value)


def _metadata(question: Mapping[str, Any]) -> dict[str, Any]:
    documents = question.get("source_documents", [])
    if not isinstance(documents, list):
        raise ValueError("Invalid source-document metadata")
    return {
        "question_type": question["question_type"],
        "difficulty": question["difficulty"],
        "answerability_classification": question["answerability_classification"],
        "answerable": question["question_type"] != "unanswerable",
        "categories": question.get("categories", []),
        "source_document_ids": question.get("source_document_ids", []),
        "source_documents": [
            {
                "document_id": row.get("document_id"),
                "sha256": row.get("sha256"),
                "categories": row.get("categories", []),
            }
            for row in documents
            if isinstance(row, dict)
        ],
    }


def load_canonical_results(review: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load only approved active configurations and apply the frozen reporting policy."""
    freeze = json.loads(
        (review.parent / "docs/judge-results-freeze.json").read_text(encoding="utf-8")
    )
    if freeze.get("status") != "approved" or freeze.get("input_fingerprint") != INPUT_FINGERPRINT:
        raise ValueError("Approved Phase 3 freeze provenance mismatch")
    snapshots = {
        name: verify_snapshot(review / name)
        for name in ("phase3.2", "phase3.5.1", "phase3.6.1", "phase3.7.3.1")
    }
    questions = _keyed(
        _rows(snapshots["phase3.2"]["ragas_evaluation_inputs.jsonl"]), ("question_id",)
    )
    expected_ids = {f"Q-{number:03d}" for number in range(1, 101)}
    if set(questions) != {(question_id,) for question_id in expected_ids}:
        raise ValueError("Canonical input question coverage mismatch")
    active_fingerprints = {
        "primary": freeze["primary_config_fingerprint"],
        "secondary": freeze["secondary_config_fingerprint"],
    }
    score_rows = _rows(snapshots["phase3.6.1"]["ragas_scores.jsonl"])
    active_standard = _keyed(
        (
            row
            for row in score_rows
            if row.get("judge_role") in active_fingerprints
            and row.get("config_fingerprint") == active_fingerprints[row["judge_role"]]
        ),
        ("judge_role", "question_id", "metric"),
    )
    if len(active_standard) != 1000:
        raise ValueError("Active standard score grid must contain 1,000 rows")
    corrected = {}
    for role in ("primary", "secondary"):
        artifact = snapshots["phase3.7.3.1"][f"ragas_relevancy_sensitivity_{role}.jsonl"]
        approved = freeze["corrected_relevancy_configs"][role]
        rows = [
            row
            for row in _rows(artifact)
            if row.get("judge_role") == role and row.get("config_fingerprint") == approved
        ]
        corrected[role] = _keyed(rows, ("question_id",))
        if len(corrected[role]) != 93:
            raise ValueError(f"Corrected Answer Relevancy coverage mismatch: {role}")
        if any(
            row.get("status") != "success"
            or row.get("input_fingerprint") != INPUT_FINGERPRINT
            or row.get("metric") != "answer_relevancy"
            or len(set(row.get("distinct_successful_reverse_request_keys", []))) < 3
            for row in rows
        ):
            raise ValueError(f"Incompatible corrected Answer Relevancy row: {role}")
    canonical = []
    applicable_counts: Counter[str] = Counter()
    not_applicable_counts: Counter[str] = Counter()
    for role in ("primary", "secondary"):
        for question_id in sorted(expected_ids):
            question = questions[(question_id,)]
            metadata = _metadata(question)
            for metric in STANDARD_METRICS:
                source = active_standard[(role, question_id, metric)]
                applicable = bool(source.get("applicable"))
                expected_applicable = metadata["answerable"] or (
                    question_id in CONDITIONAL_IDS
                    and metric in {"faithfulness", "answer_relevancy"}
                )
                if applicable != expected_applicable:
                    raise ValueError(
                        f"Metric applicability mismatch: {role}/{question_id}/{metric}"
                    )
                if source.get("input_fingerprint") != INPUT_FINGERPRINT or source.get("status") != (
                    "success" if applicable else "not_applicable"
                ):
                    raise ValueError(f"Incompatible standard score: {role}/{question_id}/{metric}")
                original_score = _score(source.get("score"), metric, applicable=applicable)
                selected_source = "review/phase3.6.1/ragas_scores.jsonl"
                selected_config = source["config_fingerprint"]
                selected_record = source
                selected_score = original_score
                reporting_policy = "approved_standard"
                if metric == "answer_relevancy" and applicable:
                    replacement = corrected[role].get((question_id,))
                    if replacement is None:
                        raise ValueError(
                            f"Missing corrected Answer Relevancy: {role}/{question_id}"
                        )
                    selected_score = _score(replacement.get("score"), metric, applicable=True)
                    selected_source = (
                        f"review/phase3.7.3.1/ragas_relevancy_sensitivity_{role}.jsonl"
                    )
                    selected_config = replacement["config_fingerprint"]
                    selected_record = replacement
                    reporting_policy = "corrected_separate_reverse_requests"
                canonical.append(
                    {
                        "question_id": question_id,
                        "judge_role": role,
                        "metric": metric,
                        "metric_family": "standard_ragas",
                        "applicable": applicable,
                        "status": "success" if applicable else "not_applicable",
                        "score": selected_score,
                        "original_score": original_score,
                        "reporting_policy": reporting_policy,
                        "source_artifact": selected_source,
                        "source_record_id": selected_record.get("record_id"),
                        "configuration_fingerprint": selected_config,
                        "original_source_artifact": "review/phase3.6.1/ragas_scores.jsonl",
                        "original_configuration_fingerprint": source["config_fingerprint"],
                        "input_fingerprint": source["input_fingerprint"],
                        "result_origin": selected_record.get("result_origin"),
                        "recovery_provenance": selected_record.get("embedding_recovery"),
                        **metadata,
                    }
                )
                (applicable_counts if applicable else not_applicable_counts)[role] += 1
    direct_artifact = snapshots["phase3.5.1"]["ragas_direct_relevancy_results.jsonl"]
    direct = _keyed(_rows(direct_artifact), ("question_id",))
    if len(direct) != 93:
        raise ValueError("Direct Response Relevancy coverage mismatch")
    expected_direct = {
        (question_id,)
        for question_id in expected_ids
        if questions[(question_id,)]["question_type"] != "unanswerable"
        or question_id in CONDITIONAL_IDS
    }
    if set(direct) != expected_direct or any(
        row.get("status") != "success"
        or row.get("input_fingerprint") != INPUT_FINGERPRINT
        or row.get("judge_role") != "primary"
        or row.get("metric") != "direct_response_relevancy"
        for row in direct.values()
    ):
        raise ValueError("Incompatible Direct Response Relevancy records")
    for (question_id,), source in sorted(direct.items()):
        score = _score(source.get("score"), "direct_response_relevancy", applicable=True)
        canonical.append(
            {
                "question_id": question_id,
                "judge_role": "primary",
                "metric": "direct_response_relevancy",
                "metric_family": "supplementary_direct_relevancy",
                "applicable": True,
                "status": "success",
                "score": score,
                "original_score": score,
                "reporting_policy": "distinct_from_ragas_answer_relevancy",
                "source_artifact": "review/phase3.5.1/ragas_direct_relevancy_results.jsonl",
                "source_record_id": source.get("record_id"),
                "configuration_fingerprint": source["config_fingerprint"],
                "original_source_artifact": None,
                "original_configuration_fingerprint": None,
                "input_fingerprint": source["input_fingerprint"],
                "result_origin": source.get("result_origin"),
                "recovery_provenance": None,
                **_metadata(questions[(question_id,)]),
            }
        )
        applicable_counts["primary"] += 1
    abstention = _rows(snapshots["phase3.6.1"]["ragas_abstention_results.jsonl"])
    abstention_by_key = _keyed(
        (
            row
            for row in abstention
            if row.get("judge_role") in active_fingerprints
            and row.get("config_fingerprint") == active_fingerprints[row["judge_role"]]
        ),
        ("judge_role", "question_id"),
    )
    if len(abstention_by_key) != 20:
        raise ValueError("Structured abstention coverage mismatch")
    if any(
        row.get("status") != "success"
        or row.get("input_fingerprint") != INPUT_FINGERPRINT
        or row.get("metric") != "structured_abstention"
        or questions[(row["question_id"],)]["question_type"] != "unanswerable"
        for row in abstention_by_key.values()
    ):
        raise ValueError("Incompatible structured abstention records")
    for (role, question_id), source in sorted(abstention_by_key.items()):
        canonical.append(
            {
                "question_id": question_id,
                "judge_role": role,
                "metric": "structured_abstention",
                "metric_family": "structured_abstention",
                "applicable": True,
                "status": "success",
                "score": 1.0 if source.get("behavior_met") is True else 0.0,
                "original_score": None,
                "reporting_policy": "behavior_not_factual_correctness",
                "source_artifact": "review/phase3.6.1/ragas_abstention_results.jsonl",
                "source_record_id": source.get("record_id"),
                "configuration_fingerprint": source["config_fingerprint"],
                "original_source_artifact": None,
                "original_configuration_fingerprint": None,
                "input_fingerprint": source["input_fingerprint"],
                "result_origin": source.get("result_origin"),
                "recovery_provenance": None,
                **_metadata(questions[(question_id,)]),
            }
        )
        applicable_counts[role] += 1
    if applicable_counts != Counter({"primary": 559, "secondary": 466}):
        raise ValueError(f"Canonical applicable assessment counts mismatch: {applicable_counts}")
    if not_applicable_counts != Counter({"primary": 44, "secondary": 44}):
        raise ValueError(f"Canonical N/A counts mismatch: {not_applicable_counts}")
    canonical.sort(key=lambda row: (row["judge_role"], row["question_id"], row["metric"]))
    means = {}
    for role in ("primary", "secondary"):
        means[role] = {}
        for metric in STANDARD_METRICS:
            values = [
                row["score"]
                for row in canonical
                if row["judge_role"] == role and row["metric"] == metric and row["answerable"]
            ]
            if len(values) != 90 or any(value is None for value in values):
                raise ValueError(f"Answerable denominator mismatch: {role}/{metric}")
            means[role][metric] = statistics.mean(values)
    summary = {
        "status": "verified",
        "input_fingerprint": INPUT_FINGERPRINT,
        "row_count": len(canonical),
        "applicable_assessments": dict(applicable_counts),
        "not_applicable_standard_rows": dict(not_applicable_counts),
        "standard_rows_per_judge": {"primary": 500, "secondary": 500},
        "standard_applicable_per_judge": {"primary": 456, "secondary": 456},
        "direct_response_relevancy": 93,
        "structured_abstention_per_judge": {"primary": 10, "secondary": 10},
        "corrected_answer_relevancy_per_judge": {"primary": 93, "secondary": 93},
        "historical_standard_rows_excluded": len(score_rows) - len(active_standard),
        "answerable_means": means,
    }
    if summary["historical_standard_rows_excluded"] != 30:
        raise ValueError("Historical pilot exclusion count mismatch")
    return canonical, summary


def _atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as out:
        temporary = Path(out.name)
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    temporary.chmod(0o600)
    os.replace(temporary, path)


def write_canonical_results(review: Path, output: Path) -> dict[str, Any]:
    rows, summary = load_canonical_results(review)
    jsonl = "".join(
        json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n" for row in rows
    ).encode("utf-8")
    csv_buffer = io.StringIO(newline="")
    fields = [
        "question_id",
        "judge_role",
        "metric",
        "metric_family",
        "applicable",
        "status",
        "score",
        "original_score",
        "question_type",
        "difficulty",
        "answerability_classification",
        "answerable",
        "categories",
        "source_document_ids",
        "reporting_policy",
        "source_artifact",
        "source_record_id",
        "configuration_fingerprint",
        "input_fingerprint",
    ]
    writer = csv.DictWriter(csv_buffer, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        csv_row = dict(row)
        for field in ("categories", "source_document_ids"):
            csv_row[field] = json.dumps(row[field], ensure_ascii=False, separators=(",", ":"))
        writer.writerow(csv_row)
    csv_data = csv_buffer.getvalue().encode("utf-8")
    jsonl_path = output / "canonical_phase3_results.jsonl"
    csv_path = output / "canonical_phase3_results.csv"
    manifest_path = output / "canonical_phase3_results_manifest.json"
    _atomic(jsonl_path, jsonl)
    _atomic(csv_path, csv_data)
    manifest = {
        **summary,
        "schema_version": "1.0.0",
        "artifacts": [
            {
                "path": jsonl_path.name,
                "bytes": len(jsonl),
                "sha256": hashlib.sha256(jsonl).hexdigest(),
                "format": "JSON Lines",
            },
            {
                "path": csv_path.name,
                "bytes": len(csv_data),
                "sha256": hashlib.sha256(csv_data).hexdigest(),
                "format": "CSV",
            },
        ],
        "score_schema": {
            "score": "approved reporting value; null means explicitly not applicable",
            "original_score": "original standard Ragas value retained for sensitivity",
            "source_artifact": "tracked review artifact supplying score",
            "configuration_fingerprint": "approved source configuration",
        },
    }
    _atomic(
        manifest_path,
        (json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n").encode(),
    )
    return manifest
