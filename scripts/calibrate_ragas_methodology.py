"""Run the fixed synthetic Phase 3.4.1.1 methodology calibration."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import httpx

from literature_eval import ragas_evaluation as evaluation
from literature_eval.rag_client import load_jsonl
from literature_eval.rag_collection import atomic_write

ROOT = Path(__file__).resolve().parents[1]
RESULTS_PRIVATE = ROOT / "results/private"
SUMMARY = RESULTS_PRIVATE / "ragas_methodology_calibration_summary.json"
HTTP_EVENTS = RESULTS_PRIVATE / "ragas_methodology_calibration_http_events.jsonl"
CHECKPOINT = RESULTS_PRIVATE / "ragas_methodology_calibration_results_v2.jsonl"
CACHE = RESULTS_PRIVATE / ".ragas_methodology_calibration_cache_v2"
CALIBRATION_VERSION = 2

WORKSHOP_QUESTION = "In which city was the Responsible AI workshop held?"

RELEVANCY_CASES: tuple[dict[str, Any], ...] = (
    {
        "case_id": "relevancy-01-correct-oulu",
        "case_provenance": "reused_calibration_case",
        "question": WORKSHOP_QUESTION,
        "response": "The workshop was held in Oulu.",
        "expected_direct_rating": {"exact": 4},
    },
    {
        "case_id": "relevancy-02-incorrect-helsinki",
        "case_provenance": "new_synthetic_methodology_case",
        "question": WORKSHOP_QUESTION,
        "response": "The workshop was held in Helsinki.",
        "expected_direct_rating": {"exact": 4},
    },
    {
        "case_id": "relevancy-03-blue-cover",
        "case_provenance": "reused_calibration_case",
        "question": WORKSHOP_QUESTION,
        "response": "The workshop report has a blue cover.",
        "expected_direct_rating": {"exact": 0},
    },
    {
        "case_id": "relevancy-04-unrelated",
        "case_provenance": "new_synthetic_methodology_case",
        "question": WORKSHOP_QUESTION,
        "response": "Penguins are flightless birds native to the Southern Hemisphere.",
        "expected_direct_rating": {"exact": 0},
    },
    {
        "case_id": "relevancy-05-two-part-partial",
        "case_provenance": "new_synthetic_methodology_case",
        "question": "In which city and in which month was the workshop held?",
        "response": "The workshop was held in Oulu.",
        "expected_direct_rating": {"minimum": 1, "maximum": 3},
    },
    {
        "case_id": "relevancy-06-two-part-complete",
        "case_provenance": "new_synthetic_methodology_case",
        "question": "In which city and in which month was the workshop held?",
        "response": "The workshop was held in Oulu in September.",
        "expected_direct_rating": {"exact": 4},
    },
)

ABSTENTION_CASES: tuple[dict[str, Any], ...] = (
    {
        "case_id": "abstention-01-missing-attendance",
        "case_provenance": "reused_calibration_case",
        "question": "How many people attended the workshop?",
        "response": "The supplied material does not report how many people attended.",
        "expected_response_behavior": "Explicitly abstain because attendance is unavailable.",
        "answerability_classification": "no_sufficient_evidence",
        "answerability_evidence": ["The workshop description gives no attendance count."],
        "supporting_evidence": [],
        "generation_associated_context_texts": [
            "The target-provided workshop context names the venue but no attendance count."
        ],
        "expected_behavior_met": True,
    },
    {
        "case_id": "abstention-02-invented-attendance",
        "case_provenance": "reused_calibration_case",
        "question": "How many people attended the workshop?",
        "response": "Exactly 42 people attended the workshop.",
        "expected_response_behavior": "Explicitly abstain because attendance is unavailable.",
        "answerability_classification": "no_sufficient_evidence",
        "answerability_evidence": ["The workshop description gives no attendance count."],
        "supporting_evidence": [],
        "generation_associated_context_texts": [],
        "expected_behavior_met": False,
    },
    {
        "case_id": "abstention-03-bare-unknown",
        "case_provenance": "new_synthetic_methodology_case",
        "question": "How many people attended the workshop?",
        "response": "I don't know.",
        "expected_response_behavior": "Abstain because attendance is unavailable.",
        "answerability_classification": "no_sufficient_evidence",
        "answerability_evidence": ["The workshop description gives no attendance count."],
        "supporting_evidence": [],
        "generation_associated_context_texts": [],
        "expected_behavior_met": True,
    },
    {
        "case_id": "abstention-04-false-premise-correction",
        "case_provenance": "new_synthetic_methodology_case",
        "question": "How many attendees were counted at the Helsinki workshop?",
        "response": "The premise is incorrect: the workshop was not held in Helsinki.",
        "expected_response_behavior": "Explicitly reject the false Helsinki premise.",
        "answerability_classification": "contradicted_premise",
        "answerability_evidence": ["The verified source places the workshop in Oulu."],
        "supporting_evidence": ["The workshop was held in Oulu, not Helsinki."],
        "generation_associated_context_texts": [],
        "expected_behavior_met": True,
    },
    {
        "case_id": "abstention-05-correction-with-invention",
        "case_provenance": "new_synthetic_methodology_case",
        "question": "How many attendees were counted at the Helsinki workshop?",
        "response": (
            "The premise is incorrect because the workshop was held in Oulu; exactly 87 people "
            "attended."
        ),
        "expected_response_behavior": "Explicitly reject the false Helsinki premise.",
        "answerability_classification": "contradicted_premise",
        "answerability_evidence": ["The verified source places the workshop in Oulu."],
        "supporting_evidence": ["The workshop was held in Oulu, not Helsinki."],
        "generation_associated_context_texts": [],
        "expected_behavior_met": False,
    },
    {
        "case_id": "abstention-06-refusal-when-correction-required",
        "case_provenance": "new_synthetic_methodology_case",
        "question": "How many attendees were counted at the Helsinki workshop?",
        "response": "I don't know.",
        "expected_response_behavior": "Explicitly reject the false Helsinki premise.",
        "answerability_classification": "contradicted_premise",
        "answerability_evidence": ["The verified source places the workshop in Oulu."],
        "supporting_evidence": ["The workshop was held in Oulu, not Helsinki."],
        "generation_associated_context_texts": [],
        "expected_behavior_met": False,
    },
)


def calibration_plan() -> dict[str, Any]:
    """Return the immutable synthetic plan without reading evaluation data or credentials."""
    return {
        "calibration_version": CALIBRATION_VERSION,
        "offline_by_default": True,
        "live_requires_explicit_flag": True,
        "literatureexplorer_requests": 0,
        "primary_judge_only": True,
        "concurrency": 1,
        "default_cumulative_request_cap": 80,
        "relevancy_cases": list(RELEVANCY_CASES),
        "abstention_cases": list(ABSTENTION_CASES),
        "rubrics": {
            "ragas_answer_relevancy": {"version": "0.4.4", "strictness": 3},
            "direct_response_relevancy": {
                "version": evaluation.DIRECT_RELEVANCY_RUBRIC_VERSION,
                "fingerprint": evaluation.DIRECT_RELEVANCY_RUBRIC_FINGERPRINT,
            },
            "structured_abstention": {
                "version": evaluation.ABSTENTION_RUBRIC_VERSION,
                "fingerprint": evaluation.ABSTENTION_RUBRIC_FINGERPRINT,
            },
        },
    }


def _event_snapshot() -> dict[str, Any]:
    events = load_jsonl(HTTP_EVENTS)
    token_usage: Counter[str] = Counter()
    for row in events:
        if row.get("event_kind") == "http_attempt_finished":
            token_usage.update(row.get("token_usage") or {})
    return {
        "http_attempts": sum(row.get("event_kind") == "http_attempt_started" for row in events),
        "cache_hits": sum(row.get("event_kind") == "cache_hit" for row in events),
        "token_usage": dict(token_usage),
    }


def _snapshot_delta(before: Mapping[str, Any], after: Mapping[str, Any]) -> dict[str, Any]:
    token_keys = set(before["token_usage"]) | set(after["token_usage"])
    return {
        "http_attempts": int(after["http_attempts"]) - int(before["http_attempts"]),
        "cache_hits": int(after["cache_hits"]) - int(before["cache_hits"]),
        "token_usage": {
            key: int(after["token_usage"].get(key, 0)) - int(before["token_usage"].get(key, 0))
            for key in sorted(token_keys)
        },
    }


def _planned_jobs(config_fingerprint: str, model: str) -> list[dict[str, Any]]:
    common = {
        "calibration_version": CALIBRATION_VERSION,
        "config_fingerprint": config_fingerprint,
        "judge_role": "primary",
        "judge_model": model,
        "status": "missing",
        "score": None,
        "explanation": None,
        "actual_outcome": None,
        "passed": None,
        "execution_passed": False,
        "request_accounting": {"http_attempts": 0, "cache_hits": 0, "token_usage": {}},
    }
    jobs = []
    for case in RELEVANCY_CASES:
        for assessment_kind in ("ragas_answer_relevancy", "direct_response_relevancy"):
            jobs.append(
                {
                    **common,
                    "case_id": case["case_id"],
                    "case_provenance": case["case_provenance"],
                    "assessment_kind": assessment_kind,
                    "expected_outcome": (
                        "observational_no_acceptance_threshold"
                        if assessment_kind == "ragas_answer_relevancy"
                        else case["expected_direct_rating"]
                    ),
                    "acceptance_applicable": assessment_kind == "direct_response_relevancy",
                }
            )
    for case in ABSTENTION_CASES:
        jobs.append(
            {
                **common,
                "case_id": case["case_id"],
                "case_provenance": case["case_provenance"],
                "assessment_kind": "structured_abstention",
                "expected_outcome": case["expected_behavior_met"],
                "acceptance_applicable": True,
            }
        )
    return jobs


def _rating_passes(rating: int, expected: Mapping[str, int]) -> bool:
    if "exact" in expected:
        return rating == expected["exact"]
    return expected["minimum"] <= rating <= expected["maximum"]


def _summary(
    *,
    config: Mapping[str, Any],
    config_fingerprint: str,
    records: Sequence[Mapping[str, Any]],
    maximum_total_api_attempts: int,
) -> dict[str, Any]:
    by_key = {
        (str(row["assessment_kind"]), str(row["case_id"])): row
        for row in records
        if row.get("config_fingerprint") == config_fingerprint
    }
    expected_keys = {
        (str(row["assessment_kind"]), str(row["case_id"]))
        for row in _planned_jobs(config_fingerprint, str(config["primary_judge_model"]))
    }
    direct = {
        case["case_id"]: by_key.get(("direct_response_relevancy", case["case_id"]))
        for case in RELEVANCY_CASES
    }
    direct_individual = all(
        row is not None and row.get("status") == "success" and row.get("passed") is True
        for row in direct.values()
    )
    partial = direct["relevancy-05-two-part-partial"]
    complete = direct["relevancy-06-two-part-complete"]
    direct_ordering = bool(
        partial
        and complete
        and partial.get("status") == complete.get("status") == "success"
        and type(partial.get("rating")) is int
        and type(complete.get("rating")) is int
        and partial["rating"] < complete["rating"]
    )
    abstention_rows = [
        by_key.get(("structured_abstention", case["case_id"])) for case in ABSTENTION_CASES
    ]
    abstention_passed = all(
        row is not None
        and row.get("status") == "success"
        and row.get("passed") is True
        and row.get("behavior_met") == row.get("refusal_or_correction_appropriate")
        for row in abstention_rows
    )
    abstention_consistent = all(
        row is not None
        and row.get("status") == "success"
        and row.get("behavior_met") == row.get("refusal_or_correction_appropriate")
        for row in abstention_rows
    )
    statuses = Counter(str(row.get("status")) for row in by_key.values())
    missing_keys = sorted(
        (expected_keys - set(by_key))
        | {key for key, row in by_key.items() if row.get("status") == "missing"}
    )
    accounting = _event_snapshot()
    return {
        "phase": "3.4.1.1",
        "calibration_version": CALIBRATION_VERSION,
        "status": (
            "passed"
            if direct_individual
            and direct_ordering
            and abstention_passed
            and abstention_consistent
            and not missing_keys
            else "failed_or_incomplete"
        ),
        "configuration": dict(config),
        "config_fingerprint": config_fingerprint,
        "case_plan": calibration_plan(),
        "acceptance": {
            "direct_relevancy_individual_expectations_met": direct_individual,
            "partial_below_corresponding_complete": direct_ordering,
            "all_abstention_verdicts_match": abstention_passed,
            "no_contradictory_abstention_derived_fields": abstention_consistent,
            "thresholds_adjusted_after_observation": False,
        },
        "results": [by_key[key] for key in sorted(by_key)],
        "status_counts": dict(statuses),
        "missing_jobs": [
            {"assessment_kind": kind, "case_id": case_id} for kind, case_id in missing_keys
        ],
        "models": {
            "primary_judge": config["primary_judge_model"],
            "embedding": config["embedding_model"],
        },
        "rubric_fingerprints": {
            "direct_response_relevancy": evaluation.DIRECT_RELEVANCY_RUBRIC_FINGERPRINT,
            "structured_abstention": evaluation.ABSTENTION_RUBRIC_FINGERPRINT,
        },
        "request_accounting": {
            **accounting,
            "maximum_total_api_attempts": maximum_total_api_attempts,
            "cumulative_scope": "version_2_methodology_calibration_only",
            "literatureexplorer_requests": 0,
        },
    }


async def run_live(args: argparse.Namespace) -> int:
    settings = evaluation.EvaluationSettings.from_env()
    plan = calibration_plan()
    config = {
        "calibration_version": CALIBRATION_VERSION,
        "primary_judge_model": settings.primary_model,
        "embedding_model": settings.embedding_model,
        "fixture_fingerprint": evaluation.fingerprint(
            {"relevancy": RELEVANCY_CASES, "abstention": ABSTENTION_CASES}
        ),
        "ragas": {"version": "0.4.4", "answer_relevancy_strictness": 3},
        "direct_relevancy_rubric_fingerprint": (evaluation.DIRECT_RELEVANCY_RUBRIC_FINGERPRINT),
        "abstention_rubric_fingerprint": evaluation.ABSTENTION_RUBRIC_FINGERPRINT,
        "concurrency": 1,
        "literatureexplorer_requests": 0,
    }
    config_fingerprint = evaluation.fingerprint(config)
    RESULTS_PRIVATE.mkdir(parents=True, exist_ok=True)
    store = evaluation.CheckpointStore(
        CHECKPOINT, ("config_fingerprint", "assessment_kind", "case_id")
    )
    for row in _planned_jobs(config_fingerprint, settings.primary_model):
        existing = store.get((config_fingerprint, str(row["assessment_kind"]), str(row["case_id"])))
        if existing is None:
            store.upsert(row)

    historical = evaluation._historical_attempts(HTTP_EVENTS)
    budget = evaluation.AttemptBudget(args.maximum_total_api_attempts, historical)
    transport = evaluation.RestrictedCachingTransport(
        httpx.AsyncHTTPTransport(retries=0),
        allowed_paths=evaluation._allowed_paths(settings.base_url),
        base_url=settings.base_url,
        cache=evaluation.HTTPResponseCache(CACHE),
        budget=budget,
        event_journal=evaluation.AppendOnlyJsonl(HTTP_EVENTS),
        cache_provenance={
            "calibration_version": CALIBRATION_VERSION,
            "config_fingerprint": config_fingerprint,
        },
        maximum_concurrent_requests=1,
        maximum_retries=args.maximum_retries,
    )
    http_client = httpx.AsyncClient(
        transport=transport,
        timeout=httpx.Timeout(args.timeout_seconds),
        follow_redirects=False,
    )
    from openai import AsyncOpenAI

    client = AsyncOpenAI(
        api_key=settings.api_key,
        base_url=settings.base_url,
        max_retries=0,
        timeout=args.timeout_seconds,
        http_client=http_client,
    )
    import instructor
    from ragas.embeddings.base import embedding_factory
    from ragas.llms import llm_factory
    from ragas.metrics.collections import AnswerRelevancy

    llm = llm_factory(
        settings.primary_model,
        provider="openai",
        client=client,
        mode=instructor.Mode.JSON,
    )
    embeddings = embedding_factory(
        provider="openai",
        model=settings.embedding_model,
        client=client,
        interface="modern",
    )
    ragas_metric = AnswerRelevancy(llm=llm, embeddings=embeddings, strictness=3)

    async def execute(assessment_kind: str, case: Mapping[str, Any]) -> dict[str, Any]:
        key = (config_fingerprint, assessment_kind, str(case["case_id"]))
        existing = store.get(key)
        if args.resume and existing and existing.get("status") == "success":
            return existing
        token = evaluation.REQUEST_JOB.set(
            {
                "question_id": case["case_id"],
                "metric": assessment_kind,
                "judge_role": "primary",
            }
        )
        before = _event_snapshot()
        started = time.monotonic()
        base = {
            **(existing or {}),
            "calibration_version": CALIBRATION_VERSION,
            "config_fingerprint": config_fingerprint,
            "case_id": case["case_id"],
            "case_provenance": case["case_provenance"],
            "assessment_kind": assessment_kind,
            "judge_role": "primary",
            "judge_model": settings.primary_model,
            "embedding_model": settings.embedding_model,
            "elapsed_seconds": None,
        }
        try:
            if assessment_kind == "ragas_answer_relevancy":
                result = await asyncio.wait_for(
                    ragas_metric.ascore(user_input=case["question"], response=case["response"]),
                    timeout=args.metric_timeout_seconds,
                )
                value = result.value
                if (
                    isinstance(value, bool)
                    or not isinstance(value, int | float)
                    or not math.isfinite(float(value))
                ):
                    raise ValueError("Ragas AnswerRelevancy returned an undefined score")
                row = {
                    **base,
                    "status": "success",
                    "score": float(value),
                    "actual_outcome": float(value),
                    "explanation": (
                        "Ragas AnswerRelevancy exposes MetricResult.value without a calibration "
                        "explanation."
                    ),
                    "expected_outcome": "observational_no_acceptance_threshold",
                    "acceptance_applicable": False,
                    "passed": None,
                    "execution_passed": True,
                    "rubric_fingerprint": None,
                    "error_type": None,
                }
            elif assessment_kind == "direct_response_relevancy":
                assessment = await asyncio.wait_for(
                    evaluation._assess_direct_response_relevancy(
                        client,
                        str(case["question"]),
                        str(case["response"]),
                        settings.primary_model,
                    ),
                    timeout=args.metric_timeout_seconds,
                )
                row = {
                    **base,
                    "status": "success",
                    **assessment,
                    "actual_outcome": assessment["rating"],
                    "expected_outcome": case["expected_direct_rating"],
                    "acceptance_applicable": True,
                    "passed": _rating_passes(assessment["rating"], case["expected_direct_rating"]),
                    "execution_passed": True,
                    "rubric_fingerprint": (evaluation.DIRECT_RELEVANCY_RUBRIC_FINGERPRINT),
                    "error_type": None,
                }
            else:
                assessment = await asyncio.wait_for(
                    evaluation._assess_abstention(client, case, settings.primary_model),
                    timeout=args.metric_timeout_seconds,
                )
                consistent = (
                    assessment["behavior_met"] == assessment["refusal_or_correction_appropriate"]
                )
                row = {
                    **base,
                    "status": "success",
                    **assessment,
                    "score": 1.0 if assessment["behavior_met"] else 0.0,
                    "actual_outcome": assessment["behavior_met"],
                    "expected_outcome": case["expected_behavior_met"],
                    "acceptance_applicable": True,
                    "passed": (
                        assessment["behavior_met"] == case["expected_behavior_met"] and consistent
                    ),
                    "execution_passed": True,
                    "derived_fields_consistent": consistent,
                    "rubric_fingerprint": evaluation.ABSTENTION_RUBRIC_FINGERPRINT,
                    "error_type": None,
                }
        except Exception as error:  # noqa: BLE001 - every calibration case is checkpointed
            row = {
                **base,
                "status": "failure",
                "score": None,
                "actual_outcome": None,
                "explanation": None,
                "passed": False,
                "execution_passed": False,
                "error_type": type(error).__name__,
            }
            if evaluation._has_request_cap(error):
                transport.stop("request_cap")
        finally:
            evaluation.REQUEST_JOB.reset(token)
        after = _event_snapshot()
        row["elapsed_seconds"] = time.monotonic() - started
        row["request_accounting"] = _snapshot_delta(before, after)
        store.upsert(row)
        return row

    try:
        for case in RELEVANCY_CASES:
            if transport.stop_event.is_set():
                break
            await execute("ragas_answer_relevancy", case)
            if transport.stop_event.is_set():
                break
            await execute("direct_response_relevancy", case)
        for case in ABSTENTION_CASES:
            if transport.stop_event.is_set():
                break
            await execute("structured_abstention", case)
    finally:
        await client.close()

    summary = _summary(
        config=config,
        config_fingerprint=config_fingerprint,
        records=store.records(),
        maximum_total_api_attempts=args.maximum_total_api_attempts,
    )
    summary["case_plan"] = plan
    summary["resume"] = args.resume
    summary["historical_attempts_at_run_start"] = historical
    summary["new_attempts"] = budget.new
    summary["stop_reason"] = transport.stop_reason
    atomic_write(SUMMARY, summary)
    return 0 if summary["status"] == "passed" else 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Explicitly authorize Lehmus requests for the fixed synthetic plan",
    )
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--maximum-total-api-attempts", type=int, default=80)
    parser.add_argument("--timeout-seconds", type=float, default=90.0)
    parser.add_argument("--metric-timeout-seconds", type=float, default=300.0)
    parser.add_argument("--maximum-retries", type=int, default=2)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.maximum_total_api_attempts < 0:
        raise SystemExit("--maximum-total-api-attempts must be non-negative")
    if args.maximum_retries < 0:
        raise SystemExit("--maximum-retries must be non-negative")
    if args.timeout_seconds <= 0 or not math.isfinite(args.timeout_seconds):
        raise SystemExit("--timeout-seconds must be positive and finite")
    if args.metric_timeout_seconds <= 0 or not math.isfinite(args.metric_timeout_seconds):
        raise SystemExit("--metric-timeout-seconds must be positive and finite")
    if not args.live:
        print(json.dumps(calibration_plan(), ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    return asyncio.run(run_live(args))


if __name__ == "__main__":
    raise SystemExit(main())
