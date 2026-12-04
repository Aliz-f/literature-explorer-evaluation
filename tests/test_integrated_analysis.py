"""Offline regression checks for the final Phase 5 evidence and renderers."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from literature_eval.evaluation_visualization import FIGURES, render_figures, verify_figures
from literature_eval.evidence_consolidation import digest
from literature_eval.integrated_analysis import (
    build_analysis,
    serialized_outputs,
    source_summary,
    transitions,
    write_outputs,
)


class Phase5FinalAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analysis = build_analysis()
        cls.system, cls.cases, cls.verdict, cls.charts, cls.summary = cls.analysis

    def test_baseline_and_functionality(self):
        for route in ("generation", "retrieval"):
            row = self.system["baseline"][route]
            self.assertEqual(row["application_successes"], 100)
            self.assertEqual(row["source"]["eligible"], 90)
            self.assertEqual(row["source"]["any_hits"], 83)
            self.assertEqual(row["source"]["all_hits"], 71)
            self.assertAlmostEqual(row["source"]["mrr"], 0.8809259259259259)
            self.assertEqual(row["duplicate_text_excess"], 5)
            self.assertEqual(row["latency_seconds"]["n"], 100)
        self.assertEqual(self.system["baseline"]["identical_ordered_context_pairs"], 98)
        f = self.system["functionality"]
        self.assertEqual((f["inputs"], f["endpoint_cases"], f["attempts"]), (12, 24, 25))
        self.assertEqual(f["status_counts"], {"200": 16, "400": 2, "502": 6})
        self.assertEqual(len(f["blank_cases"]), 8)

    def test_retrievability_and_associations(self):
        retrieval = self.system["retrievability"]
        self.assertEqual(retrieval["combined"]["any_hits"], 107)
        self.assertAlmostEqual(retrieval["combined"]["mrr"], 0.8652777777777777)
        self.assertEqual(retrieval["documents_observed"], 37)
        self.assertEqual(len(retrieval["never_observed"]), 3)
        self.assertEqual(
            [
                retrieval["strategies"][s]["any_hits"]
                for s in ("filename_title", "metadata", "topic")
            ],
            [37, 36, 34],
        )
        for role, expected in (("primary", 0), ("secondary", 0.047142857142857146)):
            g = self.system["associations"][role]["factual_correctness_by_source_group"]
            self.assertEqual(g["any_expected_source_hit"]["n"], 83)
            self.assertEqual(g["no_expected_source_hit"]["n"], 7)
            self.assertAlmostEqual(g["no_expected_source_hit"]["mean"], expected)

    def test_paired_robustness(self):
        r = self.system["robustness"]
        self.assertEqual(sum(v["fresh_endpoint_rows"] for v in r.values()), 300)
        self.assertEqual(sum(v["pair_rows"] for v in r.values()), 400)
        for route in ("generation", "retrieval"):
            m = r["multilingual"]["routes"][route]["trials"]
            self.assertEqual(m["finnish-01"]["baseline_source"]["any_hits"], 18)
            self.assertEqual(m["finnish-01"]["variant_source"]["any_hits"], 12)
            self.assertEqual(m["persian-01"]["variant_source"]["any_hits"], 13)
            self.assertEqual(m["finnish-01"]["any_hit_transitions"]["lost"], 6)
            s = r["source_explicit"]["routes"][route]["trials"]["source-explicit-01"]
            self.assertEqual(s["any_hit_transitions"]["gained"], 1)
            self.assertEqual(s["variant_source"]["all_hits"], 16)
            p = r["paraphrase"]["routes"][route]["trials"]["paraphrase-01"]
            self.assertEqual(p["variant_source"]["any_hits"], 23)
            self.assertEqual(p["variant_source"]["all_hits"], 20)
        c = r["consistency"]["routes"]["generation"]["pooled_pair_descriptive"]
        p = r["paraphrase"]["routes"]["generation"]["pooled_pair_descriptive"]
        self.assertEqual(c["answer_exact_equal"]["equal_count"], 44)
        self.assertEqual(p["answer_exact_equal"]["equal_count"], 5)
        self.assertAlmostEqual(c["answer_token_jaccard"]["mean"], 0.8996393401002005)
        self.assertAlmostEqual(p["answer_token_jaccard"]["mean"], 0.5020138541869371)

    def test_case_evidence_and_verdict(self):
        by_id = {c["case_id"]: c for c in self.cases}
        self.assertEqual(len(by_id), 13)
        self.assertEqual(len(by_id["F-whitespace"]["observations"]), 6)
        for case in self.cases:
            if case["unit"] != "question_case_study":
                continue
            for obs in case["observations"]:
                self.assertIn(obs["verified_anchor"].casefold(), obs["answer"].casefold())
                self.assertTrue(obs["raw_response_record_reference"])
        evidence = by_id["Q-090"]["observations"][-1]["context_evidence"]
        self.assertTrue(evidence["literal_whitespace_normalized_matches"]["six dimensions"])
        q33 = by_id["Q-033"]["observations"][0]["context_evidence"]
        self.assertFalse(any(q33["literal_whitespace_normalized_matches"].values()))
        self.assertEqual(
            self.verdict["verdict"], "conditional_prototype_only_not_unrestricted_production"
        )
        for recommendation in self.verdict["recommendations"]:
            self.assertTrue(set(recommendation["evidence_ids"]) <= by_id.keys())
            self.assertTrue(recommendation["future_check"])
        self.assertEqual(self.summary["target_attempts"], 645)
        self.assertEqual(
            self.summary["network_requests"], {"target": 0, "judge": 0, "embedding": 0}
        )

    def test_source_edge_cases(self):
        empty = {
            "expected_document_count": 0,
            "expected_document_hits": 0,
            "first_expected_source_rank": None,
        }
        miss = {**empty, "expected_document_count": 1}
        hit = {**miss, "expected_document_hits": 1, "first_expected_source_rank": 2}
        self.assertIsNone(source_summary([empty])["mrr"])
        self.assertEqual(source_summary([empty, miss, hit])["mrr"], 0.25)
        self.assertEqual(
            transitions([empty, miss, hit], [empty, hit, miss]),
            {"both_hit": 0, "lost": 1, "gained": 1, "neither_hit": 0},
        )
        with self.assertRaises(ValueError):
            transitions([miss], [empty])

    def test_serialization_and_output_protection(self):
        outputs = serialized_outputs(self.analysis)
        self.assertEqual(outputs, serialized_outputs(self.analysis))
        manifest = json.loads(outputs["phase5_final_analysis_manifest.json"])
        for entry in manifest["artifacts"]:
            self.assertEqual(entry["sha256"], digest(outputs[entry["file"]]))
            self.assertEqual(entry["bytes"], len(outputs[entry["file"]]))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = write_outputs(root, self.analysis)
            self.assertEqual(path, write_outputs(root, self.analysis))
            target = path / "phase5_readiness.json"
            target.write_text("conflict", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                write_outputs(root, self.analysis)

    def test_render_and_verify_figures(self):
        chart_pin = digest(serialized_outputs(self.analysis)["phase5_chart_data.json"])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = render_figures(root, self.charts, chart_pin)
            self.assertEqual(len(manifest["artifacts"]), 2 * len(FIGURES))
            directory = root / "results/private/integrated-analysis/figures"
            self.assertEqual(verify_figures(directory, chart_pin), manifest)
            self.assertEqual(render_figures(root, self.charts, chart_pin), manifest)
            target = directory / manifest["artifacts"][0]["file"]
            target.write_bytes(b"corrupted")
            with self.assertRaises(ValueError):
                verify_figures(directory, chart_pin)
