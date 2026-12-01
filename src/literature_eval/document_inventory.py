"""Create a deterministic, offline inventory of a document collection."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from itertools import combinations
from pathlib import Path
from typing import Any

import pymupdf

DEFAULT_SOURCE_DIR = Path("data/source_papers")
DEFAULT_INVENTORY_OUTPUT = Path("data/private/document_inventory.jsonl")
DEFAULT_SUMMARY_OUTPUT = Path("data/private/document_inventory_summary.json")
DEFAULT_CHUNK_SIZE = 1024 * 1024


def _resolve_path(path: Path, label: str) -> Path:
    try:
        return path.resolve()
    except (OSError, RuntimeError) as error:
        raise ValueError(f"Cannot resolve {label} path {path}: {error}") from error


def validate_output_paths(
    source_dir: Path, inventory_output: Path, summary_output: Path
) -> tuple[Path, Path]:
    """Resolve output paths and reject configurations that could alter source files."""
    source_dir = _resolve_path(source_dir, "source directory")
    inventory_output = _resolve_path(inventory_output, "inventory output")
    summary_output = _resolve_path(summary_output, "summary output")

    if inventory_output == summary_output:
        raise ValueError(
            f"Inventory and summary output paths resolve to the same location: {inventory_output}"
        )

    temporary_candidates = {
        "inventory temporary output": inventory_output.with_name(f".{inventory_output.name}.tmp"),
        "summary temporary output": summary_output.with_name(f".{summary_output.name}.tmp"),
    }
    paths = {
        "inventory output": inventory_output,
        "summary output": summary_output,
        **{label: _resolve_path(path, label) for label, path in temporary_candidates.items()},
    }

    for label, path in paths.items():
        if path == source_dir or path.is_relative_to(source_dir):
            raise ValueError(f"The {label} path must be outside the source directory: {path}")

    for (first_label, first_path), (second_label, second_path) in combinations(paths.items(), 2):
        if first_path == second_path:
            raise ValueError(
                f"Output path collision: {first_label} and {second_label} "
                f"both resolve to {first_path}"
            )

    for label, path in temporary_candidates.items():
        if path.is_symlink():
            raise ValueError(f"The {label} path must not be a symbolic link: {path}")

    for label in ("inventory output", "summary output"):
        if paths[label].is_dir():
            raise ValueError(f"The {label} path is a directory: {paths[label]}")

    return inventory_output, summary_output


def discover_documents(source_dir: Path) -> tuple[list[Path], list[str]]:
    """Return regular files below *source_dir* in relative-path order."""
    source_dir = source_dir.resolve()
    paths: list[Path] = []
    errors: list[str] = []

    def record_walk_error(error: OSError) -> None:
        errors.append(f"Discovery error: {error}")

    for root, directory_names, file_names in os.walk(
        source_dir, onerror=record_walk_error, followlinks=False
    ):
        directory_names.sort()
        for file_name in sorted(file_names):
            path = Path(root, file_name)
            if path.is_file():
                paths.append(path)

    paths.sort(key=lambda path: path.relative_to(source_dir).as_posix())
    return paths, errors


def sha256_file(path: Path, chunk_size: int = DEFAULT_CHUNK_SIZE) -> str:
    """Hash a file incrementally without reading it all into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def _clean_metadata(value: object) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _pdf_details(path: Path) -> tuple[int | None, dict[str, str | None], list[str]]:
    metadata: dict[str, str | None] = {"title": None, "authors": None}
    try:
        with pymupdf.open(path) as document:
            if document.needs_pass:
                raise ValueError("PDF is encrypted and requires a password")
            page_count = document.page_count
            # Loading each page catches broken page trees that opening alone can miss.
            for page_number in range(page_count):
                document.load_page(page_number)
            pdf_metadata = document.metadata or {}
            for key, value in sorted(pdf_metadata.items()):
                normalized_key = "authors" if key == "author" else key
                cleaned_value = _clean_metadata(value)
                if cleaned_value is not None:
                    metadata[normalized_key] = cleaned_value
            return page_count, metadata, []
    except Exception as error:  # PyMuPDF exposes several format-specific exception types.
        return None, metadata, [f"PDF read error: {type(error).__name__}: {error}"]


def inspect_document(
    path: Path, source_dir: Path, chunk_size: int = DEFAULT_CHUNK_SIZE
) -> dict[str, Any]:
    """Collect inventory fields for one file, retaining errors in the record."""
    relative_path = path.relative_to(source_dir.resolve()).as_posix()
    extension = path.suffix.lower()
    errors: list[str] = []
    size_bytes: int | None = None
    sha256: str | None = None
    page_count: int | None = None
    pdf_metadata: dict[str, str | None] | None = None

    try:
        size_bytes = path.stat().st_size
    except OSError as error:
        errors.append(f"Stat error: {type(error).__name__}: {error}")

    try:
        sha256 = sha256_file(path, chunk_size)
    except OSError as error:
        errors.append(f"Hash error: {type(error).__name__}: {error}")

    if extension == ".pdf":
        page_count, pdf_metadata, pdf_errors = _pdf_details(path)
        errors.extend(pdf_errors)

    return {
        "relative_path": relative_path,
        "filename": path.name,
        "extension": extension,
        "size_bytes": size_bytes,
        "sha256": sha256,
        "page_count": page_count,
        "pdf_metadata": pdf_metadata,
        "readability_status": "readable" if not errors else "unreadable",
        "errors": errors,
        "is_duplicate": False,
        "duplicate_of": None,
    }


