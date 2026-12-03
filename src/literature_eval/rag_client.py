"""Bounded, cached client for the two authorized LiteratureExplorer endpoints."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import fcntl
import hashlib
import json
import os
import random
import re
import tempfile
import threading
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from literature_eval.config import RAGSettings

TRANSIENT_STATUS_CODES = frozenset({408, 425, 429, 500, 502, 503, 504})
GLOBAL_REQUEST_CAP = 900
APPROVED_HISTORICAL_ATTEMPTS = 200
APPROVED_HISTORICAL_SHA256 = "a64699cebf7340c6c9bf09a68b5f5ee877b6ab7d112f0c48b50eedc1cbac27b2"
DEFAULT_ATTEMPT_LEDGER = (
    Path(__file__).resolve().parents[2] / "data/private/literatureexplorer_attempt_ledger.jsonl"
)
CONTEXT_TEXT_FIELDS = ("text", "content", "page_content", "snippet")
GENERATION_CONTEXT_FIELDS = ("contexts", "context", "retrieved_contexts", "retrieval_context")
ENDPOINT_PATHS = {
    "generation": "chat/completions",
    "retrieval": "context",
}


class RAGClientError(RuntimeError):
    """Base error whose message never includes credentials or the private endpoint."""


class RequestBudgetExceeded(RAGClientError):
    pass


class AuthenticationFailure(RAGClientError):
    pass


class ConnectivityFailure(RAGClientError):
    pass


class AttemptLedgerError(RAGClientError):
    pass


def redact_secrets(text: str, secrets: Sequence[str]) -> str:
    """Redact configured values and common credential renderings for shareable diagnostics."""
    result = text
    for secret in secrets:
        if secret:
            result = result.replace(secret, "[REDACTED]")
    result = re.sub(
        r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,}\"']+",
        r"\1[REDACTED]",
        result,
    )
    result = re.sub(r"(?i)(api[_-]?key\s*[:=]\s*)[^\s,}\"']+", r"\1[REDACTED]", result)
    return result


@dataclass(frozen=True)
class RetryPolicy:
    maximum_retries: int = 2
    initial_delay_seconds: float = 3.0
    maximum_delay_seconds: float = 30.0
    jitter_seconds: float = 0.25
    maximum_consecutive_connection_failures: int = 2
    maximum_server_delay_seconds: float = 60.0

    def __post_init__(self) -> None:
        if self.maximum_retries < 0:
            raise ValueError("maximum_retries must be non-negative")
        if self.maximum_consecutive_connection_failures < 1:
            raise ValueError("maximum_consecutive_connection_failures must be positive")
        if (
            min(
                self.initial_delay_seconds,
                self.maximum_delay_seconds,
                self.jitter_seconds,
                self.maximum_server_delay_seconds,
            )
            < 0
        ):
            raise ValueError("retry delays must be non-negative")


class CumulativeRequestBudget:
    """In-memory budget retained for isolated tests; production uses the persistent ledger."""

    def __init__(self, maximum_attempts: int, historical_attempts: int = 0) -> None:
        if maximum_attempts < 0 or historical_attempts < 0:
            raise ValueError("request-attempt counts must be non-negative")
        if historical_attempts > maximum_attempts:
            raise RequestBudgetExceeded(
                f"LiteratureExplorer API-attempt budget already exceeded "
                f"({historical_attempts}/{maximum_attempts})"
            )
        self.maximum_attempts = maximum_attempts
        self.historical_attempts = historical_attempts
        self._new_attempts = 0
        self._lock = threading.Lock()

    @property
    def new_attempts(self) -> int:
        with self._lock:
            return self._new_attempts

    @property
    def used(self) -> int:
        return self.historical_attempts + self.new_attempts

    def consume(self) -> int:
        with self._lock:
            cumulative = self.historical_attempts + self._new_attempts
            if cumulative >= self.maximum_attempts:
                raise RequestBudgetExceeded(
                    f"LiteratureExplorer API-attempt budget exhausted "
                    f"({cumulative}/{self.maximum_attempts})"
                )
            self._new_attempts += 1
            return cumulative + 1


class PersistentRequestBudget:
    """Cross-process, fail-closed target-attempt accounting independent of experiment output."""

    def __init__(
        self,
        path: Path,
        maximum_attempts: int = GLOBAL_REQUEST_CAP,
        *,
        expected_historical_attempts: int = APPROVED_HISTORICAL_ATTEMPTS,
        expected_journal_sha256: str = APPROVED_HISTORICAL_SHA256,
    ) -> None:
        if not 0 <= maximum_attempts <= GLOBAL_REQUEST_CAP:
            raise ValueError(f"maximum_attempts must be between 0 and {GLOBAL_REQUEST_CAP}")
        self.path = path.absolute()
        self.expected_historical_attempts = expected_historical_attempts
        self.expected_journal_sha256 = expected_journal_sha256
        self.maximum_attempts = maximum_attempts
        self._new_attempts = 0
        self._lock = threading.Lock()
        # Merely constructing a budget must never silently initialize/reset it.
        self._read_state()

    @classmethod
    def initialize(
        cls,
        path: Path,
        historical_journal: Path,
        *,
        expected_journal_sha256: str,
        expected_historical_attempts: int = APPROVED_HISTORICAL_ATTEMPTS,
        global_cap: int = GLOBAL_REQUEST_CAP,
    ) -> PersistentRequestBudget:
        if global_cap != GLOBAL_REQUEST_CAP:
            raise ValueError(f"The project-wide cap is fixed at {GLOBAL_REQUEST_CAP}")
        if historical_journal.is_symlink() or not historical_journal.is_file():
            raise AttemptLedgerError("Approved historical attempt journal is missing or unsafe")
        data = historical_journal.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected_journal_sha256:
            raise AttemptLedgerError("Approved historical attempt journal fingerprint mismatch")
        try:
            rows = [json.loads(line) for line in data.decode().split("\n") if line.strip()]
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AttemptLedgerError("Approved historical attempt journal is corrupt") from error
        if any(not isinstance(row, dict) for row in rows):
            raise AttemptLedgerError("Approved historical attempt journal is corrupt")
        attempts = sum(row.get("event_kind") == "http_attempt_started" for row in rows)
        if attempts != expected_historical_attempts:
            raise AttemptLedgerError("Approved historical attempt count mismatch")
        path = path.absolute()
        if path.resolve() == DEFAULT_ATTEMPT_LEDGER.resolve() and (
            expected_historical_attempts != APPROVED_HISTORICAL_ATTEMPTS
            or expected_journal_sha256 != APPROVED_HISTORICAL_SHA256
        ):
            raise AttemptLedgerError("Production initialization requires the approved journal")
        if path.is_symlink() or path.parent.is_symlink():
            raise AttemptLedgerError("Attempt ledger path is symlinked")
        path.parent.mkdir(parents=True, exist_ok=True)
        # A separate initialization lock distinguishes a new file from a truncated ledger.
        lock_path = path.with_name(path.name + ".initialize.lock")
        if lock_path.is_symlink():
            raise AttemptLedgerError("Attempt ledger initialization lock is symlinked")
        with lock_path.open("a+", encoding="utf-8") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            if path.exists() or path.is_symlink():
                return cls(
                    path,
                    global_cap,
                    expected_historical_attempts=expected_historical_attempts,
                    expected_journal_sha256=expected_journal_sha256,
                )
            record = {
                "event_kind": "historical_initialization",
                "global_cap": global_cap,
                "historical_attempts": attempts,
                "historical_journal_sha256": expected_journal_sha256,
                "schema_version": 1,
            }
            with path.open("x", encoding="utf-8") as ledger:
                fcntl.flock(ledger.fileno(), fcntl.LOCK_EX)
                ledger.write(json.dumps(record, sort_keys=True) + "\n")
                ledger.flush()
                os.fsync(ledger.fileno())
            path.chmod(0o600)
        return cls(
            path,
            global_cap,
            expected_historical_attempts=expected_historical_attempts,
            expected_journal_sha256=expected_journal_sha256,
        )

    def _validate_text(self, text: str) -> tuple[int, int]:
        try:
            rows = [json.loads(line) for line in text.split("\n") if line.strip()]
        except json.JSONDecodeError as error:
            raise AttemptLedgerError("Authoritative attempt ledger is corrupt") from error
        if (
            not rows
            or any(not isinstance(row, dict) for row in rows)
            or rows[0].get("event_kind") != "historical_initialization"
        ):
            raise AttemptLedgerError("Authoritative attempt ledger is not initialized")
        first = rows[0]
        historical = first.get("historical_attempts")
        cap = first.get("global_cap")
        if (
            type(historical) is not int
            or historical != self.expected_historical_attempts
            or historical < 0
            or cap != GLOBAL_REQUEST_CAP
            or historical > GLOBAL_REQUEST_CAP
            or first.get("schema_version") != 1
            or first.get("historical_journal_sha256") != self.expected_journal_sha256
            or not re.fullmatch(r"[0-9a-f]{64}", str(first.get("historical_journal_sha256")))
        ):
            raise AttemptLedgerError("Authoritative attempt ledger header is inconsistent")
        expected = historical + 1
        seen_ids = set()
        for row in rows[1:]:
            if (
                row.get("event_kind") != "http_attempt_reserved"
                or type(row.get("cumulative_attempt_number")) is not int
                or row.get("cumulative_attempt_number") != expected
                or not isinstance(row.get("attempt_id"), str)
                or not row["attempt_id"]
                or row["attempt_id"] in seen_ids
                or expected > GLOBAL_REQUEST_CAP
            ):
                raise AttemptLedgerError("Authoritative attempt ledger sequence is inconsistent")
            seen_ids.add(row["attempt_id"])
            expected += 1
        return historical, expected - 1

    def _read_state(self) -> tuple[int, int]:
        if (
            self.path.is_symlink()
            or self.path.parent.is_symlink()
            or not self.path.is_file()
        ):
            raise AttemptLedgerError("Authoritative attempt ledger is missing or unsafe")
        try:
            with self.path.open(encoding="utf-8") as ledger:
                fcntl.flock(ledger.fileno(), fcntl.LOCK_SH)
                text = ledger.read()
                state = self._validate_text(text)
                fcntl.flock(ledger.fileno(), fcntl.LOCK_UN)
                return state
        except (OSError, UnicodeDecodeError) as error:
            raise AttemptLedgerError(
                "Authoritative attempt ledger cannot be read safely"
            ) from error

    @property
    def historical_attempts(self) -> int:
        return self._read_state()[0]

    @property
    def used(self) -> int:
        return self._read_state()[1]

    @property
    def new_attempts(self) -> int:
        with self._lock:
            return self._new_attempts

    def consume(self, *, attempt_id: str | None = None) -> int:
        attempt_id = attempt_id or uuid.uuid4().hex
        if self.path.is_symlink() or self.path.parent.is_symlink():
            raise AttemptLedgerError("Authoritative attempt ledger is unsafe")
        try:
            with self.path.open("r+", encoding="utf-8") as ledger:
                fcntl.flock(ledger.fileno(), fcntl.LOCK_EX)
                text = ledger.read()
                _, used = self._validate_text(text)
                if any(
                    json.loads(line).get("attempt_id") == attempt_id
                    for line in text.split("\n")
                    if line.strip()
                ):
                    raise AttemptLedgerError("Attempt ID is already reserved")
                effective_cap = min(self.maximum_attempts, GLOBAL_REQUEST_CAP)
                if used >= effective_cap:
                    raise RequestBudgetExceeded(
                        f"LiteratureExplorer API-attempt budget exhausted ({used}/{effective_cap})"
                    )
                cumulative = used + 1
                ledger.seek(0, os.SEEK_END)
                ledger.write(
                    json.dumps(
                        {
                            "attempt_id": attempt_id,
                            "cumulative_attempt_number": cumulative,
                            "event_kind": "http_attempt_reserved",
                        },
                        sort_keys=True,
                    )
                    + "\n"
                )
                ledger.flush()
                os.fsync(ledger.fileno())
                fcntl.flock(ledger.fileno(), fcntl.LOCK_UN)
        except RequestBudgetExceeded:
            raise
        except (OSError, UnicodeDecodeError, AttemptLedgerError) as error:
            raise AttemptLedgerError("Authoritative attempt ledger update failed closed") from error
        with self._lock:
            self._new_attempts += 1
        return cumulative


class RequestEventJournal:
    """Append-only target-system HTTP-boundary journal; never used for Lehmus calls."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def record(self, event: Mapping[str, Any]) -> None:
        forbidden = {"authorization", "headers", "api_key", "base_url", "url"}
        safe = {key: value for key, value in event.items() if key.casefold() not in forbidden}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self.path.open("a", encoding="utf-8") as output:
            output.write(json.dumps(safe, ensure_ascii=False, sort_keys=True) + "\n")
            output.flush()
            os.fsync(output.fileno())


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    records: list[dict[str, Any]] = []
    # JSONL records are separated by physical LF bytes.  str.splitlines() also treats
    # embedded U+2028 characters as record boundaries and corrupts otherwise valid JSON.
    with path.open(encoding="utf-8", newline="") as source:
        for line in source:
            line = line.removesuffix("\n").removesuffix("\r")
            if not line.strip():
                continue
            value = json.loads(line)
            if isinstance(value, dict):
                records.append(value)
    return records


