"""Bounded, cached OpenAI-compatible client for the authorized Lehmus service."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import random
import re
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from literature_eval.config import LehmusSettings


class LehmusError(RuntimeError):
    """Base error that contains no credential or private endpoint data."""


class RequestBudgetExceeded(LehmusError):
    pass


class AuthenticationFailure(LehmusError):
    pass


class PermanentRequestFailure(LehmusError):
    pass


class TransientRequestFailure(LehmusError):
    pass


class StructuredOutputError(LehmusError):
    pass


@dataclass(frozen=True)
class RetryPolicy:
    maximum_retries: int = 2
    initial_delay_seconds: float = 3.0
    maximum_delay_seconds: float = 20.0
    jitter_seconds: float = 0.25

    def __post_init__(self) -> None:
        if self.maximum_retries < 0:
            raise ValueError("maximum_retries must be non-negative")
        if min(self.initial_delay_seconds, self.maximum_delay_seconds, self.jitter_seconds) < 0:
            raise ValueError("retry delays must be non-negative")


class RequestBudget:
    def __init__(self, maximum_attempts: int) -> None:
        if maximum_attempts < 0:
            raise ValueError("maximum_attempts must be non-negative")
        self.maximum_attempts = maximum_attempts
        self._used = 0
        self._lock = threading.Lock()

    @property
    def used(self) -> int:
        with self._lock:
            return self._used

    def consume(self) -> int:
        with self._lock:
            if self._used >= self.maximum_attempts:
                raise RequestBudgetExceeded(
                    f"Lehmus API-attempt budget exhausted ({self._used}/{self.maximum_attempts})"
                )
            self._used += 1
            return self._used


class RequestEventJournal:
    """Append-only, credential-free HTTP-boundary accounting that survives restarts."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def record(self, event: Mapping[str, Any]) -> None:
        safe = {
            key: value
            for key, value in event.items()
            if key.casefold() not in {"authorization", "headers", "api_key"}
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self.path.open("a", encoding="utf-8") as output:
            output.write(json.dumps(safe, ensure_ascii=False, sort_keys=True) + "\n")
            output.flush()
            os.fsync(output.fileno())


@dataclass(frozen=True)
class CompletionResult:
    content: str
    model: str
    usage: dict[str, int]
    cache_key: str
    cache_hit: bool
    attempts: int
    elapsed_seconds: float
    finish_reason: str | None


def redact_secrets(text: str, secrets: tuple[str, ...]) -> str:
    result = text
    for secret in secrets:
        if secret:
            result = result.replace(secret, "[REDACTED]")
    result = re.sub(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,}]+", r"\1[REDACTED]", result)
    result = re.sub(r"(?i)(api[_-]?key\s*[:=]\s*)[^\s,}]+", r"\1[REDACTED]", result)
    return result


def parse_structured_json(content: str) -> dict[str, Any]:
    """Parse one JSON object, tolerating a single Markdown JSON fence."""
    candidate = content.strip()
    fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", candidate, flags=re.DOTALL | re.I)
    if fence:
        candidate = fence.group(1)
    try:
        value = json.loads(candidate)
    except json.JSONDecodeError as error:
        raise StructuredOutputError(
            f"Model response is not valid JSON at line {error.lineno}, column {error.colno}"
        ) from error
    if not isinstance(value, dict):
        raise StructuredOutputError("Model response must be a JSON object")
    return value


