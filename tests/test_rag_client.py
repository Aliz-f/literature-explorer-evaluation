from __future__ import annotations

import asyncio
import hashlib
import json
import multiprocessing
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.config import RAGSettings
from literature_eval.rag_client import (
    APPROVED_HISTORICAL_SHA256,
    GLOBAL_REQUEST_CAP,
    AttemptLedgerError,
    AuthenticationFailure,
    ConnectivityFailure,
    CumulativeRequestBudget,
    LiteratureExplorerClient,
    PersistentRequestBudget,
    RequestBudgetExceeded,
    RequestEventJournal,
    ResponseCache,
    RetryPolicy,
    count_historical_attempts,
    load_jsonl,
    redact_secrets,
)


def _consume_persistent(path: str, maximum: int, count: int, queue) -> None:
    journal = Path(path).with_name("historical.jsonl")
    budget = PersistentRequestBudget(
        Path(path),
        maximum,
        expected_historical_attempts=2,
        expected_journal_sha256=hashlib.sha256(journal.read_bytes()).hexdigest(),
    )
    successes = 0
    for _ in range(count):
        try:
            budget.consume()
        except RequestBudgetExceeded:
            pass
        else:
            successes += 1
    queue.put(successes)


class RAGClientTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.settings = RAGSettings.from_env(
            {"RAG_BASE_URL": "https://private.example.invalid/v1", "RAG_API_KEY": "top-secret"}
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def client(
        self, handler, *, maximum=20, retry_policy=None, sleep=None, raw=None, **client_kwargs
    ):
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
            **client_kwargs,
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

    async def test_trial_identity_is_fresh_and_same_trial_resumes(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

        for trial, expected_hit in (("trial-a", False), ("trial-b", False), ("trial-a", True)):
            client = self.client(handler, experiment_id="experiment", trial_id=trial)
            async with client:
                result = await client.request(
                    endpoint="generation", question_id="case-1", question="same"
                )
            self.assertEqual(result.cache_hit, expected_hit)
        self.assertEqual(calls, 2)

    async def test_malformed_and_empty_generation_are_not_cached(self) -> None:
        bodies = iter(("not-json", '{"choices":[{"message":{"content":"   "}}]}'))
        client = self.client(lambda request: httpx.Response(200, text=next(bodies)))
        async with client:
            malformed = await client.request(
                endpoint="generation", question_id="Q-001", question="malformed"
            )
            empty = await client.request(
                endpoint="generation", question_id="Q-002", question="empty"
            )
        self.assertTrue(malformed.http_success)
        self.assertFalse(malformed.json_decode_success)
        self.assertFalse(malformed.application_success)
        self.assertTrue(empty.schema_valid)
        self.assertFalse(empty.meaningful_content)
        self.assertFalse(empty.application_success)
        self.assertEqual(list((self.root / "cache").glob("*.json")), [])

    async def test_valid_empty_retrieval_is_an_application_success(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(200, json={"contexts": []})

        client = self.client(handler)
        async with client:
            first = await client.request(endpoint="retrieval", question_id="Q-001", question="x")
            second = await client.request(endpoint="retrieval", question_id="Q-001", question="x")
        self.assertTrue(first.application_success)
        self.assertTrue(second.cache_hit)
        self.assertEqual(calls, 1)

    async def test_http_200_error_object_is_not_application_success(self) -> None:
        client = self.client(lambda request: httpx.Response(200, json={"error": {"code": "x"}}))
        async with client:
            result = await client.request(
                endpoint="generation", question_id="Q-001", question="error"
            )
        self.assertTrue(result.http_success)
        self.assertFalse(result.application_success)
        self.assertEqual(result.error_type, "ApplicationResponseError")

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
            retry_policy=RetryPolicy(maximum_retries=1, maximum_delay_seconds=30, jitter_seconds=0),
            sleep=fake_sleep,
        )
        async with client:
            result = await client.request(
                endpoint="generation", question_id="Q-001", question="retry"
            )
        self.assertTrue(result.http_success)
        self.assertEqual(delays, [45.0])

    async def test_excessive_retry_after_is_deferred_without_sleep(self) -> None:
        delays = []

        async def fake_sleep(delay: float) -> None:
            delays.append(delay)

        client = self.client(
            lambda request: httpx.Response(429, headers={"Retry-After": "999"}),
            retry_policy=RetryPolicy(
                maximum_retries=2, maximum_server_delay_seconds=30, jitter_seconds=0
            ),
            sleep=fake_sleep,
        )
        async with client:
            result = await client.request(
                endpoint="generation", question_id="Q-001", question="later"
            )
        self.assertEqual(result.error_type, "RetryDelayExceeded")
        self.assertEqual(delays, [])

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

    async def test_protocol_failures_are_bounded(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.RemoteProtocolError("bad protocol", request=request)

        client = self.client(
            handler,
            retry_policy=RetryPolicy(maximum_retries=5, jitter_seconds=0),
            sleep=lambda delay: _no_sleep(),
        )
        async with client:
            with self.assertRaises(ConnectivityFailure):
                await client.request(endpoint="retrieval", question_id="Q-001", question="x")
        self.assertEqual(count_historical_attempts(self.root / "events.jsonl"), 2)

    async def test_queue_wait_is_separate_from_http_latency(self) -> None:
        entered = asyncio.Event()
        release = asyncio.Event()
        calls = 0

        async def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                entered.set()
                await release.wait()
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

        client = self.client(handler, maximum_concurrent_requests=1)
        async with client:
            first_task = asyncio.create_task(
                client.request(
                    endpoint="generation", question_id="Q-001", question="one", use_cache=False
                )
            )
            await entered.wait()
            second_task = asyncio.create_task(
                client.request(
                    endpoint="generation", question_id="Q-002", question="two", use_cache=False
                )
            )
            await asyncio.sleep(0.02)
            release.set()
            _, second = await asyncio.gather(first_task, second_task)
        self.assertGreater(second.queue_wait_seconds, second.latency_seconds or 0)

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

    async def test_cancel_before_dispatch_reserves_nothing(self) -> None:
        client = self.client(
            lambda request: self.fail("HTTP must not dispatch"),
            maximum_concurrent_requests=1,
        )
        async with client:
            await client._semaphore.acquire()
            try:
                task = asyncio.create_task(
                    client.request(endpoint="retrieval", question_id="Q-001", question="x")
                )
                await asyncio.sleep(0)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            finally:
                client._semaphore.release()
        self.assertEqual(client.budget.used, 0)
        events = load_jsonl(self.root / "events.jsonl")
        self.assertEqual(
            [row["event_kind"] for row in events], ["request_cancelled_before_dispatch"]
        )

    async def test_cancel_active_attempt_records_single_interruption(self) -> None:
        entered = asyncio.Event()
        raw = []

        async def handler(request):
            entered.set()
            await asyncio.Event().wait()

        client = self.client(handler, raw=raw)
        async with client:
            task = asyncio.create_task(
                client.request(endpoint="retrieval", question_id="Q-001", question="x")
            )
            await asyncio.wait_for(entered.wait(), 2)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        events = load_jsonl(self.root / "events.jsonl")
        self.assertEqual(client.budget.used, 1)
        self.assertEqual(
            [row["event_kind"] for row in events],
            ["http_attempt_started", "http_attempt_finished"],
        )
        self.assertEqual(events[0]["event_id"], events[1]["event_id"])
        self.assertEqual(events[1]["status"], "interrupted")
        self.assertEqual(len(raw), 1)

    async def test_cancel_during_retry_backoff_does_not_finish_twice(self) -> None:
        for transport_failure in (False, True):
            with self.subTest(transport_failure=transport_failure):
                (self.root / "events.jsonl").unlink(missing_ok=True)
                sleeping = asyncio.Event()
                raw = []

                async def sleep(delay, sleeping=sleeping):
                    sleeping.set()
                    await asyncio.Event().wait()

                def handler(request, transport_failure=transport_failure):
                    if transport_failure:
                        raise httpx.ConnectError("offline test", request=request)
                    return httpx.Response(502)

                client = self.client(
                    handler, raw=raw, sleep=sleep, retry_policy=RetryPolicy(maximum_retries=1)
                )
                async with client:
                    task = asyncio.create_task(
                        client.request(endpoint="retrieval", question_id="Q-001", question="x")
                    )
                    await asyncio.wait_for(sleeping.wait(), 2)
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                self.assertEqual(client.budget.used, 1)
                events = load_jsonl(self.root / "events.jsonl")
                self.assertEqual(
                    [row["event_kind"] for row in events],
                    [
                        "http_attempt_started",
                        "http_attempt_finished",
                        "request_cancelled_during_backoff",
                    ],
                )
                self.assertEqual(len(raw), 1)

    async def test_malformed_contexts_are_never_successful_checkpoints(self) -> None:
        bodies = (
            ("generation", {"choices": [{"message": {"content": "ok", "contexts": {}}}]}),
            (
                "generation",
                {"choices": [{"message": {"content": "ok"}}], "contexts": [{"text": 4}]},
            ),
            ("retrieval", {"contexts": [{"text": 4, "content": "ok"}]}),
            ("retrieval", {"contexts": [{"text": "ok", "content": 4}]}),
        )
        for index, (endpoint, body) in enumerate(bodies):
            client = self.client(lambda request, body=body: httpx.Response(200, json=body))
            async with client:
                result = await client.request(
                    endpoint=endpoint, question_id=str(index), question=str(index)
                )
            self.assertFalse(result.application_success)
            self.assertIsNone(client.cache.load(result.cache_key))
        self.assertEqual(list((self.root / "cache").glob("*.json")), [])

    def test_pinned_ledger_identity_and_live_budget_requirement(self) -> None:
        ledger = self.root / "ledger.jsonl"
        header = {
            "event_kind": "historical_initialization",
            "global_cap": GLOBAL_REQUEST_CAP,
            "historical_attempts": 200,
            "historical_journal_sha256": APPROVED_HISTORICAL_SHA256,
            "schema_version": 1,
        }
        ledger.write_text(json.dumps(header) + "\n", encoding="utf-8")
        budget = PersistentRequestBudget(ledger)
        self.assertEqual(budget.used, 200)
        for key, wrong in (
            ("historical_attempts", 199),
            ("historical_journal_sha256", "0" * 64),
        ):
            ledger.write_text(json.dumps({**header, key: wrong}) + "\n", encoding="utf-8")
            with self.assertRaises(AttemptLedgerError):
                _ = budget.used
            with self.assertRaises(AttemptLedgerError):
                budget.consume()
        ledger.write_text(json.dumps(header) + "\n", encoding="utf-8")
        for invalid_budget in (budget, CumulativeRequestBudget(900)):
            with self.assertRaises(AttemptLedgerError):
                LiteratureExplorerClient(
                    self.settings,
                    ResponseCache(self.root / "cache"),
                    invalid_budget,
                    dataset_fingerprint="a" * 64,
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

    def test_persistent_budget_fails_closed_and_enforces_global_cap(self) -> None:
        with self.assertRaises(ValueError):
            PersistentRequestBudget(self.root / "missing.jsonl", GLOBAL_REQUEST_CAP + 1)
        with self.assertRaises(AttemptLedgerError):
            PersistentRequestBudget(self.root / "missing.jsonl")
        (self.root / "corrupt.jsonl").write_text("{}\n", encoding="utf-8")
        with self.assertRaises(AttemptLedgerError):
            PersistentRequestBudget(self.root / "corrupt.jsonl")

    def test_persistent_budget_initialization_and_cross_process_boundary(self) -> None:
        journal = self.root / "historical.jsonl"
        journal.write_text(
            "".join(
                json.dumps({"event_kind": "http_attempt_started", "event_id": str(index)}) + "\n"
                for index in range(2)
            ),
            encoding="utf-8",
        )
        ledger = self.root / "ledger.jsonl"
        PersistentRequestBudget.initialize(
            ledger,
            journal,
            expected_journal_sha256=hashlib.sha256(journal.read_bytes()).hexdigest(),
            expected_historical_attempts=2,
        )
        context = multiprocessing.get_context("fork")
        queue = context.Queue()
        processes = [
            context.Process(target=_consume_persistent, args=(str(ledger), 6, 4, queue))
            for _ in range(2)
        ]
        for process in processes:
            process.start()
        for process in processes:
            process.join(10)
            self.assertEqual(process.exitcode, 0)
        self.assertEqual(sum(queue.get(timeout=2) for _ in processes), 4)
        resumed = PersistentRequestBudget.initialize(
            ledger,
            journal,
            expected_journal_sha256=hashlib.sha256(journal.read_bytes()).hexdigest(),
            expected_historical_attempts=2,
        )
        self.assertEqual(resumed.used, 6)
        ledger.write_text("", encoding="utf-8")
        with self.assertRaises(AttemptLedgerError):
            PersistentRequestBudget.initialize(
                ledger,
                journal,
                expected_journal_sha256=hashlib.sha256(journal.read_bytes()).hexdigest(),
                expected_historical_attempts=2,
            )


async def _no_sleep() -> None:
    return None


if __name__ == "__main__":
    unittest.main()
