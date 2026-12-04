# Black-box system evaluation — Closure and verification record

**Date:** 2026-12-04  
**Status:** All agreed experiments, evidence reviews, offline syntheses and archive approvals complete. Final local verification complete (locally reported command output); remote CI had not passed at Black-box system evaluation closure (subsequent Comprehensive analysis CI verification passed).  
**Reviewed evidence commit:** `cbcb10337ee306d01e8154b050e4d155a46d8fd5` (branch `phase4`).

Black-box system evaluation is closed for its agreed experimental and evidence scope; no further live dispatch is required. The locally reported post-fix Ruff and offline regression checks passed. Remote CI had not passed at the time of this closure. The approved evidence is ready for Comprehensive analysis.

## Evidence integrity

The cumulative repository reviews independently reconstructed the following snapshots in manifest order, checked byte sizes and SHA-256 digests of the constituent files and complete artifacts, and inspected the experiment records. The closure review rechecked the initial baseline/functionality/retrievability/consistency archives, compared Git history with previously verified snapshots and confirmed both synthesis archives and their inputs in the preceding review. Historical Benchmark, collection and Ragas evaluation review data is unchanged relative to the frozen source commit; the existing freeze manifest still identifies 79 artifacts across 16 snapshots. No new full Python freeze execution is claimed.

| Snapshot | Artifacts | Physical parts |
| --- | ---: | ---: |
| 4.1 | 1 | 2 |
| 4.2.1 | 5 | 5 |
| 4.2.2 | 5 | 5 |
| 4.2.4 | 5 | 5 |
| 4.3 | 5 | 8 |
| 4.3.2 | 6 | 13 |
| 4.4.1 | 6 | 10 |
| 4.4.2 | 2 | 2 |
| 4.4.4 | 8 | 16 |
| 4.5 | 7 | 13 |
| 4.6 | 7 | 17 |
| 4.7 | 7 | 11 |
| 4.8 | 2 | 2 |
| 4.8.1 | 3 | 3 |
| **Total** | **69** | **112** |

The System synthesis CSV previously had Git-normalized line endings; commit `af08ad7` restored the original bytes and protected them with an exact-path Git attribute. The original manifest remains unchanged. Commit `cbcb103` fixes the unequal-length strict zip in the supplementary accounting and archives the supplement. All five final synthesis artifacts and all eleven supplementary input fingerprints matched. The independent recalculations matched the archived metrics and functionality aggregates.

The synthesis archives are explicitly pinned on the project owner's instruction via the repository connector. These approvals attest to inspected archive evidence, not execution of local approval commands or Python tests. The earlier 4.6 and 4.7 approval pins are retained unchanged.

- [Primary synthesis pin](../system-synthesis-archive-approval.json): manifest `0a27bc1a5fa6595f9bd3da39d5f3c9bfbe4ec355d3751f1a2c67531a12fdf1a7`.
- [Supplementary synthesis pin](../supplementary-system-synthesis-archive-approval.json): manifest `dce8be8d2d9720999a77bae6e62498b7201766ee9e14f8d685588114ab8aae73`.

## Final target accounting

| Experiment | Distinct scope | Attempts |
| --- | --- | ---: |
| Frozen baseline | 100 questions, two endpoints | 200 |
| Functionality | 12 inputs, 24 endpoint cases, one retry | 25 |
| Retrievability | 40 documents, three query strategies, retrieval only | 120 |
| Consistency | 30 questions, two new trials, two endpoints | 120 |
| Paraphrase | 30 paraphrases, two endpoints | 60 |
| Multilingual | 20 questions, Finnish/Persian, two endpoints | 80 |
| Source explicit | 20 questions, two endpoints | 40 |
| Offline analyses | Reused evidence | 0 |
| **Total** | | **645** |

Black-box system evaluation added 445 target attempts; no new judge or embedding requests. Eleven chronological segments in the supplement reconcile without gaps or overlaps. The initial functionality stop left five unexecuted endpoint cases, all subsequently covered by the continuation. There are no remaining unexecuted cases in the completed scope. The 900-attempt project cap was a self-imposed safety safeguard, not an external quota; the historical operating guidance emphasized responsible API usage rather than a strict numerical limit. No reserve needs to be spent.

## Evidence handoff

