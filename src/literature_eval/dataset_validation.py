"""Phase 1.7 independent validation of Phase 1.6 question candidates.

This module deliberately never contacts LiteratureExplorer.  ``--offline`` performs
only deterministic checks; semantic validation is opt-in through the normal CLI.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from literature_eval.candidate_validation import (
    find_duplicates,
    load_schema,
    semantic_validate_candidate,
    validate_json_schema,
)
from literature_eval.config import LehmusSettings
from literature_eval.evidence_preparation import load_jsonl
from literature_eval.lehmus_client import (
    LehmusClient,
    RequestBudget,
    RequestEventJournal,
    ResponseCache,
    StructuredOutputError,
    parse_structured_json,
)

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "data/private"
SCHEMA_PATH = ROOT / "schemas/dataset_validation.schema.json"
PROMPT_PATH = ROOT / "prompts/dataset_validation_v1.md"
VERSION = "dataset-validation-v1"
PARSER_COMPATIBILITY_VERSION = "semantic-parser-compatibility-v1"
PILOT_IDS = ("Q-001", "Q-021", "Q-046", "Q-066", "Q-081", "Q-091")
TYPE_DIFFICULTY_QUOTA = {
    "conceptual": (10, 8, 2),
    "paper_specific": (10, 10, 5),
    "comparative": (0, 10, 10),
    "multi_hop": (0, 7, 8),
    "numerical_technical": (5, 3, 2),
    "unanswerable": (5, 2, 3),
}
OUTPUTS = {
    "results": "dataset_validation_results.jsonl",
    "summary": "dataset_validation_summary.json",
    "issues": "dataset_validation_issues.jsonl",
    "candidates": "dataset_validation_candidates.jsonl",
    "pdf": "dataset_validation_pdf_review.jsonl",
    "events": "dataset_validation_http_events.jsonl",
    "config": "dataset_validation_config.json",
}
PHASE17_UNANSWERABILITY_REVIEWS = (
    PRIVATE / "dataset_validation_unanswerability_reviews_phase1_7.jsonl"
)


def fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def tree_fingerprint(directory: Path) -> str:
    """Stable content fingerprint without loading a source corpus into memory."""
    digest = hashlib.sha256()
    for path in sorted(item for item in directory.rglob("*") if item.is_file()):
        digest.update(path.relative_to(directory).as_posix().encode("utf-8"))
        digest.update(fingerprint(path).encode("ascii"))
    return digest.hexdigest()


def _atomic_write(path: Path, value: Any, *, jsonl: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as out:
        temporary = Path(out.name)
        if jsonl:
            for item in value:
                out.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")
        else:
            json.dump(value, out, ensure_ascii=False, indent=2, sort_keys=True)
            out.write("\n")
    temporary.chmod(0o600)
    temporary.replace(path)


def _append_result(path: Path, record: Mapping[str, Any]) -> None:
    """Atomically publish a checkpoint by replacing a complete JSONL snapshot."""
    existing = load_jsonl(path) if path.is_file() else []
    _atomic_write(path, [*existing, dict(record)], jsonl=True)


def _fingerprint_value(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _journal_accounting(path: Path) -> dict[str, int]:
    events = load_jsonl(path) if path.is_file() else []
    starts = [item for item in events if item.get("event_kind") == "http_attempt_started"]
    return {
        "request_attempts": len(starts),
        "retries": sum(int(item.get("retry_index", 0)) > 0 for item in starts),
        "cache_hits": sum(item.get("event_kind") == "cache_hit" for item in events),
        "prompt_tokens": sum(
            int((item.get("token_usage") or {}).get("prompt_tokens", 0))
            for item in events
            if item.get("event_kind") == "http_usage"
        ),
        "completion_tokens": sum(
            int((item.get("token_usage") or {}).get("completion_tokens", 0))
            for item in events
            if item.get("event_kind") == "http_usage"
        ),
    }


def _id_set(records: Sequence[Mapping[str, Any]], key: str) -> tuple[set[str], list[str]]:
    values = [str(record.get(key)) for record in records]
    return set(values), sorted(item for item, count in Counter(values).items() if count > 1)


def structural_validate(
    candidates: Sequence[Mapping[str, Any]],
    specifications: Sequence[Mapping[str, Any]],
    documents: Sequence[Mapping[str, Any]],
    extracted_text_dir: Path,
    candidate_schema: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return per-question deterministic findings and dataset-wide issues."""
    specs = {str(item["question_id"]): item for item in specifications}
    documents_by_id = {str(item["document_id"]): item for item in documents}
    candidate_ids, candidate_duplicates = _id_set(candidates, "question_id")
    spec_ids, spec_duplicates = _id_set(specifications, "question_id")
    expected_candidates = {f"Q-{number:03d}" for number in range(1, 101)}
    expected_specs = {f"QSPEC-{number:03d}" for number in range(1, 101)}
    issues: list[dict[str, Any]] = []
    for label, actual, expected, duplicates in (
        ("candidate", candidate_ids, expected_candidates, candidate_duplicates),
        ("specification", spec_ids, expected_specs, spec_duplicates),
    ):
        if actual != expected or duplicates:
            issues.append(
                {
                    "scope": "dataset",
                    "code": f"{label}_id_integrity",
                    "missing": sorted(expected - actual),
                    "unexpected": sorted(actual - expected),
                    "duplicates": duplicates,
                }
            )
    duplicates = find_duplicates(candidates)
    issues.extend({"scope": "dataset", "code": item["kind"], **item} for item in duplicates)
    findings: list[dict[str, Any]] = []
    for candidate in candidates:
        question_id = str(candidate.get("question_id"))
        spec = specs.get(str(candidate.get("specification_id")))
        errors = validate_json_schema(candidate, candidate_schema)
        if spec is None:
            errors.append("missing_specification")
        else:
            errors.extend(
                semantic_validate_candidate(candidate, spec, documents_by_id, extracted_text_dir)
            )
        findings.append(
            {
                "question_id": question_id,
                "structural_status": "pass" if not errors else "fail",
                "structural_errors": sorted(set(errors)),
            }
        )
    expected_matrix = {
        (kind, difficulty): count
        for kind, values in TYPE_DIFFICULTY_QUOTA.items()
        for difficulty, count in zip(("easy", "medium", "hard"), values, strict=True)
    }
    actual_matrix = Counter(
        (str(x.get("question_type")), str(x.get("difficulty"))) for x in candidates
    )
    normalized_actual_matrix = {key: actual_matrix.get(key, 0) for key in expected_matrix}
    if normalized_actual_matrix != expected_matrix:
        issues.append(
            {
                "scope": "dataset",
                "code": "quota_matrix_mismatch",
                "actual": {f"{a}/{b}": n for (a, b), n in sorted(normalized_actual_matrix.items())},
                "expected": {f"{a}/{b}": n for (a, b), n in sorted(expected_matrix.items())},
            }
        )
    answerable = sum(
        x.get("observed_answerability_status") == "candidate_answerable" for x in candidates
    )
    cross = Counter()
    used_documents: set[str] = set()
    categories: set[str] = set()
    for candidate in candidates:
        if candidate.get("observed_answerability_status") == "candidate_answerable":
            used_documents.update(map(str, candidate.get("source_document_ids", [])))
            categories.update(map(str, candidate.get("categories", [])))
        if len(candidate.get("source_document_ids", [])) > 1:
            cross[str(candidate.get("question_type"))] += 1
    requirements = {
        "answerable": (answerable, 90),
        "unanswerable": (len(candidates) - answerable, 10),
        "documents": (len(used_documents), 40),
        "categories": (len(categories), 28),
        "cross_document_comparative": (cross["comparative"], 10),
        "cross_document_multi_hop": (cross["multi_hop"], 8),
    }
    for name, (actual, expected) in requirements.items():
        if actual != expected:
            issues.append(
                {
                    "scope": "dataset",
                    "code": "coverage_requirement_mismatch",
                    "requirement": name,
                    "actual": actual,
                    "expected": expected,
                }
            )
    return findings, issues


