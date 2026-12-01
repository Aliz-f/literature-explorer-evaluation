"""Validate the local scientific PDF corpus without network access."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import statistics
import sys
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from itertools import combinations
from pathlib import Path
from typing import Any, TextIO

import pymupdf

from literature_eval.document_inventory import sha256_file

DEFAULT_SOURCE_DIR = Path("data/source_papers")
DEFAULT_INVENTORY = Path("data/private/document_inventory.jsonl")
DEFAULT_CATALOG = Path("data/private/catalog_normalized.jsonl")
DEFAULT_MAPPING = Path("data/private/catalog_document_mapping.jsonl")
DEFAULT_OUTPUT_DIR = Path("data/private")

OUTPUT_NAMES = {
    "pages": "page_validation.jsonl",
    "documents": "document_validation.jsonl",
    "manifest": "validated_document_manifest.jsonl",
    "summary": "document_validation_summary.json",
    "issues": "document_validation_issues.jsonl",
}
LIGATURES = str.maketrans(
    {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl"}
)
DOI_PATTERN = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.IGNORECASE)
ARXIV_PATTERN = re.compile(
    r"(?:arxiv\s*:\s*|arxiv\.org/(?:abs|pdf)/)(\d{4}\.\d{4,5}(?:v\d+)?)",
    re.IGNORECASE,
)
PUBLICATION_YEAR_PATTERN = re.compile(
    r"(?:published|publication|copyright|©)\D{0,40}((?:19|20)\d{2})",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ValidationThresholds:
    """Configurable, conservative page and document quality thresholds."""

    text_bearing_non_whitespace: int = 50
    sparse_non_whitespace: int = 50
    minimum_document_words: int = 200
    minimum_text_bearing_ratio: float = 0.5
    ocr_text_bearing_ratio: float = 0.2
    maximum_replacement_ratio: float = 0.01
    abnormal_characters_per_page: int = 20_000

    def validate(self) -> None:
        if self.text_bearing_non_whitespace < 1:
            raise ValueError("text-bearing threshold must be at least 1")
        if not 1 <= self.sparse_non_whitespace <= self.text_bearing_non_whitespace:
            raise ValueError("sparse threshold must be between 1 and text-bearing threshold")
        if self.minimum_document_words < 1:
            raise ValueError("minimum document words must be at least 1")
        for name in (
            "minimum_text_bearing_ratio",
            "ocr_text_bearing_ratio",
            "maximum_replacement_ratio",
        ):
            value = getattr(self, name)
            if not 0 <= value <= 1:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.abnormal_characters_per_page < 1:
            raise ValueError("abnormal characters per page must be at least 1")


def normalize_comparison_text(value: object) -> str:
    """Normalize Unicode, ligatures, punctuation, whitespace, and case."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value).translate(LIGATURES)).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", text, flags=re.UNICODE).split())


def stable_document_id(sha256: str) -> str:
    """Return a stable content-derived identifier."""
    if not re.fullmatch(r"[0-9a-fA-F]{64}", sha256):
        raise ValueError(f"Invalid SHA-256 value: {sha256!r}")
    return f"sha256-{sha256.lower()}"


def _load_jsonl(path: Path, label: str) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"{label} does not exist: {path}")
    records: list[dict[str, Any]] = []
    try:
        with path.open(encoding="utf-8") as source:
            for line_number, line in enumerate(source, start=1):
                if line.strip():
                    value = json.loads(line)
                    if not isinstance(value, dict):
                        raise ValueError(f"line {line_number} is not a JSON object")
                    records.append(value)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        raise ValueError(f"Cannot read {label} {path}: {error}") from error
    return records


def _resolve(path: Path, label: str) -> Path:
    try:
        return path.resolve()
    except (OSError, RuntimeError) as error:
        raise ValueError(f"Cannot resolve {label} path {path}: {error}") from error


def validate_paths(
    source_dir: Path,
    inventory_path: Path,
    catalog_path: Path,
    mapping_path: Path,
    output_dir: Path,
) -> tuple[Path, Path, Path, Path, Path]:
    """Reject unsafe source/output aliases, symlinks, and temporary collisions."""
    source = _resolve(source_dir, "source directory")
    inputs = {
        "inventory input": _resolve(inventory_path, "inventory input"),
        "catalog input": _resolve(catalog_path, "catalog input"),
        "mapping input": _resolve(mapping_path, "mapping input"),
    }
    if output_dir.is_symlink():
        raise ValueError(f"Output directory must not be a symbolic link: {output_dir}")
    output = _resolve(output_dir, "output directory")
    if not source.is_dir():
        raise FileNotFoundError(f"Source directory does not exist: {source}")
    for label, path in inputs.items():
        if not path.is_file():
            raise FileNotFoundError(f"{label.capitalize()} does not exist: {path}")
    if output == source or output.is_relative_to(source):
        raise ValueError(f"Output directory must be outside the source directory: {output}")
    if output.exists() and not output.is_dir():
        raise ValueError(f"Output path is not a directory: {output}")

    candidates: dict[str, Path] = dict(inputs)
    for key, name in OUTPUT_NAMES.items():
        path = _resolve(output / name, f"{key} output")
        temporary = _resolve(output / f".{name}.tmp", f"{key} temporary output")
        candidates[f"{key} output"] = path
        candidates[f"{key} temporary output"] = temporary
        if (output / name).is_dir():
            raise ValueError(f"Output file path is a directory: {path}")
        if (output / f".{name}.tmp").is_symlink():
            raise ValueError(f"Temporary output must not be a symbolic link: {temporary}")
    text_dir = output / "extracted_text"
    staging_text_dir = output / ".extracted_text.tmp"
    for label, path in (
        ("extracted-text output", text_dir),
        ("extracted-text temporary output", staging_text_dir),
    ):
        resolved = _resolve(path, label)
        candidates[label] = resolved
        if path.is_symlink():
            raise ValueError(f"{label.capitalize()} must not be a symbolic link: {path}")
    for (first_label, first), (second_label, second) in combinations(candidates.items(), 2):
        if first == second:
            raise ValueError(
                f"Path collision: {first_label} and {second_label} both resolve to {first}"
            )
    return (
        source,
        inputs["inventory input"],
        inputs["catalog input"],
        inputs["mapping input"],
        output,
    )


