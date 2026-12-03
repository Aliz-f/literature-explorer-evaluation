"""Offline regression tests for paired paraphrase evaluation."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.config import RAGSettings
from literature_eval.rag_client import CumulativeRequestBudget, load_jsonl
from literature_eval.system_paraphrase import (
    START,
    STOP,
    TRIALS,
    load_design,
    paired_metrics,
    plan,
    run,
    verify_previous,
)


async def no_wait(_delay):
    return None


class DesignTests(unittest.TestCase):
    def test_fixed_cohort_and_prior(self):
        cases, baseline, _, _ = load_design()
        self.assertEqual(len(cases), 30)
        self.assertEqual(len({c["paraphrase"] for c in cases}), 30)
        self.assertEqual(len({(c["question_type"], c["difficulty"]) for c in cases}), 16)
        self.assertEqual(
            [sum(c["difficulty"] == d for c in cases) for d in ("easy", "medium", "hard")],
            [9, 12, 9],
        )
        self.assertEqual(sum(c["question_type"] == "unanswerable" for c in cases), 3)
        for c in cases:
            self.assertEqual(baseline[c["question_id"]]["question"], c["question"])
            self.assertNotEqual(c["question"], c["paraphrase"])
        prior = verify_previous()
        self.assertEqual(len(prior), 265)
        self.assertEqual(set(prior.values()), set(range(201, 466)))
        self.assertEqual(plan(cases)["planned_requests"], 60)

    def test_paired_metrics_exclude_missing_and_unanswerable_sources(self):
        hit = {
            "expected_document_count": 1,
            "expected_document_hits": 1,
            "first_expected_source_rank": 1,
        }
        miss = {**hit, "expected_document_hits": 0, "first_expected_source_rank": None}
        unanswerable = {**miss, "expected_document_count": 0}

        def observation(kind, a, b):
            return {
                "endpoint": "retrieval",
                "question_type": kind,
                "versions": {
                    "baseline": {
                        "source_diagnostic": a,
                        "application_success": True,
                        "latency_seconds": 1,
                    },
                    TRIALS[0]: {
                        "source_diagnostic": b,
                        "application_success": b is not None,
                        "latency_seconds": 2 if b is not None else None,
                    },
                },
            }

        result = paired_metrics(
            [
                observation("conceptual", hit, miss),
                observation("conceptual", miss, hit),
                observation("conceptual", hit, None),
                observation("unanswerable", unanswerable, unanswerable),
            ]
        )["retrieval"]
        self.assertEqual(result["planned_pairs"], 4)
        self.assertEqual(result["answerable_pairs"], 3)
        self.assertEqual(result["comparable_expected_source_pairs"], 2)
        self.assertEqual(result["any_expected_source_transitions"]["baseline_only"], 1)
        self.assertEqual(result["any_expected_source_transitions"]["paraphrase_only"], 1)
        self.assertEqual(result["baseline_any_hit_rate"], 0.5)
        self.assertEqual(result["paraphrase_any_hit_rate"], 0.5)
        self.assertEqual(result["paired_observed_latency_delta_seconds"]["count"], 3)


class RunTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / "paraphrase"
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

    async def test_complete_run_sends_only_paraphrases(self):
        seen = []

        def handler(request):
            route = "generation" if request.url.path.endswith("completions") else "retrieval"
            c = self.cases[len(seen) // 2]
            self.assertEqual(route, ("generation", "retrieval")[len(seen) % 2])
            payload = json.loads(request.content)
            expected = (
                {"messages": [{"role": "user", "content": c["paraphrase"]}]}
                if route == "generation"
                else {"query": c["paraphrase"]}
            )
            self.assertEqual(payload, expected)
            seen.append(payload)
            if route == "generation":
                return httpx.Response(200, json={"choices": [{"message": {"content": "Answer"}}]})
            return httpx.Response(200, json={"contexts": []})

        result = await self.execute(handler)
        self.assertEqual(len(seen), 60)
        self.assertEqual(result["status"], "executed_pending_review")
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], 525)
        self.assertTrue(result["accounting_reconciled"])
        self.assertEqual(result["new_judge_requests"], 0)
        pair = "baseline__paraphrase-01"
        self.assertEqual(
            result["comparisons"]["generation"][pair]["answer_exact_equal"]["comparable"], 30
        )
        self.assertEqual(
            result["comparisons"]["retrieval"][pair]["context_text_jaccard"]["comparable"], 30
        )
        events = load_jsonl(self.directory / "paraphrase_http_events.jsonl")
        starts = [r for r in events if r["event_kind"] == "http_attempt_started"]
        self.assertEqual(len({r["cache_key"] for r in starts}), 60)
        self.assertEqual({r["trial_id"] for r in starts}, set(TRIALS))
        records = load_jsonl(self.directory / "paraphrase_results.jsonl")
        self.assertEqual(len(records), 60)
        self.assertEqual(records[0]["question"], self.cases[0]["question"])
        self.assertEqual(records[0]["paraphrase"], self.cases[0]["paraphrase"])
        paired = json.loads((self.directory / "paraphrase_paired_summary.json").read_text())
        self.assertEqual(
            paired["paired_metrics"]["retrieval"]["comparable_expected_source_pairs"], 27
        )
        self.assertEqual(paired["semantic_review_status"], "pending_reference_review")
        self.assertEqual(paired["new_judge_requests"], 0)

    async def test_server_failure_preserves_missing_cases(self):
        result = await self.execute(lambda request: httpx.Response(503))
        self.assertEqual(result["status"], "stopped_or_incomplete")
        self.assertEqual(result["experiment_reserved_attempts"], 2)
        self.assertEqual(result["stop_reason"], "unresolved_transient_or_server_failure")
        self.assertTrue(result["accounting_reconciled"])
        self.assertEqual(len(result["unexecuted_cases"]), 59)
        pair = "baseline__paraphrase-01"
        self.assertEqual(
            result["comparisons"]["generation"][pair]["answer_exact_equal"]["comparable"], 0
        )
        paired = json.loads((self.directory / "paraphrase_paired_summary.json").read_text())
        self.assertEqual(
            paired["paired_metrics"]["retrieval"]["comparable_expected_source_pairs"], 0
        )

    async def test_cap_preserved(self):
        calls = 0

        def handler(request):
            nonlocal calls
            calls += 1
            if calls % 2:
                return httpx.Response(503)
            if request.url.path.endswith("completions"):
                return httpx.Response(200, json={"choices": [{"message": {"content": "Answer"}}]})
            return httpx.Response(200, json={"contexts": []})

        result = await self.execute(handler)
        self.assertEqual(calls, 80)
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], STOP)
        self.assertEqual(result["stop_reason"], "RequestBudgetExceeded")
        self.assertTrue(result["accounting_reconciled"])

    async def test_existing_directory_refused(self):
        self.directory.mkdir()
        (self.directory / "paraphrase_config.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "already exists"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))

    async def test_changed_ledger_refused(self):
        self.budget.consume()
        with self.assertRaisesRegex(ValueError, "Expected ledger"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))
