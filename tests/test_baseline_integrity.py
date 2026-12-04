from __future__ import annotations

import base64
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import export_review_artifacts as exporter
from scripts.verify_historical_provenance import verify as verify_history

from literature_eval.artifact_integrity import restore_artifact, verify_snapshot
from literature_eval.canonical_results import load_canonical_results
from literature_eval.baseline_integrity_audit import audit_frozen_dataset

ROOT = Path(__file__).resolve().parents[1]


class CanonicalAndDatasetAuditTests(unittest.TestCase):
    def test_dataset_and_cross_artifact_consistency(self) -> None:
        report = audit_frozen_dataset(ROOT)
        self.assertEqual(report["records"], 100)
        self.assertEqual(report["essential_reference_claims"], 270)
        self.assertEqual(report["source_reviewed_exceptions"], ["Q-092", "Q-096"])
        self.assertEqual(report["literatureexplorer_historical_attempts"], 200)

    def test_canonical_selection_counts_na_and_corrected_means(self) -> None:
        rows, summary = load_canonical_results(ROOT / "review")
        self.assertEqual(len(rows), 1113)
        self.assertEqual(summary["applicable_assessments"], {"primary": 559, "secondary": 466})
        self.assertEqual(summary["not_applicable_standard_rows"], {"primary": 44, "secondary": 44})
        self.assertEqual(summary["historical_standard_rows_excluded"], 30)
        self.assertAlmostEqual(
            summary["answerable_means"]["primary"]["answer_relevancy"],
            0.7487392367896427,
        )
        na = [row for row in rows if not row["applicable"]]
        self.assertEqual(len(na), 88)
        self.assertTrue(all(row["score"] is None for row in na))
        corrected = [
            row for row in rows if row["metric"] == "answer_relevancy" and row["applicable"]
        ]
        self.assertEqual(len(corrected), 186)
        self.assertTrue(all("phase3.7.3.1" in row["source_artifact"] for row in corrected))


class RestorationAndProvenanceTests(unittest.TestCase):
    def test_snapshot_restore_is_atomic_idempotent_and_conflict_safe(self) -> None:
        artifacts = verify_snapshot(ROOT / "review/phase1.8")
        artifact = artifacts["final_rag_requests.jsonl"]
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "restored"
            self.assertEqual(restore_artifact(artifact, destination), "restored")
            self.assertEqual(restore_artifact(artifact, destination), "identical")
            (destination / artifact.name).write_text("conflict", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                restore_artifact(artifact, destination)

    def test_modified_part_and_manifest_mismatch_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            copied = Path(temporary) / "phase"
            shutil.copytree(ROOT / "review/frozen-benchmark", copied)
            manifest = json.loads((copied / "manifest.json").read_text())
            part = copied / manifest["artifacts"][0]["parts"][0]["file"]
            part.write_bytes(part.read_bytes() + b"x")
            with self.assertRaisesRegex(ValueError, "integrity mismatch"):
                verify_snapshot(copied)

    def test_symlinked_destination_and_snapshot_are_rejected(self) -> None:
        artifacts = verify_snapshot(ROOT / "review/phase1.8")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            real = root / "real"
            real.mkdir()
            link = root / "link"
            os.symlink(real, link)
            with self.assertRaises(ValueError):
                restore_artifact(artifacts["final_rag_requests.jsonl"], link)
            snapshot_link = root / "snapshot"
            os.symlink(ROOT / "review/frozen-benchmark", snapshot_link)
            with self.assertRaises(ValueError):
                verify_snapshot(snapshot_link)

    def test_supplementary_historical_provenance(self) -> None:
        report = verify_history(ROOT)
        self.assertEqual(report["status"], "verified")
        self.assertEqual(set(report["snapshots"]), {"phase1.7", "phase2.2"})


class ExportProtectionTests(unittest.TestCase):
    def test_decoded_base64_secret_is_detected(self) -> None:
        secret = b"private-token-value"
        data = json.dumps({"body_base64": base64.b64encode(secret).decode()}).encode()
        with self.assertRaises(ValueError):
            exporter.check_content(data, ".json", [secret])

    def test_existing_snapshot_identity_cannot_be_replaced(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            private = root / "data/private"
            private.mkdir(parents=True)
            source = private / "result.json"
            source.write_text('{"result":"one"}\n', encoding="utf-8")
            with patch.object(exporter, "ROOT", root), patch.object(exporter, "PRIVATE", private):
                first = exporter.export("9.9", [source], False)
                self.assertEqual(exporter.export("9.9", [source], False), first)
                source.write_text('{"result":"two"}\n', encoding="utf-8")
                with self.assertRaises(FileExistsError):
                    exporter.export("9.9", [source], False)


if __name__ == "__main__":
    unittest.main()
