"""Offline cross-artifact consistency checks for the frozen Phases 1--3 evidence."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from literature_eval.artifact_integrity import VerifiedArtifact, verify_snapshot

DATASET_SHA256 = "af55cf52a887a9a8153a271dc6c47fa1a10de9f74ef6b6e1d4cb227ed2dc18d0"
REQUEST_SHA256 = "9bc14b298d81db54711693c7e4b94000d00215874e3d58ffa8f78018dca2a060"
INPUT_FINGERPRINT = "d73774a6743df8b903b0e58af1dedd3f57ae16b0da4a65f4344e60616764caf4"
TYPE_COUNTS = {
    "conceptual": 20,
    "paper_specific": 25,
    "comparative": 20,
    "multi_hop": 15,
    "numerical_technical": 10,
    "unanswerable": 10,
}
DIFFICULTY_COUNTS = {"easy": 30, "medium": 40, "hard": 30}
AMBIGUOUS_IDS = {"Q-053", "Q-060", "Q-063", "Q-082", "Q-083", "Q-089", "Q-090"}


def _rows(artifact: VerifiedArtifact) -> list[dict[str, Any]]:
    return [json.loads(line) for line in artifact.data.decode().split("\n") if line.strip()]


def audit_frozen_dataset(root: Path) -> dict[str, Any]:
    review = root / "review"
    phase1 = verify_snapshot(review / "phase1.8")
    phase2 = verify_snapshot(review / "phase2.3")
    phase3 = verify_snapshot(review / "phase3.2")
    dataset_artifact = phase1["final_evaluation_dataset.jsonl"]
    request_artifact = phase1["final_rag_requests.jsonl"]
    input_artifact = phase3["ragas_evaluation_inputs.jsonl"]
    if dataset_artifact.sha256 != DATASET_SHA256:
        raise ValueError("Approved evaluation dataset fingerprint mismatch")
    if request_artifact.sha256 != REQUEST_SHA256:
        raise ValueError("Approved request dataset fingerprint mismatch")
    if input_artifact.sha256 != INPUT_FINGERPRINT:
        raise ValueError("Approved prepared-input fingerprint mismatch")
    dataset = _rows(dataset_artifact)
    requests = _rows(request_artifact)
    responses = _rows(phase2["rag_collection_results.jsonl"])
    inputs = _rows(input_artifact)
    ids = [f"Q-{number:03d}" for number in range(1, 101)]
    for label, rows in (
        ("dataset", dataset),
        ("requests", requests),
        ("responses", responses),
        ("prepared inputs", inputs),
    ):
        row_ids = [row.get("question_id") for row in rows]
        if row_ids != ids:
            raise ValueError(f"{label} IDs are missing, duplicated, or out of order")
    dataset_by_id = {row["question_id"]: row for row in dataset}
    for other in (requests, responses, inputs):
        for row in other:
            question_id = row["question_id"]
            if row.get("question") != dataset_by_id[question_id]["question"]:
                raise ValueError(f"Question-text mismatch: {question_id}")
    schema = json.loads((root / "schemas/final_evaluation_record.schema.json").read_text())
    validator = Draft202012Validator(schema)
    schema_errors = sorted(
        (row["question_id"], error.message)
        for row in dataset
        for error in validator.iter_errors(row)
    )
    if schema_errors:
        raise ValueError(f"Frozen dataset schema errors: {schema_errors[:3]}")
    if Counter(row["question_type"] for row in dataset) != Counter(TYPE_COUNTS):
        raise ValueError("Question-type distribution mismatch")
    if Counter(row["difficulty"] for row in dataset) != Counter(DIFFICULTY_COUNTS):
        raise ValueError("Difficulty distribution mismatch")
    document_ids = {item for row in dataset for item in row["source_document_ids"]}
    categories = {item for row in dataset for item in row["categories"]}
    claims = sum(len(row["essential_reference_claims"]) for row in dataset)
    if (len(document_ids), len(categories), claims) != (40, 28, 270):
        raise ValueError("Document, category, or essential-claim count mismatch")
    evidence_count = 0
    numerical_review_count = 0
    for row in dataset:
        answerable = row["question_type"] != "unanswerable"
        if answerable != (row["answerability_classification"] == "candidate_answerable"):
            raise ValueError(f"Answerability mismatch: {row['question_id']}")
        if not answerable and (
            row["reference_answer"] is not None
            or row["essential_reference_claims"]
            or row["supporting_evidence"]
        ):
            raise ValueError(f"Fabricated unanswerable reference: {row['question_id']}")
        source_ids = set(row["source_document_ids"])
        if source_ids != {item["document_id"] for item in row["source_documents"]}:
            raise ValueError(f"Source-document referential mismatch: {row['question_id']}")
        evidence = {item["evidence_id"]: item for item in row["supporting_evidence"]}
        if len(evidence) != len(row["supporting_evidence"]):
            raise ValueError(f"Duplicate evidence ID: {row['question_id']}")
        evidence_count += len(evidence)
        for item in evidence.values():
            if item["document_id"] not in source_ids:
                raise ValueError(f"Evidence source mismatch: {row['question_id']}")
            if not isinstance(item.get("pdf_page_index"), int) or item["pdf_page_index"] < 0:
                raise ValueError(f"Invalid evidence page provenance: {row['question_id']}")
        for claim in row["essential_reference_claims"]:
            if not set(claim["evidence_ids"]) <= set(evidence):
                raise ValueError(
                    f"Claim evidence mismatch: {row['question_id']}/{claim['claim_id']}"
                )
            for evidence_id in claim["evidence_ids"]:
                if claim["claim_id"] not in evidence[evidence_id]["supported_reference_claim_ids"]:
                    raise ValueError(f"Evidence back-reference mismatch: {row['question_id']}")
            numeric = claim.get("numeric_details")
            if isinstance(numeric, dict) and "answer_tolerance" in numeric:
                if numeric not in row["numerical_answer_tolerances"]:
                    raise ValueError(f"Numerical tolerance mismatch: {row['question_id']}")
        numerical_review_count += len(row["numerical_pdf_reviews"])
    automated = Counter(row["final_acceptance_status"] for row in dataset)
    exceptions = {
        row["question_id"]
        for row in dataset
        if row["final_acceptance_status"] == "source_reviewed_structured_output_exception"
    }
    if automated != Counter(
        {"automated_semantic_validation": 98, "source_reviewed_structured_output_exception": 2}
    ) or exceptions != {"Q-092", "Q-096"}:
        raise ValueError("Automated/source-reviewed acceptance distinction mismatch")
    if numerical_review_count != 16:
        raise ValueError("Original-PDF numerical evidence review count mismatch")
    cross_comparative = sum(
        row["question_type"] == "comparative" and len(row["source_document_ids"]) > 1
        for row in dataset
    )
    cross_multihop = sum(
        row["question_type"] == "multi_hop" and len(row["source_document_ids"]) > 1
        for row in dataset
    )
    unanswerability = sum(row["answerability_evidence"] is not None for row in dataset)
    if (cross_comparative, cross_multihop, unanswerability) != (10, 8, 10):
        raise ValueError("Cross-document or unanswerability evidence count mismatch")
    starts = sum(
        row.get("event_kind") == "http_attempt_started"
        for row in _rows(phase2["rag_http_events.jsonl"])
    )
    if starts != 200:
        raise ValueError("Approved LiteratureExplorer attempt count mismatch")
    return {
        "status": "verified",
        "dataset_sha256": DATASET_SHA256,
        "request_dataset_sha256": REQUEST_SHA256,
        "prepared_input_fingerprint": INPUT_FINGERPRINT,
        "records": len(dataset),
        "question_types": dict(sorted(Counter(row["question_type"] for row in dataset).items())),
        "difficulty": dict(sorted(Counter(row["difficulty"] for row in dataset).items())),
        "answerable": 90,
        "unanswerable": 10,
        "source_documents": len(document_ids),
        "categories": len(categories),
        "essential_reference_claims": claims,
        "supporting_evidence_records": evidence_count,
        "cross_document_comparative": cross_comparative,
        "cross_document_multi_hop": cross_multihop,
        "automated_semantic_acceptances": automated["automated_semantic_validation"],
        "source_reviewed_exceptions": sorted(exceptions),
        "original_pdf_numerical_review_records": numerical_review_count,
        "unanswerability_investigations": unanswerability,
        "literatureexplorer_historical_attempts": starts,
        "ambiguous_question_ids_preserved": sorted(AMBIGUOUS_IDS),
        "original_pdfs_independently_inspected_in_this_audit": False,
        "artifact_fingerprints": {
            "normalized_responses": phase2["rag_collection_results.jsonl"].sha256,
            "raw_sanitized_review_copy": phase2["rag_raw_responses.jsonl"].sha256,
        },
    }
