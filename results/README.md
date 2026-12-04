# Results: reproducible analytical outputs, figures and scientific findings

[Project home](../README.md) · [Scientific report](../docs/results/evaluation-report.md) · [Evidence archive](../review/README.md)

## Why this directory appears empty on GitHub

A fresh clone contains only this README and `.gitkeep`. This is intentional: the
generated directory `results/private/` is ignored by [Git](../.gitignore). Canonical
historical evidence is already committed under `review/` with hashes and manifests.
Tracking a second generated copy would introduce duplicate data, ambiguous authority,
unreviewed outputs and unnecessary private evidence exposure. Figure bytes can also
vary with the rendering environment.

The results are **not missing**. The approved JSON/JSONL/CSV evidence is available in
the named archive directories, the full report is in
[docs/results/evaluation-report.md](../docs/results/evaluation-report.md), and all
ten PNG/PDF figure pairs can be generated without any API calls. CI generates and
verifies figures in a temporary directory, which is intentionally removed afterward.

## 1. Quick start: regenerate all results

From the repository root:

```bash
uv python install 3.11
uv sync --locked --python 3.11
bash scripts/verify_offline.sh

export UV_OFFLINE=1
uv run --locked python scripts/analyze_judge_results.py --verify-freeze \
  --output results/private/freeze-check.json
uv run --locked python scripts/verify_baseline_integrity.py \
  --output results/private/baseline-integrity.json
uv run --locked python scripts/build_canonical_results.py \
  --output results/private/canonical
uv run --locked python -m literature_eval.system_analysis
uv run --locked python -m literature_eval.system_experiment_synthesis
uv run --locked python -m literature_eval.system_robustness_analysis
uv run --locked python -m literature_eval.evidence_consolidation
uv run --locked python -m literature_eval.metric_statistics
uv run --locked python -m literature_eval.integrated_analysis
uv run --locked python -m literature_eval.evaluation_visualization
```

Install dependencies before setting UV_OFFLINE. The historical cached-score analysis
does not require source papers, a spreadsheet or API credentials. Running the full
verifier alone is not the same as materializing persistent local results; run the
individual commands to create the directories below.

## 2. Output structure after generation

```text
results/
├── README.md
├── .gitkeep
└── private/                      # Git-ignored, generated locally
    ├── freeze-check.json
    ├── baseline-integrity.json
    ├── canonical/
    ├── baseline-system-analysis/
    ├── system-synthesis/
    ├── supplementary-system-synthesis/
    ├── consolidated-evidence/
    ├── metric-statistics/
    └── integrated-analysis/
        └── figures/
```

| Local destination (under results/private/) | What it contains |
| --- | --- |
| freeze-check.json | Judge snapshot/input fingerprint checks, paired historical analysis |
| baseline-integrity.json | Frozen data and canonical consistency audit |
| canonical/ | canonical_phase3_results.jsonl, CSV, manifest (historical filename contract) |
| baseline-system-analysis/ | baseline_system_analysis.json: success, timings, contexts and source checks |
| system-synthesis/ | Primary black-box aggregation JSON/CSV |
| supplementary-system-synthesis/ | Supplementary robustness source metrics and functionality aggregates |
| consolidated-evidence/ | Linked baseline and canonical scores, functionality cases, retrievability probes, robustness trials and pairs |
| metric-statistics/ | Means, distributions, subgroup rows, judge agreement and paired records |
| integrated-analysis/ | System analysis, selected cases, readiness, chart data and manifest |
| integrated-analysis/figures/ | Ten figure pairs plus figure manifest |

The three final analysis modules regenerate the original approved logical filenames.
Their historical names are part of the frozen evidence contract. Use the readable
export for descriptive output filenames.

## 3. Exact analytical file inventory

The table maps each logical artifact to the name used by the descriptive export under
`dist/evaluation-evidence/results/evidence/`. The manifests are authoritative.

| Archive | Original logical artifact | Readable filename / interpretation |
| --- | --- | --- |
| [Consolidated evidence](../review/consolidated-evidence/manifest.json) | baseline_questions.jsonl | linked-baseline.jsonl — 100 question-level joined observations |
| Consolidated evidence | canonical_scores.jsonl | canonical-scores.jsonl — 1,113 canonical score rows including applicability/status |
| Consolidated evidence | functionality_cases.jsonl | functionality-cases.jsonl — 24 endpoint cases |
| Consolidated evidence | retrievability_probes.jsonl | retrievability-probes.jsonl — 120 probes |
| Consolidated evidence | robustness_trials.jsonl | robustness-trials.jsonl — 300 fresh endpoint observations |
| Consolidated evidence | robustness_pairs.jsonl | robustness-pairs.jsonl — 400 pair rows |
| Consolidated evidence | phase5_evidence_manifest.json | evidence-manifest.json — source pins and accounting |
| [Metric statistics](../review/metric-statistics/manifest.json) | phase5_metric_overall.jsonl | metric-overall.jsonl — 24 overall metric/scope rows |
| Metric statistics | phase5_metric_subgroups.jsonl | metric-subgroups.jsonl — 322 subgroup rows, including empty/applicability strata |
| Metric statistics | phase5_judge_pairs.jsonl | judge-pairs.jsonl — 466 paired records |
| Metric statistics | phase5_judge_agreement.jsonl | judge-agreement.jsonl — eight scope/metric agreement rows |
| Metric statistics | phase5_statistics_summary.json | statistics-summary.json — methods, calibration, sensitivity and denominators |
| [Integrated analysis](../review/integrated-analysis/manifest.json) | phase5_system_analysis.json | system-analysis.json — baseline, error cases, sources, timing, robustness, associations |
| Integrated analysis | phase5_failure_cases.jsonl | failure-cases.jsonl — 13 evidence-linked diagnostic cases |
| Integrated analysis | phase5_readiness.json | readiness.json — conditional verdict and prioritized recommendations |
| Integrated analysis | phase5_chart_data.json | chart-data.json — pinned figure inputs |
| Integrated analysis | phase5_final_analysis_manifest.json | analysis-manifest.json — source hashes, output identities and zero-call accounting |

