from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from literature_eval.dataset_validation import (
    decide_status,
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
        valid = json.dumps(
            {
                "claim_verdicts": [
                    {
                        "claim_id": "C1",
                        "verdict": "supported",
                        "evidence_ids": ["E1"],
                        "explanation": "exact",
                    }
                ]
            }
        )
        self.assertEqual(
            "supported", parse_semantic_response(valid, {"C1"})["claim_verdicts"][0]["verdict"]
        )
        with self.assertRaises(StructuredOutputError):
            parse_semantic_response('{"claim_verdicts": []}', {"C1"})

    def test_decision_keeps_uncertain_and_unreviewed_numerical_pending(self) -> None:
        semantic = {
            "question_quality": {"clarity": {"status": "pass"}},
            "reference_answer_assessment": {
                "answers_question": "pass",
                "completeness": "pass",
                "unsupported_statements": "pass",
            },
            "claim_verdicts": [{"verdict": "supported"}],
        }
        self.assertEqual("pending_review", decide_status([], semantic, numerical_reviewed=False))
        semantic["claim_verdicts"][0]["verdict"] = "insufficient_evidence"
        self.assertEqual("pending_review", decide_status([], semantic, numerical_reviewed=True))
        self.assertEqual(
            "requires_major_revision",
            decide_status(["bad_link"], semantic, numerical_reviewed=True),
        )

    def test_pdf_checklist_is_not_visual_verification(self) -> None:
        candidate = dict(self.candidate, question_type="numerical_technical")
        candidate["reference_claims"] = [
            dict(self.candidate["reference_claims"][0], numeric_details={"value": 10})
        ]
        self.assertEqual(
            "pending_original_pdf_review", pdf_review_checklist(candidate)[0]["review_status"]
        )

    def test_unanswerable_wording_mismatch_is_reported(self) -> None:
        candidate = {
            "question_id": "Q-091",
            "question_type": "unanswerable",
            "question_subtype": "unsupported_paper_detail",
            "question": "Actual?",
            "observed_answerability_status": "no_sufficient_evidence_found",
        }
        records = validate_unanswerability(
            [candidate],
            [
                {
                    "question_id": "Q-091",
                    "question": "Old?",
                    "answerability_evidence": {
                        "full_corpus_investigation": {"search_complete": True}
                    },
                }
            ],
        )
        self.assertIn("investigated_question_wording_mismatch", records[-1]["errors"])


if __name__ == "__main__":
    unittest.main()
