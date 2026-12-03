from __future__ import annotations

import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import export_review_artifacts as exporter


class ReviewExportTests(unittest.TestCase):
    def test_phase18_preset_contains_only_finalization_artifacts(self) -> None:
        self.assertEqual(
            exporter.PHASE18_REQUIRED,
            (
                "final_evaluation_dataset.jsonl",
                "final_rag_requests.jsonl",
                "final_dataset_summary.json",
                "final_dataset_manifest.json",
                "final_dataset_exceptions.jsonl",
                "final_dataset_distribution.csv",
            ),
        )

    def test_phase22_preset_contains_collection_artifacts(self) -> None:
        self.assertEqual(
            exporter.PHASE22_REQUIRED,
            (
                "rag_raw_responses.jsonl",
                "rag_collection_results.jsonl",
                "rag_http_events.jsonl",
                "rag_collection_summary.json",
                "rag_collection_config.json",
                "rag_response_schema_observations.json",
                "rag_collection_issues.jsonl",
            ),
        )

    def test_phase32_and_phase34_presets_are_private_evaluation_artifacts(self) -> None:
        self.assertEqual(
            exporter.PHASE32_REQUIRED,
            ("ragas_evaluation_inputs.jsonl", "ragas_preparation_summary.json"),
        )
        self.assertIn("ragas_scores.jsonl", exporter.PHASE34_REQUIRED)
        self.assertIn("ragas_http_events.jsonl", exporter.PHASE34_REQUIRED)
        self.assertIn("ragas_direct_relevancy_results.jsonl", exporter.PHASE34_REQUIRED)
        self.assertIn("ragas_direct_relevancy_results.jsonl", exporter.PHASE344_REQUIRED)
        self.assertEqual(exporter.PHASE344_REQUIRED, exporter.PHASE34_REQUIRED)
        self.assertIn("ragas_methodology_calibration_summary.json", exporter.PHASE3411_OPTIONAL)
        self.assertIn(
            "ragas_methodology_calibration_http_events.jsonl",
            exporter.PHASE3411_OPTIONAL,
        )

    def test_jsonl_sanitization_preserves_embedded_u2028_as_one_record(self) -> None:
        source = (
            json.dumps({"id": 1, "text": "before\u2028after"}, ensure_ascii=False) + "\n"
        ).encode()
        sanitized = exporter.sanitize_review_artifact(source, ".jsonl", [])
        self.assertEqual(len(exporter._physical_jsonl_lines(sanitized)), 1)
        self.assertEqual(json.loads(sanitized)["text"], "before\u2028after")

    def test_phase22_sanitizes_text_and_base64_without_changing_source(self) -> None:
        secret = b"https://private.example.invalid"
        row = {
            "base_url": secret.decode(),
            "response": {
                "body_text": secret.decode(),
                "body_base64": base64.b64encode(secret).decode(),
            },
        }
        original = (json.dumps(row) + "\n").encode()
        sanitized = exporter.sanitize_review_artifact(original, ".jsonl", [secret])
        self.assertNotIn(secret, sanitized)
        exported = json.loads(sanitized)
        self.assertIsNone(exported["base_url"])
        decoded = base64.b64decode(exported["response"]["body_base64"])
        self.assertNotIn(secret, decoded)
        self.assertEqual((json.dumps(row) + "\n").encode(), original)

    def test_round_trip_large_utf8_file(self) -> None:
        data = ("αβγ " * 120000).encode("utf-8")
        parts = exporter.split_parts(data)
        self.assertEqual(b"".join(parts), data)
        self.assertGreater(len(parts), 1)
        for part in parts:
            self.assertLessEqual(len(part), exporter.MAX_PART_BYTES)
            part.decode("utf-8")

    def test_refuses_sensitive_content(self) -> None:
        with self.assertRaises(ValueError):
            exporter.check_content(b'{"api_key":"example"}', ".json", [])
        with self.assertRaises(ValueError):
            exporter.check_content(b'{"note":"private-secret"}', ".json", [b"private-secret"])

    def test_exports_manifest_and_preserves_input(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            private = root / "data/private"
            private.mkdir(parents=True)
            source = private / "results.jsonl"
            data = (json.dumps({"result": "ok"}) + "\n").encode() * 30000
            source.write_bytes(data)
            with patch.object(exporter, "ROOT", root), patch.object(exporter, "PRIVATE", private):
                target = exporter.export("1.7", [source], False)
                manifest = json.loads((target / "manifest.json").read_text())
                artifact = manifest["artifacts"][0]
                rebuilt = b"".join(
                    (target / part["file"]).read_bytes() for part in artifact["parts"]
                )
                self.assertEqual(rebuilt, data)
                self.assertEqual(artifact["sha256"], exporter.digest(data))
                self.assertEqual(source.read_bytes(), data)
                with self.assertRaises(ValueError):
                    exporter.safe_source(root / ".env")
                with self.assertRaises(ValueError):
                    exporter.export("../escape", [source], False)


if __name__ == "__main__":
    unittest.main()
