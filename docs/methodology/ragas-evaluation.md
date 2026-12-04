# Ragas evaluation — Phases 3.2 through 3.4.4

Ragas inputs is an offline, fail-closed preparation step. It reuses the approved frozen-input verifier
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
expected response strategy and unsupported factual additions, using preserved source evidence.
Version 2 classifies the action as `abstention`, `correction`, `answer`, or `other` and asks the judge
only for `expected_behavior_met`, the action, additions, and a nonempty explanation. Python derives
`behavior_met` as expected behavior met plus an abstention/correction action plus no unsupported
additions; the compatibility field `refusal_or_correction_appropriate` is copied from that derived
verdict. The raw validated judgment is retained separately. Generation-associated contexts are
explicitly supplementary target-provided context, not verified source evidence, and missing support
is not treated as proof of corpus-wide falsity. The primary view includes all ten; a sensitivity
view excludes the approved structured-output exceptions Q-092 and Q-096. The exact version-2 rubric
fingerprint participates in evaluation configuration, HTTP-cache provenance, and checkpoint identity.

`direct_response_relevancy` is an optional, separate reference-free LLM judge. It uses only the
question and response, returns a strict integer rating from 0 through 4 plus an explanation, and is
normalized as `rating / 4` without clamping. Topic overlap without answering scores zero; factual
incorrectness alone is not a relevancy penalty. With `--include-direct-relevancy --judge primary`,
it covers exactly the records eligible for `AnswerRelevancy`: 90 answerable and the three
conditional unanswerable records in the frozen snapshot. It does not alter, replace, aggregate with,
or change the identity of any of the five standard Ragas metrics.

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
`--maximum-total-api-attempts` is cumulative over the Ragas evaluation HTTP journal and counts every actual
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
for the Ragas evaluation runner only; the earlier 16 compatibility requests are documented separately.

Ragas 0.4.4's installed `InstructorLLM` defaults `max_tokens` to 1024. Primary judge pilot refined explicitly passes
`max_tokens` through `llm_factory`; `--judge-max-tokens` defaults to 4096 and participates in the
semantic configuration fingerprint, checkpoint identity, HTTP-cache provenance, and exported
configuration. The transport records the requested output-token parameter/value, finish reason,
completion-token count, question ID, metric, and judge role without recording prompts. A response
with `finish_reason=length`, an incomplete/max-token equivalent, or another recognized token-limit
indicator is retained as diagnostic evidence but is not a reusable successful cache entry. A
4096-token truncation remains a failed checkpoint with a null score and explicit diagnostics; the
runner does not fall back to an unlimited output length.

The original primary pilot used the implicit 1024-token limit. To recover only failed/missing work
while preserving completed work, run the corrected pilot with:

```bash
uv run python -m literature_eval.ragas_evaluation --pilot --judge primary \
  --include-direct-relevancy --resume --adopt-legacy-successes
```

Legacy adoption accepts successful 1024-token pilot checkpoints only when input fingerprint,
judge, Ragas version, five metric definitions, and rubric fingerprints match and the sole semantic
configuration difference is the standard-judge output limit. Original rows remain unchanged.
Adopted active rows are labeled `adopted_legacy_success` and retain the original execution
fingerprint and 1024-token budget; newly run scores are labeled `executed` with the active budget.
Summaries select only the active configuration, so historical and adopted rows are not
double-counted. The unchanged five direct-relevancy successes resume under their separate unchanged
fingerprint, and the unchanged 800-token structured-abstention success is adopted without a new
request. `--adopt-legacy-successes` is valid only with `--resume`.

Embedding inputs are never truncated. A model-specific tiktoken encoding is used when available;
otherwise UTF-8 byte length is recorded as a conservative upper-bound guard. Inputs over 512 are
rejected and journaled before an HTTP attempt.

Live runs incrementally maintain these ignored private artifacts:

- `ragas_scores.jsonl` — one status-preserving checkpoint per question/metric/judge/config;
- `ragas_abstention_results.jsonl` — structured unanswerable assessments;
- `ragas_evaluation_summary.json` — applicability/status counts and separate LLM/embedding use;
- `ragas_evaluation_config.json` — exact models, input/config fingerprints and limits;
- `ragas_http_events.jsonl` — Lehmus-only HTTP-boundary attempts, retries and cache hits;
- `ragas_evaluation_issues.jsonl` — safe error types without missing-to-zero conversion;
- `ragas_direct_relevancy_results.jsonl` — optional supplementary ratings, explanations and raw
  validated judgments in a checkpoint separate from standard Ragas scores.

Standard Ragas status is one of success, failure, undefined, or not applicable, and every
non-success score is null. The supplementary checkpoint also uses an explicit `missing` status for
planned work that has not completed. The Ragas inputs and later Primary judge pilot private review presets are
available through `scripts/export_review_artifacts.py`; Primary judge pilot refined has its own corrected-pilot
preset, while `review/primary-judge-pilot` remains the original pilot snapshot. No new live calibration,
pilot, or full evaluation was run as part of this correction.

