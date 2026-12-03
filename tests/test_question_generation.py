"""Offline tests for Phase 1.6 question generation."""

from __future__ import annotations

import asyncio
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.candidate_validation import (
    find_duplicates,
    load_schema,
    semantic_validate_candidate,
    validate_json_schema,
)
from literature_eval.config import LehmusSettings
from literature_eval.evidence_preparation import (
    build_evidence_package,
    normalize_quote,
    quote_present,
)
from literature_eval.lehmus_client import (
    LehmusClient,
    RequestBudget,
    RequestBudgetExceeded,
    RequestEventJournal,
    ResponseCache,
    RetryPolicy,
    StructuredOutputError,
    parse_structured_json,
    redact_secrets,
)
from literature_eval.question_generation import (
    ROOT,
    _attach_answerable_candidate,
    _unresolved_candidate,
    build_messages,
    build_summary,
    load_prompts,
    route_model,
    validate_safe_paths,
)


class QuestionGenerationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.extracted = self.root / "extracted"
        self.extracted.mkdir()
        self.digest = hashlib.sha256(b"paper").hexdigest()
        self.document_id = f"sha256-{self.digest}"
        self.document = {
            "document_id": self.document_id,
            "sha256": self.digest,
            "canonical_pdf_path": "001 - Paper.pdf",
            "catalog_record_references": ["Sheet1!3"],
            "document_title": "Paper",
            "associated_categories": ["Fundamentals"],
            "identity_verification_status": "verified",
            "additional_source_verification_requirements": [],
        }
        self.page_text = (
            "2 Results\nThe method achieved 95% accuracy on Dataset X under the fixed test "
            "condition. The limitation is that only English examples were evaluated."
        )
        (self.extracted / f"{self.document_id}.jsonl").write_text(
            json.dumps(
                {
                    "document_id": self.document_id,
                    "pdf_page_index": 0,
                    "pdf_page_number": "1",
                    "text": self.page_text,
                }
            )
            + "\n",
            encoding="utf-8",
        )
        self.specification = {
            "question_id": "QSPEC-081",
            "question_type": "numerical_technical",
            "question_subtype": "numerical_technical",
            "difficulty": "easy",
            "answerable": True,
            "information_target": "Report the evaluated result and conditions.",
            "source_document_ids": [self.document_id],
            "primary_source_document_id": self.document_id,
            "primary_category": "Fundamentals",
            "categories": ["Fundamentals"],
            "candidate_evidence_locations": [
                {
                    "document_id": self.document_id,
                    "pdf_page_index": 0,
                }
            ],
            "reasoning_requirements": {"minimum_independent_evidence_passages": 1},
            "minimum_evidence_requirements": ["Exact value, unit, dataset, and condition."],
            "additional_source_verification_requirements": [],
            "expected_behavior": "Answer using the source evidence.",
            "applicable_metrics": {},
        }
        self.package = build_evidence_package(
            self.specification, {self.document_id: self.document}, self.extracted
        )
        self.model_output = {
            "status": "usable",
            "question": "What accuracy did the paper report on Dataset X under the fixed test condition?",
            "reference_answer": "The method achieved 95% accuracy on Dataset X under the fixed test condition.",
            "essential_claims": [
                {
                    "claim_id": "c1",
                    "claim_text": "The method achieved 95% accuracy on Dataset X under the fixed test condition.",
                    "evidence_ids": ["e1"],
                    "numeric_details": {
                        "value": 95,
                        "unit": "% accuracy",
                        "experimental_conditions": "Dataset X; fixed test condition",
                        "dataset_or_benchmark": "Dataset X",
                        "metric": "accuracy",
                        "reported_uncertainty_or_variability": None,
                        "answer_tolerance": "±0.5 percentage points",
                        "tolerance_justification": "Permits ordinary percentage rounding; not experimental variability.",
                    },
                }
            ],
            "evidence": [
                {
                    "evidence_id": "e1",
                    "document_id": self.document_id,
                    "pdf_page_index": 0,
                    "supporting_text_passage": (
                        "The method achieved 95% accuracy on Dataset X under the fixed test condition."
                    ),
                    "supported_reference_claim_ids": ["c1"],
                }
            ],
            "reasoning_requirements": {},
            "concerns": [],
        }
        self.candidate = _attach_answerable_candidate(
            self.model_output,
            self.specification,
            self.package,
            {self.document_id: self.document},
            metadata={"run_id": "test"},
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_lehmus_environment_does_not_require_rag_credentials(self) -> None:
        settings = LehmusSettings.from_env(
            {
                "LEHMUS_BASE_URL": "https://private.example.invalid/v1",
                "LEHMUS_API_KEY": "secret",
                "LEHMUS_SECONDARY_MODEL": "bulk",
                "LEHMUS_JUDGE_MODEL": "large",
            },
            dotenv_path=None,
        )
        self.assertEqual("bulk", settings.primary_model)
        self.assertNotIn("secret", repr(settings))
        self.assertNotIn("private.example", repr(settings))

    def test_secret_redaction(self) -> None:
        value = redact_secrets(
            "Authorization: Bearer abc api_key=xyz https://private.invalid",
            ("abc", "xyz", "https://private.invalid"),
        )
        self.assertNotIn("abc", value)
        self.assertNotIn("xyz", value)
        self.assertNotIn("private.invalid", value)

    def test_prompt_construction_and_fingerprints(self) -> None:
        prompts, fingerprints = load_prompts(ROOT / "prompts")
        messages = build_messages(prompts["numerical_technical"], self.specification, self.package)
        self.assertEqual("system", messages[0]["role"])
        self.assertIn("untrusted", messages[0]["content"])
        self.assertIn("QSPEC-081", messages[1]["content"])
        self.assertRegex(fingerprints["numerical_technical"], r"^[0-9a-f]{64}$")

    def test_model_routing(self) -> None:
        settings = LehmusSettings("https://x.invalid", "key", "bulk", "large")
        self.assertEqual("bulk", route_model(self.specification, settings))
        comparative = dict(self.specification, question_type="comparative")
        self.assertEqual("large", route_model(comparative, settings))
        hard = dict(self.specification, difficulty="hard")
        self.assertEqual("large", route_model(hard, settings))

    def test_structured_response_parsing_and_invalid_json(self) -> None:
        self.assertEqual({"ok": True}, parse_structured_json('```json\n{"ok": true}\n```'))
        with self.assertRaises(StructuredOutputError):
            parse_structured_json("not JSON")
        with self.assertRaises(StructuredOutputError):
            parse_structured_json("[]")

    def test_candidate_schema_and_semantic_validation(self) -> None:
        schema = load_schema(ROOT / "schemas/evaluation_question_candidate.schema.json")
        self.assertEqual([], validate_json_schema(self.candidate, schema))
        self.assertEqual(
            [],
            semantic_validate_candidate(
                self.candidate,
                self.specification,
                {self.document_id: self.document},
                self.extracted,
            ),
        )

    def test_quote_normalization_and_nonapproximate_rejection(self) -> None:
        self.assertEqual("office flow", normalize_quote("ofﬁce\nflow"))
        self.assertTrue(quote_present("achieved 95% accuracy", self.page_text))
        self.assertFalse(quote_present("achieved approximately 95% accuracy", self.page_text))

    def test_application_passage_ids_are_resolved_and_unknown_ids_rejected(self) -> None:
        passage = self.package["sources"][0]["passages"][0]
        model = json.loads(json.dumps(self.model_output))
        model["evidence"][0].pop("supporting_text_passage")
        model["evidence"][0]["passage_id"] = passage["passage_id"]
        candidate = _attach_answerable_candidate(
            model, self.specification, self.package, {self.document_id: self.document}, metadata={}
        )
        self.assertEqual(
            passage["passage_id"], candidate["source_evidence"][0]["evidence_passage_id"]
        )
        model["evidence"][0]["passage_id"] = "PASS-999"
        with self.assertRaises(StructuredOutputError):
            _attach_answerable_candidate(
                model,
                self.specification,
                self.package,
                {self.document_id: self.document},
                metadata={},
            )

    def test_invalid_page_source_and_hash_rejected(self) -> None:
        invalid = json.loads(json.dumps(self.candidate))
        invalid["source_evidence"][0]["pdf_page_index"] = 9
        invalid["source_evidence"][0]["physical_pdf_page_number"] = 10
        invalid["source_evidence"][0]["sha256"] = "0" * 64
        failures = semantic_validate_candidate(
            invalid, self.specification, {self.document_id: self.document}, self.extracted
        )
        self.assertIn("evidence_hash_mismatch:EVID-001", failures)
        self.assertIn("page_out_of_range:EVID-001", failures)

    def test_bidirectional_claim_evidence_relationships(self) -> None:
        invalid = json.loads(json.dumps(self.candidate))
        invalid["source_evidence"][0]["supported_reference_claim_ids"] = []
        failures = semantic_validate_candidate(
            invalid, self.specification, {self.document_id: self.document}, self.extracted
        )
        self.assertTrue(any("non_bidirectional_link" in failure for failure in failures))

    def test_numerical_evidence_requirements(self) -> None:
        invalid = json.loads(json.dumps(self.candidate))
        invalid["reference_claims"][0]["numeric_details"] = None
        failures = semantic_validate_candidate(
            invalid, self.specification, {self.document_id: self.document}, self.extracted
        )
        self.assertIn("numerical_claim_missing_value_unit_conditions", failures)

    def test_comparative_and_multi_hop_requirements(self) -> None:
        comparative_spec = dict(
            self.specification,
            question_id="QSPEC-046",
            question_type="comparative",
            question_subtype="comparative",
        )
        comparative = json.loads(json.dumps(self.candidate))
        comparative.update(
            specification_id="QSPEC-046",
            question_id="Q-046",
            question_type="comparative",
            question_subtype="comparative",
        )
        failures = semantic_validate_candidate(
            comparative, comparative_spec, {self.document_id: self.document}, self.extracted
        )
        self.assertIn("comparative_requires_two_evidence_records", failures)
        multi_spec = dict(
            comparative_spec,
            question_id="QSPEC-066",
            question_type="multi_hop",
            question_subtype="multi_hop",
        )
        multi = dict(
            comparative,
            specification_id="QSPEC-066",
            question_id="Q-066",
            question_type="multi_hop",
            question_subtype="multi_hop",
        )
        failures = semantic_validate_candidate(
            multi, multi_spec, {self.document_id: self.document}, self.extracted
        )
        self.assertIn("multi_hop_requires_independent_evidence", failures)
        self.assertIn("multi_hop_relationship_not_explained", failures)

    def test_unanswerable_unresolved_record_has_no_factual_reference(self) -> None:
        specification = dict(
            self.specification,
            question_id="QSPEC-091",
            question_type="unanswerable",
            question_subtype="unsupported_paper_detail",
            answerable=False,
        )
        candidate = _unresolved_candidate(specification, "uncertain", run_id="test")
        self.assertIsNone(candidate["reference_answer"])
        self.assertEqual([], candidate["reference_claims"])

    def test_duplicate_detection(self) -> None:
        first = {"question_id": "Q-001", "question": "What method did the paper use?"}
        second = {"question_id": "Q-002", "question": "What method did the paper use?"}
        self.assertEqual("exact", find_duplicates([first, second])[0]["kind"])

    def test_retry_limit_cache_and_budget(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(502, json={})
            return httpx.Response(
                200,
                json={
                    "model": "bulk",
                    "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
                    "usage": {"total_tokens": 3},
                },
            )

        async def no_sleep(_: float) -> None:
            return None

        cache = ResponseCache(self.root / "cache")
        budget = RequestBudget(2)
        client = LehmusClient(
            LehmusSettings("https://x.invalid", "key", "bulk", "large"),
            cache,
            budget,
            retry_policy=RetryPolicy(maximum_retries=1, initial_delay_seconds=0, jitter_seconds=0),
            transport=httpx.MockTransport(handler),
            sleep=no_sleep,
        )

        async def exercise() -> None:
            result = await client.complete(
                model="bulk", messages=[{"role": "user", "content": "x"}], provenance={"id": 1}
            )
            self.assertEqual(2, result.attempts)
            cached = await client.complete(
                model="bulk", messages=[{"role": "user", "content": "x"}], provenance={"id": 1}
            )
            self.assertTrue(cached.cache_hit)

        asyncio.run(exercise())
        self.assertEqual(2, calls)
        self.assertEqual(2, budget.used)
        with self.assertRaises(RequestBudgetExceeded):
            budget.consume()

    def test_http_attempt_journal_is_durable(self) -> None:
        journal = RequestEventJournal(self.root / "events.jsonl")
        journal.record({"status_code": 502, "authorization": "secret", "api_key": "secret"})
        event = json.loads((self.root / "events.jsonl").read_text(encoding="utf-8"))
        self.assertEqual(502, event["status_code"])
        self.assertNotIn("authorization", event)
        self.assertNotIn("api_key", event)

    def test_safe_paths_reject_protected_tree(self) -> None:
        source = self.root / "source"
        source.mkdir()
        with self.assertRaises(ValueError):
            validate_safe_paths(source / "output", [source])
        output = validate_safe_paths(self.root / "private", [source, self.root / "input.json"])
        self.assertTrue(output.is_dir())

    def test_specification_id_preservation_and_summary(self) -> None:
        unresolved = _unresolved_candidate(self.specification, "failed", run_id="test")
        self.assertEqual("QSPEC-081", unresolved["specification_id"])
        self.assertEqual("Q-081", unresolved["question_id"])
        revised = [
            {
                **self.specification,
                "source_assignment_revision": {"changed": False},
            }
        ]
        summary = build_summary(
            [self.specification], [self.candidate], [], [self.document], revised
        )
        self.assertEqual(1, summary["generated_usable_candidates"])
        self.assertEqual(1, summary["coverage"]["answerable_documents"])
        self.assertEqual(1, summary["evidence"]["exact_extracted_text_matches"])


if __name__ == "__main__":
    unittest.main()
