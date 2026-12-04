"""Focused offline regression tests for the Phase 4.8.1 supplement."""

from __future__ import annotations

import unittest

from literature_eval.system_robustness_analysis import (
    build_supplementary,
    functionality_rows,
    source_metric_rows,
)


class SupplementarySynthesisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_supplementary()

    def test_verified_robustness_metrics_and_denominators(self):
        for endpoint in ("generation", "retrieval"):
            multilingual = self.report["multilingual_source_metrics"][endpoint]
            finnish = multilingual["finnish"]
            persian = multilingual["persian"]
            self.assertEqual(finnish["baseline"]["answerable_questions"], 18)
            self.assertEqual(finnish["baseline"]["any_source_hits"], 18)
            self.assertEqual(finnish["baseline"]["all_source_hits"], 15)
            self.assertEqual(finnish["variant"]["any_source_hits"], 12)
            self.assertEqual(finnish["variant"]["all_source_hits"], 9)
            self.assertAlmostEqual(finnish["variant"]["mrr"], 0.6296296296296297)
            self.assertEqual(persian["variant"]["any_source_hits"], 13)
            self.assertEqual(persian["variant"]["all_source_hits"], 11)
            self.assertAlmostEqual(persian["variant"]["mrr"], 0.6851851851851851)
            self.assertEqual(sum(finnish["any_source_transitions"].values()), 18)
            self.assertEqual(sum(persian["all_source_transitions"].values()), 18)

            source = self.report["source_explicit_metrics"][endpoint]["source_explicit"]
            self.assertEqual(source["baseline"]["answerable_questions"], 20)
            self.assertEqual(source["baseline"]["any_source_hits"], 18)
            self.assertEqual(source["variant"]["any_source_hits"], 19)
            self.assertEqual(source["baseline"]["all_source_hits"], 15)
            self.assertEqual(source["variant"]["all_source_hits"], 16)
            self.assertAlmostEqual(source["baseline"]["mrr"], 0.9)
            self.assertAlmostEqual(source["variant"]["mrr"], 0.95)
            self.assertEqual(sum(source["any_source_transitions"].values()), 20)

    def test_functionality_closure_accounting_and_csv_rows(self):
        functionality = self.report["functionality_aggregate"]
        self.assertEqual(functionality["initial_stage"]["recorded_endpoint_cases"], 3)
        self.assertEqual(len(functionality["initial_stage"]["missing_endpoint_cases"]), 5)
        self.assertEqual(functionality["continuation_stage"]["recorded_endpoint_cases"], 5)
        self.assertEqual(functionality["continuation_stage"]["remaining_initial_missing_cases"], [])
        self.assertEqual(functionality["combined"]["endpoint_cases"], 24)
        self.assertEqual(functionality["combined"]["reserved_attempts"], 25)
        self.assertEqual(
            functionality["combined"]["status_counts"], {"200": 16, "400": 2, "502": 6}
        )
        accounting = self.report["chronological_request_accounting"]
        self.assertEqual(accounting[0]["cumulative_start"], 0)
        self.assertEqual(accounting[-1]["cumulative_end"], 645)
        self.assertEqual(len(source_metric_rows(self.report)), 12)
        self.assertEqual(len(functionality_rows(self.report)), 3)
        self.assertEqual(self.report["network_requests"], {"target": 0, "judge": 0, "embedding": 0})
