"""Regression coverage for stable archive identities after descriptive renaming."""

import tempfile
import unittest
from pathlib import Path

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.historical_paths import ARCHIVE_NAMES, archive_identity, archive_path

ROOT = Path(__file__).resolve().parents[1]


class HistoricalPathTests(unittest.TestCase):
    def test_named_and_legacy_lookup_have_same_evidence(self):
        old = ROOT / "review/phase1.8"
        new = ROOT / "review/frozen-benchmark"
        self.assertEqual(archive_path(old), new)
        self.assertEqual(verify_snapshot(old), verify_snapshot(new))

    def test_names_are_unique_and_reversible(self):
        self.assertEqual(len(set(ARCHIVE_NAMES.values())), len(ARCHIVE_NAMES))
        for old, name in ARCHIVE_NAMES.items():
            self.assertEqual(archive_identity(name), old)

    def test_ambiguous_layout_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            old = root / "phase1.8"
            old.mkdir()
            (root / "frozen-benchmark").mkdir()
            with self.assertRaises(ValueError):
                archive_path(old)
