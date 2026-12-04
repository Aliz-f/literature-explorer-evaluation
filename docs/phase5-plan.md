# Phase 5 — Comprehensive results analysis

Phase 4 is complete, approved, and locally verified. Work on branch `phase5` is entirely offline.
Reuse the frozen 100-question dataset, canonical Ragas scores, raw responses and verified Phase 4
archives. Do not change any approved data, scores, case selections or approval pins. No new target,
judge or embedding requests are planned. The total LiteratureExplorer accounting remains 645.

| Subphase | Scope | Deliverable |
| --- | --- | --- |
| 5.1 | Evidence preparation and validation | Linked deterministic analysis tables and manifest |
| 5.2 | Overall Ragas descriptive statistics | Separate judge-level metric summaries |
| 5.3 | Question-type and difficulty analysis | Stratified summaries with explicit denominators |
| 5.4 | Judge agreement and metric reliability | Paired differences, correlations and calibration limitations |
| 5.5 | System performance and robustness | Linked Phase 4 comparisons and latency analysis |
| 5.6 | Representative failure analysis | Evidence-linked qualitative taxonomy; no unsupported causal claims |
| 5.7 | Visualization | Reproducible report-ready figures and tables |
| 5.8 | Verdict and recommendations | Prioritized UI-readiness assessment and future verification tests |

Phase 5.1 is implemented and its seven exported artifacts (16 physical parts) were independently
verified at commit `ea72e1d`; all six table counts and links matched. The latest local test output
was not supplied. Phases 5.2–5.4 are implemented in a single offline statistics runner; local
verification and export remain pending. Phases 5.5–5.8 remain planned.

## 5.1 — Evidence preparation

The runner `literature_eval.phase5_evidence` verifies the 16 frozen Phase 1–3 snapshots (79
artifacts) against the exact freeze pin, all 14 Phase 4 manifest pins (69 artifacts), and the four
existing archive approvals. It reuses the approved canonical score loader, baseline analysis,
historical response adapter, existing paired-comparison functions and both Phase 4 synthesis
builders. It compares rebuilt summaries with archived results, checks all 445 post-baseline
reservations and response references, and reconciles cumulative accounting to 645.

Analysis tables are intentionally separated by statistical unit:

| Logical file | Rows | Identity / role |
| --- | ---: | --- |
| baseline_questions.jsonl | 100 | question_id; original question/reference, metadata, paired endpoint diagnostics, exact answer, judge metric lookup |
| canonical_scores.jsonl | 1,113 | judge_role / question_id / metric; original and approved reporting values, applicability and provenance |
| robustness_trials.jsonl | 300 | experiment / question_id / endpoint / trial_id; fresh variant observations only |
| robustness_pairs.jsonl | 400 | experiment / question_id / endpoint / left_trial / right_trial; includes baseline and trial-to-trial contrasts |
| retrievability_probes.jsonl | 120 | document_id / strategy; three strategies per document |
| functionality_cases.jsonl | 24 | case_id / endpoint; initial and continuation records combined without duplicate cases |
| phase5_evidence_manifest.json | — | Table counts, hashes, byte lengths, input pins, limitations and request accounting |

Baseline rows retain nested endpoint diagnostics and score lookup; the long canonical score table
is authoritative for metric applicability, reporting policy and original scores. There are 90
answerable and ten unanswerable questions. The 1,113 canonical rows include 1,000 standard metric
grid rows (88 explicitly not applicable), 93 direct-relevancy assessments and 20 structured
abstention assessments. Corrected Answer Relevancy is the reporting value; original values remain
available for sensitivity analysis. Null is not a failure score. Missing supplementary metric keys
mean not assessed. Do not count unanswerable cases as factuality/retrieval zeros or merge
conditional abstention scores into answerable means.

