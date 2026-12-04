"""Offline regression checks for the Phase 5.1 evidence handoff."""

from __future__ import annotations

import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from literature_eval.evidence_consolidation import (
    TABLE_COUNTS,
    build_evidence,
    digest,
    serialized_outputs,
    write_outputs,
)


class Phase5EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables, cls.summary = build_evidence()

    def test_baseline_and_canonical_denominators(self):
        questions = self.tables["baseline_questions"]
        scores = self.tables["canonical_scores"]
        self.assertEqual(self.summary["row_counts"], TABLE_COUNTS)
        self.assertEqual(len({q["question_id"] for q in questions}), 100)
        self.assertEqual(sum(q["answerable"] for q in questions), 90)
        self.assertEqual(sum(not q["answerable"] for q in questions), 10)
        self.assertTrue(all(set(q["endpoints"]) == {"generation", "retrieval"} for q in questions))
        self.assertEqual(
            Counter(row["judge_role"] for row in scores if row["applicable"]),
            {"primary": 559, "secondary": 466},
        )
        self.assertEqual(sum(row["score"] is None for row in scores), 88)
        corrected = [
            row
            for row in scores
            if row["reporting_policy"] == "corrected_separate_reverse_requests"
        ]
        self.assertEqual(len(corrected), 186)
        self.assertTrue(all(row["original_score"] is not None for row in corrected))
        question_by_id = {q["question_id"]: q for q in questions}
        for score in scores:
            self.assertEqual(
                question_by_id[score["question_id"]]["scores"][
                    f"{score['judge_role']}_{score['metric']}"
                ],
                score["score"],
            )

    def test_trial_and_pair_denominators_and_links(self):
        trials = self.tables["robustness_trials"]
        pairs = self.tables["robustness_pairs"]
        self.assertEqual(
            Counter(row["experiment"] for row in trials),
            {
                "consistency": 120,
                "paraphrase": 60,
                "multilingual": 80,
                "source_explicit": 40,
            },
        )
        self.assertEqual(
            Counter(row["experiment"] for row in pairs),
            {
                "consistency": 180,
                "paraphrase": 60,
                "multilingual": 120,
                "source_explicit": 40,
            },
        )
        self.assertTrue(all(row["trial_id"] != "baseline" for row in trials))
        index = {
            (row["experiment"], row["question_id"], row["endpoint"], row["trial_id"]): row[
                "raw_response_record_reference"
            ]
            for row in trials
        }
        baseline = {q["question_id"]: q for q in self.tables["baseline_questions"]}
        for row in pairs:
            for side in ("left", "right"):
                trial = row[f"{side}_trial"]
                if trial == "baseline":
                    expected = baseline[row["question_id"]]["endpoints"][row["endpoint"]][
                        "raw_response_record_reference"
                    ]
                else:
                    expected = index[row["experiment"], row["question_id"], row["endpoint"], trial]
                self.assertEqual(row[f"{side}_raw_reference"], expected)

    def test_diagnostics_and_accounting(self):
        functionality = self.tables["functionality_cases"]
        self.assertEqual(
            Counter(row["status_code"] for row in functionality),
            {
                200: 16,
                400: 2,
                502: 6,
            },
        )
        self.assertEqual(sum(row["request_attempts"] for row in functionality), 25)
        retrieval = self.tables["retrievability_probes"]
        self.assertEqual(
            Counter(row["strategy"] for row in retrieval),
            {
                "filename_title": 40,
                "metadata": 40,
                "topic": 40,
            },
        )
        self.assertEqual(
            sum(row["source_diagnostic"]["expected_document_hits"] > 0 for row in retrieval),
            107,
        )
        self.assertEqual(self.summary["target_attempts"], 645)
        self.assertEqual(self.summary["phase4_attempts"], 445)
        self.assertEqual(
            self.summary["network_requests"], {"target": 0, "judge": 0, "embedding": 0}
        )

    def test_deterministic_serialization_and_conflicting_output(self):
        output = serialized_outputs(self.tables, self.summary)
        self.assertEqual(output, serialized_outputs(self.tables, self.summary))
        manifest = json.loads(output["phase5_evidence_manifest.json"])
        for entry in manifest["artifacts"]:
            data = output[entry["file"]]
            self.assertEqual(len(data), entry["bytes"])
            self.assertEqual(digest(data), entry["sha256"])
            self.assertEqual(len(data.split(b"\n")) - 1, TABLE_COUNTS[Path(entry["file"]).stem])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = write_outputs(root, self.tables, self.summary)
            self.assertEqual(path, write_outputs(root, self.tables, self.summary))
            (path / "baseline_questions.jsonl").write_text("conflict", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                write_outputs(root, self.tables, self.summary)
            self.assertEqual((path / "baseline_questions.jsonl").read_text(), "conflict")
