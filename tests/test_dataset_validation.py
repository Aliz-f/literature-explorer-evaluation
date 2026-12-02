from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from literature_eval.dataset_validation import (
    _journal_accounting,
    _result_index,
    decide_status,
    load_schema,
    merge_pdf_reviews,
    numerical_review_ready,
    parse_semantic_response,
    pdf_review_checklist,
    validate_unanswerability,
)
from literature_eval.lehmus_client import StructuredOutputError


class DatasetValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.document_id = "sha256-" + "a" * 64
        (self.root / f"{self.document_id}.jsonl").write_text(
            json.dumps({"pdf_page_index": 0, "text": "Result was 10 ms."}) + "\n"
        )
        self.document = {
            "document_id": self.document_id,
            "sha256": "a" * 64,
            "canonical_pdf_path": "paper.pdf",
            "document_title": "Paper",
        }
        self.spec = {
            "question_id": "QSPEC-001",
            "question_type": "conceptual",
            "question_subtype": "conceptual",
            "difficulty": "easy",
            "answerable": True,
            "source_document_ids": [self.document_id],
        }
        self.candidate = {
            "question_id": "Q-001",
            "specification_id": "QSPEC-001",
            "question_type": "conceptual",
            "question_subtype": "conceptual",
            "difficulty": "easy",
            "observed_answerability_status": "candidate_answerable",
            "question": "What result was reported in the experiment?",
            "reference_answer": "The result was 10 ms.",
            "reference_claims": [
                {
                    "claim_id": "C1",
                    "claim_text": "The result was 10 ms.",
                    "essential": True,
                    "evidence_ids": ["E1"],
                }
            ],
            "source_evidence": [
                {
                    "evidence_id": "E1",
                    "document_id": self.document_id,
                    "sha256": "a" * 64,
                    "canonical_pdf_relative_path": "paper.pdf",
                    "paper_title": "Paper",
                    "pdf_page_index": 0,
                    "physical_pdf_page_number": 1,
                    "supporting_text_passage": "Result was 10 ms.",
                    "supported_reference_claim_ids": ["C1"],
                }
            ],
            "source_document_ids": [self.document_id],
        }

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_response_requires_all_claim_ids_and_valid_verdicts(self) -> None:
        assessment = {"status": "pass", "explanation": "checked"}
        valid = json.dumps(
            {
                "question_quality": {
                    key: assessment
                    for key in (
                        "clarity",
                        "specificity",
                        "relevance",
                        "no_answer_leakage",
                        "type_correctness",
                        "difficulty_appropriate",
                        "scientific_meaningfulness",
                    )
                },
                "claim_verdicts": [
                    {
                        "claim_id": "C1",
                        "verdict": "supported",
                        "evidence_ids": ["E1"],
                        "explanation": "exact",
                    }
                ],
                "reference_answer_assessment": {
                    key: assessment
                    for key in (
                        "answers_question",
                        "completeness",
                        "unsupported_statements",
                        "qualifications_preserved",
                        "internal_identifiers_absent",
                    )
                },
                "relationship_assessment": {
                    key: assessment
                    for key in (
                        "shared_dimension_meaningful",
                        "all_sources_substantive",
                        "multi_hop_requires_independent_evidence",
                        "reasoning_scientifically_justified",
                    )
                },
                "unanswerability_assessment": {
                    key: assessment
                    for key in (
                        "actual_unanswerability",
                        "subtype_consistency",
                        "contradiction_evidence",
                        "comparison_feasibility",
                        "scope",
                        "expected_response_behavior",
                    )
                },
                "suggested_corrections": [],
            }
        )
        schema = load_schema(Path(__file__).parents[1] / "schemas/dataset_validation.schema.json")
        self.assertEqual(
            "supported",
            parse_semantic_response(valid, {"C1"}, {"C1": {"E1"}}, schema)["claim_verdicts"][0][
                "verdict"
            ],
        )
        with self.assertRaises(StructuredOutputError):
            parse_semantic_response('{"claim_verdicts": []}', {"C1"}, {"C1": {"E1"}}, schema)
        duplicate = json.loads(valid)
        duplicate["claim_verdicts"].append(dict(duplicate["claim_verdicts"][0]))
        with self.assertRaises(StructuredOutputError):
            parse_semantic_response(json.dumps(duplicate), {"C1"}, {"C1": {"E1"}}, schema)
        alias = json.loads(valid)
        alias["question_quality"]["scientific_meaningful"] = alias["question_quality"].pop(
            "scientific_meaningfulness"
        )
        alias["claim_verdicts"][0]["evidence_ids"] = ["E1", "E2"]
        self.assertEqual(
            "supported",
            parse_semantic_response(
                json.dumps(alias), {"C1"}, {"C1": {"E1"}, "C2": {"E2"}}, schema
            )["claim_verdicts"][0]["verdict"],
        )
        relationship_alias = json.loads(valid)
        relationship_alias["relationship_assessment"]["shared_dimension_meaning_ful"] = (
            relationship_alias["relationship_assessment"].pop("shared_dimension_meaningful")
        )
        parsed = parse_semantic_response(
            json.dumps(relationship_alias), {"C1"}, {"C1": {"E1"}}, schema
        )
        self.assertIn("shared_dimension_meaningful", parsed["relationship_assessment"])
        with self.assertRaises(StructuredOutputError):
            parse_semantic_response(
                json.dumps(relationship_alias),
                {"C1"},
                {"C1": {"E1"}},
                schema,
                normalize_common_aliases=False,
            )

    def test_decision_keeps_uncertain_and_unreviewed_numerical_pending(self) -> None:
        semantic = {
            "question_quality": {
                key: {"status": "pass", "explanation": "ok"}
                for key in (
                    "clarity",
                    "specificity",
                    "relevance",
                    "no_answer_leakage",
                    "type_correctness",
                    "difficulty_appropriate",
                    "scientific_meaningfulness",
                )
            },
            "reference_answer_assessment": {
                key: {"status": "pass", "explanation": "ok"}
                for key in (
                    "answers_question",
                    "completeness",
                    "unsupported_statements",
                    "qualifications_preserved",
                    "internal_identifiers_absent",
                )
            },
            "claim_verdicts": [{"verdict": "supported"}],
            "relationship_assessment": {
                key: {"status": "pass", "explanation": "ok"}
                for key in (
                    "shared_dimension_meaningful",
                    "all_sources_substantive",
                    "multi_hop_requires_independent_evidence",
                    "reasoning_scientifically_justified",
                )
            },
            "unanswerability_assessment": {
                key: {"status": "pass", "explanation": "ok"}
                for key in (
                    "actual_unanswerability",
                    "subtype_consistency",
                    "contradiction_evidence",
                    "comparison_feasibility",
                    "scope",
                    "expected_response_behavior",
                )
            },
        }
        self.assertEqual("validated", decide_status([], semantic, numerical_reviewed=False))
        semantic["claim_verdicts"][0]["verdict"] = "insufficient_evidence"
        self.assertEqual("pending_review", decide_status([], semantic, numerical_reviewed=True))
        self.assertEqual(
            "requires_major_revision",
            decide_status(["bad_link"], semantic, numerical_reviewed=True),
        )
        semantic["claim_verdicts"][0]["verdict"] = "partially_supported"
        self.assertEqual(
            "requires_major_revision", decide_status([], semantic, numerical_reviewed=True)
        )
        semantic["claim_verdicts"][0]["verdict"] = "supported"
        semantic["relationship_assessment"]["shared_dimension_meaningful"]["status"] = "fail"
        self.assertEqual(
            "requires_major_revision",
            decide_status([], semantic, numerical_reviewed=True, question_type="comparative"),
        )
        semantic["relationship_assessment"]["shared_dimension_meaningful"]["status"] = "pass"
        self.assertEqual(
            "pending_review",
            decide_status(
                [],
                semantic,
                numerical_reviewed=True,
                question_type="unanswerable",
                unanswerability_investigation_ok=False,
            ),
        )

    def test_pdf_checklist_is_not_visual_verification(self) -> None:
        candidate = dict(self.candidate, question_type="numerical_technical")
        candidate["reference_claims"] = [
            dict(self.candidate["reference_claims"][0], numeric_details={"value": 10})
        ]
        self.assertEqual(
            "pending_original_pdf_review", pdf_review_checklist(candidate)[0]["review_status"]
        )

    def test_numerical_requires_all_evidence_reviews_and_complete_metadata(self) -> None:
        candidate = dict(self.candidate, question_type="numerical_technical")
        candidate["reference_claims"] = [
            dict(
                self.candidate["reference_claims"][0],
                numeric_details={
                    "value": 10,
                    "unit": "ms",
                    "experimental_conditions": "test",
                    "answer_tolerance": "0",
                },
            )
        ]
        reviews = pdf_review_checklist(candidate)
        reviews[0]["review_status"] = "original_pdf_reviewed"
        self.assertTrue(numerical_review_ready(candidate, reviews))
        reviews.append(
            dict(
                reviews[0],
                evidence_fingerprint="second",
                review_status="pending_original_pdf_review",
            )
        )
        self.assertFalse(numerical_review_ready(candidate, reviews))

    def test_unanswerable_wording_mismatch_is_reported(self) -> None:
        candidate = {
            "question_id": "Q-091",
            "specification_id": "QSPEC-091",
            "question_type": "unanswerable",
            "question_subtype": "unsupported_paper_detail",
            "question": "Actual?",
            "observed_answerability_status": "no_sufficient_evidence_found",
        }
        records = validate_unanswerability(
            [candidate],
            [
                {
                    "specification_id": "QSPEC-091",
                    "question": "Old?",
                    "answerability_evidence": {
                        "full_corpus_investigation": {"search_complete": True}
                    },
                }
            ],
        )
        self.assertIn("investigated_question_wording_mismatch", records[-1]["errors"])

    def test_reviewed_pdf_decision_is_preserved_only_for_matching_fingerprints(self) -> None:
        generated = [
            {
                "candidate_fingerprint": "candidate",
                "evidence_fingerprint": "evidence",
                "review_status": "pending_original_pdf_review",
                "numerical_claims": ["x"],
                "supporting_passage": "x",
            }
        ]
        reviewed = [
            {
                "candidate_fingerprint": "candidate",
                "evidence_fingerprint": "evidence",
                "review_status": "original_pdf_reviewed",
                "reviewer": "reviewer",
            }
        ]
        self.assertEqual(
            "original_pdf_reviewed", merge_pdf_reviews(generated, reviewed, [])[0]["review_status"]
        )
        stale = [
            {
                "candidate_fingerprint": "old",
                "evidence_fingerprint": "evidence",
                "review_status": "original_pdf_reviewed",
            }
        ]
        self.assertEqual(
            "pending_original_pdf_review",
            merge_pdf_reviews(generated, stale, [])[0]["review_status"],
        )

    def test_journal_accounting_counts_retries_and_usage_cumulatively(self) -> None:
        journal = self.root / "events.jsonl"
        journal.write_text(
            "\n".join(
                json.dumps(item)
                for item in (
                    {"event_kind": "http_attempt_started", "retry_index": 0},
                    {"event_kind": "http_attempt_started", "retry_index": 1},
                    {"event_kind": "cache_hit"},
                    {
                        "event_kind": "http_usage",
                        "token_usage": {"prompt_tokens": 7, "completion_tokens": 3},
                    },
                )
            )
            + "\n"
        )
        self.assertEqual(
            {
                "request_attempts": 2,
                "retries": 1,
                "cache_hits": 1,
                "prompt_tokens": 7,
                "completion_tokens": 3,
            },
            _journal_accounting(journal),
        )

    def test_resume_index_retains_invalid_response_for_unchanged_provenance(self) -> None:
        index = _result_index(
            [{"provenance_fingerprint": "same", "semantic_status": "invalid_response"}]
        )
        self.assertIn("same", index)


if __name__ == "__main__":
    unittest.main()
