"""Normalize a scientific-paper catalog and reconcile it with a document inventory."""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, datetime, time
from itertools import combinations
from pathlib import Path
from typing import Any, BinaryIO, TextIO
from urllib.parse import urlsplit, urlunsplit

import matplotlib
from openpyxl import load_workbook
from openpyxl.cell.cell import Cell

matplotlib.use("Agg")
from matplotlib import pyplot as plt  # noqa: E402

DEFAULT_CATALOG = Path("data/private/AI Engineering Literature.xlsx")
DEFAULT_INVENTORY = Path("data/private/document_inventory.jsonl")
DEFAULT_SOURCE_DIR = Path("data/source_papers")
DEFAULT_NORMALIZED_OUTPUT = Path("data/private/catalog_normalized.jsonl")
DEFAULT_CATALOG_SUMMARY_OUTPUT = Path("data/private/catalog_summary.json")
DEFAULT_CATEGORY_CSV_OUTPUT = Path("data/private/category_distribution.csv")
DEFAULT_CATEGORY_CHART_OUTPUT = Path("data/private/category_distribution.png")
DEFAULT_MAPPING_OUTPUT = Path("data/private/catalog_document_mapping.jsonl")
DEFAULT_RECONCILIATION_OUTPUT = Path("data/private/catalog_reconciliation_summary.json")

REQUIRED_COLUMNS = ("num", "title", "url", "category")
OUTPUT_KEYS = (
    "normalized_catalog",
    "catalog_summary",
    "category_csv",
    "category_chart",
    "document_mapping",
    "reconciliation_summary",
)
FILENAME_PATTERN = re.compile(r"^\s*(\d+)\s*-\s*(.*?)\.pdf$", re.IGNORECASE)


def _resolve_path(path: Path, label: str) -> Path:
    try:
        return path.resolve()
    except (OSError, RuntimeError) as error:
        raise ValueError(f"Cannot resolve {label} path {path}: {error}") from error


def _json_value(value: object) -> object:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    return str(value)


def _clean_text(value: object) -> str | None:
    if value is None:
        return None
    cleaned = unicodedata.normalize("NFKC", str(value)).strip()
    return cleaned or None


def normalize_title(value: object) -> str | None:
    """Normalize a title for exact, punctuation-insensitive comparison."""
    cleaned = _clean_text(value)
    if cleaned is None:
        return None
    words = re.sub(r"[^\w]+", " ", cleaned.casefold(), flags=re.UNICODE)
    return " ".join(words.split()) or None


