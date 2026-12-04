from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx

from literature_eval import rag_collection
from literature_eval.artifact_integrity import restore_artifact, verify_snapshot
from literature_eval.config import RAGSettings
from literature_eval.rag_client import (
    CumulativeRequestBudget,
    EndpointResponse,
    LiteratureExplorerClient,
)


def frozen_inputs(test: unittest.TestCase) -> tuple[Path, Path, Path]:
    """Restore the exact approved input bytes into an isolated test directory."""
    temporary = tempfile.TemporaryDirectory()
    test.addCleanup(temporary.cleanup)
    root = Path(temporary.name)
    artifacts = verify_snapshot(rag_collection.ROOT / "review/phase1.8")
    dataset = root / rag_collection.DATASET.name
    requests = root / rag_collection.REQUESTS.name
    manifest = root / rag_collection.MANIFEST.name
    for path in (dataset, requests, manifest):
        restore_artifact(artifacts[path.name], root)
    return dataset, requests, manifest


def frozen_input_arguments(test: unittest.TestCase) -> list[str]:
    dataset, requests, manifest = frozen_inputs(test)
    return [
        "--dataset",
        str(dataset),
        "--requests",
        str(requests),
        "--manifest",
        str(manifest),
    ]


class FrozenInputTests(unittest.TestCase):
    def test_approved_fingerprints_and_exact_request_correspondence(self) -> None:
        records, requests, fingerprints = rag_collection.verify_frozen_inputs(*frozen_inputs(self))
        self.assertEqual(len(records), 100)
        self.assertEqual(len(requests), 100)
        self.assertEqual(fingerprints["dataset"], rag_collection.EXPECTED_DATASET_SHA256)
        self.assertEqual(fingerprints["requests"], rag_collection.EXPECTED_REQUESTS_SHA256)

    def test_tampered_frozen_dataset_is_rejected(self) -> None:
        dataset, requests, manifest = frozen_inputs(self)
        with dataset.open("a", encoding="utf-8") as output:
            output.write("\n")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            rag_collection.verify_frozen_inputs(dataset, requests, manifest)


