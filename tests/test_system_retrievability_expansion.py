"""Offline checks for the 80 supplementary retrieval probes."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.config import RAGSettings
from literature_eval.rag_client import CumulativeRequestBudget
from literature_eval.system_retrievability_expansion import (
    START,
    STOP,
    combined_report,
    load_expansion,
    original_records,
    run,
    verify_previous,
)


async def no_wait(_delay):
    return None


class ExpansionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name) / "expansion"
        self.budget = CumulativeRequestBudget(STOP, START)
        self.settings = RAGSettings("https://example.invalid", "mock-only")
        self.cases, _, self.baseline = load_expansion()

    def test_fixed_design_and_prior(self):
        self.assertEqual(len(self.cases), 80)
        self.assertEqual(len({r["question"] for r in self.cases}), 80)
        for strategy in ("metadata", "topic"):
            self.assertEqual(
                len({r["document_id"] for r in self.cases if r["strategy"] == strategy}), 40
            )
        self.assertEqual(len(verify_previous()), 185)

    def test_unrecorded_not_counted_as_valid_misses(self):
        summary = combined_report(original_records(), [], self.baseline)
        self.assertEqual(summary["strategies"]["metadata"]["valid_responses"], 0)
        self.assertEqual(summary["strategies"]["topic"]["misses_among_valid"], 0)
        self.assertEqual(summary["unique_documents_hit_by_any_targeted_probe"], 37)
        self.assertEqual(summary["combined_probe_metrics"]["planned"], 120)

    async def execute(self, handler):
        return await run(
            self.directory,
            self.settings,
            self.budget,
            transport=httpx.MockTransport(handler),
            sleep=no_wait,
        )

    async def test_complete_run_and_strategy_metrics(self):
        seen = []

        def handler(request):
            case = self.cases[len(seen)]
            self.assertTrue(request.url.path.endswith("/v1/context"))
            self.assertEqual(json.loads(request.content), {"query": case["question"]})
            seen.append(case)
            return httpx.Response(
                200, json={"contexts": [{"text": "first", "source": case["canonical_pdf_path"]}]}
            )

        result = await self.execute(handler)
        self.assertEqual(len(seen), 80)
        self.assertEqual(result["status"], "executed_pending_review")
        self.assertEqual(result["project_wide_cumulative_reserved_attempts"], 465)
        self.assertTrue(result["accounting_reconciled"])
        report = json.loads((self.directory / "retrievability_combined_summary.json").read_text())
        self.assertEqual(report["combined_probe_metrics"]["hits"], 117)
        self.assertEqual(report["unique_documents_hit_by_any_targeted_probe"], 40)
        self.assertEqual(len(report["previously_unobserved_target_hits"]), 3)

    async def test_server_failure_preserves_partial(self):
        result = await self.execute(lambda request: httpx.Response(503))
        self.assertEqual(result["experiment_reserved_attempts"], 2)
        self.assertEqual(result["stop_reason"], "unresolved_transient_or_server_failure")
        self.assertTrue(result["accounting_reconciled"])
        report = json.loads((self.directory / "retrievability_combined_summary.json").read_text())
        self.assertEqual(report["strategies"]["topic"]["recorded"], 0)

    async def test_wrong_ledger_refused(self):
        self.budget.consume()
        with self.assertRaisesRegex(ValueError, "Expected ledger"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))

    async def test_existing_directory_refused(self):
        self.directory.mkdir()
        (self.directory / "retrievability_config.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "already exists"):
            await self.execute(lambda request: self.fail("Unexpected dispatch"))