def count_historical_attempts(path: Path) -> int:
    """Count each journaled actual attempt once, tolerating an interrupted final attempt."""
    return sum(row.get("event_kind") == "http_attempt_started" for row in load_jsonl(path))


class ResponseCache:
    def __init__(self, directory: Path) -> None:
        self.directory = directory.resolve()

    @staticmethod
    def key(
        dataset_fingerprint: str,
        endpoint: str,
        question: str,
        payload: Mapping[str, Any],
        *,
        experiment_id: str | None = None,
        logical_test_case_id: str | None = None,
        trial_id: str | None = None,
        target_service_identity: str | None = None,
    ) -> str:
        if experiment_id is None and logical_test_case_id is None and trial_id is None:
            # Preserve the exact legacy identity for frozen Phase 2 compatibility.
            identity = {
                "dataset_fingerprint": dataset_fingerprint,
                "endpoint": endpoint,
                "question": question,
                "request_payload": payload,
            }
        else:
            required = {
                "experiment_id": experiment_id,
                "logical_test_case_id": logical_test_case_id,
                "trial_id": trial_id,
                "target_service_identity": target_service_identity,
            }
            if any(not isinstance(value, str) or not value.strip() for value in required.values()):
                raise ValueError("Experiment, test-case, trial, and target identities are required")
            identity = {
                **required,
                "endpoint": endpoint,
                "input_fingerprint": dataset_fingerprint,
                "request_payload_sha256": hashlib.sha256(
                    json.dumps(
                        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                    ).encode()
                ).hexdigest(),
            }
        encoded = json.dumps(
            identity, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def load(self, key: str) -> dict[str, Any] | None:
        path = self.directory / f"{key}.json"
        if not path.is_file() or path.is_symlink():
            return None
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if isinstance(value, dict):
            # Revalidate cached application success, including legacy checkpoints.
            if (
                value.get("application_success") in (True, None)
                and value.get("http_success") is True
            ):
                endpoint = value.get("endpoint")
                body = value.get("raw_body_text")
                if (
                    isinstance(endpoint, str)
                    and endpoint in ENDPOINT_PATHS
                    and isinstance(body, str)
                ):
                    validation = _application_validation(endpoint, body)
                    if validation["application_success"] is True:
                        return {**value, **validation}
        return None

    def store(self, key: str, value: Mapping[str, Any]) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        target = self.directory / f"{key}.json"
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=self.directory,
            prefix=f".{key}.",
            suffix=".tmp",
            delete=False,
        ) as output:
            temporary = Path(output.name)
            json.dump(value, output, ensure_ascii=False, indent=2, sort_keys=True)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        temporary.chmod(0o600)
        temporary.replace(target)