class ResponseCache:
    def __init__(self, directory: Path) -> None:
        self.directory = directory.resolve()

    @staticmethod
    def key(payload: Mapping[str, Any], provenance: Mapping[str, Any]) -> str:
        encoded = json.dumps(
            {"payload": payload, "provenance": provenance},
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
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
        return value if isinstance(value, dict) else None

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
        temporary.chmod(0o600)
        temporary.replace(target)


class LehmusClient:
    """Application-retried HTTP client; transport retries are deliberately disabled."""

    def __init__(
        self,
        settings: LehmusSettings,
        cache: ResponseCache,
        budget: RequestBudget,
        *,
        timeout_seconds: float = 90.0,
        retry_policy: RetryPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Any] = asyncio.sleep,
        event_journal: RequestEventJournal | None = None,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.settings = settings
        self.cache = cache
        self.budget = budget
        self.timeout_seconds = timeout_seconds
        self.retry_policy = retry_policy or RetryPolicy()
        self.transport = transport
        self.sleep = sleep
        self.event_journal = event_journal

    async def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        provenance: Mapping[str, Any],
        temperature: float = 0.1,
        max_tokens: int = 1800,
        native_json: bool = False,
    ) -> CompletionResult:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if native_json:
            payload["response_format"] = {"type": "json_object"}
        cache_key = self.cache.key(payload, provenance)
        cached = self.cache.load(cache_key)
        if cached is not None and cached.get("status") == "success":
            if self.event_journal is not None:
                self.event_journal.record(
                    {"event_kind": "cache_hit", "cache_key": cache_key, "model_requested": model}
                )
            return CompletionResult(
                content=str(cached["content"]),
                model=str(cached.get("model") or model),
                usage={},  # Cached responses consume no additional tokens.
                cache_key=cache_key,
                cache_hit=True,
                attempts=0,
                elapsed_seconds=0.0,
                finish_reason=cached.get("finish_reason"),
            )
        started = time.monotonic()
        attempts = 0
        last_error: LehmusError | None = None
        headers = {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(
            base_url=self.settings.base_url,
            timeout=self.timeout_seconds,
            transport=self.transport,
        ) as client:
            for retry_index in range(self.retry_policy.maximum_retries + 1):
                self.budget.consume()
                attempts += 1
                started_at = time.time()
                event_id = uuid.uuid4().hex
                if self.event_journal is not None:
                    self.event_journal.record(
                        {
                            "event_kind": "http_attempt_started",
                            "event_id": event_id,
                            "timestamp_utc": time.strftime(
                                "%Y-%m-%dT%H:%M:%SZ", time.gmtime(started_at)
                            ),
                            "cache_key": cache_key,
                            "logical_request_id": str(
                                provenance.get("logical_request_id", cache_key)
                            ),
                            "retry_index": retry_index,
                            "model_requested": model,
                        }
                    )
                try:
                    response = await client.post("chat/completions", headers=headers, json=payload)
                    if self.event_journal is not None:
                        self.event_journal.record(
                            {
                                "event_kind": "http_attempt_finished",
                                "event_id": event_id,
                                "timestamp_utc": time.strftime(
                                    "%Y-%m-%dT%H:%M:%SZ", time.gmtime(started_at)
                                ),
                                "cache_key": cache_key,
                                "logical_request_id": str(
                                    provenance.get("logical_request_id", cache_key)
                                ),
                                "retry_index": retry_index,
                                "model_requested": model,
                                "request_id": response.headers.get("x-request-id")
                                or response.headers.get("request-id"),
                                "status_code": response.status_code,
                            }
                        )
                    if response.status_code in {401, 403}:
                        raise AuthenticationFailure("Lehmus authentication was rejected")
                    if response.status_code in {408, 425, 429, 500, 502, 503, 504}:
                        raise TransientRequestFailure(
                            f"Lehmus transient HTTP status {response.status_code}"
                        )
                    if response.is_error:
                        raise PermanentRequestFailure(
                            f"Lehmus request failed with HTTP status {response.status_code}"
                        )
                    body = response.json()
                    choice = body["choices"][0]
                    content = choice["message"]["content"]
                    if not isinstance(content, str) or not content.strip():
                        raise TransientRequestFailure("Lehmus returned empty completion content")
                    usage = {
                        str(key): int(value)
                        for key, value in (body.get("usage") or {}).items()
                        if isinstance(value, int)
                    }
                    if self.event_journal is not None:
                        self.event_journal.record(
                            {
                                "event_kind": "http_usage",
                                "event_id": event_id,
                                "model_requested": model,
                                "token_usage": usage,
                            }
                        )
                    stored = {
                        "status": "success",
                        "content": content,
                        "model": str(body.get("model") or model),
                        "usage": usage,
                        "finish_reason": choice.get("finish_reason"),
                        "provenance": dict(provenance),
                    }
                    self.cache.store(cache_key, stored)
                    return CompletionResult(
                        content=content,
                        model=stored["model"],
                        usage=usage,
                        cache_key=cache_key,
                        cache_hit=False,
                        attempts=attempts,
                        elapsed_seconds=time.monotonic() - started,
                        finish_reason=stored["finish_reason"],
                    )
                except AuthenticationFailure:
                    raise
                except PermanentRequestFailure:
                    raise
                except (httpx.TimeoutException, httpx.NetworkError) as error:
                    if self.event_journal is not None:
                        self.event_journal.record(
                            {
                                "event_kind": "http_attempt_finished",
                                "event_id": event_id,
                                "timestamp_utc": time.strftime(
                                    "%Y-%m-%dT%H:%M:%SZ", time.gmtime(started_at)
                                ),
                                "cache_key": cache_key,
                                "logical_request_id": str(
                                    provenance.get("logical_request_id", cache_key)
                                ),
                                "retry_index": retry_index,
                                "model_requested": model,
                                "status": "transport_failure",
                                "error_type": type(error).__name__,
                            }
                        )
                    last_error = TransientRequestFailure(
                        f"Lehmus transport failure: {type(error).__name__}"
                    )
                except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as error:
                    last_error = TransientRequestFailure(
                        f"Malformed Lehmus response: {type(error).__name__}"
                    )
                except TransientRequestFailure as error:
                    last_error = error
                if retry_index < self.retry_policy.maximum_retries:
                    delay = min(
                        self.retry_policy.initial_delay_seconds * (2**retry_index),
                        self.retry_policy.maximum_delay_seconds,
                    ) + random.uniform(0.0, self.retry_policy.jitter_seconds)
                    await self.sleep(delay)
        assert last_error is not None
        self.cache.store(
            cache_key,
            {
                "status": "failed",
                "error_type": type(last_error).__name__,
                "error": str(last_error),
                "provenance": dict(provenance),
            },
        )
        raise last_error
