"""Small fail-closed tests for evidence auditing and manifest integrity."""

import base64
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EvidenceExportTests(unittest.TestCase):
    def test_exact_value_and_encoded_body(self):
        builder = load_script("export_evidence")
        secret = b"synthetic-private-value"
        self.assertIsNotNone(builder.scan_bytes(b"x" + secret, (secret,)))
        raw = json.dumps({"body_base64": base64.b64encode(secret).decode()}).encode()
        self.assertIsNotNone(builder.scan_bytes(raw, (secret,)))
        self.assertIsNone(builder.scan_bytes(b"ordinary content", (secret,)))

    def test_package_manifest_detects_changes(self):
        verifier = load_script("verify_evidence")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "data.json"
            path.write_bytes(b"{}")
            entry = {"path": "data.json", "bytes": 2, "sha256": verifier.digest(b"{}")}
            (root / "manifest.json").write_text(json.dumps({"files": [entry]}), encoding="utf-8")
            self.assertEqual(verifier.verify_manifest(root), 1)
            path.write_bytes(b"[]")
            with self.assertRaises(ValueError):
                verifier.verify_manifest(root)

    def test_request_view_keeps_exact_payload_and_retry(self):
        from literature_eval.evidence_layout import request_view, rows

        original = {
            "record_id": "record",
            "question_id": "F-002",
            "endpoint": "generation",
            "retry_index": 1,
            "request": {"route": "/v1/chat/completions", "payload": {"messages": []}},
            "provenance": {"trial_id": "trial-01"},
            "response": {"status_code": 502},
        }
        result = rows(request_view(json.dumps(original).encode()))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["request"], original["request"])
        self.assertEqual(result[0]["retry_index"], 1)
        self.assertNotIn("response", result[0])
