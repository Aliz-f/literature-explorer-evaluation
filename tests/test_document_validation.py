import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from literature_eval.document_validation import (
    ValidationThresholds,
    extract_pdf,
    normalize_comparison_text,
    run_validation,
    stable_document_id,
)


class DocumentValidationTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.private = self.root / "private"
        self.private.mkdir()
        self.inventory = self.private / "inventory.jsonl"
        self.catalog = self.private / "catalog.jsonl"
        self.mapping = self.private / "mapping.jsonl"
        self.output = self.root / "output"
        self.thresholds = ValidationThresholds(
            text_bearing_non_whitespace=10,
            sparse_non_whitespace=5,
            minimum_document_words=3,
            minimum_text_bearing_ratio=0.4,
            ocr_text_bearing_ratio=0.2,
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def _write_pdf(
        self,
        name,
        pages,
        *,
        title="",
        author="",
        subject="",
        image_pages=(),
        title_lines=0,
    ):
        path = self.source / name
        with pymupdf.open() as document:
            for index, text in enumerate(pages):
                page = document.new_page()
                if text:
                    lines = text.splitlines()
                    y = 50
                    for line_number, line in enumerate(lines):
                        font_size = 18 if index == 0 and line_number < title_lines else 11
                        page.insert_text((50, y), line, fontsize=font_size)
                        y += font_size + 8
                if index in image_pages:
                    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), False)
                    pixmap.clear_with(120)
                    page.insert_image(
                        pymupdf.Rect(100, 100, 200, 200), stream=pixmap.tobytes("png")
                    )
            document.set_metadata({"title": title, "author": author, "subject": subject})
            document.save(path)
        return path

    @staticmethod
    def _jsonl(path):
        return [json.loads(line) for line in path.read_text().splitlines() if line]

    def _prepare(self, files, catalog_rows=None, mapping_rows=None):
        inventory_rows = []
        for path in files:
            contents = path.read_bytes()
            try:
                with pymupdf.open(path) as document:
                    page_count = document.page_count
                    metadata = document.metadata or {}
                    metadata["authors"] = metadata.pop("author", None)
                    readability = "readable"
            except Exception:
                page_count = None
                metadata = {"title": None, "authors": None}
                readability = "unreadable"
            inventory_rows.append(
                {
                    "relative_path": path.name,
                    "filename": path.name,
                    "extension": ".pdf",
                    "size_bytes": len(contents),
                    "sha256": hashlib.sha256(contents).hexdigest(),
                    "page_count": page_count,
                    "pdf_metadata": metadata,
                    "readability_status": readability,
                    "errors": [],
                }
            )
        if catalog_rows is None:
            catalog_rows = []
            mapping_rows = []
            for index, record in enumerate(inventory_rows, start=1):
                title = Path(record["relative_path"]).stem.split(" - ", 1)[-1]
                reference = f"Sheet!{index + 2}"
                catalog_rows.append(
                    {
                        "record_index": index,
                        "record_reference": reference,
                        "original": {"title": title},
                        "normalized": {
                            "title": normalize_comparison_text(title),
                            "url": f"https://example.test/{index}",
                            "category": "Science",
                        },
                    }
                )
                mapping_rows.append(
                    {
                        "record_index": index,
                        "record_reference": reference,
                        "catalog_identifier": str(index),
                        "original_catalog_title": title,
                        "category": "Science",
                        "associated_pdf_relative_path": record["relative_path"],
                        "sha256": record["sha256"],
                        "matching_method": "identifier_and_filename_title",
                        "matching_status": "confirmed",
                        "identifier_or_title_inconsistencies": [],
                    }
                )
        self.inventory.write_text(
            "".join(json.dumps(record) + "\n" for record in inventory_rows), encoding="utf-8"
        )
        self.catalog.write_text(
            "".join(json.dumps(record) + "\n" for record in catalog_rows), encoding="utf-8"
        )
        self.mapping.write_text(
            "".join(json.dumps(record) + "\n" for record in (mapping_rows or [])),
            encoding="utf-8",
        )
        return inventory_rows

    def _run(self, **kwargs):
        return run_validation(
            self.source,
            self.inventory,
            self.catalog,
            self.mapping,
            self.output,
            thresholds=self.thresholds,
            progress_every=0,
            **kwargs,
        )

    def test_extracts_text_empty_sparse_and_image_only_pages(self):
        path = self._write_pdf(
            "001 - Scientific Paper.pdf",
            ["Scientific Paper\nPublished 2024\nUseful scientific content here.", "", "x"],
            title="Scientific Paper",
            author="Ada Author",
            image_pages=(1,),
            title_lines=1,
        )
        self._prepare([path])

        summary = self._run()
        pages = self._jsonl(self.output / "page_validation.jsonl")
        manifest = self._jsonl(self.output / "validated_document_manifest.jsonl")[0]
        extracted = self._jsonl(self.output / manifest["extracted_text_location"])

        self.assertEqual(
            [row["text_extraction_status"] for row in pages], ["text_bearing", "empty", "sparse"]
        )
        self.assertTrue(pages[1]["image_present"])
        self.assertEqual(extracted[0]["pdf_page_index"], 0)
        self.assertIn("Scientific Paper", extracted[0]["text"])
        self.assertEqual(summary["empty_pages"], 1)
        self.assertEqual(summary["sparse_or_limited_pages"], 1)
        self.assertEqual(manifest["identity_verification_status"], "verified")
        self.assertEqual(manifest["bibliographic_metadata"]["values"]["publication_year"], 2024)

    def test_corrupted_pdf_is_preserved_and_ineligible(self):
        path = self.source / "001 - Broken.pdf"
        path.write_bytes(b"not a PDF")
        self._prepare([path])

        self._run()
        manifest = self._jsonl(self.output / "validated_document_manifest.jsonl")[0]

        self.assertEqual(manifest["eligibility_status"], "ineligible")
        self.assertIn("pdf_open_or_structure_failure", manifest["warnings"])
        self.assertIsNotNone(manifest["text_quality_statistics"]["pdf_open_error"])

    def test_missing_and_size_changed_files_are_reported(self):
        missing = self._write_pdf("001 - Missing.pdf", ["Missing title and enough content"])
        changed = self._write_pdf("002 - Changed.pdf", ["Changed title and enough content"])
        self._prepare([missing, changed])
        missing.unlink()
        changed.write_bytes(changed.read_bytes() + b"changed")

        self._run()
        documents = self._jsonl(self.output / "document_validation.jsonl")

        self.assertIn("source_file_missing", documents[0]["validation_warnings"])
        self.assertIn("source_file_size_changed", documents[1]["validation_warnings"])
        self.assertEqual(
            [row["eligibility_status"] for row in documents], ["ineligible", "ineligible"]
        )

    def test_optional_hash_verification_detects_same_size_change(self):
        path = self._write_pdf("001 - Hash Check.pdf", ["Hash Check\nEnough usable words here"])
        self._prepare([path])
        contents = bytearray(path.read_bytes())
        contents[-10] ^= 1
        path.write_bytes(contents)

        self._run(verify_hashes=True)
        document = self._jsonl(self.output / "document_validation.jsonl")[0]

        self.assertTrue(document["file_validation"]["hash_verified"])
        self.assertFalse(document["file_validation"]["hash_matches_inventory"])
        self.assertIn("source_file_hash_changed", document["validation_warnings"])

    def test_unicode_ligatures_and_multiline_title_are_normalized(self):
        self.assertEqual(
            normalize_comparison_text("Scienti\ufb01c—Method"),
            normalize_comparison_text("SCIENTIFIC method"),
        )
        path = self._write_pdf(
            "001 - Scientific Method for Agents.pdf",
            ["Scientific Method\nfor Agents\nSeveral useful content words"],
            title_lines=2,
        )
        self._prepare([path])

        self._run()
        manifest = self._jsonl(self.output / "validated_document_manifest.jsonl")[0]

        self.assertEqual(manifest["identity_verification_status"], "verified")

    def test_incorrect_title_is_rejected_and_missing_metadata_remains_null(self):
        path = self._write_pdf(
            "001 - Incorrect Catalog Name.pdf",
            ["Actual Paper Title\nUseful scientific body text here"],
            title_lines=1,
        )
        self._prepare([path])

        self._run()
        manifest = self._jsonl(self.output / "validated_document_manifest.jsonl")[0]
        metadata = manifest["bibliographic_metadata"]["values"]

        self.assertEqual(manifest["identity_verification_status"], "conflicting_evidence")
        self.assertEqual(manifest["eligibility_status"], "requires_review")
        self.assertIsNone(metadata["authors"])
        self.assertIsNone(metadata["publication_year"])

    def test_shortened_filename_and_identifier_conflict_are_preserved(self):
        title = "WOLF Werewolf Based Observations for Language Model Falsehoods"
        path = self._write_pdf(
            "093 - WOLF.pdf", [title + "\nUseful scientific content words"], title_lines=1
        )
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        catalog = [
            {
                "record_reference": "Sheet!95",
                "original": {"title": title},
                "normalized": {
                    "title": normalize_comparison_text(title),
                    "url": "https://example.test",
                    "category": "Safety",
                },
            }
        ]
        mappings = [
            {
                "record_reference": "Sheet!95",
                "catalog_identifier": "92",
                "original_catalog_title": title,
                "category": "Safety",
                "associated_pdf_relative_path": path.name,
                "sha256": digest,
                "matching_method": "filename_title_prefix_over_conflicting_identifier",
                "matching_status": "matched_with_inconsistency",
                "identifier_or_title_inconsistencies": ["catalog_identifier_92_vs_pdf_prefix_93"],
            }
        ]
        self._prepare([path], catalog, mappings)

        summary = self._run()
        document = self._jsonl(self.output / "document_validation.jsonl")[0]

        self.assertEqual(
            document["identity_verification_status"], "supported_but_not_fully_verified"
        )
        self.assertIn("matched_with_inconsistency", document["phase_1_2_matching_statuses"])
        self.assertEqual(
            summary["identifier_inconsistency_verification"]["original_file_associations"], 1
        )

    def test_exact_duplicates_are_extracted_once_and_categories_are_preserved(self):
        first = self._write_pdf(
            "001 - Shared Paper.pdf", ["Shared Paper\nUseful scientific content words"]
        )
        second = self.source / "002 - Shared Paper.pdf"
        second.write_bytes(first.read_bytes())
        digest = hashlib.sha256(first.read_bytes()).hexdigest()
        catalog = []
        mappings = []
        for index, (path, category) in enumerate(((first, "A"), (second, "B")), start=1):
            reference = f"Sheet!{index}"
            catalog.append(
                {
                    "record_reference": reference,
                    "original": {"title": "Shared Paper"},
                    "normalized": {
                        "title": "shared paper",
                        "url": "https://example.test",
                        "category": category,
                    },
                }
            )
            mappings.append(
                {
                    "record_reference": reference,
                    "catalog_identifier": str(index),
                    "original_catalog_title": "Shared Paper",
                    "category": category,
                    "associated_pdf_relative_path": path.name,
                    "sha256": digest,
                    "matching_method": "identifier_and_filename_title",
                    "matching_status": "confirmed",
                    "identifier_or_title_inconsistencies": [],
                }
            )
        self._prepare([first, second], catalog, mappings)

        summary = self._run()
        manifest = self._jsonl(self.output / "validated_document_manifest.jsonl")[0]

        self.assertEqual(len(self._jsonl(self.output / "page_validation.jsonl")), 1)
        self.assertEqual(manifest["all_original_pdf_paths"], [first.name, second.name])
        self.assertEqual(manifest["associated_categories"], ["A", "B"])
        self.assertEqual(manifest["document_id"], stable_document_id(digest))
        self.assertEqual(summary["duplicate_consolidation"]["redundant_original_files"], 1)

    def test_outputs_are_deterministic_and_obsolete_generated_text_is_removed(self):
        first_path = self._write_pdf(
            "001 - Stable Paper.pdf", ["Stable Paper\nUseful scientific content words"]
        )
        second_path = self._write_pdf(
            "002 - Removed Paper.pdf", ["Removed Paper\nUseful scientific content words"]
        )
        self._prepare([first_path, second_path])
        self._run()
        old_text_files = set((self.output / "extracted_text").glob("*.jsonl"))
        self._prepare([first_path])

        self._run()

        self.assertEqual(len(list((self.output / "extracted_text").glob("*.jsonl"))), 1)
        self.assertTrue(any(not path.exists() for path in old_text_files))

    def test_rejects_output_inside_source_and_input_collision(self):
        path = self._write_pdf("001 - Safe.pdf", ["Safe title and useful content"])
        self._prepare([path])
        with self.assertRaisesRegex(ValueError, "outside the source"):
            run_validation(
                self.source,
                self.inventory,
                self.catalog,
                self.mapping,
                self.source / "output",
                thresholds=self.thresholds,
            )
        collision_output = self.inventory.parent
        collision_inventory = collision_output / "page_validation.jsonl"
        collision_inventory.write_text(self.inventory.read_text())
        with self.assertRaisesRegex(ValueError, "Path overlap"):
            run_validation(
                self.source,
                collision_inventory,
                self.catalog,
                self.mapping,
                collision_output,
                thresholds=self.thresholds,
            )

    def test_rejects_traversal_absolute_and_symlinked_inventory_paths(self):
        path = self._write_pdf("001 - Safe.pdf", ["Safe Paper\nUseful content"], title_lines=1)
        records = self._prepare([path])
        for unsafe in ("../outside.pdf", str(path.resolve())):
            records[0]["relative_path"] = unsafe
            self.inventory.write_text(json.dumps(records[0]) + "\n")
            with self.subTest(path=unsafe), self.assertRaisesRegex(ValueError, "Unsafe inventory"):
                self._run()

        records[0]["relative_path"] = "alias.pdf"
        self.inventory.write_text(json.dumps(records[0]) + "\n")
        outside = self.root / "outside.pdf"
        outside.write_bytes(path.read_bytes())
        (self.source / "alias.pdf").symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "symbolic link|escapes source"):
            self._run()

    def test_rejects_output_ancestor_overlap_with_input(self):
        path = self._write_pdf("001 - Safe.pdf", ["Safe Paper\nUseful content"], title_lines=1)
        self._prepare([path])
        output = self.root / "nested-output"
        protected_directory = output / "extracted_text"
        protected_directory.mkdir(parents=True)
        nested_inventory = protected_directory / "inventory.jsonl"
        nested_inventory.write_bytes(self.inventory.read_bytes())

        with self.assertRaisesRegex(ValueError, "overlaps protected inventory"):
            run_validation(
                self.source,
                nested_inventory,
                self.catalog,
                self.mapping,
                output,
                thresholds=self.thresholds,
            )

    def test_refuses_unowned_cleanup_and_preserves_user_file(self):
        path = self._write_pdf("001 - Safe.pdf", ["Safe Paper\nUseful content"], title_lines=1)
        self._prepare([path])
        text_dir = self.output / "extracted_text"
        text_dir.mkdir(parents=True)
        user_file = text_dir / "notes.txt"
        user_file.write_text("keep me")

        with self.assertRaisesRegex(ValueError, "not proven|partial"):
            self._run()

        self.assertEqual(user_file.read_text(), "keep me")

    def test_processing_failure_preserves_previous_outputs_and_cleans_stage(self):
        path = self._write_pdf("001 - Safe.pdf", ["Safe Paper\nUseful content"], title_lines=1)
        self._prepare([path])
        self._run()
        summary_path = self.output / "document_validation_summary.json"
        previous = summary_path.read_bytes()

        with (
            patch(
                "literature_eval.document_validation.extract_pdf",
                side_effect=RuntimeError("synthetic extraction failure"),
            ),
            self.assertRaisesRegex(RuntimeError, "synthetic extraction failure"),
        ):
            self._run()

        self.assertEqual(summary_path.read_bytes(), previous)
        self.assertEqual(list(self.output.glob(".document-validation-stage-*")), [])

    def test_initial_pages_parameter_is_not_capped_at_five(self):
        path = self._write_pdf(
            "001 - Seven Pages.pdf",
            [f"Page {index} useful content" for index in range(1, 8)],
        )
        output = self.root / "text.jsonl"

        _, _, contexts = extract_pdf(path, "sha256-" + "0" * 64, output, self.thresholds, 7)

        self.assertEqual(len(contexts), 7)
        self.assertEqual(contexts[-1]["page_index"], 6)

    def test_cited_title_and_identifier_do_not_verify_identity(self):
        catalog_title = "Cited Paper About Agents"
        path = self._write_pdf(
            "001 - Cited Paper About Agents.pdf",
            [
                "Actual Study of Systems\n"
                "Our introduction discusses Cited Paper About Agents and arXiv:2401.12345."
            ],
            title_lines=1,
        )
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        catalog = [
            {
                "record_reference": "Sheet!1",
                "original": {"title": catalog_title},
                "normalized": {
                    "title": normalize_comparison_text(catalog_title),
                    "url": "https://arxiv.org/abs/2401.12345",
                    "category": "Science",
                },
            }
        ]
        mappings = [
            {
                "record_reference": "Sheet!1",
                "catalog_identifier": "1",
                "original_catalog_title": catalog_title,
                "category": "Science",
                "associated_pdf_relative_path": path.name,
                "sha256": digest,
                "matching_method": "filename_title",
                "matching_status": "confirmed",
                "identifier_or_title_inconsistencies": [],
            }
        ]
        self._prepare([path], catalog, mappings)

        self._run()
        manifest = self._jsonl(self.output / "validated_document_manifest.jsonl")[0]

        self.assertEqual(manifest["identity_verification_status"], "conflicting_evidence")
        association = manifest["identity_verification"]["association_results"][0]
        self.assertNotEqual(association["status"], "verified")
        self.assertFalse(
            any("self_identifying" in item["method"] for item in association["evidence"])
        )

    def test_conflicting_association_is_not_hidden_by_verified_association(self):
        path = self._write_pdf(
            "001 - Actual Paper.pdf", ["Actual Paper\nUseful scientific content"], title_lines=1
        )
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        catalog = []
        mappings = []
        for index, title in enumerate(("Actual Paper", "Unrelated Catalog Work"), start=1):
            reference = f"Sheet!{index}"
            catalog.append(
                {
                    "record_reference": reference,
                    "original": {"title": title},
                    "normalized": {
                        "title": normalize_comparison_text(title),
                        "url": "https://example.test",
                        "category": "Science",
                    },
                }
            )
            mappings.append(
                {
                    "record_reference": reference,
                    "catalog_identifier": str(index),
                    "original_catalog_title": title,
                    "category": "Science",
                    "associated_pdf_relative_path": path.name,
                    "sha256": digest,
                    "matching_method": "test",
                    "matching_status": "confirmed",
                    "identifier_or_title_inconsistencies": [],
                }
            )
        self._prepare([path], catalog, mappings)

        self._run()
        identity = self._jsonl(self.output / "validated_document_manifest.jsonl")[0][
            "identity_verification"
        ]

        self.assertEqual(identity["status"], "conflicting_evidence")
        self.assertEqual(
            [item["status"] for item in identity["association_results"]],
            ["verified", "conflicting_evidence"],
        )

    def test_metadata_rejects_cited_doi_unrelated_year_and_subject_venue(self):
        title = "Metadata Reliability"
        path = self._write_pdf(
            "001 - Metadata Reliability.pdf",
            [
                "Metadata Reliability\nSmith published related work in 2018.\nCopyright © 2022",
                "References https://doi.org/10.9999/cited.1234",
            ],
            title_lines=1,
            subject="Computing methodologies -> Artificial intelligence",
        )
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        catalog = [
            {
                "record_reference": "Sheet!1",
                "original": {"title": title},
                "normalized": {
                    "title": normalize_comparison_text(title),
                    "url": "https://doi.org/10.9999/cited.1234",
                    "category": "Science",
                },
            }
        ]
        mappings = [
            {
                "record_reference": "Sheet!1",
                "catalog_identifier": "1",
                "original_catalog_title": title,
                "category": "Science",
                "associated_pdf_relative_path": path.name,
                "sha256": digest,
                "matching_method": "test",
                "matching_status": "confirmed",
                "identifier_or_title_inconsistencies": [],
            }
        ]
        self._prepare([path], catalog, mappings)

        self._run(initial_pages=2)
        metadata = self._jsonl(self.output / "validated_document_manifest.jsonl")[0][
            "bibliographic_metadata"
        ]

        self.assertIsNone(metadata["values"]["doi"])
        self.assertIsNone(metadata["values"]["publication_year"])
        self.assertEqual(metadata["values"]["copyright_year"], 2022)
        self.assertIsNone(metadata["values"]["venue_or_publisher"])
        self.assertIn("embedded_subject_not_accepted_as_venue", metadata["warnings"])

    def test_suspicious_template_publication_year_is_not_accepted(self):
        title = "Current Agent Research"
        path = self._write_pdf(
            "001 - Current Agent Research.pdf",
            [
                "Current Agent Research\n"
                "arXiv:2501.12345v2 [cs.AI] 2 Nov 2026\n"
                "ACM Reference Format: Authors. Publication date: August 2018."
            ],
            title_lines=1,
        )
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        catalog = [
            {
                "record_reference": "Sheet!1",
                "original": {"title": title},
                "normalized": {
                    "title": normalize_comparison_text(title),
                    "url": "https://arxiv.org/abs/2501.12345",
                    "category": "Science",
                },
            }
        ]
        mappings = [
            {
                "record_reference": "Sheet!1",
                "catalog_identifier": "1",
                "original_catalog_title": title,
                "category": "Science",
                "associated_pdf_relative_path": path.name,
                "sha256": digest,
                "matching_method": "test",
                "matching_status": "confirmed",
                "identifier_or_title_inconsistencies": [],
            }
        ]
        self._prepare([path], catalog, mappings)

        self._run()
        metadata = self._jsonl(self.output / "validated_document_manifest.jsonl")[0][
            "bibliographic_metadata"
        ]

        self.assertEqual(metadata["values"]["preprint_year"], 2025)
        self.assertEqual(metadata["values"]["revision_year"], 2026)
        self.assertIsNone(metadata["values"]["publication_year"])
        self.assertIn(
            "publication_year_candidate_conflicts_with_preprint_timeline",
            metadata["warnings"],
        )


if __name__ == "__main__":
    unittest.main()
