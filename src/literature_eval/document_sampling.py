"""Create a deterministic, category-stratified sample of validated documents."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import random
import shutil
import statistics
import sys
import tempfile
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from itertools import combinations
from pathlib import Path
from typing import Any, BinaryIO, TextIO

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt  # noqa: E402

DEFAULT_MANIFEST = Path("data/private/validated_document_manifest.jsonl")
DEFAULT_VALIDATION_SUMMARY = Path("data/private/document_validation_summary.json")
DEFAULT_SOURCE_DIR = Path("data/source_papers")
DEFAULT_OUTPUT_DIR = Path("data/private")
DEFAULT_SAMPLE_SIZE = 40
DEFAULT_SEED = 42
DEFAULT_MINIMUM_CATEGORY_COVERAGE = 1
ALGORITHM_VERSION = "category-stratified-v1"

OUTPUT_NAMES = {
    "selected": "selected_documents.jsonl",
    "summary": "document_sampling_summary.json",
    "category_csv": "sampling_category_distribution.csv",
    "category_chart": "sampling_category_distribution.png",
    "config": "document_sampling_config.json",
}
OWNERSHIP_MARKER = ".literature_eval_document_sampling.json"
OWNERSHIP_VALUE = {"owner": "literature_eval.document_sampling", "schema_version": 1}
ELIGIBLE_STATUSES = {"eligible", "eligible_with_warnings"}
VALID_ELIGIBILITY_STATUSES = ELIGIBLE_STATUSES | {"requires_review", "ineligible"}
VALID_IDENTITY_STATUSES = {
    "verified",
    "supported_but_not_fully_verified",
    "conflicting_evidence",
    "insufficient_evidence",
}
REQUIRED_FIELDS = {
    "document_id",
    "sha256",
    "canonical_pdf_path",
    "all_original_pdf_paths",
    "catalog_record_references",
    "original_catalog_identifiers",
    "verified_or_supported_title",
    "associated_categories",
    "bibliographic_metadata",
    "identity_verification_status",
    "text_quality_statistics",
    "extracted_text_location",
    "eligibility_status",
    "warnings",
    "exclusion_reasons",
}


def _resolve(path: Path, label: str) -> Path:
    try:
        return path.resolve()
    except (OSError, RuntimeError) as error:
        raise ValueError(f"Cannot resolve {label} path {path}: {error}") from error


def _paths_overlap(first: Path, second: Path) -> bool:
    return first == second or first.is_relative_to(second) or second.is_relative_to(first)


def _safe_relative_path(root: Path, value: object, label: str) -> Path:
    relative = Path(str(value))
    if not str(value) or relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Unsafe {label}: {value!r}")
    candidate = _resolve(root.joinpath(*relative.parts), label)
    if not candidate.is_relative_to(root):
        raise ValueError(f"{label.capitalize()} escapes its protected root: {value!r}")
    cursor = root
    for part in relative.parts:
        cursor /= part
        if cursor.is_symlink():
            raise ValueError(f"{label.capitalize()} uses a symbolic link: {value!r}")
    return candidate


def validate_paths(
    manifest_path: Path,
    validation_summary_path: Path,
    source_dir: Path,
    output_dir: Path,
) -> tuple[Path, Path, Path, Path]:
    """Resolve paths and reject output/source/input ancestor aliases."""
    manifest = _resolve(manifest_path, "validated manifest")
    validation_summary = _resolve(validation_summary_path, "validation summary")
    source = _resolve(source_dir, "source directory")
    if output_dir.is_symlink():
        raise ValueError(f"Output directory must not be a symbolic link: {output_dir}")
    output = _resolve(output_dir, "output directory")
    if not manifest.is_file():
        raise FileNotFoundError(f"Validated manifest does not exist: {manifest}")
    if not validation_summary.is_file():
        raise FileNotFoundError(f"Validation summary does not exist: {validation_summary}")
    if not source.is_dir():
        raise FileNotFoundError(f"Source directory does not exist: {source}")
    if output == source or output.is_relative_to(source):
        raise ValueError(f"Output directory must be outside the source directory: {output}")
    if output.exists() and not output.is_dir():
        raise ValueError(f"Output path is not a directory: {output}")

    protected = {
        "validated manifest": manifest,
        "validation summary": validation_summary,
        "source directory": source,
        "extracted-text directory": _resolve(manifest.parent / "extracted_text", "extracted text"),
    }
    candidates: dict[str, Path] = {}
    for key, name in OUTPUT_NAMES.items():
        unresolved = output / name
        if unresolved.is_symlink():
            raise ValueError(f"{key} output must not be a symbolic link: {unresolved}")
        if unresolved.is_dir():
            raise ValueError(f"{key} output path is a directory: {unresolved}")
        candidates[f"{key} output"] = _resolve(unresolved, f"{key} output")
    candidates["ownership marker"] = _resolve(
        output / OWNERSHIP_MARKER, "sampling ownership marker"
    )
    for output_label, output_path in candidates.items():
        for protected_label, protected_path in protected.items():
            if _paths_overlap(output_path, protected_path):
                raise ValueError(
                    f"Path overlap: {output_label} {output_path} overlaps protected "
                    f"{protected_label} {protected_path}"
                )
    for (first_label, first), (second_label, second) in combinations(candidates.items(), 2):
        if _paths_overlap(first, second):
            raise ValueError(
                f"Path overlap: {first_label} {first} and {second_label} {second} overlap"
            )
    return manifest, validation_summary, source, output


def manifest_fingerprint(path: Path) -> str:
    """Hash the exact manifest bytes incrementally."""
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
        raise ValueError(f"{label.capitalize()} must contain a JSON object: {path}")
    return value


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    try:
        with path.open(encoding="utf-8") as source:
            for line_number, line in enumerate(source, start=1):
                if not line.strip():
                    continue
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError(f"line {line_number} is not a JSON object")
                records.append(value)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        raise ValueError(f"Cannot read validated manifest {path}: {error}") from error
    return records


def _validate_string_list(record: Mapping[str, Any], field: str, *, nonempty: bool) -> list[str]:
    value = record.get(field)
    if not isinstance(value, list) or (nonempty and not value):
        raise ValueError(
            f"Manifest field {field!r} must be a{' non-empty' if nonempty else ''} list"
        )
    if any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError(f"Manifest field {field!r} contains a blank or non-string value")
    if len(value) != len(set(value)):
        raise ValueError(f"Manifest field {field!r} contains duplicate values")
    return value


def validate_manifest(
    records: Sequence[dict[str, Any]],
    manifest_path: Path,
    source_dir: Path,
    validation_summary: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Validate manifest identity, provenance, eligibility, and referenced local files."""
    if not records:
        raise ValueError("Validated manifest is empty")
    identifiers: set[str] = set()
    hashes: set[str] = set()
    extracted_root = _resolve(manifest_path.parent / "extracted_text", "extracted text")
    for index, record in enumerate(records, start=1):
        missing = sorted(REQUIRED_FIELDS - set(record))
        if missing:
            raise ValueError(f"Manifest record {index} is missing required fields: {missing}")
        document_id = record["document_id"]
        digest = record["sha256"]
        if not isinstance(document_id, str) or not document_id:
            raise ValueError(f"Manifest record {index} has an invalid document_id")
        if document_id in identifiers:
            raise ValueError(f"Duplicate document_id in manifest: {document_id}")
        identifiers.add(document_id)
        if not isinstance(digest, str) or not re_full_sha256(digest):
            raise ValueError(f"Manifest record {index} has an invalid SHA-256")
        if digest in hashes:
            raise ValueError(f"Duplicate SHA-256 in manifest: {digest}")
        hashes.add(digest)
        if document_id != f"sha256-{digest}":
            raise ValueError(f"Document ID does not match SHA-256: {document_id}")
        eligibility = record["eligibility_status"]
        if eligibility not in VALID_ELIGIBILITY_STATUSES:
            raise ValueError(f"Invalid eligibility status for {document_id}: {eligibility!r}")
        identity = record["identity_verification_status"]
        if identity not in VALID_IDENTITY_STATUSES:
            raise ValueError(f"Invalid identity status for {document_id}: {identity!r}")
        categories = _validate_string_list(record, "associated_categories", nonempty=True)
        if categories != sorted(categories) or len(categories) != len(set(categories)):
            raise ValueError(f"Categories must be sorted and unique for {document_id}")
        original_paths = _validate_string_list(record, "all_original_pdf_paths", nonempty=True)
        _validate_string_list(record, "catalog_record_references", nonempty=True)
        _validate_string_list(record, "original_catalog_identifiers", nonempty=True)
        _validate_string_list(record, "warnings", nonempty=False)
        _validate_string_list(record, "exclusion_reasons", nonempty=False)
        title = record["verified_or_supported_title"]
        if title is not None and (not isinstance(title, str) or not title.strip()):
            raise ValueError(f"Manifest title is invalid for {document_id}")
        if not isinstance(record["bibliographic_metadata"], dict):
            raise ValueError(f"Bibliographic metadata must be an object for {document_id}")
        metadata = record["bibliographic_metadata"]
        if not isinstance(metadata.get("values"), dict) or not isinstance(
            metadata.get("provenance"), dict
        ):
            raise ValueError(f"Bibliographic metadata lacks values/provenance for {document_id}")
        if not isinstance(record["text_quality_statistics"], dict):
            raise ValueError(f"Text quality statistics must be an object for {document_id}")
        for numeric_field in ("total_pages", "total_extracted_words"):
            value = record["text_quality_statistics"].get(numeric_field)
            if not isinstance(value, int) or value < 0:
                raise ValueError(f"Invalid {numeric_field} for {document_id}")
        canonical = _safe_relative_path(
            source_dir, record["canonical_pdf_path"], "canonical PDF path"
        )
        if record["canonical_pdf_path"] not in original_paths:
            raise ValueError(f"Canonical PDF is not among original paths for {document_id}")
        if not canonical.is_file():
            raise ValueError(f"Canonical PDF is unavailable for {document_id}: {canonical}")
        for original_path in original_paths:
            original = _safe_relative_path(source_dir, original_path, "original PDF path")
            if not original.is_file():
                raise ValueError(f"Original PDF is unavailable for {document_id}: {original}")
        extracted = _safe_relative_path(
            manifest_path.parent,
            record["extracted_text_location"],
            "extracted-text location",
        )
        if (
            not extracted.is_relative_to(extracted_root)
            or extracted.name != f"{document_id}.jsonl"
            or not extracted.is_file()
        ):
            raise ValueError(
                f"Extracted-text file is unavailable or outside extracted_text for {document_id}"
            )
    expected_count = validation_summary.get("distinct_content_groups")
    if expected_count != len(records):
        raise ValueError(
            f"Validation summary distinct-content count {expected_count!r} does not match "
            f"manifest length {len(records)}"
        )
    actual_statuses = Counter(record["eligibility_status"] for record in records)
    expected_statuses = validation_summary.get("eligibility_status_counts_distinct_documents", {})
    if dict(sorted(actual_statuses.items())) != dict(sorted(expected_statuses.items())):
        raise ValueError("Validation summary eligibility counts do not match the manifest")
    return sorted(records, key=lambda record: record["document_id"])


