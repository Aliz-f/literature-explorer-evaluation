import hashlib
import json
import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
