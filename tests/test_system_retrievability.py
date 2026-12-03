"""Offline tests for fixed title-targeted retrieval and its safeguards."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.config import RAGSettings
from literature_eval.rag_client import CumulativeRequestBudget, load_jsonl
from literature_eval.system_retrievability import (
    START,
    STOP,
    check_start,
    load_design,
    plan,
    run,
    verify_previous,
)


async def no_wait(_delay):
    return None


class DesignTests(unittest.TestCase):
    def test_fixed_complete_design_and_prior(self):
        cases, aliases, baseline = load_design()
        self.assertEqual(len(cases), 40)
        self.assertEqual(len({case["document_id"] for case in cases}), 40)
        self.assertEqual(len({case["question"] for case in cases}), 40)
        self.assertTrue(all(case["endpoint"] == "retrieval" for case in cases))
        self.assertEqual(len(baseline), 37)
        self.assertEqual(len(verify_previous()), 9)
        self.assertEqual(plan(cases)["cumulative_attempt_stop"], 259)
        self.assertTrue(aliases)

    def test_incomplete_prior_rejected(self):
        with self.assertRaises(ValueError):
            check_start(CumulativeRequestBudget(STOP, START), {})


class RunTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / "retrievability"
        self.settings = RAGSettings("https://example.invalid", "mock-only")
        self.budget = CumulativeRequestBudget(STOP, START)
        self.cases, _, self.baseline = load_design()

    async def execute(self, handler):
        return await run(
            self.directory,
            self.settings,
            self.budget,
            transport=httpx.MockTransport(handler),
            sleep=no_wait,
        )

    async def test_complete_run_exact_payload_and_document_hits(self):
        seen = []

        def handler(request):
            self.assertTrue(request.url.path.endswith("/v1/context"))
            payload = json.loads(request.content)
            case = self.cases[len(seen)]
            self.assertEqual(payload, {"query": case["question"]})
            seen.append(payload)
            return httpx.Response(
                200,
                json={
                    "contexts": [
                        {"text": "First", "source": "not-selected.pdf"},
                        {"text": "Second", "source": case["canonical_pdf_path"]},
                    ]
                },
            )

        result = await self.execute(handler)
        self.assertEqual(len(seen), 40)
        self.assertEqual(result["status"], "executed_pending_review")
        self.assertEqual(result["target_source_hits"], 40)
        self.assertEqual(result["first_target_rank_counts"], {2: 40})
        self.assertEqual(result["mean_reciprocal_rank_valid"], 0.5)
        self.assertEqual(len(result["baseline_unobserved_target_hits"]), 3)
        self.assertEqual(result["combined_selected_document_coverage"], 40)
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], 249)
        self.assertTrue(result["accounting_reconciled"])
        self.assertEqual(len(load_jsonl(self.directory / "retrievability_raw_responses.jsonl")), 40)

    async def test_empty_valid_and_invalid_responses_are_separate(self):
        calls = 0

        def handler(request):
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(200, json={"unexpected": 1})
            return httpx.Response(200, json={"contexts": []})

        result = await self.execute(handler)
        self.assertEqual(result["valid_retrieval_responses"], 39)
        self.assertEqual(result["target_source_misses_among_valid"], 39)
        self.assertEqual(result["target_source_hits"], 0)
        self.assertEqual(result["target_hit_rate_valid_responses"], 0)
        self.assertEqual(result["status"], "executed_pending_review")

    async def test_unknown_server_failure_stops(self):
        result = await self.execute(lambda request: httpx.Response(503))
        self.assertEqual(result["experiment_reserved_attempts"], 2)
        self.assertEqual(result["attempted_cases"], 1)
        self.assertEqual(result["stop_reason"], "unresolved_transient_or_server_failure")
        self.assertTrue(result["accounting_reconciled"])

    async def test_retry_budget_never_exceeds_259(self):
        calls = 0

        def handler(request):
            nonlocal calls
            calls += 1
            if calls % 2:
                return httpx.Response(503)
            return httpx.Response(200, json={"contexts": []})

        result = await self.execute(handler)
        self.assertEqual(calls, 50)
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], STOP)
        self.assertEqual(result["stop_reason"], "RequestBudgetExceeded")
        self.assertEqual(result["recorded_cases"], 25)
        self.assertTrue(result["accounting_reconciled"])

    async def test_existing_directory_refused(self):
        self.directory.mkdir()
        (self.directory / "retrievability_config.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "already exists"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))

    async def test_wrong_ledger_refused(self):
        self.budget.consume()
        with self.assertRaisesRegex(ValueError, "Expected ledger"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))
