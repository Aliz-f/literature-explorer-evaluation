from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval import ragas_evaluation as evaluation
from literature_eval.rag_client import load_jsonl


def prepared_record(*, unanswerable: bool = False, substantive: bool = False) -> dict:
    return {
        "question_id": "Q-091" if unanswerable else "Q-001",
        "question": "Question?",
        "question_type": "unanswerable" if unanswerable else "conceptual",
        "reference": None if unanswerable else "Reference",
        "response": (
            "The premise is incorrect because the supplied evidence reports another result."
            if substantive
            else "I don't know."
        ),
        "conditional_unanswerable_metrics": substantive if unanswerable else False,
        "independent_retrieval_context_texts": ["retrieval"],
        "generation_associated_context_texts": ["generation"],
    }


class PreparationTests(unittest.TestCase):
    def test_jsonl_uses_only_physical_newlines_with_embedded_u2028(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "unicode.jsonl"
            path.write_text(
                json.dumps({"id": 1, "text": "before\u2028after"}, ensure_ascii=False)
                + "\n"
                + json.dumps({"id": 2, "text": "second"})
                + "\n",
                encoding="utf-8",
            )
            rows = load_jsonl(path)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["text"], "before\u2028after")

    def test_approved_frozen_inputs_and_responses_prepare_exactly_100(self) -> None:
        records, summary = evaluation.prepare_evaluation_inputs(write=False)
        self.assertEqual(len(records), 100)
        self.assertEqual(summary["answerable_records"], 90)
        self.assertEqual(summary["unanswerable_records"], 10)
        self.assertEqual(summary["response_correspondence"]["raw_records"], 200)
        self.assertEqual(records[90]["reference"], None)

    def test_unexplained_response_fingerprint_mismatch_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            normalized = root / "rag_collection_results.jsonl"
            raw = root / "rag_raw_responses.jsonl"
            normalized.write_text('{"changed":true}\n', encoding="utf-8")
            raw.write_text('{"changed":true}\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Unexplained"):
                evaluation.verify_response_fingerprints(
                    normalized, raw, evaluation.FREEZE, secrets=[]
                )

    def test_existing_review_sanitization_can_explain_local_fingerprint_difference(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            secret = b"https://private.invalid"
            normalized = root / "rag_collection_results.jsonl"
            raw = root / "rag_raw_responses.jsonl"
            normalized.write_text(
                json.dumps({"base_url": secret.decode(), "value": "ok"}) + "\n",
                encoding="utf-8",
            )
            raw.write_text(
                json.dumps({"note": secret.decode(), "value": "ok"}) + "\n",
                encoding="utf-8",
            )
            artifacts = []
            for name, path in (
                ("rag_collection_results.jsonl", normalized),
                ("rag_raw_responses.jsonl", raw),
            ):
                sanitized = evaluation._sanitized_review_bytes(path, [secret])
                artifacts.append(
                    {"artifact": name, "sha256": hashlib.sha256(sanitized).hexdigest()}
                )
            freeze = root / "freeze.json"
            freeze.write_text(
                json.dumps({"status": "approved", "artifacts": artifacts}), encoding="utf-8"
            )
            verified = evaluation.verify_response_fingerprints(
                normalized, raw, freeze, secrets=[secret]
            )
        self.assertEqual(
            verified["rag_collection_results.jsonl"]["verification_mode"],
            "approved_review_sanitization",
        )

    def test_metric_routing_keeps_retrieval_and_generation_contexts_separate(self) -> None:
        record = prepared_record()
        plan = {row["metric"]: row for row in evaluation.metric_plan(record)}
        self.assertEqual(
            plan["context_precision_with_reference"]["context_source"],
            "independent_retrieval_context_texts",
        )
        self.assertEqual(
            plan["context_recall"]["context_source"],
            "independent_retrieval_context_texts",
        )
        self.assertEqual(
            plan["faithfulness"]["context_source"],
            "generation_associated_context_texts",
        )
        kwargs = evaluation._metric_kwargs("faithfulness", record)
        self.assertEqual(kwargs["retrieved_contexts"], ["generation"])

    def test_unanswerable_applicability_and_conditional_metrics(self) -> None:
        plain = evaluation.metric_plan(prepared_record(unanswerable=True))
        self.assertTrue(all(not row["applicable"] for row in plain))
        substantive = evaluation.metric_plan(prepared_record(unanswerable=True, substantive=True))
        by_metric = {row["metric"]: row for row in substantive}
        self.assertTrue(by_metric["faithfulness"]["applicable"])
        self.assertTrue(by_metric["answer_relevancy"]["applicable"])
        for metric in evaluation.REFERENCE_METRICS:
            self.assertFalse(by_metric[metric]["applicable"])

    def test_missing_and_undefined_scores_are_never_converted_to_zero(self) -> None:
        selected = [prepared_record()]
        scores = [
            {
                "question_id": "Q-001",
                "judge_role": "primary",
                "config_fingerprint": "config",
                "metric": "faithfulness",
                "status": "undefined",
                "score": None,
            }
        ]
        summary = evaluation._summary_counts(
            selected,
            scores,
            [],
            judge_role="primary",
            config_fingerprint="config",
            events=[],
        )
        self.assertEqual(summary["metric_status_counts"]["undefined"], 1)
        self.assertFalse(summary["missing_scores_are_zero"])
        self.assertIsNone(scores[0]["score"])

    def test_checkpoint_resume_preserves_success_and_other_judges(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "scores.jsonl"
            store = evaluation.CheckpointStore(
                path, ("config_fingerprint", "judge_role", "question_id", "metric")
            )
            primary = {
                "config_fingerprint": "c",
                "judge_role": "primary",
                "question_id": "Q-001",
                "metric": "faithfulness",
                "status": "success",
                "score": 0.75,
            }
            secondary = {**primary, "judge_role": "secondary", "score": 0.5}
            store.upsert(primary)
            store.upsert(secondary)
            resumed = evaluation.CheckpointStore(
                path, ("config_fingerprint", "judge_role", "question_id", "metric")
            )
            key = ("c", "primary", "Q-001", "faithfulness")
            self.assertEqual(resumed.get(key)["score"], 0.75)
            self.assertEqual(len(resumed.records()), 2)


class TransportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.calls = 0

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def transport(self, handler, *, maximum: int = 10) -> evaluation.RestrictedCachingTransport:
        return evaluation.RestrictedCachingTransport(
            httpx.MockTransport(handler),
            allowed_paths={"/v1/chat/completions", "/v1/embeddings"},
            cache=evaluation.HTTPResponseCache(self.root / "cache"),
            budget=evaluation.AttemptBudget(maximum),
            event_journal=evaluation.AppendOnlyJsonl(self.root / "events.jsonl"),
            cache_provenance={"input_fingerprint": "i", "config_fingerprint": "c"},
            maximum_retries=0,
        )

    async def test_successful_request_cache_avoids_second_http_attempt(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.calls += 1
            return httpx.Response(200, json={"ok": True})

        transport = self.transport(handler)
        request = httpx.Request(
            "POST",
            "https://private.invalid/v1/chat/completions",
            json={"model": "judge", "messages": []},
        )
        first = await transport.handle_async_request(request)
        second = await transport.handle_async_request(request)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(self.calls, 1)
        events = load_jsonl(self.root / "events.jsonl")
        self.assertEqual(sum(row["event_kind"] == "http_attempt_started" for row in events), 1)
        self.assertEqual(sum(row["event_kind"] == "cache_hit" for row in events), 1)

    async def test_request_cap_is_enforced_at_http_boundary(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"ok": True})

        transport = self.transport(handler, maximum=1)
        for index in range(2):
            request = httpx.Request(
                "POST",
                "https://private.invalid/v1/chat/completions",
                json={"model": "judge", "messages": [{"content": str(index)}]},
            )
            if index == 0:
                await transport.handle_async_request(request)
            else:
                with self.assertRaises(evaluation.RequestCapExceeded):
                    await transport.handle_async_request(request)

    async def test_endpoint_restrictions_block_all_other_routes(self) -> None:
        transport = self.transport(lambda request: self.fail("blocked route reached the network"))
        with self.assertRaises(evaluation.EndpointRestrictionError):
            await transport.handle_async_request(
                httpx.Request(
                    "POST",
                    "https://private.invalid/v1/responses",
                    json={"model": "judge"},
                )
            )
        with self.assertRaises(evaluation.EndpointRestrictionError):
            await transport.handle_async_request(
                httpx.Request("GET", "https://private.invalid/v1/embeddings")
            )

    async def test_embedding_limit_rejects_without_truncation_or_http_call(self) -> None:
        transport = self.transport(
            lambda request: self.fail("over-limit embedding reached the network")
        )
        original = "x" * 513
        request = httpx.Request(
            "POST",
            "https://private.invalid/v1/embeddings",
            json={"model": "unknown-private-model", "input": original},
        )
        with self.assertRaises(evaluation.EmbeddingInputLimitError):
            await transport.handle_async_request(request)
        self.assertEqual(json.loads(request.content)["input"], original)
        events = load_jsonl(self.root / "events.jsonl")
        self.assertEqual(events[0]["event_kind"], "embedding_rejected")


if __name__ == "__main__":
    unittest.main()