class ParsingTests(unittest.TestCase):
    def test_generation_parsing_records_usage_finish_citations_and_context(self) -> None:
        parsed = rag_collection.parse_generation_response(
            json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": "answer",
                                "citations": [{"id": "paper"}],
                                "contexts": ["actual context"],
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"total_tokens": 9},
                    "sources": [{"source": "paper"}],
                }
            )
        )
        self.assertEqual(parsed["parse_status"], "parsed")
        self.assertEqual(parsed["generated_answer"], "answer")
        self.assertEqual(parsed["finish_reason"], "stop")
        self.assertEqual(parsed["usage"], {"total_tokens": 9})
        self.assertEqual(parsed["sources"], [{"source": "paper"}])
        self.assertTrue(parsed["actual_generation_contexts_exposed"])

    def test_retrieval_parsing_preserves_order_and_metadata(self) -> None:
        parsed = rag_collection.parse_retrieval_response(
            json.dumps(
                {
                    "chunks": [
                        {
                            "content": "first",
                            "document_id": "doc-1",
                            "score": 0.9,
                            "metadata": {"page": 2},
                            "section": "Methods",
                        },
                        {"text": "second", "source": "doc-2", "distance": 0.2},
                    ]
                }
            )
        )
        self.assertEqual(parsed["parse_status"], "parsed")
        self.assertEqual([row["text"] for row in parsed["retrieved_contexts"]], ["first", "second"])
        self.assertEqual(parsed["retrieved_contexts"][0]["source_identifier"], "doc-1")
        self.assertEqual(parsed["retrieved_contexts"][0]["metadata"], {"page": 2})
        self.assertEqual(
            parsed["retrieved_contexts"][0]["additional_metadata"],
            {"section": "Methods"},
        )

    def test_unknown_and_malformed_retrieval_shapes_are_explicit(self) -> None:
        unknown = rag_collection.parse_retrieval_response('{"unexpected":{"x":1}}')
        malformed = rag_collection.parse_retrieval_response("not-json")
        self.assertEqual(unknown["parse_status"], "unknown_shape")
        self.assertIn("Unsupported", unknown["parse_error"])
        self.assertEqual(malformed["parse_status"], "failed")
        self.assertIn("Malformed JSON", malformed["parse_error"])

    def test_malformed_context_fields_rejected_consistently(self) -> None:
        for chunk in ({"text": 4, "content": "ok"}, {"text": "ok", "content": 4}):
            retrieval = rag_collection.parse_retrieval_response(json.dumps({"contexts": [chunk]}))
            generation = rag_collection.parse_generation_response(
                json.dumps({"choices": [{"message": {"content": "ok", "contexts": [chunk]}}]})
            )
            self.assertEqual(retrieval["parse_status"], "unknown_shape")
            self.assertEqual(generation["parse_status"], "unknown_shape")
        self.assertEqual(
            rag_collection.parse_retrieval_response("[]")["parse_status"], "parsed_empty"
        )

    def test_http_success_and_parse_success_are_distinct(self) -> None:
        response = EndpointResponse(
            endpoint="retrieval",
            question_id="Q-001",
            cache_key="key",
            cache_hit=False,
            attempts=1,
            http_success=True,
            status_code=200,
            raw_body_text='{ "unknown": true }',
            raw_body_base64="",
            latency_seconds=0.25,
            logical_elapsed_seconds=0.25,
            raw_response_record_id="raw-1",
        )
        normalized = rag_collection.normalize_endpoint(response)
        self.assertTrue(normalized["http_success"])
        self.assertEqual(normalized["parse_status"], "unknown_shape")

    def test_summary_separates_latency_and_attempt_accounting(self) -> None:
        results = [
            {
                "generation": {
                    "http_success": True,
                    "parse_status": "parsed",
                    "latency_seconds": 1.0,
                    "cache_hit": False,
                    "generation_contexts": ["a", "b", "c"],
                },
                "retrieval": {
                    "http_success": True,
                    "parse_status": "parsed",
                    "latency_seconds": 2.0,
                    "retrieved_contexts": [{}, {}],
                    "cache_hit": False,
                },
            }
        ]
        events = [
            {"event_kind": "http_attempt_started", "retry_index": 0},
            {"event_kind": "http_attempt_finished", "retry_index": 0},
            {"event_kind": "http_attempt_started", "retry_index": 1},
        ]
        summary = rag_collection.build_summary(results, events, 20, 1)
        accounting = summary["request_accounting"]
        self.assertEqual(accounting["experiment_http_attempts_started"], 2)
        self.assertIsNone(accounting["project_wide_cumulative_reserved_attempts"])
        self.assertNotIn("actual_cumulative_http_attempts", accounting)
        budget = Mock(used=205, historical_attempts=200)
        accounting = rag_collection.build_summary(results, events, 900, 1, budget=budget)[
            "request_accounting"
        ]
        self.assertEqual(accounting["project_wide_cumulative_reserved_attempts"], 205)
        self.assertEqual(accounting["global_historical_baseline"], 200)
        self.assertEqual(accounting["remaining_global_budget"], 695)
        self.assertEqual(summary["request_accounting"]["retries"], 1)
        self.assertEqual(summary["endpoints"]["generation"]["latency_seconds"]["median"], 1.0)
        self.assertEqual(summary["endpoints"]["generation"]["chunk_counts"]["total"], 3)
        self.assertEqual(summary["endpoints"]["retrieval"]["chunk_counts"]["total"], 2)