def re_full_sha256(value: str) -> bool:
    return len(value) == 64 and all(character in "0123456789abcdef" for character in value)


def build_population(
    records: Sequence[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return automatically eligible documents and explicit exclusion statistics."""
    population = [record for record in records if record["eligibility_status"] in ELIGIBLE_STATUSES]
    excluded = [
        record for record in records if record["eligibility_status"] not in ELIGIBLE_STATUSES
    ]
    exclusion_statuses = Counter(record["eligibility_status"] for record in excluded)
    exclusion_reasons = Counter(
        reason for record in excluded for reason in record.get("exclusion_reasons", [])
    )
    return population, {
        "manifest_documents": len(records),
        "eligible_population": len(population),
        "excluded_documents": len(excluded),
        "excluded_status_counts": dict(sorted(exclusion_statuses.items())),
        "exclusion_reason_counts": dict(sorted(exclusion_reasons.items())),
        "excluded_document_ids": [record["document_id"] for record in excluded],
    }


def _category_documents(
    population: Sequence[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    by_category: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in population:
        for category in record["associated_categories"]:
            by_category[category].append(record)
    return {
        category: sorted(records, key=lambda record: record["document_id"])
        for category, records in sorted(by_category.items())
    }


def _largest_remainder_allocations(
    category_counts: Mapping[str, int], slots: int, rng: random.Random
) -> dict[str, int]:
    if slots == 0:
        return {category: 0 for category in category_counts}
    total_assignments = sum(category_counts.values())
    raw = {
        category: slots * count / total_assignments for category, count in category_counts.items()
    }
    allocation = {category: math.floor(value) for category, value in raw.items()}
    remaining = slots - sum(allocation.values())
    random_rank = {category: rng.random() for category in sorted(category_counts)}
    order = sorted(
        category_counts,
        key=lambda category: (-(raw[category] - allocation[category]), random_rank[category]),
    )
    for category in order[:remaining]:
        allocation[category] += 1
    return allocation


def sample_documents(
    population: Sequence[dict[str, Any]],
    *,
    sample_size: int,
    seed: int,
    minimum_category_coverage: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Select category coverage first, then proportionally allocated additional documents."""
    if sample_size < 1:
        raise ValueError("sample_size must be at least 1")
    if minimum_category_coverage < 0:
        raise ValueError("minimum_category_coverage cannot be negative")
    if sample_size > len(population):
        raise ValueError(
            f"Requested sample size {sample_size} exceeds eligible population {len(population)}"
        )
    by_category = _category_documents(population)
    if not by_category:
        raise ValueError("Eligible population has no research categories")
    insufficient = {
        category: len(records)
        for category, records in by_category.items()
        if len(records) < minimum_category_coverage
    }
    if insufficient:
        raise ValueError(
            "Minimum category coverage is infeasible because eligible category populations are "
            f"too small: {insufficient}"
        )

    rng = random.Random(seed)
    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()
    coverage_counts = Counter()
    selection_metadata: dict[str, dict[str, Any]] = {}
    random_rank = {record["document_id"]: rng.random() for record in population}
    while any(coverage_counts[category] < minimum_category_coverage for category in by_category):
        if len(selected) >= sample_size:
            deficits = {
                category: minimum_category_coverage - coverage_counts[category]
                for category in by_category
                if coverage_counts[category] < minimum_category_coverage
            }
            raise ValueError(
                f"Sample size {sample_size} cannot satisfy minimum category coverage: {deficits}"
            )
        candidates = [record for record in population if record["document_id"] not in selected_ids]
        scored: list[tuple[float, int, float, str, dict[str, Any], list[str]]] = []
        for record in candidates:
            contributing = sorted(
                category
                for category in record["associated_categories"]
                if coverage_counts[category] < minimum_category_coverage
            )
            if not contributing:
                continue
            rarity_score = sum(1 / len(by_category[category]) for category in contributing)
            scored.append(
                (
                    rarity_score,
                    len(contributing),
                    random_rank[record["document_id"]],
                    record["document_id"],
                    record,
                    contributing,
                )
            )
        if not scored:
            raise ValueError("Minimum category coverage is infeasible with remaining documents")
        _, _, _, _, chosen, contributing = max(scored, key=lambda item: item[:4])
        selected.append(chosen)
        selected_ids.add(chosen["document_id"])
        coverage_counts.update(chosen["associated_categories"])
        selection_metadata[chosen["document_id"]] = {
            "selection_reason": "minimum_category_coverage",
            "categories_contributing_to_selection": contributing,
            "allocation_category": None,
        }

    coverage_selection_count = len(selected)
    additional_slots = sample_size - coverage_selection_count
    category_counts = {category: len(records) for category, records in by_category.items()}
    quotas = _largest_remainder_allocations(category_counts, additional_slots, rng)
    tokens = [category for category in sorted(quotas) for _ in range(quotas[category])]
    rng.shuffle(tokens)
    allocated = Counter()
    redistributions: list[dict[str, str]] = []
    for requested_category in tokens:
        category = requested_category
        candidates = [
            record for record in by_category[category] if record["document_id"] not in selected_ids
        ]
        if not candidates:
            available_categories = [
                candidate_category
                for candidate_category, records in by_category.items()
                if any(record["document_id"] not in selected_ids for record in records)
            ]
            if not available_categories:
                raise ValueError("No unselected documents remain for proportional allocation")
            category_rank = {item: rng.random() for item in available_categories}
            category = max(
                available_categories,
                key=lambda item: (
                    len(
                        [
                            record
                            for record in by_category[item]
                            if record["document_id"] not in selected_ids
                        ]
                    ),
                    category_counts[item],
                    category_rank[item],
                    item,
                ),
            )
            candidates = [
                record
                for record in by_category[category]
                if record["document_id"] not in selected_ids
            ]
            redistributions.append({"from_category": requested_category, "to_category": category})
        chosen = rng.choice(sorted(candidates, key=lambda record: record["document_id"]))
        selected.append(chosen)
        selected_ids.add(chosen["document_id"])
        allocated[category] += 1
        selection_metadata[chosen["document_id"]] = {
            "selection_reason": "proportional_additional_allocation",
            "categories_contributing_to_selection": [category],
            "allocation_category": category,
        }

    if len(selected) != sample_size or len(selected_ids) != sample_size:
        raise RuntimeError("Sampling did not produce the requested number of distinct documents")
    selected_hashes = {record["sha256"] for record in selected}
    if len(selected_hashes) != sample_size:
        raise RuntimeError("Sampling produced duplicate SHA-256 content")
    annotated: list[dict[str, Any]] = []
    for order, record in enumerate(selected, start=1):
        annotated.append(
            {**record, "selection_order": order, **selection_metadata[record["document_id"]]}
        )
    return annotated, {
        "coverage_selection_count": coverage_selection_count,
        "additional_selection_count": additional_slots,
        "proportional_additional_quotas": dict(sorted(quotas.items())),
        "actual_additional_allocations": dict(sorted(allocated.items())),
        "redistributions": redistributions,
    }


def _distribution(values: Sequence[int]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "minimum": None, "maximum": None, "mean": None, "median": None}
    return {
        "count": len(values),
        "minimum": min(values),
        "maximum": max(values),
        "mean": round(statistics.fmean(values), 6),
        "median": float(statistics.median(values)),
    }


def build_category_distribution(
    population: Sequence[dict[str, Any]], selected: Sequence[dict[str, Any]]
) -> list[dict[str, Any]]:
    population_counts = Counter(
        category for record in population for category in record["associated_categories"]
    )
    selected_counts = Counter(
        category for record in selected for category in record["associated_categories"]
    )
    return [
        {
            "category": category,
            "eligible_population_count": population_counts[category],
            "selected_document_count": selected_counts[category],
            "population_proportion": round(population_counts[category] / len(population), 8),
            "sample_proportion": round(selected_counts[category] / len(selected), 8),
            "proportion_difference": round(
                selected_counts[category] / len(selected)
                - population_counts[category] / len(population),
                8,
            ),
            "category_coverage_status": "covered" if selected_counts[category] else "not_covered",
        }
        for category in sorted(population_counts)
    ]


def _metadata_availability(records: Sequence[dict[str, Any]]) -> dict[str, int]:
    counts = Counter()
    for record in records:
        for field, value in record["bibliographic_metadata"]["values"].items():
            if value is not None:
                counts[field] += 1
    return dict(sorted(counts.items()))


def build_summary(
    population: Sequence[dict[str, Any]],
    selected: Sequence[dict[str, Any]],
    exclusions: Mapping[str, Any],
    category_distribution: Sequence[dict[str, Any]],
    allocation: Mapping[str, Any],
    *,
    sample_size: int,
    seed: int,
    minimum_category_coverage: int,
    fingerprint: str,
) -> dict[str, Any]:
    identity_population = Counter(record["identity_verification_status"] for record in population)
    identity_sample = Counter(record["identity_verification_status"] for record in selected)
    eligibility_population = Counter(record["eligibility_status"] for record in population)
    eligibility_sample = Counter(record["eligibility_status"] for record in selected)
    oversampled = [
        row["category"] for row in category_distribution if row["proportion_difference"] > 0
    ]
    undersampled = [
        row["category"] for row in category_distribution if row["proportion_difference"] < 0
    ]
    supported = [
        record["document_id"]
        for record in selected
        if record["identity_verification_status"] == "supported_but_not_fully_verified"
    ]
    categories_covered = sum(
        row["category_coverage_status"] == "covered" for row in category_distribution
    )
    return {
        "schema_version": 1,
        "sampling_algorithm_version": ALGORITHM_VERSION,
        "methodology": {
            "coverage_phase": (
                "Repeatedly choose an unselected document covering deficient categories, maximizing "
                "inverse-population rarity, then number of categories, with seeded random ranks for ties."
            ),
            "additional_phase": (
                "Allocate remaining selection ownership to categories in proportion to eligible "
                "category-assignment counts using largest remainders; shuffle allocation tokens and "
                "choose uniformly from each category's remaining documents with the seeded PRNG. "
                "Exhausted allocations are redistributed to categories with remaining candidates."
            ),
            "randomization": "Python random.Random with sorted candidate inputs and the recorded seed.",
            "selection_probabilities": (
                "No closed-form inclusion probabilities are claimed because coverage, overlapping "
                "categories, and adaptive redistribution make selection sequential. Candidate choice "
                "within an allocated category is uniform among its remaining documents."
            ),
            "representation_limitation": (
                "Category-balanced sampling intentionally improves topic coverage and is not an "
                "unbiased or statistically representative sample of the whole corpus."
            ),
        },
        "reproducibility": {
            "seed": seed,
            "requested_sample_size": sample_size,
            "minimum_category_coverage": minimum_category_coverage,
            "manifest_sha256": fingerprint,
            "selected_document_ids_in_order": [record["document_id"] for record in selected],
        },
        "population": dict(exclusions),
        "requested_sample_size": sample_size,
        "actual_sample_size": len(selected),
        "sampling_fraction": round(len(selected) / len(population), 8),
        "eligible_categories": len(category_distribution),
        "categories_represented": categories_covered,
        "category_coverage_percentage": round(
            100 * categories_covered / len(category_distribution), 6
        ),
        "category_proportion_denominators": {
            "population": len(population),
            "sample": len(selected),
            "eligible_category_assignments": sum(
                row["eligible_population_count"] for row in category_distribution
            ),
            "sample_category_assignments": sum(
                row["selected_document_count"] for row in category_distribution
            ),
            "method": (
                "Each category count is unique documents assigned that category divided by unique "
                "documents. Multi-category documents appear in every associated category, so "
                "category proportions need not sum to one."
            ),
        },
        "category_distribution": list(category_distribution),
        "oversampled_categories": oversampled,
        "undersampled_categories": undersampled,
        "allocation": dict(allocation),
        "identity_status_distribution": {
            "eligible_population": dict(sorted(identity_population.items())),
            "sample": dict(sorted(identity_sample.items())),
        },
        "eligibility_status_distribution": {
            "eligible_population": dict(sorted(eligibility_population.items())),
            "sample": dict(sorted(eligibility_sample.items())),
        },
        "page_count_distribution": {
            "eligible_population": _distribution(
                [record["text_quality_statistics"]["total_pages"] for record in population]
            ),
            "sample": _distribution(
                [record["text_quality_statistics"]["total_pages"] for record in selected]
            ),
        },
        "word_count_distribution": {
            "eligible_population": _distribution(
                [
                    record["text_quality_statistics"]["total_extracted_words"]
                    for record in population
                ]
            ),
            "sample": _distribution(
                [record["text_quality_statistics"]["total_extracted_words"] for record in selected]
            ),
        },
        "bibliographic_metadata_availability": {
            "eligible_population": _metadata_availability(population),
            "sample": _metadata_availability(selected),
        },
        "selected_documents_requiring_additional_identity_corroboration": supported,
        "limitations": [
            "The sample is category-balanced rather than statistically representative.",
            "Multi-category overlap couples category inclusion probabilities.",
            "Supported-only identities require source corroboration before generated questions or answers are accepted.",
            "No target-system behavior, anticipated difficulty, popularity, or publication metadata influenced selection.",
        ],
    }


def selected_output_records(selected: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Project selected manifest records into the documented Phase 1.4 schema."""
    output: list[dict[str, Any]] = []
    for record in selected:
        requires_corroboration = (
            record["identity_verification_status"] == "supported_but_not_fully_verified"
        )
        output.append(
            {
                "schema_version": 1,
                "document_id": record["document_id"],
                "sha256": record["sha256"],
                "canonical_pdf_path": record["canonical_pdf_path"],
                "all_original_pdf_paths": record["all_original_pdf_paths"],
                "catalog_record_references": record["catalog_record_references"],
                "original_catalog_identifiers": record["original_catalog_identifiers"],
                "document_title": record["verified_or_supported_title"],
                "associated_categories": record["associated_categories"],
                "bibliographic_metadata": record["bibliographic_metadata"],
                "identity_verification_status": record["identity_verification_status"],
                "eligibility_status": record["eligibility_status"],
                "validation_warnings": record["warnings"],
                "exclusion_reasons": record["exclusion_reasons"],
                "text_quality_statistics": record["text_quality_statistics"],
                "extracted_text_location": record["extracted_text_location"],
                "selection_order": record["selection_order"],
                "selection_reason": record["selection_reason"],
                "allocation_category": record["allocation_category"],
                "categories_contributing_to_selection": record[
                    "categories_contributing_to_selection"
                ],
                "additional_source_verification_requirements": (
                    [
                        "Corroborate the paper title and cited source pages before accepting generated questions or reference answers."
                    ]
                    if requires_corroboration
                    else []
                ),
            }
        )
    return output


def _open_atomic_text(path: Path) -> tuple[TextIO, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    descriptor = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    return os.fdopen(descriptor, "w", encoding="utf-8", newline="\n"), temporary


def _open_atomic_binary(path: Path) -> tuple[BinaryIO, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    descriptor = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    return os.fdopen(descriptor, "wb"), temporary


def _write_json(path: Path, value: object) -> None:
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


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    fieldnames = (
        "category",
        "eligible_population_count",
        "selected_document_count",
        "population_proportion",
        "sample_proportion",
        "proportion_difference",
        "category_coverage_status",
    )
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    output, temporary = _open_atomic_text(path)
    with output:
        output.write(buffer.getvalue())
    temporary.replace(path)


def _write_chart(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    categories = [str(row["category"]) for row in rows]
    population = [100 * float(row["population_proportion"]) for row in rows]
    sample = [100 * float(row["sample_proportion"]) for row in rows]
    positions = list(range(len(categories)))
    figure, axis = plt.subplots(figsize=(12, max(7, 0.32 * len(categories) + 2)))
    axis.barh(
        [position + 0.2 for position in positions],
        population,
        height=0.38,
        label="Eligible population",
    )
    axis.barh(
        [position - 0.2 for position in positions], sample, height=0.38, label="Selected sample"
    )
    axis.set_yticks(positions, categories)
    axis.set_xlabel("Documents assigned category (%)")
    axis.set_title("Eligible population and selected-sample category proportions")
    axis.legend()
    axis.grid(axis="x", alpha=0.25)
    axis.set_axisbelow(True)
    figure.tight_layout()
    output, temporary = _open_atomic_binary(path)
    try:
        with output:
            figure.savefig(
                output,
                format="png",
                dpi=160,
                metadata={"Software": "literature_eval.document_sampling"},
            )
    finally:
        plt.close(figure)
    temporary.replace(path)


def _existing_outputs_are_owned(output: Path) -> bool:
    marker = output / OWNERSHIP_MARKER
    try:
        return json.loads(marker.read_text(encoding="utf-8")) == OWNERSHIP_VALUE
    except (OSError, json.JSONDecodeError):
        return False


def _publish(stage: Path, output: Path) -> None:
    names = [*OUTPUT_NAMES.values(), OWNERSHIP_MARKER]
    existing = [
        output / name for name in names if (output / name).exists() or (output / name).is_symlink()
    ]
    if existing and not _existing_outputs_are_owned(output):
        raise ValueError("Existing sampling output names are not proven owned; refusing overwrite")
    backup = Path(tempfile.mkdtemp(prefix=".document-sampling-backup-", dir=output))
    moved: list[str] = []
    published: list[str] = []
    try:
        for name in names:
            current = output / name
            if current.exists() or current.is_symlink():
                current.replace(backup / name)
                moved.append(name)
        for name in names:
            staged = stage / name
            if not staged.is_file() or staged.is_symlink():
                raise ValueError(f"Staged sampling artifact missing or unsafe: {staged}")
            staged.replace(output / name)
            published.append(name)
    except Exception:
        for name in published:
            (output / name).unlink(missing_ok=True)
        try:
            for name in moved:
                (backup / name).replace(output / name)
        except Exception as restore_error:
            raise RuntimeError(
                f"Sampling publication rollback incomplete; backup: {backup}"
            ) from restore_error
        shutil.rmtree(backup)
        raise
    shutil.rmtree(backup)


def run_sampling(
    manifest_path: Path = DEFAULT_MANIFEST,
    validation_summary_path: Path = DEFAULT_VALIDATION_SUMMARY,
    source_dir: Path = DEFAULT_SOURCE_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    sample_size: int = DEFAULT_SAMPLE_SIZE,
    seed: int = DEFAULT_SEED,
    minimum_category_coverage: int = DEFAULT_MINIMUM_CATEGORY_COVERAGE,
) -> dict[str, Any]:
    """Validate inputs, sample documents, and atomically publish deterministic artifacts."""
    manifest_path, validation_summary_path, source_dir, output = validate_paths(
        manifest_path, validation_summary_path, source_dir, output_dir
    )
    records = _load_jsonl(manifest_path)
    validation_summary = _load_json(validation_summary_path, "validation summary")
    records = validate_manifest(records, manifest_path, source_dir, validation_summary)
    population, exclusions = build_population(records)
    fingerprint = manifest_fingerprint(manifest_path)
    selected, allocation = sample_documents(
        population,
        sample_size=sample_size,
        seed=seed,
        minimum_category_coverage=minimum_category_coverage,
    )
    distribution = build_category_distribution(population, selected)
    summary = build_summary(
        population,
        selected,
        exclusions,
        distribution,
        allocation,
        sample_size=sample_size,
        seed=seed,
        minimum_category_coverage=minimum_category_coverage,
        fingerprint=fingerprint,
    )
    config = {
        "schema_version": 1,
        "sampling_algorithm_version": ALGORITHM_VERSION,
        "random_seed": seed,
        "requested_sample_size": sample_size,
        "minimum_category_coverage": minimum_category_coverage,
        "manifest_sha256": fingerprint,
        "selected_document_ids_in_order": [record["document_id"] for record in selected],
    }
    output.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".document-sampling-stage-", dir=output))
    try:
        _write_jsonl(stage / OUTPUT_NAMES["selected"], selected_output_records(selected))
        _write_json(stage / OUTPUT_NAMES["summary"], summary)
        _write_csv(stage / OUTPUT_NAMES["category_csv"], distribution)
        _write_chart(stage / OUTPUT_NAMES["category_chart"], distribution)
        _write_json(stage / OUTPUT_NAMES["config"], config)
        _write_json(stage / OWNERSHIP_MARKER, OWNERSHIP_VALUE)
        _publish(stage, output)
    finally:
        if stage.exists():
            if (
                stage.is_symlink()
                or stage.parent != output
                or not stage.name.startswith(".document-sampling-stage-")
            ):
                raise ValueError(f"Refusing unsafe sampling-stage cleanup: {stage}")
            shutil.rmtree(stage)
    return summary


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return parsed


def _nonnegative_int(value: str) -> int:
    parsed = int(value)
    if parsed < 0:
        raise argparse.ArgumentTypeError("cannot be negative")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--validation-summary", type=Path, default=DEFAULT_VALIDATION_SUMMARY)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--sample-size", type=_positive_int, default=DEFAULT_SAMPLE_SIZE)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--minimum-category-coverage",
        type=_nonnegative_int,
        default=DEFAULT_MINIMUM_CATEGORY_COVERAGE,
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        summary = run_sampling(
            args.manifest,
            args.validation_summary,
            args.source_dir,
            args.output_dir,
            sample_size=args.sample_size,
            seed=args.seed,
            minimum_category_coverage=args.minimum_category_coverage,
        )
    except (FileNotFoundError, OSError, ValueError) as error:
        print(f"Document sampling failed: {error}", file=sys.stderr)
        return 1
    print(
        f"Selected {summary['actual_sample_size']} documents from "
        f"{summary['population']['eligible_population']} eligible documents with "
        f"{summary['categories_represented']}/{summary['eligible_categories']} categories covered.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
