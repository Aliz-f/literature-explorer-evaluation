# Ragas evaluation — Phases 3.2 and 3.3

Phase 3.2 is an offline, fail-closed preparation step. It reuses the approved frozen-input verifier
for the 100-record dataset and request hashes, verifies the local normalized and raw response files
against `docs/rag-response-freeze.json`, and only accepts a fingerprint difference when the existing
review-export sanitization reproduces the approved bytes. It then reparses every raw response and
requires exact request, status, decoded body, normalized value, question ID and question text
correspondence. No LiteratureExplorer client is created.

Run preparation with:

```bash
uv run python -m literature_eval.ragas_evaluation --prepare-only
```

The physical JSONL reader treats only LF as a record delimiter. This is required because the frozen
normalized file contains six literal U+2028 characters inside JSON strings; `str.splitlines()` would
incorrectly produce 106 fragments from 100 records.

Preparation writes ignored private files:

- `results/private/ragas_evaluation_inputs.jsonl`
- `results/private/ragas_preparation_summary.json`

Each prepared record retains the question classification, difficulty, answerability, reference and
claims, expected behavior, metric applicability, acceptance status, supporting/answerability
evidence, source metadata, target response, sources and citations. Independent `/v1/context`
contexts and generation-associated contexts are stored in separate arrays with exact order and
duplicate occurrences. Unanswerable references remain null. The summary records the deterministic
input-file SHA-256 used by every evaluation cache and checkpoint.

## Metric policy

Ragas is pinned at 0.4.4. The implementation uses the collection classes and asynchronous
`ascore()` methods, reading only `MetricResult.value`:

| Metric | Records | Context/reference routing |
| --- | --- | --- |
| `ContextPrecisionWithReference` | 90 answerable | independent retrieval contexts + reference |
| `ContextRecall` | 90 answerable | independent retrieval contexts + reference |
| `Faithfulness` | 90 answerable; conditional unanswerable explanations/corrections | generation-associated contexts |
| `AnswerRelevancy(strictness=3)` | 90 answerable; conditional unanswerable explanations/corrections | exact question and response |
| `FactualCorrectness(mode="f1")` | 90 answerable | response + reference |

The three reference-dependent metrics are explicitly not applicable for all ten unanswerable
records. Faithfulness and relevancy for a substantive abstention explanation or premise correction
are reported in the separate `unanswerable_conditional` group. A short bare refusal receives no
fabricated reference or forced conditional score.

All ten unanswerable responses receive a separate structured judge assessment of the frozen
expected behavior, refusal/correction appropriateness, and unsupported factual additions, using the
preserved answerability evidence. The primary view includes all ten; a sensitivity view excludes
the approved structured-output exceptions Q-092 and Q-096.

## Explicit execution and reliability

Preparation and dry-run are offline:

```bash
uv run python -m literature_eval.ragas_evaluation --prepare-only
uv run python -m literature_eval.ragas_evaluation --pilot --judge primary --dry-run
```

Live work requires `--pilot` or `--full-evaluation` plus `--judge primary|secondary`. The fixed pilot
IDs are Q-001, Q-021, Q-046, Q-066, Q-081 and Q-091. `--question-id` is repeatable and may narrow the
chosen scope. `--resume` preserves successful metric/abstention checkpoints and successful HTTP
cache entries. `--max-concurrent-requests` is limited to 1–4, while
`--maximum-total-api-attempts` is cumulative over the Phase 3 HTTP journal and counts every actual
attempt, including retries.

The primary judge is exactly `LEHMUS_JUDGE_MODEL`; the secondary is exactly
`LEHMUS_SECONDARY_MODEL`; embeddings use `LEHMUS_EMBEDDING_MODEL`. Ragas receives an `AsyncOpenAI`
client via `llm_factory(... provider="openai", mode=instructor.Mode.JSON)` and
`embedding_factory(... provider="openai", interface="modern")`. OpenAI transport retries are
disabled. The application transport allows only the configured chat-completions and embeddings
paths, applies bounded timeouts and delayed retries, honors a reasonable `Retry-After`, stops safely
instead of sleeping for an excessive server delay, and records no prompts or secrets in its journal.

Embedding inputs are never truncated. A model-specific tiktoken encoding is used when available;
otherwise UTF-8 byte length is recorded as a conservative upper-bound guard. Inputs over 512 are
rejected and journaled before an HTTP attempt.

Live runs incrementally maintain these ignored private artifacts:

- `ragas_scores.jsonl` — one status-preserving checkpoint per question/metric/judge/config;
- `ragas_abstention_results.jsonl` — structured unanswerable assessments;
- `ragas_evaluation_summary.json` — applicability/status counts and separate LLM/embedding use;
- `ragas_evaluation_config.json` — exact models, input/config fingerprints and limits;
- `ragas_http_events.jsonl` — Lehmus-only HTTP-boundary attempts, retries and cache hits;
- `ragas_evaluation_issues.jsonl` — safe error types without missing-to-zero conversion.

Status is one of success, failure, undefined, or not applicable, and every non-success score is
null. The Phase 3.2 and later Phase 3.4 private review presets are available through
`scripts/export_review_artifacts.py`. No live evaluation, calibration, pilot, or full evaluation was
run as part of this implementation.
