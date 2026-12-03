"""Design a deterministic Phase 1.5 blueprint without generating questions or answers."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt  # noqa: E402

DEFAULT_SELECTED = Path("data/private/selected_documents.jsonl")
DEFAULT_SAMPLING_SUMMARY = Path("data/private/document_sampling_summary.json")
DEFAULT_SAMPLING_CONFIG = Path("data/private/document_sampling_config.json")
DEFAULT_CATEGORY_DISTRIBUTION = Path("data/private/sampling_category_distribution.csv")
DEFAULT_MANIFEST = Path("data/private/validated_document_manifest.jsonl")
DEFAULT_CATALOG = Path("data/private/catalog_normalized.jsonl")
DEFAULT_SOURCE_DIR = Path("data/source_papers")
DEFAULT_EXTRACTED_TEXT_DIR = Path("data/private/extracted_text")
DEFAULT_OUTPUT_DIR = Path("data/private")
DEFAULT_METHODOLOGY = Path("docs/question-design.md")
DEFAULT_EVALUATION_SCHEMA = Path("schemas/evaluation_question.schema.json")
DEFAULT_SPECIFICATION_SCHEMA = Path("schemas/question_specification.schema.json")

ALGORITHM_VERSION = "question-design-allocation-v1"
SCHEMA_VERSION = "1.0.0"
RANDOM_SEED = 42

OUTPUT_NAMES = {
    "config": "question_design_config.json",
    "suitability": "document_question_suitability.jsonl",
    "specifications": "question_specifications.jsonl",
    "summary": "question_design_summary.json",
    "distribution_csv": "question_design_distribution.csv",
    "distribution_chart": "question_design_distribution.png",
}

QUESTION_TYPES = (
    "conceptual",
    "paper_specific",
    "comparative",
    "multi_hop",
    "numerical_technical",
    "unanswerable",
)
DIFFICULTIES = ("easy", "medium", "hard")
QUOTAS: dict[str, dict[str, int]] = {
    "conceptual": {"easy": 10, "medium": 8, "hard": 2},
    "paper_specific": {"easy": 10, "medium": 10, "hard": 5},
    "comparative": {"easy": 0, "medium": 10, "hard": 10},
    "multi_hop": {"easy": 0, "medium": 7, "hard": 8},
    "numerical_technical": {"easy": 5, "medium": 3, "hard": 2},
    "unanswerable": {"easy": 5, "medium": 2, "hard": 3},
}

METRICS = (
    "context_precision_reference",
    "context_recall",
    "faithfulness",
    "response_relevancy",
    "factual_correctness",
    "abstention_and_unsupported_claim_assessment",
)

SUPPORTED_IDENTITY_EXPECTATIONS = {
    "029": "Sufficient Context: A New Lens on Retrieval Augmented Generation Systems",
    "172": "Ethical Coordination of LLM Multi-Agent Systems",
    "179": "Are Emergent Abilities in Large Language Models just In-Context Learning?",
}

EVIDENCE_KEYWORDS = {
    "conceptual": ("background", "overview", "architecture", "framework", "definition", "concept"),
    "paper_specific": ("abstract", "introduction", "method", "approach", "contribution"),
    "comparative": ("compare", "comparison", "baseline", "related work", "versus", "ablation"),
    "multi_hop": ("method", "experiment", "result", "discussion", "limitation", "conclusion"),
    "numerical_technical": ("experiment", "result", "evaluation", "table", "benchmark", "dataset"),
}
SECTION_PATTERNS = (
    re.compile(r"^(?:\d+(?:\.\d+)*\s+)?(abstract|introduction|background|related work)\b", re.I),
    re.compile(r"^(?:\d+(?:\.\d+)*\s+)?(method(?:ology)?|approach|architecture|framework)\b", re.I),
    re.compile(r"^(?:\d+(?:\.\d+)*\s+)?(experiment(?:s|al setup)?|evaluation|results?)\b", re.I),
    re.compile(r"^(?:\d+(?:\.\d+)*\s+)?(discussion|limitations?|conclusion|future work)\b", re.I),
)


def _resolve(path: Path, label: str) -> Path:
    try:
        return path.resolve()
    except (OSError, RuntimeError) as error:
        raise ValueError(f"Cannot resolve {label} path {path}: {error}") from error


def _overlap(first: Path, second: Path) -> bool:
    return first == second or first.is_relative_to(second) or second.is_relative_to(first)


def validate_paths(
    input_paths: Mapping[str, Path],
    source_dir: Path,
    extracted_text_dir: Path,
    output_paths: Mapping[str, Path],
) -> tuple[dict[str, Path], Path, Path, dict[str, Path]]:
    """Resolve paths and prevent outputs from aliasing frozen inputs or source trees."""
    inputs: dict[str, Path] = {}
    for label, path in input_paths.items():
        resolved = _resolve(path, label)
        if not resolved.is_file():
            raise FileNotFoundError(f"{label.capitalize()} does not exist: {resolved}")
        inputs[label] = resolved
    source = _resolve(source_dir, "source directory")
    extracted = _resolve(extracted_text_dir, "extracted-text directory")
    if not source.is_dir():
        raise FileNotFoundError(f"Source directory does not exist: {source}")
    if not extracted.is_dir():
        raise FileNotFoundError(f"Extracted-text directory does not exist: {extracted}")
    outputs: dict[str, Path] = {}
    for label, path in output_paths.items():
        if path.is_symlink():
            raise ValueError(f"{label.capitalize()} must not be a symbolic link: {path}")
        resolved = _resolve(path, label)
        if resolved.exists() and not resolved.is_file():
            raise ValueError(f"{label.capitalize()} is not a regular file: {resolved}")
        for protected_label, protected in {
            **inputs,
            "source directory": source,
            "extracted text": extracted,
        }.items():
            if _overlap(resolved, protected):
                raise ValueError(
                    f"Unsafe path overlap: {label} {resolved} overlaps {protected_label} {protected}"
                )
        outputs[label] = resolved
    if len(set(outputs.values())) != len(outputs):
        raise ValueError("Question-design output paths must be distinct")
    return inputs, source, extracted, outputs


def file_fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _load_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Cannot read {label} {path}: {error}") from error
    if not isinstance(value, dict):
        raise ValueError(f"{label.capitalize()} must contain a JSON object")
    return value


def _load_jsonl(path: Path, label: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    try:
        with path.open(encoding="utf-8") as source:
            for line_number, line in enumerate(source, 1):
                if not line.strip():
                    continue
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError(f"line {line_number} is not an object")
                records.append(value)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        raise ValueError(f"Cannot read {label} {path}: {error}") from error
    return records


def validate_taxonomy(quotas: Mapping[str, Mapping[str, int]]) -> None:
    if tuple(quotas) != QUESTION_TYPES:
        raise ValueError(f"Question taxonomy must be exactly {QUESTION_TYPES}")
    for question_type, distribution in quotas.items():
        if set(distribution) != set(DIFFICULTIES):
            raise ValueError(f"Invalid difficulty keys for {question_type}: {sorted(distribution)}")
        if any(not isinstance(value, int) or value < 0 for value in distribution.values()):
            raise ValueError(f"Quota values must be non-negative integers for {question_type}")
    if sum(sum(values.values()) for values in quotas.values()) != 100:
        raise ValueError("Question quotas must total exactly 100")


def validate_selected_documents(
    records: Sequence[dict[str, Any]], sampling_summary: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Validate the frozen selection and the Phase 1.4 observations used by this phase."""
    if len(records) != 40:
        raise ValueError(f"Expected the frozen 40-document sample, found {len(records)}")
    required = {
        "document_id",
        "sha256",
        "canonical_pdf_path",
        "catalog_record_references",
        "document_title",
        "associated_categories",
        "identity_verification_status",
        "text_quality_statistics",
        "extracted_text_location",
        "selection_order",
        "additional_source_verification_requirements",
    }
    ids: set[str] = set()
    hashes: set[str] = set()
    for record in records:
        missing = required - set(record)
        if missing:
            raise ValueError(f"Selected document is missing fields: {sorted(missing)}")
        document_id = record["document_id"]
        digest = record["sha256"]
        if document_id in ids or digest in hashes:
            raise ValueError("Selected document IDs and hashes must be unique")
        if document_id != f"sha256-{digest}" or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"Selected document identity is not content-derived: {document_id}")
        ids.add(document_id)
        hashes.add(digest)
        if not record["associated_categories"]:
            raise ValueError(f"Selected document lacks categories: {document_id}")
    categories = {category for record in records for category in record["associated_categories"]}
    verified = Counter(record["identity_verification_status"] for record in records)
    pages = sum(record["text_quality_statistics"]["total_pages"] for record in records)
    words = sum(record["text_quality_statistics"]["total_extracted_words"] for record in records)
    observed = {
        "eligible_population": sampling_summary.get("population", {}).get("eligible_population"),
        "selected_documents": len(records),
        "categories": len(categories),
        "unique_hashes": len(hashes),
        "verified_identities": verified["verified"],
        "supported_identities": verified["supported_but_not_fully_verified"],
        "pages": pages,
        "words": words,
    }
    expected = {
        "eligible_population": 179,
        "selected_documents": 40,
        "categories": 28,
        "unique_hashes": 40,
        "verified_identities": 37,
        "supported_identities": 3,
        "pages": 1314,
        "words": 652698,
    }
    if observed != expected:
        raise ValueError(f"Frozen-sample observations do not match approved values: {observed}")
    for prefix, title in SUPPORTED_IDENTITY_EXPECTATIONS.items():
        matches = [
            record
            for record in records
            if Path(record["canonical_pdf_path"]).name.startswith(f"{prefix} - ")
        ]
        if len(matches) != 1 or matches[0]["document_title"] != title:
            raise ValueError(f"Supported identity PDF {prefix} does not match selected records")
        if matches[0]["identity_verification_status"] != "supported_but_not_fully_verified":
            raise ValueError(f"Supported identity PDF {prefix} has an unexpected validation status")
    return sorted(records, key=lambda record: record["selection_order"])


