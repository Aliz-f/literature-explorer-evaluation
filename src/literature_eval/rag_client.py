"""Bounded, cached client for the two authorized LiteratureExplorer endpoints."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import random
import re
import tempfile
import threading
import time
import uuid
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from literature_eval.config import RAGSettings

TRANSIENT_STATUS_CODES = frozenset({408, 425, 429, 500, 502, 503, 504})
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

    def __post_init__(self) -> None:
        if self.maximum_retries < 0:
            raise ValueError("maximum_retries must be non-negative")
        if self.maximum_consecutive_connection_failures < 1:
            raise ValueError("maximum_consecutive_connection_failures must be positive")
        if min(self.initial_delay_seconds, self.maximum_delay_seconds, self.jitter_seconds) < 0:
            raise ValueError("retry delays must be non-negative")


class CumulativeRequestBudget:
    """Thread-safe cumulative budget initialized with journaled historical attempts."""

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
    ) -> str:
        identity = {
            "dataset_fingerprint": dataset_fingerprint,
            "endpoint": endpoint,
            "question": question,
            "request_payload": payload,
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
        if isinstance(value, dict) and value.get("http_success") is True:
            return value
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

    def to_cache_record(self) -> dict[str, Any]:
        value = asdict(self)
        value["cache_hit"] = False
        return value


RawRecorder = Callable[[Mapping[str, Any]], None]
Sleep = Callable[[float], Awaitable[Any]]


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
        budget: CumulativeRequestBudget,
        *,
        dataset_fingerprint: str,
        maximum_concurrent_requests: int = 2,
        timeout_seconds: float = 60.0,
        retry_policy: RetryPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Sleep = asyncio.sleep,
        event_journal: RequestEventJournal | None = None,
        raw_recorder: RawRecorder | None = None,
    ) -> None:
        if maximum_concurrent_requests not in {1, 2}:
            raise ValueError("maximum_concurrent_requests must be 1 or 2")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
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

    async def request(
        self,
        *,
        endpoint: str,
        question_id: str,
        question: str,
        use_cache: bool = True,
    ) -> EndpointResponse:
        if self._client is None:
            raise RuntimeError("LiteratureExplorerClient must be used as an async context manager")
        payload = request_payload(endpoint, question)
        cache_key = self.cache.key(self.dataset_fingerprint, endpoint, question, payload)
        if use_cache:
            cached = self.cache.load(cache_key)
            if cached is not None:
                allowed = {field.name for field in EndpointResponse.__dataclass_fields__.values()}
                values = {key: value for key, value in cached.items() if key in allowed}
                values["cache_hit"] = True
                values["attempts"] = 0
                values["logical_elapsed_seconds"] = 0.0
                return EndpointResponse(**values)

        logical_started = time.monotonic()
        consecutive_connection_failures = 0
        for retry_index in range(self.retry_policy.maximum_retries + 1):
            self.budget.consume()
            event_id = uuid.uuid4().hex
            raw_record_id = uuid.uuid4().hex
            started_at = _utc_now()
            attempt_started = time.monotonic()
            common = {
                "event_id": event_id,
                "raw_response_record_id": raw_record_id,
                "question_id": question_id,
                "endpoint": endpoint,
                "cache_key": cache_key,
                "retry_index": retry_index,
                "request_payload_sha256": hashlib.sha256(
                    json.dumps(
                        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                    ).encode("utf-8")
                ).hexdigest(),
            }
            self._record_event(
                {
                    **common,
                    "event_kind": "http_attempt_started",
                    "request_started_at": started_at,
                    "cumulative_attempt_number": self.budget.used,
                }
            )
            try:
                async with self._semaphore:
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
                    "transport_error_type": None,
                }
                self._record_raw(raw_record)
                self._record_event(
                    {
                        **common,
                        "event_kind": "http_attempt_finished",
                        "request_started_at": started_at,
                        "request_finished_at": finished_at,
                        "latency_seconds": latency,
                        "status_code": status_code,
                        "request_id": response_metadata["request_id"],
                    }
                )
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
                )
                if status_code in {401, 403}:
                    raise AuthenticationFailure("LiteratureExplorer authentication was rejected")
                if result.http_success:
                    self.cache.store(cache_key, result.to_cache_record())
                    return result
                if status_code not in TRANSIENT_STATUS_CODES:
                    return result
                if retry_index >= self.retry_policy.maximum_retries:
                    return result
                retry_after = _retry_after_seconds(response.headers.get("retry-after"))
                # The local backoff cap must never shorten the server's requested delay.
                delay = max(
                    min(
                        self.retry_policy.initial_delay_seconds * (2**retry_index),
                        self.retry_policy.maximum_delay_seconds,
                    ),
                    retry_after or 0.0,
                ) + random.uniform(0.0, self.retry_policy.jitter_seconds)
                await self.sleep(delay)
            except AuthenticationFailure:
                raise
            except RequestBudgetExceeded:
                raise
            except (httpx.TimeoutException, httpx.NetworkError) as error:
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
                await self.sleep(delay)
        raise AssertionError("unreachable retry loop exit")
