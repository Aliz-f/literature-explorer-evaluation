"""Offline checks for the supplementary 20-question consistency experiment."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.config import RAGSettings
from literature_eval.rag_client import CumulativeRequestBudget, load_jsonl
from literature_eval.system_consistency import load_design
from literature_eval.system_consistency_expansion import (
    START,
    STOP,
    load_expansion,
    plan,
    run,
    verify_initial,
)


async def no_wait(_delay):
    return None


class ExpansionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / "expansion"
        self.budget = CumulativeRequestBudget(STOP, START)
        self.settings = RAGSettings("https://example.invalid", "mock-only")
        self.cases, _, _, _ = load_expansion()

    def test_fixed_design_and_corrected_prior(self):
        initial, _, _, _ = load_design()
        self.assertEqual(len(self.cases), 20)
        self.assertFalse(
            {q["question_id"] for q in initial} & {q["question_id"] for q in self.cases}
        )
        combined = initial + self.cases
        self.assertEqual(
            [sum(q["difficulty"] == d for q in combined) for d in ("easy", "medium", "hard")],
            [9, 12, 9],
        )
        self.assertEqual(len({(q["question_type"], q["difficulty"]) for q in combined}), 16)
        prior, comparisons = verify_initial()
        self.assertEqual(len(prior), 89)
        self.assertEqual(len(comparisons), 20)
        self.assertEqual(plan(self.cases)["planned_requests"], 80)

    async def execute(self, handler):
        return await run(
            self.directory,
            self.settings,
            self.budget,
            transport=httpx.MockTransport(handler),
            sleep=no_wait,
        )

    async def test_complete_run_combined_metrics_and_fresh_identities(self):
        seen = []

        def handler(request):
            route = "generation" if request.url.path.endswith("completions") else "retrieval"
            c = self.cases[(len(seen) % 40) // 2]
            self.assertEqual(route, ("generation", "retrieval")[len(seen) % 2])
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
        self.assertEqual(len(seen), 80)
        self.assertEqual(result["status"], "executed_pending_review")
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], 369)
        self.assertTrue(result["accounting_reconciled"])
        for pair in ("baseline__trial-01", "baseline__trial-02", "trial-01__trial-02"):
            self.assertEqual(
                result["comparisons"]["generation"][pair]["answer_exact_equal"]["comparable"], 20
            )
        combined = json.loads((self.directory / "consistency_combined_summary.json").read_text())
        self.assertEqual(combined["question_count"], 30)
        self.assertEqual(combined["combined_live_attempts"], 120)
        self.assertEqual(
            combined["combined_metrics"]["generation"]["trial-01__trial-02"]["answer_exact_equal"][
                "equal_count"
            ],
            27,
        )
        events = load_jsonl(self.directory / "consistency_http_events.jsonl")
        starts = [r for r in events if r["event_kind"] == "http_attempt_started"]
        self.assertEqual(len({r["cache_key"] for r in starts}), 80)

    async def test_server_failure_stops_without_combined_report(self):
        result = await self.execute(lambda request: httpx.Response(503))
        self.assertEqual(result["stop_reason"], "unresolved_transient_or_server_failure")
        self.assertEqual(result["experiment_reserved_attempts"], 2)
        self.assertFalse((self.directory / "consistency_combined_summary.json").exists())

    async def test_wrong_ledger_refused(self):
        self.budget.consume()
        with self.assertRaisesRegex(ValueError, "Expected ledger"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))

    async def test_existing_directory_refused(self):
        self.directory.mkdir()
        (self.directory / "consistency_config.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "already exists"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))