## 4. Interpretation of the key results

| Standard metric (90 answerable questions per judge) | Primary GPT OSS 120B | Secondary Gemma4 26B MoE |
| --- | ---: | ---: |
| Context precision | 0.6475 | 0.5314 |
| Context recall | 0.6519 | 0.6705 |
| Faithfulness | 0.7292 | 0.8155 |
| Corrected answer relevancy | 0.7487 | 0.7236 |
| Factual correctness F1 | 0.4167 | 0.5120 |

These are mean evaluator metric values, not percentages of correct answers.
The two judges are compared on the same frozen inputs; they do not represent two
different versions of the target system. Separate abstention verdicts are 8/10
and 10/10. Comparative questions have the weakest factual correctness; numerical
requested-field checks find all/some/none matched for 3/4/3 of ten questions.

| System observation | Result |
| --- | --- |
| Baseline | 200/200 successful and parsed endpoint responses |
| Expected-source retrieval (per route) | Any 83/90; all 71/90; MRR 0.8809 |
| Targeted document probes | 107/120 expected hits, 37/40 distinct expected papers observed |
| Baseline median / p95 | Generation 1.025 / 2.142 s; retrieval 0.334 / 0.422 s |
| Functionality | 24 cases, 25 attempts; 16 HTTP200, 2 HTTP400, 6 HTTP502 |
| Repeatability | 44/90 exact generation answer matches; mean token Jaccard 0.8996 |
| Paraphrase | 5/30 exact matches; mean token Jaccard 0.5020 |
| Multilingual | Matched any-source hits English 18/18, Finnish 12/18, Persian 13/18 |
| Explicit source | Any-source hits 18 → 19 of 20; all-source hits 15 → 16 |
| Readiness | Conditional guarded UI prototype; not unrestricted factual production |

See the [root report and tables](../README.md#6-detailed-results) for all metric
subgroups and every system variant, [judge analysis](../docs/results/judge-evaluation-review.md)
for historical calibration and corrections, and [system synthesis](../docs/results/system-synthesis.md)
for aggregate provenance. Source-identifier matching is not semantic passage relevance.
Latency is observed historical request timing, not a controlled load test or SLA.

## 5. Generate and interpret visualizations

```bash
UV_OFFLINE=1 uv run --locked python -m literature_eval.evaluation_visualization
UV_OFFLINE=1 uv run --locked python -m literature_eval.evaluation_visualization --verify-only
```

Each stem below has a PNG for quick viewing and a PDF for high-quality rendering.

| Figure stem | Reading guide |
| --- | --- |
| 01_overall_metrics | Mean Ragas metric values and conditional bootstrap intervals |
| 02_metric_distributions | Distribution of observed per-question scores; not just means |
| 03_subgroup_heatmaps | Question-type and difficulty patterns across judges/metrics |
| 04_recall_correctness | Association between context recall and factual correctness |
| 05_metric_correlations | Relationships among metrics, not causal effects |
| 06_judge_agreement | Matched score comparisons and disagreement |
| 07_observed_latency | Request latency distributions, route comparison |
| 08_expected_source_robustness | Matched expected-source retrieval across wording/language variants |
| 09_wording_consistency | Exact answer and lexical/context overlap |
| 10_failure_diagnostics | Numerical, functionality and abstention diagnostics |

Open `results/private/integrated-analysis/figures/` in a file manager. On Linux,
`xdg-open results/private/integrated-analysis/figures/` is convenient.
The figure manifest verifies actual rendered bytes and chart-data provenance.
Visual inspection is separate. Conditional intervals use the fixed benchmark
and must not be interpreted as population confidence intervals.

## 6. Readable results and raw evidence in one directory

```bash
UV_OFFLINE=1 uv run --locked python scripts/export_evidence.py \
  --destination dist/evaluation-evidence --internal-preview
```

The destination must not exist and the source checkout must be clean. This produces
`results/evidence/` inside the export, plus `benchmark/`, `experiments/`,
`evaluation/` and `figures/`. Every raw response is traceable to a question,
route, record ID and trial. Use `--secrets-file .env` instead of
`--internal-preview` for the configured-value secret scan, if the original
environment is available. Neither option grants publication rights.

To verify regenerated analytical bytes independently of figures:

```bash
for module in evidence_consolidation metric_statistics integrated_analysis; do
  UV_OFFLINE=1 uv run --locked python -m "literature_eval.$module" --verify-export
done
```

## 7. Troubleshooting and output ownership

If results are absent, check that the commands were executed from the repository root
and that persistent generation, not only verify-only mode or CI, was used.
If an existing generated file conflicts with an approved artifact, preserve the
conflicting local output for investigation and use a clean separate checkout or
documented alternate destination. Do not edit frozen hashes to accept a mismatch.
Missing score values and N/A are not zero.

No original source material, credentials or local caches are required for reproduction.
Keep generated evidence private; the dataset and raw responses may contain paper excerpts.
All historical archives remain unchanged. See [reproduction guide](../docs/guides/reproduce.md)
and [archive catalog](../review/README.md).
