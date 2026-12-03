"""Mock-only regression tests for Phase 4.7 source-explicit evaluation."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.config import RAGSettings
from literature_eval.rag_client import CumulativeRequestBudget, load_jsonl
from literature_eval.system_consistency import _run_trials
from literature_eval.system_source_explicit import (
    MANDATORY_IDS,
    TRIALS,
    load_design,
    plan,
    source_explicit_report,
)


async def no_wait(_delay):
    return None


class DesignTests(unittest.TestCase):
    def test_sources_are_named_without_replacing_frozen_questions(self):
        cases, baseline, _, _ = load_design()
        self.assertEqual(len(cases), 20)
        self.assertTrue(MANDATORY_IDS <= {case["question_id"] for case in cases})
        for case in cases:
            self.assertEqual(baseline[case["question_id"]]["question"], case["question"])
            self.assertNotEqual(case["source_explicit"], case["question"])
            self.assertTrue(
                all(title in case["source_explicit"] for title in case["source_titles"])
            )

    def test_report_preserves_missing_denominator(self):
        summary = {
            "status": "stopped_or_incomplete",
            "protocol_sha256": "test",
            "comparisons": {},
            "unexecuted_cases": [["source-explicit-01", "Q-001", "generation"]],
            "attempted_without_result": [],
        }
        report = source_explicit_report([], summary)
        self.assertEqual(report["experiment_denominator"]["planned_requests"], 40)
        self.assertEqual(len(report["missing_responses"]), 1)


class RunTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_runner_sends_only_source_explicit_variants(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "source-explicit"
            design = load_design()
            cases = design[0]
            approval = {"phase": "4.6", "manifest_sha256": "mock", "artifact_sha256": {}}
            spec = plan(cases, 525, approval)
            prior = {f"prior-{number}": number for number in range(201, 526)}
            seen = []

            def handler(request):
                case = cases[len(seen) // 2]
                route = ("generation", "retrieval")[len(seen) % 2]
                payload = json.loads(request.content)
                expected = (
                    {"messages": [{"role": "user", "content": case["source_explicit"]}]}
                    if route == "generation"
                    else {"query": case["source_explicit"]}
                )
                self.assertEqual(payload, expected)
                seen.append(payload)
                if route == "generation":
                    return httpx.Response(
                        200, json={"choices": [{"message": {"content": "Answer"}}]}
                    )
                return httpx.Response(200, json={"contexts": []})

            summary = await _run_trials(
                directory,
                RAGSettings("https://example.invalid", "mock-only"),
                CumulativeRequestBudget(575, 525),
                prior,
                design,
                spec,
                Path("unused-for-mock"),
                transport=httpx.MockTransport(handler),
                sleep=no_wait,
                trials=TRIALS,
                artifact_prefix="source_explicit",
                query_field="source_explicit",
            )
            self.assertEqual(len(seen), 40)
            self.assertEqual(summary["status"], "executed_pending_review")
            starts = [
                row
                for row in load_jsonl(directory / "source_explicit_http_events.jsonl")
                if row["event_kind"] == "http_attempt_started"
            ]
            self.assertEqual(len({row["cache_key"] for row in starts}), 40)