def validate_unanswerability(
    candidates: Sequence[Mapping[str, Any]], checks: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Verify the preserved question-specific investigation is tied to actual wording.

    This is deliberately conservative: a completed lexical investigation is evidence for
    review, not proof of absence or a validated unanswerability decision.
    """
    by_specification_id = {str(item.get("specification_id")): item for item in checks}
    expected = {
        "unsupported_paper_detail": 3,
        "false_premise": 2,
        "unestablished_comparison": 3,
        "out_of_scope": 2,
    }
    candidates_unanswerable = [x for x in candidates if x.get("question_type") == "unanswerable"]
    found = Counter(str(x.get("question_subtype")) for x in candidates_unanswerable)
    findings: list[dict[str, Any]] = []
    if found != expected:
        findings.append(
            {
                "scope": "dataset",
                "code": "unanswerable_subtype_quota_mismatch",
                "actual": dict(found),
                "expected": expected,
            }
        )
    for candidate in candidates_unanswerable:
        question_id = str(candidate.get("question_id"))
        check = by_specification_id.get(str(candidate.get("specification_id")))
        errors: list[str] = []
        investigation = (
            (check or {}).get("answerability_evidence", {}).get("full_corpus_investigation", {})
        )
        embedded = (candidate.get("answerability_evidence") or {}).get(
            "full_corpus_investigation", {}
        )
        if not check:
            errors.append("missing_unanswerable_investigation")
        searched_question = investigation.get("question_searched") if investigation else None
        if check and check.get("question") not in {None, candidate.get("question")}:
            errors.append("investigated_question_wording_mismatch")
        if searched_question != candidate.get("question"):
            errors.append("investigation_does_not_match_actual_question")
        if investigation and not investigation.get("search_complete", False):
            errors.append("incomplete_corpus_investigation")
        if investigation and investigation.get("distinct_document_contents_available") != 180:
            errors.append("investigation_does_not_cover_180_distinct_documents")
        if investigation and investigation.get("documents_searched") != 180:
            errors.append("investigation_does_not_search_180_distinct_documents")
        if investigation.get("subtype") != candidate.get("question_subtype"):
            errors.append("investigation_subtype_mismatch")
        if embedded and (
            embedded.get("question_searched") != investigation.get("question_searched")
            or embedded.get("subtype") != investigation.get("subtype")
            or embedded.get("documents_searched") != investigation.get("documents_searched")
        ):
            errors.append("embedded_and_external_investigations_inconsistent")
        findings.append(
            {
                "scope": "question",
                "question_id": question_id,
                "code": "unanswerability_investigation",
                "status": "review_required" if not errors else "fail",
                "errors": errors,
                "classification": candidate.get("observed_answerability_status"),
            }
        )
    return findings


def load_phase17_unanswerability_checks(
    original_checks: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Overlay Phase 1.7 investigations without mutating Phase 1.6 records."""
    checks = {str(item.get("specification_id")): dict(item) for item in original_checks}
    if PHASE17_UNANSWERABILITY_REVIEWS.is_file():
        for item in load_jsonl(PHASE17_UNANSWERABILITY_REVIEWS):
            specification_id = str(item.get("specification_id"))
            if specification_id:
                checks[specification_id] = item
    return list(checks.values())


def _bounded_context(
    candidate: Mapping[str, Any], extracted_text_dir: Path, *, radius: int = 1
) -> list[dict[str, Any]]:
    pages: dict[str, dict[int, str]] = {}
    output: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    for evidence in candidate.get("source_evidence", []):
        document_id, index = str(evidence["document_id"]), int(evidence["pdf_page_index"])
        if document_id not in pages:
            pages[document_id] = {
                int(p["pdf_page_index"]): str(p.get("text", ""))
                for p in load_jsonl(extracted_text_dir / f"{document_id}.jsonl")
            }
        for page_index in range(max(0, index - radius), index + radius + 1):
            if (document_id, page_index) in seen or page_index not in pages[document_id]:
                continue
            seen.add((document_id, page_index))
            output.append(
                {
                    "document_id": document_id,
                    "pdf_page_index": page_index,
                    "text": pages[document_id][page_index][:8000],
                }
            )
    return output


def build_validation_messages(
    candidate: Mapping[str, Any], specification: Mapping[str, Any], extracted_text_dir: Path
) -> list[dict[str, str]]:
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    investigation = candidate.get("answerability_evidence")
    if isinstance(investigation, Mapping):
        investigation = json.loads(json.dumps(investigation))
        full = investigation.get("full_corpus_investigation")
        if isinstance(full, dict):
            full.pop("assessment", None)
            full.pop("preliminary_classification", None)
            full.pop("assessment_cache_key", None)
    payload = {
        "candidate": {
            key: candidate.get(key)
            for key in (
                "question_id",
                "question_type",
                "question_subtype",
                "difficulty",
                "question",
                "reference_answer",
                "reference_claims",
                "source_evidence",
                "reasoning_requirements",
                "observed_answerability_status",
                "expected_behavior",
            )
        },
        "unanswerability_investigation": investigation,
        "specification": {
            key: specification.get(key)
            for key in (
                "question_id",
                "question_type",
                "question_subtype",
                "difficulty",
                "answerable",
                "information_target",
                "source_document_ids",
                "reasoning_requirements",
                "expected_behavior",
            )
        },
        "bounded_source_context": _bounded_context(candidate, extracted_text_dir),
    }
    return [
        {"role": "system", "content": prompt},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False, sort_keys=True)},
    ]


