# Phase 4 — Overall black-box system evaluation

## Status and scope

Approved for incremental development after the frozen Phases 1–3 and pre-Phase-4 hardening.
Phase 4.1 is complete based on locally reported checks and reviewed aggregate results.
See [the evaluation log](evaluation-log.md) for measurements and verification provenance.
The archive is independently verified. Initial Phase 4.2 is complete, including both
stages and the [combined semantic review](phase4-functionality-review.md).
Initial [Phase 4.3 retrievability](phase4-retrievability-review.md) is complete and independently
verified. [Phase 4.4 consistency](phase4-consistency.md) executed all 40 live calls; the
[offline correction](phase4-consistency-correction.md) is complete and independently
reviewed. [Combined consistency](phase4-consistency-review.md) is complete for 30 questions.
[Supplementary functionality](phase4-functionality-expansion-review.md) is complete.
[Supplementary retrievability](phase4-retrievability-expansion-review.md) is complete and independently reviewed.
[Phase 4.5](phase4-paraphrase-review.md) is complete: 60/60 HTTP 200 without retries,
archive verified, ledger 525. Phases [4.6](phase4-multilingual.md),
[4.7](phase4-source-explicit.md) and [4.8](phase4-synthesis.md) are implemented with fixed
protocols; live subphases still require local dry-run, content review and sequential archive
approval. This plan
extends [the evaluation plan](evaluation-plan.md) and follows
[assignment constraints](assignment-constraints.md).

Use only the two authorized routes. Keep at most two concurrent requests across cooperating
processes; no stress testing, invasive probes, human evaluation, or access to internal logs.
Preserve all approved datasets, scores, prompts, manifests and review snapshots. Do not
regenerate or rerun the original experiment. Record new outputs under distinct private
experiment identities. Reconcile the existing persistent ledger before live work; never reset
it. H4 and H7 remain deferred for the historical implementation; use pinned verification
and actual command results.

## Proposed experiment sequence and budget

| Subphase | Design | Planned target attempts | Maximum including retries |
| --- | --- | ---: | ---: |
| 4.1 Baseline analysis | 100 paired frozen responses and original journal; offline | 0 | 0 |
| 4.2 Functionality | Four benign unusual inputs on each endpoint | 8 | 12 |
| 4.3 Retrievability | One targeted retrieval-only query for each selected document | 40 | 50 |
| 4.4 Initial consistency | Ten frozen questions, two new trials, both endpoints | 40 | 50 |
| 4.4.4 Supplementary consistency | Twenty additional frozen questions, two trials, both endpoints | 80 | 100 |
| 4.2.4 Supplementary functionality | Eight additional benign inputs, both routes | 16 | 24 |
| 4.3.2 Supplementary retrievability | Metadata/title and topic probe per selected document | 80 | 100 |
| 4.5 Paraphrases | Thirty meaning-preserving variants, both endpoints | 60 | 80 |
| 4.6 Multilingual | Twenty questions, Finnish and Persian variants, both endpoints | 80 | 100 |
| 4.7 Source-explicit probes | Twenty questions with source-explicit variants, both endpoints | 40 | 50 |
| 4.8 Synthesis | Offline comparisons and evidence preparation for Phase 5 | 0 | 0 |
| Total | | 444 | 566 |

The last verified target accounting shows 525/900 used, 375 remaining. Phase 4.2
consumed 25 attempts, Phase 4.3 consumed 120, Phase 4.4 consumed 120, and Phase 4.5
consumed 60. Phase 4.6 starts at 525. With no retries the expected project total is 645;
the remaining Phase 4.6/4.7 maxima would bring it to 675. These are planning estimates,
not assignment quotas. The project 900 hard cap remains in force. Stop before any subphase would exceed its approved cumulative threshold; count
all reservations including failures/interruption; never count cache hits as requests.
Stop on authentication or repeated connectivity failures, or when continuing would be
inconsistent with assignment constraints. Do not make additional attempts merely to turn
failed cases into successes. Judge/embedding requests have separate accounting; any new
assessment requires a separately approved bounded scope and no repeated Phase 3 evaluation.