def normalize_identifier(value: object) -> tuple[str | None, str]:
    """Return a positive integer identifier and its validation status."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, "missing"
    if isinstance(value, bool):
        return None, "invalid"
    if isinstance(value, int):
        return (str(value), "valid") if value > 0 else (None, "invalid")
    if isinstance(value, float):
        if value.is_integer() and value > 0:
            return str(int(value)), "valid"
        return None, "invalid"
    cleaned = _clean_text(value)
    if cleaned and re.fullmatch(r"\d+(?:\.0+)?", cleaned):
        identifier = int(float(cleaned))
        if identifier > 0:
            return str(identifier), "valid"
    return None, "invalid"


def normalize_url(value: object) -> tuple[str | None, str]:
    """Normalize and validate an HTTP(S) URL without making a network request."""
    cleaned = _clean_text(value)
    if cleaned is None:
        return None, "missing"
    if any(character.isspace() for character in cleaned):
        return cleaned, "invalid"
    try:
        parsed = urlsplit(cleaned)
        if parsed.scheme.casefold() not in {"http", "https"} or not parsed.hostname:
            return cleaned, "invalid"
        if parsed.username or parsed.password:
            return cleaned, "invalid"
        port = parsed.port
        hostname = parsed.hostname.casefold()
        if ":" in hostname and not hostname.startswith("["):
            hostname = f"[{hostname}]"
        default_port = (parsed.scheme.casefold() == "http" and port == 80) or (
            parsed.scheme.casefold() == "https" and port == 443
        )
        netloc = hostname if port is None or default_port else f"{hostname}:{port}"
        path = parsed.path.rstrip("/")
        return (
            urlunsplit((parsed.scheme.casefold(), netloc, path, parsed.query, parsed.fragment)),
            "valid",
        )
    except ValueError:
        return cleaned, "invalid"


def normalize_category(value: object) -> str | None:
    cleaned = _clean_text(value)
    return " ".join(cleaned.split()) if cleaned else None


def _header_name(value: object) -> str | None:
    cleaned = _clean_text(value)
    return cleaned.casefold() if cleaned else None


def _find_header(cells: Sequence[Cell]) -> dict[str, int] | None:
    by_name: dict[str, int] = {}
    for cell in cells:
        name = _header_name(cell.value)
        if name in REQUIRED_COLUMNS and name not in by_name:
            by_name[name] = cell.column
    return by_name if all(name in by_name for name in REQUIRED_COLUMNS) else None


def _cell_hyperlink(cell: Cell) -> str | None:
    hyperlink = cell.hyperlink
    if hyperlink is None:
        return None
    return _clean_text(hyperlink.target or hyperlink.location)


def _effective_value(original_cell: Cell, cached_cell: Cell) -> object:
    return cached_cell.value if original_cell.data_type == "f" else original_cell.value


def load_catalog(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load all catalog sheets that contain the required header columns."""
    path = _resolve_path(path, "catalog workbook")
    if not path.is_file():
        raise FileNotFoundError(f"Catalog workbook does not exist: {path}")
    try:
        workbook = load_workbook(path, data_only=False, read_only=False, keep_links=True)
        try:
            cached_workbook = load_workbook(path, data_only=True, read_only=False, keep_links=True)
        except Exception:
            workbook.close()
            raise
    except Exception as error:
        raise ValueError(f"Cannot read catalog workbook {path}: {error}") from error

    records: list[dict[str, Any]] = []
    worksheets: list[dict[str, Any]] = []
    try:
        for sheet_index, worksheet in enumerate(workbook.worksheets, start=1):
            cached_worksheet = cached_workbook.worksheets[sheet_index - 1]
            header_row: int | None = None
            columns: dict[str, int] | None = None
            for row in worksheet.iter_rows():
                candidate = _find_header(row)
                if candidate is not None:
                    header_row = row[0].row
                    columns = candidate
                    break

            sheet_info = {
                "sheet_index": sheet_index,
                "worksheet": worksheet.title,
                "max_row": worksheet.max_row,
                "max_column": worksheet.max_column,
                "header_row": header_row,
                "populated_entries": 0,
                "hyperlink_urls": 0,
                "analyzed": columns is not None,
            }
            worksheets.append(sheet_info)
            if columns is None or header_row is None:
                continue

            for excel_row in range(header_row + 1, worksheet.max_row + 1):
                cells = {
                    name: worksheet.cell(row=excel_row, column=column)
                    for name, column in columns.items()
                }
                cached_cells = {
                    name: cached_worksheet.cell(row=excel_row, column=column)
                    for name, column in columns.items()
                }
                effective_values = {
                    name: _effective_value(cell, cached_cells[name]) for name, cell in cells.items()
                }
                if not any(_clean_text(value) for value in effective_values.values()):
                    continue

                identifier, identifier_status = normalize_identifier(effective_values["num"])
                title = normalize_title(effective_values["title"])
                hyperlink = _cell_hyperlink(cells["url"])
                effective_url = hyperlink or effective_values["url"]
                normalized_url, url_status = normalize_url(effective_url)
                category = normalize_category(effective_values["category"])
                validation_errors: list[str] = []
                if identifier_status != "valid":
                    validation_errors.append(f"identifier_{identifier_status}")
                if title is None:
                    validation_errors.append("title_missing")
                if url_status != "valid":
                    validation_errors.append(f"url_{url_status}")
                if category is None:
                    validation_errors.append("category_missing")

                record = {
                    "record_index": len(records) + 1,
                    "record_reference": f"{worksheet.title}!{excel_row}",
                    "provenance": {
                        "worksheet": worksheet.title,
                        "worksheet_index": sheet_index,
                        "header_row": header_row,
                        "excel_row": excel_row,
                    },
                    "original": {
                        "identifier": _json_value(cells["num"].value),
                        "identifier_display_value": _json_value(effective_values["num"]),
                        "title": _json_value(cells["title"].value),
                        "title_display_value": _json_value(effective_values["title"]),
                        "url_cell_value": _json_value(cells["url"].value),
                        "url_display_value": _json_value(effective_values["url"]),
                        "url_hyperlink": hyperlink,
                        "category": _json_value(cells["category"].value),
                        "category_display_value": _json_value(effective_values["category"]),
                    },
                    "normalized": {
                        "identifier": identifier,
                        "title": title,
                        "url": normalized_url,
                        "category": category,
                        # No delimiters are assumed: one cell is one preserved label.
                        "categories": [category] if category else [],
                    },
                    "validation": {
                        "identifier_status": identifier_status,
                        "url_status": url_status,
                        "errors": validation_errors,
                    },
                }
                records.append(record)
                sheet_info["populated_entries"] += 1
                if hyperlink:
                    sheet_info["hyperlink_urls"] += 1
    finally:
        workbook.close()
        cached_workbook.close()

    if not any(sheet["analyzed"] for sheet in worksheets):
        columns = ", ".join(REQUIRED_COLUMNS)
        raise ValueError(f"Required catalog columns were not found: {columns}")

    return records, {"workbook": path.name, "worksheets": worksheets}