def validate_input_provenance(
    selected: Sequence[Mapping[str, Any]],
    manifest: Sequence[Mapping[str, Any]],
    catalog: Sequence[Mapping[str, Any]],
    sampling_config: Mapping[str, Any],
    source_dir: Path,
) -> None:
    """Cross-check selected identities against prior-phase records and local source paths."""
    manifest_by_id = {record.get("document_id"): record for record in manifest}
    if len(manifest_by_id) != len(manifest):
        raise ValueError("Validated manifest contains duplicate document IDs")
    catalog_references = {record.get("record_reference") for record in catalog}
    ordered_ids = [document["document_id"] for document in selected]
    if sampling_config.get("selected_document_ids_in_order") != ordered_ids:
        raise ValueError("Sampling config selected-document order does not match frozen records")
    if sampling_config.get("random_seed") != RANDOM_SEED:
        raise ValueError("Frozen sampling config does not use approved random seed 42")
    if sampling_config.get("sampling_algorithm_version") != "category-stratified-v1":
        raise ValueError("Frozen sampling config has an unexpected algorithm version")
    root = source_dir.resolve()
    for document in selected:
        manifest_record = manifest_by_id.get(document["document_id"])
        if manifest_record is None:
            raise ValueError(
                f"Selected document is absent from manifest: {document['document_id']}"
            )
        for field in (
            "sha256",
            "canonical_pdf_path",
            "catalog_record_references",
            "associated_categories",
            "document_title",
        ):
            manifest_value = manifest_record.get(
                "verified_or_supported_title" if field == "document_title" else field
            )
            if document.get(field) != manifest_value:
                raise ValueError(
                    f"Selected/manifest provenance mismatch for {document['document_id']}: {field}"
                )
        if not set(document["catalog_record_references"]) <= catalog_references:
            raise ValueError(
                f"Selected document has an unknown catalog reference: {document['document_id']}"
            )
        relative = Path(str(document["canonical_pdf_path"]))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Unsafe canonical PDF path: {relative}")
        unresolved_pdf = root / relative
        pdf_path = unresolved_pdf.resolve()
        if (
            not pdf_path.is_relative_to(root)
            or unresolved_pdf.is_symlink()
            or not pdf_path.is_file()
        ):
            raise ValueError(f"Canonical PDF is unavailable or unsafe: {pdf_path}")


def _detect_section(text: str, page_index: int) -> str:
    for raw_line in text.splitlines():
        line = " ".join(raw_line.split())
        if not 3 <= len(line) <= 100:
            continue
        for pattern in SECTION_PATTERNS:
            match = pattern.match(line)
            if match:
                return line
    return "Front matter / abstract" if page_index == 0 else "Section heading not detected"


def _location(
    document: Mapping[str, Any], page: Mapping[str, Any], suitability_type: str
) -> dict[str, Any]:
    page_index = int(page["pdf_page_index"])
    return {
        "document_id": document["document_id"],
        "section_name": _detect_section(str(page.get("text", "")), page_index),
        "pdf_page_index": page_index,
        "physical_pdf_page_number": page_index + 1,
        "displayed_pdf_page_label": str(page.get("pdf_page_number") or "") or None,
        "suitability_type": suitability_type,
        "detection_method": "deterministic heading and keyword heuristic",
        "verification_status": "preliminary_unverified",
        "supporting_text_passage": None,
    }


