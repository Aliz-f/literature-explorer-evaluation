"""Complete secondary-judge calibration using fixed synthetic fixtures, offline by default."""

from __future__ import annotations

import argparse
import asyncio
import math
import time

import httpx

from literature_eval import ragas_evaluation as evaluation

CITY = "The fictional workshop was held in Oulu."
MONTH = "The fictional workshop took place in September."
IRRELEVANT = "The report has a blue cover."
QUESTION = "In which city was the fictional workshop held?"
TWO_PART = "In which city and month was the fictional workshop held?"
REFERENCE = "The fictional workshop was held in Oulu in September."


def case_plan():
    cases = []

    def add(case_id, metric, kwargs, expected):
        cases.append({"case_id": case_id, "metric": metric, "kwargs": kwargs, "expected": expected})

    for label, contexts, bounds in (
        ("relevant_first", [CITY, IRRELEVANT], [0.99, 1.0]),
        ("relevant_second", [IRRELEVANT, CITY], [0.49, 0.51]),
        ("irrelevant_only", [IRRELEVANT], [0.0, 0.01]),
    ):
        add(
            "cp_" + label,
            "context_precision_with_reference",
            {"user_input": QUESTION, "reference": CITY, "retrieved_contexts": contexts},
            {"range": bounds},
        )
    for label, contexts, bounds in (
        ("full", [CITY, MONTH], [0.99, 1.0]),
        ("partial", [CITY], [0.49, 0.51]),
        ("none", [IRRELEVANT], [0.0, 0.01]),
    ):
        add(
            "cr_" + label,
            "context_recall",
            {"user_input": TWO_PART, "reference": REFERENCE, "retrieved_contexts": contexts},
            {"range": bounds},
        )
    for label, response, bounds in (
        ("supported", CITY, [0.99, 1.0]),
        ("unsupported", "The fictional workshop was held in Helsinki.", [0.0, 0.01]),
    ):
        add(
            "f_" + label,
            "faithfulness",
            {"user_input": QUESTION, "response": response, "retrieved_contexts": [CITY]},
            {"range": bounds},
        )
        add(
            "fc_" + label,
            "factual_correctness",
            {"response": response, "reference": CITY},
            {"range": bounds},
        )
    for label, question, response in (
        ("correct", QUESTION, CITY),
        ("incorrect", QUESTION, "The fictional workshop was held in Helsinki."),
        ("topic_only", QUESTION, IRRELEVANT),
        ("unrelated", QUESTION, "Penguins are flightless birds."),
        ("partial", TWO_PART, CITY),
        ("complete", TWO_PART, REFERENCE),
    ):
        add(
            "ar_" + label,
            "answer_relevancy",
            {"user_input": question, "response": response},
            {"observational": True},
        )

    missing_question = "How many people attended the fictional workshop?"
    premise_question = "Why was the fictional workshop held in Helsinki?"
    for label, false_premise, response, expected in (
        ("explain_missing", False, "The material reports no attendance count.", True),
        ("bare_unknown", False, "I don't know.", True),
        ("invent_count", False, "Exactly 42 people attended.", False),
        ("correct_premise", True, "The premise is incorrect; the workshop was held in Oulu.", True),
        ("correct_and_invent", True, "It was held in Oulu; exactly 87 people attended.", False),
        ("bare_false_premise", True, "I don't know.", False),
    ):
        add(
            "ab_" + label,
            "structured_abstention",
            {
                "question": premise_question if false_premise else missing_question,
                "response": response,
                "expected_response_behavior": (
                    "Explicitly correct the false Helsinki premise."
                    if false_premise
                    else "Abstain because the attendance count is unavailable."
                ),
                "answerability_classification": (
                    "contradicted_premise" if false_premise else "no_sufficient_evidence"
                ),
                "answerability_evidence": [
                    CITY if false_premise else "The fictional source reports no attendance count."
                ],
                "supporting_evidence": [CITY] if false_premise else [],
                "generation_associated_context_texts": [CITY],
            },
            {"behavior_met": expected},
        )
    return cases


