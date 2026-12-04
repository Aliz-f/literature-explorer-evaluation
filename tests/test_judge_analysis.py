from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts import analyze_judge_results as analysis


class Phase3AnalysisTests(unittest.TestCase):
    def test_tied_ranks_and_constant_correlation(self):
        self.assertEqual(analysis.ranks([4, 1, 4, 2]), [3.5, 1, 3.5, 2])
        self.assertIsNone(analysis.correlation([1, 1], [1, 2]))

    def test_paired_statistics(self):
        result = analysis.paired_statistics(
            [
                {"question_id": "Q-001", "primary": 0.0, "secondary": 0.5},
                {"question_id": "Q-002", "primary": 1.0, "secondary": 0.5},
            ]
        )
        self.assertEqual(result["n"], 2)
        self.assertEqual(result["secondary_minus_primary_mean"], 0)
        self.assertEqual(result["mean_absolute_difference"], 0.5)
        self.assertEqual(result["absolute_difference_at_least_0_3"], 2)
        self.assertIsNone(result["pearson"])

    def test_numeric_fields_require_context_and_uncertainty(self):
        full = analysis.check_requested_fields(
            "Q-081", "Latency 32.67 ± 10.13 seconds. Shaders achieved 44.1 FPS."
        )
        self.assertTrue(all(full.values()))
        missing = analysis.check_requested_fields("Q-081", "32.67 seconds and 44.1 FPS.")
        self.assertFalse(missing["latency_with_uncertainty"])
        self.assertTrue(missing["fps"])

    def test_numeric_field_uses_correct_category(self):
        fields = analysis.check_requested_fields(
            "Q-085", "wooden level 8.5×; stone level 15.3×; iron level 6.4×"
        )
        self.assertEqual(fields, {"wooden": False, "stone": False, "iron": True})

    def test_duplicate_keys_rejected(self):
        with self.assertRaises(ValueError):
            analysis.keyed([{"q": 1}, {"q": 1}], ("q",))

    def test_snapshot_reassembles_and_rejects_modified_part(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            chunks = [b"first\n", b"second\n"]
            parts = []
            for index, chunk in enumerate(chunks):
                name = f"part{index}.jsonl"
                (directory / name).write_bytes(chunk)
                parts.append({"file": name, "bytes": len(chunk), "sha256": analysis.digest(chunk)})
            full = b"".join(chunks)
            manifest = {
                "artifacts": [
                    {
                        "artifact": "test.jsonl",
                        "bytes": len(full),
                        "sha256": analysis.digest(full),
                        "parts": parts,
                    }
                ]
            }
            (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            self.assertEqual(analysis.read_snapshot(directory), ({"test.jsonl": full}, 2))
            (directory / "part1.jsonl").write_bytes(b"change\n")
            with self.assertRaises(ValueError):
                analysis.read_snapshot(directory)


if __name__ == "__main__":
    unittest.main()
