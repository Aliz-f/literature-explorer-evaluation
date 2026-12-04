# Benchmark validation — Dataset validation

Benchmark validation validates the Question generation candidates without querying LiteratureExplorer. The original `question_generation_candidates.jsonl` is immutable input. `dataset_validation_candidates.jsonl` is created as a separate copy only if it does not already exist; later executions use and preserve that reviewed copy.

Run deterministic checks only:

```bash
uv run python -m literature_eval.dataset_validation --offline
```

Run the six-question representative semantic pilot, then resume all work:

```bash
uv run python -m literature_eval.dataset_validation --pilot
uv run python -m literature_eval.dataset_validation --resume --maximum-total-api-attempts 200 --max-concurrent-requests 2
```

Use `--question-id Q-088 --resume` for a targeted validation. Completed results are keyed by a fingerprint of the candidate, so a changed candidate receives a fresh request while prior result history is retained. The model response is validated for complete essential-claim coverage. Successful calls use a dedicated persistent cache and an append-only Benchmark validation HTTP event journal; retries count against the separate maximum attempt budget.

To retry only unchanged responses previously recorded as invalid, use a new identity and explicit IDs. This preserves the historical result/cache/journal entries and skips successful completions:

```bash
uv run python -m literature_eval.dataset_validation --resume --retry-invalid \
  --retry-identity pilot-structured-output-v1 \
  --question-id Q-001 --question-id Q-021 --question-id Q-091
```

The budget is cumulative: the command subtracts previous `http_attempt_started` events from `--maximum-total-api-attempts`, including retries. Results are checkpointed atomically per completed question. Invalid semantic responses are recorded as `invalid_response` and are not replayed on resume for unchanged inputs.

Offline output includes structural findings, exact/near duplicate reporting, quota and coverage checks, reproducibility fingerprints, and a numerical original-PDF review checklist. It does not assert original PDF visual verification. Numerical questions stay `pending_review` until an explicit review decision is added by the review workflow.

To record PDF review decisions, prepare JSONL records with matching `candidate_fingerprint` and `evidence_fingerprint` from the checklist, a `review_status` of `original_pdf_reviewed` or `original_pdf_review_rejected`, and optional reviewer notes. Then run:

```bash
uv run python -m literature_eval.dataset_validation --offline \
  --pdf-review-decisions data/private/my_pdf_review_decisions.jsonl
```

Only decisions tied to unchanged candidate and evidence content are retained. A reviewed candidate revision can be made explicitly in `dataset_validation_candidates.jsonl`; resume detects its changed provenance and performs fresh semantic validation without modifying the Question generation source artifact.
