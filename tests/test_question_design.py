"""Offline tests for Phase 1.5 question-design planning."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from literature_eval.question_design import (
    METRICS,
    QUESTION_TYPES,
    QUOTAS,
    allocate_quota_slots,
    analyze_document_suitability,
    build_question_specifications,
    build_summary,
    file_fingerprint,
    metric_applicability,
    specification_schema,
    validate_against_schema,
    validate_paths,
    validate_specification_allocation,
    validate_taxonomy,
)


class QuestionDesignTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        self.extracted = self.root / "private" / "extracted_text"
        self.source.mkdir()
        self.extracted.mkdir(parents=True)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    @staticmethod
    def documents(*, related: bool = True) -> list[dict[str, object]]:
        documents: list[dict[str, object]] = []
        for index in range(40):
            digest = hashlib.sha256(f"document-{index}".encode()).hexdigest()
            categories = [f"Category {index % 28:02d}"]
            if related:
                categories.append("Shared research problem")
            documents.append(
                {
                    "document_id": f"sha256-{digest}",
                    "sha256": digest,
                    "canonical_pdf_path": f"{index:03d} - Paper {index}.pdf",
                    "catalog_record_references": [f"Sheet1!{index + 3}"],
                    "document_title": f"Paper {index}",
                    "associated_categories": sorted(categories),
                    "identity_verification_status": (
                        "supported_but_not_fully_verified" if index == 0 else "verified"
                    ),
                    "additional_source_verification_requirements": (
                        ["Corroborate the paper title against the original PDF."]
                        if index == 0
                        else []
                    ),
                    "selection_order": index + 1,
                }
            )
        return documents

    @staticmethod
    def suitability(documents: list[dict[str, object]]) -> list[dict[str, object]]:
        records: list[dict[str, object]] = []
        for document in documents:
            locations: dict[str, list[dict[str, object]]] = {}
            for question_type in (
                "conceptual",
                "paper_specific",
                "comparative",
                "multi_hop",
                "numerical_technical",
            ):
                locations[question_type] = [
                    {
                        "document_id": document["document_id"],
                        "section_name": "Results",
                        "pdf_page_index": page_index,
                        "physical_pdf_page_number": page_index + 1,
                        "displayed_pdf_page_label": str(page_index + 1),
                        "suitability_type": question_type,
                        "detection_method": "synthetic heuristic",
                        "verification_status": "preliminary_unverified",
                        "supporting_text_passage": None,
                    }
                    for page_index in (1, 2)
                ]
            records.append(
                {
                    "document_id": document["document_id"],
                    "question_type_suitability": {
                        question_type: True for question_type in locations
                    },
                    "candidate_evidence_locations": locations,
                }
            )
        return records

    def specifications(self) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
        documents = self.documents()
        return build_question_specifications(documents, self.suitability(documents)), documents

    def test_taxonomy_and_exact_type_by_difficulty_quota(self) -> None:
        validate_taxonomy(QUOTAS)
        slots = allocate_quota_slots()
        self.assertEqual(100, len(slots))
        self.assertEqual(set(QUESTION_TYPES), {question_type for question_type, _ in slots})
        self.assertEqual(
            {
                (question_type, difficulty): count
                for question_type, values in QUOTAS.items()
                for difficulty, count in values.items()
                if count
            },
            dict(Counter(slots)),
        )
        invalid = dict(QUOTAS)
        invalid["extra"] = {"easy": 0, "medium": 0, "hard": 0}
        with self.assertRaisesRegex(ValueError, "taxonomy"):
            validate_taxonomy(invalid)

    def test_unique_stable_ids_and_answerability_classification(self) -> None:
        specifications, _ = self.specifications()
        self.assertEqual(
            [f"QSPEC-{index:03d}" for index in range(1, 101)],
            [item["question_id"] for item in specifications],
        )
        self.assertEqual(100, len({item["question_id"] for item in specifications}))
        self.assertEqual(90, sum(bool(item["answerable"]) for item in specifications))
        self.assertEqual(
            10,
            sum(
                item["answerability_status"] == "planned_unanswerable_pending_corpus_check"
                for item in specifications
            ),
        )
        self.assertTrue(all(item["question"] is None for item in specifications))
        self.assertTrue(all(item["reference_answer"] is None for item in specifications))

    def test_document_category_and_multi_category_coverage(self) -> None:
        specifications, documents = self.specifications()
        answerable = [item for item in specifications if item["answerable"]]
        self.assertEqual(
            {document["document_id"] for document in documents},
            {source for item in answerable for source in item["source_document_ids"]},
        )
        expected_categories = {
            category for document in documents for category in document["associated_categories"]
        }
        self.assertEqual(
            expected_categories,
            {category for item in answerable for category in item["categories"]},
        )
        summary = build_summary(specifications, documents, self.suitability(documents))
        self.assertEqual(29, summary["planned_category_coverage"]["selected_categories"])
        self.assertGreater(
            summary["planned_category_coverage"]["category_specification_counts"][
                "Shared research problem"
            ],
            1,
        )

    def test_single_multi_document_and_cross_document_targets(self) -> None:
        specifications, documents = self.specifications()
        validate_specification_allocation(specifications, documents)
        comparative = [item for item in specifications if item["question_type"] == "comparative"]
        multi_hop = [item for item in specifications if item["question_type"] == "multi_hop"]
        self.assertEqual(10, sum(len(item["source_document_ids"]) > 1 for item in comparative))
        self.assertEqual(8, sum(len(item["source_document_ids"]) > 1 for item in multi_hop))
        self.assertTrue(any(len(item["source_document_ids"]) == 1 for item in comparative))
        self.assertTrue(any(len(item["source_document_ids"]) == 1 for item in multi_hop))

    def test_source_provenance_and_identity_verification_requirement(self) -> None:
        document = self.documents()[0]
        pages = [
            {
                "document_id": document["document_id"],
                "pdf_page_index": 0,
                "pdf_page_number": "i",
                "text": "ABSTRACT\nA framework and architecture with 100 results.",
            },
            {
                "document_id": document["document_id"],
                "pdf_page_index": 1,
                "pdf_page_number": "1",
                "text": "2 Results\nTable 1 reports 95% accuracy in the experiment.",
            },
        ]
        analyzed = analyze_document_suitability(document, pages)
        location = analyzed["candidate_evidence_locations"]["numerical_technical"][0]
        self.assertEqual(document["document_id"], location["document_id"])
        self.assertEqual(location["pdf_page_index"] + 1, location["physical_pdf_page_number"])
        self.assertIsNone(location["supporting_text_passage"])
        self.assertIn("corroboration", " ".join(analyzed["limitations"]))

        specifications, _ = self.specifications()
        associated = [
            item
            for item in specifications
            if document["document_id"] in item["source_document_ids"]
        ]
        self.assertTrue(
            any(
                "title" in requirement.lower()
                for item in associated
                for requirement in item["additional_source_verification_requirements"]
            )
        )

    def test_metric_applicability_separates_non_applicability(self) -> None:
        answerable = metric_applicability(True)
        unanswerable = metric_applicability(False)
        self.assertEqual(set(METRICS), set(answerable))
        self.assertTrue(answerable["factual_correctness"]["applicable"])
        self.assertFalse(unanswerable["factual_correctness"]["applicable"])
        self.assertTrue(unanswerable["abstention_and_unsupported_claim_assessment"]["applicable"])
        self.assertIn("Not applicable", unanswerable["context_recall"]["reason"])

    def test_infeasible_cross_document_allocation_is_reported(self) -> None:
        documents = self.documents(related=False)
        for index, document in enumerate(documents):
            document["associated_categories"] = [f"Unique {index}"]
        with self.assertRaisesRegex(ValueError, "meaningful cross-document relationships"):
            build_question_specifications(documents, self.suitability(documents))

    def test_input_fingerprint_uses_exact_bytes(self) -> None:
        path = self.root / "input.json"
        path.write_bytes(b'{"value": 1}\n')
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), file_fingerprint(path))

    def test_json_schema_accepts_specs_and_rejects_generated_question(self) -> None:
        specifications, _ = self.specifications()
        schema = specification_schema()
        for specification in specifications:
            validate_against_schema(specification, schema)
        invalid = dict(specifications[0])
        invalid["question"] = "This must not be generated in Phase 1.5."
        with self.assertRaisesRegex(ValueError, "invalid type"):
            validate_against_schema(invalid, schema)

    def test_deterministic_specification_outputs(self) -> None:
        documents = self.documents()
        suitability = self.suitability(documents)
        first = build_question_specifications(documents, suitability)
        second = build_question_specifications(documents, suitability)
        self.assertEqual(
            json.dumps(first, sort_keys=True, ensure_ascii=False),
            json.dumps(second, sort_keys=True, ensure_ascii=False),
        )

    def test_safe_output_paths_reject_source_and_input_aliases(self) -> None:
        input_path = self.root / "selected.jsonl"
        input_path.write_text("{}\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unsafe path overlap"):
            validate_paths(
                {"selected": input_path},
                self.source,
                self.extracted,
                {"unsafe output": self.source / "output.json"},
            )
        with self.assertRaisesRegex(ValueError, "Unsafe path overlap"):
            validate_paths(
                {"selected": input_path},
                self.source,
                self.extracted,
                {"alias output": input_path},
            )


if __name__ == "__main__":
    unittest.main()