The 300 robustness trials comprise 120 ordinary consistency, 60 paraphrase, 80 multilingual and
40 source-explicit endpoint responses. The 400 pair rows include 180, 60, 120 and 40 respective
pair comparisons. These are paired descriptive observations, not 400 independent questions.
Raw response and normalized artifact identities point to the existing review manifests and record
IDs, not duplicate copies of context chunks. Original question references and exact response text
remain available for later qualitative analysis. Expected-source identifiers are not semantic
relevance scores; cross-language lexical similarity is not semantic accuracy. Historical timings
are request-level observations, not controlled server benchmarks.

All tables are generated deterministically as UTF-8 JSON Lines with LF line endings. The manifest
records hashes of the six tables. Writes use the existing safe restoration helper; identical output
is idempotent and conflicting output is refused. No credentials, original PDFs, private response
caches, local attempt ledger or historical live runner are needed for this preparation.

### Local execution (no network experiments)

Run on `phase5` after pulling the implementation:

```bash
uv run --locked ruff format src/literature_eval/phase5_evidence.py tests/test_phase5_evidence.py
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
uv run --locked python -m literature_eval.phase5_evidence --verify-only
uv run --locked python -m literature_eval.phase5_evidence
```

The expected test count is 288 (284 prior plus four new tests). The expected status is
`offline_evidence_prepared`, with exactly the table counts above, 645 cumulative attempts and
zero new requests. The output directory is `results/private/phase5/5.1/`. The verify-only command
does not write outputs. Stop on any error; fix offline rather than modifying approved archives.

### Export and verification

The existing export script accepts direct children of `results/private/` only. Stage exact copies
of the seven generated files there, refusing to overwrite conflicting files:

```bash
(
  set -e
  files=()
  for src in results/private/phase5/5.1/*.json*; do
    dst="results/private/${src##*/}"
    if [ -e "$dst" ]; then
      cmp "$src" "$dst"
    else
      cp "$src" "$dst"
    fi
    files+=(--file "$dst")
  done
  uv run --locked python scripts/export_review_artifacts.py --phase 5.1 "${files[@]}"
  uv run --locked python -m literature_eval.phase5_evidence --verify-export
)
```

This last command reconstructs all seven exported artifacts and compares their exact bytes with
the freshly derived tables and manifest. If the sanitizer changes bytes, stop and investigate;
do not weaken the secret-screening boundary or edit prior archives. Inspect the new private
archive before committing. After successful export verification, the seven staging copies
may be removed if identical to the retained files. Keep the actual output and archive.
The reviewer verified the Phase 5.1 archive at `ea72e1d`. Its exact manifest SHA-256 is
`6ab856faba65991c7ccbbfdbd973258aa82a9a583748c583f93f9d806783e549` and is pinned by
`phase5_statistics.py`. All 2,057 data rows, unique identities and cross-table links were checked;
100 frozen question records matched and all ten overall answerable Ragas means matched. The
full individual-score comparison is enforced by the new runner against the canonical loader.
Local execution evidence for the 288-test run has not yet been supplied.

## Analysis guardrails

Use separate judges and matched denominators. Report descriptive distributions, subgroup sample
sizes, missing observations and paired differences. Exploratory intervals should be described as
conditional on this fixed, non-probability benchmark, not population-level uncertainty.
Do not score new answers using uncalibrated heuristics or claim that source naming, translation or
retrieval differences establish internal causes. Qualitative failure examples require reference
and response evidence, with overlap permitted between failure categories. Phase 6 will prepare the
short report and sanitized submission separately.


## Phases 5.2–5.4 — Offline statistical analysis

Run `literature_eval.phase5_statistics` against the immutable Phase 5.1 archive. It verifies all
seven artifacts, the inner evidence manifest, the frozen Phase 3 fingerprint, the Phase 4 manifest
pins and 645-attempt accounting; it rebuilds canonical scores from the original approved
records and requires exact equality. No new target, judge or embedding requests are made.

### Reporting policy

- Keep the two judge roles separate. Use the corrected Answer Relevancy reporting values and
  retain the original values for within-judge sensitivity comparisons.
- Report the five standard Ragas metrics for the 90 answerable questions separately from the ten
  unanswerable questions. Only the three approved conditional unanswerable records have
  applicable faithfulness and Answer Relevancy values; primary Direct Response Relevancy is also
  assessed on those three. Structured abstention is a separate binary assessment for ten cases
  per judge. Direct Response Relevancy is primary-only and supplementary.