## 4.1 — Offline baseline analysis

Inputs: approved Phase 1.8 finalized dataset and Phase 2.3 normalized responses, sanitized raw
review copies, and HTTP event journal. Read tracked snapshots without restoring into
data/private. Verify all snapshot parts and independently pin the selected artifact hashes.
Run the separate full freeze verifier as well. Join ordered question IDs/text, endpoint and
raw record identities, original starts/completions, cache keys, HTTP statuses and historical
latency. Fail closed on inconsistencies. No credentials, ledger mutations, or API requests.

Measure per endpoint: HTTP, JSON and parsing success; HTTP status distribution; historical
latency (count, mean, median, quartiles, p95 and range); context counts; repeated exact text
within a response (whitespace-normalized, case-sensitive; blank excluded); selected document
coverage; any/all expected source hits and first matching rank on hits; generation answer
character and whitespace-word counts; citation and source field exposure. Compare ordered
normalized generation-associated and independent retrieval context arrays. Keep per-question
observations with type/difficulty for Phase 5. All 200 original dispatches are counted,
including the 12 normalized cached results; cache reuse does not create new latency samples.
Historical timing may include queue wait and must not be relabeled as pure server latency.

Source matching uses unique case-folded NFC document IDs or PDF basenames from the frozen
dataset. Distinguish missing, unmatched and ambiguous identifiers. Do not equate exact
filename matches with evidence relevance, claim coverage or index membership. Expected-source
denominators exclude unanswerable cases; missing contexts are not zero-length lists.
The raw data is a sanitized review copy. Field presence is not citation accuracy.
Exact duplicate text is a redundancy diagnostic, not semantic duplicate detection.

Run from repository root:

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
uv run --locked python scripts/analyze_phase3.py --verify-freeze \
  --output results/private/phase4/phase3_freeze_verification.json
uv run --locked python -m literature_eval.system_analysis
```

Output: results/private/phase4/4.1/baseline_system_analysis.json (ignored; deterministic;
identical output is idempotent and conflicting content is refused). The report contains
aggregate results, selected-document coverage and per-question observations, not raw texts
or credentials. Use --verify-only to compute without writing.

Acceptance: 100 questions, 200 original starts and matched finishes/raw records, 100 responses
per route, 12 cached normalized records, approved input fingerprints, 100 comparable context
pairs (98 identical), 40 selected documents, 90 answerable expected-source denominators per
route, no live calls, tests/lint/format pass and full freeze verification. Report actual
computed results and limitations rather than requiring performance to meet arbitrary targets.
Review the derived output and confirm ledger unchanged before closing 4.1.

**Execution record (2026-12-03):** Local Ruff lint/format and 213/213 offline tests passed.
Full freeze verification passed (79 artifacts, 16 snapshots). The analyzer completed with
zero target/judge requests, 100 responses per route, 98/100 identical context pairs and the
expected source denominators. Ledger remained 200/900. The reported aggregate output
satisfies the Phase 4.1 acceptance gate. The full report has since been archived in
review/phase4.1 at f160229, reconstructed and independently hash-verified.
The GitHub formatting-only commit was inspected; the test suite was not independently
executed by the reviewer. Remote CI remains unresolved.

To archive the derived result after inspecting its content, use the existing private exporter
with an explicit new snapshot identity. The exporter only accepts direct files in
results/private or data/private, so stage an identical copy in results/private first:

```bash
cp results/private/phase4/4.1/baseline_system_analysis.json \
  results/private/baseline_system_analysis.json
cmp results/private/phase4/4.1/baseline_system_analysis.json \
  results/private/baseline_system_analysis.json