## Original primary pilot and Primary judge pilot refined diagnosis

The six-question primary pilot produced 17 successful standard Ragas scores out of 25 applicable
scores, eight failures, and five not-applicable records. All eight failures were
`IncompleteOutputException`. Cached response metadata confirmed `completion_tokens=1024` and
`finish_reason=length` for Q-001 factual correctness and faithfulness; Q-021 faithfulness; Q-046
factual correctness and faithfulness; and Q-066 context recall, factual correctness, and
faithfulness. These responses were truncated at the installed Ragas default. The pilot also
completed five supplementary direct-response-relevancy assessments and one structured abstention
assessment. All 73 actual Lehmus requests returned HTTP 200, demonstrating why transport success
must be reported separately from successful structured metric parsing.

Ragas `AnswerRelevancy(strictness=3)` generates multiple samples. Persistent cache reuse of an
identical judge request can reduce effective sampling diversity, so cache-hit accounting must be
retained when interpreting it. The custom direct-response-relevancy assessment remains separately
reported supplementary evidence; it is not standard Ragas and does not replace AnswerRelevancy or
any other standard metric.

## Phase 3.4.1 calibration correction

The completed original calibration ran 16/16 tasks with 29 successful Lehmus HTTP requests after
Ragas evaluation execution passed all 150 offline tests. It exposed two methodology limitations. Ragas
`AnswerRelevancy(strictness=3)` scored a correct workshop response `0.886178` and an unrelated
response `0.834373`, which is weak discrimination for direct answer coverage. The original
abstention judge classified expected behavior and unsupported additions usefully but independently
emitted contradictory action/appropriateness fields. These observations motivate the supplementary
metric and deterministic abstention derivation; the five standard Ragas definitions remain frozen.

`scripts/calibrate_ragas_methodology.py` contains twelve fixed synthetic fixtures: six relevancy
cases run through both original AnswerRelevancy and Direct Response Relevancy, and six abstention
cases. Previously used examples are labeled `reused_calibration_case`, not held-out validation.
No LiteratureExplorer answer is selected or inspected. Default execution is offline and prints the
complete plan:

```bash
uv run python scripts/calibrate_ragas_methodology.py
```

Only an explicit `--live` enables Lehmus calls. Live calibration uses the primary judge,
temperature zero for the direct judges, concurrency one, a cumulative default cap of 80, and
supports `--resume` and `--maximum-total-api-attempts`. Version-2 cache, checkpoint, summary and
journal paths are separate, preserving version-1 artifacts:

- `results/private/.ragas_methodology_calibration_cache_v2/`
- `results/private/ragas_methodology_calibration_results_v2.jsonl`
- `results/private/ragas_methodology_calibration_summary.json`
- `results/private/ragas_methodology_calibration_http_events.jsonl`

Acceptance criteria are fixed before observation: direct relevancy must give both complete correct
and complete incorrect answers rating 4, both non-answering responses rating 0, partial credit 1–3,
and the partial response below its complete counterpart. All six derived abstention verdicts must
match their expected outcomes with no contradictory derived fields. Do not tune thresholds after
the run. Phase `3.4.1.1` review export includes new artifacts when present. No live calibration or
evaluation is performed by this methodology implementation.

## Corrective review before the pilot

The targeted Ragas evaluation execution reliability patch adds offline regressions for origin restrictions, retry
extensions and server delays, decoded gzip responses and cache hits, fatal authentication and
Retry-After handling, failed-job cache refresh/provenance, and cancellation journaling. The frozen
input integration test is skipped when the required private files are absent; run it locally with
the actual frozen artifacts. No live calls are needed for these checks. Check local Ruff and the
full unittest suite before authorizing a live pilot. The embedding UTF-8 guard remains a conservative
fallback, not a verified tokenizer for the private embedding model.

## Primary judge approved — Scoped Q-020 embedding recovery

The full primary run completed 455/456 applicable standard scores, all 93 supplementary ratings,
and all ten abstention assessments. Q-020's original question is 540 characters / 547 UTF-8
bytes, so the conservative byte guard rejected it three times. The user measured 91 cl100k_base
and 92 o200k_base tokens; the actual Lehmus embedding tokenizer could not be identified without
portal access. These estimates are not exact counts for that model.

An explicit `--recover-q020-embedding` option is restricted to a primary-judge, Q-020-only,
`--resume` run against the approved frozen input fingerprint. Only a singleton embedding input
identical to the frozen original question may use the exception; both approximate tokenizer
counts must be at most 128 and UTF-8 length must be at most 600. Other inputs retain the original
guard. The original question is sent unchanged, and the result is usable only if the provider
reports a positive input-token count of at most 512 without an explicit truncation indication.
Provider usage does not independently prove that the service never truncates. The recovery
policy, estimates, input fingerprint and reported count are recorded in the journal and score.
No metric formula, judge, reference, or other score changes; the execution configuration records
the opt-in separately from semantic identity so completed work can be resumed. Failed validation
is not cached as success. The initial failed snapshot remains intact. Do not retry repeatedly
if the provider rejects the original input or fails to report acceptable usage.

