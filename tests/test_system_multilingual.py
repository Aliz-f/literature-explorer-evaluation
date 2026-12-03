"""Mock-only regression tests for Phase 4.6 multilingual evaluation."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from literature_eval.config import RAGSettings
from literature_eval.rag_client import CumulativeRequestBudget, load_jsonl
from literature_eval.system_multilingual import (
    START,
    STOP,
    load_design,
    plan,
    response_language,
    run,
)


async def no_wait(_delay):
    return None


class DesignTests(unittest.TestCase):
    def test_fixed_representative_cohort_and_translations(self):
        cases, baseline, _, _ = load_design()
        self.assertEqual(len(cases), 20)
        self.assertEqual(
            {case["question_type"] for case in cases},
            {
                "conceptual",
                "paper_specific",
                "comparative",
                "multi_hop",
                "numerical_technical",
                "unanswerable",
            },
        )
        self.assertEqual({case["difficulty"] for case in cases}, {"easy", "medium", "hard"})
        self.assertEqual(len({case["finnish"] for case in cases}), 20)
        self.assertEqual(len({case["persian"] for case in cases}), 20)
        self.assertEqual(plan(cases)["planned_requests"], 80)
        for case in cases:
            self.assertEqual(baseline[case["question_id"]]["question"], case["question"])

    def test_response_language_is_separate_and_conservative(self):
        self.assertTrue(
            response_language("Tämä on tutkimuksen mukaan tulos.", "fi")[
                "matches_expected"
            ]
        )
        self.assertTrue(response_language("این پاسخ بر اساس مقاله است.", "fa")["matches_expected"])
        self.assertFalse(response_language("This answer is English.", "fa")["matches_expected"])
        self.assertIsNone(response_language("A short answer.", "fi")["matches_expected"])


class RunTests(unittest.IsolatedAsyncioTestCase):
    async def test_complete_run_sends_each_translation_once_per_endpoint(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "multilingual"
            cases, _, _, _ = load_design()
            seen = []

            def handler(request):
                index = len(seen)
                trial_index, within = divmod(index, 40)
                case = cases[within // 2]
                route = ("generation", "retrieval")[within % 2]
                field = ("finnish", "persian")[trial_index]
                payload = json.loads(request.content)
                expected = (
                    {"messages": [{"role": "user", "content": case[field]}]}
                    if route == "generation"
                    else {"query": case[field]}
                )
                self.assertEqual(payload, expected)
                seen.append(payload)
                if route == "generation":
                    answer = (
                        "Tämä on tutkimuksen mukaan vastaus."
                        if field == "finnish"
                        else "این پاسخ بر اساس مقاله است."
                    )
                    return httpx.Response(200, json={"choices": [{"message": {"content": answer}}]})
                return httpx.Response(200, json={"contexts": []})

            summary = await run(
                directory,
                RAGSettings("https://example.invalid", "mock-only"),
                CumulativeRequestBudget(STOP, START),
                transport=httpx.MockTransport(handler),
                sleep=no_wait,
            )
            self.assertEqual(len(seen), 80)
            self.assertEqual(summary["status"], "executed_pending_review")
            self.assertEqual(summary["project_wide_cumulative_reserved_attempts"], 605)
            events = load_jsonl(directory / "multilingual_http_events.jsonl")
            starts = [row for row in events if row["event_kind"] == "http_attempt_started"]
            self.assertEqual(len({row["cache_key"] for row in starts}), 80)
            report = json.loads((directory / "multilingual_language_summary.json").read_text())
            self.assertEqual(
                report["by_language"]["fi"]["generation_response_language"][
                    "expected_language_matches"
                ],
                20,
            )
            self.assertEqual(
                report["by_language"]["fa"]["generation_response_language"][
                    "expected_language_matches"
                ],
                20,
            )

