from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from literature_eval.artifact_integrity import VerifiedArtifact
from literature_eval.system_analysis import (
    ROOT,
    analyze,
    context_details,
    distribution,
    read_pinned,
    source_index,
    source_key,
    unique_index,
    write_report,
)


class SystemAnalysisTests(unittest.TestCase):
    def test_distribution_and_missing_values(self) -> None:
        self.assertEqual(distribution([1, 2, 3])["median"], 2)
        self.assertAlmostEqual(distribution([1, 2, 3])["p95"], 2.9)
        self.assertIsNone(distribution([])["p95"])

    def test_exact_duplicate_text_and_source_identity(self) -> None:
        contexts = [
            {"text": "same text", "source_identifier": "one.pdf"},
            {"text": "same\n text", "source_identifier": "ONE.pdf"},
            {"text": "Same text", "source_identifier": "outside.pdf"},
            {"text": " ", "source_identifier": None},
            {"text": "unique", "source_identifier": "ambiguous.pdf"},
        ]
        result = context_details(
            contexts, {"one.pdf": {"d1"}, "ambiguous.pdf": {"d1", "d2"}}, {"d1", "d2"}
        )
        self.assertEqual(result["duplicate_text_excess"], 1)
        self.assertEqual(result["nonempty_text_count"], 4)
        self.assertEqual(result["expected_document_hits"], 1)
        self.assertEqual(result["first_expected_source_rank"], 1)
        self.assertEqual(result["missing_source_chunks"], 1)
        self.assertEqual(result["unmatched_source_chunks"], 1)
        self.assertEqual(result["ambiguous_source_chunks"], 1)

    def test_no_expected_source_and_no_chunks(self) -> None:
        result = context_details([], {}, set())
        self.assertEqual(result["chunk_count"], 0)
        self.assertEqual(result["expected_document_count"], 0)
        self.assertIsNone(result["first_expected_source_rank"])

    def test_source_aliases_do_not_guess_ambiguous_names(self) -> None:
        dataset = [
            {
                "source_documents": [
                    {"document_id": "d1", "canonical_pdf_path": "dir/A.pdf"},
                    {"document_id": "d2", "canonical_pdf_path": "other/a.pdf"},
                ]
            }
        ]
        aliases, selected = source_index(dataset)
        self.assertEqual(selected, {"d1", "d2"})
        self.assertEqual(aliases["a.pdf"], {"d1", "d2"})
        self.assertIsNone(source_key("https://example.invalid/a.pdf"))

    def test_independent_pin_rejects_replaced_snapshot_artifact(self) -> None:
        artifact = VerifiedArtifact(
            name="final_evaluation_dataset.jsonl",
            data=b"modified",
            sha256="0" * 64,
            source="fixture",
            snapshot="phase1.8",
            sanitized_review_copy=False,
        )
        with (
            patch(
                "literature_eval.system_analysis.verify_snapshot",
                return_value={artifact.name: artifact},
            ),
            self.assertRaisesRegex(ValueError, "Approved fingerprint mismatch"),
        ):
            read_pinned(ROOT)

    def test_duplicate_record_ids_fail_closed(self) -> None:
        with self.assertRaises(ValueError):
            unique_index([{"id": 1}, {"id": 1}], lambda row: row["id"])

    def test_report_is_idempotent_and_refuses_conflicting_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = write_report(root, {"result": 1})
            self.assertEqual(write_report(root, {"result": 1}), path)
            with self.assertRaises(FileExistsError):
                write_report(root, {"result": 2})


class FrozenSystemAnalysisTests(unittest.TestCase):
    def test_full_frozen_baseline_without_network(self) -> None:
        report = analyze(ROOT)
        self.assertEqual(report["historical_http_attempts"], 200)
        self.assertEqual(report["new_target_requests"], 0)
        self.assertEqual(report["new_judge_requests"], 0)
        self.assertEqual(len(report["observations"]), 200)
        self.assertEqual(report["historical_cache_hits_in_normalized_results"], 12)
        for route in ("generation", "retrieval"):
            summary = report["endpoint_summary"][route]
            self.assertEqual(summary["response_count"], 100)
            self.assertEqual(summary["http_successes"], 100)
            self.assertEqual(summary["parse_successes"], 100)
            self.assertEqual(summary["json_successes"], 100)
            self.assertEqual(summary["historical_latency_seconds"]["count"], 100)
            self.assertEqual(summary["chunk_counts"]["median"], 5)
            self.assertEqual(summary["expected_source_eligible_questions"], 90)
            self.assertEqual(len(report["document_coverage"][route]), 40)
        self.assertEqual(report["context_comparison"]["comparable_pairs"], 100)
        self.assertEqual(report["context_comparison"]["identical_pairs"], 98)
        self.assertAlmostEqual(
            report["endpoint_summary"]["generation"]["historical_latency_seconds"]["median"],
            1.0246906954999986,
        )
        self.assertAlmostEqual(
            report["endpoint_summary"]["retrieval"]["historical_latency_seconds"]["median"],
            0.33447081600002093,
        )
