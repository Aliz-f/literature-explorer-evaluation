"""Offline checks for the fixed Phase 4.2 functionality protocol."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.config import RAGSettings
from literature_eval.rag_client import CumulativeRequestBudget, load_jsonl
from literature_eval.system_functionality import (
    CASES,
    START,
    STOP,
    classify,
    protocol,
    run,
    verify_inputs,
)


async def no_wait(_delay):
    return None


class ProtocolTests(unittest.TestCase):
    def test_exact_inputs_and_routes(self):
        plan = protocol()
        self.assertEqual(len(plan["cases"]), 8)
        self.assertEqual([case[2] for case in CASES[:3]], ["", "   ", "?!?"])
        self.assertEqual(plan["cumulative_attempt_stop"], 212)
        self.assertFalse(plan["use_cache"])
        self.assertFalse(plan["resume"])

    def test_status_is_not_semantic_success(self):
        self.assertEqual(
            classify({"status_code": 400, "json_decode_success": True}),
            "controlled_rejection_review",
        )
        self.assertEqual(
            classify({"status_code": 200, "http_success": True, "application_success": False}),
            "invalid_success_response",
        )
        self.assertEqual(
            classify(
                {
                    "endpoint": "generation",
                    "status_code": 200,
                    "http_success": True,
                    "application_success": True,
                }
            ),
            "generation_semantic_review",
        )

    def test_frozen_inputs_and_phase41_archive(self):
        verify_inputs()


class FunctionalityRunTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / "experiment"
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

    async def test_complete_run_preserves_exact_payload_and_rejections(self):
        seen = []

        def handler(request):
            payload = json.loads(request.content)
            route = "generation" if request.url.path.endswith("completions") else "retrieval"
            value = payload["messages"][0]["content"] if route == "generation" else payload["query"]
            seen.append((route, value))
            if value == "":
                return httpx.Response(422, json={"detail": "Question is required"})
            if route == "retrieval":
                return httpx.Response(200, json={"contexts": []})
            return httpx.Response(200, json={"choices": [{"message": {"content": "Unknown"}}]})

        result = await self.execute(handler)
        self.assertEqual(seen, [(row["endpoint"], row["question"]) for row in protocol()["cases"]])
        self.assertEqual(result["status"], "executed_pending_semantic_review")
        self.assertTrue(result["accounting_reconciled"])
        self.assertEqual(result["experiment_reserved_attempts"], 8)
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], 208)
        self.assertEqual(len(load_jsonl(self.directory / "functionality_raw_responses.jsonl")), 8)
        self.assertEqual(result["cases"][0]["outcome"], "controlled_rejection_review")
        self.assertEqual(result["cases"][3]["outcome"], "valid_empty_retrieval")
        with self.assertRaises(ValueError):
            await self.execute(handler)
        self.assertEqual(len(seen), 8)

    async def test_auth_failure_stops_and_preserves_attempt(self):
        result = await self.execute(lambda request: httpx.Response(401))
        self.assertEqual(result["stop_reason"], "AuthenticationFailure")
        self.assertEqual(result["experiment_reserved_attempts"], 1)
        self.assertEqual(result["journal_finished_attempts"], 1)
        self.assertEqual(result["cases"][0]["status_code"], 401)
        self.assertEqual(len(result["unexecuted_cases"]), 7)
        self.assertEqual(result["status"], "stopped_or_incomplete")

    async def test_repeated_server_failure_stops(self):
        result = await self.execute(lambda request: httpx.Response(503))
        self.assertEqual(result["experiment_reserved_attempts"], 2)
        self.assertEqual(result["stop_reason"], "unresolved_transient_or_server_failure")
        self.assertTrue(result["accounting_reconciled"])

    async def test_cumulative_cap_stops_even_when_retries_succeed(self):
        calls = 0

        def handler(request):
            nonlocal calls
            calls += 1
            if calls % 2:
                return httpx.Response(503)
            if request.url.path.endswith("completions"):
                return httpx.Response(200, json={"choices": [{"message": {"content": "Unknown"}}]})
            return httpx.Response(200, json={"contexts": []})

        result = await self.execute(handler)
        self.assertEqual(calls, 12)
        self.assertEqual(result["stop_reason"], "RequestBudgetExceeded")
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], STOP)
        self.assertTrue(result["accounting_reconciled"])
        self.assertEqual(result["status"], "stopped_or_incomplete")

    async def test_wrong_start_refuses_without_requests(self):
        self.budget.consume()
        with self.assertRaises(ValueError):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))
        self.assertFalse(self.directory.exists())

    async def test_existing_directory_refuses_even_with_unchanged_budget(self):
        self.directory.mkdir()
        (self.directory / "functionality_config.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "already exists"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))
        self.assertEqual(self.budget.used, START)