- [Baseline analysis](../../review/baseline-system-analysis/manifest.json): 100 paired frozen questions; 98 identical ordered context arrays, 37 of 40 selected documents observed on both endpoints.
- [Functionality review](../experiments/functionality-expansion-review.md): 24 final endpoint observations (16 HTTP 200, 2 HTTP 400, 6 HTTP 502), with semantic findings distinguished from status codes. The additional retry is counted in the 25 reservations, not as a separate endpoint case.
- [Retrievability review](../experiments/retrievability-expansion-review.md): 107/120 expected document hits, MRR 0.865278; 37/40 selected document identifiers observed, not proof of index membership.
- [Consistency review](../experiments/consistency-review.md): 44/90 exact answer comparisons and 176/180 equal ordered context/source comparisons; agreement is not correctness.
- [Paraphrase review](../experiments/paraphrase-review.md): 23/27 any-expected-source hits before and after; 19/27 to 20/27 all-source hits; lexical answer agreement is substantially reduced relative to ordinary repeats.
- [Multilingual review](../experiments/multilingual-review.md): per endpoint, English/Finnish/Persian any-source hits 18/12/13 and all-source hits 15/9/11 of 18 answerable questions; MRR 1.0000/0.6296/0.6852. AI-assisted response-language inspection: 13/20 Finnish and 14/20 Persian; both unanswerable items abstained in both languages.
- [Source-explicit review](../experiments/source-explicit-review.md): per endpoint, any-source hits 18/20 to 19/20, all-source hits 15/20 to 16/20, MRR 0.90 to 0.95.
- [Primary synthesis](../../review/system-synthesis/manifest.json) and [supplementary synthesis](../../review/supplementary-system-synthesis/manifest.json) retain the denominators, chronological accounting, source-hit transitions, functionality outcomes and provenance. The supplement clarifies the primary synthesis's historical initial missing cases and nonchronological subphase listing; do not sum overlapping continuation denominators as distinct functionality cases.

## Historical connector-review limitations

The latest reviewed GitHub Actions push run [47229723789](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47229723789) was reported failed and returned no job details. Cause unresolved. The private authoritative local ledger, source PDF collection, ignored workspace, and final local test output are not directly accessible in the connector review. The previous locally reported tests and freeze checks are historical evidence, not proof of a new run at the closure commit. No live APIs, judge calls, embedding calls, or local Python tests were executed in this closure review. The qualitative answer review is AI-assisted, not exhaustive human grading, and source identifiers do not establish relevance, correctness or internal causes.

For reproducibility, the following offline checks can be run from the repository root. The final locally reported checks have been captured; see the addenda below.

```bash
git switch phase4
git pull --ff-only origin phase4
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
uv run --locked python scripts/analyze_judge_results.py --verify-freeze --output results/private/phase4/phase4_final_freeze_verification.json
uv run --locked python -m literature_eval.system_experiment_synthesis --verify-only
uv run --locked python -m literature_eval.system_robustness_analysis --verify-only
uv run --locked python -m literature_eval.archive_approval --System synthesis --inspect
uv run --locked python -m literature_eval.archive_approval --Supplementary system synthesis --inspect
uv run --locked python -c "from literature_eval.archive_approval import load_approved_archive; from literature_eval.system_analysis import ROOT; [load_approved_archive(ROOT, p) for p in ('4.6', '4.7', '4.8', '4.8.1')]; print('Four archive approval pins verified')"
```

Record actual local outcomes, including any failure. The final locally reported test count is 284; do not record a fresh pass without execution evidence. Both analyzers should return 645 cumulative attempts and zero new requests. A failure is an offline verification issue; preserve the data and investigate without rerunning the experiments. Comprehensive analysis had not yet been implemented at this historical checkpoint.

## Local verification addendum — 2026-12-04

The operator supplied actual local terminal output after pulling closure commit `e707178`: 284/284 offline tests passed (8.816 s), 122 Python files already formatted, 79 frozen artifacts across 16 snapshots verified, primary synthesis verified 10 experiments and 645 cumulative attempts, supplementary synthesis verified 645 attempts, both reported zero new requests, and all four approval pins (4.6, 4.7, 4.8, 4.8.1) verified. Ruff lint reported exactly one B023 warning in the supplementary metrics helper. Commit `3539932` passes the paired observations explicitly as a function argument instead of closing over a loop variable; the same data and calculation are retained. The fix was committed via the repository connector. No existing result or archive changed. The previous paragraph records the historical state of the connector-only review; the local output now supplies the missing local execution evidence at the pre-fix commit. Final post-fix Ruff and offline test execution remain to be reported; remote CI status is not inferred from local results. The historical four unfinished judge attempts remain frozen, not new target requests. Mocked collection output at 202 attempts is not the actual project ledger.

## Final post-fix sign-off — 2026-12-04

The operator supplied terminal output confirming a fast-forward from `e707178` to `5194afa9789a3548a0a09f5ff2c4f794253882a2`. Ruff lint: all checks passed; Ruff format: 122 files already formatted; offline regression suite: 284 tests passed in 9.196 seconds; supplementary verification: `offline_supplementary_synthesis_complete`, 645 cumulative target attempts, zero new requests. The preceding local freeze, primary synthesis and four approval-pin verification results remain valid because the lint fix did not alter archived data, pins or frozen inputs. These are operator-executed checks, not independent local execution by the repository reviewer. Black-box system evaluation is complete and approved for the agreed scope. Remote CI had not passed at this historical sign-off. The subsequent Comprehensive analysis clean-checkout workflow passed all 302 tests and historical archive checks. No further live experiments or local sign-off commands are required for Black-box system evaluation. At system-experiment closure, comprehensive analysis was not yet implemented. See the later
[Comprehensive analysis closure record](analysis-verification.md) for the current analytical status.
