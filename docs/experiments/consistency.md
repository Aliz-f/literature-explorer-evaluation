# Response repeatability — Response consistency protocol

**Historical live protocol:** all 40 calls completed. Do not execute again.
See [offline correction](consistency-correction.md) for current steps.
Ten frozen questions, selected without inspecting baseline outcomes: take the
lower median question ID of each fixed type/difficulty stratum. Strata chosen
to cover all six types and three difficulty levels: conceptual easy/medium,
paper-specific easy/hard, comparative medium/hard, multi-hop medium, numerical
easy/medium, unanswerable hard. This is a small purposive stratified diagnostic,
not a representative sample or random draw. Exact wording is frozen in
[repeatability-initial-cases.json](../repeatability-initial-cases.json).

| Question | Type | Difficulty |
| --- | --- | --- |
| Q-005 | conceptual | easy |
| Q-014 | conceptual | medium |
| Q-025 | paper_specific | easy |
| Q-043 | paper_specific | hard |
| Q-050 | comparative | medium |
| Q-060 | comparative | hard |
| Q-069 | multi_hop | medium |
| Q-083 | numerical_technical | easy |
| Q-087 | numerical_technical | medium |
| Q-099 | unanswerable | hard |

Two fresh trials, each traverses the same ten questions in ascending ID order,
generation then independent retrieval per question. Distinct trial identities,
same exact frozen question text, no cache reads, references or extra messages.
Compare the original frozen response with both trials and the two fresh trials
with each other. 40 planned calls, 10 retry allowance, ledger start 249,
cumulative stop 299, expected 289 without retries. Sequential one at a time,
timeout 60 seconds, at most one bounded retry, stop on unresolved transient,
authentication, connectivity or budget failure. No automatic resume. No judges.
Do not start other experiments concurrently. Pin previous archives and verify
all 49 post-baseline reservation IDs. No modifications to frozen inputs.

Metrics: exact whitespace-normalized answer equality (case-sensitive), answer
case-folded word-token set Jaccard, ordered context normalized text and source
identifier equality (ignores scores/pages), context text-set Jaccard, source
identifier-set Jaccard, expected document matches and first rank, latency.
Source matching uses the same Baseline system analysis aliases. Empty sets compared with empty
sets have Jaccard 1; absent/failed responses are not comparable. Pair denominators
are explicit. Expected document-hit measures are not applicable for unanswerable
questions. Latencies are observed, not pure server compute time. Agreement does
not imply correctness. Inspect changed factual claims, abstention and numerical
details against existing references offline; token overlap is not semantic
equivalence or a new Ragas score. Only two new trials, possibly affected by time
or service changes; no guarantee of independence or population reliability.

## Local verification and execution

```bash
uv run --locked ruff check --select I --fix src/literature_eval/system_consistency.py tests/test_system_consistency.py
uv run --locked ruff format src/literature_eval/system_consistency.py tests/test_system_consistency.py
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
uv run --locked python scripts/analyze_judge_results.py --verify-freeze \
  --output results/private/phase4/phase3_freeze_verification.json
uv run --locked python -m literature_eval.system_consistency --dry-run
```

Check exact questions, trials, both routes, starting ledger 249, cap 299, 40 calls,
prior_archives_verified true, eligible_for_live_run true, new_requests zero.
Only execute after approval and all checks pass:

```bash
uv run --locked python -m literature_eval.system_consistency --execute
```

Do not repeat if interrupted. Outputs under data/private/experiments/phase4.4/consistency-v1:
consistency_config.json, consistency_http_events.jsonl, consistency_raw_responses.jsonl,
consistency_results.jsonl, consistency_comparisons.json, consistency_summary.json.
Export sanitized direct staged copies to review/phase4.4 only after inspection.
Acceptance: bounded reconciled attempts, exact payload and trial provenance,
explicit comparable denominators and missing/partial cases, preserved evidence,
independent offline review. No required performance score.
