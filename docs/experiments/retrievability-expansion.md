# Retrievability metadata topic — Supplementary document retrievability

The original 40 filename-derived title probes and 100-question baseline remain
frozen. After reviewing their coverage, add two different probes per selected
paper, 80 new retrieval-only calls, 120 probes in total. All 40 documents are
included regardless of earlier hits. The metadata strategy uses the paper_title
field from the frozen supporting evidence and catalog subject categories;
author/year were not available uniformly and are not invented. This is a
title-plus-category strategy, not an independent bibliographic verification.
The topic strategy uses a short AI-authored description of the research
question/area based on a frozen answerable single-source question and its
reference answer. No complete answer, evidence passage, source hash, or
expected document ID is sent. Topic phrases may contain technical terms shared
with titles, but do not deliberately include the full title. These are
evidence-assisted diagnostic queries, not a random natural query sample or
a controlled causal test isolating one term.

See [literal queries](../retrievability-metadata-topic-cases.json) and
[topic evidence mapping](../retrievability-topic-evidence.json). Every
document identity, title, category and evidence reference is checked against
the frozen dataset. The topic wording is authored and should be reviewed,
not mechanically validated for semantic equivalence. Metadata first (M-001–040),
topic second (T-001–040). One sequential trial, at most one retry per query,
no cache reads, no auto-resume, no generation or judges. Prior functionality
and consistency archives pinned; all 185 post-baseline IDs matched to ledger.
Start 385; 80 nominal calls, 100 maximum, cumulative stop 485.
With no retries cumulative 465.

Use the same exact unique document-source matching as the original. Report
valid response denominators, target hits, misses, reciprocal rank, observed
documents, per-document hit/rank across three strategies, and coverage with
baseline. Missing and invalid responses explicitly separate. Aggregate hits
out of 120 probes are not 120 independent documents; per-strategy rates and
unique-document coverage are primary. A source hit does not prove relevant
passage retrieval and a miss does not prove index absence.

## Historical execution (completed — do not rerun)

Run Ruff and offline tests before dry-run. Verify 80 distinct probes, both
strategies, ledger 385, cap 485, prior archives verified and eligible true.
```bash
uv run --locked python -m literature_eval.system_retrievability_expansion --dry-run
# Historical live command — do not rerun:
# uv run --locked python -m literature_eval.system_retrievability_expansion --execute
```
Only execute after all checks pass and the exact queries are reviewed.
No repeat on interruption. Output data/private/experiments/phase4.3/retrievability-expansion-v1:
five usual retrievability artifacts plus retrievability_combined_summary.json.
Export sanitized direct staged copies to review/retrievability-metadata-topic. Preserve initial
artifacts unchanged. Independent review complete; see [combined review](retrievability-expansion-review.md). All 80 supplementary probes returned HTTP 200 without retries; ledger 465/900. Retrievability filename title is closed.
