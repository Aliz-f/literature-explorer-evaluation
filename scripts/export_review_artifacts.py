"""Export selected local evaluation artifacts for review in the PRIVATE working repository."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

from literature_eval.historical_paths import ARCHIVE_NAMES, archive_identity, archive_path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/private"
MAX_PART_BYTES = 256 * 1024
SECRET_NAMES = ("RAG_BASE_URL", "RAG_API_KEY", "LEHMUS_BASE_URL", "LEHMUS_API_KEY")
PHASE17_REQUIRED = (
    "dataset_validation_candidates.jsonl",
    "dataset_validation_results.jsonl",
    "dataset_validation_summary.json",
    "dataset_validation_issues.jsonl",
    "dataset_validation_config.json",
    "dataset_validation_http_events.jsonl",
    "dataset_validation_pdf_review.jsonl",
    "dataset_validation_revalidation_plan.json",
    "dataset_validation_unanswerability_reviews_phase1_7.jsonl",
)
PHASE17_OPTIONAL = (
    "dataset_validation_revision_proposals.jsonl",
    "dataset_validation_phase1_7_changes.json",
    "dataset_validation_pdf_review_decisions_phase1_7.jsonl",
    "question_generation_candidates.jsonl",
    "question_generation_summary.json",
    "selected_documents.jsonl",
    "validated_document_manifest.jsonl",
    "document_sampling_summary.json",
    "question_design_summary.json",
)
PHASE18_REQUIRED = (
    "final_evaluation_dataset.jsonl",
    "final_rag_requests.jsonl",
    "final_dataset_summary.json",
    "final_dataset_manifest.json",
    "final_dataset_exceptions.jsonl",
    "final_dataset_distribution.csv",
)
PHASE22_REQUIRED = (
    "rag_raw_responses.jsonl",
    "rag_collection_results.jsonl",
    "rag_http_events.jsonl",
    "rag_collection_summary.json",
    "rag_collection_config.json",
    "rag_response_schema_observations.json",
    "rag_collection_issues.jsonl",
)
PHASE32_REQUIRED = (
    "ragas_evaluation_inputs.jsonl",
    "ragas_preparation_summary.json",
)
PHASE34_REQUIRED = (
    "ragas_scores.jsonl",
    "ragas_abstention_results.jsonl",
    "ragas_direct_relevancy_results.jsonl",
    "ragas_evaluation_summary.json",
    "ragas_evaluation_config.json",
    "ragas_http_events.jsonl",
    "ragas_evaluation_issues.jsonl",
)
PHASE344_REQUIRED = PHASE34_REQUIRED
PHASE3411_OPTIONAL = (
    "ragas_methodology_calibration_summary.json",
    "ragas_methodology_calibration_http_events.jsonl",
    "ragas_methodology_calibration_results_v2.jsonl",
)
SENSITIVE_FIELDS = {
    "api_key",
    "authorization",
    "authorization_header",
    "base_url",
    "access_token",
    "password",
    "credentials",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fingerprint(value: Any) -> str:
    return digest(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    )


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8", newline="") as source:
        return [json.loads(line) for line in source if line.strip()]


def _physical_jsonl_lines(data: bytes) -> list[str]:
    """Decode JSONL and split only at physical LF delimiters, never at U+2028."""
    return [line for line in data.decode("utf-8").split("\n") if line.strip()]


def safe_source(path: Path) -> Path:
    source = path if path.is_absolute() else ROOT / path
    allowed = {PRIVATE.resolve(), (ROOT / "results/private").resolve()}
    if source.is_symlink() or source.resolve().parent not in allowed:
        raise ValueError(
            f"Only direct generated artifacts in private data/results are allowed: {path.name}"
        )
    if not source.is_file() or source.suffix not in {".json", ".jsonl", ".csv"}:
        raise ValueError(f"Not a generated JSON/JSONL/CSV artifact: {path.name}")
    if source.name.startswith(".") or source.name == "manifest.json":
        raise ValueError("Hidden files and the reserved manifest name cannot be exported")
    return source


def check_fields(value: Any, secrets: list[bytes] | None = None) -> None:
    secrets = secrets or []
    if isinstance(value, dict):
        for key, child in value.items():
            if key.casefold() in SENSITIVE_FIELDS and child:
                raise ValueError("Nonempty sensitive field in review artifact")
            if key.casefold() == "body_base64" and child:
                if not isinstance(child, str):
                    raise ValueError("Encoded response body is not a string")
                try:
                    decoded = base64.b64decode(child, validate=True)
                except (ValueError, TypeError) as error:
                    raise ValueError("Encoded response body is malformed") from error
                _check_blob(decoded, secrets)
            check_fields(child, secrets)
    elif isinstance(value, list):
        for child in value:
            check_fields(child, secrets)


def _check_blob(data: bytes, secrets: list[bytes]) -> None:
    if any(secret and secret in data for secret in secrets):
        raise ValueError("Configured credential or private endpoint detected; export refused")
    patterns = (
        rb"(?i)authorization\s*[:=]\s*bearer\s+[^\s,}\"']+",
        rb"(?i)bearer\s+[A-Za-z0-9._~+/-]{12,}",
        rb"(?i)(?:api[_-]?key|access[_-]?token)\s*[:=]\s*[^\s,}\"']+",
    )
    if any(re.search(pattern, data) for pattern in patterns):
        raise ValueError("Credential-shaped content detected; export refused")


def check_content(data: bytes, suffix: str, secrets: list[bytes]) -> None:
    _check_blob(data, secrets)
    if suffix == ".json":
        check_fields(json.loads(data), secrets)
    elif suffix == ".jsonl":
        for line in _physical_jsonl_lines(data):
            check_fields(json.loads(line), secrets)
    data.decode("utf-8")


def _sanitize_value(value: Any, secrets: list[bytes], key: str | None = None) -> Any:
    """Redact secret-bearing fields and strings in a derived review-only copy."""
    if key and key.casefold() in SENSITIVE_FIELDS:
        return None
    if isinstance(value, dict):
        return {
            child_key: _sanitize_value(child, secrets, str(child_key))
            for child_key, child in value.items()
        }
    if isinstance(value, list):
        return [_sanitize_value(child, secrets) for child in value]
    if isinstance(value, str):
        if key == "body_base64":
            try:
                raw = base64.b64decode(value, validate=True)
            except (ValueError, TypeError):
                return value
            for secret in secrets:
                raw = raw.replace(secret, b"[REDACTED]")
            raw = re.sub(
                rb"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,}\"']+",
                rb"\1[REDACTED]",
                raw,
            )
            raw = re.sub(
                rb"(?i)((?:api[_-]?key|access[_-]?token)\s*[:=]\s*)[^\s,}\"']+",
                rb"\1[REDACTED]",
                raw,
            )
            return base64.b64encode(raw).decode("ascii")
        result = value
        for secret in secrets:
            result = result.replace(secret.decode("utf-8", errors="ignore"), "[REDACTED]")
        return re.sub(
            r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,}\"']+",
            r"\1[REDACTED]",
            re.sub(
                r"(?i)((?:api[_-]?key|access[_-]?token)\s*[:=]\s*)[^\s,}\"']+",
                r"\1[REDACTED]",
                result,
            ),
        )
    return value


def sanitize_review_artifact(data: bytes, suffix: str, secrets: list[bytes]) -> bytes:
    """Create a sanitized export copy while leaving the local raw artifact untouched."""
    if suffix == ".json":
        value = _sanitize_value(json.loads(data), secrets)
        return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if suffix == ".jsonl":
        rows = [_sanitize_value(json.loads(line), secrets) for line in _physical_jsonl_lines(data)]
        return "".join(
            json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows
        ).encode()
    return data


def split_parts(data: bytes) -> list[bytes]:
    """Preserve exact bytes, prefer line boundaries, and keep each part valid UTF-8."""
    if len(data) <= MAX_PART_BYTES:
        return [data]
    parts = []
    remaining = data
    while remaining:
        end = min(MAX_PART_BYTES, len(remaining))
        if end < len(remaining):
            newline = remaining.rfind(b"\n", 0, end)
            if newline >= 0:
                end = newline + 1
            else:
                while remaining[end] & 0xC0 == 0x80:
                    end -= 1
        parts.append(remaining[:end])
        remaining = remaining[end:]
    return parts


def invalid_response_cache() -> bytes:
    """Export cached completions and exact diagnostics needed by the revalidation plan."""
    candidates = {
        row["question_id"]: fingerprint(row)
        for row in read_jsonl(PRIVATE / "dataset_validation_candidates.jsonl")
    }
    results = read_jsonl(PRIVATE / "dataset_validation_results.jsonl")
    plan = json.loads((PRIVATE / "dataset_validation_revalidation_plan.json").read_text())
    target_ids = set(plan["semantic_revalidation_required_ids"])
    latest_result = {}
    diagnostics = {}
    for row in results:
        if (
            row.get("semantic_status") in {"complete", "invalid_response"}
            and row.get("question_id") in target_ids
        ):
            latest_result[str(row["question_id"])] = row
        if row.get("semantic_status") == "invalid_response_diagnostic":
            diagnostics[str(row.get("diagnostic_of_provenance"))] = row
    records = []
    cache = PRIVATE / ".dataset_validation_cache"
    if cache.is_symlink():
        raise ValueError("Refusing symlinked cache directory")
    for path in sorted(cache.glob("*.json")):
        if path.is_symlink() or not path.is_file():
            continue
        row = json.loads(path.read_text(encoding="utf-8"))
        provenance = row.get("provenance", {})
        question_id = str(provenance.get("logical_request_id"))
        invalid = latest_result.get(question_id)
        if not invalid or invalid.get("semantic_status") != "invalid_response":
            continue
        expected = {**dict(invalid.get("provenance", {})), "logical_request_id": question_id}
        if row.get("status") == "success" and provenance == expected:
            diagnostic = diagnostics.get(str(invalid.get("provenance_fingerprint")), {})
            records.append(
                {
                    "cache_key": path.stem,
                    "question_id": question_id,
                    "candidate_is_current": (
                        invalid.get("provenance", {}).get("candidate_fingerprint")
                        == candidates.get(question_id)
                    ),
                    "provenance": provenance,
                    "content": row.get("content"),
                    "model": row.get("model"),
                    "finish_reason": row.get("finish_reason"),
                    "usage": row.get("usage"),
                    "parser_error_type": diagnostic.get("error_type"),
                    "parser_error_message": diagnostic.get("error_message"),
                }
            )
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records).encode()


def export(phase: str, paths: list[Path], include_invalid_cache: bool) -> Path:
    if not re.fullmatch(r"\d+(?:\.\d+)*", phase):
        raise ValueError("Phase must be numeric, for example 1.7")
    local_env = dotenv_values(ROOT / ".env") if (ROOT / ".env").is_file() else {}
    secrets = sorted(
        {
            variant.encode()
            for name in SECRET_NAMES
            for value in (local_env.get(name), os.environ.get(name))
            if value
            for variant in (value, value.rstrip("/"))
            if variant
        }
    )
    artifacts = {}
    for requested in paths:
        path = safe_source(requested)
        if path.name in artifacts:
            raise ValueError(f"Duplicate artifact name: {path.name}")
        data = path.read_bytes()
        # Every future phase receives the same recursive sanitization boundary.
        data = sanitize_review_artifact(data, path.suffix, secrets)
        artifacts[path.name] = (str(path.relative_to(ROOT)), data)
    if include_invalid_cache:
        artifacts["dataset_validation_invalid_response_cache.jsonl"] = (
            "derived: current invalid semantic response cache",
            invalid_response_cache(),
        )
    for name, (_, data) in artifacts.items():
        check_content(data, Path(name).suffix, secrets)

    review = ROOT / "review"
    target = archive_path(review / f"phase{phase}")
    if review.is_symlink() or target.is_symlink():
        raise ValueError("Refusing symlinked review output")
    if target.exists() and not (target / "manifest.json").is_file():
        raise ValueError("Refusing to overwrite an existing non-export directory")
    review.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".review-export-", dir=review) as temporary:
        stage = Path(temporary) / "snapshot"
        stage.mkdir()
        entries = []
        for name, (source, data) in sorted(artifacts.items()):
            parts = split_parts(data)
            chunks = []
            for index, part in enumerate(parts, 1):
                filename = (
                    name
                    if len(parts) == 1
                    else f"{Path(name).stem}.part{index:03d}{Path(name).suffix}"
                )
                (stage / filename).write_bytes(part)
                chunks.append({"file": filename, "bytes": len(part), "sha256": digest(part)})
            entries.append(
                {
                    "artifact": name,
                    "source": source,
                    "bytes": len(data),
                    "sha256": digest(data),
                    "parts": chunks,
                }
            )
        manifest = {"phase": phase, "private_review_only": True, "artifacts": entries}
        (stage / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        if target.exists():
            staged = {
                path.relative_to(stage): path.read_bytes()
                for path in stage.iterdir()
                if path.is_file()
            }
            current = {
                path.relative_to(target): path.read_bytes()
                for path in target.iterdir()
                if path.is_file() and not path.is_symlink()
            }
            if staged != current:
                raise FileExistsError(
                    f"Review snapshot identity phase{phase} already exists with different content"
                )
        else:
            stage.rename(target)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    identity = parser.add_mutually_exclusive_group()
    identity.add_argument("--snapshot", choices=sorted(ARCHIVE_NAMES.values()))
    identity.add_argument("--phase", help="Legacy numeric identifier")
    parser.add_argument("--file", type=Path, action="append", help="Explicit artifact path; repeat")
    parser.add_argument("--no-invalid-cache", action="store_true")
    args = parser.parse_args()
    phase = archive_identity(args.snapshot).removeprefix("phase") if args.snapshot else args.phase
    phase = phase or "1.7"
    if args.file:
        paths = args.file
    elif phase == "1.7":
        paths = [PRIVATE / name for name in PHASE17_REQUIRED]
        paths += [PRIVATE / name for name in PHASE17_OPTIONAL if (PRIVATE / name).is_file()]
    elif phase == "1.8":
        paths = [PRIVATE / name for name in PHASE18_REQUIRED]
    elif phase in {"2.2", "2.3", "2.4"}:
        paths = [PRIVATE / name for name in PHASE22_REQUIRED]
    elif phase == "3.2":
        paths = [ROOT / "results/private" / name for name in PHASE32_REQUIRED]
    elif phase in {"3.4", "3.4.1.1", "3.4.4"}:
        results_private = ROOT / "results/private"
        phase_required = PHASE344_REQUIRED if phase == "3.4.4" else PHASE34_REQUIRED
        paths = [results_private / name for name in (*PHASE32_REQUIRED, *phase_required)]
        if phase == "3.4.1.1":
            paths += [
                results_private / name
                for name in PHASE3411_OPTIONAL
                if (results_private / name).is_file()
            ]
    else:
        parser.error("Use --file for each artifact in a new snapshot")
    include_cache = phase == "1.7" and not args.file and not args.no_invalid_cache
    output = export(phase, paths, include_cache)
    print(f"Review snapshot created: {output.relative_to(ROOT)}")
    print("Inspect the changes and commit/push only to the private working repository.")


if __name__ == "__main__":
    main()