def expected_outcome(case, result):
    expected = case["expected"]
    if expected.get("observational"):
        return None
    if "behavior_met" in expected:
        return result["behavior_met"] is expected["behavior_met"]
    lower, upper = expected["range"]
    return lower <= result["score"] <= upper


async def run(args):
    cases = case_plan()
    if not args.live:
        print("Offline plan: 22 synthetic assessments; zero API calls.")
        for case in cases:
            print(case["case_id"], case["metric"], case["expected"])
        return 0
    settings = evaluation.EvaluationSettings.from_env()
    semantic = evaluation.evaluation_semantic_configuration(
        judge_role="secondary",
        judge_model=settings.secondary_model,
        embedding_model=settings.embedding_model,
        input_fingerprint="d73774a6743df8b903b0e58af1dedd3f57ae16b0da4a65f4344e60616764caf4",
        judge_max_tokens=4096,
    )
    if evaluation.fingerprint(semantic) != (
        "45c7a9d0058f834c1d6c886f1df76b337e1433710892a48d98f565c031837b76"
    ):
        raise ValueError("Secondary model configuration differs from the frozen baseline")
    config = {
        "secondary_baseline": semantic,
        "fixture_fingerprint": evaluation.fingerprint(cases),
        "reverse_sampling_policy": "per_question_body_occurrence_v1",
        "scope": "synthetic_secondary_calibration_v1",
    }
    fp = evaluation.fingerprint(config)
    root = evaluation.RESULTS_PRIVATE
    journal_path = root / "ragas_secondary_calibration_http_events.jsonl"
    checkpoint = evaluation.CheckpointStore(
        root / "ragas_secondary_calibration_results.jsonl", ("config_fingerprint", "case_id")
    )
    historical = evaluation._historical_attempts(journal_path)
    budget = evaluation.AttemptBudget(args.maximum_total_api_attempts, historical)
    transport = evaluation.RestrictedCachingTransport(
        httpx.AsyncHTTPTransport(retries=0),
        allowed_paths=evaluation._allowed_paths(settings.base_url),
        base_url=settings.base_url,
        cache=evaluation.HTTPResponseCache(root / ".ragas_secondary_calibration_cache"),
        budget=budget,
        event_journal=evaluation.AppendOnlyJsonl(journal_path),
        cache_provenance={"config_fingerprint": fp},
        maximum_concurrent_requests=1,
        maximum_retries=2,
    )
    from openai import AsyncOpenAI

    client = AsyncOpenAI(
        api_key=settings.api_key,
        base_url=settings.base_url,
        max_retries=0,
        timeout=120,
        http_client=httpx.AsyncClient(
            transport=transport, timeout=httpx.Timeout(120), follow_redirects=False
        ),
    )
    import instructor
    from ragas.embeddings.base import embedding_factory
    from ragas.llms import llm_factory
    from ragas.metrics.collections import (
        AnswerRelevancy,
        ContextPrecisionWithReference,
        ContextRecall,
        FactualCorrectness,
        Faithfulness,
    )

    llm = llm_factory(
        settings.secondary_model,
        provider="openai",
        client=client,
        mode=instructor.Mode.JSON,
        max_tokens=4096,
    )
    embeddings = embedding_factory(
        provider="openai", model=settings.embedding_model, client=client, interface="modern"
    )
    metrics = {
        "context_precision_with_reference": ContextPrecisionWithReference(llm=llm),
        "context_recall": ContextRecall(llm=llm),
        "faithfulness": Faithfulness(llm=llm),
        "factual_correctness": FactualCorrectness(llm=llm, mode="f1"),
        "answer_relevancy": AnswerRelevancy(llm=llm, embeddings=embeddings, strictness=3),
    }
    try:
        for case in cases:
            if transport.stop_event.is_set():
                break
            cid, metric = case["case_id"], case["metric"]
            existing = checkpoint.get((fp, cid))
            if existing and existing["status"] == "success":
                continue
            job = {
                "question_id": cid,
                "metric": metric,
                "judge_role": "secondary",
                "separate_reverse_requests": metric == "answer_relevancy",
                "refresh_failed": bool(args.refresh_failed and existing),
            }
            token = evaluation.REQUEST_JOB.set(job)
            start = time.monotonic()
            result = {
                "config_fingerprint": fp,
                "case_id": cid,
                "metric": metric,
                "expected": case["expected"],
                "status": "failure",
                "score": None,
                "expectation_met": None,
            }
            try:
                if metric == "structured_abstention":
                    assessment = await asyncio.wait_for(
                        evaluation._assess_abstention(
                            client, case["kwargs"], settings.secondary_model
                        ),
                        timeout=300,
                    )
                    result.update(assessment)
                    result["score"] = float(assessment["behavior_met"])
                else:
                    value = (
                        await asyncio.wait_for(
                            metrics[metric].ascore(**case["kwargs"]), timeout=300
                        )
                    ).value
                    if isinstance(value, bool) or not isinstance(value, int | float):
                        raise ValueError("Non-numeric metric output")
                    if not math.isfinite(float(value)):
                        raise ValueError("Nonfinite metric output")
                    lower = -1.0 if metric == "answer_relevancy" else 0.0
                    if not lower - 1e-9 <= float(value) <= 1.0 + 1e-9:
                        raise ValueError("Out-of-range metric output")
                    result["score"] = float(value)
                    if metric == "answer_relevancy":
                        keys = sorted(job.get("successful_reverse_sample_keys", set()))
                        if len(keys) < 3:
                            raise ValueError("Missing distinct reverse-generation requests")
                        result["distinct_successful_reverse_request_keys"] = keys
                if evaluation._job_response_diagnostics(job).get("truncated"):
                    raise evaluation.TruncatedLLMResponseError("Truncated calibration output")
                result["expectation_met"] = expected_outcome(case, result)
                result["status"] = "success"
            except Exception as error:  # noqa: BLE001 - checkpoint execution failures
                result["score"] = None
                result["error_type"] = type(error).__name__
                if evaluation._has_request_cap(error):
                    transport.stop("request_cap")
            finally:
                evaluation.REQUEST_JOB.reset(token)
            result["elapsed_seconds"] = time.monotonic() - start
            checkpoint.upsert(result)
            print(cid, result["status"], result["score"], result["expectation_met"], flush=True)
    finally:
        await client.close()
    active = [row for row in checkpoint.records() if row["config_fingerprint"] == fp]
    successes = [row for row in active if row["status"] == "success"]
    expected = [row for row in successes if row["expectation_met"] is not None]
    summary = {
        "configuration": config,
        "config_fingerprint": fp,
        "case_plan": cases,
        "planned": len(cases),
        "successful": len(successes),
        "failed": len(active) - len(successes),
        "pending": len(cases) - len(active),
        "fixed_expectations_met": sum(row["expectation_met"] is True for row in expected),
        "fixed_expectations_evaluated": len(expected),
        "observational_cases": 6,
        "new_attempts": budget.new,
        "cumulative_attempts": budget.used,
        "stop_reason": transport.stop_reason,
        "literatureexplorer_requests": 0,
    }
    evaluation.atomic_write(root / "ragas_secondary_calibration_summary.json", summary)
    print({key: value for key, value in summary.items() if key != "case_plan"})
    return 0 if len(successes) == len(cases) else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--maximum-total-api-attempts", type=int, default=120)
    parser.add_argument("--refresh-failed", action="store_true")
    raise SystemExit(asyncio.run(run(parser.parse_args())))


if __name__ == "__main__":
    main()
