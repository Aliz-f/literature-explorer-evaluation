"""Schema and semantic screening for generated Phase 1.6 candidates."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from literature_eval.evidence_preparation import load_jsonl, quote_present


def load_schema(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(value)
    return value


def validate_json_schema(record: Mapping[str, Any], schema: Mapping[str, Any]) -> list[str]:
    validator = Draft202012Validator(schema)
    return [
        f"schema:{'/'.join(str(part) for part in error.absolute_path) or '<root>'}: {error.message}"
        for error in sorted(
            validator.iter_errors(record), key=lambda item: list(item.absolute_path)
        )
    ]


def _tokenize(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", value.casefold()))


def lexical_similarity(first: str, second: str) -> float:
    first_tokens = _tokenize(first)
    second_tokens = _tokenize(second)
    jaccard = len(first_tokens & second_tokens) / max(1, len(first_tokens | second_tokens))
    sequence = SequenceMatcher(None, first.casefold(), second.casefold()).ratio()
    return max(jaccard, sequence)


def find_duplicates(
    candidates: Sequence[Mapping[str, Any]], *, near_threshold: float = 0.82
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for index, first in enumerate(candidates):
        first_question = first.get("question")
        if not isinstance(first_question, str):
            continue
        for second in candidates[index + 1 :]:
            second_question = second.get("question")
            if not isinstance(second_question, str):
                continue
            similarity = lexical_similarity(first_question, second_question)
            if similarity >= near_threshold:
                findings.append(
                    {
                        "first": first["question_id"],
                        "second": second["question_id"],
                        "similarity": round(similarity, 4),
                        "kind": "exact" if first_question == second_question else "near_duplicate",
                    }
                )
    return findings


def semantic_validate_candidate(
    candidate: Mapping[str, Any],
    specification: Mapping[str, Any],
    documents_by_id: Mapping[str, Mapping[str, Any]],
    extracted_text_dir: Path,
) -> list[str]:
    errors: list[str] = []
    if candidate.get("specification_id") != specification["question_id"]:
        errors.append("specification_id_changed")
    expected_question_id = f"Q-{int(str(specification['question_id']).split('-')[1]):03d}"
    if candidate.get("question_id") != expected_question_id:
        errors.append("stable_question_id_changed")
    for field in ("question_type", "question_subtype", "difficulty"):
        if candidate.get(field) != specification[field]:
            errors.append(f"{field}_changed")
    status = candidate.get("observed_answerability_status")
    answerable = status == "candidate_answerable"
    if answerable != bool(specification["answerable"]):
        errors.append("planned_and_observed_answerability_inconsistent")
    claims = candidate.get("reference_claims") or []
    evidence = candidate.get("source_evidence") or []
    claim_ids = [item.get("claim_id") for item in claims]
    evidence_ids = [item.get("evidence_id") for item in evidence]
    if len(claim_ids) != len(set(claim_ids)):
        errors.append("duplicate_claim_id")
    if len(evidence_ids) != len(set(evidence_ids)):
        errors.append("duplicate_evidence_id")
    if answerable and not any(item.get("essential") for item in claims):
        errors.append("missing_essential_claim")
    by_claim = {item.get("claim_id"): item for item in claims}
    by_evidence = {item.get("evidence_id"): item for item in evidence}
    for claim in claims:
        for evidence_id in claim.get("evidence_ids", []):
            item = by_evidence.get(evidence_id)
            if item is None:
                errors.append(f"claim_links_unknown_evidence:{evidence_id}")
            elif claim["claim_id"] not in item.get("supported_reference_claim_ids", []):
                errors.append(f"non_bidirectional_link:{claim['claim_id']}:{evidence_id}")
    page_cache: dict[str, dict[int, str]] = {}
    used_documents: set[str] = set()
    for item in evidence:
        evidence_id = str(item.get("evidence_id"))
        document_id = str(item.get("document_id"))
        document = documents_by_id.get(document_id)
        if document is None:
            errors.append(f"unknown_evidence_document:{evidence_id}")
            continue
        used_documents.add(document_id)
        if item.get("sha256") != document["sha256"]:
            errors.append(f"evidence_hash_mismatch:{evidence_id}")
        if item.get("canonical_pdf_relative_path") != document["canonical_pdf_path"]:
            errors.append(f"evidence_path_mismatch:{evidence_id}")
        if item.get("paper_title") != document["document_title"]:
            errors.append(f"evidence_title_mismatch:{evidence_id}")
        page_index = item.get("pdf_page_index")
        if not isinstance(page_index, int) or page_index < 0:
            errors.append(f"invalid_page_index:{evidence_id}")
            continue
        if item.get("physical_pdf_page_number") != page_index + 1:
            errors.append(f"physical_page_mismatch:{evidence_id}")
        if document_id not in page_cache:
            pages = load_jsonl(extracted_text_dir / f"{document_id}.jsonl")
            page_cache[document_id] = {
                int(page["pdf_page_index"]): str(page.get("text", "")) for page in pages
            }
        page_text = page_cache[document_id].get(page_index)
        if page_text is None:
            errors.append(f"page_out_of_range:{evidence_id}")
        elif not quote_present(str(item.get("supporting_text_passage", "")), page_text):
            errors.append(f"quotation_not_exact:{evidence_id}")
        for claim_id in item.get("supported_reference_claim_ids", []):
            claim = by_claim.get(claim_id)
            if claim is None:
                errors.append(f"evidence_links_unknown_claim:{claim_id}")
            elif evidence_id not in claim.get("evidence_ids", []):
                errors.append(f"non_bidirectional_link:{claim_id}:{evidence_id}")
    declared_sources = set(candidate.get("source_document_ids") or [])
    if not used_documents <= declared_sources:
        errors.append("evidence_document_not_declared")
    question_type = candidate.get("question_type")
    if question_type == "comparative":
        required_documents = set(specification["source_document_ids"])
        if len(required_documents) > 1 and not required_documents <= used_documents:
            errors.append("comparative_missing_document_contribution")
        if len(evidence) < 2:
            errors.append("comparative_requires_two_evidence_records")
    if question_type == "multi_hop":
        if len(evidence) < 2:
            errors.append("multi_hop_requires_independent_evidence")
        relationship = candidate.get("reasoning_requirements", {}).get("relationship")
        why = candidate.get("reasoning_requirements", {}).get("why_single_passage_insufficient")
        if not relationship or not why:
            errors.append("multi_hop_relationship_not_explained")
        if len(specification["source_document_ids"]) > 1 and len(used_documents) < 2:
            errors.append("multi_hop_missing_cross_document_contribution")
    if question_type == "numerical_technical":
        numeric = [claim.get("numeric_details") for claim in claims if claim.get("numeric_details")]
        if not numeric:
            errors.append("numerical_claim_missing_value_unit_conditions")
        for details in numeric:
            if not isinstance(details, Mapping) or not {
                "value",
                "unit",
                "experimental_conditions",
                "answer_tolerance",
                "tolerance_justification",
            } <= set(details):
                errors.append("invalid_numerical_metadata_schema")
            elif details.get("reported_uncertainty_or_variability") == details.get(
                "answer_tolerance"
            ):
                errors.append("experimental_variability_confused_with_answer_tolerance")
        if not re.search(r"\d", str(candidate.get("reference_answer", ""))):
            errors.append("numerical_reference_missing_number")
    if answerable:
        reference = str(candidate.get("reference_answer") or "")
        for claim in claims:
            important = _tokenize(str(claim.get("claim_text", ""))) - {
                "the",
                "a",
                "an",
                "of",
                "to",
                "and",
                "is",
                "in",
                "for",
                "with",
            }
            if important and len(important & _tokenize(reference)) / len(important) < 0.3:
                errors.append(f"reference_answer_omits_claim:{claim.get('claim_id')}")
    question = candidate.get("question")
    if isinstance(question, str):
        if len(question.split()) < 7:
            errors.append("question_excessively_generic_or_short")
        imperative = re.match(
            r"^(compare|contrast|explain|describe|identify|summarize)\b", question, re.I
        )
        if not question.rstrip().endswith("?") and not imperative:
            errors.append("question_not_interrogative")
        lowered = question.casefold()
        target = str(specification.get("information_target", "")).casefold()
        if target and lexical_similarity(question, target) >= 0.9:
            errors.append("question_copies_information_target_instruction")
        if re.search(r"\b(the (two )?(studies|papers)|the paper)\b", lowered) and not re.search(
            r"[\"“]|:|\b[A-Z][a-z]+", question
        ):
            errors.append("question_has_ambiguous_paper_reference")
        if "[" in question or "placeholder" in lowered:
            errors.append("question_has_unresolved_placeholder")
    return sorted(set(errors))