class ExperimentIsolationTests(unittest.TestCase):
    def test_incompatible_trial_and_nonresume_reuse_fail_without_writes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            outputs = {
                name: directory / filename for name, filename in rag_collection.OUTPUT_NAMES.items()
            }
            config = {key: f"value-{key}" for key in rag_collection.EXPERIMENT_IDENTITY_FIELDS}
            with rag_collection.experiment_output_lock(directory):
                rag_collection.bind_experiment(outputs, config, resume=False)
                baseline = outputs["config"].read_bytes()
                for key in rag_collection.EXPERIMENT_IDENTITY_FIELDS:
                    with self.subTest(key=key), self.assertRaises(ValueError):
                        rag_collection.bind_experiment(
                            outputs, {**config, key: "different"}, resume=True
                        )
                with self.assertRaises(ValueError):
                    rag_collection.bind_experiment(outputs, config, resume=False)
                rag_collection.bind_experiment(outputs, config, resume=True)
                self.assertEqual(outputs["config"].read_bytes(), baseline)

    def test_lock_refuses_second_writer(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            with rag_collection.experiment_output_lock(directory):
                with self.assertRaises(ValueError):
                    with rag_collection.experiment_output_lock(directory):
                        self.fail("Second writer acquired the lock")
            with rag_collection.experiment_output_lock(directory):
                pass

    def test_unbound_results_are_never_adopted(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            outputs = {
                name: directory / filename for name, filename in rag_collection.OUTPUT_NAMES.items()
            }
            outputs["results"].write_text("{}\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                rag_collection.bind_experiment(outputs, {}, resume=True)
            self.assertFalse(outputs["config"].exists())
            self.assertEqual(outputs["results"].read_text(encoding="utf-8"), "{}\n")


class MockCollectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_complete_resume_and_incompatible_trial_make_no_additional_requests(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            budget = CumulativeRequestBudget(900, historical_attempts=200)
            settings = RAGSettings("https://offline.invalid", "offline-test-key")
            calls = []

            def handler(request):
                calls.append(request.url.path)
                if request.url.path.endswith("/chat/completions"):
                    return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
                return httpx.Response(200, json={"contexts": []})

            def make_client(*args, **kwargs):
                return LiteratureExplorerClient(
                    *args, **kwargs, transport=httpx.MockTransport(handler)
                )

            parser = rag_collection.build_parser()
            arguments = [
                *frozen_input_arguments(self),
                "--pilot",
                "--question-id",
                "Q-001",
                "--private-dir",
                str(directory),
                "--experiment-id",
                "offline-test",
                "--trial-id",
                "trial-1",
            ]
            with (
                patch.object(rag_collection.RAGSettings, "from_env", return_value=settings),
                patch.object(rag_collection, "PersistentRequestBudget", return_value=budget),
                patch.object(rag_collection, "LiteratureExplorerClient", side_effect=make_client),
            ):
                self.assertEqual(await rag_collection.collect(parser.parse_args(arguments)), 0)
                self.assertEqual(len(calls), 2)
                results = directory / rag_collection.OUTPUT_NAMES["results"]
                original = results.read_bytes()
                resumed = parser.parse_args([*arguments, "--resume"])
                self.assertEqual(await rag_collection.collect(resumed), 0)
                self.assertEqual(results.read_bytes(), original)
                resumed.trial_id = "trial-2"
                with self.assertRaises(ValueError):
                    await rag_collection.collect(resumed)
                self.assertEqual(len(calls), 2)
                self.assertEqual(budget.used, 202)
                self.assertEqual(results.read_bytes(), original)


class DryRunTests(unittest.IsolatedAsyncioTestCase):
    async def test_dry_run_never_loads_credentials(self) -> None:
        parser = rag_collection.build_parser()
        args = parser.parse_args([*frozen_input_arguments(self), "--pilot", "--dry-run"])
        with patch.object(
            rag_collection.RAGSettings,
            "from_env",
            side_effect=AssertionError("credentials must not load"),
        ):
            self.assertEqual(await rag_collection.collect(args), 0)


if __name__ == "__main__":
    unittest.main()