- Never turn an inapplicable or missing value into zero. Report planned question denominators,
  applicable, observed, missing and not-applicable counts. Negative cosine-derived Answer
  Relevancy scores are supported by the histogram and descriptive statistics.
- Compute means, medians, sample SD (n-1), extrema, linear-interpolated quartiles, IQR and score
  histograms. Undefined statistics are null. The fixed-seed percentile bootstrap uses 2,000
  resamples of questions for overall answerable means and matched signed judge differences.
  These intervals describe conditional empirical resampling of a fixed quota benchmark, not
  population confidence intervals. Small subgroups are descriptive only.
- Stratify by type, difficulty and type × difficulty, splitting answerable from unanswerable.
  The two empty strata (easy comparative and easy multi-hop) are recorded, not zero-scored.
  Report 24 overall summaries and 322 populated subgroup metric summaries.
- Pair judges by exact question and metric. The 466 comparisons comprise 450 answerable
  standard-metric pairs, six conditional-unanswerable pairs and ten binary abstention pairs.
  Compute signed differences (secondary minus primary), absolute differences, Pearson,
  tie-aware Spearman, exact agreement, descriptive differences >= 0.3 and top five disagreements.
  Constant series have undefined correlations. Binary abstention uses a 2×2 table, observed
  agreement and Cohen's kappa with undefined denominators represented as null.
- Retain the original and corrected relevancy means, paired within-judge differences and largest
  changes; distinct reverse requests do not guarantee independence. Reuse the pinned primary
  methodology calibration and final secondary calibration. Primary 12/12 and secondary 15/16
  fixed expectations are not comparable judge rankings because suites differ. Both have six
  observational cases. Synthetic fixtures do not establish human-ground-truth validity.
- Preserve the threshold and bootstrap policy in the generated report. No causal inference,
  significance testing, unvalidated score threshold, or population generalization is introduced.

### Outputs

| File | Expected rows |
| --- | ---: |
| phase5_metric_overall.jsonl | 24 |
| phase5_metric_subgroups.jsonl | 322 |
| phase5_judge_pairs.jsonl | 466 |
| phase5_judge_agreement.jsonl | 8 |
| phase5_statistics_summary.json | manifest, calibration, sensitivity, limitations |

The output directory is `results/private/phase5/5.2-5.4/`. Outputs are deterministic UTF-8/LF,
with inner hashes and safe conflict refusal. The combined archive identity is `review/phase5.2.4`
for the three subphases, not a new experiment or a change to Phase 5.1.

### Local execution and export

```bash
git switch phase5
git pull --ff-only origin phase5
uv run --locked ruff format src/literature_eval/phase5_statistics.py tests/test_phase5_statistics.py
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
uv run --locked python -m literature_eval.phase5_statistics --verify-only
uv run --locked python -m literature_eval.phase5_statistics
```

Expected 295 tests (288 prior + seven new); actual execution is required. The verification status
is `offline_statistics_complete`, row counts 24/322/466/8, 645 cumulative attempts, zero new
requests. The existing exporter accepts direct children of `results/private/` only.

```bash
(
  set -e
  files=()
  for src in results/private/phase5/5.2-5.4/*.json*; do
    dst="results/private/${src##*/}"
    if [ -e "$dst" ]; then
      cmp "$src" "$dst"
    else
      cp "$src" "$dst"
    fi
    files+=(--file "$dst")
  done
  uv run --locked python scripts/export_review_artifacts.py --phase 5.2.4 "${files[@]}"
  uv run --locked python -m literature_eval.phase5_statistics --verify-export
)
```

Expect five verified export artifacts. Stop on any failure rather than changing frozen data,
approved archives or secret-screening policy. Inspect and commit the new private archive and
formatted source/tests only. The reviewer will independently verify the new archive before
closing these subphases. No final Phase 5 verdict or visualization is implemented here.