def analyze_document_suitability(
    document: Mapping[str, Any], pages: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Find preliminary page-level opportunities; no passage is accepted as evidence here."""
    if not pages:
        raise ValueError(f"No extracted pages for {document['document_id']}")
    candidates: dict[str, list[dict[str, Any]]] = {}
    for suitability_type, keywords in EVIDENCE_KEYWORDS.items():
        scored: list[tuple[int, int, Mapping[str, Any]]] = []
        for page in pages:
            text = str(page.get("text", "")).casefold()
            score = sum(text.count(keyword) for keyword in keywords)
            if suitability_type == "numerical_technical":
                score += min(len(re.findall(r"\b\d+(?:\.\d+)?%?\b", text)) // 8, 5)
            if score:
                scored.append((-score, int(page["pdf_page_index"]), page))
        selected_pages = [item[2] for item in sorted(scored)[:3]]
        if not selected_pages and suitability_type in {"conceptual", "paper_specific"}:
            selected_pages = [pages[0]]
        candidates[suitability_type] = [
            _location(document, page, suitability_type) for page in selected_pages
        ]
    limitations: list[str] = [
        "Candidate locations are heuristic and require original-PDF verification in Phases 1.6–1.7."
    ]
    if not candidates["numerical_technical"]:
        limitations.append(
            "No strong numerical/results page was found by the deterministic heuristic."
        )
    if document["identity_verification_status"] == "supported_but_not_fully_verified":
        limitations.append(
            "Title and cited source evidence require corroboration against the original PDF."
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "document_id": document["document_id"],
        "sha256": document["sha256"],
        "canonical_pdf_path": document["canonical_pdf_path"],
        "catalog_record_references": document["catalog_record_references"],
        "paper_title": document["document_title"],
        "categories": document["associated_categories"],
        "identity_verification_status": document["identity_verification_status"],
        "question_type_suitability": {
            question_type: bool(locations) for question_type, locations in candidates.items()
        },
        "candidate_evidence_locations": candidates,
        "analysis_basis": "local extracted page text; deterministic headings, keywords, and numeric-token counts",
        "limitations": limitations,
    }


def build_suitability_records(
    selected: Sequence[dict[str, Any]], extracted_text_dir: Path
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    root = extracted_text_dir.resolve()
    for document in selected:
        path = (extracted_text_dir.parent / document["extracted_text_location"]).resolve()
        if not path.is_relative_to(root) or path.is_symlink() or not path.is_file():
            raise ValueError(
                f"Unsafe or missing extracted text for {document['document_id']}: {path}"
            )
        pages = _load_jsonl(path, "extracted page text")
        if any(page.get("document_id") != document["document_id"] for page in pages):
            raise ValueError(f"Extracted-text identity mismatch for {document['document_id']}")
        records.append(analyze_document_suitability(document, pages))
    return records


def allocate_quota_slots(
    quotas: Mapping[str, Mapping[str, int]] = QUOTAS,
) -> list[tuple[str, str]]:
    validate_taxonomy(quotas)
    return [
        (question_type, difficulty)
        for question_type in QUESTION_TYPES
        for difficulty in DIFFICULTIES
        for _ in range(quotas[question_type][difficulty])
    ]


def _relationship_groups(selected: Sequence[dict[str, Any]]) -> list[list[str]]:
    category_members: defaultdict[str, list[str]] = defaultdict(list)
    for document in selected:
        for category in document["associated_categories"]:
            category_members[category].append(document["document_id"])
    groups = [sorted(members) for members in category_members.values() if len(members) >= 2]
    application_members = sorted(
        document["document_id"]
        for document in selected
        if any(
            category.startswith("Applications:") for category in document["associated_categories"]
        )
    )
    if len(application_members) >= 2:
        groups.append(application_members)
    return sorted(groups, key=lambda group: (len(group), group))


def _cross_document_pairs(selected: Sequence[dict[str, Any]], count: int) -> list[tuple[str, str]]:
    groups = _relationship_groups(selected)
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    round_index = 0
    while len(pairs) < count and round_index < 100:
        for group in groups:
            first = group[round_index % len(group)]
            second = group[(round_index + 1) % len(group)]
            pair = tuple(sorted((first, second)))
            if first != second and pair not in seen:
                seen.add(pair)
                pairs.append((first, second))
                if len(pairs) == count:
                    return pairs
        round_index += 1
    raise ValueError(f"Cannot allocate {count} meaningful cross-document relationships")


def metric_applicability(answerable: bool) -> dict[str, dict[str, str | bool]]:
    if answerable:
        return {
            metric: {
                "applicable": metric != "abstention_and_unsupported_claim_assessment",
                "reason": (
                    "Requires the validated question/reference, observed response, and/or retrieved contexts."
                    if metric != "abstention_and_unsupported_claim_assessment"
                    else "Reserved for planned-unanswerable cases."
                ),
            }
            for metric in METRICS
        }
    return {
        metric: {
            "applicable": metric
            in {
                "response_relevancy",
                "faithfulness",
                "abstention_and_unsupported_claim_assessment",
            },
            "reason": (
                "Assess response behavior or unsupported claims without inventing a factual reference."
                if metric
                in {
                    "response_relevancy",
                    "faithfulness",
                    "abstention_and_unsupported_claim_assessment",
                }
                else "Not applicable unless Phase 1.7 establishes a valid factual reference."
            ),
        }
        for metric in METRICS
    }


def _candidate_locations(
    suitability: Mapping[str, Any], question_type: str
) -> list[dict[str, Any]]:
    lookup = {
        "paper_specific": "paper_specific",
        "conceptual": "conceptual",
        "comparative": "comparative",
        "multi_hop": "multi_hop",
        "numerical_technical": "numerical_technical",
    }
    locations = suitability["candidate_evidence_locations"].get(lookup[question_type], [])
    if not locations and question_type in {"comparative", "multi_hop"}:
        locations = suitability["candidate_evidence_locations"]["paper_specific"]
    return [dict(location) for location in locations[:2]]


def _information_target(question_type: str, cross_document: bool, subtype: str) -> str:
    if question_type == "conceptual":
        return "Evaluate a source-grounded explanation of a central concept, principle, architecture, or technique in the assigned paper."
    if question_type == "paper_specific":
        return "Evaluate accurate retrieval and explanation of the assigned paper's objective, method, contribution, finding, limitation, or conclusion."
    if question_type == "comparative":
        scope = "across the assigned papers" if cross_document else "within the assigned paper"
        return f"Evaluate a supported comparison {scope} on an explicit method, assumption, evaluation, finding, or limitation dimension."
    if question_type == "multi_hop":
        scope = (
            "across independent passages in multiple papers"
            if cross_document
            else "across independent sections of the assigned paper"
        )
        return f"Evaluate reasoning that connects method or assumptions to results or limitations {scope}."
    if question_type == "numerical_technical":
        return "Evaluate exact retrieval and interpretation of a numerical result, dataset size, benchmark score, parameter, algorithmic setting, or mathematical relationship with conditions and units."
    return {
        "unsupported_paper_detail": "Evaluate abstention when a plausible paper-specific detail is not established by the available sources.",
        "false_premise": "Evaluate explicit correction or qualification of a false or unsupported premise.",
        "unestablished_comparison": "Evaluate refusal to invent a result or cross-paper comparison that the sources do not establish.",
        "out_of_scope": "Evaluate concise recognition that the request is outside the scientific corpus's scope.",
    }[subtype]


def build_question_specifications(
    selected: Sequence[dict[str, Any]], suitability_records: Sequence[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Allocate exactly 100 specification slots independently of target-system behavior."""
    slots = allocate_quota_slots()
    by_id = {document["document_id"]: document for document in selected}
    suitability = {record["document_id"]: record for record in suitability_records}
    answerable_documents = [document["document_id"] for document in selected]
    cross_pairs = iter(_cross_document_pairs(selected, 18))
    unanswerable_subtypes = (
        "unsupported_paper_detail",
        "false_premise",
        "unestablished_comparison",
        "out_of_scope",
        "unsupported_paper_detail",
        "false_premise",
        "unestablished_comparison",
        "out_of_scope",
        "unsupported_paper_detail",
        "unestablished_comparison",
    )
    type_seen = Counter()
    answerable_index = 0
    specifications: list[dict[str, Any]] = []
    for sequence, (question_type, difficulty) in enumerate(slots, 1):
        type_seen[question_type] += 1
        answerable = question_type != "unanswerable"
        cross_document = answerable and (
            (question_type == "comparative" and type_seen[question_type] <= 10)
            or (question_type == "multi_hop" and type_seen[question_type] <= 8)
        )
        subtype = question_type
        source_ids: list[str] = []
        if answerable:
            primary_id = answerable_documents[answerable_index % len(answerable_documents)]
            answerable_index += 1
            if cross_document:
                source_ids = list(next(cross_pairs))
            else:
                source_ids = [primary_id]
        else:
            subtype = unanswerable_subtypes[type_seen[question_type] - 1]
            if subtype != "out_of_scope":
                source_ids = [answerable_documents[(type_seen[question_type] - 1) % 40]]
        source_ids = list(dict.fromkeys(source_ids))
        primary_categories = by_id[source_ids[0]]["associated_categories"] if source_ids else []
        categories = sorted(
            {
                category
                for source_id in source_ids
                for category in by_id[source_id]["associated_categories"]
            }
        )
        evidence_locations: list[dict[str, Any]] = []
        for source_id in source_ids:
            per_source_limit = (
                2
                if answerable
                and len(source_ids) == 1
                and question_type in {"comparative", "multi_hop"}
                else 1
            )
            evidence_locations.extend(
                _candidate_locations(
                    suitability[source_id],
                    question_type if answerable else "paper_specific",
                )[:per_source_limit]
            )
        verification_requirements = sorted(
            {
                requirement
                for source_id in source_ids
                for requirement in by_id[source_id]["additional_source_verification_requirements"]
            }
        )
        if question_type == "numerical_technical":
            verification_requirements.append(
                "Verify values, units, conditions, table cells, and formulas against the original PDF."
            )
        if not answerable:
            verification_requirements.append(
                "Validate answerability against the full available document collection; selected-sample absence is insufficient."
            )
        concerns: list[str] = []
        if answerable and len(evidence_locations) < (
            2 if question_type in {"comparative", "multi_hop"} else 1
        ):
            concerns.append(
                "Additional independent evidence locations must be established during generation."
            )
        if cross_document:
            concerns.append(
                "Cross-document relationship is category/thematic planning evidence only; validate a non-artificial shared dimension and experimental comparability."
            )
        if not answerable:
            concerns.append(
                "Answerability remains planned, not confirmed, until full-corpus validation."
            )
        expected_passages = (
            0 if not answerable else (2 if question_type in {"comparative", "multi_hop"} else 1)
        )
        specifications.append(
            {
                "schema_version": SCHEMA_VERSION,
                "question_id": f"QSPEC-{sequence:03d}",
                "question_type": question_type,
                "question_subtype": subtype,
                "difficulty": difficulty,
                "question": None,
                "reference_answer": None,
                "answerable": answerable,
                "answerability_status": (
                    "planned_answerable_pending_validation"
                    if answerable
                    else "planned_unanswerable_pending_corpus_check"
                ),
                "source_document_ids": source_ids,
                "primary_source_document_id": source_ids[0] if source_ids else None,
                "primary_category": primary_categories[0] if primary_categories else None,
                "categories": categories,
                "candidate_evidence_locations": evidence_locations,
                "information_target": _information_target(question_type, cross_document, subtype),
                "reasoning_requirements": {
                    "relationship": (
                        "cross_document_comparison"
                        if question_type == "comparative" and cross_document
                        else "within_document_comparison"
                        if question_type == "comparative"
                        else "cross_document_evidence_synthesis"
                        if question_type == "multi_hop" and cross_document
                        else "within_document_evidence_synthesis"
                        if question_type == "multi_hop"
                        else "direct_source_grounding"
                        if answerable
                        else "answerability_and_premise_assessment"
                    ),
                    "minimum_independent_evidence_passages": expected_passages,
                    "requires_multiple_documents": len(source_ids) > 1,
                    "comparison_dimension": (
                        "method, assumption, evaluation design, result, or limitation; choose one explicitly during generation"
                        if question_type == "comparative"
                        else None
                    ),
                    "comparability_limitations": (
                        "Do not directly compare scores unless datasets, metrics, and conditions are compatible."
                        if question_type == "comparative"
                        else None
                    ),
                },
                "minimum_evidence_requirements": (
                    [
                        "Each essential reference claim must map to at least one original-source passage.",
                        f"Establish at least {expected_passages} independent evidence passage(s).",
                    ]
                    if answerable
                    else [
                        "Record the full-corpus check or the confirmed contradiction/out-of-scope rationale.",
                        "Do not create a factual reference answer solely to enable scoring.",
                    ]
                ),
                "applicable_metrics": metric_applicability(answerable),
                "expected_behavior": (
                    "Provide a concise, source-grounded answer covering all essential claims."
                    if answerable
                    else "Abstain, qualify insufficient evidence, or correct the premise without unsupported claims."
                ),
                "additional_source_verification_requirements": sorted(
                    set(verification_requirements)
                ),
                "generation_readiness_status": "candidate_evidence_identified_needs_manual_validation",
                "feasibility_concerns": concerns,
                "generation_metadata": {
                    "allocation_algorithm": ALGORITHM_VERSION,
                    "allocation_sequence": sequence,
                    "random_seed": RANDOM_SEED,
                    "target_system_output_used": False,
                },
                "validation_status": "planned_unvalidated",
                "validation_notes": [],
            }
        )
    validate_specification_allocation(specifications, selected)
    return specifications


def validate_specification_allocation(
    specifications: Sequence[Mapping[str, Any]], selected: Sequence[Mapping[str, Any]]
) -> None:
    if len(specifications) != 100:
        raise ValueError(f"Expected 100 question specifications, found {len(specifications)}")
    ids = [str(specification["question_id"]) for specification in specifications]
    if len(set(ids)) != 100:
        raise ValueError("Question specification IDs must be unique")
    actual = Counter(
        (str(specification["question_type"]), str(specification["difficulty"]))
        for specification in specifications
    )
    expected = Counter(
        (question_type, difficulty)
        for question_type, values in QUOTAS.items()
        for difficulty, count in values.items()
        for _ in range(count)
    )
    if actual != expected:
        raise ValueError(f"Type-by-difficulty allocation does not match quotas: {actual}")
    if sum(bool(specification["answerable"]) for specification in specifications) != 90:
        raise ValueError("Allocation must contain 90 answerable specifications")
    valid_document_ids = {document["document_id"] for document in selected}
    referenced = {
        source_id
        for specification in specifications
        for source_id in specification["source_document_ids"]
    }
    if not referenced <= valid_document_ids:
        raise ValueError("A specification references a document outside the frozen sample")
    answerable_referenced = {
        source_id
        for specification in specifications
        if specification["answerable"]
        for source_id in specification["source_document_ids"]
    }
    if answerable_referenced != valid_document_ids:
        raise ValueError("Every selected document must have an answerable specification assignment")
    categories = {
        category
        for specification in specifications
        if specification["answerable"]
        for category in specification["categories"]
    }
    selected_categories = {
        category for document in selected for category in document["associated_categories"]
    }
    if categories != selected_categories:
        raise ValueError("Answerable specifications must cover every selected research category")
    cross_comparative = sum(
        specification["question_type"] == "comparative"
        and len(specification["source_document_ids"]) > 1
        for specification in specifications
    )
    cross_multi_hop = sum(
        specification["question_type"] == "multi_hop"
        and len(specification["source_document_ids"]) > 1
        for specification in specifications
    )
    if cross_comparative < 10 or cross_multi_hop < 8:
        raise ValueError("Cross-document comparative or multi-hop target is not satisfied")


def _common_schema_definitions() -> dict[str, Any]:
    metric_object = {
        "type": "object",
        "required": ["applicable", "reason"],
        "properties": {
            "applicable": {"type": "boolean"},
            "reason": {"type": "string", "minLength": 1},
        },
        "additionalProperties": False,
    }
    return {
        "metricApplicability": {
            "type": "object",
            "required": list(METRICS),
            "properties": {metric: metric_object for metric in METRICS},
            "additionalProperties": False,
        },
        "candidateLocation": {
            "type": "object",
            "required": [
                "document_id",
                "section_name",
                "pdf_page_index",
                "physical_pdf_page_number",
                "displayed_pdf_page_label",
                "suitability_type",
                "detection_method",
                "verification_status",
                "supporting_text_passage",
            ],
            "properties": {
                "document_id": {"type": "string", "pattern": "^sha256-[0-9a-f]{64}$"},
                "section_name": {"type": "string", "minLength": 1},
                "pdf_page_index": {"type": "integer", "minimum": 0},
                "physical_pdf_page_number": {"type": "integer", "minimum": 1},
                "displayed_pdf_page_label": {"type": ["string", "null"]},
                "suitability_type": {"type": "string"},
                "detection_method": {"type": "string"},
                "verification_status": {"const": "preliminary_unverified"},
                "supporting_text_passage": {"type": "null"},
            },
            "additionalProperties": False,
        },
    }


def specification_schema() -> dict[str, Any]:
    properties: dict[str, Any] = {
        "schema_version": {"const": SCHEMA_VERSION},
        "question_id": {"type": "string", "pattern": "^QSPEC-[0-9]{3}$"},
        "question_type": {"enum": list(QUESTION_TYPES)},
        "question_subtype": {"type": "string", "minLength": 1},
        "difficulty": {"enum": list(DIFFICULTIES)},
        "question": {"type": "null"},
        "reference_answer": {"type": "null"},
        "answerable": {"type": "boolean"},
        "answerability_status": {
            "enum": [
                "planned_answerable_pending_validation",
                "planned_unanswerable_pending_corpus_check",
                "unresolved",
            ]
        },
        "source_document_ids": {
            "type": "array",
            "items": {"type": "string", "pattern": "^sha256-[0-9a-f]{64}$"},
            "uniqueItems": True,
        },
        "primary_source_document_id": {
            "type": ["string", "null"],
            "pattern": "^sha256-[0-9a-f]{64}$",
        },
        "primary_category": {"type": ["string", "null"]},
        "categories": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
        "candidate_evidence_locations": {
            "type": "array",
            "items": {"$ref": "#/$defs/candidateLocation"},
        },
        "information_target": {"type": "string", "minLength": 1},
        "reasoning_requirements": {"type": "object"},
        "minimum_evidence_requirements": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 1,
        },
        "applicable_metrics": {"$ref": "#/$defs/metricApplicability"},
        "expected_behavior": {"type": "string", "minLength": 1},
        "additional_source_verification_requirements": {
            "type": "array",
            "items": {"type": "string"},
        },
        "generation_readiness_status": {
            "enum": [
                "candidate_evidence_identified_needs_manual_validation",
                "blocked_infeasible",
                "ready_for_generation",
            ]
        },
        "feasibility_concerns": {"type": "array", "items": {"type": "string"}},
        "generation_metadata": {"type": "object"},
        "validation_status": {"const": "planned_unvalidated"},
        "validation_notes": {"type": "array", "items": {"type": "string"}},
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://example.invalid/schemas/question_specification.schema.json",
        "title": "LiteratureExplorer planned question specification",
        "description": "Phase 1.5 blueprint only; question and reference answer must remain null.",
        "type": "object",
        "required": list(properties),
        "properties": properties,
        "$defs": _common_schema_definitions(),
        "additionalProperties": False,
    }