def _open_atomic(path: Path) -> tuple[TextIO, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(temporary, flags, 0o600)
    return os.fdopen(descriptor, "w", encoding="utf-8", newline="\n"), temporary


def _write_jsonl(path: Path, records: Sequence[Mapping[str, Any]]) -> None:
    output, temporary = _open_atomic(path)
    with output:
        for record in records:
            output.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    temporary.replace(path)


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
    output, temporary = _open_atomic(path)
    with output:
        json.dump(value, output, ensure_ascii=False, indent=2, sort_keys=True)
        output.write("\n")
    temporary.replace(path)


def _filename_title(path: str) -> str:
    stem = Path(path).stem
    return re.sub(r"^\s*\d+\s*-\s*", "", stem)


def _is_title_prefix(shorter: str, longer: str) -> bool:
    short_words = normalize_comparison_text(shorter).split()
    long_words = normalize_comparison_text(longer).split()
    if not short_words or len(short_words) >= len(long_words):
        return False
    return (len(short_words) >= 2 or len(short_words[0]) >= 4) and long_words[
        : len(short_words)
    ] == short_words


def _file_state(source: Path, inventory: Mapping[str, Any], verify_hashes: bool) -> dict[str, Any]:
    relative = str(inventory.get("relative_path", ""))
    path = source / relative
    state: dict[str, Any] = {
        "exists": False,
        "size_matches_inventory": False,
        "hash_verified": False,
        "hash_matches_inventory": None,
        "actual_size_bytes": None,
        "actual_sha256": None,
        "errors": [],
    }
    try:
        if not path.is_file():
            state["errors"].append("source_file_missing")
            return state
        if path.is_symlink():
            state["errors"].append("source_file_symbolic_link_rejected")
            return state
        state["exists"] = True
        state["actual_size_bytes"] = path.stat().st_size
        state["size_matches_inventory"] = state["actual_size_bytes"] == inventory.get("size_bytes")
        if not state["size_matches_inventory"]:
            state["errors"].append("source_file_size_changed")
        if verify_hashes:
            state["actual_sha256"] = sha256_file(path)
            state["hash_verified"] = True
            state["hash_matches_inventory"] = state["actual_sha256"] == inventory.get("sha256")
            if not state["hash_matches_inventory"]:
                state["errors"].append("source_file_hash_changed")
    except OSError as error:
        state["errors"].append(f"source_file_check_error: {type(error).__name__}: {error}")
    return state


def _page_label(page: pymupdf.Page, index: int) -> str:
    try:
        return page.get_label() or str(index + 1)
    except Exception:
        return str(index + 1)


def extract_pdf(
    path: Path,
    document_id: str,
    text_output: Path,
    thresholds: ValidationThresholds,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    """Extract one PDF incrementally and preserve page boundaries in JSON Lines."""
    pages: list[dict[str, Any]] = []
    first_page_texts: list[str] = []
    text_output.parent.mkdir(parents=True, exist_ok=True)
    output, temporary = _open_atomic(text_output)
    open_error: str | None = None
    previous_warning_display = pymupdf.TOOLS.mupdf_display_warnings()
    previous_error_display = pymupdf.TOOLS.mupdf_display_errors()
    pymupdf.TOOLS.mupdf_display_warnings(False)
    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        with output, pymupdf.open(path) as document:
            if document.needs_pass:
                raise ValueError("PDF is encrypted and requires a password")
            for index in range(document.page_count):
                error: str | None = None
                text = ""
                block_count: int | None = None
                image_count: int | None = None
                label = str(index + 1)
                pymupdf.TOOLS.mupdf_warnings(reset=True)
                try:
                    page = document.load_page(index)
                    label = _page_label(page, index)
                    text = page.get_text("text", sort=True)
                    block_count = len(page.get_text("blocks", sort=True))
                    image_count = len(page.get_images(full=True))
                except Exception as extraction_error:
                    error = f"{type(extraction_error).__name__}: {extraction_error}"
                extraction_warnings = [
                    warning.strip()
                    for warning in pymupdf.TOOLS.mupdf_warnings(reset=True).splitlines()
                    if warning.strip()
                ]
                non_whitespace = sum(not character.isspace() for character in text)
                if error:
                    status = "error"
                elif non_whitespace == 0:
                    status = "empty"
                elif non_whitespace < thresholds.sparse_non_whitespace:
                    status = "sparse"
                elif non_whitespace >= thresholds.text_bearing_non_whitespace:
                    status = "text_bearing"
                else:
                    status = "limited"
                record = {
                    "document_id": document_id,
                    "pdf_page_index": index,
                    "pdf_page_number": label,
                    "extracted_character_count": len(text),
                    "non_whitespace_character_count": non_whitespace,
                    "word_count": len(re.findall(r"\b\w+\b", text, flags=re.UNICODE)),
                    "replacement_character_count": text.count("\ufffd"),
                    "text_block_count": block_count,
                    "image_count": image_count,
                    "image_present": bool(image_count) if image_count is not None else None,
                    "text_extraction_status": status,
                    "extraction_error": error,
                    "extraction_warnings": extraction_warnings,
                }
                pages.append(record)
                if len(first_page_texts) < 5:
                    first_page_texts.append(text)
                output.write(
                    json.dumps(
                        {
                            "document_id": document_id,
                            "pdf_page_index": index,
                            "pdf_page_number": label,
                            "text": text,
                        },
                        ensure_ascii=False,
                        sort_keys=True,
                    )
                    + "\n"
                )
        temporary.replace(text_output)
    except Exception as error:
        open_error = f"{type(error).__name__}: {error}"
        try:
            output.close()
        except Exception:
            pass
        temporary.unlink(missing_ok=True)
    finally:
        pymupdf.TOOLS.mupdf_display_warnings(previous_warning_display)
        pymupdf.TOOLS.mupdf_display_errors(previous_error_display)

    successful = [page for page in pages if page["text_extraction_status"] != "error"]
    text_bearing = [page for page in pages if page["text_extraction_status"] == "text_bearing"]
    empty = [page for page in pages if page["text_extraction_status"] == "empty"]
    sparse = [page for page in pages if page["text_extraction_status"] in {"sparse", "limited"}]
    errors = [page for page in pages if page["text_extraction_status"] == "error"]
    warning_pages = [page for page in pages if page["extraction_warnings"]]
    total_characters = sum(page["extracted_character_count"] for page in pages)
    replacements = sum(page["replacement_character_count"] for page in pages)
    ratio = len(text_bearing) / len(pages) if pages else 0.0
    image_pages = sum(bool(page["image_present"]) for page in pages)
    median_characters = (
        float(statistics.median(page["extracted_character_count"] for page in successful))
        if successful
        else 0.0
    )
    potential_problems: list[str] = []
    if open_error:
        potential_problems.append("pdf_open_or_structure_failure")
    if errors:
        potential_problems.append("page_extraction_failures")
    if warning_pages:
        potential_problems.append("pymupdf_processing_warnings")
    if pages and ratio < thresholds.ocr_text_bearing_ratio and image_pages:
        potential_problems.append("possible_image_only_or_scanned_pdf")
    if sum(page["word_count"] for page in pages) < thresholds.minimum_document_words:
        potential_problems.append("little_usable_scientific_text")
    if total_characters and replacements / total_characters > thresholds.maximum_replacement_ratio:
        potential_problems.append("high_replacement_character_ratio")
    if median_characters > thresholds.abnormal_characters_per_page:
        potential_problems.append("abnormally_high_text_volume")
    statistics_record = {
        "total_pages": len(pages),
        "successfully_processed_pages": len(successful),
        "pages_containing_extractable_text": len(text_bearing),
        "pages_without_extractable_text": len(empty),
        "pages_with_very_limited_text": len(sparse),
        "pages_with_extraction_errors": len(errors),
        "pages_with_processing_warnings": len(warning_pages),
        "processing_warnings": sorted(
            {warning for page in warning_pages for warning in page["extraction_warnings"]}
        ),
        "total_extracted_characters": total_characters,
        "total_extracted_words": sum(page["word_count"] for page in pages),
        "total_replacement_characters": replacements,
        "median_characters_per_page": median_characters,
        "text_bearing_page_ratio": round(ratio, 6),
        "pages_with_images": image_pages,
        "potential_text_quality_problems": potential_problems,
        "pdf_open_error": open_error,
    }
    return pages, statistics_record, first_page_texts


def _catalog_url(record: Mapping[str, Any]) -> str | None:
    normalized = record.get("normalized") or {}
    return normalized.get("url") if isinstance(normalized, dict) else None


def verify_identity(
    associations: Sequence[Mapping[str, Any]],
    catalog_by_reference: Mapping[str, Mapping[str, Any]],
    canonical_path: str,
    embedded_metadata: Mapping[str, Any],
    initial_page_texts: Sequence[str],
    initial_pages: int,
) -> dict[str, Any]:
    """Corroborate mappings with title-area, filename, metadata, and identifier evidence."""
    title_area = normalize_comparison_text(
        initial_page_texts[0][:4000] if initial_page_texts else ""
    )
    initial_text = normalize_comparison_text("\n".join(initial_page_texts[:initial_pages]))
    filename_title = _filename_title(canonical_path)
    embedded_title = embedded_metadata.get("title")
    evidence: list[dict[str, Any]] = []
    supported_titles: list[str] = []
    conflicts: list[str] = []
    for association in associations:
        reference = str(association.get("record_reference", ""))
        catalog = catalog_by_reference.get(reference, {})
        original = catalog.get("original") or {}
        title = association.get("original_catalog_title") or original.get("title")
        normalized_title = normalize_comparison_text(title)
        if not normalized_title:
            continue
        methods: list[str] = []
        if normalized_title in title_area:
            methods.append("catalog_title_in_first_page_title_area")
        normalized_embedded_title = normalize_comparison_text(embedded_title)
        if normalized_embedded_title == normalized_title:
            methods.append("catalog_title_matches_embedded_title")
        elif normalized_embedded_title:
            embedded_words = set(normalized_embedded_title.split())
            title_words = set(normalized_title.split())
            overlap = len(embedded_words & title_words) / max(
                1, min(len(embedded_words), len(title_words))
            )
            if overlap >= 0.6:
                methods.append("catalog_title_similar_to_embedded_title")
        normalized_filename = normalize_comparison_text(filename_title)
        if normalized_filename == normalized_title:
            methods.append("catalog_title_matches_filename")
        elif _is_title_prefix(filename_title, str(title)):
            methods.append("shortened_filename_matches_catalog_title_prefix")
        if (
            normalized_title in initial_text
            and "catalog_title_in_first_page_title_area" not in methods
        ):
            methods.append("catalog_title_occurs_on_initial_pages_outside_title_area")
        url = _catalog_url(catalog)
        arxiv = ARXIV_PATTERN.search(url or "")
        if arxiv and arxiv.group(1).lower() in " ".join(initial_page_texts[:initial_pages]).lower():
            methods.append("catalog_arxiv_identifier_in_initial_pages")
        if methods:
            supported_titles.append(str(title))
        evidence.append(
            {
                "record_reference": reference,
                "catalog_title": title,
                "methods": methods,
                "phase_1_2_matching_status": association.get("matching_status"),
                "phase_1_2_matching_method": association.get("matching_method"),
                "identifier_inconsistencies": association.get(
                    "identifier_or_title_inconsistencies", []
                ),
            }
        )
    exact_title_area = any(
        "catalog_title_in_first_page_title_area" in item["methods"] for item in evidence
    )
    explicit_identifier = any(
        "catalog_arxiv_identifier_in_initial_pages" in item["methods"] for item in evidence
    )
    supporting = any(
        set(item["methods"])
        & {
            "catalog_title_matches_embedded_title",
            "catalog_title_similar_to_embedded_title",
        }
        for item in evidence
    )
    embedded_normalized = normalize_comparison_text(embedded_title)
    catalog_normalized = {
        normalize_comparison_text(item["catalog_title"])
        for item in evidence
        if item["catalog_title"]
    }
    embedded_words = set(embedded_normalized.split())
    maximum_overlap = max(
        (
            len(embedded_words & set(title.split()))
            / max(1, min(len(embedded_words), len(set(title.split()))))
            for title in catalog_normalized
        ),
        default=0.0,
    )
    if (
        embedded_normalized
        and catalog_normalized
        and embedded_normalized not in catalog_normalized
        and not any(title in embedded_normalized for title in catalog_normalized)
        and maximum_overlap < 0.5
    ):
        conflicts.append("embedded_title_conflicts_with_associated_catalog_titles")
    if exact_title_area or explicit_identifier:
        status = "verified"
    elif supporting and not conflicts:
        status = "supported_but_not_fully_verified"
    elif conflicts and not (exact_title_area or explicit_identifier):
        status = "conflicting_evidence"
    else:
        status = "insufficient_evidence"
    return {
        "status": status,
        "criteria": (
            "verified requires a catalog title in the first-page title area or an explicit "
            "catalog identifier on initial pages; supported status requires matching or strongly "
            "overlapping embedded-title evidence; filename-only evidence, conflicts, and missing "
            "corroboration remain reviewable"
        ),
        "evidence": evidence,
        "conflicts": conflicts,
        "supported_titles": sorted(set(supported_titles), key=normalize_comparison_text),
    }


def enrich_metadata(
    identity: Mapping[str, Any],
    associations: Sequence[Mapping[str, Any]],
    catalog_by_reference: Mapping[str, Mapping[str, Any]],
    embedded_metadata: Mapping[str, Any],
    initial_page_texts: Sequence[str],
) -> dict[str, Any]:
    """Extract conservative bibliographic fields and explicit provenance."""
    values: dict[str, Any] = {
        "title": None,
        "authors": None,
        "publication_year": None,
        "preprint_year": None,
        "revision_year": None,
        "doi": None,
        "arxiv_identifier": None,
        "venue_or_publisher": None,
    }
    provenance: dict[str, Any] = {key: None for key in values}
    supported = identity.get("supported_titles") or []
    if supported and identity.get("status") in {"verified", "supported_but_not_fully_verified"}:
        values["title"] = supported[0]
        references = [
            item.get("record_reference")
            for item in identity.get("evidence", [])
            if item.get("catalog_title") == supported[0]
        ]
        provenance["title"] = {"source": "original_catalog", "record_references": references}
    authors = embedded_metadata.get("authors") or embedded_metadata.get("author")
    if authors:
        values["authors"] = str(authors).strip()
        provenance["authors"] = {"source": "embedded_pdf_metadata"}
    subject = embedded_metadata.get("subject")
    if subject:
        values["venue_or_publisher"] = str(subject).strip()
        provenance["venue_or_publisher"] = {"source": "embedded_pdf_metadata_subject"}

    initial_text = "\n".join(initial_page_texts)
    doi = DOI_PATTERN.search(initial_text)
    if doi:
        values["doi"] = doi.group(0).rstrip(".,;)")
        provenance["doi"] = {"source": "initial_pdf_pages"}
    arxiv = ARXIV_PATTERN.search(initial_text)
    arxiv_source = "initial_pdf_pages"
    if not arxiv:
        for association in associations:
            catalog = catalog_by_reference.get(str(association.get("record_reference", "")), {})
            candidate = ARXIV_PATTERN.search(_catalog_url(catalog) or "")
            if candidate:
                arxiv = candidate
                arxiv_source = "original_catalog_url"
                break
    if arxiv:
        identifier = arxiv.group(1)
        values["arxiv_identifier"] = identifier
        provenance["arxiv_identifier"] = {"source": arxiv_source}
        year_two_digits = int(identifier[:2])
        values["preprint_year"] = (
            2000 + year_two_digits if year_two_digits < 90 else 1900 + year_two_digits
        )
        provenance["preprint_year"] = {
            "source": arxiv_source,
            "interpretation": "year encoded in modern arXiv identifier; not treated as publication year",
        }
    publication_year = PUBLICATION_YEAR_PATTERN.search(
        initial_page_texts[0][:10_000] if initial_page_texts else ""
    )
    if publication_year:
        values["publication_year"] = int(publication_year.group(1))
        provenance["publication_year"] = {"source": "explicit_statement_on_initial_pdf_pages"}
    source_values = {
        "embedded_pdf_metadata": dict(sorted(embedded_metadata.items())),
        "catalog_records": [
            {
                "record_reference": association.get("record_reference"),
                "catalog_identifier": association.get("catalog_identifier"),
                "original_title": association.get("original_catalog_title"),
                "category": association.get("category"),
                "url": _catalog_url(
                    catalog_by_reference.get(str(association.get("record_reference", "")), {})
                ),
            }
            for association in associations
        ],
    }
    return {"values": values, "provenance": provenance, "source_values": source_values}


def classify_eligibility(
    file_available: bool,
    identity_status: str,
    text_statistics: Mapping[str, Any],
    warnings: Sequence[str],
    thresholds: ValidationThresholds,
) -> tuple[str, list[str]]:
    """Apply transparent automatic eligibility rules."""
    reasons: list[str] = []
    if not file_available:
        return "ineligible", ["source_file_unavailable_or_changed"]
    if text_statistics.get("pdf_open_error") or not text_statistics.get(
        "successfully_processed_pages"
    ):
        return "ineligible", ["pdf_not_readable_or_no_pages_processed"]
    if identity_status == "conflicting_evidence":
        reasons.append("conflicting_document_identity_evidence")
    elif identity_status == "insufficient_evidence":
        reasons.append("document_identity_not_corroborated")
    if text_statistics.get("pages_with_extraction_errors"):
        reasons.append("page_extraction_errors")
    if "possible_image_only_or_scanned_pdf" in text_statistics.get(
        "potential_text_quality_problems", []
    ):
        reasons.append("possible_ocr_requirement")
    if text_statistics.get("total_extracted_words", 0) < thresholds.minimum_document_words:
        reasons.append("insufficient_usable_text")
    if text_statistics.get("text_bearing_page_ratio", 0) < thresholds.minimum_text_bearing_ratio:
        reasons.append("low_text_bearing_page_ratio")
    if reasons:
        return "requires_review", sorted(set(reasons))
    if warnings or text_statistics.get("potential_text_quality_problems"):
        return "eligible_with_warnings", []
    return "eligible", []


def _issue(
    document_id: str,
    issue_type: str,
    evidence: object,
    severity: str = "warning",
    pages: Sequence[str] = (),
) -> dict[str, Any]:
    return {
        "document_id": document_id,
        "issue_type": issue_type,
        "relevant_page_numbers": list(pages),
        "evidence": evidence,
        "severity": severity,
        "recommended_follow_up": (
            "Review the source PDF and extracted page text manually; apply OCR or layout-aware "
            "processing later only if the document is retained."
        ),
    }


def build_summary(
    document_records: Sequence[Mapping[str, Any]],
    manifests: Sequence[Mapping[str, Any]],
    pages: Sequence[Mapping[str, Any]],
    issues: Sequence[Mapping[str, Any]],
    thresholds: ValidationThresholds,
    verify_hashes: bool,
) -> dict[str, Any]:
    """Aggregate counts with explicit original-file and distinct-content denominators."""
    identity_counts = Counter(record["identity_verification_status"] for record in manifests)
    eligibility_counts = Counter(record["eligibility_status"] for record in manifests)
    metadata_counts = Counter()
    years = Counter()
    before: defaultdict[str, set[str]] = defaultdict(set)
    after: defaultdict[str, set[str]] = defaultdict(set)
    assignment_before = 0
    assignment_after = 0
    for record in manifests:
        metadata = record["bibliographic_metadata"]["values"]
        for field, value in metadata.items():
            if value is not None:
                metadata_counts[field] += 1
        if metadata.get("publication_year"):
            years[str(metadata["publication_year"])] += 1
        for category in record["associated_categories"]:
            before[category].add(record["document_id"])
            assignment_before += 1
            if record["eligibility_status"] in {"eligible", "eligible_with_warnings"}:
                after[category].add(record["document_id"])
                assignment_after += 1
    inconsistent = [
        record
        for record in document_records
        if any(
            association.get("matching_status") == "matched_with_inconsistency"
            for association in record["catalog_associations"]
        )
    ]
    inconsistent_statuses = Counter(
        record["identity_verification_status"] for record in inconsistent
    )
    duplicate_groups = [record for record in manifests if len(record["all_original_pdf_paths"]) > 1]
    warning_reasons = Counter(
        warning for record in manifests for warning in record.get("warnings", [])
    )
    exclusion_reasons = Counter(
        reason for record in manifests for reason in record.get("exclusion_reasons", [])
    )
    return {
        "schema_version": 1,
        "counting_denominators": {
            "original_pdf_files": len(document_records),
            "distinct_sha256_content_groups": len(manifests),
            "category_method": (
                "Category assignment totals count each distinct-document/category association; "
                "per-category counts are unique distinct documents and multi-category documents "
                "appear in each associated category."
            ),
        },
        "configuration": {
            "thresholds": asdict(thresholds),
            "integrity_hash_verification_enabled": verify_hashes,
        },
        "original_pdf_files": len(document_records),
        "distinct_content_groups": len(manifests),
        "validated_documents": sum(record["file_available"] for record in manifests),
        "source_file_state_original_files": {
            "missing": sum(
                not record["file_validation"].get("exists") for record in document_records
            ),
            "size_changed": sum(
                record["file_validation"].get("exists")
                and not record["file_validation"].get("size_matches_inventory")
                for record in document_records
            ),
            "hash_verified": sum(
                record["file_validation"].get("hash_verified") for record in document_records
            ),
            "hash_mismatch": sum(
                record["file_validation"].get("hash_matches_inventory") is False
                for record in document_records
            ),
        },
        "total_processed_pages_excluding_duplicate_reextraction": len(pages),
        "successfully_extracted_pages": sum(
            page["text_extraction_status"] != "error" for page in pages
        ),
        "empty_pages": sum(page["text_extraction_status"] == "empty" for page in pages),
        "text_bearing_pages": sum(
            page["text_extraction_status"] == "text_bearing" for page in pages
        ),
        "sparse_or_limited_pages": sum(
            page["text_extraction_status"] in {"sparse", "limited"} for page in pages
        ),
        "page_extraction_errors": sum(page["text_extraction_status"] == "error" for page in pages),
        "pages_with_pymupdf_processing_warnings": sum(
            bool(page.get("extraction_warnings")) for page in pages
        ),
        "total_extracted_characters": sum(page["extracted_character_count"] for page in pages),
        "total_extracted_words": sum(page["word_count"] for page in pages),
        "total_replacement_characters": sum(page["replacement_character_count"] for page in pages),
        "pages_with_images": sum(bool(page["image_present"]) for page in pages),
        "documents_with_possible_ocr_requirements": sum(
            "possible_image_only_or_scanned_pdf"
            in record["text_quality_statistics"].get("potential_text_quality_problems", [])
            for record in manifests
        ),
        "identity_verification_status_counts_distinct_documents": dict(
            sorted(identity_counts.items())
        ),
        "identifier_inconsistency_verification": {
            "original_file_associations": len(inconsistent),
            "identity_status_counts": dict(sorted(inconsistent_statuses.items())),
        },
        "duplicate_consolidation": {
            "exact_content_groups": len(duplicate_groups),
            "redundant_original_files": sum(
                len(record["all_original_pdf_paths"]) - 1 for record in duplicate_groups
            ),
            "groups": [
                {
                    "document_id": record["document_id"],
                    "sha256": record["sha256"],
                    "original_pdf_paths": record["all_original_pdf_paths"],
                }
                for record in duplicate_groups
            ],
        },
        "bibliographic_metadata_availability_distinct_documents": dict(
            sorted(metadata_counts.items())
        ),
        "publication_year_distribution_reliable_only": dict(sorted(years.items())),
        "eligibility_status_counts_distinct_documents": dict(sorted(eligibility_counts.items())),
        "warning_reasons": dict(sorted(warning_reasons.items())),
        "exclusion_and_review_reasons": dict(sorted(exclusion_reasons.items())),
        "category_coverage": {
            "before_eligibility_filter": {key: len(value) for key, value in sorted(before.items())},
            "eligible_or_eligible_with_warnings": {
                key: len(value) for key, value in sorted(after.items())
            },
            "category_assignments_before": assignment_before,
            "category_assignments_after": assignment_after,
        },
        "review_issue_records": len(issues),
    }


def run_validation(
    source_dir: Path = DEFAULT_SOURCE_DIR,
    inventory_path: Path = DEFAULT_INVENTORY,
    catalog_path: Path = DEFAULT_CATALOG,
    mapping_path: Path = DEFAULT_MAPPING,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    thresholds: ValidationThresholds | None = None,
    initial_pages: int = 3,
    progress_every: int = 10,
    verify_hashes: bool = False,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Validate the inventory, extract distinct content once, and write all artifacts."""
    thresholds = thresholds or ValidationThresholds()
    thresholds.validate()
    if initial_pages < 1:
        raise ValueError("initial_pages must be at least 1")
    if progress_every < 0:
        raise ValueError("progress_every cannot be negative")
    source, inventory_path, catalog_path, mapping_path, output = validate_paths(
        source_dir, inventory_path, catalog_path, mapping_path, output_dir
    )
    inventory = sorted(
        _load_jsonl(inventory_path, "document inventory"), key=lambda row: row["relative_path"]
    )
    catalog = _load_jsonl(catalog_path, "normalized catalog")
    mappings = _load_jsonl(mapping_path, "catalog mapping")
    catalog_by_reference = {str(row["record_reference"]): row for row in catalog}
    mappings_by_path: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for mapping in mappings:
        path = mapping.get("associated_pdf_relative_path")
        if path:
            mappings_by_path[str(path)].append(mapping)
    inventory_by_hash: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    no_hash: list[dict[str, Any]] = []
    for record in inventory:
        digest = record.get("sha256")
        if digest and re.fullmatch(r"[0-9a-fA-F]{64}", str(digest)):
            inventory_by_hash[str(digest).lower()].append(record)
        else:
            no_hash.append(record)

    output.mkdir(parents=True, exist_ok=True)
    staging_text = output / ".extracted_text.tmp"
    if staging_text.exists():
        if staging_text.is_symlink() or not staging_text.is_dir():
            raise ValueError(f"Unsafe extracted-text temporary output: {staging_text}")
        shutil.rmtree(staging_text)
    staging_text.mkdir(mode=0o700)
    all_pages: list[dict[str, Any]] = []
    document_records: list[dict[str, Any]] = []
    manifests: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    groups = sorted(inventory_by_hash.items())
    for group_index, (digest, records) in enumerate(groups, start=1):
        records = sorted(records, key=lambda row: row["relative_path"])
        document_id = stable_document_id(digest)
        canonical = records[0]
        canonical_path = str(canonical["relative_path"])
        states = {row["relative_path"]: _file_state(source, row, verify_hashes) for row in records}
        extraction_source_path = next(
            (
                str(row["relative_path"])
                for row in records
                if states[row["relative_path"]]["exists"]
                and states[row["relative_path"]]["size_matches_inventory"]
                and (not verify_hashes or states[row["relative_path"]]["hash_matches_inventory"])
            ),
            None,
        )
        available = extraction_source_path is not None
        page_records: list[dict[str, Any]] = []
        initial_texts: list[str] = []
        text_location = f"extracted_text/{document_id}.jsonl"
        empty_statistics = {
            "total_pages": 0,
            "successfully_processed_pages": 0,
            "pages_containing_extractable_text": 0,
            "pages_without_extractable_text": 0,
            "pages_with_very_limited_text": 0,
            "pages_with_extraction_errors": 0,
            "pages_with_processing_warnings": 0,
            "processing_warnings": [],
            "total_extracted_characters": 0,
            "total_extracted_words": 0,
            "total_replacement_characters": 0,
            "median_characters_per_page": 0.0,
            "text_bearing_page_ratio": 0.0,
            "pages_with_images": 0,
            "potential_text_quality_problems": ["source_file_unavailable_or_changed"],
            "pdf_open_error": None,
        }
        text_statistics = empty_statistics
        if available:
            page_records, text_statistics, initial_texts = extract_pdf(
                source / extraction_source_path,
                document_id,
                staging_text / f"{document_id}.jsonl",
                thresholds,
            )
        all_pages.extend(page_records)
        associations = sorted(
            [
                association
                for row in records
                for association in mappings_by_path[row["relative_path"]]
            ],
            key=lambda row: (
                str(row.get("record_reference", "")),
                str(row.get("associated_pdf_relative_path", "")),
            ),
        )
        metadata = canonical.get("pdf_metadata") or {}
        identity = verify_identity(
            associations,
            catalog_by_reference,
            canonical_path,
            metadata,
            initial_texts,
            initial_pages,
        )
        bibliography = enrich_metadata(
            identity, associations, catalog_by_reference, metadata, initial_texts
        )
        warnings = sorted(
            set(
                [error for state in states.values() for error in state["errors"]]
                + text_statistics["potential_text_quality_problems"]
                + identity["conflicts"]
                + (
                    ["identity_supported_not_fully_verified"]
                    if identity["status"] == "supported_but_not_fully_verified"
                    else []
                )
                + (
                    ["phase_1_2_identifier_inconsistency"]
                    if any(
                        association.get("matching_status") == "matched_with_inconsistency"
                        for association in associations
                    )
                    else []
                )
            )
        )
        eligibility, exclusion_reasons = classify_eligibility(
            available, identity["status"], text_statistics, warnings, thresholds
        )
        categories = sorted(
            {
                str(association["category"])
                for association in associations
                if association.get("category")
            }
        )
        manifest = {
            "schema_version": 1,
            "document_id": document_id,
            "canonical_pdf_path": canonical_path,
            "extraction_source_pdf_path": extraction_source_path,
            "canonical_selection_rule": "lexicographically smallest original relative path in the SHA-256 group",
            "all_original_pdf_paths": [row["relative_path"] for row in records],
            "sha256": digest,
            "file_available": available,
            "catalog_record_references": sorted(
                {str(association["record_reference"]) for association in associations}
            ),
            "original_catalog_identifiers": sorted(
                {
                    str(association["catalog_identifier"])
                    for association in associations
                    if association.get("catalog_identifier")
                }
            ),
            "verified_or_supported_title": bibliography["values"]["title"],
            "associated_categories": categories,
            "bibliographic_metadata": bibliography,
            "identity_verification_status": identity["status"],
            "identity_verification": identity,
            "text_quality_statistics": text_statistics,
            "extracted_text_location": text_location
            if available and not text_statistics["pdf_open_error"]
            else None,
            "eligibility_status": eligibility,
            "warnings": warnings,
            "exclusion_reasons": exclusion_reasons,
        }
        manifests.append(manifest)
        for warning in warnings:
            page_numbers = [
                str(page["pdf_page_number"])
                for page in page_records
                if (
                    warning == "page_extraction_failures"
                    and page["text_extraction_status"] == "error"
                )
                or (
                    warning == "high_replacement_character_ratio"
                    and page["replacement_character_count"]
                )
                or (warning == "pymupdf_processing_warnings" and page.get("extraction_warnings"))
            ]
            issues.append(
                _issue(
                    document_id, warning, {"canonical_pdf_path": canonical_path}, pages=page_numbers
                )
            )
        if identity["status"] in {"conflicting_evidence", "insufficient_evidence"}:
            issues.append(
                _issue(document_id, "document_identity_requires_review", identity, "error")
            )
        for row in records:
            record_associations = sorted(
                mappings_by_path[row["relative_path"]],
                key=lambda item: str(item["record_reference"]),
            )
            document_records.append(
                {
                    "schema_version": 1,
                    "original_relative_path": row["relative_path"],
                    "sha256": digest,
                    "file_validation": states[row["relative_path"]],
                    "catalog_associations": record_associations,
                    "phase_1_2_matching_statuses": sorted(
                        {str(item.get("matching_status")) for item in record_associations}
                    ),
                    "identity_verification_status": identity["status"],
                    "identity_verification": identity,
                    "text_extraction_statistics": text_statistics,
                    "bibliographic_metadata": bibliography,
                    "validation_warnings": warnings,
                    "eligibility_status": eligibility,
                    "exclusion_reasons": exclusion_reasons,
                    "canonical_document_id": document_id,
                    "canonical_pdf_path": canonical_path,
                }
            )
        if progress and (
            group_index == len(groups) or progress_every and group_index % progress_every == 0
        ):
            progress(f"Validated {group_index}/{len(groups)} distinct content groups")

    for record in sorted(no_hash, key=lambda row: row.get("relative_path", "")):
        synthetic_id = f"inventory-no-hash-{hashlib.sha256(str(record.get('relative_path', '')).encode()).hexdigest()}"
        state = _file_state(source, record, verify_hashes)
        document_records.append(
            {
                "schema_version": 1,
                "original_relative_path": record.get("relative_path"),
                "sha256": None,
                "file_validation": state,
                "catalog_associations": mappings_by_path[str(record.get("relative_path", ""))],
                "phase_1_2_matching_statuses": [],
                "identity_verification_status": "insufficient_evidence",
                "identity_verification": {"status": "insufficient_evidence", "evidence": []},
                "text_extraction_statistics": {},
                "bibliographic_metadata": {"values": {}, "provenance": {}},
                "validation_warnings": ["inventory_sha256_missing"],
                "eligibility_status": "ineligible",
                "exclusion_reasons": ["inventory_sha256_missing"],
                "canonical_document_id": synthetic_id,
                "canonical_pdf_path": record.get("relative_path"),
            }
        )
        issues.append(_issue(synthetic_id, "inventory_sha256_missing", record, "error"))

    document_records.sort(key=lambda row: str(row["original_relative_path"]))
    manifests.sort(key=lambda row: row["document_id"])
    all_pages.sort(key=lambda row: (row["document_id"], row["pdf_page_index"]))
    issues.sort(key=lambda row: (row["document_id"], row["issue_type"]))
    summary = build_summary(
        document_records, manifests, all_pages, issues, thresholds, verify_hashes
    )
    _write_jsonl(output / OUTPUT_NAMES["pages"], all_pages)
    _write_jsonl(output / OUTPUT_NAMES["documents"], document_records)
    _write_jsonl(output / OUTPUT_NAMES["manifest"], manifests)
    _write_jsonl(output / OUTPUT_NAMES["issues"], issues)
    _write_json(output / OUTPUT_NAMES["summary"], summary)
    final_text = output / "extracted_text"
    if final_text.exists():
        if final_text.is_symlink() or not final_text.is_dir():
            raise ValueError(f"Unsafe existing extracted-text output: {final_text}")
        shutil.rmtree(final_text)
    staging_text.replace(final_text)
    return summary


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return parsed


def _ratio(value: str) -> float:
    parsed = float(value)
    if not 0 <= parsed <= 1:
        raise argparse.ArgumentTypeError("must be between 0 and 1")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--mapping", type=Path, default=DEFAULT_MAPPING)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--text-bearing-chars", type=_positive_int, default=50)
    parser.add_argument("--sparse-chars", type=_positive_int, default=50)
    parser.add_argument("--minimum-document-words", type=_positive_int, default=200)
    parser.add_argument("--minimum-text-bearing-ratio", type=_ratio, default=0.5)
    parser.add_argument("--ocr-text-bearing-ratio", type=_ratio, default=0.2)
    parser.add_argument("--maximum-replacement-ratio", type=_ratio, default=0.01)
    parser.add_argument("--initial-pages", type=_positive_int, default=3)
    parser.add_argument("--progress-every", type=int, default=10)
    parser.add_argument(
        "--verify-hashes",
        action="store_true",
        help="recalculate every source SHA-256 instead of trusting matching inventory sizes",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    thresholds = ValidationThresholds(
        text_bearing_non_whitespace=args.text_bearing_chars,
        sparse_non_whitespace=args.sparse_chars,
        minimum_document_words=args.minimum_document_words,
        minimum_text_bearing_ratio=args.minimum_text_bearing_ratio,
        ocr_text_bearing_ratio=args.ocr_text_bearing_ratio,
        maximum_replacement_ratio=args.maximum_replacement_ratio,
    )
    try:
        summary = run_validation(
            args.source_dir,
            args.inventory,
            args.catalog,
            args.mapping,
            args.output_dir,
            thresholds=thresholds,
            initial_pages=args.initial_pages,
            progress_every=args.progress_every,
            verify_hashes=args.verify_hashes,
            progress=lambda message: print(message, file=sys.stderr),
        )
    except (FileNotFoundError, OSError, ValueError) as error:
        print(f"Document validation failed: {error}", file=sys.stderr)
        return 1
    print(
        f"Validated {summary['validated_documents']}/{summary['distinct_content_groups']} "
        "distinct document contents.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