@dataclass(frozen=True)
class EndpointResponse:
    endpoint: str
    question_id: str
    cache_key: str
    cache_hit: bool
    attempts: int
    http_success: bool
    status_code: int | None
    raw_body_text: str | None
    raw_body_base64: str | None
    latency_seconds: float | None
    logical_elapsed_seconds: float
    raw_response_record_id: str | None
    error_type: str | None = None
    error_message: str | None = None
    transport_success: bool = True
    json_decode_success: bool = False
    schema_valid: bool = False
    meaningful_content: bool = False
    application_success: bool | None = None
    queue_wait_seconds: float = 0.0
    retry_backoff_seconds: float = 0.0

    def to_cache_record(self) -> dict[str, Any]:
        value = asdict(self)
        value["cache_hit"] = False
        return value


RawRecorder = Callable[[Mapping[str, Any]], None]
Sleep = Callable[[float], Awaitable[Any]]


def valid_context_chunk(chunk: Any) -> bool:
    if isinstance(chunk, str):
        return True
    if not isinstance(chunk, dict):
        return False
    fields = [chunk[name] for name in CONTEXT_TEXT_FIELDS if name in chunk]
    return bool(fields) and all(isinstance(value, str) for value in fields)


def valid_generation_contexts(contexts: Any) -> bool:
    return isinstance(contexts, list) and all(valid_context_chunk(chunk) for chunk in contexts)