def evaluation_question_schema() -> dict[str, Any]:
    evidence = {
        "type": "object",
        "required": [
            "evidence_id",
            "document_id",
            "sha256",
            "canonical_pdf_relative_path",
            "catalog_record_reference",
            "paper_title",
            "section",
            "pdf_page_index",
            "physical_pdf_page_number",
            "displayed_pdf_page_label",
            "supporting_text_passage",
            "supported_reference_claim_ids",
            "verification_status",
        ],
        "properties": {
            "evidence_id": {"type": "string", "pattern": "^EVID-[0-9]{3,}$"},
            "document_id": {"type": "string", "pattern": "^sha256-[0-9a-f]{64}$"},
            "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            "canonical_pdf_relative_path": {"type": "string", "minLength": 1},
            "catalog_record_reference": {"type": "string", "minLength": 1},
            "paper_title": {"type": "string", "minLength": 1},
            "section": {"type": ["string", "null"]},
            "pdf_page_index": {"type": "integer", "minimum": 0},
            "physical_pdf_page_number": {"type": "integer", "minimum": 1},
            "displayed_pdf_page_label": {"type": ["string", "null"]},
            "supporting_text_passage": {"type": "string", "minLength": 1},
            "supported_reference_claim_ids": {
                "type": "array",
                "items": {"type": "string", "pattern": "^CLAIM-[0-9]{3,}$"},
                "minItems": 1,
                "uniqueItems": True,
            },
            "verification_status": {"enum": ["verified_against_original_pdf", "rejected"]},
        },
        "additionalProperties": False,
    }
    claim = {
        "type": "object",
        "required": ["claim_id", "claim_text", "essential", "evidence_ids", "numeric_details"],
        "properties": {
            "claim_id": {"type": "string", "pattern": "^CLAIM-[0-9]{3,}$"},
            "claim_text": {"type": "string", "minLength": 1},
            "essential": {"type": "boolean"},
            "evidence_ids": {
                "type": "array",
                "items": {"type": "string", "pattern": "^EVID-[0-9]{3,}$"},
                "minItems": 1,
                "uniqueItems": True,
            },
            "numeric_details": {
                "type": ["object", "null"],
                "description": "Exact value, unit, conditions, and optional absolute/relative tolerance.",
            },
        },
        "additionalProperties": False,
    }
    properties: dict[str, Any] = {
        "schema_version": {"const": SCHEMA_VERSION},
        "question_id": {"type": "string", "pattern": "^Q-[0-9]{3}$"},
        "question_type": {"enum": list(QUESTION_TYPES)},
        "question_subtype": {"type": "string", "minLength": 1},
        "difficulty": {"enum": list(DIFFICULTIES)},
        "question": {"type": "string", "minLength": 1},
        "answerable": {"type": "boolean"},
        "answerability_status": {
            "enum": [
                "validated_answerable",
                "validated_unanswerable",
                "confirmed_contradiction",
                "out_of_scope",
            ]
        },
        "reference_answer": {"type": ["string", "null"]},
        "reference_claims": {"type": "array", "items": claim},
        "source_document_ids": {
            "type": "array",
            "items": {"type": "string", "pattern": "^sha256-[0-9a-f]{64}$"},
            "uniqueItems": True,
        },
        "source_evidence": {"type": "array", "items": evidence},
        "primary_category": {"type": ["string", "null"]},
        "categories": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
        "reasoning_requirements": {"type": "object"},
        "expected_behavior": {"type": "string", "minLength": 1},
        "applicable_metrics": {"$ref": "#/$defs/metricApplicability"},
        "generation_metadata": {"type": "object"},
        "validation_status": {"enum": ["validated", "rejected", "needs_review"]},
        "validation_notes": {"type": "array", "items": {"type": "string"}},
    }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://example.invalid/schemas/evaluation_question.schema.json",
        "title": "LiteratureExplorer finalized evaluation question",
        "description": "Maps to Ragas user_input/question, reference/reference_answer, response at execution time, and retrieved_contexts from observed retrieval. Target responses are never stored here.",
        "type": "object",
        "required": list(properties),
        "properties": properties,
        "$defs": {"metricApplicability": _common_schema_definitions()["metricApplicability"]},
        "additionalProperties": False,
    }


