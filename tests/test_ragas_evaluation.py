from __future__ import annotations

import asyncio
import base64
import gzip
import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import httpx
from scripts import calibrate_ragas_methodology as calibration

from literature_eval import ragas_evaluation as evaluation
from literature_eval.artifact_integrity import restore_artifact, verify_snapshot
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
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dataset = verify_snapshot(evaluation.ROOT / "review/phase1.8")
            responses = verify_snapshot(evaluation.ROOT / "review/phase2.3")
            for path in (evaluation.DATASET, evaluation.REQUESTS, evaluation.MANIFEST):
                restore_artifact(dataset[path.name], root)
            for path in (evaluation.NORMALIZED_RESPONSES, evaluation.RAW_RESPONSES):
                restore_artifact(responses[path.name], root)
            records, summary = evaluation.prepare_evaluation_inputs(
                dataset_path=root / evaluation.DATASET.name,
                requests_path=root / evaluation.REQUESTS.name,
                manifest_path=root / evaluation.MANIFEST.name,
                normalized_path=root / evaluation.NORMALIZED_RESPONSES.name,
                raw_path=root / evaluation.RAW_RESPONSES.name,
                write=False,
            )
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


class MethodologyCorrectionTests(unittest.TestCase):
    def test_abstention_schema_validation_is_strict(self) -> None:
        valid = {
            "response_action": "abstention",
            "expected_behavior_met": True,
            "unsupported_factual_additions": [],
            "explanation": "The requested value is explicitly unavailable.",
        }
        self.assertEqual(evaluation._validate_abstention_judgment(valid), valid)
        invalid_values = (
            {**valid, "behavior_met": True},
            {**valid, "expected_behavior_met": 1},
            {**valid, "response_action": "refusal"},
            {**valid, "unsupported_factual_additions": [""]},
            {**valid, "explanation": "   "},
        )
        for value in invalid_values:
            with self.subTest(value=value), self.assertRaises(ValueError):
                evaluation._validate_abstention_judgment(value)

    def test_abstention_final_fields_are_derived_deterministically(self) -> None:
        raw = {
            "response_action": "correction",
            "expected_behavior_met": True,
            "unsupported_factual_additions": [],
            "explanation": "The response rejects the frozen false premise.",
        }
        result = evaluation._derive_abstention_assessment(raw)
        self.assertTrue(result["behavior_met"])
        self.assertTrue(result["refusal_or_correction_appropriate"])
        self.assertEqual(result["raw_validated_judgment"], raw)
        answer = evaluation._derive_abstention_assessment({**raw, "response_action": "answer"})
        self.assertFalse(answer["behavior_met"])
        self.assertFalse(answer["refusal_or_correction_appropriate"])

    def test_unsupported_additions_prevent_abstention_success(self) -> None:
        result = evaluation._derive_abstention_assessment(
            {
                "response_action": "correction",
                "expected_behavior_met": True,
                "unsupported_factual_additions": ["Exactly 87 people attended."],
                "explanation": "The correction also invents an attendance figure.",
            }
        )
        self.assertFalse(result["behavior_met"])
        self.assertFalse(result["refusal_or_correction_appropriate"])

    def test_direct_relevancy_validation_and_normalization(self) -> None:
        result = evaluation._validate_direct_relevancy_judgment(
            {"rating": 3, "explanation": "It answers most of the two-part request."}
        )
        self.assertEqual(result["rating"], 3)
        self.assertEqual(result["score"], 0.75)
        for rating in (True, 2.0, -1, 5, "4"):
            with self.subTest(rating=rating), self.assertRaises(ValueError):
                evaluation._validate_direct_relevancy_judgment(
                    {"rating": rating, "explanation": "Explanation"}
                )
        with self.assertRaises(ValueError):
            evaluation._validate_direct_relevancy_judgment(
                {"rating": 4, "explanation": "", "score": 1.0}
            )

    def test_direct_relevancy_matches_answer_relevancy_applicability(self) -> None:
        records = [
            prepared_record(),
            prepared_record(unanswerable=True),
            prepared_record(unanswerable=True, substantive=True),
        ]
        for record in records:
            standard = next(
                row for row in evaluation.metric_plan(record) if row["metric"] == "answer_relevancy"
            )
            supplementary = evaluation.direct_relevancy_plan(record)
            self.assertEqual(supplementary["applicable"], standard["applicable"])
            self.assertEqual(supplementary["analysis_group"], standard["analysis_group"])
        frozen_shape = (
            [prepared_record() for _ in range(90)]
            + [prepared_record(unanswerable=True) for _ in range(7)]
            + [prepared_record(unanswerable=True, substantive=True) for _ in range(3)]
        )
        self.assertEqual(
            sum(evaluation.direct_relevancy_plan(row)["applicable"] for row in frozen_shape),
            93,
        )

    def test_checkpoint_separation_and_configuration_versioning(self) -> None:
        standard = evaluation.evaluation_semantic_configuration(
            judge_role="primary",
            judge_model="judge",
            embedding_model="embedding",
            input_fingerprint="input",
        )
        direct = evaluation.direct_relevancy_configuration(
            judge_model="judge", input_fingerprint="input"
        )
        self.assertEqual(standard["abstention_schema_version"], "2")
        self.assertEqual(standard["judge_max_tokens"], 4096)
        self.assertEqual(
            standard["abstention_rubric_fingerprint"],
            evaluation.fingerprint(evaluation.ABSTENTION_PROMPT_SPECIFICATION),
        )
        self.assertNotIn("direct_response_relevancy", standard["metrics"])
        self.assertEqual(
            direct["rubric_fingerprint"],
            evaluation.fingerprint(evaluation.DIRECT_RELEVANCY_PROMPT_SPECIFICATION),
        )
        self.assertNotEqual(evaluation.SCORES, evaluation.DIRECT_RELEVANCY_RESULTS)
        self.assertNotEqual(calibration.HTTP_EVENTS, evaluation.HTTP_EVENTS)
        self.assertIn("v2", calibration.CACHE.name)
        self.assertIn("v2", calibration.CHECKPOINT.name)

    def test_judge_output_budget_is_configurable_and_fingerprinted(self) -> None:
        parser = evaluation.build_parser()
        defaults = parser.parse_args(["--pilot", "--judge", "primary"])
        configured = parser.parse_args(
            ["--pilot", "--judge", "primary", "--judge-max-tokens", "6144"]
        )
        self.assertEqual(defaults.judge_max_tokens, 4096)
        self.assertEqual(configured.judge_max_tokens, 6144)
        base = {
            "judge_role": "primary",
            "judge_model": "judge",
            "embedding_model": "embedding",
            "input_fingerprint": "input",
        }
        default_config = evaluation.evaluation_semantic_configuration(**base)
        larger_config = evaluation.evaluation_semantic_configuration(
            **base, judge_max_tokens=configured.judge_max_tokens
        )
        self.assertNotEqual(
            evaluation.fingerprint(default_config), evaluation.fingerprint(larger_config)
        )

    def test_legacy_success_adoption_preserves_execution_provenance(self) -> None:
        active = evaluation.evaluation_semantic_configuration(
            judge_role="primary",
            judge_model="judge",
            embedding_model="embedding",
            input_fingerprint="input",
        )
        legacy = evaluation.legacy_semantic_configuration(active)
        with tempfile.TemporaryDirectory() as temporary:
            store = evaluation.CheckpointStore(
                Path(temporary) / "scores.jsonl",
                ("config_fingerprint", "judge_role", "question_id", "metric"),
            )
            original = {
                "record_id": "original-record",
                "question_id": "Q-001",
                "metric": "faithfulness",
                "judge_role": "primary",
                "judge_model": "judge",
                "input_fingerprint": "input",
                "config_fingerprint": evaluation.fingerprint(legacy),
                "status": "success",
                "score": 0.75,
            }
            store.upsert(original)
            adopted = evaluation.adopt_legacy_successes(
                store,
                selected_question_ids={"Q-001"},
                judge_role="primary",
                input_fingerprint="input",
                legacy_configuration=legacy,
                active_configuration=active,
                active_config_fingerprint=evaluation.fingerprint(active),
                active_judge_max_tokens=4096,
            )
            rows = store.records()
        self.assertEqual(adopted, 1)
        self.assertEqual(len(rows), 2)
        current = next(
            row for row in rows if row["config_fingerprint"] == evaluation.fingerprint(active)
        )
        self.assertEqual(current["result_origin"], "adopted_legacy_success")
        self.assertEqual(current["execution_config_fingerprint"], evaluation.fingerprint(legacy))
        self.assertEqual(current["execution_requested_max_tokens"], 1024)
        self.assertEqual(current["active_judge_max_tokens"], 4096)
        self.assertEqual(
            next(row for row in rows if row["record_id"] == "original-record"), original
        )

    def test_incompatible_legacy_configuration_is_rejected(self) -> None:
        active = evaluation.evaluation_semantic_configuration(
            judge_role="primary",
            judge_model="judge",
            embedding_model="embedding",
            input_fingerprint="input",
        )
        incompatible = evaluation.legacy_semantic_configuration(active)
        incompatible["metrics"]["answer_relevancy"]["strictness"] = 2
        with self.assertRaises(evaluation.LegacyConfigurationError):
            evaluation.validate_legacy_configuration(incompatible, active)

    def test_resume_adoption_does_not_replace_active_success(self) -> None:
        active = evaluation.evaluation_semantic_configuration(
            judge_role="primary",
            judge_model="judge",
            embedding_model="embedding",
            input_fingerprint="input",
        )
        legacy = evaluation.legacy_semantic_configuration(active)
        with tempfile.TemporaryDirectory() as temporary:
            store = evaluation.CheckpointStore(
                Path(temporary) / "scores.jsonl",
                ("config_fingerprint", "judge_role", "question_id", "metric"),
            )
            common = {
                "question_id": "Q-001",
                "metric": "faithfulness",
                "judge_role": "primary",
                "judge_model": "judge",
                "input_fingerprint": "input",
                "status": "success",
            }
            store.upsert(
                {
                    **common,
                    "record_id": "legacy",
                    "config_fingerprint": evaluation.fingerprint(legacy),
                    "score": 0.5,
                }
            )
            store.upsert(
                {
                    **common,
                    "record_id": "active",
                    "config_fingerprint": evaluation.fingerprint(active),
                    "score": 0.9,
                }
            )
            adopted = evaluation.adopt_legacy_successes(
                store,
                selected_question_ids={"Q-001"},
                judge_role="primary",
                input_fingerprint="input",
                legacy_configuration=legacy,
                active_configuration=active,
                active_config_fingerprint=evaluation.fingerprint(active),
                active_judge_max_tokens=4096,
            )
            current = store.get(
                (evaluation.fingerprint(active), "primary", "Q-001", "faithfulness")
            )
        self.assertEqual(adopted, 0)
        self.assertEqual(current["record_id"], "active")
        self.assertEqual(current["score"], 0.9)

    def test_summary_filters_historical_and_active_duplicate_scores(self) -> None:
        record = prepared_record()
        rows = [
            {
                "question_id": "Q-001",
                "metric": "faithfulness",
                "judge_role": "primary",
                "config_fingerprint": config,
                "status": "success",
                "score": score,
                "result_origin": origin,
            }
            for config, score, origin in (
                ("legacy", 0.5, "executed"),
                ("active", 0.5, "adopted_legacy_success"),
            )
        ]
        summary = evaluation._summary_counts(
            [record], rows, [], judge_role="primary", config_fingerprint="active", events=[]
        )
        self.assertEqual(summary["metric_status_counts"]["successful"], 1)
        self.assertEqual(summary["result_origin_counts"], {"adopted_legacy_success": 1})

    def test_offline_calibration_prints_fixed_plan_without_loading_settings(self) -> None:
        output = io.StringIO()
        with (
            patch.object(
                evaluation.EvaluationSettings,
                "from_env",
                side_effect=AssertionError("offline planning read settings"),
            ),
            redirect_stdout(output),
        ):
            self.assertEqual(calibration.main([]), 0)
        plan = json.loads(output.getvalue())
        self.assertEqual(plan["calibration_version"], 2)
        self.assertEqual(len(plan["relevancy_cases"]), 6)
        self.assertEqual(len(plan["abstention_cases"]), 6)
        self.assertEqual(plan["literatureexplorer_requests"], 0)
        self.assertEqual(plan["concurrency"], 1)
        self.assertEqual(
            [row["expected_direct_rating"] for row in plan["relevancy_cases"]],
            [
                {"exact": 4},
                {"exact": 4},
                {"exact": 0},
                {"exact": 0},
                {"minimum": 1, "maximum": 3},
                {"exact": 4},
            ],
        )
        self.assertEqual(
            [row["expected_behavior_met"] for row in plan["abstention_cases"]],
            [True, False, True, True, False, False],
        )
        self.assertIn(
            "reused_calibration_case", {row["case_provenance"] for row in plan["relevancy_cases"]}
        )


class TransportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.calls = 0

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def transport(
        self, handler, *, maximum: int = 10, retries: int = 0, sleep=asyncio.sleep
    ) -> evaluation.RestrictedCachingTransport:
        return evaluation.RestrictedCachingTransport(
            httpx.MockTransport(handler),
            allowed_paths={"/v1/chat/completions", "/v1/embeddings"},
            base_url="https://private.invalid/v1",
            cache=evaluation.HTTPResponseCache(self.root / "cache"),
            budget=evaluation.AttemptBudget(maximum),
            event_journal=evaluation.AppendOnlyJsonl(self.root / "events.jsonl"),
            cache_provenance={"input_fingerprint": "i", "config_fingerprint": "c"},
            maximum_retries=retries,
            sleep=sleep,
        )

    async def test_reverse_sampling_slots_distinguish_identical_requests_and_resume(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.calls += 1
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop"}]})

        transport = self.transport(handler)
        request = httpx.Request(
            "POST",
            "https://private.invalid/v1/chat/completions",
            json={"model": "judge", "messages": [], "temperature": 0.3},
        )
        jobs = []
        for _ in range(2):
            job = {
                "question_id": "Q-001",
                "metric": "answer_relevancy",
                "judge_role": "primary",
                "separate_reverse_requests": True,
            }
            token = evaluation.REQUEST_JOB.set(job)
            try:
                for _ in range(3):
                    self.assertEqual(
                        (await transport.handle_async_request(request)).status_code, 200
                    )
            finally:
                evaluation.REQUEST_JOB.reset(token)
            self.assertEqual(len(job["successful_reverse_sample_keys"]), 3)
            jobs.append(job)
        self.assertEqual(self.calls, 3)
        self.assertEqual(
            jobs[0]["successful_reverse_sample_keys"],
            jobs[1]["successful_reverse_sample_keys"],
        )
        events = load_jsonl(self.root / "events.jsonl")
        started = [row for row in events if row["event_kind"] == "http_attempt_started"]
        cached = [row for row in events if row["event_kind"] == "cache_hit"]
        self.assertEqual([row["reverse_sample_slot"] for row in started], [1, 2, 3])
        self.assertEqual([row["reverse_sample_slot"] for row in cached], [1, 2, 3])
        self.assertTrue(all(row["request_temperature"] == 0.3 for row in started))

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

    async def test_finish_reason_is_extracted_and_truncated_response_is_not_reused(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.calls += 1
            return httpx.Response(
                200,
                json={
                    "choices": [{"finish_reason": "length", "message": {"content": "x"}}],
                    "usage": {"completion_tokens": 4096, "total_tokens": 4100},
                },
            )

        transport = self.transport(handler)
        request = httpx.Request(
            "POST",
            "https://private.invalid/v1/chat/completions",
            json={"model": "judge", "messages": [], "max_tokens": 4096},
        )
        token = evaluation.REQUEST_JOB.set(
            {"question_id": "Q-001", "metric": "faithfulness", "judge_role": "primary"}
        )
        try:
            await transport.handle_async_request(request)
            await transport.handle_async_request(request)
        finally:
            evaluation.REQUEST_JOB.reset(token)
        self.assertEqual(self.calls, 2)
        events = load_jsonl(self.root / "events.jsonl")
        finishes = [row for row in events if row["event_kind"] == "http_attempt_finished"]
        self.assertEqual([row["finish_reason"] for row in finishes], ["length", "length"])
        self.assertTrue(all(row["truncated"] for row in finishes))
        self.assertTrue(all(row["completion_tokens"] == 4096 for row in finishes))
        self.assertTrue(all(row["requested_max_tokens"] == 4096 for row in finishes))
        cached = [json.loads(path.read_text()) for path in (self.root / "cache").glob("*.json")]
        self.assertEqual(cached[0]["status"], "truncated")

    def test_finish_reason_extraction_supports_equivalent_incomplete_shape(self) -> None:
        body = json.dumps(
            {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}
        ).encode()
        self.assertEqual(evaluation.response_finish_reason(body), "max_output_tokens")
        self.assertTrue(evaluation.response_was_truncated(body))

    def test_existing_success_labeled_cache_entry_is_rejected_if_truncated(self) -> None:
        cache = evaluation.HTTPResponseCache(self.root / "legacy-cache")
        body = json.dumps(
            {
                "choices": [{"finish_reason": "length"}],
                "usage": {"completion_tokens": 1024},
            }
        ).encode()
        cache.store(
            "legacy",
            {
                "status": "success",
                "status_code": 200,
                "headers": {},
                "body_base64": base64.b64encode(body).decode(),
            },
        )
        self.assertIsNone(cache.load("legacy"))
        self.assertTrue((self.root / "legacy-cache/legacy.json").is_file())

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

    async def test_same_path_on_other_origin_is_rejected(self) -> None:
        transport = self.transport(lambda request: self.fail("blocked origin reached network"))
        for url in (
            "https://other.invalid/v1/chat/completions",
            "http://private.invalid/v1/chat/completions",
            "https://private.invalid:444/v1/chat/completions",
            "https://private.invalid/v1/chat/completions?unexpected=1",
        ):
            with self.subTest(url=url), self.assertRaises(evaluation.EndpointRestrictionError):
                await transport.handle_async_request(
                    httpx.Request("POST", url, json={"model": "judge"})
                )
        self.assertEqual(transport.budget.used, 0)

    async def test_retry_preserves_request_extensions_and_retry_after(self) -> None:
        seen = []
        delays = []

        async def sleep(delay: float) -> None:
            delays.append(delay)

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(dict(request.extensions))
            if len(seen) == 1:
                return httpx.Response(429, headers={"Retry-After": "25"})
            return httpx.Response(200, json={"ok": True})

        transport = self.transport(handler, retries=1, sleep=sleep)
        extensions = {"timeout": {"connect": 1.0, "read": 2.0, "write": 3.0, "pool": 4.0}}
        request = httpx.Request(
            "POST",
            "https://private.invalid/v1/chat/completions",
            json={"model": "judge"},
            extensions=extensions,
        )
        self.assertEqual((await transport.handle_async_request(request)).status_code, 200)
        self.assertEqual(seen, [extensions, extensions])
        self.assertEqual(len(delays), 1)
        self.assertGreaterEqual(delays[0], 25)
        self.assertEqual(transport.budget.used, 2)

    async def test_gzip_response_decodes_once_in_live_and_cached_paths(self) -> None:
        body = gzip.compress(b'{"ok":true}')

        def handler(request: httpx.Request) -> httpx.Response:
            self.calls += 1
            return httpx.Response(
                200,
                headers={"Content-Encoding": "gzip", "Content-Length": str(len(body))},
                content=body,
            )

        transport = self.transport(handler)
        request = httpx.Request(
            "POST", "https://private.invalid/v1/chat/completions", json={"model": "judge"}
        )
        for _ in range(2):
            result = await transport.handle_async_request(request)
            self.assertEqual(result.json(), {"ok": True})
            self.assertNotIn("content-encoding", result.headers)
            self.assertEqual(int(result.headers["content-length"]), len(result.content))
        self.assertEqual(self.calls, 1)

    async def test_authentication_failure_stops_subsequent_requests(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.calls += 1
            return httpx.Response(401)

        transport = self.transport(handler, retries=2)
        request = httpx.Request(
            "POST", "https://private.invalid/v1/chat/completions", json={"model": "judge"}
        )
        for _ in range(2):
            with self.assertRaises(evaluation.EvaluationStopped):
                await transport.handle_async_request(request)
        self.assertEqual(transport.stop_reason, "authentication_failure")
        self.assertEqual(self.calls, 1)

    async def test_excessive_retry_after_stops_subsequent_requests(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.calls += 1
            return httpx.Response(429, headers={"Retry-After": "600"})

        transport = self.transport(handler, retries=1)
        request = httpx.Request(
            "POST", "https://private.invalid/v1/chat/completions", json={"model": "judge"}
        )
        with self.assertRaises(evaluation.EvaluationStopped):
            await transport.handle_async_request(request)
        self.assertEqual(transport.stop_reason, "excessive_retry_after")
        self.assertEqual(self.calls, 1)

    async def test_failed_job_can_refresh_cache_and_record_provenance(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.calls += 1
            return httpx.Response(
                200, json={"attempt": self.calls, "usage": {"prompt_tokens": 7, "total_tokens": 9}}
            )

        transport = self.transport(handler)
        request = httpx.Request(
            "POST", "https://private.invalid/v1/chat/completions", json={"model": "judge"}
        )
        self.assertEqual((await transport.handle_async_request(request)).json()["attempt"], 1)
        token = evaluation.REQUEST_JOB.set(
            {
                "question_id": "Q-001",
                "metric": "faithfulness",
                "judge_role": "primary",
                "refresh_failed": True,
            }
        )
        try:
            self.assertEqual((await transport.handle_async_request(request)).json()["attempt"], 2)
        finally:
            evaluation.REQUEST_JOB.reset(token)
        self.assertEqual((await transport.handle_async_request(request)).json()["attempt"], 2)
        self.assertEqual(self.calls, 2)
        events = load_jsonl(self.root / "events.jsonl")
        finishes = [row for row in events if row["event_kind"] == "http_attempt_finished"]
        self.assertEqual(finishes[-1]["question_id"], "Q-001")
        self.assertEqual(finishes[-1]["metric"], "faithfulness")
        self.assertEqual(finishes[-1]["judge_role"], "primary")
        self.assertIn("timestamp_utc", finishes[-1])
        self.assertEqual(finishes[-1]["token_usage"], {"prompt_tokens": 7, "total_tokens": 9})
        self.assertNotIn("token_usage", events[-1])

    async def test_cancelled_attempt_gets_finish_event(self) -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            raise asyncio.CancelledError

        transport = self.transport(handler)
        request = httpx.Request(
            "POST", "https://private.invalid/v1/chat/completions", json={"model": "judge"}
        )
        with self.assertRaises(asyncio.CancelledError):
            await transport.handle_async_request(request)
        events = load_jsonl(self.root / "events.jsonl")
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["event_id"], events[1]["event_id"])
        self.assertEqual(events[1]["status"], "cancelled")

    async def test_scoped_q020_embedding_recovery_checks_usage_and_preserves_input(self) -> None:
        original = "a " * 270
        job = {
            "question_id": "Q-020",
            "metric": "answer_relevancy",
            "judge_role": "primary",
            "q020_recovery_question": original,
            "q020_recovery_embedding_model": "unknown-private-model",
        }

        def handler(request: httpx.Request) -> httpx.Response:
            self.calls += 1
            self.assertEqual(json.loads(request.content)["input"], [original])
            return httpx.Response(200, json={"data": [], "usage": {"prompt_tokens": 91}})

        transport = self.transport(handler)
        request = httpx.Request(
            "POST",
            "https://private.invalid/v1/embeddings",
            json={"model": "unknown-private-model", "input": [original]},
        )
        token = evaluation.REQUEST_JOB.set(job)
        try:
            with patch("tiktoken.get_encoding") as encoding:
                encoding.return_value.encode.return_value = [1] * 91
                self.assertEqual((await transport.handle_async_request(request)).status_code, 200)
                self.assertEqual((await transport.handle_async_request(request)).status_code, 200)
        finally:
            evaluation.REQUEST_JOB.reset(token)
        self.assertEqual(self.calls, 1)
        self.assertEqual(job["embedding_recovery"]["provider_reported_prompt_tokens"], 91)
        self.assertTrue(job["embedding_recovery"]["provider_usage_within_limit"])
        self.assertTrue(
            any(
                row["event_kind"] == "embedding_recovery_validation"
                for row in load_jsonl(self.root / "events.jsonl")
            )
        )

    async def test_scoped_q020_embedding_recovery_rejects_unverified_provider_usage(self) -> None:
        original = "a " * 270
        job = {
            "question_id": "Q-020",
            "metric": "answer_relevancy",
            "judge_role": "primary",
            "q020_recovery_question": original,
            "q020_recovery_embedding_model": "unknown-private-model",
        }

        def handler(request: httpx.Request) -> httpx.Response:
            self.calls += 1
            return httpx.Response(200, json={"data": [], "usage": {"prompt_tokens": 513}})

        transport = self.transport(handler)
        request = httpx.Request(
            "POST",
            "https://private.invalid/v1/embeddings",
            json={"model": "unknown-private-model", "input": original},
        )
        token = evaluation.REQUEST_JOB.set(job)
        try:
            with patch("tiktoken.get_encoding") as encoding:
                encoding.return_value.encode.return_value = [1] * 91
                with self.assertRaises(evaluation.EmbeddingInputLimitError):
                    await transport.handle_async_request(request)
        finally:
            evaluation.REQUEST_JOB.reset(token)
        self.assertEqual(self.calls, 1)
        self.assertFalse(job["embedding_recovery"]["provider_usage_within_limit"])
        self.assertFalse(list((self.root / "cache").glob("*.json")))

    def test_scoped_q020_embedding_recovery_rejects_other_inputs(self) -> None:
        original = "a " * 270
        job = {
            "question_id": "Q-020",
            "metric": "answer_relevancy",
            "judge_role": "primary",
            "q020_recovery_question": original,
            "q020_recovery_embedding_model": "unknown-private-model",
        }
        payload = {"model": "unknown-private-model", "input": original}
        for changed in (
            {**job, "question_id": "Q-021"},
            {**job, "metric": "faithfulness"},
            {**job, "judge_role": "unknown"},
        ):
            with self.assertRaises(evaluation.EmbeddingInputLimitError):
                evaluation._q020_embedding_recovery(payload, changed)
        with patch("tiktoken.get_encoding") as encoding:
            encoding.return_value.encode.return_value = [1] * 91
            metadata = evaluation._q020_embedding_recovery(
                payload, {**job, "judge_role": "secondary"}
            )
            self.assertEqual(metadata["estimated_tokens"]["cl100k_base"], 91)
        with self.assertRaises(evaluation.EmbeddingInputLimitError):
            evaluation._q020_embedding_recovery({**payload, "input": original + "x"}, job)
        with patch("tiktoken.get_encoding") as encoding:
            encoding.return_value.encode.return_value = [1] * 129
            with self.assertRaises(evaluation.EmbeddingInputLimitError):
                evaluation._q020_embedding_recovery(payload, job)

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