```bash
RAGAS_DO_NOT_TRACK=true uv run --locked python -m literature_eval.ragas_evaluation \
  --full-evaluation --judge primary --question-id Q-020 --resume \
  --include-direct-relevancy --recover-q020-embedding --judge-max-tokens 4096 \
  --max-concurrent-requests 1 --maximum-retries 0 \
  --maximum-total-api-attempts 2000 --timeout-seconds 120 --metric-timeout-seconds 300
```

Omit `--refresh-failed` here to reuse the existing successful reverse-question LLM response.
Afterward regenerate the full primary summary with `--resume` and without the recovery flag,
then export the recovered primary snapshot separately (Primary judge approved).

## Dual judge approved — Secondary Q-020 recovery

The primary recovery succeeded with provider-reported 123 input tokens for the unchanged question.
The full secondary run completed 455/456 applicable standard scores and all ten abstention
assessments. Its only failure is the same Q-020 byte guard. The explicit recovery option now
accepts either primary or secondary judge, still restricted to Q-020, targeted resume, the
approved input fingerprint, and all original estimate and provider-usage checks. The metric and
semantic configuration are unchanged. Reuse the secondary reverse-question cache; do not enable
`--refresh-failed`. Do not enable primary-only direct relevancy for the secondary judge.

```bash
RAGAS_DO_NOT_TRACK=true uv run --locked python -m literature_eval.ragas_evaluation \
  --full-evaluation --judge secondary --question-id Q-020 --resume \
  --recover-q020-embedding --judge-max-tokens 4096 \
  --max-concurrent-requests 1 --maximum-retries 0 \
  --maximum-total-api-attempts 4000 --timeout-seconds 120 --metric-timeout-seconds 300
```

Regenerate the full secondary summary on resume without the recovery flag and export Dual judge approved
separately. Preserve Secondary judge initial and all primary results.

## Final corrective review — reverse-generation sampling

The original strictness=3 run used one distinct reverse-generation request key per applicable
question and judge. Preserve the baseline review/primary-judge-approved and review/dual-judge-approved artifacts.
The new scripts/recheck_answer_relevancy.py reruns only the 93 applicable Answer Relevancy
assessments per judge, under the same frozen inputs, Ragas version, judge model, output budget,
embedding model, and API sampling parameters. It distinguishes repeated identical LLM bodies by
question ID, judge role, and occurrence slot in the cache identity (not the request payload).
The first execution obtains separate HTTP requests; resumptions reuse the exact slots. It checks
at least three distinct successful reverse-request keys and records actual request temperature
when supplied. Separate HTTP requests do not guarantee distinct output text or statistically
independent stochastic samples. Q-020 retains the existing scoped token-usage validation.
The sensitivity checkpoint files are separate from baseline scores. The cumulative Ragas evaluation
runner journal is shared and the cap includes the 2,772 prior attempts. Do not run the judges
concurrently in separate processes, because the journal/budget is not cross-process locked.

The secondary abstention summary now uses the role-neutral all_unanswerable key. Older frozen
summaries retain the historical primary_all_unanswerable label; the counts remain correct.

## Complementary secondary calibration

Run `uv run --locked python scripts/calibrate_secondary_judge.py` to view the offline fixed plan,
then explicitly use `--live --maximum-total-api-attempts 120` to run it. The script reuses the
frozen secondary model configuration and corrected reverse sampling with separate, resumable
calibration artifacts. The 22 synthetic assessments cover precision (3), recall (3), faithfulness
(2), factual correctness (2), relevancy (6 observational), and structured abstention (6). The
16 fixed expectations are declared before execution. A successful assessment that violates its
expectation is a diagnostic finding, not grounds to rerun until it passes. Record actual results,
including any mismatches; these are synthetic calibration checks, not independent validation.
The 120-attempt calibration cap is separate from the baseline/sensitivity runner's 4,000 cap;
include actual calibration attempts in the Ragas evaluation total. No LiteratureExplorer requests.

## Frozen Ragas evaluation results

The final calibration and corrected sensitivity are complete. See `docs/judge-results-freeze.json`
and `docs/phase3-review.md` for the pinned artifacts, reporting policy, measured results, and
limitations. Verify the freeze offline with `scripts/analyze_judge_results.py --verify-freeze`.
Do not overwrite historical score snapshots. Further system tests belong to Black-box system evaluation.

Build the analysis-ready canonical view offline with:

```bash
uv run --locked python scripts/build_canonical_results.py \
  --output results/private/pre_phase4_canonical
```

The canonical JSONL/CSV keeps judges and metric families separate, selects only approved active
configurations, uses corrected Answer Relevancy for reporting, retains original Answer Relevancy
for sensitivity, and represents N/A as null. It excludes 30 historical pilot rows and preserves
source artifact, configuration, record, recovery/adoption, question, difficulty, source-document
and answerability provenance. It does not perform the deferred Comprehensive analysis subgroup analysis.