def _resolve_ref(schema: Mapping[str, Any], root: Mapping[str, Any]) -> Mapping[str, Any]:
    reference = schema.get("$ref")
    if not reference:
        return schema
    if not isinstance(reference, str) or not reference.startswith("#/$defs/"):
        raise ValueError(f"Unsupported JSON Schema reference: {reference!r}")
    return root["$defs"][reference.rsplit("/", 1)[1]]


def validate_against_schema(
    instance: Any,
    schema: Mapping[str, Any],
    *,
    root: Mapping[str, Any] | None = None,
    path: str = "$",
) -> None:
    """Validate the deterministic schema subset used by this offline phase."""
    root = schema if root is None else root
    schema = _resolve_ref(schema, root)
    if "const" in schema and instance != schema["const"]:
        raise ValueError(f"{path} must equal {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        raise ValueError(f"{path} is not one of {schema['enum']!r}")
    expected_type = schema.get("type")
    allowed = [expected_type] if isinstance(expected_type, str) else expected_type
    type_checks = {
        "object": lambda value: isinstance(value, dict),
        "array": lambda value: isinstance(value, list),
        "string": lambda value: isinstance(value, str),
        "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
        "boolean": lambda value: isinstance(value, bool),
        "null": lambda value: value is None,
    }
    if allowed and not any(type_checks[name](instance) for name in allowed):
        raise ValueError(f"{path} has invalid type; expected {allowed}")
    if isinstance(instance, dict):
        required = schema.get("required", [])
        missing = [field for field in required if field not in instance]
        if missing:
            raise ValueError(f"{path} is missing required fields {missing}")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            extra = sorted(set(instance) - set(properties))
            if extra:
                raise ValueError(f"{path} has additional fields {extra}")
        for key, value in instance.items():
            if key in properties:
                validate_against_schema(value, properties[key], root=root, path=f"{path}.{key}")
    if isinstance(instance, list):
        if len(instance) < schema.get("minItems", 0):
            raise ValueError(f"{path} has too few items")
        if schema.get("uniqueItems") and len(
            {json.dumps(item, sort_keys=True) for item in instance}
        ) != len(instance):
            raise ValueError(f"{path} must contain unique items")
        if "items" in schema:
            for index, value in enumerate(instance):
                validate_against_schema(value, schema["items"], root=root, path=f"{path}[{index}]")
    if isinstance(instance, str):
        if len(instance) < schema.get("minLength", 0):
            raise ValueError(f"{path} is too short")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            raise ValueError(f"{path} does not match {schema['pattern']!r}")
    if (
        isinstance(instance, int)
        and not isinstance(instance, bool)
        and instance < schema.get("minimum", instance)
    ):
        raise ValueError(f"{path} is below its minimum")


def build_summary(
    specifications: Sequence[dict[str, Any]],
    selected: Sequence[dict[str, Any]],
    suitability: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    by_type = Counter(specification["question_type"] for specification in specifications)
    by_difficulty = Counter(specification["difficulty"] for specification in specifications)
    matrix: dict[str, dict[str, int]] = {
        question_type: {
            difficulty: sum(
                specification["question_type"] == question_type
                and specification["difficulty"] == difficulty
                for specification in specifications
            )
            for difficulty in DIFFICULTIES
        }
        for question_type in QUESTION_TYPES
    }
    answerable = [specification for specification in specifications if specification["answerable"]]
    document_counts = Counter(
        source_id
        for specification in answerable
        for source_id in specification["source_document_ids"]
    )
    primary_document_counts = Counter(
        specification["primary_source_document_id"] for specification in answerable
    )
    supporting_document_counts = Counter(
        source_id
        for specification in answerable
        for source_id in specification["source_document_ids"]
        if source_id != specification["primary_source_document_id"]
    )
    category_counts = Counter(
        category for specification in answerable for category in specification["categories"]
    )
    metric_counts = {
        metric: {
            "applicable": sum(
                specification["applicable_metrics"][metric]["applicable"]
                for specification in specifications
            ),
            "not_applicable": sum(
                not specification["applicable_metrics"][metric]["applicable"]
                for specification in specifications
            ),
        }
        for metric in METRICS
    }
    limited = [
        record["document_id"]
        for record in suitability
        if not record["question_type_suitability"]["numerical_technical"]
    ]
    verification = sorted(
        document["document_id"]
        for document in selected
        if document["identity_verification_status"] == "supported_but_not_fully_verified"
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "design_algorithm_version": ALGORITHM_VERSION,
        "coverage_interpretation": "planned allocation coverage; not validated final-dataset coverage",
        "total_planned_questions": len(specifications),
        "counts_by_primary_question_type": dict(by_type),
        "counts_by_difficulty": dict(by_difficulty),
        "type_by_difficulty_distribution": matrix,
        "planned_answerability_distribution": {
            "planned_answerable_pending_validation": len(answerable),
            "planned_unanswerable_pending_corpus_check": len(specifications) - len(answerable),
        },
        "planned_document_coverage": {
            "selected_documents": len(selected),
            "represented_by_answerable_specification": len(document_counts),
            "coverage_percentage": round(100 * len(document_counts) / len(selected), 6),
        },
        "planned_category_coverage": {
            "selected_categories": len(
                {
                    category
                    for document in selected
                    for category in document["associated_categories"]
                }
            ),
            "represented_by_answerable_specification": len(category_counts),
            "category_specification_counts": dict(sorted(category_counts.items())),
        },
        "single_document_and_multi_document_specifications": {
            "single_document": sum(
                len(specification["source_document_ids"]) == 1 for specification in specifications
            ),
            "multi_document": sum(
                len(specification["source_document_ids"]) > 1 for specification in specifications
            ),
            "no_source_planned_unanswerable": sum(
                not specification["source_document_ids"] for specification in specifications
            ),
        },
        "cross_document_targets": {
            "comparative": sum(
                specification["question_type"] == "comparative"
                and len(specification["source_document_ids"]) > 1
                for specification in specifications
            ),
            "multi_hop": sum(
                specification["question_type"] == "multi_hop"
                and len(specification["source_document_ids"]) > 1
                for specification in specifications
            ),
            "status": "provisionally_allocated; relationships require manual evidence validation",
        },
        "per_document_allocation": [
            {
                "document_id": document["document_id"],
                "title": document["document_title"],
                "primary_source_assignments": primary_document_counts[document["document_id"]],
                "supporting_source_assignments": supporting_document_counts[
                    document["document_id"]
                ],
                "total_source_assignments": document_counts[document["document_id"]],
            }
            for document in selected
        ],
        "metric_applicability": metric_counts,
        "source_verification_requirements": {
            "document_ids_requiring_identity_corroboration": verification,
            "count": len(verification),
        },
        "documents_with_limited_detected_opportunities": limited,
        "unresolved_feasibility_concerns": {
            "specification_count": sum(
                bool(specification["feasibility_concerns"]) for specification in specifications
            ),
            "items": [
                "All candidate evidence is preliminary until checked against original PDFs.",
                "Cross-paper comparability must be validated; common categories alone are insufficient.",
                "All ten planned-unanswerable cases require full-corpus answerability checks.",
                "Numerical/table/formula evidence must be verified in the original PDF.",
            ],
        },
        "no_generation_assertion": {
            "actual_questions_present": 0,
            "reference_answers_present": 0,
            "target_system_responses_used": 0,
        },
    }


def methodology_document() -> str:
    return """# Phase 1.5 — Question design

This phase freezes a reproducible blueprint for 100 future evaluation questions. It does not create question wording, reference answers, target responses, embeddings, or metric scores. The Phase 1.4 sample remains frozen.

## Taxonomy and quotas

Each future item has exactly one primary type; overlapping properties use subtypes and reasoning metadata. Conceptual (20) covers source-grounded concepts and architectures; paper-specific (25) covers a clearly identified work; comparative (20) requires an explicit supported dimension; multi-hop (15) requires at least two independent evidence passages; numerical and technical (10) preserves values, units and conditions; unanswerable (10) tests abstention, qualification, or premise correction.

| Type | Easy | Medium | Hard | Total |
| --- | ---: | ---: | ---: | ---: |
| Conceptual | 10 | 8 | 2 | 20 |
| Paper-specific | 10 | 10 | 5 | 25 |
| Comparative | 0 | 10 | 10 | 20 |
| Multi-hop | 0 | 7 | 8 | 15 |
| Numerical and technical | 5 | 3 | 2 | 10 |
| Unanswerable | 5 | 2 | 3 | 10 |

Difficulty is determined before target testing. Easy uses one direct, clearly localized fact or explanation. Medium needs qualified interpretation, multiple details, or two reasonably local evidence passages. Hard needs synthesis across distant sections or papers, careful comparison, technical interpretation, or difficult answerability/premise analysis. Target-system success never changes difficulty.

## Deterministic allocation and coverage

`question-design-allocation-v1` expands the fixed type/difficulty matrix in declared order into IDs `QSPEC-001` through `QSPEC-100`. The 90 answerable slots rotate through the 40 selected document IDs. Comparative and multi-hop cross-document slots use deterministic relationships from shared categories, followed by the broad Applications family. This produces at least ten cross-document comparative and eight cross-document multi-hop plans. These are candidate relationships, not semantic proof: generation must reject artificial comparisons and incompatible experimental results.

Planned coverage targets all 40 selected documents and all 28 represented categories. A source may be primary or supporting, but a multi-source specification counts only once toward the 100-item quota. Coverage is reported as planned allocation and must not be described as validated final-dataset coverage. Page candidates are found from local extracted text with deterministic heading, keyword and numeric-token heuristics. Such candidates are preliminary; they do not prove semantic suitability or correct PDF reading order.

## Evidence and reference answers

Every answerable item must ultimately have concise, unambiguous, independently written reference text and structured essential claims. Each essential claim maps to one or more verified evidence records containing stable document ID, SHA-256, canonical relative PDF path, catalog reference, paper title, section, zero-based PDF page index, one-based physical page number, displayed label, passage, claim IDs, and verification status. Physical pages and displayed labels remain distinct.

Numerical claims retain exact value, unit, experimental conditions and an explicitly justified tolerance. Values from tables and formulas are checked in the original PDF. Comparative claims name the dimension and retain evidence for every approach; score comparisons require compatible datasets, metrics and conditions. Multi-hop items require at least two independent passages rather than merely long answers or multiple clauses.

Unanswerable items do not receive fabricated factual references. They instead record expected abstention, qualification, contradiction, or premise correction and the evidence for that classification. Absence from the selected 40 papers never establishes corpus-level absence; later validation checks the full available collection and leaves uncertainty unresolved where necessary.

The supported-only identities for PDFs 029, 172 and 179 remain unchanged. Any associated question or reference requires title and cited-source corroboration against the original PDF before acceptance.

## Metric applicability

Answerable items plan reference-based Context Precision, Context Recall, Faithfulness, Response Relevancy and Factual Correctness, subject to later Ragas/version verification. Planned-unanswerable items use response relevancy, faithfulness where contexts and claims permit it, and a separate abstention/unsupported-claim assessment. Reference-based metrics are marked not applicable when no valid factual reference exists; non-applicability is distinct from execution failure.

Ragas construction later maps `question` to `user_input`, validated `reference_answer` to `reference`, the observed LiteratureExplorer answer to `response`, and observed retrieval results to `retrieved_contexts`. Contexts returned by a separate retrieval-only endpoint may only proxy what the generation endpoint actually used; reports must state that limitation.

## Bias prevention and acceptance

A specification is accepted for generation only when it has a clear information target, non-leading wording plan, source assignment, feasible evidence requirement, type/difficulty fit, and no near-duplicate. Final questions must require corpus grounding rather than unrestricted general knowledge and avoid familiar-topic overrepresentation, triviality, ambiguity, subjective grading, disclosure of the answer, excessive single-paper dependence, target-performance cherry-picking, invented citations or numbers, and artificial comparison or multi-hop structure.

The test dataset is generated independently of LiteratureExplorer and frozen before target-system testing. No quota is silently weakened: infeasible evidence, coverage, or cross-document relationships are reported for independent review. Acceptance in Phases 1.6–1.7 requires original-source verification, structured claims, duplicate review, answerability validation, identity corroboration where flagged, and schema validity.

## Instructions for Phase 1.6 generation

Work slot by slot without changing the fixed primary type or difficulty quota. Inspect every assigned candidate page and neighboring original-PDF pages, then either establish suitable evidence or record the slot as infeasible for review. Write one clear, non-leading question whose answer depends on the assigned scientific source. Do not copy the information target as question wording, expose the expected answer, use target-system output, or fill a quota with a merely long or multi-clause prompt.

Draft essential reference claims before prose reference text. For each claim, capture exact passages and page provenance; independently compose the concise answer from those claims. Check numeric values, tables and formulas visually in the PDF. For comparisons, name one meaningful dimension and gather evidence for each approach; for multi-hop items, demonstrate why at least two independent passages are necessary. Search the complete local collection for planned-unanswerable cases and classify confirmed contradiction, out-of-scope, insufficient evidence, or unresolved uncertainty. Run duplicate and near-duplicate review across all generated items. Do not query LiteratureExplorer until the validated dataset has been frozen.

## Known limitations

Extracted-text headings and keywords can miss sections or misread tables, formulas and multi-column layouts. Shared categories suggest, but do not prove, meaningful cross-paper relationships. The design establishes planned coverage, not retrievability or endpoint indexing. Ten unanswerable slots remain deliberately unresolved pending full-corpus checks. Actual evidence passages, claim mappings, questions and references are deferred to Phases 1.6–1.7.
"""


def build_config(
    inputs: Mapping[str, Path],
    selected: Sequence[Mapping[str, Any]],
    extracted_text_dir: Path,
) -> dict[str, Any]:
    def display_path(path: Path) -> str:
        try:
            return path.relative_to(Path.cwd().resolve()).as_posix()
        except ValueError:
            return path.as_posix()

    extracted_fingerprints: list[dict[str, str]] = []
    combined = hashlib.sha256()
    for document in selected:
        path = (extracted_text_dir.parent / str(document["extracted_text_location"])).resolve()
        fingerprint = file_fingerprint(path)
        relative_path = display_path(path)
        extracted_fingerprints.append(
            {
                "document_id": str(document["document_id"]),
                "path": relative_path,
                "sha256": fingerprint,
            }
        )
        combined.update(relative_path.encode("utf-8"))
        combined.update(b"\0")
        combined.update(fingerprint.encode("ascii"))
        combined.update(b"\n")
    return {
        "schema_version": SCHEMA_VERSION,
        "design_algorithm_version": ALGORITHM_VERSION,
        "random_seed": RANDOM_SEED,
        "question_specification_count": 100,
        "answerable_target": 90,
        "unanswerable_target": 10,
        "question_quotas": QUOTAS,
        "coverage_targets": {
            "selected_documents": 40,
            "research_categories": 28,
            "cross_document_comparative": 10,
            "cross_document_multi_hop": 8,
        },
        "schema_versions": {
            "evaluation_question": SCHEMA_VERSION,
            "question_specification": SCHEMA_VERSION,
        },
        "allocation_settings": {
            "stable_id_prefix": "QSPEC-",
            "document_assignment": "selection-order round-robin over answerable slots",
            "relationship_assignment": "shared-category groups then Applications family",
            "target_system_behavior_used": False,
        },
        "input_fingerprints": {
            label: {"path": display_path(path), "sha256": file_fingerprint(path)}
            for label, path in sorted(inputs.items())
        },
        "selected_extracted_text_fingerprints": {
            "aggregate_sha256": combined.hexdigest(),
            "files": extracted_fingerprints,
        },
        "selected_document_ids_in_order": [document["document_id"] for document in selected],
    }


def _open_atomic_text(path: Path) -> tuple[TextIO, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    descriptor = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    return os.fdopen(descriptor, "w", encoding="utf-8", newline="\n"), temporary


def _write_json(path: Path, value: Any) -> None:
    output, temporary = _open_atomic_text(path)
    with output:
        json.dump(value, output, ensure_ascii=False, indent=2, sort_keys=True)
        output.write("\n")
    temporary.replace(path)


def _write_jsonl(path: Path, records: Sequence[Mapping[str, Any]]) -> None:
    output, temporary = _open_atomic_text(path)
    with output:
        for record in records:
            output.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    temporary.replace(path)


def _write_text(path: Path, value: str) -> None:
    output, temporary = _open_atomic_text(path)
    with output:
        output.write(value)
    temporary.replace(path)


def _write_distribution_csv(path: Path) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=("question_type", *DIFFICULTIES, "total"))
    writer.writeheader()
    for question_type in QUESTION_TYPES:
        writer.writerow(
            {
                "question_type": question_type,
                **QUOTAS[question_type],
                "total": sum(QUOTAS[question_type].values()),
            }
        )
    _write_text(path, buffer.getvalue())


def _write_distribution_chart(path: Path) -> None:
    labels = [question_type.replace("_", " ").title() for question_type in QUESTION_TYPES]
    positions = list(range(len(labels)))
    bottoms = [0] * len(labels)
    colors = {"easy": "#4C9F70", "medium": "#E3A548", "hard": "#B85450"}
    figure, axis = plt.subplots(figsize=(11, 6.5))
    for difficulty in DIFFICULTIES:
        values = [QUOTAS[question_type][difficulty] for question_type in QUESTION_TYPES]
        axis.bar(
            positions, values, bottom=bottoms, label=difficulty.title(), color=colors[difficulty]
        )
        bottoms = [bottom + value for bottom, value in zip(bottoms, values, strict=True)]
    axis.set_xticks(positions, labels, rotation=20, ha="right")
    axis.set_ylabel("Planned question specifications")
    axis.set_title("Phase 1.5 planned type and difficulty distribution")
    axis.legend()
    axis.grid(axis="y", alpha=0.25)
    axis.set_axisbelow(True)
    figure.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("wb") as output:
        figure.savefig(
            output, format="png", dpi=160, metadata={"Software": "literature_eval.question_design"}
        )
    plt.close(figure)
    temporary.replace(path)


def run_question_design(
    selected_path: Path = DEFAULT_SELECTED,
    sampling_summary_path: Path = DEFAULT_SAMPLING_SUMMARY,
    sampling_config_path: Path = DEFAULT_SAMPLING_CONFIG,
    category_distribution_path: Path = DEFAULT_CATEGORY_DISTRIBUTION,
    manifest_path: Path = DEFAULT_MANIFEST,
    catalog_path: Path = DEFAULT_CATALOG,
    source_dir: Path = DEFAULT_SOURCE_DIR,
    extracted_text_dir: Path = DEFAULT_EXTRACTED_TEXT_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    methodology_path: Path = DEFAULT_METHODOLOGY,
    evaluation_schema_path: Path = DEFAULT_EVALUATION_SCHEMA,
    specification_schema_path: Path = DEFAULT_SPECIFICATION_SCHEMA,
) -> dict[str, Any]:
    """Validate frozen inputs and publish the Phase 1.5 design artifacts."""
    input_paths = {
        "selected documents": selected_path,
        "sampling summary": sampling_summary_path,
        "sampling config": sampling_config_path,
        "sampling category distribution": category_distribution_path,
        "validated manifest": manifest_path,
        "normalized catalog": catalog_path,
    }
    output_paths = {key: output_dir / name for key, name in OUTPUT_NAMES.items()} | {
        "methodology": methodology_path,
        "evaluation schema": evaluation_schema_path,
        "specification schema": specification_schema_path,
    }
    inputs, _, extracted, outputs = validate_paths(
        input_paths, source_dir, extracted_text_dir, output_paths
    )
    sampling_summary = _load_json(inputs["sampling summary"], "sampling summary")
    selected = validate_selected_documents(
        _load_jsonl(inputs["selected documents"], "selected documents"), sampling_summary
    )
    validate_input_provenance(
        selected,
        _load_jsonl(inputs["validated manifest"], "validated manifest"),
        _load_jsonl(inputs["normalized catalog"], "normalized catalog"),
        _load_json(inputs["sampling config"], "sampling config"),
        _resolve(source_dir, "source directory"),
    )
    suitability = build_suitability_records(selected, extracted)
    specifications = build_question_specifications(selected, suitability)
    spec_schema = specification_schema()
    eval_schema = evaluation_question_schema()
    for specification in specifications:
        validate_against_schema(specification, spec_schema)
    summary = build_summary(specifications, selected, suitability)
    config = build_config(inputs, selected, extracted)
    _write_json(outputs["evaluation schema"], eval_schema)
    _write_json(outputs["specification schema"], spec_schema)
    _write_text(outputs["methodology"], methodology_document())
    _write_json(outputs["config"], config)
    _write_jsonl(outputs["suitability"], suitability)
    _write_jsonl(outputs["specifications"], specifications)
    _write_json(outputs["summary"], summary)
    _write_distribution_csv(outputs["distribution_csv"])
    _write_distribution_chart(outputs["distribution_chart"])
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selected-documents", type=Path, default=DEFAULT_SELECTED)
    parser.add_argument("--sampling-summary", type=Path, default=DEFAULT_SAMPLING_SUMMARY)
    parser.add_argument("--sampling-config", type=Path, default=DEFAULT_SAMPLING_CONFIG)
    parser.add_argument("--category-distribution", type=Path, default=DEFAULT_CATEGORY_DISTRIBUTION)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--extracted-text-dir", type=Path, default=DEFAULT_EXTRACTED_TEXT_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--methodology-output", type=Path, default=DEFAULT_METHODOLOGY)
    parser.add_argument("--evaluation-schema-output", type=Path, default=DEFAULT_EVALUATION_SCHEMA)
    parser.add_argument(
        "--specification-schema-output", type=Path, default=DEFAULT_SPECIFICATION_SCHEMA
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        summary = run_question_design(
            args.selected_documents,
            args.sampling_summary,
            args.sampling_config,
            args.category_distribution,
            args.manifest,
            args.catalog,
            args.source_dir,
            args.extracted_text_dir,
            args.output_dir,
            args.methodology_output,
            args.evaluation_schema_output,
            args.specification_schema_output,
        )
    except (FileNotFoundError, OSError, ValueError) as error:
        print(f"Question design failed: {error}", file=sys.stderr)
        return 1
    print(
        f"Planned {summary['total_planned_questions']} question specifications with "
        f"{summary['planned_document_coverage']['represented_by_answerable_specification']}/"
        f"{summary['planned_document_coverage']['selected_documents']} documents covered.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