uv run --locked python scripts/export_review_artifacts.py --phase 4.1 \
  --file results/private/baseline_system_analysis.json
```

Inspect the resulting review/phase4.1/ files before committing to the private repository.
Do not export credentials, original PDFs, or private caches.

## Live subphases (4.2–4.4 complete)

4.2: initial scope complete; see [original functionality protocol](phase4-functionality.md),
[bounded continuation](phase4-functionality-continuation.md) and
[combined review](phase4-functionality-review.md). The predeclared design used
controlled rejection/appropriate abstention as acceptable outcomes; an HTTP 200 alone is
not semantic success. Keep malformed payloads, transport failures, timeouts and retry
simulations in offline mocks; do not intentionally trigger rate limiting or authentication
failures on the target. [Supplementary functionality](phase4-functionality-expansion.md)
contains the eight additional inputs and validation policy. Completed and independently
reviewed; see [supplementary review](phase4-functionality-expansion-review.md).

4.3: see [fixed retrievability protocol](phase4-retrievability.md) and
[40 literal queries](phase4-retrievability-cases.json). Source-specific query per selected
document; only the independent retrieval route. Record exact unique source matches,
first rank, missing and ambiguous aliases, and observed coverage. Absence from a response
does not prove absence from the index. Execution and archival complete; see
[verified results](phase4-retrievability-review.md). [Supplementary protocol](phase4-retrievability-expansion.md)
implements 40 evidence-supported metadata/title queries and 40 topic queries, retrieval only.
Completed: see [combined review](phase4-retrievability-expansion-review.md). No further retrievability calls.

4.4: see [fixed consistency protocol](phase4-consistency.md) and
[ten literal questions](phase4-consistency-cases.json). Two fresh trials with distinct
trial identities, compare each with baseline and each other. Measure exact answer
and context agreement, lexical overlap, expected source hits and timing; inspect
changed claims offline. Agreement alone does not establish correctness. Initial live
execution and offline correction complete. See [supplementary protocol](phase4-consistency-expansion.md)
and [20 additional literal questions](phase4-consistency-expansion-cases.json).
Complete, see [combined review](phase4-consistency-review.md); preserve initial cohorts separately.

4.5: [fixed paraphrase protocol](phase4-paraphrase.md) and
[verified review](phase4-paraphrase-review.md) complete. All 60 requests returned HTTP 200
without retries; cumulative ledger 525. The verified qualitative review uses frozen references
without adding factuality scores. Do not repeat.

4.6: [fixed multilingual protocol](phase4-multilingual.md) and 20 literal Finnish/Persian
case pairs implemented. Reuse the deterministic supplementary consistency cohort, with
English frozen responses as baseline. Start 525, 80 planned, stop 625. Report response
language separately and do not interpret cross-language lexical scores semantically.

4.7: [fixed source-explicit protocol](phase4-source-explicit.md) and 20 literal variants
implemented, including Q-053, Q-060, Q-063, Q-082, Q-083, Q-089 and Q-090. Derive start
from the approved Phase 4.6 archive, plan 40 requests, and stop at start + 50. Variants name
expected papers without answers. Wording is a possible contributor, not causal proof.

4.8: [offline synthesis](phase4-synthesis.md) verifies approved archives and emits
analysis-ready JSON/CSV with denominators, missingness, limitations and provenance. It
prepares Phase 5 evidence without implementing Phase 5 or 6 and preserves original scores.

## Sequential archive approval gate

Future archive hashes are not predeclared. After each live phase, stage direct byte-identical
copies in `results/private`, export with the existing exporter, inspect the manifest and content,
then run `python -m literature_eval.phase4_archive --phase 4.6 --inspect`. Approval requires
rerunning with `--approve --expected-manifest-sha256` and the exact inspected hash. Repeat for
4.7 (and optionally 4.8 for Phase 5 handoff). Downstream verification fails closed if the pin is
missing, the manifest changes or any reconstructed artifact hash differs.
