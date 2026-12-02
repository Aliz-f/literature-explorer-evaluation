# Phase 1.7 — Dataset validation

Phase 1.7 validates the Phase 1.6 candidates without querying LiteratureExplorer. The original `question_generation_candidates.jsonl` is immutable input. `dataset_validation_candidates.jsonl` starts as a separate copy and may only be changed by a separately reviewed revision process.

Run deterministic checks only:

```bash
uv run python -m literature_eval.dataset_validation --offline
```

Run the six-question representative semantic pilot, then resume all work:

```bash
uv run python -m literature_eval.dataset_validation --pilot
uv run python -m literature_eval.dataset_validation --resume --maximum-total-api-attempts 200 --max-concurrent-requests 2
```

Use `--question-id Q-088 --resume` for a targeted validation. Completed results are keyed by a fingerprint of the candidate, so a changed candidate receives a fresh request while prior result history is retained. The model response is validated for complete essential-claim coverage. Successful calls use a dedicated persistent cache and an append-only Phase 1.7 HTTP event journal; retries count against the separate maximum attempt budget.

Offline output includes structural findings, exact/near duplicate reporting, quota and coverage checks, reproducibility fingerprints, and a numerical original-PDF review checklist. It does not assert original PDF visual verification. Numerical questions stay `pending_review` until an explicit review decision is added by the review workflow.