def parse_semantic_response(
    content: str,
    essential_claim_ids: set[str],
    claim_evidence_ids: Mapping[str, set[str]],
    response_schema: Mapping[str, Any],
    *,
    normalize_common_aliases: bool = True,
    question_type: str = "",
) -> dict[str, Any]:
    value = parse_structured_json(content)
    if normalize_common_aliases and isinstance(value.get("question_quality"), dict):
        quality = value["question_quality"]
        if "scientific_meaningful" in quality and "scientific_meaningfulness" not in quality:
            quality["scientific_meaningfulness"] = quality.pop("scientific_meaningful")
    if normalize_common_aliases and isinstance(value.get("relationship_assessment"), dict):
        relationship = value["relationship_assessment"]
        misspelled = "shared_dimension_meaning_ful"
        canonical = "shared_dimension_meaningful"
        if misspelled in relationship and canonical not in relationship:
            relationship[canonical] = relationship.pop(misspelled)
    if normalize_common_aliases and question_type != "unanswerable":
        assessment = value.get("unanswerability_assessment")
        if isinstance(assessment, Mapping):
            for item in assessment.values():
                if isinstance(item, dict) and item.get("status") == "not_applicable":
                    item["status"] = "pass"
    errors = sorted(
        Draft202012Validator(response_schema).iter_errors(value), key=lambda error: list(error.path)
    )
    if errors:
        first = errors[0]
        location = "/".join(str(part) for part in first.absolute_path) or "<root>"
        raise StructuredOutputError(
            f"Semantic response violates schema at {location}: {first.message}"
        )
    verdicts = value.get("claim_verdicts")
    returned_ids = [str(item.get("claim_id")) for item in verdicts]
    returned = set(returned_ids)
    if len(returned_ids) != len(returned):
        raise StructuredOutputError("Semantic response contains duplicate essential claim IDs")
    if returned != essential_claim_ids:
        raise StructuredOutputError(
            "Semantic response does not cover exactly the essential claim IDs"
        )
    for verdict in verdicts:
        unknown = set(verdict["evidence_ids"]) - set().union(*claim_evidence_ids.values())
        if unknown:
            raise StructuredOutputError(
                f"Semantic response cites unknown evidence IDs: {sorted(unknown)}"
            )
        if verdict["verdict"] == "supported" and (
            not verdict["evidence_ids"]
            or not set(verdict["evidence_ids"]) & claim_evidence_ids[verdict["claim_id"]]
        ):
            raise StructuredOutputError("Supported claim must cite evidence linked to that claim")
    return value


def decide_status(
    structural_errors: Sequence[str],
    semantic: Mapping[str, Any] | None,
    *,
    numerical_reviewed: bool,
    unanswerability_investigation_ok: bool = True,
    question_type: str = "",
    question_subtype: str = "",
) -> str:
    if structural_errors:
        return "requires_major_revision"
    if semantic is None:
        return "pending_review"
    quality = semantic["question_quality"]
    answer = semantic["reference_answer_assessment"]
    claim_verdicts = semantic.get("claim_verdicts", [])
    values = [item.get("verdict") for item in claim_verdicts if isinstance(item, Mapping)]
    assessments = list(quality.values())
    if question_type != "unanswerable":
        assessments.extend(answer.values())
    elif question_subtype == "out_of_scope":
        assessments = [item for key, item in quality.items() if key != "relevance"]
    if question_type in {"comparative", "multi_hop"}:
        assessments.extend(semantic["relationship_assessment"].values())
    if question_type == "unanswerable":
        assessments.extend(semantic["unanswerability_assessment"].values())
    states = [item["status"] for item in assessments]
    if question_type == "numerical_technical" and not numerical_reviewed:
        return "pending_review"
    if question_type == "unanswerable" and not unanswerability_investigation_ok:
        return "pending_review"
    if "uncertain" in states or "insufficient_evidence" in values:
        return "pending_review"
    if "contradicted" in values or "fail" in states:
        return "requires_major_revision"
    if "partially_supported" in values:
        return "requires_major_revision"
    return "validated"


