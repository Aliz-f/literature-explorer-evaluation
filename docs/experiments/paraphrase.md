# Paraphrase robustness — Paraphrase robustness

**Status: complete; live execution, archive verification and qualitative review complete.**

## Fixed design

Reuse the 30-question Response repeatability consistency cohort (initial ten plus 20 additional
questions), chosen using its fixed type/difficulty quotas without baseline score
selection. This permits descriptive comparison of changed wording with ordinary
same-wording variation. Six types: conceptual 6, paper-specific 7, comparative 6,
multi-hop 4, numerical/technical 4, unanswerable 3. Difficulty: 9 easy, 12 medium,
9 hard; all 16 nonempty strata represented. Not a probability sample.

[Literal cases](../paraphrase-cases.json) preserve the original question,
identity, type and difficulty, with a separate `paraphrase` field. Final file
SHA-256: `c62b505cee963952da1e1c11de8512d2e00cc84fcdf489b90ae1c7242722cf7f`.
Four draft phrasings were tightened before any live dispatch (Q-012, Q-025,
Q-087, Q-093) to retain complexity, the original mechanism, exact counts,
and the original comparison premise respectively. These AI-authored variants
need wording review before dispatch. Preserve all requested claims, exact
numbers/units, named entities, ambiguity, source expectations, and answerability.
Do not add titles to underspecified questions, reveal answers or provide new
system instructions. The original frozen references and evidence remain unchanged.

Send only the paraphrase to each authorized endpoint, sequentially, ascending
question ID, generation then retrieval. The original question remains in the
normalized row for provenance; the exact sent text is in its paraphrase field
and in the raw payload. One fresh trial `paraphrase-01`, experiment identity
`phase4.5-paraphrase-v1`; no cache reads, no automatic resume. Only the original
two payload shapes. No further baseline repetitions, Ragas or judge calls.

Start 465, nominal 60 fresh target requests (30 per endpoint), expected end
525 without retries. Allow at most one retry per request and at most 80 fresh
attempts in total; cumulative stop 545, project cap 900. Do not retry merely
to obtain a favorable answer. Preserve incomplete results and reconcile any
unexpected ledger state before another run. These are project planning limits,
not external quotas.

## Integrity and measurements

Pin all six Retrievability metadata topic artifacts and its protocol; use the existing recursive
prior-archive verification chain, reparse archived retrieval responses, verify
all 80 request/response pairs including payload and cache identities, and
recompute the combined retrievability report. Reconcile all 265 post-baseline
reservation IDs against the authoritative local ledger before dispatch.
Validate original and paraphrase identities against the frozen dataset, pinned
case file and original cohort rule; use the historical raw-response adapter.
Reuse the existing sequential runner with its original defaults for Response repeatability
unchanged. Separate output prefix and experiment directory.

Measure exact whitespace-normalized answer equality, token-set Jaccard,
ordered text/source equality, context-text and source-identifier Jaccard,
expected-document any/all hits, first expected rank and paired observed latency.
For answerable cases with two observable contexts report baseline/paraphrase
hit rates, reciprocal ranks and any-hit transitions. Invalid or missing
observations are not empty contexts or zero similarity. Unanswerable cases
are excluded from expected-source rates, not from answer behavior review.
Compare paired lexical/context metrics with the pinned same-wording repeat
summary. These are dependent descriptive comparisons, not proof of causal
effects or semantic equivalence. After execution, inspect answers against
the original references/evidence for completeness, numerical accuracy and
appropriate abstention; use AI-assisted reference review, not human evaluation
or automatic factuality scoring. Preserve differences and limitations.

## Historical local verification and execution record

From the repository root, after pulling the latest phase4 branch:

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
uv run --locked python scripts/analyze_judge_results.py --verify-freeze \\
  --output results/private/phase4/phase4.5_phase3_freeze_verification.json
uv run --locked python -m literature_eval.system_paraphrase --dry-run
```

The pre-execution gate required all checks to pass and the dry-run to report 30 cases,
60 requests, verified prior archives, ledger 465, cap 545, eligibility and zero new requests.
The exact paraphrases were reviewed before the one live command:

```bash
uv run --locked python -m literature_eval.system_paraphrase --execute
```

Do not repeat or reset the ledger if interrupted. Verify the journal and
actual status before closing. Seven private artifacts under
`data/private/experiments/phase4.5/paraphrase-v1/`:

- paraphrase_config.json
- paraphrase_http_events.jsonl
- paraphrase_raw_responses.jsonl
- paraphrase_results.jsonl
- paraphrase_comparisons.json
- paraphrase_summary.json
- paraphrase_paired_summary.json

The generated paired summary records semantic review as pending; the completed qualitative review
is preserved separately in [the verified review](paraphrase-review.md) and does not invent
correctness scores. After local execution stage byte-identical direct copies
in results/private, inspect and export a new private snapshot `review/paraphrase-robustness/`,
then push the sanitized artifacts and independently review them before marking
Paraphrase robustness complete. No credentials, original PDF collection, or private caches
may be exported.

## Closure

All 60 calls returned HTTP 200 without retries and accounting reconciled at 525. The seven-artifact,
13-part archive was independently verified, including protocol, payload, cache and raw-response
identities. See [the verified review](paraphrase-review.md) for measured comparisons,
reference-grounded qualitative observations and limitations. Do not repeat this experiment.
