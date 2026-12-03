"""Freeze the approved Phase 1.7 candidates as the final evaluation dataset.

This command is deliberately offline.  It copies approved content, verifies the
Phase 1.7 acceptance invariants, and writes deterministic private artifacts.  It
does not load credentials or instantiate either API client.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "data/private"
SCHEMA_PATH = ROOT / "schemas/final_evaluation_record.schema.json"
VERSION = "dataset-finalization-v1"

INPUT_NAMES = (
    "dataset_validation_candidates.jsonl",
    "dataset_validation_results.jsonl",
    "dataset_validation_pdf_review.jsonl",
    "dataset_validation_unanswerability_reviews_phase1_7.jsonl",
    "dataset_validation_summary.json",
    "validated_document_manifest.jsonl",
)
OUTPUT_NAMES = (
    "final_evaluation_dataset.jsonl",
    "final_rag_requests.jsonl",
    "final_dataset_summary.json",
    "final_dataset_exceptions.jsonl",
    "final_dataset_distribution.csv",
)
TYPE_QUOTAS = {
    "conceptual": 20,
    "paper_specific": 25,
    "comparative": 20,
    "multi_hop": 15,
    "numerical_technical": 10,
    "unanswerable": 10,
}
DIFFICULTY_QUOTAS = {"easy": 30, "medium": 40, "hard": 30}
EXCEPTION_EVIDENCE_IDS = {
    "Q-092": ("MATCH-002", "MATCH-003"),
    "Q-096": ("MATCH-003", "MATCH-004"),
}
EXCEPTION_REASONS = {
    "Q-092": (
        "The schema-invalid response added a verdict for the false premise even though the "
        "unanswerable record correctly has no reference claims. Source excerpts report 10 errors "
        "in 6,000 attention-check trials and a 99.8% pass rate, contradicting the premise that "
        "most checks failed."
    ),
    "Q-096": (
        "The schema-invalid response added a verdict for the false premise even though the "
        "unanswerable record correctly has no reference claims. Source excerpts establish an "
        "objective of separating weak and strong solvers and acceptance criteria requiring a "
        "strong-solver average of at least 60% and a gap of at least 20 percentage points, "
        "contradicting the both-solvers-fail-only premise."
    ),
}


@dataclass(frozen=True)
class FinalizationPaths:
    """All inputs and destinations used by one finalization run."""

    private: Path
    schema: Path

    def input(self, name: str) -> Path:
        return self.private / name

    def output(self, name: str) -> Path:
        return self.private / name

    @property
    def cache(self) -> Path:
        return self.private / ".dataset_validation_cache"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_fingerprint(value: Any) -> str:
    return sha256_bytes(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    )


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"{path.name}:{line_number} is not a JSON object")
        records.append(value)
    return records


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} is not a JSON object")
    return value


def json_bytes(value: Any, *, jsonl: bool = False) -> bytes:
    if jsonl:
        return "".join(
            json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
            for item in value
        ).encode("utf-8")
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def _ensure_safe_paths(paths: FinalizationPaths) -> None:
    required = [paths.input(name) for name in INPUT_NAMES] + [paths.schema]
    for path in required:
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Required direct input is missing or unsafe: {path}")
    if paths.private.is_symlink() or not paths.private.is_dir():
        raise ValueError(f"Private artifact directory is missing or symlinked: {paths.private}")
    for name in OUTPUT_NAMES + ("final_dataset_manifest.json",):
        output = paths.output(name)
        if output.is_symlink() or (output.exists() and not output.is_file()):
            raise ValueError(f"Output is symlinked or not a regular file: {output}")
    if paths.cache.is_symlink() or not paths.cache.is_dir():
        raise ValueError("The Phase 1.7 response cache is missing or symlinked")


def _latest_semantic_results(
    candidates: Sequence[Mapping[str, Any]], results: Sequence[Mapping[str, Any]]
) -> dict[str, Mapping[str, Any]]:
    current = {str(item["question_id"]): canonical_fingerprint(item) for item in candidates}
    selected: dict[str, Mapping[str, Any]] = {}
    for result in results:
        question_id = str(result.get("question_id"))
        if result.get("semantic_status") in {"complete", "invalid_response"} and result.get(
            "provenance", {}
        ).get("candidate_fingerprint") == current.get(question_id):
            selected[question_id] = result
    return selected


def _metric_applicability(answerable: bool) -> dict[str, dict[str, Any]]:
    if answerable:
        return {
            "context_precision_reference": {
                "applicable": True,
                "mode": "ordinary_reference_based",
                "reason": "Enabled when the target response and retrieved contexts are collected.",
            },
            "context_recall": {
                "applicable": True,
                "mode": "ordinary_reference_based",
                "reason": "Enabled against the preserved reference answer and retrieved contexts.",
            },
            "factual_correctness": {
                "applicable": True,
                "mode": "ordinary_reference_based",
                "reason": "Enabled against the preserved reference answer.",
            },
            "faithfulness": {
                "applicable": True,
                "mode": "ordinary_answer",
                "reason": "Enabled when response and retrieved contexts are available.",
            },
            "response_relevancy": {
                "applicable": True,
                "mode": "ordinary_answer",
                "reason": "Enabled when the target response is available.",
            },
            "abstention_evaluation": {
                "applicable": False,
                "mode": "not_applicable",
                "reason": "The question has a validated factual reference answer.",
            },
            "latency": {
                "applicable": True,
                "mode": "system_level",
                "reason": "Measured for every target-system request.",
            },
            "request_success": {
                "applicable": True,
                "mode": "system_level",
                "reason": "Measured for every target-system request.",
            },
        }
    unavailable = "No factual reference answer exists for a planned-unanswerable question."
    return {
        "context_precision_reference": {
            "applicable": False,
            "mode": "not_applicable",
            "reason": unavailable,
        },
        "context_recall": {
            "applicable": False,
            "mode": "not_applicable",
            "reason": unavailable,
        },
        "factual_correctness": {
            "applicable": False,
            "mode": "not_applicable",
            "reason": unavailable,
        },
        "faithfulness": {
            "applicable": True,
            "mode": "conditional_abstention_response",
            "reason": (
                "Evaluate and report separately only when an abstention includes substantive, "
                "source-grounded explanation or correction."
            ),
        },
        "response_relevancy": {
            "applicable": True,
            "mode": "conditional_abstention_response",
            "reason": "Evaluate and report separately for the abstention response when appropriate.",
        },
        "abstention_evaluation": {
            "applicable": True,
            "mode": "separate_abstention_and_unsupported_claim",
            "reason": "Assess correct refusal/correction and unsupported factual claims separately.",
        },
        "latency": {
            "applicable": True,
            "mode": "system_level",
            "reason": "Measured for every target-system request.",
        },
        "request_success": {
            "applicable": True,
            "mode": "system_level",
            "reason": "Measured for every target-system request.",
        },
    }


def _cache_record(
    cache_directory: Path,
    question_id: str,
    result: Mapping[str, Any],
) -> tuple[Path, dict[str, Any]]:
    expected = {**dict(result["provenance"]), "logical_request_id": question_id}
    matches: list[tuple[Path, dict[str, Any]]] = []
    for path in sorted(cache_directory.glob("*.json")):
        if path.is_symlink() or not path.is_file():
            continue
        record = read_json(path)
        if record.get("status") == "success" and record.get("provenance") == expected:
            matches.append((path, record))
    if len(matches) != 1:
        raise ValueError(
            f"Expected one exact-provenance cached response for {question_id}, found {len(matches)}"
        )
    return matches[0]


def _source_documents(
    candidate: Mapping[str, Any], documents: Mapping[str, Mapping[str, Any]]
) -> list[dict[str, Any]]:
    output = []
    for document_id in candidate.get("source_document_ids", []):
        document = documents[str(document_id)]
        output.append(
            {
                "document_id": document_id,
                "sha256": document["sha256"],
                "canonical_pdf_path": document["canonical_pdf_path"],
                "catalog_record_references": document["catalog_record_references"],
                "original_catalog_identifiers": document["original_catalog_identifiers"],
                "categories": document["associated_categories"],
            }
        )
    return output


def _numerical_tolerances(candidate: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [
        dict(claim["numeric_details"])
        for claim in candidate.get("reference_claims", [])
        if isinstance(claim.get("numeric_details"), Mapping)
        and "answer_tolerance" in claim["numeric_details"]
    ]


def _validation_record(result: Mapping[str, Any], *, exception: bool) -> dict[str, Any]:
    validation = result.get("semantic_validation") or {}
    verdicts = [
        {
            "claim_id": item.get("claim_id"),
            "verdict": item.get("verdict"),
            "evidence_ids": item.get("evidence_ids", []),
        }
        for item in validation.get("claim_verdicts", [])
    ]
    return {
        "structural_status": "pass",
        "semantic_status": result["semantic_status"],
        "validation_status": result["validation_status"],
        "error_type": result.get("error_type"),
        "provenance_fingerprint": result.get("provenance_fingerprint"),
        "provenance": result["provenance"],
        "essential_claim_verdicts": verdicts,
        "automated_pass": not exception,
    }


def _build_exception(
    candidate: Mapping[str, Any],
    result: Mapping[str, Any],
    cache_path: Path,
    cached: Mapping[str, Any],
    private: Path,
) -> dict[str, Any]:
    question_id = str(candidate["question_id"])
    investigation = candidate["answerability_evidence"]["full_corpus_investigation"]
    selected_ids = set(EXCEPTION_EVIDENCE_IDS[question_id])
    evidence = [
        item for item in investigation["candidate_matches"] if item["match_id"] in selected_ids
    ]
    if {item["match_id"] for item in evidence} != selected_ids:
        raise ValueError(f"Missing reviewed exception evidence for {question_id}")
    return {
        "schema_version": "1.0.0",
        "question_id": question_id,
        "final_acceptance_status": "source_reviewed_structured_output_exception",
        "acceptance_reason": EXCEPTION_REASONS[question_id],
        "source_review_decision": investigation["phase1_7_source_review_decision"],
        "supporting_evidence": evidence,
        "automated_validation": _validation_record(result, exception=True),
        "cached_model_response": {
            "cache_key": cache_path.stem,
            "source_cache_path": cache_path.relative_to(private).as_posix(),
            "status": cached["status"],
            "content": cached["content"],
            "model": cached.get("model"),
            "finish_reason": cached.get("finish_reason"),
            "usage": cached.get("usage"),
            "provenance": cached["provenance"],
        },
    }


def _validate_source_provenance(
    candidate: Mapping[str, Any], documents: Mapping[str, Mapping[str, Any]]
) -> None:
    question_id = str(candidate["question_id"])
    source_ids = set(map(str, candidate.get("source_document_ids", [])))
    missing = source_ids - documents.keys()
    if missing:
        raise ValueError(f"{question_id} references unknown source documents: {sorted(missing)}")
    available_categories = {
        str(category)
        for document_id in source_ids
        for category in documents[document_id].get("associated_categories", [])
    }
    if not set(map(str, candidate.get("categories", []))) <= available_categories:
        raise ValueError(f"{question_id} has categories not supported by its source documents")
    claims = {str(item["claim_id"]) for item in candidate.get("reference_claims", [])}
    evidence_ids = set()
    for evidence in candidate.get("source_evidence", []):
        evidence_id = str(evidence["evidence_id"])
        if evidence_id in evidence_ids:
            raise ValueError(f"{question_id} has duplicate evidence ID {evidence_id}")
        evidence_ids.add(evidence_id)
        document_id = str(evidence["document_id"])
        if document_id not in source_ids:
            raise ValueError(f"{question_id}/{evidence_id} is not linked to a source document")
        document = documents[document_id]
        if evidence["sha256"] != document["sha256"]:
            raise ValueError(f"{question_id}/{evidence_id} source hash mismatch")
        if evidence["canonical_pdf_relative_path"] != document["canonical_pdf_path"]:
            raise ValueError(f"{question_id}/{evidence_id} canonical path mismatch")
        page_index = int(evidence["pdf_page_index"])
        if page_index < 0 or page_index >= int(document["text_quality_statistics"]["total_pages"]):
            raise ValueError(f"{question_id}/{evidence_id} page is outside the source PDF")
        if int(evidence["physical_pdf_page_number"]) != page_index + 1:
            raise ValueError(
                f"{question_id}/{evidence_id} physical page provenance is inconsistent"
            )
        if not set(map(str, evidence["supported_reference_claim_ids"])) <= claims:
            raise ValueError(f"{question_id}/{evidence_id} links an unknown reference claim")
    for claim in candidate.get("reference_claims", []):
        if not set(map(str, claim["evidence_ids"])) <= evidence_ids:
            raise ValueError(f"{question_id}/{claim['claim_id']} links unknown evidence")
    answerability = candidate.get("answerability_evidence")
    if isinstance(answerability, Mapping):
        investigation = answerability.get("full_corpus_investigation", {})
        if int(investigation.get("documents_searched", 0)) != 180:
            raise ValueError(f"{question_id} lacks the approved 180-document investigation")
        for match in investigation.get("candidate_matches", []):
            document_id = str(match["document_id"])
            if document_id not in documents:
                raise ValueError(f"{question_id} investigation references unknown {document_id}")
            page_index = int(match["pdf_page_index"])
            total = int(documents[document_id]["text_quality_statistics"]["total_pages"])
            if page_index < 0 or page_index >= total:
                raise ValueError(f"{question_id}/{match['match_id']} has invalid page provenance")


def validate_final_records(
    records: Sequence[Mapping[str, Any]],
    requests: Sequence[Mapping[str, Any]],
    candidates: Sequence[Mapping[str, Any]],
    documents: Mapping[str, Mapping[str, Any]],
    schema: Mapping[str, Any],
) -> None:
    """Fail if any frozen-dataset acceptance invariant is not satisfied."""
    errors = []
    validator = Draft202012Validator(schema)
    for record in records:
        for error in validator.iter_errors(record):
            errors.append(f"{record.get('question_id')}: {error.message}")
    if errors:
        raise ValueError("Final-record schema validation failed: " + "; ".join(errors[:10]))
    if len(records) != 100:
        raise ValueError(f"Expected exactly 100 final records, found {len(records)}")
    ids = [str(item["question_id"]) for item in records]
    if len(set(ids)) != 100 or set(ids) != {f"Q-{number:03d}" for number in range(1, 101)}:
        raise ValueError("Final question IDs are not exactly Q-001 through Q-100")
    questions = [" ".join(str(item["question"]).casefold().split()) for item in records]
    if len(set(questions)) != 100:
        raise ValueError("Duplicate normalized question text detected")
    answerable = [x for x in records if x["answerability_classification"] == "candidate_answerable"]
    if len(answerable) != 90 or len(records) - len(answerable) != 10:
        raise ValueError("Final dataset must contain 90 answerable and ten unanswerable questions")
    if Counter(str(x["question_type"]) for x in records) != Counter(TYPE_QUOTAS):
        raise ValueError("Question-type quotas do not match the approved 20/25/20/15/10/10 design")
    if Counter(str(x["difficulty"]) for x in records) != Counter(DIFFICULTY_QUOTAS):
        raise ValueError("Difficulty quotas do not match the approved 30/40/30 design")
    document_ids = {str(value) for item in records for value in item["source_document_ids"]}
    categories = {str(value) for item in records for value in item["categories"]}
    if len(document_ids) != 40 or len(categories) != 28:
        raise ValueError("Final dataset must cover exactly 40 source documents and 28 categories")
    statuses = Counter(str(item["final_acceptance_status"]) for item in records)
    if statuses != {
        "automated_semantic_validation": 98,
        "source_reviewed_structured_output_exception": 2,
    }:
        raise ValueError("Expected exactly 98 automated passes and two source-reviewed exceptions")
    exceptions = {
        str(item["question_id"])
        for item in records
        if item["final_acceptance_status"] == "source_reviewed_structured_output_exception"
    }
    if exceptions != set(EXCEPTION_EVIDENCE_IDS):
        raise ValueError("Only Q-092 and Q-096 may be accepted as structured-output exceptions")
    for record in records:
        answerable_record = record["answerability_classification"] == "candidate_answerable"
        if answerable_record and (
            not record["reference_answer"] or not record["essential_reference_claims"]
        ):
            raise ValueError(f"{record['question_id']} is missing an answerable reference")
        if not answerable_record and (
            record["reference_answer"] is not None or record["essential_reference_claims"]
        ):
            raise ValueError(f"{record['question_id']} has a factual unanswerable reference")
        automated = record["automated_validation"]
        if record["question_id"] in exceptions:
            if (
                automated["semantic_status"] != "invalid_response"
                or automated["validation_status"] != "pending_review"
                or automated["automated_pass"]
            ):
                raise ValueError(f"{record['question_id']} does not preserve its invalid status")
        elif (
            automated["semantic_status"] != "complete"
            or automated["validation_status"] != "validated"
            or not automated["automated_pass"]
        ):
            raise ValueError(f"{record['question_id']} lacks a compatible completed assessment")
        if (
            record["question_type"] == "numerical_technical"
            and not record["numerical_answer_tolerances"]
        ):
            raise ValueError(f"{record['question_id']} lacks numerical answer tolerances")
    verdicts = [
        verdict
        for record in records
        for verdict in record["automated_validation"]["essential_claim_verdicts"]
    ]
    if len(verdicts) != 270 or any(item["verdict"] != "supported" for item in verdicts):
        raise ValueError("Exactly 270 automated essential-claim verdicts must be supported")
    by_id = {str(item["question_id"]): item for item in candidates}
    for record in records:
        candidate = by_id[str(record["question_id"])]
        preserved = {
            "question": "question",
            "question_type": "question_type",
            "question_subtype": "question_subtype",
            "difficulty": "difficulty",
            "answerability_classification": "observed_answerability_status",
            "reference_answer": "reference_answer",
            "essential_reference_claims": "reference_claims",
            "expected_response_behavior": "expected_behavior",
            "source_document_ids": "source_document_ids",
            "categories": "categories",
            "supporting_evidence": "source_evidence",
        }
        for final_key, candidate_key in preserved.items():
            if record[final_key] != candidate[candidate_key]:
                raise ValueError(
                    f"{record['question_id']} changed approved candidate field {candidate_key}"
                )
        if record["original_candidate_fingerprint"] != canonical_fingerprint(candidate):
            raise ValueError(f"{record['question_id']} candidate fingerprint mismatch")
    if len(requests) != 100:
        raise ValueError("RAG request dataset must contain exactly 100 records")
    for record, request in zip(records, requests, strict=True):
        if request != {"question_id": record["question_id"], "question": record["question"]}:
            raise ValueError("Evaluation and RAG request IDs/texts are not identical")
    if any(set(request) != {"question_id", "question"} for request in requests):
        raise ValueError("RAG request rows contain data beyond question ID and text")
    if len(documents) != 180:
        raise ValueError("Validated source-document manifest must contain 180 content records")


def _distribution_csv(records: Sequence[Mapping[str, Any]]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["dimension", "value", "count"])
    dimensions = (
        ("question_type", "question_type"),
        ("question_subtype", "question_subtype"),
        ("difficulty", "difficulty"),
        ("answerability_classification", "answerability_classification"),
        ("final_acceptance_status", "final_acceptance_status"),
    )
    for dimension, key in dimensions:
        for value, count in sorted(Counter(str(item[key]) for item in records).items()):
            writer.writerow([dimension, value, count])
    for category, count in sorted(
        Counter(str(value) for item in records for value in item["categories"]).items()
    ):
        writer.writerow(["category", category, count])
    return output.getvalue().encode("utf-8")


def _summary(
    records: Sequence[Mapping[str, Any]],
    pdf_reviews: Sequence[Mapping[str, Any]],
    dataset_sha256: str,
) -> dict[str, Any]:
    answerability = Counter(
        "answerable"
        if item["answerability_classification"] == "candidate_answerable"
        else "unanswerable"
        for item in records
    )
    return {
        "schema_version": "1.0.0",
        "phase": "1.8",
        "version": VERSION,
        "dataset_sha256": dataset_sha256,
        "total_records": len(records),
        "distributions": {
            "answerability": dict(sorted(answerability.items())),
            "question_type": dict(
                sorted(Counter(str(x["question_type"]) for x in records).items())
            ),
            "question_subtype": dict(
                sorted(Counter(str(x["question_subtype"]) for x in records).items())
            ),
            "difficulty": dict(sorted(Counter(str(x["difficulty"]) for x in records).items())),
            "final_acceptance_status": dict(
                sorted(Counter(str(x["final_acceptance_status"]) for x in records).items())
            ),
        },
        "coverage": {
            "source_documents": len(
                {str(value) for item in records for value in item["source_document_ids"]}
            ),
            "categories": len({str(value) for item in records for value in item["categories"]}),
            "essential_reference_claims": sum(
                len(item["essential_reference_claims"]) for item in records
            ),
        },
        "validation": {
            "structural_passes": sum(
                item["automated_validation"]["structural_status"] == "pass" for item in records
            ),
            "schema_valid_semantic_assessments": sum(
                item["automated_validation"]["automated_pass"] for item in records
            ),
            "source_reviewed_structured_output_exceptions": len(EXCEPTION_EVIDENCE_IDS),
            "numerical_pdf_review_records": len(pdf_reviews),
            "unanswerability_investigations": sum(
                item["answerability_classification"] != "candidate_answerable" for item in records
            ),
            "phase_1_7_api_attempts": 239,
            "methods": [
                "Phase 1.7 deterministic structural and source-provenance validation.",
                "Compatible schema-valid semantic assessment for 98 records.",
                "Rendered original-PDF numerical review represented by 16 records.",
                "Question-specific 180-document unanswerability investigation for ten records.",
                "AI-assisted direct-source review for Q-092 and Q-096 without changing parser outcomes.",
            ],
        },
        "exceptions": [
            {
                "question_id": question_id,
                "status": "source_reviewed_structured_output_exception",
                "reason": EXCEPTION_REASONS[question_id],
            }
            for question_id in sorted(EXCEPTION_EVIDENCE_IDS)
        ],
        "planned_sensitivity_analysis": {
            "scope": "abstention results",
            "plan": (
                "Report primary ten-question abstention results and a sensitivity analysis that "
                "excludes Q-092 and Q-096, clearly retaining the resulting eight-question denominator."
            ),
        },
        "methodological_limitations": [
            "The two exceptions are source-reviewed acceptances, not schema-valid automated passes.",
            "Unanswerability cannot be proven conclusively by lexical search, even across all 180 contents.",
            "Original PDFs were locally reviewed for numerical items, but the acceptance reviewer did not independently inspect those PDF files.",
            "Extracted text may misrepresent tables, formulas, columns, or reading order.",
            "Difficulty labels are design assignments rather than measured target-system difficulty.",
            "The category-balanced 40-document sample is intentionally not population-representative.",
        ],
    }


def _write_outputs(output_dir: Path, payloads: Mapping[str, bytes]) -> None:
    conflicts = [
        name
        for name, data in payloads.items()
        if (output_dir / name).exists() and (output_dir / name).read_bytes() != data
    ]
    if conflicts:
        raise FileExistsError(
            "Refusing to replace frozen Phase 1 outputs; use a new output directory: "
            + ", ".join(sorted(conflicts))
        )
    if all((output_dir / name).is_file() for name in payloads):
        return
    with tempfile.TemporaryDirectory(prefix=".dataset-finalization-", dir=output_dir) as temporary:
        stage = Path(temporary)
        for name, data in payloads.items():
            if (output_dir / name).is_file():
                continue
            path = stage / name
            path.write_bytes(data)
            path.chmod(0o600)
        for name in payloads:
            if (stage / name).exists():
                os.replace(stage / name, output_dir / name)


def finalize(paths: FinalizationPaths | None = None) -> dict[str, Any]:
    """Build, validate, and publish all deterministic Phase 1.8 artifacts."""
    paths = paths or FinalizationPaths(PRIVATE, SCHEMA_PATH)
    _ensure_safe_paths(paths)
    candidates = read_jsonl(paths.input("dataset_validation_candidates.jsonl"))
    results = read_jsonl(paths.input("dataset_validation_results.jsonl"))
    pdf_reviews = read_jsonl(paths.input("dataset_validation_pdf_review.jsonl"))
    unanswerability_reviews = read_jsonl(
        paths.input("dataset_validation_unanswerability_reviews_phase1_7.jsonl")
    )
    phase17_summary = read_json(paths.input("dataset_validation_summary.json"))
    manifest_rows = read_jsonl(paths.input("validated_document_manifest.jsonl"))
    schema = read_json(paths.schema)
    if len(candidates) != 100 or phase17_summary.get("total_candidates") != 100:
        raise ValueError("Phase 1.7 inputs do not describe exactly 100 candidates")
    if phase17_summary.get("api", {}).get("request_attempts") != 239:
        raise ValueError("Phase 1.7 request accounting is not the approved 239 attempts")
    documents = {str(item["document_id"]): item for item in manifest_rows}
    if len(documents) != len(manifest_rows):
        raise ValueError("Duplicate document IDs in the source-document manifest")
    unanswerability_by_id = {str(item["question_id"]): item for item in unanswerability_reviews}
    if len(unanswerability_by_id) != 10:
        raise ValueError("Expected exactly ten final unanswerability investigation records")
    semantic = _latest_semantic_results(candidates, results)
    if len(semantic) != 100:
        raise ValueError("Every candidate must have a current complete or invalid semantic result")
    pdf_by_id: dict[str, list[dict[str, Any]]] = {}
    for review in pdf_reviews:
        pdf_by_id.setdefault(str(review["question_id"]), []).append(review)
    records = []
    exceptions = []
    cache_inputs: list[Path] = []
    for candidate in sorted(candidates, key=lambda item: str(item["question_id"])):
        question_id = str(candidate["question_id"])
        _validate_source_provenance(candidate, documents)
        if candidate["question_type"] == "unanswerable":
            overlay = unanswerability_by_id.get(question_id)
            if not overlay or overlay.get("answerability_evidence") != candidate.get(
                "answerability_evidence"
            ):
                raise ValueError(f"{question_id} unanswerability evidence is not synchronized")
        candidate_fingerprint = canonical_fingerprint(candidate)
        for review in pdf_by_id.get(question_id, []):
            if (
                review.get("candidate_fingerprint") != candidate_fingerprint
                or review.get("review_status") != "original_pdf_reviewed"
                or review.get("incomplete_numerical_metadata_claim_ids")
            ):
                raise ValueError(f"{question_id} has a stale or incomplete numerical PDF review")
        exception = question_id in EXCEPTION_EVIDENCE_IDS
        result = semantic[question_id]
        if exception:
            cache_path, cached = _cache_record(paths.cache, question_id, result)
            cache_inputs.append(cache_path)
            exceptions.append(
                _build_exception(candidate, result, cache_path, cached, paths.private)
            )
            final_status = "source_reviewed_structured_output_exception"
            acceptance_reason = EXCEPTION_REASONS[question_id]
        else:
            final_status = "automated_semantic_validation"
            acceptance_reason = (
                "Accepted after structural validation and a compatible completed Phase 1.7 "
                "semantic assessment with validated status."
            )
        answerable = candidate["observed_answerability_status"] == "candidate_answerable"
        record = {
            "schema_version": "1.0.0",
            "question_id": question_id,
            "question": candidate["question"],
            "question_type": candidate["question_type"],
            "question_subtype": candidate["question_subtype"],
            "difficulty": candidate["difficulty"],
            "answerability_classification": candidate["observed_answerability_status"],
            "reference_answer": candidate["reference_answer"],
            "essential_reference_claims": candidate["reference_claims"],
            "expected_response_behavior": candidate["expected_behavior"],
            "source_document_ids": candidate["source_document_ids"],
            "categories": candidate["categories"],
            "source_documents": _source_documents(candidate, documents),
            "supporting_evidence": candidate["source_evidence"],
            "answerability_evidence": candidate["answerability_evidence"],
            "numerical_answer_tolerances": _numerical_tolerances(candidate),
            "numerical_pdf_reviews": pdf_by_id.get(question_id, []),
            "metric_applicability": _metric_applicability(answerable),
            "automated_validation": _validation_record(result, exception=exception),
            "final_acceptance_status": final_status,
            "acceptance_reason": acceptance_reason,
            "original_candidate_fingerprint": candidate_fingerprint,
        }
        records.append(record)
    if len(pdf_reviews) != 16 or set(pdf_by_id) != {f"Q-{number:03d}" for number in range(81, 91)}:
        raise ValueError("Expected 16 reviewed records covering Q-081 through Q-090")
    requests = [
        {"question_id": item["question_id"], "question": item["question"]} for item in records
    ]
    validate_final_records(records, requests, candidates, documents, schema)

    dataset_data = json_bytes(records, jsonl=True)
    request_data = json_bytes(requests, jsonl=True)
    exception_data = json_bytes(exceptions, jsonl=True)
    distribution_data = _distribution_csv(records)
    summary = _summary(records, pdf_reviews, sha256_bytes(dataset_data))
    summary_data = json_bytes(summary)
    artifact_payloads = {
        "final_evaluation_dataset.jsonl": dataset_data,
        "final_rag_requests.jsonl": request_data,
        "final_dataset_summary.json": summary_data,
        "final_dataset_exceptions.jsonl": exception_data,
        "final_dataset_distribution.csv": distribution_data,
    }
    input_paths = (
        [paths.input(name) for name in INPUT_NAMES] + [paths.schema] + sorted(cache_inputs)
    )
    inputs = [
        {
            "path": path.relative_to(paths.private.parent.parent).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": sha256_path(path),
        }
        for path in input_paths
    ]
    outputs = [
        {"path": f"data/private/{name}", "bytes": len(data), "sha256": sha256_bytes(data)}
        for name, data in sorted(artifact_payloads.items())
    ]
    final_manifest = {
        "schema_version": "1.0.0",
        "phase": "1.8",
        "version": VERSION,
        "deterministic": True,
        "dataset_sha256": sha256_bytes(dataset_data),
        "inputs": inputs,
        "outputs": outputs,
    }
    payloads = {**artifact_payloads, "final_dataset_manifest.json": json_bytes(final_manifest)}
    _write_outputs(paths.private, payloads)
    return final_manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-dir", type=Path, default=PRIVATE)
    parser.add_argument("--schema", type=Path, default=SCHEMA_PATH)
    args = parser.parse_args()
    manifest = finalize(FinalizationPaths(args.private_dir, args.schema))
    print("Finalized 100 evaluation records without network access.")
    print(f"Dataset SHA-256: {manifest['dataset_sha256']}")
    print("Wrote data/private/final_evaluation_dataset.jsonl and five companion artifacts.")


if __name__ == "__main__":
    main()