def pdf_review_checklist(candidate: Mapping[str, Any]) -> list[dict[str, Any]]:
    if candidate.get("question_type") != "numerical_technical":
        return []
    result = []
    claims = {str(item.get("claim_id")): item for item in candidate.get("reference_claims", [])}
    for evidence in candidate.get("source_evidence", []):
        linked = [
            claims[item]
            for item in evidence.get("supported_reference_claim_ids", [])
            if item in claims
        ]
        if linked:
            missing_metadata = [
                item["claim_id"]
                for item in linked
                if not isinstance(item.get("numeric_details"), Mapping)
                or not {"value", "unit", "experimental_conditions", "answer_tolerance"}
                <= set(item["numeric_details"])
            ]
            result.append(
                {
                    "question_id": candidate["question_id"],
                    "candidate_fingerprint": _fingerprint_value(candidate),
                    "evidence_fingerprint": _fingerprint_value(evidence),
                    "source_pdf_path": evidence["canonical_pdf_relative_path"],
                    "physical_pdf_page_number": evidence["physical_pdf_page_number"],
                    "numerical_claims": [item["claim_text"] for item in linked],
                    "incomplete_numerical_metadata_claim_ids": missing_metadata,
                    "supporting_passage": evidence["supporting_text_passage"],
                    "visual_verification_items": [
                        "Confirm values, units, metric/dataset and experimental conditions in original PDF.",
                        "Confirm table/formula layout, uncertainty notation, and derived calculation inputs.",
                        "Record an explicit reviewer decision; this checklist is not verification.",
                    ],
                    "review_status": "pending_original_pdf_review",
                }
            )
    return result


