# Repeatability expanded — Supplementary consistency evaluation

Initial ten-question live experiment completed; historical-schema analysis defect
corrected offline. User reported 251 passing tests, all Ruff checks, 92 formatted
files. Both archives at cd39276 independently verified: eight full artifacts and
twelve parts, protocol, 40 unique endpoint/trial identities, payloads, starts,
finishes, raw records, original pins and unchanged fresh observations. Actual
local ledger reconciliation and raw reparsing reported by offline correction.
Independent Python execution not performed. Remote CI remains unresolved.

All three pairwise exact answer agreement rates 7/10, token Jaccard
0.949916 / 0.906026 / 0.906654 (baseline–1, baseline–2, 1–2).
All 30 pairwise ordered context comparisons per route equal. Q-025 varied
abstention phrasing; Q-050 varied level of detail (including additional
methodological claims in trial 2); Q-069 varied suggested analogy and detail.
No clear direct contradiction apparent in the three changed answer groups;
claim correctness against references still requires review. This is not a
human study or new judge evaluation. Do not equate exact agreement with correctness.

## Expanded design

After observing initial results, extend by 20 previously untested consistency
questions (30 total), with two new trials and both authorized endpoints. This
supplementary stage is explicitly post-initial-result, not a preplanned original
sample. Select using fixed combined type/difficulty quotas, keeping original ten,
and evenly spaced indices floor((2i+1)*n/(2k)) among remaining sorted IDs, where
n is remaining stratum size and k the additional count. No baseline quality
scores or measured outcomes used in selection. All 16 nonempty strata covered;
combined difficulties 9 easy, 12 medium, 9 hard. Combined type counts 6 conceptual,
7 paper-specific, 6 comparative, 4 multi-hop, 4 numerical, 3 unanswerable.
Purposive descriptive sample, not probability sample. Exact queries in
[repeatability-expanded-cases.json](../repeatability-expanded-cases.json).

| Question | Type | Difficulty |
| --- | --- | --- |
| Q-006 | conceptual | easy |
| Q-012 | conceptual | medium |
| Q-017 | conceptual | medium |
| Q-020 | conceptual | hard |
| Q-022 | paper_specific | easy |
| Q-026 | paper_specific | easy |
| Q-029 | paper_specific | easy |
| Q-033 | paper_specific | medium |
| Q-038 | paper_specific | medium |
| Q-048 | comparative | medium |
| Q-053 | comparative | medium |
| Q-058 | comparative | hard |
| Q-063 | comparative | hard |
| Q-070 | multi_hop | medium |
| Q-075 | multi_hop | hard |
| Q-079 | multi_hop | hard |
| Q-084 | numerical_technical | easy |
| Q-090 | numerical_technical | hard |
| Q-093 | unanswerable | easy |
| Q-097 | unanswerable | medium |

Same frozen wording, generation and independent retrieval, distinct experiment
and trial identities, no cache reads, one request at a time; max one bounded retry
per case, same stop policy. Start 289; 80 planned, max 100, cumulative stop 389.
Pin original and corrected initial snapshots and recalculate corrected analysis
before execution; match all 89 post-baseline reservations to actual ledger.
No new judges or baseline rerun. No automatic resume. If completed, calculate
initial, supplementary and combined pairwise metrics from 60 question/route
observations, not a mean of subgroup means. Missing comparisons retain explicit
denominators; claims reviewed separately. The original 400 working allocation
is revised, not a external quota. Current project cap 900 unchanged. Do not run
other experiments concurrently.

## Commands

```bash
uv run --locked ruff check --select I --fix src/literature_eval/system_consistency.py src/literature_eval/system_consistency_expansion.py tests/test_system_consistency_expansion.py
uv run --locked ruff format src/literature_eval/system_consistency.py src/literature_eval/system_consistency_expansion.py tests/test_system_consistency_expansion.py
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
uv run --locked python -m literature_eval.system_consistency_expansion --dry-run
```

Check exact 20 new questions, 80 planned calls, 289 used, cap 389, prior archives
verified, eligible true, zero new calls. Only after checks and approval:

```bash
uv run --locked python -m literature_eval.system_consistency_expansion --execute
```

With no retries, cumulative 369; 531 remaining. Output directory
data/private/experiments/phase4.4/consistency-expansion-v1 contains six usual
consistency artifacts and, on completion, consistency_combined_comparisons.json
and consistency_combined_summary.json. Stage direct copies under results/private
with distinct filenames as needed; archive all eight in review/repeatability-expanded.
Preserve both initial snapshots. Stop on any unexplained issue; do not rerun
or discard partial results. **Completed:** 80 successful attempts, no retries, ledger 369;
archive at 9b048f2 independently verified. See [combined review](consistency-review.md).
Commands are historical; do not execute again.