def _record_group(
    records: Sequence[dict[str, Any]], field: str, *, valid_only: bool = False
) -> list[dict[str, Any]]:
    grouped: defaultdict[str, list[str]] = defaultdict(list)
    for record in records:
        value = record["normalized"][field]
        if value is None or (valid_only and record["validation"][f"{field}_status"] != "valid"):
            continue
        grouped[value].append(record["record_reference"])
    return [
        {field: value, "records": references}
        for value, references in sorted(grouped.items())
        if len(references) > 1
    ]


def analyze_categories(
    records: Sequence[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Count each non-empty category cell as one category assignment."""
    counts = Counter(record["normalized"]["category"] for record in records)
    uncategorized = counts.pop(None, 0)
    assignments = sum(counts.values())
    distribution = [
        {
            "category": category,
            "count": count,
            "percentage": round((count / assignments * 100) if assignments else 0.0, 6),
        }
        for category, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]
    if counts:
        largest_count = max(counts.values())
        smallest_count = min(counts.values())
        largest = sorted(category for category, count in counts.items() if count == largest_count)
        smallest = sorted(category for category, count in counts.items() if count == smallest_count)
        ratio = round(largest_count / smallest_count, 6)
    else:
        largest_count = smallest_count = 0
        largest = smallest = []
        ratio = None
    return distribution, {
        "counting_method": (
            "Each populated Category cell is preserved and counted as one label; no category "
            "delimiter is assumed or split."
        ),
        "distinct_categories": len(counts),
        "category_assignments": assignments,
        "uncategorized_entries": uncategorized,
        "largest_categories": largest,
        "largest_category_count": largest_count,
        "smallest_categories": smallest,
        "smallest_category_count": smallest_count,
        "category_imbalance": {
            "largest_to_smallest_count_ratio": ratio,
            "count_range": largest_count - smallest_count,
        },
    }


def analyze_catalog(
    records: Sequence[dict[str, Any]], workbook_info: Mapping[str, Any]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Produce catalog quality and category statistics."""
    distribution, category_summary = analyze_categories(records)
    missing_identifiers = [
        record["record_reference"]
        for record in records
        if record["validation"]["identifier_status"] == "missing"
    ]
    invalid_identifiers = [
        record["record_reference"]
        for record in records
        if record["validation"]["identifier_status"] == "invalid"
    ]
    invalid_urls = [
        record["record_reference"]
        for record in records
        if record["validation"]["url_status"] == "invalid"
    ]
    missing_urls = [
        record["record_reference"]
        for record in records
        if record["validation"]["url_status"] == "missing"
    ]

    exact_groups: defaultdict[tuple[object, ...], list[str]] = defaultdict(list)
    for record in records:
        normalized = record["normalized"]
        signature = (
            normalized["identifier"],
            normalized["title"],
            normalized["url"],
            normalized["category"],
        )
        exact_groups[signature].append(record["record_reference"])
    complete_duplicates = [
        {
            "normalized_values": {
                "identifier": signature[0],
                "title": signature[1],
                "url": signature[2],
                "category": signature[3],
            },
            "records": references,
        }
        for signature, references in sorted(exact_groups.items(), key=lambda item: str(item[0]))
        if len(references) > 1
    ]

    category_variants: defaultdict[str, set[str]] = defaultdict(set)
    category_formatting_issues: list[str] = []
    for record in records:
        original = record["original"]["category"]
        normalized = record["normalized"]["category"]
        if normalized is None:
            continue
        category_variants[normalized.casefold()].add(normalized)
        if not isinstance(original, str) or original != normalized:
            category_formatting_issues.append(record["record_reference"])
    inconsistent_categories = [
        {"comparison_key": key, "labels": sorted(labels)}
        for key, labels in sorted(category_variants.items())
        if len(labels) > 1
    ]

    valid_identifiers = {
        record["normalized"]["identifier"]
        for record in records
        if record["validation"]["identifier_status"] == "valid"
    }
    summary = {
        "schema_version": 1,
        "workbook_structure": dict(workbook_info),
        "total_populated_entries": len(records),
        "unique_catalog_identifiers": len(valid_identifiers),
        "missing_identifiers": {
            "count": len(missing_identifiers),
            "records": missing_identifiers,
        },
        "invalid_identifiers": {
            "count": len(invalid_identifiers),
            "records": invalid_identifiers,
        },
        "duplicate_identifiers": _record_group(records, "identifier"),
        "missing_titles": {
            "count": sum(record["normalized"]["title"] is None for record in records),
            "records": [
                record["record_reference"]
                for record in records
                if record["normalized"]["title"] is None
            ],
        },
        "missing_urls": {"count": len(missing_urls), "records": missing_urls},
        "missing_categories": {
            "count": sum(record["normalized"]["category"] is None for record in records),
            "records": [
                record["record_reference"]
                for record in records
                if record["normalized"]["category"] is None
            ],
        },
        "duplicate_normalized_titles": _record_group(records, "title"),
        "duplicate_normalized_urls": _record_group(records, "url", valid_only=True),
        "invalid_urls": {"count": len(invalid_urls), "records": invalid_urls},
        "category_label_quality": {
            "inconsistent_labels": inconsistent_categories,
            "formatting_or_non_text_records": sorted(category_formatting_issues),
            "expected_vocabulary_limitation": (
                "No external controlled category vocabulary was supplied; only missing, "
                "formatting, and internally inconsistent labels are reported."
            ),
        },
        "completely_duplicated_entries": complete_duplicates,
        "duplicate_interpretation": {
            "confirmed_duplicates": (
                "Only completely duplicated normalized identifier, title, URL, and category "
                "records are confirmed catalog duplicates."
            ),
            "potential_duplicates": (
                "Repeated normalized titles or URLs are potential duplicates only; versions and "
                "category reuse are not treated as proof of identity."
            ),
        },
        "category_analysis": category_summary,
        "category_distribution": distribution,
        "publication_year_limitation": (
            "The catalog has no publication-year column. Years are not inferred from identifiers, "
            "URLs, filenames, or PDF creation metadata."
        ),
    }
    return summary, distribution


def load_inventory(path: Path) -> list[dict[str, Any]]:
    path = _resolve_path(path, "document inventory")
    if not path.is_file():
        raise FileNotFoundError(f"Document inventory does not exist: {path}")
    records: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid inventory JSON on line {line_number}: {error}"
                ) from error
            missing = {"relative_path", "filename", "sha256"} - record.keys()
            if missing:
                raise ValueError(
                    f"Inventory line {line_number} is missing fields: {', '.join(sorted(missing))}"
                )
            records.append(record)
    records.sort(key=lambda record: record["relative_path"])
    return records


def _inventory_evidence(
    inventory: Sequence[dict[str, Any]],
) -> tuple[dict[str, list[dict[str, Any]]], ...]:
    by_identifier: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    by_filename_title: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    by_embedded_title: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for document in inventory:
        match = FILENAME_PATTERN.match(document["filename"])
        if match:
            by_identifier[str(int(match.group(1)))].append(document)
            title = normalize_title(match.group(2))
            if title:
                by_filename_title[title].append(document)
        embedded_title = normalize_title((document.get("pdf_metadata") or {}).get("title"))
        if embedded_title:
            by_embedded_title[embedded_title].append(document)
    return by_identifier, by_filename_title, by_embedded_title


def _is_shortened_filename_title(filename_title: str, catalog_title: str) -> bool:
    filename_tokens = filename_title.split()
    catalog_tokens = catalog_title.split()
    if catalog_title.startswith(f"{filename_title} ") and (
        len(filename_tokens) >= 2 or len(filename_title) >= 4
    ):
        return True
    return (
        len(filename_title) >= 80
        and len(filename_tokens) >= 2
        and len(catalog_tokens) >= len(filename_tokens)
        and filename_tokens[:-1] == catalog_tokens[: len(filename_tokens) - 1]
        and len(filename_tokens[-1]) >= 3
        and catalog_tokens[len(filename_tokens) - 1].startswith(filename_tokens[-1])
    )


def match_catalog_to_inventory(
    catalog: Sequence[dict[str, Any]], inventory: Sequence[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Match with exact normalized identifiers/titles; no fuzzy similarity is used."""
    by_identifier, by_filename_title, by_embedded_title = _inventory_evidence(inventory)
    mappings: list[dict[str, Any]] = []

    for record in catalog:
        identifier = record["normalized"]["identifier"]
        title = record["normalized"]["title"]
        identifier_documents = by_identifier.get(identifier, []) if identifier else []
        exact_filename_documents = by_filename_title.get(title, []) if title else []
        prefix_filename_documents: list[dict[str, Any]] = []
        if title:
            for document in inventory:
                match = FILENAME_PATTERN.match(document["filename"])
                filename_title = normalize_title(match.group(2)) if match else None
                if not filename_title or filename_title == title:
                    continue
                if _is_shortened_filename_title(filename_title, title):
                    prefix_filename_documents.append(document)
        filename_documents = exact_filename_documents + [
            document
            for document in prefix_filename_documents
            if document not in exact_filename_documents
        ]
        embedded_documents = by_embedded_title.get(title, []) if title else []

        evidence: defaultdict[str, set[str]] = defaultdict(set)
        documents_by_path: dict[str, dict[str, Any]] = {}
        for method, documents in (
            ("identifier", identifier_documents),
            ("filename_title", exact_filename_documents),
            ("filename_title_prefix", prefix_filename_documents),
            ("embedded_title", embedded_documents),
        ):
            for document in documents:
                path = document["relative_path"]
                documents_by_path[path] = document
                evidence[path].add(method)

        identifier_paths = {document["relative_path"] for document in identifier_documents}
        filename_paths = {document["relative_path"] for document in filename_documents}
        embedded_paths = {document["relative_path"] for document in embedded_documents}
        title_paths = filename_paths | embedded_paths
        agreement_paths = identifier_paths & title_paths

        primary_path: str | None = None
        status: str
        method: str | None
        inconsistencies: list[str] = []
        if len(agreement_paths) == 1:
            primary_path = next(iter(agreement_paths))
            status = "confirmed"
            supporting = evidence[primary_path]
            method = (
                "identifier_and_filename_title"
                if "filename_title" in supporting
                else (
                    "identifier_and_filename_title_prefix"
                    if "filename_title_prefix" in supporting
                    else "identifier_and_embedded_title"
                )
            )
        elif len(agreement_paths) > 1:
            status = "ambiguous"
            method = "multiple_identifier_title_agreements"
        elif len(filename_paths) == 1:
            primary_path = next(iter(filename_paths))
            is_exact_title = "filename_title" in evidence[primary_path]
            title_method = "filename_title" if is_exact_title else "filename_title_prefix"
            if identifier_paths and primary_path not in identifier_paths:
                status = "matched_with_inconsistency"
                method = f"{title_method}_over_conflicting_identifier"
                inconsistencies.append("catalog_identifier_points_to_different_pdf")
            elif identifier is None:
                status = "potential_match"
                method = f"{title_method}_only"
                inconsistencies.append("catalog_identifier_missing_or_invalid")
            else:
                status = "potential_match"
                method = f"{title_method}_only"
                inconsistencies.append("catalog_identifier_has_no_pdf_prefix_match")
        elif len(filename_paths) > 1:
            status = "ambiguous"
            method = "multiple_filename_title_matches"
        elif len(embedded_paths) == 1:
            primary_path = next(iter(embedded_paths))
            if identifier_paths and primary_path not in identifier_paths:
                status = "matched_with_inconsistency"
                method = "embedded_title_over_conflicting_identifier"
                inconsistencies.append("catalog_identifier_points_to_different_pdf")
            else:
                status = "potential_match"
                method = "embedded_title_only"
                inconsistencies.append("catalog_identifier_and_filename_title_do_not_match")
        elif len(embedded_paths) > 1:
            status = "ambiguous"
            method = "multiple_embedded_title_matches"
        elif len(identifier_paths) == 1:
            primary_path = next(iter(identifier_paths))
            status = "potential_match"
            method = "identifier_only"
            inconsistencies.append("catalog_title_does_not_match_pdf_filename_or_embedded_title")
        else:
            status = "unmatched"
            method = None

        candidate_paths = sorted(documents_by_path)
        if primary_path:
            primary_document = documents_by_path[primary_path]
            prefix_match = FILENAME_PATTERN.match(primary_document["filename"])
            pdf_identifier = str(int(prefix_match.group(1))) if prefix_match else None
            if identifier and pdf_identifier and identifier != pdf_identifier:
                inconsistency = f"catalog_identifier_{identifier}_vs_pdf_prefix_{pdf_identifier}"
                if inconsistency not in inconsistencies:
                    inconsistencies.append(inconsistency)
        else:
            primary_document = None

        alternatives = [
            {"relative_path": path, "evidence": sorted(evidence[path])}
            for path in candidate_paths
            if path != primary_path
        ]
        mappings.append(
            {
                "record_index": record["record_index"],
                "record_reference": record["record_reference"],
                "catalog_identifier": identifier,
                "original_catalog_title": record["original"]["title"],
                "category": record["normalized"]["category"],
                "associated_pdf_relative_path": primary_path,
                "sha256": primary_document.get("sha256") if primary_document else None,
                "matching_method": method,
                "matching_status": status,
                "potential_alternative_matches": alternatives,
                "identifier_or_title_inconsistencies": sorted(inconsistencies),
                "candidate_count": len(candidate_paths),
            }
        )
    return mappings


def reconcile(
    catalog: Sequence[dict[str, Any]],
    inventory: Sequence[dict[str, Any]],
    mappings: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Aggregate catalog-to-document matching and exact-content relationships."""
    inventory_by_path = {record["relative_path"]: record for record in inventory}
    mapped_paths = {
        mapping["associated_pdf_relative_path"]
        for mapping in mappings
        if mapping["associated_pdf_relative_path"]
    }
    catalogs_by_pdf: defaultdict[str, list[str]] = defaultdict(list)
    for mapping in mappings:
        if mapping["associated_pdf_relative_path"]:
            catalogs_by_pdf[mapping["associated_pdf_relative_path"]].append(
                mapping["record_reference"]
            )

    hashes: defaultdict[str, list[str]] = defaultdict(list)
    for document in inventory:
        if document.get("sha256"):
            hashes[document["sha256"]].append(document["relative_path"])
    duplicate_groups = []
    for digest, paths in sorted(hashes.items()):
        if len(paths) < 2:
            continue
        duplicate_groups.append(
            {
                "sha256": digest,
                "pdf_files": sorted(paths),
                "associated_catalog_entries": sorted(
                    {reference for path in paths for reference in catalogs_by_pdf.get(path, [])}
                ),
            }
        )

    status_counts = Counter(mapping["matching_status"] for mapping in mappings)
    multiple_candidates = [
        {
            "record_reference": mapping["record_reference"],
            "candidate_count": mapping["candidate_count"],
            "pdf_candidates": sorted(
                filter(
                    None,
                    [mapping["associated_pdf_relative_path"]]
                    + [
                        alternative["relative_path"]
                        for alternative in mapping["potential_alternative_matches"]
                    ],
                )
            ),
        }
        for mapping in mappings
        if mapping["candidate_count"] > 1
    ]
    multiple_catalog_entries = [
        {"pdf_file": path, "catalog_entries": sorted(references)}
        for path, references in sorted(catalogs_by_pdf.items())
        if len(references) > 1
    ]
    represented_hashes = {
        inventory_by_path[path].get("sha256")
        for path in mapped_paths
        if inventory_by_path[path].get("sha256")
    }
    return {
        "schema_version": 1,
        "matching_methodology": {
            "rules": [
                "Normalize positive integer catalog identifiers and numeric PDF filename prefixes.",
                "Compare punctuation-insensitive normalized catalog and PDF filename titles.",
                "Treat a PDF filename title as deliberately shortened when it is a leading "
                "normalized title prefix of at least two words, or a one-token prefix of at least "
                "four characters. For normalized filenames at least 80 characters long, the final "
                "token may itself be a prefix of at least three characters. Prefix-only evidence "
                "remains explicit in the matching method.",
                "Use exact normalized embedded PDF titles only as supporting evidence.",
                "Prefer a unique identifier/title agreement; preserve all other candidates.",
                "When a unique filename title conflicts with an identifier, retain the title match "
                "with matched_with_inconsistency status rather than silently forcing the ID match.",
            ],
            "fuzzy_matching": "Not used; all comparisons are deterministic exact normalized matches.",
        },
        "catalog_entries": len(catalog),
        "pdf_files": len(inventory),
        "distinct_pdf_contents": len(hashes),
        "catalog_entries_with_confirmed_pdf_matches": status_counts["confirmed"],
        "catalog_entries_with_matches_and_inconsistencies": status_counts[
            "matched_with_inconsistency"
        ],
        "catalog_entries_with_potential_matches": status_counts["potential_match"],
        "catalog_entries_with_ambiguous_matches": status_counts["ambiguous"],
        "catalog_entries_without_pdf_matches": status_counts["unmatched"],
        "pdf_files_without_corresponding_catalog_entries": sorted(
            set(inventory_by_path) - mapped_paths
        ),
        "catalog_entries_with_multiple_pdf_candidates": multiple_candidates,
        "pdf_files_associated_with_multiple_catalog_entries": multiple_catalog_entries,
        "identifier_or_title_inconsistencies": [
            {
                "record_reference": mapping["record_reference"],
                "issues": mapping["identifier_or_title_inconsistencies"],
            }
            for mapping in mappings
            if mapping["identifier_or_title_inconsistencies"]
        ],
        "ambiguous_matches": [
            mapping["record_reference"]
            for mapping in mappings
            if mapping["matching_status"] == "ambiguous"
        ],
        "unmatched_catalog_entries": [
            mapping["record_reference"]
            for mapping in mappings
            if mapping["matching_status"] == "unmatched"
        ],
        "exact_duplicate_pdf_groups": duplicate_groups,
        "distinct_pdf_contents_represented_by_catalog": len(represented_hashes),
    }


def validate_analysis_paths(
    catalog_path: Path,
    inventory_path: Path,
    output_paths: Mapping[str, Path],
    source_dir: Path,
) -> tuple[Path, Path, Path, dict[str, Path]]:
    """Resolve inputs/outputs and reject aliases, collisions, and temporary symlinks."""
    catalog_path = _resolve_path(catalog_path, "catalog input")
    inventory_path = _resolve_path(inventory_path, "inventory input")
    source_dir = _resolve_path(source_dir, "source PDF directory")
    if not catalog_path.is_file():
        raise FileNotFoundError(f"Catalog workbook does not exist: {catalog_path}")
    if not inventory_path.is_file():
        raise FileNotFoundError(f"Document inventory does not exist: {inventory_path}")
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Source PDF directory does not exist: {source_dir}")
    if set(output_paths) != set(OUTPUT_KEYS):
        raise ValueError("Output path configuration is incomplete")

    resolved_outputs = {
        name: _resolve_path(path, f"{name} output") for name, path in output_paths.items()
    }
    protected = {"catalog input": catalog_path, "inventory input": inventory_path}
    candidates: dict[str, Path] = dict(protected)
    output_candidates: dict[str, Path] = {}
    for name, path in resolved_outputs.items():
        output_label = f"{name} output"
        candidates[output_label] = path
        output_candidates[output_label] = path
        temporary = path.with_name(f".{path.name}.tmp")
        temporary_label = f"{name} temporary output"
        resolved_temporary = _resolve_path(temporary, temporary_label)
        candidates[temporary_label] = resolved_temporary
        output_candidates[temporary_label] = resolved_temporary
        if temporary.is_symlink():
            raise ValueError(
                f"The {name} temporary output must not be a symbolic link: {temporary}"
            )
        if path.is_dir():
            raise ValueError(f"The {name} output path is a directory: {path}")

    for label, path in output_candidates.items():
        if path == source_dir or path.is_relative_to(source_dir):
            raise ValueError(f"The {label} path must be outside the source PDF directory: {path}")

    for (first_label, first_path), (second_label, second_path) in combinations(
        candidates.items(), 2
    ):
        if first_path == second_path:
            raise ValueError(
                f"Path collision: {first_label} and {second_label} both resolve to {first_path}"
            )
    return catalog_path, inventory_path, source_dir, resolved_outputs


def _open_atomic_text(path: Path) -> tuple[TextIO, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(temporary, flags, 0o600)
    return os.fdopen(descriptor, "w", encoding="utf-8", newline="\n"), temporary


def _open_atomic_binary(path: Path) -> tuple[BinaryIO, Path]:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(temporary, flags, 0o600)
    return os.fdopen(descriptor, "wb"), temporary


def _write_json(path: Path, value: object) -> None:
    output, temporary = _open_atomic_text(path)
    with output:
        json.dump(value, output, ensure_ascii=False, indent=2, sort_keys=True)
        output.write("\n")
    temporary.replace(path)


def _write_jsonl(path: Path, records: Sequence[dict[str, Any]]) -> None:
    output, temporary = _open_atomic_text(path)
    with output:
        for record in records:
            output.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    temporary.replace(path)


def _write_category_csv(path: Path, distribution: Sequence[dict[str, Any]]) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=("category", "count", "percentage"))
    writer.writeheader()
    writer.writerows(distribution)
    output, temporary = _open_atomic_text(path)
    with output:
        output.write(buffer.getvalue())
    temporary.replace(path)


def _write_category_chart(path: Path, distribution: Sequence[dict[str, Any]]) -> None:
    ordered = list(reversed(distribution))
    height = max(4.0, 0.34 * len(ordered) + 1.5)
    figure, axis = plt.subplots(figsize=(11, height))
    categories = [row["category"] for row in ordered]
    counts = [row["count"] for row in ordered]
    axis.barh(categories, counts, color="#31688e")
    axis.set_xlabel("Catalog entries")
    axis.set_ylabel("Category")
    axis.set_title("Catalog category distribution")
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
                metadata={"Software": "literature_eval.catalog_analysis"},
            )
    finally:
        plt.close(figure)
    temporary.replace(path)


def run_analysis(
    catalog_path: Path,
    inventory_path: Path,
    output_paths: Mapping[str, Path],
    *,
    source_dir: Path = DEFAULT_SOURCE_DIR,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run catalog normalization, quality analysis, and inventory reconciliation."""
    catalog_path, inventory_path, _, outputs = validate_analysis_paths(
        catalog_path, inventory_path, output_paths, source_dir
    )
    catalog, workbook_info = load_catalog(catalog_path)
    inventory = load_inventory(inventory_path)
    catalog_summary, distribution = analyze_catalog(catalog, workbook_info)
    mappings = match_catalog_to_inventory(catalog, inventory)
    reconciliation_summary = reconcile(catalog, inventory, mappings)

    _write_jsonl(outputs["normalized_catalog"], catalog)
    _write_json(outputs["catalog_summary"], catalog_summary)
    _write_category_csv(outputs["category_csv"], distribution)
    _write_category_chart(outputs["category_chart"], distribution)
    _write_jsonl(outputs["document_mapping"], mappings)
    _write_json(outputs["reconciliation_summary"], reconciliation_summary)
    return catalog_summary, reconciliation_summary


def default_output_paths() -> dict[str, Path]:
    return {
        "normalized_catalog": DEFAULT_NORMALIZED_OUTPUT,
        "catalog_summary": DEFAULT_CATALOG_SUMMARY_OUTPUT,
        "category_csv": DEFAULT_CATEGORY_CSV_OUTPUT,
        "category_chart": DEFAULT_CATEGORY_CHART_OUTPUT,
        "document_mapping": DEFAULT_MAPPING_OUTPUT,
        "reconciliation_summary": DEFAULT_RECONCILIATION_OUTPUT,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--normalized-output", type=Path, default=DEFAULT_NORMALIZED_OUTPUT)
    parser.add_argument(
        "--catalog-summary-output", type=Path, default=DEFAULT_CATALOG_SUMMARY_OUTPUT
    )
    parser.add_argument("--category-csv-output", type=Path, default=DEFAULT_CATEGORY_CSV_OUTPUT)
    parser.add_argument("--category-chart-output", type=Path, default=DEFAULT_CATEGORY_CHART_OUTPUT)
    parser.add_argument("--mapping-output", type=Path, default=DEFAULT_MAPPING_OUTPUT)
    parser.add_argument("--reconciliation-output", type=Path, default=DEFAULT_RECONCILIATION_OUTPUT)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    outputs = {
        "normalized_catalog": args.normalized_output,
        "catalog_summary": args.catalog_summary_output,
        "category_csv": args.category_csv_output,
        "category_chart": args.category_chart_output,
        "document_mapping": args.mapping_output,
        "reconciliation_summary": args.reconciliation_output,
    }
    try:
        catalog_summary, reconciliation = run_analysis(
            args.catalog, args.inventory, outputs, source_dir=args.source_dir
        )
    except (FileNotFoundError, OSError, ValueError) as error:
        print(f"Catalog analysis failed: {error}", file=sys.stderr)
        return 1
    print(
        f"Analyzed {catalog_summary['total_populated_entries']} catalog entries and "
        f"{reconciliation['pdf_files']} inventory files.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
