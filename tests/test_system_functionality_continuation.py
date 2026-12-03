"""Network-blocked regression tests for the authorized continuation."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.config import RAGSettings
from literature_eval.rag_client import (
    APPROVED_HISTORICAL_SHA256,
    CumulativeRequestBudget,
    PersistentRequestBudget,
    load_jsonl,
)
from literature_eval.system_functionality_continuation import (
    BLANK_ERROR,
    START,
    STOP,
    check_start,
    known_blank_failure,
    plan,
    run,
    verify_prior,
)


async def no_wait(_delay):
    return None


def valid_response(request):
    if request.url.path.endswith("completions"):
        return httpx.Response(200, json={"choices": [{"message": {"content": "Unknown"}}]})
    return httpx.Response(200, json={"contexts": []})


class ContinuationProtocolTests(unittest.TestCase):
    def test_pinned_partial_archive_and_remaining_pairs(self):
        prior = verify_prior()
        self.assertEqual(sorted(prior.values()), [201, 202, 203, 204])
        self.assertEqual(
            [(row["case_id"], row["endpoint"]) for row in plan()["cases"]],
            [
                ("F-002", "retrieval"),
                ("F-003", "generation"),
                ("F-003", "retrieval"),
                ("F-004", "generation"),
                ("F-004", "retrieval"),
            ],
        )

    def test_known_error_exception_is_narrow(self):
        case = plan()["cases"][0]
        body = json.dumps({"error": {"message": BLANK_ERROR}})
        self.assertTrue(known_blank_failure(case, 502, body))
        self.assertFalse(known_blank_failure(case, 503, body))
        self.assertFalse(known_blank_failure(case, 502, "{}"))
        self.assertFalse(known_blank_failure(plan()["cases"][1], 502, body))
        self.assertFalse(known_blank_failure(case, 502, body + " invalid"))

    def test_persistent_start_requires_exact_archived_ids(self):
        prior = verify_prior()
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "ledger.jsonl"
            rows = [
                {
                    "event_kind": "historical_initialization",
                    "global_cap": 900,
                    "historical_attempts": 200,
                    "historical_journal_sha256": APPROVED_HISTORICAL_SHA256,
                    "schema_version": 1,
                },
                *[
                    {
                        "event_kind": "http_attempt_reserved",
                        "attempt_id": identity,
                        "cumulative_attempt_number": number,
                    }
                    for identity, number in sorted(prior.items(), key=lambda item: item[1])
                ],
            ]
            path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            check_start(PersistentRequestBudget(path, STOP), prior)
            rows[1]["attempt_id"] = "unrelated-reservation"
            path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            with self.assertRaisesRegex(ValueError, "Ledger IDs"):
                check_start(PersistentRequestBudget(path, STOP), prior)


class ContinuationRunTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / "continuation"
        self.settings = RAGSettings("https://example.invalid", "mock-only")
        self.budget = CumulativeRequestBudget(STOP, START)

    async def execute(self, handler):
        return await run(
            self.directory,
            self.settings,
            self.budget,
            transport=httpx.MockTransport(handler),
            sleep=no_wait,
        )

    async def test_known_blank_error_not_retried_and_remaining_cases_run(self):
        seen = []

        def handler(request):
            payload = json.loads(request.content)
            route = "generation" if request.url.path.endswith("completions") else "retrieval"
            value = payload["messages"][0]["content"] if route == "generation" else payload["query"]
            seen.append((route, value))
            if value == "   ":
                return httpx.Response(502, json={"error": {"message": BLANK_ERROR}})
            return valid_response(request)

        result = await self.execute(handler)
        self.assertEqual(seen, [(row["endpoint"], row["question"]) for row in plan()["cases"]])
        self.assertEqual(result["status"], "executed_pending_semantic_review")
        self.assertEqual(result["combined_recorded_cases"], 8)
        self.assertEqual(result["combined_reserved_attempts"], 9)
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], 209)
        self.assertEqual(result["remaining_global_budget"], 691)
        self.assertTrue(result["accounting_reconciled"])
        self.assertEqual(result["cases"][0]["outcome"], "misclassified_input_validation_failure")
        self.assertEqual(result["cases"][0]["status_code"], 502)
        self.assertEqual(result["cases"][0]["attempts"], 1)
        self.assertEqual(len(load_jsonl(self.directory / "functionality_raw_responses.jsonl")), 5)

    async def test_unknown_blank_502_stops_without_retry(self):
        result = await self.execute(lambda request: httpx.Response(502, json={"error": "gateway"}))
        self.assertEqual(result["stop_reason"], "unresolved_transient_or_server_failure")
        self.assertEqual(result["experiment_reserved_attempts"], 1)
        self.assertEqual(len(result["unexecuted_cases"]), 4)

    async def test_auth_failure_preserves_evidence_not_fabricated_result(self):
        result = await self.execute(lambda request: httpx.Response(401))
        self.assertEqual(result["stop_reason"], "AuthenticationFailure")
        self.assertEqual(result["attempted_cases"], 1)
        self.assertEqual(result["recorded_cases"], 0)
        self.assertEqual(len(result["attempted_without_result"]), 1)
        self.assertEqual(result["journal_finished_attempts"], 1)

    async def test_global_subphase_cap_remains_212(self):
        calls = 0

        def handler(request):
            nonlocal calls
            calls += 1
            if calls == 1 or calls % 2:
                return valid_response(request)
            return httpx.Response(503)

        result = await self.execute(handler)
        self.assertEqual(calls, 8)
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], STOP)
        self.assertEqual(result["combined_reserved_attempts"], 12)
        self.assertEqual(result["stop_reason"], "RequestBudgetExceeded")
        self.assertTrue(result["accounting_reconciled"])
        self.assertEqual(result["status"], "stopped_or_incomplete")

    async def test_existing_directory_refuses_without_dispatch(self):
        self.directory.mkdir()
        (self.directory / "functionality_config.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "already exists"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))
        self.assertEqual(self.budget.used, START)

    async def test_changed_budget_refuses_without_dispatch(self):
        self.budget.consume()
        with self.assertRaisesRegex(ValueError, "Expected ledger"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))
        self.assertFalse(self.directory.exists())

    async def test_changed_target_refuses_without_dispatch(self):
        self.settings = RAGSettings("https://example.invalid", "mock-only", "other-target")
        with self.assertRaisesRegex(ValueError, "Target identity"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))
        self.assertFalse(self.directory.exists())