def merge_pdf_reviews(
    generated: Sequence[Mapping[str, Any]],
    existing: Sequence[Mapping[str, Any]],
    decisions: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Preserve explicit reviews only when tied to unchanged candidate/evidence content."""
    prior = {
        (str(item.get("candidate_fingerprint")), str(item.get("evidence_fingerprint"))): item
        for item in [*existing, *decisions]
        if item.get("review_status") in {"original_pdf_reviewed", "original_pdf_review_rejected"}
    }
    merged = []
    for item in generated:
        record = dict(item)
        reviewed = prior.get(
            (str(item["candidate_fingerprint"]), str(item["evidence_fingerprint"]))
        )
        if reviewed:
            record.update(
                {
                    key: value
                    for key, value in reviewed.items()
                    if key not in {"numerical_claims", "supporting_passage"}
                }
            )
        merged.append(record)
    return merged


def numerical_review_ready(
    candidate: Mapping[str, Any], reviews: Sequence[Mapping[str, Any]]
) -> bool:
    if candidate.get("question_type") != "numerical_technical":
        return True
    current = _fingerprint_value(candidate)
    required = [item for item in reviews if item.get("candidate_fingerprint") == current]
    return bool(required) and all(
        item.get("review_status") == "original_pdf_reviewed"
        and not item.get("incomplete_numerical_metadata_claim_ids")
        for item in required
    )


def route_validation_model(candidate: Mapping[str, Any], settings: LehmusSettings) -> str:
    generation_model = str(candidate.get("generation_metadata", {}).get("model", ""))
    # The two configured opaque model identifiers are intentionally not inferred by name.
    return (
        settings.secondary_model
        if generation_model == settings.primary_model
        else settings.primary_model
    )


def _result_index(records: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    index: dict[str, Mapping[str, Any]] = {}
    for item in records:
        key = item.get("provenance_fingerprint")
        if key and item.get("semantic_status") in {"complete", "invalid_response"}:
            index[str(key)] = item
    return index


def _is_current_compatible_result(record: Mapping[str, Any], candidate_fingerprint: str) -> bool:
    if record.get("provenance", {}).get("candidate_fingerprint") != candidate_fingerprint:
        return False
    replay = record.get("replay_provenance", {})
    return (
        record.get("provenance", {}).get("prompt_fingerprint") == fingerprint(PROMPT_PATH)
        and record.get("provenance", {}).get("schema_fingerprint") == fingerprint(SCHEMA_PATH)
    ) or (
        replay.get("current_prompt_fingerprint") == fingerprint(PROMPT_PATH)
        and replay.get("current_schema_fingerprint") == fingerprint(SCHEMA_PATH)
        and replay.get("parser_compatibility_version") == PARSER_COMPATIBILITY_VERSION
    )


def replay_cached_pilot_responses(
    results_path: Path,
    event_path: Path,
    cache_directory: Path,
    candidates: Mapping[str, Mapping[str, Any]],
    response_schema: Mapping[str, Any],
    *,
    numerical_reviewed_ids: set[str],
    unanswerability_errors: Mapping[str, Sequence[str]],
) -> None:
    """Recover prior pilot completions locally, retaining request and replay provenance."""
    records = load_jsonl(results_path) if results_path.is_file() else []
    replayed = {str(item.get("replay_of_provenance")) for item in records}
    cache = ResponseCache(cache_directory)
    for original in records:
        original_provenance = str(original.get("provenance_fingerprint"))
        question_id = str(original.get("question_id"))
        if (
            original.get("semantic_status") not in {"complete", "invalid_response"}
            or original.get("replay_of_provenance")
            or original_provenance in replayed
            or question_id not in candidates
        ):
            continue
        expected_provenance = {
            **dict(original.get("provenance", {})),
            "logical_request_id": question_id,
        }
        cache_key = None
        cached = None
        for path in cache_directory.glob("*.json"):
            candidate_cache = cache.load(path.stem)
            if candidate_cache and candidate_cache.get("provenance") == expected_provenance:
                cache_key, cached = path.stem, candidate_cache
                break
        if cached is None:
            continue
        candidate = candidates[question_id]
        # A cache entry is evidence for its original request only.  Never parse
        # or replay it against a revised candidate, even if the request metadata
        # otherwise happens to match.
        if original.get("provenance", {}).get("candidate_fingerprint") != _fingerprint_value(
            candidate
        ):
            continue
        try:
            semantic = parse_semantic_response(
                str(cached.get("content", "")),
                {
                    str(item["claim_id"])
                    for item in candidate.get("reference_claims", [])
                    if item.get("essential")
                },
                {
                    str(item["claim_id"]): set(map(str, item.get("evidence_ids", [])))
                    for item in candidate.get("reference_claims", [])
                    if item.get("essential")
                },
                response_schema,
                question_type=str(candidate.get("question_type")),
            )
            replay_provenance = {
                "parser_compatibility_version": PARSER_COMPATIBILITY_VERSION,
                "current_prompt_fingerprint": fingerprint(PROMPT_PATH),
                "current_schema_fingerprint": fingerprint(SCHEMA_PATH),
                "cache_key": cache_key,
            }
            _append_result(
                results_path,
                {
                    "question_id": question_id,
                    "provenance_fingerprint": _fingerprint_value(
                        {"replay_of": original_provenance, "replay": replay_provenance}
                    ),
                    "provenance": original.get("provenance", {}),
                    "replay_of_provenance": original_provenance,
                    "replay_provenance": replay_provenance,
                    "semantic_status": "complete",
                    "semantic_validation": semantic,
                    "generation_model": original.get("generation_model"),
                    "validation_model": cached.get("model") or original.get("validation_model"),
                    "cache_hit": True,
                    "attempts": 0,
                    "token_usage": {},
                    "finish_reason": cached.get("finish_reason"),
                    "validation_status": decide_status(
                        [],
                        semantic,
                        numerical_reviewed=question_id in numerical_reviewed_ids,
                        unanswerability_investigation_ok=not unanswerability_errors.get(
                            question_id
                        ),
                        question_type=str(candidate.get("question_type")),
                        question_subtype=str(candidate.get("question_subtype")),
                    ),
                },
            )
        except StructuredOutputError as error:
            _append_result(
                results_path,
                {
                    "question_id": question_id,
                    "replay_of_provenance": original_provenance,
                    "semantic_status": "cached_replay_unrecoverable",
                    "cache_key": cache_key,
                    "finish_reason": cached.get("finish_reason"),
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                },
            )


def record_cached_invalid_diagnostics(
    results_path: Path,
    event_path: Path,
    cache_directory: Path,
    candidates: Mapping[str, Mapping[str, Any]],
    response_schema: Mapping[str, Any],
) -> None:
    """Append immutable diagnostics for earlier invalid pilot results without network use."""
    records = load_jsonl(results_path) if results_path.is_file() else []
    diagnosed = {str(item.get("diagnostic_of_provenance")) for item in records}
    cache = ResponseCache(cache_directory)
    for record in records:
        provenance = str(record.get("provenance_fingerprint"))
        question_id = str(record.get("question_id"))
        if record.get("semantic_status") != "invalid_response" or provenance in diagnosed:
            continue
        if question_id not in candidates:
            continue
        expected_provenance = {
            **dict(record.get("provenance", {})),
            "logical_request_id": question_id,
        }
        cache_key = None
        cached = None
        for path in sorted(cache_directory.glob("*.json")):
            candidate_cache = cache.load(path.stem)
            if candidate_cache and candidate_cache.get("provenance") == expected_provenance:
                cache_key, cached = path.stem, candidate_cache
                break
        if cached is None:
            continue
        candidate = candidates[question_id]
        try:
            parsed = parse_semantic_response(
                str(cached.get("content", "")),
                {
                    str(item["claim_id"])
                    for item in candidate.get("reference_claims", [])
                    if item.get("essential")
                },
                {
                    str(item["claim_id"]): set(map(str, item.get("evidence_ids", [])))
                    for item in candidate.get("reference_claims", [])
                    if item.get("essential")
                },
                response_schema,
                normalize_common_aliases=False,
            )
            claim_links = {
                str(item["claim_id"]): set(map(str, item.get("evidence_ids", [])))
                for item in candidate.get("reference_claims", [])
                if item.get("essential")
            }
            if any(
                item["verdict"] == "supported"
                and not set(item["evidence_ids"]) <= claim_links[item["claim_id"]]
                for item in parsed["claim_verdicts"]
            ):
                error_message = "Supported claim must cite evidence linked to that claim"
            else:
                error_message = "No strict parser error reproduced"
        except StructuredOutputError as error:
            error_message = str(error)
        _append_result(
            results_path,
            {
                "question_id": question_id,
                "diagnostic_of_provenance": provenance,
                "semantic_status": "invalid_response_diagnostic",
                "cache_key": cache_key,
                "finish_reason": cached.get("finish_reason"),
                "error_type": "StructuredOutputError",
                "error_message": error_message,
                "diagnostic_parser_mode": "strict_without_compatibility_aliases",
            },
        )


async def semantic_validate(
    candidates: Sequence[Mapping[str, Any]],
    specs: Mapping[str, Mapping[str, Any]],
    structural: Mapping[str, Mapping[str, Any]],
    extracted: Path,
    output: Path,
    settings: LehmusSettings,
    *,
    maximum_attempts: int,
    concurrency: int,
    resume: bool,
    selected: set[str] | None,
    response_schema: Mapping[str, Any],
    numerical_reviewed_ids: set[str],
    unanswerability_errors: Mapping[str, Sequence[str]],
    retry_identity: str | None = None,
    retry_invalid_only: bool = False,
) -> list[dict[str, Any]]:
    results_path = output / OUTPUTS["results"]
    existing = load_jsonl(results_path) if resume and results_path.is_file() else []
    done = _result_index(existing)
    invalid_ids = {
        str(item.get("question_id"))
        for item in existing
        if item.get("semantic_status") == "invalid_response"
    }
    invalid_ids -= {
        str(item.get("question_id"))
        for item in existing
        if item.get("semantic_status") == "complete"
    }
    prior = _journal_accounting(output / OUTPUTS["events"])["request_attempts"]
    budget = RequestBudget(max(0, maximum_attempts - prior))
    client = LehmusClient(
        settings,
        ResponseCache(output / ".dataset_validation_cache"),
        budget,
        event_journal=RequestEventJournal(output / OUTPUTS["events"]),
    )
    semaphore = asyncio.Semaphore(concurrency)
    checkpoint_lock = asyncio.Lock()

    async def persist(record: Mapping[str, Any]) -> None:
        async with checkpoint_lock:
            _append_result(results_path, record)

    async def one(candidate: Mapping[str, Any]) -> None:
        candidate_id = str(candidate["question_id"])
        messages = build_validation_messages(
            candidate, specs[str(candidate["specification_id"])], extracted
        )
        provenance = {
            "phase": "1.7",
            "candidate_fingerprint": _fingerprint_value(candidate),
            "specification_fingerprint": _fingerprint_value(
                specs[str(candidate["specification_id"])]
            ),
            "prompt_fingerprint": fingerprint(PROMPT_PATH),
            "schema_fingerprint": fingerprint(SCHEMA_PATH),
            "evidence_context_fingerprint": _fingerprint_value(messages[1]),
            "model_requested": route_validation_model(candidate, settings),
        }
        if retry_identity:
            provenance["retry_identity"] = retry_identity
        provenance_fingerprint = _fingerprint_value(provenance)
        if retry_invalid_only and candidate_id not in invalid_ids:
            return
        if (
            selected is not None and candidate_id not in selected
        ) or provenance_fingerprint in done:
            return
        if structural[candidate_id]["structural_errors"]:
            await persist(
                {
                    "question_id": candidate_id,
                    "provenance_fingerprint": provenance_fingerprint,
                    "provenance": provenance,
                    "semantic_status": "skipped_structural_failure",
                    "validation_status": "requires_major_revision",
                }
            )
            return
        try:
            async with semaphore:
                completion = await client.complete(
                    model=provenance["model_requested"],
                    messages=messages,
                    provenance={**provenance, "logical_request_id": candidate_id},
                    max_tokens=3200,
                    native_json=False,
                )
            claims = {
                str(item["claim_id"])
                for item in candidate.get("reference_claims", [])
                if item.get("essential")
            }
            semantic = parse_semantic_response(
                completion.content,
                claims,
                {
                    str(item["claim_id"]): set(map(str, item.get("evidence_ids", [])))
                    for item in candidate.get("reference_claims", [])
                    if item.get("essential")
                },
                response_schema,
                question_type=str(candidate.get("question_type")),
            )
            await persist(
                {
                    "question_id": candidate_id,
                    "provenance_fingerprint": provenance_fingerprint,
                    "provenance": provenance,
                    "semantic_status": "complete",
                    "semantic_validation": semantic,
                    "generation_model": candidate.get("generation_metadata", {}).get("model"),
                    "validation_model": completion.model,
                    "cache_hit": completion.cache_hit,
                    "attempts": completion.attempts,
                    "token_usage": completion.usage,
                    "validation_status": decide_status(
                        structural[candidate_id]["structural_errors"],
                        semantic,
                        numerical_reviewed=(candidate_id in numerical_reviewed_ids),
                        unanswerability_investigation_ok=not unanswerability_errors.get(
                            candidate_id
                        ),
                        question_type=str(candidate.get("question_type")),
                        question_subtype=str(candidate.get("question_subtype")),
                    ),
                }
            )
        except StructuredOutputError as error:
            await persist(
                {
                    "question_id": candidate_id,
                    "provenance_fingerprint": provenance_fingerprint,
                    "provenance": provenance,
                    "semantic_status": "invalid_response",
                    "error_type": type(error).__name__,
                    "validation_status": "pending_review",
                }
            )
        except Exception as error:  # retain per-question checkpoint rather than losing a run
            await persist(
                {
                    "question_id": candidate_id,
                    "provenance_fingerprint": provenance_fingerprint,
                    "provenance": provenance,
                    "semantic_status": "failed",
                    "error_type": type(error).__name__,
                    "validation_status": "pending_review",
                }
            )

    await asyncio.gather(*(one(c) for c in candidates))
    return load_jsonl(results_path) if results_path.is_file() else existing


def effective_validation_status(
    candidate: Mapping[str, Any],
    structural_errors: Sequence[str],
    result: Mapping[str, Any] | None,
    pdf_reviews: Sequence[Mapping[str, Any]],
    unanswerability_errors: Mapping[str, Sequence[str]],
) -> str:
    if not result or result.get("semantic_status") != "complete":
        return "pending_review" if not structural_errors else "requires_major_revision"
    return decide_status(
        structural_errors,
        result["semantic_validation"],
        numerical_reviewed=numerical_review_ready(candidate, pdf_reviews),
        unanswerability_investigation_ok=not unanswerability_errors.get(
            str(candidate["question_id"])
        ),
        question_type=str(candidate.get("question_type")),
        question_subtype=str(candidate.get("question_subtype")),
    )


def build_summary(
    candidates: Sequence[Mapping[str, Any]],
    structural: Sequence[Mapping[str, Any]],
    issues: Sequence[Mapping[str, Any]],
    results: Sequence[Mapping[str, Any]],
    pdf_reviews: Sequence[Mapping[str, Any]],
    unanswerability_errors: Mapping[str, Sequence[str]],
) -> dict[str, Any]:
    status = {str(x["question_id"]): str(x["structural_status"]) for x in structural}
    current_fingerprints = {
        str(candidate["question_id"]): _fingerprint_value(candidate) for candidate in candidates
    }
    semantic = {
        str(item["question_id"]): item
        for item in results
        if _is_current_compatible_result(
            item, current_fingerprints.get(str(item.get("question_id")), "")
        )
    }
    final = Counter()
    status_by_type: dict[str, Counter[str]] = {}
    status_by_difficulty: dict[str, Counter[str]] = {}
    types = Counter()
    difficulties = Counter()
    claims = Counter()
    for candidate in candidates:
        result = semantic.get(str(candidate["question_id"]))
        structural_errors = next(
            item["structural_errors"]
            for item in structural
            if item["question_id"] == candidate["question_id"]
        )
        decision = effective_validation_status(
            candidate, structural_errors, result, pdf_reviews, unanswerability_errors
        )
        final[decision] += 1
        status_by_type.setdefault(str(candidate["question_type"]), Counter())[decision] += 1
        status_by_difficulty.setdefault(str(candidate["difficulty"]), Counter())[decision] += 1
        types[str(candidate["question_type"])] += 1
        difficulties[str(candidate["difficulty"])] += 1
        if result and isinstance(result.get("semantic_validation"), Mapping):
            for item in result["semantic_validation"].get("claim_verdicts", []):
                claims[str(item.get("verdict"))] += 1
    accounting = _journal_accounting(PRIVATE / OUTPUTS["events"])
    answerable = [
        x for x in candidates if x.get("observed_answerability_status") == "candidate_answerable"
    ]
    pending_numeric = {
        str(item["question_id"])
        for item in pdf_reviews
        if item.get("review_status") == "pending_original_pdf_review"
    }
    structural_issue_count = sum(bool(item.get("structural_errors")) for item in structural)
    semantic_issue_count = sum(
        effective_validation_status(
            candidate,
            next(
                item["structural_errors"]
                for item in structural
                if item["question_id"] == candidate["question_id"]
            ),
            semantic.get(str(candidate["question_id"])),
            pdf_reviews,
            unanswerability_errors,
        )
        != "validated"
        for candidate in candidates
    )
    historical_diagnostic_count = sum(
        item.get("semantic_status") == "invalid_response_diagnostic" for item in results
    )
    return {
        "phase": "1.7",
        "version": VERSION,
        "total_candidates": len(candidates),
        "evaluated_candidates": sum(
            x.get("semantic_status") == "complete" for x in semantic.values()
        ),
        "validation_status_distribution": dict(final),
        "validation_status_by_question_type": {
            key: dict(value) for key, value in status_by_type.items()
        },
        "validation_status_by_difficulty": {
            key: dict(value) for key, value in status_by_difficulty.items()
        },
        "structural_status_distribution": dict(Counter(status.values())),
        "by_question_type": dict(types),
        "by_difficulty": dict(difficulties),
        "claim_level_support_distribution": dict(claims),
        "reference_answer_findings": {
            "semantic_results_available": sum(
                x.get("semantic_status") == "complete" for x in semantic.values()
            )
        },
        "numerical_verification": {
            "total": 10,
            "pending_original_pdf_review": len(pending_numeric),
        },
        "unanswerability_classifications": dict(
            Counter(
                str(x.get("observed_answerability_status"))
                for x in candidates
                if x.get("question_type") == "unanswerable"
            )
        ),
        "coverage": {
            "answerable_documents": len(
                {d for x in answerable for d in x.get("source_document_ids", [])}
            ),
            "answerable_categories": len({c for x in answerable for c in x.get("categories", [])}),
        },
        "remaining_issues": len(issues) + structural_issue_count + semantic_issue_count,
        "remaining_issue_breakdown": {
            "offline_investigation_and_dataset": len(issues),
            "structural": structural_issue_count,
            "semantic": semantic_issue_count,
        },
        "historical_parser_diagnostics": historical_diagnostic_count,
        "api": {
            **accounting,
            "token_usage": accounting["prompt_tokens"] + accounting["completion_tokens"],
            "completed_records": sum(
                x.get("semantic_status") == "complete" for x in semantic.values()
            ),
        },
        "methodological_limitations": [
            "Offline checks establish structure and extracted-text quotation presence, not semantic entailment.",
            *(
                [
                    "Numerical records remain pending until an explicit original-PDF visual review is recorded."
                ]
                if pending_numeric
                else []
            ),
            "Unanswerability absence cannot be proven by lexical search alone.",
        ],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--question-id", action="append")
    parser.add_argument("--maximum-total-api-attempts", type=int, default=200)
    parser.add_argument("--max-concurrent-requests", type=int, default=2)
    parser.add_argument("--pdf-review-decisions", type=Path)
    parser.add_argument("--retry-invalid", action="store_true")
    parser.add_argument("--retry-identity")
    args = parser.parse_args(argv)
    if args.max_concurrent_requests < 1 or args.max_concurrent_requests > 4:
        parser.error("--max-concurrent-requests must be 1..4")
    if args.offline and args.pilot:
        parser.error("--offline and --pilot cannot be combined")
    if args.retry_invalid and not args.retry_identity:
        parser.error("--retry-invalid requires a new --retry-identity")
    paths = {
        "candidates": PRIVATE / "question_generation_candidates.jsonl",
        "specifications": PRIVATE / "revised_question_specifications.jsonl",
        "selected_documents": PRIVATE / "selected_documents.jsonl",
        "manifest": PRIVATE / "validated_document_manifest.jsonl",
        "unanswerable_checks": PRIVATE / "unanswerable_question_checks.jsonl",
    }
    if any(not path.is_file() for path in paths.values()):
        raise FileNotFoundError("Required Phase 1.6 input artifact is missing")
    reviewed_candidates_path = PRIVATE / OUTPUTS["candidates"]
    candidates, specs, documents = (
        load_jsonl(reviewed_candidates_path)
        if reviewed_candidates_path.is_file()
        else load_jsonl(paths["candidates"]),
        load_jsonl(paths["specifications"]),
        load_jsonl(paths["selected_documents"]),
    )
    schema = load_schema(ROOT / "schemas/evaluation_question_candidate.schema.json")
    structural, issues = structural_validate(
        candidates, specs, documents, PRIVATE / "extracted_text", schema
    )
    issues.extend(
        validate_unanswerability(
            candidates,
            load_phase17_unanswerability_checks(load_jsonl(paths["unanswerable_checks"])),
        )
    )
    unanswerability_errors = {
        str(item["question_id"]): list(item.get("errors", []))
        for item in issues
        if item.get("code") == "unanswerability_investigation" and item.get("errors")
    }
    structural_by_id = {str(item["question_id"]): item for item in structural}
    generated_pdf = [item for candidate in candidates for item in pdf_review_checklist(candidate)]
    existing_pdf = (
        load_jsonl(PRIVATE / OUTPUTS["pdf"]) if (PRIVATE / OUTPUTS["pdf"]).is_file() else []
    )
    decisions = load_jsonl(args.pdf_review_decisions) if args.pdf_review_decisions else []
    pdf = merge_pdf_reviews(generated_pdf, existing_pdf, decisions)
    if not reviewed_candidates_path.is_file():
        _atomic_write(reviewed_candidates_path, candidates, jsonl=True)
    _atomic_write(PRIVATE / OUTPUTS["pdf"], pdf, jsonl=True)
    config = {
        "phase": "1.7",
        "version": VERSION,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "input_fingerprints": {
            **{name: fingerprint(path) for name, path in paths.items()},
            "extracted_text": tree_fingerprint(PRIVATE / "extracted_text"),
            "source_papers": tree_fingerprint(ROOT / "data/source_papers"),
        },
        "prompt_fingerprint": fingerprint(PROMPT_PATH),
        "schema_fingerprint": fingerprint(SCHEMA_PATH),
        "offline": args.offline,
        "maximum_total_api_attempts": args.maximum_total_api_attempts,
        "max_concurrent_requests": args.max_concurrent_requests,
        "previously_journaled_request_starts": _journal_accounting(PRIVATE / OUTPUTS["events"])[
            "request_attempts"
        ],
        "remaining_api_attempt_allowance": max(
            0,
            args.maximum_total_api_attempts
            - _journal_accounting(PRIVATE / OUTPUTS["events"])["request_attempts"],
        ),
    }
    _atomic_write(PRIVATE / OUTPUTS["config"], config)
    results: list[dict[str, Any]] = (
        load_jsonl(PRIVATE / OUTPUTS["results"]) if (PRIVATE / OUTPUTS["results"]).is_file() else []
    )
    response_schema = load_schema(SCHEMA_PATH)
    record_cached_invalid_diagnostics(
        PRIVATE / OUTPUTS["results"],
        PRIVATE / OUTPUTS["events"],
        PRIVATE / ".dataset_validation_cache",
        {str(candidate["question_id"]): candidate for candidate in candidates},
        response_schema,
    )
    numerical_reviewed_ids = {
        str(candidate["question_id"])
        for candidate in candidates
        if numerical_review_ready(candidate, pdf)
    }
    replay_cached_pilot_responses(
        PRIVATE / OUTPUTS["results"],
        PRIVATE / OUTPUTS["events"],
        PRIVATE / ".dataset_validation_cache",
        {str(candidate["question_id"]): candidate for candidate in candidates},
        response_schema,
        numerical_reviewed_ids=numerical_reviewed_ids,
        unanswerability_errors=unanswerability_errors,
    )
    results = (
        load_jsonl(PRIVATE / OUTPUTS["results"]) if (PRIVATE / OUTPUTS["results"]).is_file() else []
    )
    if not args.offline:
        settings = LehmusSettings.from_env()
        selected = set(args.question_id or (PILOT_IDS if args.pilot else ())) or None
        results = asyncio.run(
            semantic_validate(
                candidates,
                {str(x["question_id"]): x for x in specs},
                structural_by_id,
                PRIVATE / "extracted_text",
                PRIVATE,
                settings,
                maximum_attempts=args.maximum_total_api_attempts,
                concurrency=args.max_concurrent_requests,
                resume=args.resume or args.pilot,
                selected=selected,
                response_schema=response_schema,
                numerical_reviewed_ids=numerical_reviewed_ids,
                unanswerability_errors=unanswerability_errors,
                retry_identity=args.retry_identity,
                retry_invalid_only=args.retry_invalid,
            )
        )
    current_candidate_fingerprints = {
        str(candidate["question_id"]): _fingerprint_value(candidate) for candidate in candidates
    }
    current_results = {
        str(item["question_id"]): item
        for item in results
        if _is_current_compatible_result(
            item, current_candidate_fingerprints.get(str(item.get("question_id")), "")
        )
    }
    semantic_issues = [
        {
            "scope": "question",
            "question_id": item.get("question_id"),
            "code": "semantic_validation",
            "status": effective_validation_status(
                next(
                    candidate
                    for candidate in candidates
                    if candidate["question_id"] == item["question_id"]
                ),
                structural_by_id[str(item["question_id"])]["structural_errors"],
                item,
                pdf,
                unanswerability_errors,
            ),
            "error_type": item.get("error_type"),
        }
        for item in current_results.values()
        if effective_validation_status(
            next(
                candidate
                for candidate in candidates
                if candidate["question_id"] == item["question_id"]
            ),
            structural_by_id[str(item["question_id"])]["structural_errors"],
            item,
            pdf,
            unanswerability_errors,
        )
        != "validated"
    ]
    semantic_issues.extend(
        {
            "scope": "question",
            "question_id": item.get("question_id"),
            "code": "semantic_response_diagnostic",
            "status": item.get("semantic_status"),
            "cache_key": item.get("cache_key"),
            "finish_reason": item.get("finish_reason"),
            "error_message": item.get("error_message"),
        }
        for item in results
        if item.get("semantic_status") == "invalid_response_diagnostic"
    )
    _atomic_write(
        PRIVATE / OUTPUTS["issues"],
        issues
        + [{"scope": "question", **item} for item in structural if item["structural_errors"]]
        + semantic_issues,
        jsonl=True,
    )
    _atomic_write(
        PRIVATE / OUTPUTS["summary"],
        build_summary(candidates, structural, issues, results, pdf, unanswerability_errors),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
