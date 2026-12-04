# Retrievability filename title — Document retrievability protocol

**Historical completed protocol.** All 40 requests ran without retries and the
archive was independently verified at 1d2781f. See [verified results](retrievability-review.md).
Commands below are retained for provenance; do not rerun this experiment.

## Fixed design

Use all 40 distinct selected source documents from the frozen Frozen benchmark dataset.
Sort by exact canonical PDF filename, remove only the leading three-digit catalog
prefix and .pdf suffix, and ask the uniform query:
`What is the main contribution of the paper "<filename-derived label>"?`
The exact 40 literal queries and source identities are fixed in
[retrievability-filename-title-cases.json](../retrievability-filename-title-cases.json); review them
before execution. Labels are filename-derived, not independently verified
bibliographic titles; short, truncated or unusual labels are preserved and may
be ambiguous. This is a title-assisted diagnostic, not natural-question
semantic recall. Do not send reference answers, hashes, expected passages,
or extra system instructions. Only POST /v1/context with the query field.
No generation or Lehmus requests.

Measure exact unique document-ID or NFC/case-folded PDF basename matches using
the same matcher as Baseline system analysis. Record target hit/miss and first rank, reciprocal
rank (zero for valid misses), returned selected-source coverage, unmatched/missing/
ambiguous source labels, chunk counts, exact duplicate excess and latency.
Invalid or missing responses are not semantic misses; separately report valid
response denominator, coverage out of 40 planned, and unexecuted cases. Compare
against baseline retrieval coverage of 37/40; separately list previously unseen
documents found by their own query versus any query. A document hit does not
prove relevant passage retrieval, and a miss does not prove absence from the index.
No performance threshold is required to accept the evidence.

## Execution

Starting ledger 209, fixed cumulative stop 259, 40 planned requests and at most
10 extra attempts. Global cap 900 and Black-box system evaluation working ceiling 400 unchanged.
One sequential trial, at most one bounded retry per case, no cache reads or
automatic resume. Other live experiments must not run concurrently.
Stop on authentication, connectivity, budget or unresolved transient/server
failure. Preserve partial evidence and do not repeat already executed cases.
Pin both functionality archives and compare all nine reservation IDs to the
authoritative ledger. The CLI verifies the selected frozen inputs and Baseline system analysis
archive. Verify the full Ragas evaluation freeze separately before dispatch.
The runner refuses an existing output directory and changed target/ledger.

```bash
uv run --locked ruff format src/literature_eval/system_retrievability.py tests/test_system_retrievability.py
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
uv run --locked python scripts/analyze_judge_results.py --verify-freeze \
  --output results/private/phase4/phase3_freeze_verification.json
uv run --locked python -m literature_eval.system_retrievability --dry-run
```

Dry-run reads pins and ledger, does not load credentials, write outputs or dispatch.
Confirm 40 cases, exact inputs, ledger 209, cap 259, prior archives verified and
eligible_for_live_run true. Then, only after local checks and review of literal
queries:

```bash
uv run --locked python -m literature_eval.system_retrievability --execute
```

With no retries, cumulative total 249, remaining global budget 651.
Do not rerun after interruption. Output under
data/private/experiments/phase4.3/retrievability-v1/:
retrievability_config.json, retrievability_http_events.jsonl,
retrievability_raw_responses.jsonl, retrievability_results.jsonl,
retrievability_summary.json. Stage direct copies under results/private and export
sanitized review/retrievability-filename-title after reviewing results. Keep earlier snapshots unchanged.
Acceptance requires exact provenance and bounded reconciled attempts, evidence for
every attempted case, explicit partial coverage if interrupted, and independent
review of actual document hit results. No target score is guaranteed.