def _application_validation(endpoint: str, body: str) -> dict[str, bool | str | None]:
    result: dict[str, bool | str | None] = {
        "json_decode_success": False,
        "schema_valid": False,
        "meaningful_content": False,
        "application_success": False,
        "application_error": None,
    }
    try:
        value = json.loads(body)
    except json.JSONDecodeError:
        result["application_error"] = "Malformed JSON response"
        return result
    result["json_decode_success"] = True
    if isinstance(value, dict) and value.get("error") not in (None, {}, []):
        result["application_error"] = "Application error object returned"
        return result
    if endpoint == "generation":
        if not isinstance(value, dict):
            result["application_error"] = "Generation response root is not an object"
            return result
        choices = value.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            result["application_error"] = "Missing choices[0] object"
            return result
        message = choices[0].get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            result["application_error"] = "Missing choices[0].message.content string"
            return result
        for location in (message, choices[0], value):
            for name in GENERATION_CONTEXT_FIELDS:
                if name in location and not valid_generation_contexts(location[name]):
                    result["application_error"] = "Invalid generation context structure"
                    return result
        result["schema_valid"] = True
        if not message["content"].strip():
            result["application_error"] = "Generation content is empty"
            return result
        result["meaningful_content"] = True
    elif endpoint == "retrieval":
        chunks: Any = value
        if isinstance(value, dict):
            chunks = next(
                (
                    value[name]
                    for name in ("contexts", "context", "chunks", "results", "documents", "data")
                    if name in value
                ),
                None,
            )
        if isinstance(chunks, str):
            chunks = [chunks]
        if not isinstance(chunks, list):
            result["application_error"] = "Retrieval chunk container is not a list"
            return result
        for chunk in chunks:
            if not valid_context_chunk(chunk):
                result["application_error"] = "Invalid retrieval context text type"
                return result
        result["schema_valid"] = True
        # A structurally valid empty retrieval is a meaningful application result.
        result["meaningful_content"] = True
    else:
        raise ValueError(f"Unsupported LiteratureExplorer endpoint: {endpoint}")
    result["application_success"] = True
    return result


