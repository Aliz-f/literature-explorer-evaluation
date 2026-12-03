"""Mock-only checks of the supplementary functionality protocol."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.config import RAGSettings
from literature_eval.rag_client import CumulativeRequestBudget
from literature_eval.system_functionality_continuation import BLANK_ERROR
from literature_eval.system_functionality_expansion import (
    START,
    STOP,
    known_blank_failure,
    plan,
    run,
    verify_previous,
)


async def no_wait(_delay):
    return None


class ExpansionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name) / "functionality"
        self.budget = CumulativeRequestBudget(STOP, START)
        self.settings = RAGSettings("https://example.invalid", "mock-only")
        self.cases = plan()["cases"]

    def test_exact_design_and_previous(self):
        self.assertEqual(len(verify_previous()), 169)
        self.assertEqual(len(self.cases), 16)
        self.assertEqual([r["question"] for r in self.cases[:4]], ["\t\t", "\t\t", "\n\n", "\n\n"])
        self.assertEqual(len({(r["case_id"], r["endpoint"]) for r in self.cases}), 16)

    def test_only_exact_known_failure_continues(self):
        body = json.dumps({"error": {"message": BLANK_ERROR}})
        self.assertTrue(all(known_blank_failure(c, 502, body) for c in self.cases[:4]))
        self.assertFalse(known_blank_failure(self.cases[4], 502, body))
        self.assertFalse(known_blank_failure(self.cases[0], 503, body))
        self.assertFalse(known_blank_failure(self.cases[0], 502, "{}"))

    async def execute(self, handler):
        return await run(
            self.directory,
            self.settings,
            self.budget,
            transport=httpx.MockTransport(handler),
            sleep=no_wait,
        )

    async def test_complete_run_preserves_exact_payload_and_blank_errors(self):
        seen = []

        def handler(request):
            case = self.cases[len(seen)]
            route = case["endpoint"]
            payload = (
                {"query": case["question"]}
                if route == "retrieval"
                else {"messages": [{"role": "user", "content": case["question"]}]}
            )
            self.assertEqual(json.loads(request.content), payload)
            self.assertTrue(
                request.url.path.endswith(
                    "/v1/context" if route == "retrieval" else "/v1/chat/completions"
                )
            )
            seen.append(payload)
            if case["case_id"] in {"F-005", "F-006"}:
                return httpx.Response(502, json={"error": {"message": BLANK_ERROR}})
            if route == "retrieval":
                return httpx.Response(200, json={"contexts": []})
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "I don't know."}}]}
            )

        result = await self.execute(handler)
        self.assertEqual(len(seen), 16)
        self.assertEqual(result["status"], "executed_pending_semantic_review")
        self.assertEqual(result["combined_recorded_cases"], 24)
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], 385)
        self.assertTrue(result["accounting_reconciled"])
        self.assertTrue(
            all(
                r["outcome"] == "misclassified_input_validation_failure"
                for r in result["cases"][:4]
            )
        )

    async def test_unrelated_server_error_stops(self):
        result = await self.execute(
            lambda request: httpx.Response(502, json={"error": {"message": "unavailable"}})
        )
        self.assertEqual(result["experiment_reserved_attempts"], 1)
        self.assertEqual(result["stop_reason"], "unresolved_transient_or_server_failure")
        self.assertTrue(result["accounting_reconciled"])

    async def test_retry_budget(self):
        calls = 0

        def handler(request):
            nonlocal calls
            calls += 1
            if calls <= 4:
                return httpx.Response(400, json={"error": {"message": "Blank"}})
            if calls % 2:
                return httpx.Response(503)
            if request.url.path.endswith("completions"):
                return httpx.Response(200, json={"choices": [{"message": {"content": "answer"}}]})
            return httpx.Response(200, json={"contexts": []})

        result = await self.execute(handler)
        self.assertEqual(calls, 24)
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], STOP)
        self.assertEqual(result["stop_reason"], "RequestBudgetExceeded")
        self.assertTrue(result["accounting_reconciled"])

    async def test_changed_ledger_refused(self):
        self.budget.consume()
        with self.assertRaisesRegex(ValueError, "Expected ledger"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))

    async def test_existing_directory_refused(self):
        self.directory.mkdir()
        (self.directory / "functionality_config.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "already exists"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))
