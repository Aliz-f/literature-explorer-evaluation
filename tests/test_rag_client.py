from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.config import RAGSettings
from literature_eval.rag_client import (
    AuthenticationFailure,
    ConnectivityFailure,
    CumulativeRequestBudget,
    LiteratureExplorerClient,
    RequestBudgetExceeded,
    RequestEventJournal,
    ResponseCache,
    RetryPolicy,
    count_historical_attempts,
    redact_secrets,
)


class RAGClientTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.settings = RAGSettings.from_env(
            {"RAG_BASE_URL": "https://private.example.invalid/v1", "RAG_API_KEY": "top-secret"}
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def client(self, handler, *, maximum=20, retry_policy=None, sleep=None, raw=None):
        kwargs = {}
        if sleep is not None:
            kwargs["sleep"] = sleep
        return LiteratureExplorerClient(
            self.settings,
            ResponseCache(self.root / "cache"),
            CumulativeRequestBudget(maximum),
            dataset_fingerprint="a" * 64,
            transport=httpx.MockTransport(handler),
            retry_policy=retry_policy or RetryPolicy(maximum_retries=0),
            event_journal=RequestEventJournal(self.root / "events.jsonl"),
            raw_recorder=(raw if raw is not None else []).append,
            **kwargs,
        )

    async def test_exact_urls_and_payloads_without_question_ids(self) -> None:
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append((str(request.url), json.loads(request.content), request.headers))
            if request.url.path.endswith("chat/completions"):
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": "answer"}}]},
                )
            return httpx.Response(200, json={"contexts": ["chunk"]})

        client = self.client(handler)
        async with client:
            await client.request(endpoint="generation", question_id="Q-001", question="Question?")
            await client.request(endpoint="retrieval", question_id="Q-001", question="Question?")
        self.assertEqual(
            [item[0] for item in seen],
            [
                "https://private.example.invalid/v1/chat/completions",
                "https://private.example.invalid/v1/context",
            ],
        )
        self.assertEqual(seen[0][1], {"messages": [{"role": "user", "content": "Question?"}]})
        self.assertEqual(seen[1][1], {"query": "Question?"})
        self.assertNotIn("question_id", seen[0][1])
        self.assertEqual(seen[0][2]["authorization"], "Bearer top-secret")

    async def test_success_cache_is_resume_safe_and_consumes_no_attempt(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(200, json={"choices": [{"message": {"content": "cached"}}]})

        client = self.client(handler)
        async with client:
            first = await client.request(
                endpoint="generation", question_id="Q-001", question="same"
            )
            resumed = await client.request(
                endpoint="generation", question_id="Q-001", question="same", use_cache=True
            )
        self.assertEqual(calls, 1)
        self.assertFalse(first.cache_hit)
        self.assertTrue(resumed.cache_hit)
        self.assertEqual(resumed.attempts, 0)
        self.assertEqual(count_historical_attempts(self.root / "events.jsonl"), 1)

    async def test_cumulative_budget_counts_every_retry(self) -> None:
        async def no_sleep(delay: float) -> None:
            return None

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(502, text="temporary")

        client = self.client(
            handler,
            maximum=1,
            retry_policy=RetryPolicy(maximum_retries=2, jitter_seconds=0),
            sleep=no_sleep,
        )
        async with client:
            with self.assertRaises(RequestBudgetExceeded):
                await client.request(endpoint="generation", question_id="Q-001", question="budget")
        self.assertEqual(count_historical_attempts(self.root / "events.jsonl"), 1)

    async def test_429_and_502_use_delayed_retries_and_retry_after(self) -> None:
        statuses = iter((429, 502, 200))
        delays = []

        async def fake_sleep(delay: float) -> None:
            delays.append(delay)

        def handler(request: httpx.Request) -> httpx.Response:
            status = next(statuses)
            headers = {"Retry-After": "4"} if status == 429 else {}
            return httpx.Response(
                status,
                headers=headers,
                json={"choices": [{"message": {"content": "ok"}}]},
            )

        client = self.client(
            handler,
            retry_policy=RetryPolicy(maximum_retries=2, jitter_seconds=0),
            sleep=fake_sleep,
        )
        async with client:
            result = await client.request(
                endpoint="generation", question_id="Q-001", question="retry"
            )
        self.assertTrue(result.http_success)
        self.assertEqual(result.attempts, 3)
        self.assertEqual(delays, [4.0, 6.0])
        self.assertEqual(count_historical_attempts(self.root / "events.jsonl"), 3)

    async def test_retry_after_is_not_shortened_by_local_cap(self) -> None:
        statuses = iter((429, 200))
        delays = []

        async def fake_sleep(delay: float) -> None:
            delays.append(delay)

        def handler(request: httpx.Request) -> httpx.Response:
            status = next(statuses)
            return httpx.Response(
                status,
                headers={"Retry-After": "45"} if status == 429 else {},
                json={"choices": [{"message": {"content": "ok"}}]},
            )

        client = self.client(
            handler,
            retry_policy=RetryPolicy(
                maximum_retries=1, maximum_delay_seconds=30, jitter_seconds=0
            ),
            sleep=fake_sleep,
        )
        async with client:
            result = await client.request(
                endpoint="generation", question_id="Q-001", question="retry"
            )
        self.assertTrue(result.http_success)
        self.assertEqual(delays, [45.0])

    async def test_authentication_fails_without_retry(self) -> None:
        client = self.client(lambda request: httpx.Response(401, text="no"))
        async with client:
            with self.assertRaises(AuthenticationFailure):
                await client.request(endpoint="generation", question_id="Q-001", question="auth")
        self.assertEqual(count_historical_attempts(self.root / "events.jsonl"), 1)

    async def test_repeated_connectivity_failures_fail_fast(self) -> None:
        delays = []

        async def fake_sleep(delay: float) -> None:
            delays.append(delay)

        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection unavailable", request=request)

        client = self.client(
            handler,
            retry_policy=RetryPolicy(maximum_retries=5, jitter_seconds=0),
            sleep=fake_sleep,
        )
        async with client:
            with self.assertRaises(ConnectivityFailure):
                await client.request(endpoint="retrieval", question_id="Q-001", question="connect")
        self.assertEqual(len(delays), 1)
        self.assertEqual(count_historical_attempts(self.root / "events.jsonl"), 2)

    async def test_latency_raw_body_and_request_accounting_are_preserved(self) -> None:
        raw = []
        client = self.client(
            lambda request: httpx.Response(400, content=b'{"error":"bad"}'), raw=raw
        )
        async with client:
            result = await client.request(endpoint="retrieval", question_id="Q-001", question="bad")
        self.assertFalse(result.http_success)
        self.assertGreaterEqual(result.latency_seconds or -1, 0)
        self.assertEqual(raw[0]["response"]["body_text"], '{"error":"bad"}')
        self.assertEqual(raw[0]["request"]["payload"], {"query": "bad"})
        self.assertNotIn("authorization", json.dumps(raw[0]).casefold())
        events = [
            json.loads(line) for line in (self.root / "events.jsonl").read_text().splitlines()
        ]
        self.assertEqual(
            [row["event_kind"] for row in events], ["http_attempt_started", "http_attempt_finished"]
        )

    def test_credential_redaction(self) -> None:
        source = (
            "https://private.example.invalid Authorization: Bearer top-secret "
            "api_key=another-secret"
        )
        redacted = redact_secrets(
            source, ("https://private.example.invalid", "top-secret", "another-secret")
        )
        self.assertNotIn("private.example", redacted)
        self.assertNotIn("top-secret", redacted)
        self.assertNotIn("another-secret", redacted)


if __name__ == "__main__":
    unittest.main()
