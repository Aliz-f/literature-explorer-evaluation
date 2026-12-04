"""Offline regression tests for the pinned Phase 5 statistics."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from literature_eval.metric_statistics import (
    abstention_agreement,
    build_statistics,
    correlation,
    describe,
    digest,
    histogram,
    metric_summary,
    serialized_outputs,
    tied_ranks,
    write_outputs,
)


class Phase5StatisticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables, cls.summary = build_statistics()

    def test_denominators_and_applicability(self):
        self.assertEqual(
            self.summary["row_counts"],
            {
                "phase5_metric_overall": 24,
                "phase5_metric_subgroups": 322,
                "phase5_judge_pairs": 466,
                "phase5_judge_agreement": 8,
            },
        )
        overall = self.tables["phase5_metric_overall"]
        for row in overall:
            self.assertEqual(row["missing_count"], 0)
            self.assertEqual(row["n"], row["observed_count"])
            self.assertEqual(
                row["question_count"], row["applicable_count"] + row["not_applicable_count"]
            )
            self.assertEqual(sum(row["histogram"].values()), row["n"])
            if row["scope"] == "answerable":
                self.assertEqual(row["n"], 90)
            if row["scope"] == "unanswerable" and row["metric"] == "factual_correctness":
                self.assertEqual(row["n"], 0)
                self.assertIsNone(row["mean"])
        self.assertEqual(self.summary["target_attempts"], 645)
        self.assertEqual(
            self.summary["network_requests"], {"target": 0, "judge": 0, "embedding": 0}
        )

    def test_descriptive_edge_cases(self):
        self.assertIsNone(describe([])["mean"])
        self.assertIsNone(describe([1])["sample_sd"])
        self.assertEqual(describe([0, 0.5, 1])["median"], 0.5)
        self.assertEqual(describe([0, 0.5, 1])["iqr"], 0.5)
        self.assertEqual(
            histogram([-0.2, 0, 0.2, 0.4, 0.6, 0.8, 1]),
            {
                "negative": 1,
                "[0,.2)": 1,
                "[.2,.4)": 1,
                "[.4,.6)": 1,
                "[.6,.8)": 1,
                "[.8,1]": 2,
            },
        )
        self.assertEqual(
            describe([0, 0.5, 1], interval_key="test"), describe([0, 0.5, 1], interval_key="test")
        )

    def test_missing_is_not_zero_or_not_applicable(self):
        questions = [{"question_id": "Q-001", "answerable": True}]
        row = metric_summary(questions, {}, "primary", "faithfulness")
        self.assertEqual(row["missing_count"], 1)
        self.assertEqual(row["not_applicable_count"], 0)
        self.assertIsNone(row["mean"])
        row = metric_summary(
            [{"question_id": "Q-091", "answerable": False}], {}, "primary", "faithfulness"
        )
        self.assertEqual(row["missing_count"], 0)
        self.assertEqual(row["not_applicable_count"], 1)
        self.assertIsNone(row["mean"])

    def test_group_scope_and_empty_strata(self):
        strata = self.summary["strata_counts"]
        self.assertEqual(len(strata), 18)
        self.assertEqual(sum(row["question_count"] for row in strata), 100)
        self.assertEqual(sum(row["question_count"] == 0 for row in strata), 2)
        for row in self.tables["phase5_metric_subgroups"]:
            self.assertGreater(row["question_count"], 0)
            self.assertLessEqual(row["observed_count"], row["question_count"])
            self.assertIsNone(row["bootstrap_mean_95"])

    def test_judge_pairing_and_tied_ranks(self):
        self.assertEqual(tied_ranks([3, 1, 1, 2]), [4, 1.5, 1.5, 3])
        self.assertIsNone(correlation([1, 1], [1, 0]))
        self.assertAlmostEqual(correlation([0, 1, 2], [2, 1, 0]), -1)
        summaries = {(r["scope"], r["metric"]): r for r in self.tables["phase5_judge_agreement"]}
        fc = summaries["answerable", "factual_correctness"]
        self.assertEqual(fc["paired_n"], 90)
        self.assertAlmostEqual(fc["primary_mean"], 0.4166666666666667)
        self.assertAlmostEqual(fc["secondary_mean"], 0.512)
        self.assertAlmostEqual(fc["absolute_difference"]["mean"], 0.14022222222222222)
        self.assertEqual(fc["absolute_difference_at_least_0_3"], 11)
        ar = summaries["answerable", "answer_relevancy"]
        self.assertAlmostEqual(ar["pearson"], 0.8825741120616111)
        self.assertEqual(ar["absolute_difference_at_least_0_3"], 4)
        conditional = summaries["conditional_unanswerable", "faithfulness"]
        self.assertEqual(conditional["paired_n"], 3)
        self.assertIsNone(conditional["pearson"])

    def test_abstention_calibration_and_sensitivity(self):
        summaries = {(r["scope"], r["metric"]): r for r in self.tables["phase5_judge_agreement"]}
        a = summaries["unanswerable", "structured_abstention"]
        self.assertEqual(
            (a["both_met"], a["primary_only"], a["secondary_only"], a["neither_met"]), (8, 0, 2, 0)
        )
        self.assertAlmostEqual(a["observed_agreement"], 0.8)
        self.assertAlmostEqual(a["cohen_kappa"], 0)
        self.assertIsNone(abstention_agreement([{"primary": 1, "secondary": 1}])["cohen_kappa"])
        c = self.summary["calibration"]
        self.assertEqual(c["primary"]["fixed_expectations_met"], 12)
        self.assertEqual(c["secondary"]["fixed_expectations_met"], 15)
        self.assertEqual(c["secondary"]["fixed_expectations_evaluated"], 16)
        for role in ("primary", "secondary"):
            self.assertEqual(
                self.summary["answer_relevancy_sensitivity"][role]["answerable"]["n"], 90
            )
            self.assertEqual(
                self.summary["answer_relevancy_sensitivity"][role]["conditional_unanswerable"]["n"],
                3,
            )

    def test_serialization_and_conflict_protection(self):
        output = serialized_outputs(self.tables, self.summary)
        self.assertEqual(output, serialized_outputs(self.tables, self.summary))
        manifest = json.loads(output["phase5_statistics_summary.json"])
        for entry in manifest["artifacts"]:
            data = output[entry["file"]]
            self.assertEqual(entry["bytes"], len(data))
            self.assertEqual(entry["sha256"], digest(data))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = write_outputs(root, self.tables, self.summary)
            self.assertEqual(path, write_outputs(root, self.tables, self.summary))
            target = path / "phase5_metric_overall.jsonl"
            target.write_text("conflict", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                write_outputs(root, self.tables, self.summary)
            self.assertEqual(target.read_text(), "conflict")
