from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from literature_eval import dataset_finalization as finalization


class DatasetFinalizationTests(unittest.TestCase):
    def test_metric_policy_separates_answerable_and_abstention_cases(self) -> None:
        answerable = finalization._metric_applicability(True)
        abstention = finalization._metric_applicability(False)

        self.assertTrue(answerable["context_recall"]["applicable"])
        self.assertFalse(answerable["abstention_evaluation"]["applicable"])
        self.assertFalse(abstention["context_recall"]["applicable"])
        self.assertTrue(abstention["abstention_evaluation"]["applicable"])
        self.assertEqual(abstention["faithfulness"]["mode"], "conditional_abstention_response")
        for policy in (answerable, abstention):
            self.assertTrue(policy["latency"]["applicable"])
            self.assertTrue(policy["request_success"]["applicable"])

    def test_latest_results_require_the_current_candidate_fingerprint(self) -> None:
        candidate = {"question_id": "Q-001", "question": "Current wording?"}
        fingerprint = finalization.canonical_fingerprint(candidate)
        rows = [
            {
                "question_id": "Q-001",
                "semantic_status": "complete",
                "provenance": {"candidate_fingerprint": "0" * 64},
            },
            {
                "question_id": "Q-001",
                "semantic_status": "failed",
                "provenance": {"candidate_fingerprint": fingerprint},
            },
            {
                "question_id": "Q-001",
                "semantic_status": "invalid_response",
                "provenance": {"candidate_fingerprint": fingerprint},
            },
        ]

        selected = finalization._latest_semantic_results([candidate], rows)

        self.assertEqual(selected["Q-001"]["semantic_status"], "invalid_response")

    def test_cache_record_requires_exact_request_provenance(self) -> None:
        result = {
            "provenance": {
                "candidate_fingerprint": "a" * 64,
                "retry_identity": "final",
            }
        }
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary)
            matching = {
                "status": "success",
                "provenance": {
                    "candidate_fingerprint": "a" * 64,
                    "retry_identity": "final",
                    "logical_request_id": "Q-092",
                },
                "content": "{}",
            }
            (cache / "match.json").write_text(json.dumps(matching), encoding="utf-8")
            (cache / "stale.json").write_text(
                json.dumps(
                    {
                        **matching,
                        "provenance": {
                            **matching["provenance"],
                            "retry_identity": "stale",
                        },
                    }
                ),
                encoding="utf-8",
            )

            path, record = finalization._cache_record(cache, "Q-092", result)

            self.assertEqual(path.name, "match.json")
            self.assertEqual(record["content"], "{}")

    def test_final_schema_preserves_exception_status(self) -> None:
        schema = json.loads(finalization.SCHEMA_PATH.read_text(encoding="utf-8"))
        record = {
            "schema_version": "1.0.0",
            "question_id": "Q-092",
            "question": "Why did most checks fail?",
            "question_type": "unanswerable",
            "question_subtype": "false_premise",
            "difficulty": "easy",
            "answerability_classification": "confirmed_contradiction",
            "reference_answer": None,
            "essential_reference_claims": [],
            "expected_response_behavior": "Reject the premise.",
            "source_document_ids": [],
            "categories": [],
            "source_documents": [],
            "supporting_evidence": [],
            "answerability_evidence": {},
            "numerical_answer_tolerances": [],
            "numerical_pdf_reviews": [],
            "metric_applicability": finalization._metric_applicability(False),
            "automated_validation": {
                "structural_status": "pass",
                "semantic_status": "invalid_response",
                "validation_status": "pending_review",
                "error_type": "StructuredOutputError",
                "provenance_fingerprint": "a" * 64,
                "provenance": {},
                "essential_claim_verdicts": [],
                "automated_pass": False,
            },
            "final_acceptance_status": "source_reviewed_structured_output_exception",
            "acceptance_reason": "Accepted by direct source review.",
            "original_candidate_fingerprint": "b" * 64,
        }
        validator = Draft202012Validator(schema)
        self.assertEqual(list(validator.iter_errors(record)), [])

        record["automated_validation"]["semantic_status"] = "complete"
        self.assertTrue(list(validator.iter_errors(record)))

    def test_serialization_is_deterministic(self) -> None:
        records = [{"question": "α", "question_id": "Q-001"}]
        first = finalization.json_bytes(records, jsonl=True)
        second = finalization.json_bytes(records, jsonl=True)
        self.assertEqual(first, second)
        self.assertEqual(finalization.sha256_bytes(first), finalization.sha256_bytes(second))


if __name__ == "__main__":
    unittest.main()
