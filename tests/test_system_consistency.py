"""Mock-only regression tests for repeated trials."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.config import RAGSettings
from literature_eval.rag_client import CumulativeRequestBudget, load_jsonl
from literature_eval.system_consistency import (
    START,
    STOP,
    TRIALS,
    adapt_frozen_response,
    check_start,
    compare,
    load_design,
    plan,
    run,
    verify_previous,
)


async def no_wait(_delay):
    return None


class DesignTests(unittest.TestCase):
    def test_fixed_strata_and_prior(self):
        cases, _, _, _ = load_design()
        self.assertEqual(len(cases), 10)
        self.assertEqual(len({q["question_type"] for q in cases}), 6)
        self.assertEqual(
            [sum(q["difficulty"] == d for q in cases) for d in ("easy", "medium", "hard")],
            [3, 4, 3],
        )
        self.assertEqual(len(verify_previous()), 49)
        self.assertEqual(plan(cases)["planned_requests"], 40)

    def test_missing_is_not_empty(self):
        empty = {"application_success": True, "retrieved_contexts": []}
        self.assertIsNone(compare(empty, None, "retrieval")["context_text_jaccard"])
        self.assertEqual(compare(empty, empty, "retrieval")["context_text_jaccard"], 1)

    def test_answer_overlap_does_not_assert_correctness(self):
        a = {"application_success": True, "generated_answer": "The answer is 2."}
        b = {"application_success": True, "generated_answer": "The answer is 3."}
        c = compare(a, b, "generation")
        self.assertFalse(c["answer_exact_equal"])
        self.assertAlmostEqual(c["answer_token_jaccard"], 3 / 5)
        self.assertIsNone(c["ordered_text_source_equal"])

    def test_actual_frozen_baseline_is_comparable(self):
        cases, baseline, _, _ = load_design()
        for case in cases:
            for route in ("generation", "retrieval"):
                row = baseline[case["question_id"]][route]
                self.assertTrue(row["application_success"])
                self.assertTrue(compare(row, row, route)["ordered_text_source_equal"])
                if route == "generation":
                    self.assertTrue(compare(row, row, route)["answer_exact_equal"])

    def test_legacy_http_success_does_not_override_invalid_body(self):
        row = {
            "endpoint": "generation",
            "raw_response_record_reference": "raw",
            "cache_key": "key",
            "status_code": 200,
            "http_success": True,
            "parse_status": "parsed",
        }
        raw = {
            "endpoint": "generation",
            "record_id": "raw",
            "cache_key": "key",
            "response": {"status_code": 200, "body_text": '{"error":"invalid"}'},
        }
        self.assertFalse(adapt_frozen_response(row, raw, "generation")["application_success"])
        self.assertNotIn("application_success", row)

    def test_incomplete_prior_refused(self):
        with self.assertRaises(ValueError):
            check_start(CumulativeRequestBudget(STOP, START), {})


class RunTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / "consistency"
        self.settings = RAGSettings("https://example.invalid", "mock-only")
        self.budget = CumulativeRequestBudget(STOP, START)
        self.cases, _, _, _ = load_design()

    async def execute(self, handler):
        return await run(
            self.directory,
            self.settings,
            self.budget,
            transport=httpx.MockTransport(handler),
            sleep=no_wait,
        )

    async def test_complete_run_and_distinct_trial_identities(self):
        seen = []

        def handler(request):
            route = "generation" if request.url.path.endswith("completions") else "retrieval"
            c = self.cases[(len(seen) % 20) // 2]
            expected_route = ("generation", "retrieval")[len(seen) % 2]
            self.assertEqual(route, expected_route)
            payload = json.loads(request.content)
            expected = (
                {"messages": [{"role": "user", "content": c["question"]}]}
                if route == "generation"
                else {"query": c["question"]}
            )
            self.assertEqual(payload, expected)
            seen.append(payload)
            if route == "generation":
                return httpx.Response(
                    200, json={"choices": [{"message": {"content": "I don't know."}}]}
                )
            return httpx.Response(200, json={"contexts": []})

        result = await self.execute(handler)
        self.assertEqual(result["status"], "executed_pending_review")
        self.assertEqual(len(seen), 40)
        for pair in ("baseline__trial-01", "baseline__trial-02"):
            self.assertEqual(
                result["comparisons"]["generation"][pair]["answer_exact_equal"]["comparable"], 10
            )
            self.assertEqual(
                result["comparisons"]["retrieval"][pair]["ordered_text_source_equal"]["comparable"],
                10,
            )
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], 289)
        self.assertTrue(result["accounting_reconciled"])
        self.assertEqual(
            result["comparisons"]["generation"]["trial-01__trial-02"]["answer_exact_equal"][
                "equal_count"
            ],
            10,
        )
        events = load_jsonl(self.directory / "consistency_http_events.jsonl")
        starts = [r for r in events if r["event_kind"] == "http_attempt_started"]
        self.assertEqual({r["trial_id"] for r in starts}, set(TRIALS))
        self.assertEqual(len({r["cache_key"] for r in starts}), 40)

    async def test_unknown_server_failure_stops(self):
        result = await self.execute(lambda request: httpx.Response(503))
        self.assertEqual(result["experiment_reserved_attempts"], 2)
        self.assertEqual(result["attempted_cases"], 1)
        self.assertEqual(result["stop_reason"], "unresolved_transient_or_server_failure")
        self.assertTrue(result["accounting_reconciled"])

    async def test_cap_preserved(self):
        calls = 0

        def handler(request):
            nonlocal calls
            calls += 1
            if calls % 2:
                return httpx.Response(503)
            if request.url.path.endswith("completions"):
                return httpx.Response(200, json={"choices": [{"message": {"content": "answer"}}]})
            return httpx.Response(200, json={"contexts": []})

        result = await self.execute(handler)
        self.assertEqual(calls, 50)
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], STOP)
        self.assertEqual(result["stop_reason"], "RequestBudgetExceeded")
        self.assertTrue(result["accounting_reconciled"])

    async def test_existing_directory_refused(self):
        self.directory.mkdir()
        (self.directory / "consistency_config.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "already exists"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))

    async def test_changed_ledger_refused(self):
        self.budget.consume()
        with self.assertRaisesRegex(ValueError, "Expected ledger"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))