def request_payload(endpoint: str, question: str) -> dict[str, Any]:
    if endpoint == "generation":
        return {"messages": [{"role": "user", "content": question}]}
    if endpoint == "retrieval":
        return {"query": question}
    raise ValueError(f"Unsupported LiteratureExplorer endpoint: {endpoint}")


def _endpoint_url(base_url: str, endpoint: str) -> str:
    """Append exactly one /v1 segment without exposing the result outside this module."""
    path = ENDPOINT_PATHS.get(endpoint)
    if path is None:
        raise ValueError(f"Unsupported LiteratureExplorer endpoint: {endpoint}")
    parts = urlsplit(base_url)
    base_path = parts.path.rstrip("/")
    if base_path.endswith("/v1"):
        full_path = f"{base_path}/{path}"
    else:
        full_path = f"{base_path}/v1/{path}"
    return urlunsplit((parts.scheme, parts.netloc, full_path, "", ""))


def _utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _retry_after_seconds(value: str | None, now: datetime | None = None) -> float | None:
    if not value:
        return None
    try:
        seconds = float(value.strip())
        return max(0.0, seconds)
    except ValueError:
        try:
            moment = parsedate_to_datetime(value)
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=UTC)
            return max(0.0, (moment - (now or datetime.now(UTC))).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None


class LiteratureExplorerClient:
    """One reusable AsyncClient with application retries, a shared budget and concurrency cap."""

    def __init__(
        self,
        settings: RAGSettings,
        cache: ResponseCache,
        budget: CumulativeRequestBudget | PersistentRequestBudget,
        *,
        dataset_fingerprint: str,
        maximum_concurrent_requests: int = 2,
        timeout_seconds: float = 60.0,
        retry_policy: RetryPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Sleep = asyncio.sleep,
        event_journal: RequestEventJournal | None = None,
        raw_recorder: RawRecorder | None = None,
        experiment_id: str | None = None,
        trial_id: str | None = None,
        target_service_identity: str | None = None,
    ) -> None:
        if maximum_concurrent_requests not in {1, 2}:
            raise ValueError("maximum_concurrent_requests must be 1 or 2")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if not isinstance(transport, httpx.MockTransport) and (
            not isinstance(budget, PersistentRequestBudget)
            or budget.path != DEFAULT_ATTEMPT_LEDGER.absolute()
            or budget.expected_historical_attempts != APPROVED_HISTORICAL_ATTEMPTS
            or budget.expected_journal_sha256 != APPROVED_HISTORICAL_SHA256
        ):
            raise AttemptLedgerError("Live requests require the pinned authoritative attempt ledger")
        self.settings = settings
        self.cache = cache
        self.budget = budget
        self.dataset_fingerprint = dataset_fingerprint
        self.timeout_seconds = timeout_seconds
        self.retry_policy = retry_policy or RetryPolicy()
        self.transport = transport
        self.sleep = sleep
        self.event_journal = event_journal
        self.raw_recorder = raw_recorder
        self.experiment_id = experiment_id
        self.trial_id = trial_id
        self.target_service_identity = target_service_identity or settings.service_identity
        if (experiment_id is None) != (trial_id is None):
            raise ValueError("experiment_id and trial_id must be provided together")
        self._semaphore = asyncio.Semaphore(maximum_concurrent_requests)
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> LiteratureExplorerClient:
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds),
            transport=self.transport,
            follow_redirects=False,
            headers={
                "Authorization": f"Bearer {self.settings.api_key}",
                "Content-Type": "application/json",
            },
        )
        return self

    async def __aexit__(self, *args: object) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _record_event(self, event: Mapping[str, Any]) -> None:
        if self.event_journal is not None:
            self.event_journal.record(event)

    def _record_raw(self, record: Mapping[str, Any]) -> None:
        if self.raw_recorder is not None:
            self.raw_recorder(record)

    @contextlib.asynccontextmanager
    async def _global_dispatch_slot(self) -> AsyncIterator[None]:
        """Use two cross-process lock slots when backed by the authoritative ledger."""
        if not isinstance(self.budget, PersistentRequestBudget):
            yield
            return
        slot_directory = self.budget.path.parent / ".literatureexplorer_dispatch_slots"
        slot_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        handle = None
        while handle is None:
            for number in range(2):
                candidate = (slot_directory / f"slot-{number}.lock").open("a+")
                try:
                    fcntl.flock(candidate.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    candidate.close()
                else:
                    handle = candidate
                    break
            if handle is None:
                await asyncio.sleep(0.01)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            handle.close()

    def _consume_budget(self, attempt_id: str) -> int:
        if isinstance(self.budget, PersistentRequestBudget):
            return self.budget.consume(attempt_id=attempt_id)
        return self.budget.consume()

    async def request(
        self,
        *,
        endpoint: str,
        question_id: str,
        question: str,
        use_cache: bool = True,
        logical_test_case_id: str | None = None,
    ) -> EndpointResponse:
        if self._client is None:
            raise RuntimeError("LiteratureExplorerClient must be used as an async context manager")
        payload = request_payload(endpoint, question)
        cache_key = self.cache.key(
            self.dataset_fingerprint,
            endpoint,
            question,
            payload,
            experiment_id=self.experiment_id,
            logical_test_case_id=(logical_test_case_id or question_id)
            if self.experiment_id is not None
            else None,
            trial_id=self.trial_id,
            target_service_identity=self.target_service_identity
            if self.experiment_id is not None
            else None,
        )
        if use_cache:
            cached = self.cache.load(cache_key)
            if cached is not None:
                allowed = {field.name for field in EndpointResponse.__dataclass_fields__.values()}
                values = {key: value for key, value in cached.items() if key in allowed}
                values["cache_hit"] = True
                values["attempts"] = 0
                values["latency_seconds"] = None
                values["logical_elapsed_seconds"] = 0.0
                values["queue_wait_seconds"] = 0.0
                values["retry_backoff_seconds"] = 0.0
                self._record_event(
                    {
                        "event_kind": "cache_hit",
                        "question_id": question_id,
                        "endpoint": endpoint,
                        "cache_key": cache_key,
                        "raw_response_record_id": values.get("raw_response_record_id"),
                        "experiment_id": self.experiment_id,
                        "logical_test_case_id": logical_test_case_id or question_id,
                        "trial_id": self.trial_id,
                        "target_service_identity": self.target_service_identity,
                    }
                )
                return EndpointResponse(**values)

        logical_started = time.monotonic()
        consecutive_connection_failures = 0
        total_queue_wait = 0.0
        total_backoff = 0.0
        for retry_index in range(self.retry_policy.maximum_retries + 1):
            event_id = uuid.uuid4().hex
            raw_record_id = uuid.uuid4().hex
            queue_started = time.monotonic()
            common = {
                "event_id": event_id,
                "raw_response_record_id": raw_record_id,
                "question_id": question_id,
                "endpoint": endpoint,
                "cache_key": cache_key,
                "retry_index": retry_index,
                "experiment_id": self.experiment_id,
                "logical_test_case_id": logical_test_case_id or question_id,
                "trial_id": self.trial_id,
                "target_service_identity": self.target_service_identity,
                "request_payload_sha256": hashlib.sha256(
                    json.dumps(
                        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                    ).encode("utf-8")
                ).hexdigest(),
            }
            active_attempt = False
            attempt_completed = False
            try:
                async with self._semaphore:
                    async with self._global_dispatch_slot():
                        queue_wait = time.monotonic() - queue_started
                        total_queue_wait += queue_wait
                        cumulative = self._consume_budget(event_id)
                        started_at = _utc_now()
                        attempt_started = time.monotonic()
                        active_attempt = True
                        self._record_event(
                            {
                                **common,
                                "event_kind": "http_attempt_started",
                                "request_started_at": started_at,
                                "cumulative_attempt_number": cumulative,
                                "queue_wait_seconds": queue_wait,
                            }
                        )
                        response = await self._client.post(
                            _endpoint_url(self.settings.base_url, endpoint), json=payload
                        )
                finished_at = _utc_now()
                latency = time.monotonic() - attempt_started
                raw_bytes = response.content
                raw_text = response.text
                status_code = response.status_code
                response_metadata = {
                    "content_type": response.headers.get("content-type"),
                    "request_id": response.headers.get("x-request-id")
                    or response.headers.get("request-id"),
                    "retry_after": response.headers.get("retry-after"),
                }
                validation = _application_validation(endpoint, raw_text)
                raw_record = {
                    "record_id": raw_record_id,
                    "question_id": question_id,
                    "endpoint": endpoint,
                    "cache_key": cache_key,
                    "retry_index": retry_index,
                    "request": {
                        "method": "POST",
                        "route": f"/v1/{ENDPOINT_PATHS[endpoint]}",
                        "payload": payload,
                        "started_at": started_at,
                        "finished_at": finished_at,
                    },
                    "response": {
                        "status_code": status_code,
                        "body_text": raw_text,
                        "body_base64": base64.b64encode(raw_bytes).decode("ascii"),
                        "metadata": response_metadata,
                    },
                    "latency_seconds": latency,
                    "queue_wait_seconds": queue_wait,
                    "transport_error_type": None,
                    "application_validation": validation,
                    "provenance": {
                        "experiment_id": self.experiment_id,
                        "logical_test_case_id": logical_test_case_id or question_id,
                        "trial_id": self.trial_id,
                        "target_service_identity": self.target_service_identity,
                    },
                }
                self._record_raw(raw_record)
                self._record_event(
                    {
                        **common,
                        "event_kind": "http_attempt_finished",
                        "request_started_at": started_at,
                        "request_finished_at": finished_at,
                        "latency_seconds": latency,
                        "queue_wait_seconds": queue_wait,
                        "status_code": status_code,
                        "request_id": response_metadata["request_id"],
                    }
                )
                attempt_completed = True
                attempts = retry_index + 1
                result = EndpointResponse(
                    endpoint=endpoint,
                    question_id=question_id,
                    cache_key=cache_key,
                    cache_hit=False,
                    attempts=attempts,
                    http_success=200 <= status_code < 300,
                    status_code=status_code,
                    raw_body_text=raw_text,
                    raw_body_base64=raw_record["response"]["body_base64"],
                    latency_seconds=latency,
                    logical_elapsed_seconds=time.monotonic() - logical_started,
                    raw_response_record_id=raw_record_id,
                    error_type=None if 200 <= status_code < 300 else "HTTPStatusError",
                    error_message=(
                        None
                        if 200 <= status_code < 300
                        else f"LiteratureExplorer returned HTTP status {status_code}"
                    ),
                    transport_success=True,
                    json_decode_success=bool(validation["json_decode_success"]),
                    schema_valid=bool(validation["schema_valid"]),
                    meaningful_content=bool(validation["meaningful_content"]),
                    application_success=(
                        200 <= status_code < 300 and bool(validation["application_success"])
                    ),
                    queue_wait_seconds=total_queue_wait,
                    retry_backoff_seconds=total_backoff,
                )
                if status_code in {401, 403}:
                    raise AuthenticationFailure("LiteratureExplorer authentication was rejected")
                if result.application_success:
                    self.cache.store(cache_key, result.to_cache_record())
                    return result
                if result.http_success:
                    return replace(
                        result,
                        error_type="ApplicationResponseError",
                        error_message=str(validation["application_error"]),
                    )
                if status_code not in TRANSIENT_STATUS_CODES:
                    return result
                if retry_index >= self.retry_policy.maximum_retries:
                    return result
                retry_after = _retry_after_seconds(response.headers.get("retry-after"))
                if (
                    retry_after is not None
                    and retry_after > self.retry_policy.maximum_server_delay_seconds
                ):
                    return replace(
                        result,
                        error_type="RetryDelayExceeded",
                        error_message="Server retry delay exceeds the configured waiting threshold",
                    )
                # The local backoff cap must never shorten the server's requested delay.
                delay = max(
                    min(
                        self.retry_policy.initial_delay_seconds * (2**retry_index),
                        self.retry_policy.maximum_delay_seconds,
                    ),
                    retry_after or 0.0,
                ) + random.uniform(0.0, self.retry_policy.jitter_seconds)
                total_backoff += delay
                await self.sleep(delay)
            except AuthenticationFailure:
                raise
            except RequestBudgetExceeded:
                raise
            except httpx.TransportError as error:
                finished_at = _utc_now()
                latency = time.monotonic() - attempt_started
                consecutive_connection_failures += 1
                error_type = type(error).__name__
                self._record_raw(
                    {
                        "record_id": raw_record_id,
                        "question_id": question_id,
                        "endpoint": endpoint,
                        "cache_key": cache_key,
                        "retry_index": retry_index,
                        "request": {
                            "method": "POST",
                            "route": f"/v1/{ENDPOINT_PATHS[endpoint]}",
                            "payload": payload,
                            "started_at": started_at,
                            "finished_at": finished_at,
                        },
                        "response": None,
                        "latency_seconds": latency,
                        "queue_wait_seconds": queue_wait,
                        "transport_error_type": error_type,
                    }
                )
                self._record_event(
                    {
                        **common,
                        "event_kind": "http_attempt_finished",
                        "request_started_at": started_at,
                        "request_finished_at": finished_at,
                        "latency_seconds": latency,
                        "queue_wait_seconds": queue_wait,
                        "status": "transport_failure",
                        "error_type": error_type,
                    }
                )
                if (
                    retry_index >= self.retry_policy.maximum_retries
                    or consecutive_connection_failures
                    >= self.retry_policy.maximum_consecutive_connection_failures
                ):
                    raise ConnectivityFailure(
                        "Repeated LiteratureExplorer connection failures; collection stopped"
                    ) from error
                delay = min(
                    self.retry_policy.initial_delay_seconds * (2**retry_index),
                    self.retry_policy.maximum_delay_seconds,
                ) + random.uniform(0.0, self.retry_policy.jitter_seconds)
                total_backoff += delay
                try:
                    await self.sleep(delay)
                except asyncio.CancelledError:
                    self._record_event(
                        {**common, "event_kind": "request_cancelled_during_backoff"}
                    )
                    raise
            except asyncio.CancelledError:
                if not active_attempt or attempt_completed:
                    kind = (
                        "request_cancelled_during_backoff"
                        if attempt_completed
                        else "request_cancelled_before_dispatch"
                    )
                    self._record_event({**common, "event_kind": kind})
                    raise
                finished_at = _utc_now()
                latency = time.monotonic() - attempt_started
                self._record_raw(
                    {
                        "record_id": raw_record_id,
                        "question_id": question_id,
                        "endpoint": endpoint,
                        "cache_key": cache_key,
                        "retry_index": retry_index,
                        "request": {
                            "method": "POST",
                            "route": f"/v1/{ENDPOINT_PATHS[endpoint]}",
                            "payload": payload,
                            "started_at": started_at,
                            "finished_at": finished_at,
                        },
                        "response": None,
                        "latency_seconds": latency,
                        "queue_wait_seconds": queue_wait,
                        "transport_error_type": "CancelledError",
                    }
                )
                self._record_event(
                    {
                        **common,
                        "event_kind": "http_attempt_finished",
                        "request_started_at": started_at,
                        "request_finished_at": finished_at,
                        "latency_seconds": latency,
                        "queue_wait_seconds": queue_wait,
                        "status": "interrupted",
                        "error_type": "CancelledError",
                    }
                )
                raise
        raise AssertionError("unreachable retry loop exit")