def _mark_duplicates(records: list[dict[str, Any]]) -> None:
    first_path_by_hash: dict[str, str] = {}
    for record in records:
        digest = record["sha256"]
        if digest is None:
            continue
        if digest in first_path_by_hash:
            record["is_duplicate"] = True
            record["duplicate_of"] = first_path_by_hash[digest]
        else:
            first_path_by_hash[digest] = record["relative_path"]


def build_summary(
    records: Sequence[dict[str, Any]], discovery_errors: Sequence[str] = ()
) -> dict[str, Any]:
    """Aggregate stable collection-level statistics from inventory records."""
    formats = Counter(record["extension"] or "[no extension]" for record in records)
    pdf_records = [record for record in records if record["extension"] == ".pdf"]
    readable_pdfs = [record for record in pdf_records if record["readability_status"] == "readable"]
    missing_metadata = sum(
        not record["pdf_metadata"]
        or not record["pdf_metadata"].get("title")
        or not record["pdf_metadata"].get("authors")
        for record in pdf_records
    )
    duplicate_groups: defaultdict[str, list[str]] = defaultdict(list)
    for record in records:
        if record["sha256"] is not None:
            duplicate_groups[record["sha256"]].append(record["relative_path"])

    return {
        "source_root": ".",
        "total_files": len(records),
        "total_size_bytes": sum(record["size_bytes"] or 0 for record in records),
        "files_by_format": dict(sorted(formats.items())),
        "readable_pdfs": len(readable_pdfs),
        "unreadable_pdfs": len(pdf_records) - len(readable_pdfs),
        "total_pdf_pages": sum(record["page_count"] or 0 for record in readable_pdfs),
        "duplicate_files": sum(bool(record["is_duplicate"]) for record in records),
        "duplicate_groups": [
            {"sha256": digest, "files": paths}
            for digest, paths in sorted(duplicate_groups.items())
            if len(paths) > 1
        ],
        "documents_with_missing_pdf_metadata": missing_metadata,
        "discovery_errors": list(discovery_errors),
    }


def _atomic_jsonl_write(path: Path, records: Sequence[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f".{path.name}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(temporary_path, flags, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as output:
        for record in records:
            output.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    temporary_path.replace(path)


def _atomic_json_write(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f".{path.name}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(temporary_path, flags, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as output:
        json.dump(value, output, ensure_ascii=False, indent=2, sort_keys=True)
        output.write("\n")
    temporary_path.replace(path)


def create_inventory(
    source_dir: Path,
    inventory_output: Path,
    summary_output: Path,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    progress_every: int = 10,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Inspect a directory, write JSON Lines records and a JSON summary."""
    if chunk_size < 1:
        raise ValueError("chunk_size must be at least 1")
    if progress_every < 0:
        raise ValueError("progress_every cannot be negative")
    source_dir = source_dir.resolve()
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Source directory does not exist: {source_dir}")
    inventory_output, summary_output = validate_output_paths(
        source_dir, inventory_output, summary_output
    )

    paths, discovery_errors = discover_documents(source_dir)
    if progress:
        progress(f"Discovered {len(paths)} files under {source_dir}")

    records: list[dict[str, Any]] = []
    for index, path in enumerate(paths, start=1):
        records.append(inspect_document(path, source_dir, chunk_size))
        if progress and (index == len(paths) or progress_every and index % progress_every == 0):
            progress(f"Processed {index}/{len(paths)} files")

    _mark_duplicates(records)
    summary = build_summary(records, discovery_errors)
    _atomic_jsonl_write(inventory_output, records)
    _atomic_json_write(summary_output, summary)
    if progress:
        progress(f"Wrote inventory to {inventory_output} and summary to {summary_output}")
    return summary


def _positive_integer(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--inventory-output", type=Path, default=DEFAULT_INVENTORY_OUTPUT)
    parser.add_argument("--summary-output", type=Path, default=DEFAULT_SUMMARY_OUTPUT)
    parser.add_argument("--chunk-size", type=_positive_integer, default=DEFAULT_CHUNK_SIZE)
    parser.add_argument(
        "--progress-every",
        type=int,
        default=10,
        help="report every N files; use 0 to disable intermediate reports",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        create_inventory(
            args.source_dir,
            args.inventory_output,
            args.summary_output,
            chunk_size=args.chunk_size,
            progress_every=args.progress_every,
            progress=lambda message: print(message, file=sys.stderr),
        )
    except (FileNotFoundError, OSError, ValueError) as error:
        print(f"Inventory failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
