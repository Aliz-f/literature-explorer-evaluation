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
cache entries. A successful HTTP status does not establish valid structured judge output. If a
metric fails because of cached invalid output, inspect the issue and then use `--resume
--refresh-failed` (optionally with `--question-id`) to bypass the HTTP cache for existing failed or
undefined checkpoints only. Successful checkpoints remain untouched. This mode may repeat all
subrequests for a failed metric; the cumulative request cap still applies. `--max-concurrent-requests` is limited to 1–4, while
`--maximum-total-api-attempts` is cumulative over the Phase 3 HTTP journal and counts every actual
attempt, including retries.

The primary judge is exactly `LEHMUS_JUDGE_MODEL`; the secondary is exactly
`LEHMUS_SECONDARY_MODEL`; embeddings use `LEHMUS_EMBEDDING_MODEL`. Ragas receives an `AsyncOpenAI`
client via `llm_factory(... provider="openai", mode=instructor.Mode.JSON)` and
`embedding_factory(... provider="openai", interface="modern")`. OpenAI transport retries are
disabled. The application transport allows only the configured HTTPS origin (scheme, host and port) and
chat-completions/embeddings paths, rejects query strings and URL credentials, and preserves HTTPX
request extensions, including per-request timeouts, across retries. The default HTTP timeout is
90 seconds and the overall metric/abstention timeout is 300 seconds (`--metric-timeout-seconds`).
The transport defaults to two concurrent requests. It honors reasonable `Retry-After` delays and
stops the run on authentication failure, an excessive server retry delay or request-cap exhaustion.
The decoded HTTP response is rebuilt without obsolete compression/length headers, including on
cache hits. HTTP journal entries include UTC timestamps, question ID, metric, judge role, and
provider-reported token counts when present; cache hits do not add consumed tokens. The journal
contains no prompts or credentials. Accounting in the summary is cumulative across both judges
for the Phase 3 runner only; the earlier 16 compatibility requests are documented separately.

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

## Corrective review before the pilot

The targeted Phase 3.3 reliability patch adds offline regressions for origin restrictions, retry
extensions and server delays, decoded gzip responses and cache hits, fatal authentication and
Retry-After handling, failed-job cache refresh/provenance, and cancellation journaling. The frozen
input integration test is skipped when the required private files are absent; run it locally with
the actual frozen artifacts. No live calls are needed for these checks. Check local Ruff and the
full unittest suite before authorizing a live pilot. The embedding UTF-8 guard remains a conservative
fallback, not a verified tokenizer for the private embedding model.
