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
        if not check:
            errors.append("missing_unanswerable_investigation")
        if check and check.get("question") not in {None, candidate.get("question")}:
            errors.append("investigated_question_wording_mismatch")
        if investigation and not investigation.get("search_complete", False):
            errors.append("incomplete_corpus_investigation")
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
                "answerability_evidence",
            )
        },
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


def parse_semantic_response(content: str, essential_claim_ids: set[str]) -> dict[str, Any]:
    value = parse_structured_json(content)
    verdicts = value.get("claim_verdicts")
    if not isinstance(verdicts, list):
        raise StructuredOutputError("Semantic response lacks claim_verdicts")
    returned = {str(item.get("claim_id")) for item in verdicts if isinstance(item, Mapping)}
    if returned != essential_claim_ids:
        raise StructuredOutputError(
            "Semantic response does not cover exactly the essential claim IDs"
        )
    allowed = {"supported", "partially_supported", "contradicted", "insufficient_evidence"}
    if any(item.get("verdict") not in allowed for item in verdicts):
        raise StructuredOutputError("Semantic response has an invalid claim verdict")
    return value


def decide_status(
    structural_errors: Sequence[str],
    semantic: Mapping[str, Any] | None,
    *,
    numerical_reviewed: bool,
) -> str:
    if structural_errors:
        return "requires_major_revision"
    if semantic is None:
        return "pending_review"
    quality = semantic.get("question_quality", {})
    answer = semantic.get("reference_answer_assessment", {})
    claim_verdicts = semantic.get("claim_verdicts", [])
    values = [item.get("verdict") for item in claim_verdicts if isinstance(item, Mapping)]
    states = (
        [item.get("status") for item in quality.values() if isinstance(item, Mapping)]
        if isinstance(quality, Mapping)
        else []
    )
    if "contradicted" in values or answer.get("answers_question") == "fail":
        return "rejected"
    if not numerical_reviewed:
        return "pending_review"
    if (
        "uncertain" in states
        or "insufficient_evidence" in values
        or answer.get("completeness") == "uncertain"
    ):
        return "pending_review"
    if (
        "fail" in states
        or "partially_supported" in values
        or answer.get("unsupported_statements") == "fail"
    ):
        return "requires_minor_revision"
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
        numeric = [item.get("numeric_details") for item in linked if item.get("numeric_details")]
        if numeric:
            result.append(
                {
                    "question_id": candidate["question_id"],
                    "source_pdf_path": evidence["canonical_pdf_relative_path"],
                    "physical_pdf_page_number": evidence["physical_pdf_page_number"],
                    "numerical_claims": [item["claim_text"] for item in linked],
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
        key = item.get("candidate_fingerprint")
        if key and item.get("semantic_status") == "complete":
            index[str(key)] = item
    return index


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
) -> list[dict[str, Any]]:
    results_path = output / OUTPUTS["results"]
    existing = load_jsonl(results_path) if resume and results_path.is_file() else []
    done = _result_index(existing)
    budget = RequestBudget(maximum_attempts)
    client = LehmusClient(
        settings,
        ResponseCache(output / ".dataset_validation_cache"),
        budget,
        event_journal=RequestEventJournal(output / OUTPUTS["events"]),
    )
    semaphore = asyncio.Semaphore(concurrency)
    new: list[dict[str, Any]] = []

    async def one(candidate: Mapping[str, Any]) -> None:
        candidate_id = str(candidate["question_id"])
        candidate_fingerprint = hashlib.sha256(
            json.dumps(candidate, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        if (selected is not None and candidate_id not in selected) or candidate_fingerprint in done:
            return
        if structural[candidate_id]["structural_errors"]:
            new.append(
                {
                    "question_id": candidate_id,
                    "candidate_fingerprint": candidate_fingerprint,
                    "semantic_status": "skipped_structural_failure",
                    "validation_status": "requires_major_revision",
                }
            )
            return
        try:
            async with semaphore:
                completion = await client.complete(
                    model=route_validation_model(candidate, settings),
                    messages=build_validation_messages(
                        candidate, specs[str(candidate["specification_id"])], extracted
                    ),
                    provenance={
                        "phase": "1.7",
                        "logical_request_id": candidate_id,
                        "candidate_fingerprint": candidate_fingerprint,
                    },
                    native_json=True,
                )
            claims = {
                str(item["claim_id"])
                for item in candidate.get("reference_claims", [])
                if item.get("essential")
            }
            semantic = parse_semantic_response(completion.content, claims)
            new.append(
                {
                    "question_id": candidate_id,
                    "candidate_fingerprint": candidate_fingerprint,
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
                        numerical_reviewed=candidate.get("question_type") != "numerical_technical",
                    ),
                }
            )
        except Exception as error:  # retain per-question checkpoint rather than losing a run
            new.append(
                {
                    "question_id": candidate_id,
                    "candidate_fingerprint": candidate_fingerprint,
                    "semantic_status": "failed",
                    "error_type": type(error).__name__,
                    "validation_status": "pending_review",
                }
            )

    await asyncio.gather(*(one(c) for c in candidates))
    combined = existing + new
    _atomic_write(results_path, combined, jsonl=True)
    return combined


def build_summary(
    candidates: Sequence[Mapping[str, Any]],
    structural: Sequence[Mapping[str, Any]],
    issues: Sequence[Mapping[str, Any]],
    results: Sequence[Mapping[str, Any]],
    pdf_reviews: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    status = {str(x["question_id"]): str(x["structural_status"]) for x in structural}
    semantic = {str(x["question_id"]): x for x in results}
    final = Counter()
    types = Counter()
    difficulties = Counter()
    claims = Counter()
    for candidate in candidates:
        result = semantic.get(str(candidate["question_id"]))
        decision = (
            str(result.get("validation_status"))
            if result
            else (
                "pending_review"
                if status.get(candidate["question_id"]) == "pass"
                else "requires_major_revision"
            )
        )
        final[decision] += 1
        types[str(candidate["question_type"])] += 1
        difficulties[str(candidate["difficulty"])] += 1
        if result and isinstance(result.get("semantic_validation"), Mapping):
            for item in result["semantic_validation"].get("claim_verdicts", []):
                claims[str(item.get("verdict"))] += 1
    events = (
        load_jsonl(PRIVATE / OUTPUTS["events"]) if (PRIVATE / OUTPUTS["events"]).is_file() else []
    )
    answerable = [
        x for x in candidates if x.get("observed_answerability_status") == "candidate_answerable"
    ]
    pending_numeric = {
        str(item["question_id"])
        for item in pdf_reviews
        if item.get("review_status") == "pending_original_pdf_review"
    }
    return {
        "phase": "1.7",
        "version": VERSION,
        "total_candidates": len(candidates),
        "evaluated_candidates": sum(x.get("semantic_status") == "complete" for x in results),
        "validation_status_distribution": dict(final),
        "structural_status_distribution": dict(Counter(status.values())),
        "by_question_type": dict(types),
        "by_difficulty": dict(difficulties),
        "claim_level_support_distribution": dict(claims),
        "reference_answer_findings": {
            "semantic_results_available": sum(
                x.get("semantic_status") == "complete" for x in results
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
        "remaining_issues": len(issues),
        "api": {
            "events": len(events),
            "completed_records": sum(x.get("semantic_status") == "complete" for x in results),
        },
        "methodological_limitations": [
            "Offline checks establish structure and extracted-text quotation presence, not semantic entailment.",
            "Numerical records remain pending until an explicit original-PDF visual review is recorded.",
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
    args = parser.parse_args(argv)
    if args.max_concurrent_requests < 1 or args.max_concurrent_requests > 4:
        parser.error("--max-concurrent-requests must be 1..4")
    if args.offline and args.pilot:
        parser.error("--offline and --pilot cannot be combined")
    paths = {
        "candidates": PRIVATE / "question_generation_candidates.jsonl",
        "specifications": PRIVATE / "revised_question_specifications.jsonl",
        "selected_documents": PRIVATE / "selected_documents.jsonl",
        "manifest": PRIVATE / "validated_document_manifest.jsonl",
        "unanswerable_checks": PRIVATE / "unanswerable_question_checks.jsonl",
    }
    if any(not path.is_file() for path in paths.values()):
        raise FileNotFoundError("Required Phase 1.6 input artifact is missing")
    candidates, specs, documents = (
        load_jsonl(paths["candidates"]),
        load_jsonl(paths["specifications"]),
        load_jsonl(paths["selected_documents"]),
    )
    schema = load_schema(ROOT / "schemas/evaluation_question_candidate.schema.json")
    structural, issues = structural_validate(
        candidates, specs, documents, PRIVATE / "extracted_text", schema
    )
    issues.extend(validate_unanswerability(candidates, load_jsonl(paths["unanswerable_checks"])))
    structural_by_id = {str(item["question_id"]): item for item in structural}
    pdf = [item for candidate in candidates for item in pdf_review_checklist(candidate)]
    _atomic_write(PRIVATE / OUTPUTS["candidates"], candidates, jsonl=True)
    _atomic_write(
        PRIVATE / OUTPUTS["issues"],
        issues
        + [{"scope": "question", **item} for item in structural if item["structural_errors"]],
        jsonl=True,
    )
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
    }
    _atomic_write(PRIVATE / OUTPUTS["config"], config)
    results: list[dict[str, Any]] = (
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
            )
        )
    _atomic_write(
        PRIVATE / OUTPUTS["summary"], build_summary(candidates, structural, issues, results, pdf)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
