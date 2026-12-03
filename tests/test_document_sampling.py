"""Offline tests for deterministic Phase 1.4 document sampling."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from literature_eval.document_sampling import (
    OUTPUT_NAMES,
    build_category_distribution,
    build_population,
    build_summary,
    manifest_fingerprint,
    run_sampling,
    sample_documents,
    validate_manifest,
    validate_paths,
)


class DocumentSamplingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        self.private = self.root / "private"
        self.text = self.private / "extracted_text"
        self.output = self.root / "sampling-output"
        self.source.mkdir()
        self.text.mkdir(parents=True)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def record(
        self,
        number: int,
        categories: tuple[str, ...] = ("Category A",),
        *,
        eligibility: str = "eligible",
        identity: str = "verified",
    ) -> dict[str, object]:
        digest = hashlib.sha256(f"synthetic-{number}".encode()).hexdigest()
        document_id = f"sha256-{digest}"
        pdf_name = f"document-{number}.pdf"
        (self.source / pdf_name).write_bytes(f"PDF {number}".encode())
        text_name = f"extracted_text/{document_id}.jsonl"
        (self.private / text_name).write_text(
            json.dumps({"page_index": 0, "text": f"Synthetic document {number}"}) + "\n",
            encoding="utf-8",
        )
        return {
            "document_id": document_id,
            "sha256": digest,
            "canonical_pdf_path": pdf_name,
            "all_original_pdf_paths": [pdf_name],
            "catalog_record_references": [f"Sheet1!{number + 2}"],
            "original_catalog_identifiers": [str(number)],
            "verified_or_supported_title": f"Synthetic Paper {number}",
            "associated_categories": sorted(categories),
            "bibliographic_metadata": {
                "values": {
                    "title": f"Synthetic Paper {number}",
                    "authors": ["Example Author"] if number % 2 == 0 else None,
                    "publication_year": 2024 if number % 3 == 0 else None,
                    "doi": None,
                    "arxiv_identifier": None,
                    "venue_or_publisher": None,
                },
                "provenance": {"title": {"source": "original_catalog"}},
            },
            "identity_verification_status": identity,
            "text_quality_statistics": {
                "total_pages": number + 1,
                "total_extracted_words": 1000 + number,
            },
            "extracted_text_location": text_name,
            "eligibility_status": eligibility,
            "warnings": ["synthetic warning"] if eligibility == "eligible_with_warnings" else [],
            "exclusion_reasons": ["manual review"] if eligibility == "requires_review" else [],
        }

    def write_inputs(self, records: list[dict[str, object]]) -> tuple[Path, Path]:
        manifest = self.private / "validated_document_manifest.jsonl"
        manifest.write_text(
            "".join(json.dumps(record, sort_keys=True) + "\n" for record in records),
            encoding="utf-8",
        )
        counts: dict[str, int] = {}
        for record in records:
            status = str(record["eligibility_status"])
            counts[status] = counts.get(status, 0) + 1
        summary = self.private / "document_validation_summary.json"
        summary.write_text(
            json.dumps(
                {
                    "distinct_content_groups": len(records),
                    "eligibility_status_counts_distinct_documents": counts,
                },
                sort_keys=True,
            ),
            encoding="utf-8",
        )
        return manifest, summary

    def validated(self, records: list[dict[str, object]]) -> list[dict[str, object]]:
        manifest, summary = self.write_inputs(records)
        return validate_manifest(
            records, manifest, self.source, json.loads(summary.read_text(encoding="utf-8"))
        )

    def test_population_includes_warning_status_and_excludes_review_and_ineligible(self) -> None:
        records = self.validated(
            [
                self.record(1),
                self.record(2, eligibility="eligible_with_warnings"),
                self.record(3, eligibility="requires_review"),
                self.record(4, eligibility="ineligible"),
            ]
        )
        population, exclusions = build_population(records)
        self.assertEqual(2, len(population))
        self.assertEqual(
            {"eligible", "eligible_with_warnings"},
            {record["eligibility_status"] for record in population},
        )
        self.assertEqual(2, exclusions["excluded_documents"])

    def test_fixed_seed_is_reproducible_and_another_seed_can_change_sample(self) -> None:
        population = self.validated([self.record(index) for index in range(20)])
        first, _ = sample_documents(population, sample_size=6, seed=42, minimum_category_coverage=0)
        repeated, _ = sample_documents(
            population, sample_size=6, seed=42, minimum_category_coverage=0
        )
        alternative, _ = sample_documents(
            population, sample_size=6, seed=7, minimum_category_coverage=0
        )
        first_ids = [record["document_id"] for record in first]
        self.assertEqual(first_ids, [record["document_id"] for record in repeated])
        self.assertNotEqual(first_ids, [record["document_id"] for record in alternative])

    def test_multicategory_document_can_satisfy_minimum_coverage_once(self) -> None:
        population = self.validated(
            [self.record(1, ("Category A", "Category B")), self.record(2, ("Category A",))]
        )
        selected, allocation = sample_documents(
            population, sample_size=1, seed=42, minimum_category_coverage=1
        )
        self.assertEqual(["Category A", "Category B"], selected[0]["associated_categories"])
        self.assertEqual(1, allocation["coverage_selection_count"])
        self.assertEqual(1, len({record["sha256"] for record in selected}))

    def test_highly_imbalanced_population_allocates_more_to_large_category(self) -> None:
        population = self.validated(
            [self.record(index, ("Large",)) for index in range(10)]
            + [self.record(index, ("Small",)) for index in range(10, 12)]
        )
        selected, allocation = sample_documents(
            population, sample_size=8, seed=42, minimum_category_coverage=1
        )
        distribution = {
            row["category"]: row for row in build_category_distribution(population, selected)
        }
        self.assertGreater(
            distribution["Large"]["selected_document_count"],
            distribution["Small"]["selected_document_count"],
        )
        self.assertGreater(
            allocation["proportional_additional_quotas"]["Large"],
            allocation["proportional_additional_quotas"]["Small"],
        )

    def test_insufficient_population_and_infeasible_coverage_are_rejected(self) -> None:
        population = self.validated(
            [self.record(1, ("Category A",)), self.record(2, ("Category B",))]
        )
        with self.assertRaisesRegex(ValueError, "exceeds eligible population"):
            sample_documents(population, sample_size=3, seed=42, minimum_category_coverage=1)
        with self.assertRaisesRegex(ValueError, "cannot satisfy minimum category coverage"):
            sample_documents(population, sample_size=1, seed=42, minimum_category_coverage=1)
        with self.assertRaisesRegex(ValueError, "populations are too small"):
            sample_documents(population, sample_size=2, seed=42, minimum_category_coverage=2)

    def test_duplicate_ids_and_hashes_are_rejected(self) -> None:
        first = self.record(1)
        duplicate = self.record(2)
        duplicate["document_id"] = first["document_id"]
        with self.assertRaisesRegex(ValueError, "Duplicate document_id"):
            self.validated([first, duplicate])

        first = self.record(3)
        duplicate = self.record(4)
        duplicate["sha256"] = first["sha256"]
        duplicate["document_id"] = f"sha256-{first['sha256']}"
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.validated([first, duplicate])

    def test_missing_required_metadata_and_extracted_text_are_rejected(self) -> None:
        missing_field = self.record(1)
        del missing_field["bibliographic_metadata"]
        with self.assertRaisesRegex(ValueError, "missing required fields"):
            self.validated([missing_field])

        missing_text = self.record(2)
        (self.private / str(missing_text["extracted_text_location"])).unlink()
        with self.assertRaisesRegex(ValueError, "Extracted-text file is unavailable"):
            self.validated([missing_text])

    def test_manifest_fingerprint_hashes_exact_bytes(self) -> None:
        manifest, _ = self.write_inputs([self.record(1)])
        expected = hashlib.sha256(manifest.read_bytes()).hexdigest()
        self.assertEqual(expected, manifest_fingerprint(manifest))

    def test_summary_uses_unique_document_denominators_for_multicategory_counts(self) -> None:
        population = self.validated(
            [self.record(1, ("A", "B")), self.record(2, ("A",)), self.record(3, ("B",))]
        )
        selected, allocation = sample_documents(
            population, sample_size=2, seed=42, minimum_category_coverage=1
        )
        rows = build_category_distribution(population, selected)
        summary = build_summary(
            population,
            selected,
            {"eligible_population": 3},
            rows,
            allocation,
            sample_size=2,
            seed=42,
            minimum_category_coverage=1,
            fingerprint="0" * 64,
        )
        self.assertEqual(3, summary["category_proportion_denominators"]["population"])
        self.assertEqual(
            4,
            summary["category_proportion_denominators"]["eligible_category_assignments"],
        )
        self.assertAlmostEqual(
            2 / 3,
            next(row for row in rows if row["category"] == "A")["population_proportion"],
        )

    def test_run_preserves_provenance_and_supported_identity_requirement(self) -> None:
        records = [
            self.record(
                1,
                ("A", "B"),
                eligibility="eligible_with_warnings",
                identity="supported_but_not_fully_verified",
            ),
            self.record(2, ("A",)),
        ]
        manifest, summary = self.write_inputs(records)
        result = run_sampling(
            manifest,
            summary,
            self.source,
            self.output,
            sample_size=1,
            seed=42,
            minimum_category_coverage=1,
        )
        output_record = json.loads(
            (self.output / OUTPUT_NAMES["selected"]).read_text(encoding="utf-8").splitlines()[0]
        )
        self.assertEqual(
            records[0]["catalog_record_references"], output_record["catalog_record_references"]
        )
        self.assertEqual(["A", "B"], output_record["associated_categories"])
        self.assertTrue(output_record["additional_source_verification_requirements"])
        self.assertEqual(1, result["actual_sample_size"])

    def test_artifacts_are_byte_deterministic_for_same_configuration(self) -> None:
        manifest, summary = self.write_inputs(
            [self.record(index, ("A", "B") if index == 0 else ("A",)) for index in range(6)]
        )
        arguments = (manifest, summary, self.source, self.output)
        run_sampling(*arguments, sample_size=3, seed=42, minimum_category_coverage=1)
        first = {name: (self.output / name).read_bytes() for name in OUTPUT_NAMES.values()}
        run_sampling(*arguments, sample_size=3, seed=42, minimum_category_coverage=1)
        second = {name: (self.output / name).read_bytes() for name in OUTPUT_NAMES.values()}
        self.assertEqual(first, second)

    def test_safe_paths_and_unowned_outputs_are_rejected(self) -> None:
        manifest, summary = self.write_inputs([self.record(1)])
        with self.assertRaisesRegex(ValueError, "outside the source directory"):
            validate_paths(manifest, summary, self.source, self.source)

        colliding_manifest = self.private / OUTPUT_NAMES["selected"]
        colliding_manifest.write_bytes(manifest.read_bytes())
        with self.assertRaisesRegex(ValueError, "Path overlap"):
            validate_paths(colliding_manifest, summary, self.source, self.private)

        self.output.mkdir()
        (self.output / OUTPUT_NAMES["summary"]).write_text("unrelated", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not proven owned"):
            run_sampling(
                manifest,
                summary,
                self.source,
                self.output,
                sample_size=1,
                seed=42,
                minimum_category_coverage=1,
            )

    def test_source_and_extracted_text_symlinks_are_rejected(self) -> None:
        record = self.record(1)
        outside = self.root / "outside.pdf"
        outside.write_bytes(b"outside")
        (self.source / str(record["canonical_pdf_path"])).unlink()
        (self.source / str(record["canonical_pdf_path"])).symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "escapes|symbolic link"):
            self.validated([record])


if __name__ == "__main__":
    unittest.main()
