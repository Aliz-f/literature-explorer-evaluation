"""Verify the frozen dataset and collect LiteratureExplorer generation/retrieval responses."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import fcntl
import hashlib
import json
import math
import os
import statistics
import tempfile
import threading
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

from literature_eval.config import RAGSettings
from literature_eval.rag_client import (
    CONTEXT_TEXT_FIELDS,
    DEFAULT_ATTEMPT_LEDGER,
    GENERATION_CONTEXT_FIELDS,
    GLOBAL_REQUEST_CAP,
    AttemptLedgerError,
    AuthenticationFailure,
    ConnectivityFailure,
    EndpointResponse,
    LiteratureExplorerClient,
    PersistentRequestBudget,
    RequestBudgetExceeded,
    RequestEventJournal,
    ResponseCache,
    RetryPolicy,
    load_jsonl,
    valid_context_chunk,
    valid_generation_contexts,
)

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "data/private"
DATASET = PRIVATE / "final_evaluation_dataset.jsonl"
REQUESTS = PRIVATE / "final_rag_requests.jsonl"
MANIFEST = PRIVATE / "final_dataset_manifest.json"
EXPECTED_DATASET_SHA256 = "af55cf52a887a9a8153a271dc6c47fa1a10de9f74ef6b6e1d4cb227ed2dc18d0"
EXPECTED_REQUESTS_SHA256 = "9bc14b298d81db54711693c7e4b94000d00215874e3d58ffa8f78018dca2a060"
ATTEMPT_LEDGER = DEFAULT_ATTEMPT_LEDGER
PILOT_IDS = ("Q-001", "Q-021", "Q-046", "Q-066", "Q-081", "Q-091")
ENDPOINTS = ("generation", "retrieval")
OUTPUT_NAMES = {
    "raw": "rag_raw_responses.jsonl",
    "results": "rag_collection_results.jsonl",
    "events": "rag_http_events.jsonl",
    "summary": "rag_collection_summary.json",
    "config": "rag_collection_config.json",
    "schemas": "rag_response_schema_observations.json",
    "issues": "rag_collection_issues.jsonl",
}


def sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path.name}")
    return value


def verify_frozen_inputs(
    dataset_path: Path = DATASET,
    requests_path: Path = REQUESTS,
    manifest_path: Path = MANIFEST,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, str]]:
    """Strictly verify approved bytes, request shape and dataset/request correspondence."""
    dataset_hash = sha256_path(dataset_path)
    request_hash = sha256_path(requests_path)
    if dataset_hash != EXPECTED_DATASET_SHA256:
        raise ValueError("Frozen evaluation dataset SHA-256 mismatch; refusing collection")
    if request_hash != EXPECTED_REQUESTS_SHA256:
        raise ValueError("Frozen request dataset SHA-256 mismatch; refusing collection")
    records = load_jsonl(dataset_path)
    requests = load_jsonl(requests_path)
    if len(records) != 100 or len(requests) != 100:
        raise ValueError("Frozen inputs must each contain exactly 100 records")
    expected_requests = [
        {"question_id": row.get("question_id"), "question": row.get("question")} for row in records
    ]
    if any(set(row) != {"question_id", "question"} for row in requests):
        raise ValueError("Every request record must contain exactly question_id and question")
    if requests != expected_requests:
        raise ValueError("Frozen request records do not exactly match the finalized dataset")
    ids = [row["question_id"] for row in requests]
    if len(set(ids)) != 100:
        raise ValueError("Frozen request records contain duplicate question IDs")
    manifest = read_json(manifest_path)
    if manifest.get("dataset_sha256") != dataset_hash:
        raise ValueError("Final dataset manifest fingerprint mismatch")
    manifest_outputs = {
        Path(str(row.get("path"))).name: row.get("sha256")
        for row in manifest.get("outputs", [])
        if isinstance(row, dict)
    }
    if manifest_outputs.get(requests_path.name) != request_hash:
        raise ValueError("Final manifest request fingerprint mismatch")
    return records, requests, {"dataset": dataset_hash, "requests": request_hash}


def _json_body(body: str | None) -> tuple[Any | None, str | None]:
    if body is None:
        return None, "No response body was available"
    try:
        return json.loads(body), None
    except json.JSONDecodeError as error:
        return None, f"Malformed JSON at line {error.lineno}, column {error.colno}"


def _first_present(mapping: Mapping[str, Any], names: Sequence[str]) -> tuple[str | None, Any]:
    for name in names:
        if name in mapping:
            return name, mapping[name]
    return None, None


def parse_generation_response(body: str | None) -> dict[str, Any]:
    value, error = _json_body(body)
    base: dict[str, Any] = {
        "parse_status": "failed" if error else "unknown_shape",
        "parse_error": error,
        "generated_answer": None,
        "usage": None,
        "finish_reason": None,
        "citations": None,
        "sources": None,
        "generation_contexts": None,
        "actual_generation_contexts_exposed": False,
    }
    if error:
        return base
    if not isinstance(value, dict):
        base["parse_error"] = "Generation response root is not an object"
        return base
    choices = value.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        base["parse_error"] = "Missing choices[0] object"
        return base
    choice = choices[0]
    message = choice.get("message")
    if not isinstance(message, dict) or not isinstance(message.get("content"), str):
        base["parse_error"] = "Missing choices[0].message.content string"
        return base
    if not message["content"].strip():
        base["parse_error"] = "Generation content is empty"
        return base
    for location in (message, choice, value):
        for name in GENERATION_CONTEXT_FIELDS:
            if name in location and not valid_generation_contexts(location[name]):
                base["parse_error"] = "Invalid generation context structure"
                return base
    base["generated_answer"] = message["content"]
    base["usage"] = value.get("usage")
    base["finish_reason"] = choice.get("finish_reason")
    _, citations = _first_present(message, ("citations", "references"))
    if citations is None:
        _, citations = _first_present(choice, ("citations", "references"))
    if citations is None:
        _, citations = _first_present(value, ("citations", "references"))
    base["citations"] = citations
    base["sources"] = value.get("sources")
    context_field, contexts = _first_present(
        message, GENERATION_CONTEXT_FIELDS
    )
    context_location = "choices[0].message"
    if context_field is None:
        context_field, contexts = _first_present(
            choice, GENERATION_CONTEXT_FIELDS
        )
        context_location = "choices[0]"
    if context_field is None:
        context_field, contexts = _first_present(
            value, GENERATION_CONTEXT_FIELDS
        )
        context_location = "root"
    if context_field is not None:
        base["generation_contexts"] = contexts
        base["generation_context_field"] = context_field
        base["generation_context_location"] = context_location
        base["actual_generation_contexts_exposed"] = True
    base["parse_status"] = "parsed"
    base["parse_error"] = None
    return base


def _normalize_chunk(chunk: Any, position: int) -> dict[str, Any] | None:
    if isinstance(chunk, str):
        return {
            "position": position,
            "text": chunk,
            "source_identifier": None,
            "source_identifier_field": None,
            "score": None,
            "score_field": None,
            "metadata": None,
            "additional_metadata": {},
        }
    if not valid_context_chunk(chunk):
        return None
    text_field, text = _first_present(chunk, CONTEXT_TEXT_FIELDS)
    source_field, source = _first_present(
        chunk, ("source_id", "document_id", "id", "source", "url", "title")
    )
    score_field, score = _first_present(
        chunk, ("score", "relevance_score", "similarity", "distance")
    )
    recognized = {
        field for field in (text_field, source_field, score_field, "metadata") if field is not None
    }
    return {
        "position": position,
        "text": text,
        "text_field": text_field,
        "source_identifier": source,
        "source_identifier_field": source_field,
        "score": score,
        "score_field": score_field,
        "metadata": chunk.get("metadata") if "metadata" in chunk else None,
        "additional_metadata": {
            key: value for key, value in chunk.items() if key not in recognized
        },
    }


def parse_retrieval_response(body: str | None) -> dict[str, Any]:
    value, error = _json_body(body)
    result: dict[str, Any] = {
        "parse_status": "failed" if error else "unknown_shape",
        "parse_error": error,
        "retrieved_contexts": None,
        "chunk_container_field": None,
    }
    if error:
        return result
    chunks: Any = value
    if isinstance(value, dict):
        field, chunks = _first_present(
            value, ("contexts", "context", "chunks", "results", "documents", "data")
        )
        result["chunk_container_field"] = field
        if field is None:
            result["parse_error"] = "Unsupported retrieval object shape"
            return result
    if isinstance(chunks, str):
        chunks = [chunks]
    if not isinstance(chunks, list):
        result["parse_error"] = "Retrieval chunk container is not a list or string"
        return result
    normalized = []
    for position, chunk in enumerate(chunks):
        parsed = _normalize_chunk(chunk, position)
        if parsed is None:
            result["parse_error"] = f"Unsupported retrieval chunk at position {position}"
            return result
        normalized.append(parsed)
    result["retrieved_contexts"] = normalized
    result["parse_status"] = "parsed_empty" if not normalized else "parsed"
    result["parse_error"] = None
    return result


def normalize_endpoint(response: EndpointResponse) -> dict[str, Any]:
    common = {
        "endpoint": response.endpoint,
        "http_success": response.http_success,
        "transport_success": response.transport_success,
        "json_decode_success": response.json_decode_success,
        "schema_valid": response.schema_valid,
        "meaningful_content": response.meaningful_content,
        "application_success": response.application_success,
        "status_code": response.status_code,
        "cache_hit": response.cache_hit,
        "request_attempts": response.attempts,
        "latency_seconds": response.latency_seconds,
        "logical_elapsed_seconds": response.logical_elapsed_seconds,
        "queue_wait_seconds": response.queue_wait_seconds,
        "retry_backoff_seconds": response.retry_backoff_seconds,
        "raw_response_record_reference": response.raw_response_record_id,
        "cache_key": response.cache_key,
        "error_type": response.error_type,
        "error_message": response.error_message,
    }
    if not response.http_success:
        return {
            **common,
            "parse_status": "not_attempted",
            "parse_error": "Response did not have a successful HTTP status",
        }
    if response.application_success is False:
        return {
            **common,
            "parse_status": "invalid_application_response",
            "parse_error": response.error_message or "Application-level response validation failed",
        }
    parsed = (
        parse_generation_response(response.raw_body_text)
        if response.endpoint == "generation"
        else parse_retrieval_response(response.raw_body_text)
    )
    return {**common, **parsed}


class AppendOnlyJsonl:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def append(self, value: Mapping[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self.path.open("a", encoding="utf-8") as output:
            output.write(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")
            output.flush()
            os.fsync(output.fileno())


def _json_bytes(value: Any, *, jsonl: bool = False) -> bytes:
    if jsonl:
        return "".join(
            json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in value
        ).encode()
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def atomic_write(path: Path, value: Any, *, jsonl: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _json_bytes(value, jsonl=jsonl)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as out:
        temporary = Path(out.name)
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    temporary.chmod(0o600)
    temporary.replace(path)


def _shape(body: str | None) -> dict[str, Any]:
    value, error = _json_body(body)
    if error:
        return {"root_type": "malformed_json", "keys": [], "error": error}
    root_type = type(value).__name__
    keys = sorted(str(key) for key in value) if isinstance(value, dict) else []
    return {"root_type": root_type, "keys": keys, "error": None}


def schema_observations(
    results: Sequence[Mapping[str, Any]], raw: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    raw_by_id = {row.get("record_id"): row for row in raw}
    observations: dict[str, Any] = {}
    for endpoint in ENDPOINTS:
        signatures: Counter[str] = Counter()
        parse_statuses: Counter[str] = Counter()
        for row in results:
            part = row.get(endpoint, {})
            if not isinstance(part, dict):
                continue
            parse_statuses[str(part.get("parse_status"))] += 1
            raw_row = raw_by_id.get(part.get("raw_response_record_reference"))
            response = raw_row.get("response") if isinstance(raw_row, dict) else None
            body = response.get("body_text") if isinstance(response, dict) else None
            shape = _shape(body)
            signatures[json.dumps(shape, sort_keys=True)] += 1
        observations[endpoint] = {
            "observed_response_shapes": [
                {**json.loads(signature), "count": count}
                for signature, count in sorted(signatures.items())
            ],
            "parse_status_counts": dict(sorted(parse_statuses.items())),
        }
    observations["actual_generation_contexts_exposed"] = any(
        bool(row.get("generation", {}).get("actual_generation_contexts_exposed")) for row in results
    )
    observations["retrieval_context_provenance"] = "independent_retrieval_endpoint"
    return observations


def _percentile(values: Sequence[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def build_summary(
    results: Sequence[Mapping[str, Any]],
    events: Sequence[Mapping[str, Any]],
    maximum_attempts: int,
    selected_count: int,
    *,
    budget: PersistentRequestBudget | None = None,
) -> dict[str, Any]:
    endpoint_stats: dict[str, Any] = {}
    for endpoint in ENDPOINTS:
        parts = [row.get(endpoint, {}) for row in results if isinstance(row.get(endpoint), dict)]
        latencies = [
            float(part["latency_seconds"])
            for part in parts
            if isinstance(part.get("latency_seconds"), int | float)
            and part.get("cache_hit") is not True
        ]
        if endpoint == "retrieval":
            chunk_counts = [
                len(part.get("retrieved_contexts") or [])
                for part in parts
                if part.get("parse_status") in {"parsed", "parsed_empty"}
            ]
        else:
            chunk_counts = [
                len(contexts) if isinstance(contexts, list) else 1
                for part in parts
                if part.get("parse_status") == "parsed"
                and (contexts := part.get("generation_contexts")) is not None
            ]
        endpoint_stats[endpoint] = {
            "result_count": len(parts),
            "http_successes": sum(part.get("http_success") is True for part in parts),
            "parse_successes": sum(
                part.get("parse_status") in {"parsed", "parsed_empty"} for part in parts
            ),
            "http_success_rate": (
                sum(part.get("http_success") is True for part in parts) / len(parts)
                if parts
                else None
            ),
            "parse_success_rate": (
                sum(part.get("parse_status") in {"parsed", "parsed_empty"} for part in parts)
                / len(parts)
                if parts
                else None
            ),
            "latency_seconds": {
                "count": len(latencies),
                "minimum": min(latencies) if latencies else None,
                "median": statistics.median(latencies) if latencies else None,
                "p95": _percentile(latencies, 0.95),
                "q1": _percentile(latencies, 0.25),
                "q3": _percentile(latencies, 0.75),
                "iqr": (
                    _percentile(latencies, 0.75) - _percentile(latencies, 0.25)
                    if latencies
                    else None
                ),
                "maximum": max(latencies) if latencies else None,
            },
            "chunk_counts": {
                "observations": len(chunk_counts),
                "total": sum(chunk_counts),
                "minimum": min(chunk_counts) if chunk_counts else None,
                "median": statistics.median(chunk_counts) if chunk_counts else None,
                "maximum": max(chunk_counts) if chunk_counts else None,
            },
        }
    attempts = sum(row.get("event_kind") == "http_attempt_started" for row in events)
    started_ids = {
        row["event_id"]
        for row in events
        if row.get("event_kind") == "http_attempt_started" and "event_id" in row
    }
    finished_ids = {
        row["event_id"]
        for row in events
        if row.get("event_kind") == "http_attempt_finished" and "event_id" in row
    }
    global_used = budget.used if budget is not None else None
    return {
        "phase": "2.2",
        "selected_question_count": selected_count,
        "completed_question_results": len(results),
        "request_accounting": {
            "run_cumulative_attempt_limit": maximum_attempts,
            "experiment_http_attempts_started": attempts,
            "project_wide_cumulative_reserved_attempts": global_used,
            "global_historical_baseline": (
                budget.historical_attempts if budget is not None else None
            ),
            "remaining_global_budget": (
                GLOBAL_REQUEST_CAP - global_used if global_used is not None else None
            ),
            "experiment_unmatched_started_attempts": len(started_ids - finished_ids),
            "experiment_interrupted_attempts": sum(
                row.get("event_kind") == "http_attempt_finished"
                and row.get("status") == "interrupted"
                for row in events
            ),
            "experiment_cache_hits": sum(
                row.get("event_kind") == "cache_hit" for row in events
            ),
            "retries": sum(
                row.get("event_kind") == "http_attempt_started"
                and int(row.get("retry_index", 0)) > 0
                for row in events
            ),
            "cache_hits_in_current_results": sum(
                bool(row.get(endpoint, {}).get("cache_hit"))
                for row in results
                for endpoint in ENDPOINTS
            ),
        },
        "endpoints": endpoint_stats,
    }


def _issue_id(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@contextlib.contextmanager
def experiment_output_lock(directory: Path) -> Iterator[None]:
    """Hold an exclusive writer lock for the entire collection, including awaits."""
    directory.mkdir(parents=True, exist_ok=True)
    lock_path = directory / ".experiment.lock"
    if lock_path.is_symlink():
        raise ValueError("Experiment lock must not be a symlink")
    with lock_path.open("a+", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Experiment directory already has an active writer") from error
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


EXPERIMENT_IDENTITY_FIELDS = (
    "phase",
    "mode",
    "experiment_id",
    "trial_id",
    "target_service_identity",
    "selected_question_ids",
    "dataset_sha256",
    "request_dataset_sha256",
    "endpoints",
    "maximum_concurrent_requests",
    "timeout_seconds",
    "maximum_retries",
)


def bind_experiment(
    outputs: Mapping[str, Path], config: Mapping[str, Any], *, resume: bool
) -> None:
    """Reject mixed trial data before writing any collection output."""
    if any(path.is_symlink() for path in outputs.values()):
        raise ValueError("Experiment output paths must not be symlinks")
    config_path = outputs["config"]
    cache_path = config_path.parent / ".rag_response_cache"
    if cache_path.is_symlink():
        raise ValueError("Experiment cache must not be a symlink")
    if config_path.exists():
        previous = read_json(config_path)
        if any(previous.get(key) != config[key] for key in EXPERIMENT_IDENTITY_FIELDS):
            raise ValueError("Experiment directory belongs to an incompatible configuration")
        if not resume:
            raise ValueError("Existing experiment requires --resume or a new directory")
        return
    if any(path.exists() for path in outputs.values()) or cache_path.exists():
        raise ValueError("Unbound experiment outputs exist; choose a fresh directory")
    atomic_write(config_path, config)


async def collect(args: argparse.Namespace) -> int:
    records, requests, fingerprints = verify_frozen_inputs(
        args.dataset, args.requests, args.manifest
    )
    by_id = {str(row["question_id"]): row for row in requests}
    record_by_id = {str(row["question_id"]): row for row in records}
    selected_ids = list(PILOT_IDS if args.pilot else by_id)
    if args.question_id:
        unknown = sorted(set(args.question_id) - set(by_id))
        if unknown:
            raise ValueError(f"Unknown question IDs: {', '.join(unknown)}")
        allowed = set(selected_ids)
        disallowed = sorted(set(args.question_id) - allowed)
        if disallowed:
            raise ValueError(f"Question IDs outside selected mode: {', '.join(disallowed)}")
        requested = set(args.question_id)
        selected_ids = [question_id for question_id in selected_ids if question_id in requested]
    selected = [by_id[question_id] for question_id in selected_ids]
    type_counts = Counter(
        str(record_by_id[row["question_id"]]["question_type"]) for row in selected
    )
    if args.dry_run:
        print("Frozen inputs verified; dry-run made zero API calls.")
        print(f"Evaluation dataset SHA-256: {fingerprints['dataset']}")
        print(f"Request dataset SHA-256: {fingerprints['requests']}")
        print(f"Planned questions: {len(selected)}; planned endpoint requests: {len(selected) * 2}")
        print(
            "Question types: "
            + ", ".join(f"{key}={value}" for key, value in sorted(type_counts.items()))
        )
        return 0

    directory = args.private_dir.resolve()
    if directory == PRIVATE.resolve():
        raise ValueError(
            "Frozen Phase 2 output directory is read-only; select a new experiment directory"
        )
    if not args.experiment_id or not args.trial_id:
        raise ValueError("Non-dry collection requires --experiment-id and --trial-id")
    if directory.is_relative_to((ROOT / "review").resolve()):
        raise ValueError("Review snapshots are read-only")
    with experiment_output_lock(directory):
        return await _collect_experiment(
            args, selected_ids, selected, by_id, record_by_id, fingerprints
        )


async def _collect_experiment(
    args: argparse.Namespace,
    selected_ids: list[str],
    selected: list[dict[str, Any]],
    by_id: dict[str, dict[str, Any]],
    record_by_id: dict[str, dict[str, Any]],
    fingerprints: dict[str, str],
) -> int:
    outputs = {key: args.private_dir / name for key, name in OUTPUT_NAMES.items()}
    budget = PersistentRequestBudget(ATTEMPT_LEDGER, args.maximum_total_api_attempts)
    settings = RAGSettings.from_env()
    config = {
        "phase": "2.2" if args.pilot else "2.3",
        "mode": "pilot" if args.pilot else "full_collection",
        "selected_question_ids": selected_ids,
        "dataset_sha256": fingerprints["dataset"],
        "request_dataset_sha256": fingerprints["requests"],
        "endpoints": ["/v1/chat/completions", "/v1/context"],
        "maximum_total_api_attempts": args.maximum_total_api_attempts,
        "authoritative_attempt_ledger": ATTEMPT_LEDGER.name,
        "cumulative_literature_explorer_attempts_at_current_run_start": budget.used,
        "maximum_concurrent_requests": args.max_concurrent_requests,
        "timeout_seconds": args.timeout_seconds,
        "maximum_retries": args.maximum_retries,
        "resume": args.resume,
        "credentials_loaded": True,
        "private_base_url_recorded": False,
        "experiment_id": args.experiment_id,
        "trial_id": args.trial_id,
        "target_service_identity": settings.service_identity,
    }
    bind_experiment(outputs, config, resume=args.resume)
    outputs["issues"].parent.mkdir(parents=True, exist_ok=True)
    outputs["issues"].touch(mode=0o600, exist_ok=True)
    raw_writer = AppendOnlyJsonl(outputs["raw"])
    issue_writer = AppendOnlyJsonl(outputs["issues"])
    existing_issues = {_issue_id(row) for row in load_jsonl(outputs["issues"])}
    existing_results = load_jsonl(outputs["results"])
    results_by_id = {str(row.get("question_id")): row for row in existing_results}
    if len(results_by_id) != len(existing_results) or any(
        item not in selected_ids
        or row.get("dataset_sha256") != fingerprints["dataset"]
        or row.get("question") != by_id[item]["question"]
        for item, row in results_by_id.items()
    ):
        raise ValueError("Existing experiment results do not match the bound inputs")

    def record_issue(issue: Mapping[str, Any]) -> None:
        identifier = _issue_id(issue)
        if identifier not in existing_issues:
            issue_writer.append({"issue_id": identifier, **issue})
            existing_issues.add(identifier)

    client = LiteratureExplorerClient(
        settings,
        ResponseCache(args.private_dir / ".rag_response_cache"),
        budget,
        dataset_fingerprint=fingerprints["dataset"],
        maximum_concurrent_requests=args.max_concurrent_requests,
        timeout_seconds=args.timeout_seconds,
        retry_policy=RetryPolicy(maximum_retries=args.maximum_retries),
        event_journal=RequestEventJournal(outputs["events"]),
        raw_recorder=raw_writer.append,
        experiment_id=args.experiment_id,
        trial_id=args.trial_id,
    )
    stopped = False
    try:
        async with client:
            for request in selected:
                question_id = str(request["question_id"])
                question = str(request["question"])
                previous = results_by_id.get(question_id, {})
                if args.resume and all(
                    previous.get(endpoint, {}).get("application_success") is True
                    and previous.get(endpoint, {}).get("parse_status") in {"parsed", "parsed_empty"}
                    for endpoint in ENDPOINTS
                ):
                    continue
                responses = await asyncio.gather(
                    *(
                        client.request(
                            endpoint=endpoint,
                            question_id=question_id,
                            question=question,
                            use_cache=args.resume,
                        )
                        for endpoint in ENDPOINTS
                    ),
                    return_exceptions=True,
                )
                fatal = next(
                    (
                        value
                        for value in responses
                        if isinstance(
                            value,
                            (
                                AuthenticationFailure,
                                AttemptLedgerError,
                                ConnectivityFailure,
                                RequestBudgetExceeded,
                            ),
                        )
                    ),
                    None,
                )
                normalized: dict[str, dict[str, Any]] = {}
                for endpoint, response in zip(ENDPOINTS, responses, strict=True):
                    if isinstance(response, Exception):
                        issue = {
                            "question_id": question_id,
                            "endpoint": endpoint,
                            "issue_type": type(response).__name__,
                            "message": type(response).__name__,
                        }
                        record_issue(issue)
                        normalized[endpoint] = {
                            "endpoint": endpoint,
                            "http_success": False,
                            "status_code": None,
                            "parse_status": "not_attempted",
                            "parse_error": type(response).__name__,
                            "error_type": type(response).__name__,
                        }
                    else:
                        normalized[endpoint] = normalize_endpoint(response)
                        if normalized[endpoint].get("parse_status") not in {
                            "parsed",
                            "parsed_empty",
                        }:
                            record_issue(
                                {
                                    "question_id": question_id,
                                    "endpoint": endpoint,
                                    "issue_type": "response_or_parse_failure",
                                    "status_code": response.status_code,
                                    "parse_status": normalized[endpoint].get("parse_status"),
                                    "message": normalized[endpoint].get("parse_error")
                                    or normalized[endpoint].get("error_message"),
                                }
                            )
                result = {
                    "question_id": question_id,
                    "question": question,
                    "question_type": record_by_id[question_id]["question_type"],
                    "dataset_sha256": fingerprints["dataset"],
                    "generation": normalized["generation"],
                    "retrieval": normalized["retrieval"],
                    "context_provenance": {
                        "generation": (
                            "actual_generation_response"
                            if normalized["generation"].get("actual_generation_contexts_exposed")
                            else "not_exposed"
                        ),
                        "retrieval": "independent_retrieval_endpoint",
                        "retrieval_is_generation_context": False,
                    },
                }
                results_by_id[question_id] = result
                ordered_results = [
                    results_by_id[item]
                    for item in by_id
                    if item in results_by_id
                    and results_by_id[item].get("dataset_sha256") == fingerprints["dataset"]
                ]
                atomic_write(outputs["results"], ordered_results, jsonl=True)
                print(
                    f"Collected {question_id}: generation={normalized['generation'].get('status_code')}, "
                    f"retrieval={normalized['retrieval'].get('status_code')} "
                    f"(new attempts {budget.new_attempts})"
                )
                if fatal is not None:
                    raise fatal
    except (
        AuthenticationFailure,
        AttemptLedgerError,
        ConnectivityFailure,
        RequestBudgetExceeded,
    ) as error:
        record_issue(
            {
                "question_id": None,
                "endpoint": None,
                "issue_type": type(error).__name__,
                "message": str(error),
                "collection_stopped": True,
            }
        )
        print(f"Collection stopped: {error}")
        stopped = True

    ordered_results = [
        results_by_id[item]
        for item in selected_ids
        if item in results_by_id
        and results_by_id[item].get("dataset_sha256") == fingerprints["dataset"]
    ]
    raw_records = load_jsonl(outputs["raw"])
    events = load_jsonl(outputs["events"])
    observations = schema_observations(ordered_results, raw_records)
    summary = build_summary(
        ordered_results, events, args.maximum_total_api_attempts, len(selected_ids), budget=budget
    )
    summary["phase"] = config["phase"]
    summary["collection_stopped"] = stopped
    summary["summary_scope"] = "selected_questions"
    summary["dataset_verification"] = {
        "approved": True,
        "dataset_sha256": fingerprints["dataset"],
        "request_dataset_sha256": fingerprints["requests"],
        "request_record_count": len(by_id),
    }
    summary["response_schema_observations"] = observations
    paired_contexts = 0
    identical_contexts = 0
    for row in ordered_results:
        generation = row.get("generation", {}).get("generation_contexts")
        retrieval = row.get("retrieval", {}).get("retrieved_contexts")
        if not isinstance(generation, list) or not isinstance(retrieval, list):
            continue
        normalized_generation = [_normalize_chunk(chunk, i) for i, chunk in enumerate(generation)]
        if any(chunk is None for chunk in normalized_generation):
            continue
        paired_contexts += 1
        identical_contexts += normalized_generation == retrieval
    summary["context_consistency"] = {
        "comparable_pairs": paired_contexts,
        "identical_normalized_context_arrays": identical_contexts,
        "comparison_includes_order_text_source_score_and_metadata": True,
    }
    atomic_write(outputs["schemas"], observations)
    atomic_write(outputs["summary"], summary)
    print(
        f"Collection complete: {len(ordered_results)} questions, "
        f"{budget.new_attempts} new HTTP attempts, {budget.used} cumulative attempts."
    )
    return 2 if stopped else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--pilot", action="store_true", help="Collect the approved six-question pilot"
    )
    mode.add_argument(
        "--full-collection",
        action="store_true",
        help="Collect all 100 questions",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Verify and plan without credentials or network"
    )
    parser.add_argument("--resume", action="store_true", help="Reuse successful cached responses")
    parser.add_argument(
        "--question-id", action="append", help="Limit the selected mode; repeatable"
    )
    parser.add_argument("--maximum-total-api-attempts", type=int, default=GLOBAL_REQUEST_CAP)
    parser.add_argument("--max-concurrent-requests", type=int, choices=(1, 2), default=2)
    parser.add_argument("--timeout-seconds", type=float, default=60.0)
    parser.add_argument("--maximum-retries", type=int, default=2)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--requests", type=Path, default=REQUESTS)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--private-dir", type=Path, default=PRIVATE)
    parser.add_argument("--experiment-id")
    parser.add_argument("--trial-id")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if not 0 <= args.maximum_total_api_attempts <= GLOBAL_REQUEST_CAP:
        raise SystemExit(f"--maximum-total-api-attempts must be between 0 and {GLOBAL_REQUEST_CAP}")
    if args.maximum_retries < 0:
        raise SystemExit("--maximum-retries must be non-negative")
    raise SystemExit(asyncio.run(collect(args)))


if __name__ == "__main__":
    main()
