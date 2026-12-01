import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from literature_eval.document_inventory import create_inventory, discover_documents


class DocumentInventoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.source = self.root / "papers"
        self.source.mkdir()

    def tearDown(self):
        self.temporary_directory.cleanup()

    def _write_pdf(self, path: Path, *, title: str = "", author: str = "") -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with pymupdf.open() as document:
            document.new_page().insert_text((72, 72), "Offline fixture")
            document.set_metadata({"title": title, "author": author})
            document.save(path)

    def _run_inventory(self):
        inventory_path = self.root / "output" / "inventory.jsonl"
        summary_path = self.root / "output" / "summary.json"
        summary = create_inventory(
            self.source,
            inventory_path,
            summary_path,
            progress_every=0,
        )
        records = [json.loads(line) for line in inventory_path.read_text().splitlines()]
        return records, summary, inventory_path, summary_path

    def test_discovers_recursively_in_deterministic_order(self):
        (self.source / "z.txt").write_text("z")
        (self.source / "nested").mkdir()
        (self.source / "nested" / "a.txt").write_text("a")

        paths, errors = discover_documents(self.source)

        self.assertEqual(errors, [])
        self.assertEqual(
            [path.relative_to(self.source).as_posix() for path in paths],
            ["nested/a.txt", "z.txt"],
        )

    def test_collects_pdf_metadata_hash_and_summary(self):
        pdf_path = self.source / "paper.PDF"
        self._write_pdf(pdf_path, title="Fixture title", author="Ada Author")

        records, summary, _, summary_path = self._run_inventory()

        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["relative_path"], "paper.PDF")
        self.assertEqual(record["extension"], ".pdf")
        self.assertEqual(record["page_count"], 1)
        self.assertEqual(record["pdf_metadata"]["title"], "Fixture title")
        self.assertEqual(record["pdf_metadata"]["authors"], "Ada Author")
        self.assertIn("format", record["pdf_metadata"])
        self.assertEqual(record["sha256"], hashlib.sha256(pdf_path.read_bytes()).hexdigest())
        self.assertEqual(record["readability_status"], "readable")
        self.assertEqual(summary["readable_pdfs"], 1)
        self.assertEqual(summary["total_pdf_pages"], 1)
        self.assertEqual(json.loads(summary_path.read_text()), summary)

    def test_detects_exact_duplicates_and_missing_metadata(self):
        first = self.source / "a.pdf"
        second = self.source / "nested" / "b.pdf"
        self._write_pdf(first)
        second.parent.mkdir()
        second.write_bytes(first.read_bytes())

        records, summary, _, _ = self._run_inventory()

        self.assertFalse(records[0]["is_duplicate"])
        self.assertTrue(records[1]["is_duplicate"])
        self.assertEqual(records[1]["duplicate_of"], "a.pdf")
        self.assertEqual(summary["duplicate_files"], 1)
        self.assertEqual(summary["documents_with_missing_pdf_metadata"], 2)
        self.assertEqual(summary["duplicate_groups"][0]["files"], ["a.pdf", "nested/b.pdf"])

    def test_records_unreadable_pdf_without_stopping(self):
        (self.source / "broken.pdf").write_bytes(b"not a PDF")
        (self.source / "notes.txt").write_text("plain text")

        records, summary, _, _ = self._run_inventory()

        broken = records[0]
        self.assertEqual(broken["readability_status"], "unreadable")
        self.assertIsNone(broken["page_count"])
        self.assertRegex(broken["errors"][0], "PDF read error")
        self.assertEqual(records[1]["readability_status"], "readable")
        self.assertEqual(summary["unreadable_pdfs"], 1)
        self.assertEqual(summary["files_by_format"], {".pdf": 1, ".txt": 1})

    def test_repeated_runs_produce_identical_outputs(self):
        self._write_pdf(self.source / "paper.pdf", title="Title", author="Author")

        _, _, inventory_path, summary_path = self._run_inventory()
        first_inventory = inventory_path.read_bytes()
        first_summary = summary_path.read_bytes()
        self._run_inventory()

        self.assertEqual(inventory_path.read_bytes(), first_inventory)
        self.assertEqual(summary_path.read_bytes(), first_summary)

    def test_rejects_missing_source_directory(self):
        with self.assertRaises(FileNotFoundError):
            create_inventory(
                self.root / "missing",
                self.root / "inventory.jsonl",
                self.root / "summary.json",
            )

    def test_rejects_output_inside_source_before_processing(self):
        (self.source / "paper.txt").write_text("source must not be processed")
        summary_path = self.root / "output" / "summary.json"

        with (
            patch(
                "literature_eval.document_inventory.discover_documents",
                side_effect=AssertionError("discovery must not start"),
            ),
            self.assertRaisesRegex(ValueError, "outside the source directory"),
        ):
            create_inventory(
                self.source,
                self.source / "inventory.jsonl",
                summary_path,
            )

        self.assertFalse(summary_path.exists())

    def test_rejects_symlinked_output_directory_inside_source(self):
        output_link = self.root / "output-link"
        output_link.symlink_to(self.source, target_is_directory=True)

        with self.assertRaisesRegex(ValueError, "outside the source directory"):
            create_inventory(
                self.source,
                output_link / "inventory.jsonl",
                self.root / "summary.json",
            )

        self.assertFalse((self.source / "inventory.jsonl").exists())

    def test_rejects_outputs_that_resolve_to_same_location(self):
        output = self.root / "output.json"
        output_alias = self.root / "output-alias.json"
        output.write_text("unchanged")
        output_alias.symlink_to(output)

        with self.assertRaisesRegex(ValueError, "resolve to the same location"):
            create_inventory(self.source, output, output_alias)

        self.assertEqual(output.read_text(), "unchanged")

    def test_rejects_temporary_path_colliding_with_requested_output(self):
        inventory_path = self.root / "inventory.jsonl"
        summary_path = self.root / ".inventory.jsonl.tmp"

        with self.assertRaisesRegex(ValueError, "Output path collision"):
            create_inventory(self.source, inventory_path, summary_path)

        self.assertFalse(inventory_path.exists())
        self.assertFalse(summary_path.exists())

    def test_rejects_symlinked_temporary_path_collision(self):
        inventory_path = self.root / "inventory.jsonl"
        summary_path = self.root / "summary.json"
        inventory_temporary_path = self.root / ".inventory.jsonl.tmp"
        inventory_temporary_path.symlink_to(summary_path)

        with self.assertRaisesRegex(ValueError, "Output path collision"):
            create_inventory(self.source, inventory_path, summary_path)

        self.assertTrue(inventory_temporary_path.is_symlink())
        self.assertFalse(inventory_path.exists())
        self.assertFalse(summary_path.exists())

    def test_rejects_symlinked_temporary_path_without_collision(self):
        inventory_path = self.root / "inventory.jsonl"
        summary_path = self.root / "summary.json"
        unrelated_target = self.root / "unrelated.txt"
        unrelated_target.write_text("unchanged")
        (self.root / ".inventory.jsonl.tmp").symlink_to(unrelated_target)

        with self.assertRaisesRegex(ValueError, "must not be a symbolic link"):
            create_inventory(self.source, inventory_path, summary_path)

        self.assertEqual(unrelated_target.read_text(), "unchanged")
        self.assertFalse(inventory_path.exists())
        self.assertFalse(summary_path.exists())


if __name__ == "__main__":
    unittest.main()
