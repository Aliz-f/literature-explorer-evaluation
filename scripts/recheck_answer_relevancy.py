"""Correct the reverse-sampling cache policy without replacing frozen Phase 3 scores."""

from __future__ import annotations

import argparse
import asyncio
import math
import time

import httpx

from literature_eval import ragas_evaluation as evaluation

POLICY = "per_question_body_occurrence_v1"
INPUT_HASH = "d73774a6743df8b903b0e58af1dedd3f57ae16b0da4a65f4344e60616764caf4"


def applicable_records(prepared):
    return [
        (record, decision)
        for record in prepared
        for decision in evaluation.metric_plan(record)
        if decision["metric"] == "answer_relevancy" and decision["applicable"]
    ]


async def run(args):
    prepared, preparation = evaluation.prepare_evaluation_inputs(write=False)
    if preparation["input_fingerprint"] != INPUT_HASH:
        raise ValueError("Frozen evaluation input mismatch")
    planned = applicable_records(prepared)
    if len(planned) != 93:
        raise ValueError("Unexpected answer relevancy coverage")
    selected = set(args.question_id or [row["question_id"] for row, _ in planned])
    jobs = [(row, decision) for row, decision in planned if row["question_id"] in selected]
    if len(jobs) != len(selected):
        raise ValueError("Unknown or inapplicable question ID")
    print(f"Judge: {args.judge}; questions: {len(jobs)}; input: {INPUT_HASH}")
    print("Reverse generation uses separate cache slots; original scores remain untouched.")
    if args.dry_run:
        print("Offline dry-run: zero API calls")
        return 0

    settings = evaluation.EvaluationSettings.from_env()
    model = settings.primary_model if args.judge == "primary" else settings.secondary_model
    semantic = evaluation.evaluation_semantic_configuration(
        judge_role=args.judge,
        judge_model=model,
        embedding_model=settings.embedding_model,
        input_fingerprint=INPUT_HASH,
        judge_max_tokens=4096,
    )
    baseline_fingerprint = evaluation.fingerprint(semantic)
    expected_baseline = {
        "primary": "e2f264f9811561d5f0b220fc71a10c92fe00bb7fade7bb4959b5b3dd43aafbfb",
        "secondary": "45c7a9d0058f834c1d6c886f1df76b337e1433710892a48d98f565c031837b76",
    }
    if baseline_fingerprint != expected_baseline[args.judge]:
        raise ValueError("Judge configuration differs from the frozen baseline")
    config = {
        "baseline_config_fingerprint": baseline_fingerprint,
        "metric": "answer_relevancy",
        "strictness": 3,
        "reverse_sampling_policy": POLICY,
        "judge_role": args.judge,
        "judge_model": model,
        "embedding_model": settings.embedding_model,
        "input_fingerprint": INPUT_HASH,
        "judge_max_tokens": 4096,
    }
    fp = evaluation.fingerprint(config)
    root = evaluation.RESULTS_PRIVATE
    output = root / f"ragas_relevancy_sensitivity_{args.judge}.jsonl"
    summary_path = root / f"ragas_relevancy_sensitivity_{args.judge}_summary.json"
    checkpoints = evaluation.CheckpointStore(output, ("config_fingerprint", "question_id"))
    historical = evaluation._historical_attempts(evaluation.HTTP_EVENTS)
    budget = evaluation.AttemptBudget(args.maximum_total_api_attempts, historical)
    transport = evaluation.RestrictedCachingTransport(
        httpx.AsyncHTTPTransport(retries=0),
        allowed_paths=evaluation._allowed_paths(settings.base_url),
        base_url=settings.base_url,
        cache=evaluation.HTTPResponseCache(root / ".ragas_http_cache"),
        budget=budget,
        event_journal=evaluation.AppendOnlyJsonl(evaluation.HTTP_EVENTS),
        cache_provenance={
            "input_fingerprint": INPUT_HASH,
            "config_fingerprint": fp,
        },
        maximum_concurrent_requests=args.workers,
        maximum_retries=2,
    )
    from openai import AsyncOpenAI

    client = AsyncOpenAI(
        api_key=settings.api_key,
        base_url=settings.base_url,
        max_retries=0,
        timeout=120,
        http_client=httpx.AsyncClient(
            transport=transport,
            timeout=httpx.Timeout(120),
            follow_redirects=False,
        ),
    )
    import instructor
    from ragas.embeddings.base import embedding_factory
    from ragas.llms import llm_factory
    from ragas.metrics.collections import AnswerRelevancy

    llm = llm_factory(
        model, provider="openai", client=client, mode=instructor.Mode.JSON, max_tokens=4096
    )
    embeddings = embedding_factory(
        provider="openai", model=settings.embedding_model, client=client, interface="modern"
    )
    metric = AnswerRelevancy(llm=llm, embeddings=embeddings, strictness=3)
    queue = asyncio.Queue()
    for item in jobs:
        queue.put_nowait(item)

    async def worker():
        while not transport.stop_event.is_set():
            try:
                record, decision = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            qid = record["question_id"]
            key = (fp, qid)
            existing = checkpoints.get(key)
            if existing and existing["status"] == "success":
                continue
            job = {
                "question_id": qid,
                "metric": "answer_relevancy",
                "judge_role": args.judge,
                "separate_reverse_requests": True,
                "refresh_failed": bool(args.refresh_failed and existing),
            }
            if qid == "Q-020":
                job.update(
                    q020_recovery_question=record["question"],
                    q020_recovery_embedding_model=settings.embedding_model,
                )
            token = evaluation.REQUEST_JOB.set(job)
            start = time.monotonic()
            score = None
            error_type = None
            status = "failure"
            try:
                result = await asyncio.wait_for(
                    metric.ascore(**evaluation._metric_kwargs("answer_relevancy", record)),
                    timeout=300,
                )
                value = result.value
                diagnostics = evaluation._job_response_diagnostics(job)
                if diagnostics.get("truncated"):
                    raise evaluation.TruncatedLLMResponseError("Truncated reverse generation")
                if len(job.get("successful_reverse_sample_keys", set())) < 3:
                    raise ValueError("Fewer than three distinct successful reverse requests")
                if isinstance(value, bool) or not isinstance(value, int | float):
                    status = "undefined"
                elif not math.isfinite(float(value)):
                    status = "undefined"
                else:
                    status, score = "success", float(value)
            except Exception as error:  # noqa: BLE001 - record failure without secrets
                error_type = type(error).__name__
                if evaluation._has_request_cap(error):
                    transport.stop("request_cap")
            finally:
                evaluation.REQUEST_JOB.reset(token)
            row = evaluation._score_record(
                record=record,
                decision=decision,
                judge_role=args.judge,
                judge_model=model,
                input_fingerprint=INPUT_HASH,
                config_fingerprint=fp,
                status=status,
                score=score,
                elapsed=time.monotonic() - start,
                error_type=error_type,
                judge_max_tokens=4096,
                response_metadata=evaluation._job_response_diagnostics(job),
            )
            row["reverse_sampling_policy"] = POLICY
            row["distinct_successful_reverse_request_keys"] = sorted(
                job.get("successful_reverse_sample_keys", set())
            )
            checkpoints.upsert(row)
            print(f"{args.judge} {qid}: {status}", flush=True)

    try:
        await asyncio.gather(*(worker() for _ in range(args.workers)))
    finally:
        await client.close()
    active = [
        row
        for row in checkpoints.records()
        if row["config_fingerprint"] == fp and row["question_id"] in selected
    ]
    summary = {
        "configuration": config,
        "config_fingerprint": fp,
        "selected_questions": sorted(selected),
        "applicable": len(jobs),
        "successful": sum(row["status"] == "success" for row in active),
        "failed": sum(row["status"] == "failure" for row in active),
        "undefined": sum(row["status"] == "undefined" for row in active),
        "pending": len(jobs) - len(active),
        "new_attempts": budget.new,
        "historical_attempts": historical,
        "cumulative_attempts": budget.used,
        "maximum_total_api_attempts": args.maximum_total_api_attempts,
        "stop_reason": transport.stop_reason,
        "baseline_scores_replaced": False,
    }
    evaluation.atomic_write(summary_path, summary)
    print(summary)
    return 0 if summary["successful"] == len(jobs) else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--judge", choices=("primary", "secondary"), required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--question-id", action="append")
    parser.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=2)
    parser.add_argument("--maximum-total-api-attempts", type=int, default=4000)
    parser.add_argument("--refresh-failed", action="store_true")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
