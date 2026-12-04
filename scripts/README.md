# Scripts: operational, reproduction and historical research utilities

[Project home](../README.md) · [Reproduction guide](../docs/guides/reproduce.md) · [Implementation](../src/README.md) · [Archive catalog](../review/README.md)

## Purpose

This directory contains executable entry points that orchestrate package functionality,
verify frozen data, reconstruct evidence, run calibration or apply documented historical
benchmark corrections. Scientific and transport logic belongs in `src/literature_eval/`;
scripts expose workflow-specific operations. Some are general offline utilities and
others deliberately preserve the exact historical procedure. Do not execute every script
in sequence: correction and live-measurement scripts have different prerequisites and
can alter local working data or consume service budget.

Run commands from the original repository root unless explicitly instructed otherwise.

```bash
uv python install 3.11
uv sync --locked --python 3.11
bash scripts/verify_offline.sh
```

Dependency installation may access registries. The completed-study analysis requires
no source PDFs, spreadsheet or service credentials. After installation, set UV_OFFLINE=1
to prevent uv package downloads during reproduction. This variable controls uv, not all
possible application network calls; use the documented offline entry points.

## 1. Everyday offline tools

| File | Inputs and operation | Output / why needed |
| --- | --- | --- |
| [verify_offline.sh](verify_offline.sh) | Locked Python environment, tracked source, frozen archives; orchestrates the entire CI-equivalent verification | Lint/format, all tests, naming/link checks, all archive bytes, regenerated analysis and independently verified export; temporary files cleaned up |
| [run_offline_tests.py](run_offline_tests.py) | unittest discovery of tests/ with IPv4/IPv6 connection methods blocked | Regression report, nonzero exit on failure; no service credentials required |
| [verify_repository_layout.py](verify_repository_layout.py) | Named archive mapping and Markdown paths | Directory README presence, exact archive root layout, no numbered active filenames, relative documentation link checks |
| [analyze_judge_results.py](analyze_judge_results.py) | Approved benchmark, baseline and judge snapshots | Historical paired analysis, score applicability, input fingerprints and optional freeze verification |
| [verify_baseline_integrity.py](verify_baseline_integrity.py) | Frozen benchmark, request/response and canonical records | Baseline consistency audit; optional JSON report |
| [build_canonical_results.py](build_canonical_results.py) | Approved judge records and correction lineage | Canonical per-question JSONL/CSV and manifest, with explicit status and applicability |
| [verify_historical_provenance.py](verify_historical_provenance.py) | Supplementary historical provenance pins and archives | Verifies the additional benchmark/intermediate collection evidence without changing the judge freeze |
| [restore_frozen_artifacts.py](restore_frozen_artifacts.py) | Named snapshot manifest and ordered parts | Verified, complete logical files in a dedicated destination; verify-only supported |
| [export_evidence.py](export_evidence.py) | Clean committed checkout and approved evidence dependency closure | Readable benchmark, requests/raw responses, normalized outputs, canonical scores, 17 analysis artifacts, 20 figures and package manifest |
| [verify_evidence.py](verify_evidence.py) | Materialized standalone evidence directory | Checks every staged file and recomputes frozen analytical evidence under a network guard |

### Full verification

```bash
bash scripts/verify_offline.sh
```

The shell script runs locked sync, Ruff lint/format, repository-layout checks, guarded
unittest discovery, freeze and baseline verification, canonical reconstruction, selected
restoration in verify-only mode, supplemental provenance verification, strict checking
of all 36 archive directories and fresh derivation of 17 analytical artifacts.
The root archive README is documentation, not an archive; unexpected other root entries
are rejected. The exporter then constructs a temporary standalone evidence tree and
independently verifies it. The temporary directory is removed at exit.

Expected historical counts: 100 questions, 1,113 canonical score rows, 645 target
attempts, 36 archives, 195 logical artifacts, 416 physical parts, 17 derived artifacts
and 20 figure binaries. There are zero new target, judge or embedding requests during
the supported reproduction. This verifies consistency, not independent human grading.

### Inspect or restore selected evidence

```bash
export UV_OFFLINE=1
uv run --locked python scripts/analyze_judge_results.py --verify-freeze \
  --output results/private/freeze-check.json
uv run --locked python scripts/verify_baseline_integrity.py \
  --output results/private/baseline-integrity.json
uv run --locked python scripts/build_canonical_results.py \
  --output results/private/canonical
uv run --locked python scripts/verify_historical_provenance.py
uv run --locked python scripts/restore_frozen_artifacts.py \
  --snapshot frozen-benchmark --snapshot baseline-responses \
  --destination dist/restored-evidence
```

Restore supports repeatable `--snapshot`, alternate `--review`, `--verify-only`
and `--report` for JSON reporting. With no explicit snapshot it selects a defined
subset, not every archive. Use the named directory identity. Full logical files
are reconstructed from verified byte parts; conflicts and unsafe paths are rejected.
Do not restore into tracked archive directories or overwrite local original inputs.

### Export a self-contained research evidence directory

```bash
UV_OFFLINE=1 uv run --locked python scripts/export_evidence.py \
  --destination dist/evaluation-evidence --internal-preview
cd dist/evaluation-evidence
uv sync --locked --python 3.11
UV_OFFLINE=1 uv run --locked python scripts/verify_evidence.py
cd ../..
```

The exporter requires a clean committed source checkout and a new destination. It
copies required source modules, schema/protocol files, prompt templates and 33
dependency snapshots; full repository documentation is not duplicated into the export.
The exported README is the specialized evidence guide. The independent verification
script is intended to execute from the materialized package, not the original root.

If configured credentials are available, use `--secrets-file .env` instead of
`--internal-preview` for an exact-value scan. The scan covers text and encoded
response bodies, not comprehensive publication rights. Preserve the private status
of the original repository and generated evidence.

## 2. Historical benchmark construction and correction utilities

These scripts are retained to document actual benchmark provenance. They are **not**
needed for offline reproduction or a generic new dataset. Several use fixed case
IDs and expected original input fingerprints, write local candidate copies and
require prior approved reviews. Inspect their source and methodology before use.

| File | Required local context | Role / output |
| --- | --- | --- |
| [apply_benchmark_corrections.py](apply_benchmark_corrections.py) | Reviewed candidate copy and extracted source text | Applies specific documented historical question/reference/evidence revisions; records changes and investigations |
| [record_numerical_pdf_reviews.py](record_numerical_pdf_reviews.py) | Matching original candidate/evidence records and the historical rendered-page review decisions | Writes numerical PDF-review decision records; does not itself constitute fresh visual inspection |
| [review_unanswerable_questions.py](review_unanswerable_questions.py) | Candidate copy, revised specifications, validated manifest and full extracted text | Refreshes wording-specific corpus investigations and updates local candidate/review evidence without API calls |
| [finalize_benchmark_provenance.py](finalize_benchmark_provenance.py) | Immutable pre-revision copy, source text and reviewed candidate copy | Finalizes the historical correction ledger and evidence linkage |
| [write_benchmark_revalidation_plan.py](write_benchmark_revalidation_plan.py) | Candidate changes, validation outcomes/issues, configuration and journal | Produces the no-network semantic revalidation handoff for changed/unresolved questions |

See [benchmark validation methodology](../docs/methodology/benchmark-validation.md) and
[benchmark freeze](../docs/methodology/benchmark-freeze.md). Preserve previous candidate
copies and provenance. Do not apply these fixed corrections blindly to a new corpus.
The finalizer only freezes records after all required acceptance gates are satisfied.

## 3. Model calibration and sensitivity analysis

These scripts preserve the evaluation methodology. Calibration can be inspected offline;
live execution uses the authorized Lehmus service, may consume judge/embedding budget,
and is unnecessary for reproducing the approved scores.

| File | Purpose | Safe inspection |
| --- | --- | --- |
| [calibrate_ragas_methodology.py](calibrate_ragas_methodology.py) | Fixed synthetic primary calibration of direct relevancy, standard relevancy behavior and structured abstention | No flags prints the plan; live requires --live |
| [calibrate_secondary_judge.py](calibrate_secondary_judge.py) | Complementary secondary synthetic fixtures for metric behavior and abstention | No flags is offline plan; live requires --live |
| [recheck_answer_relevancy.py](recheck_answer_relevancy.py) | Corrected reverse-generation sampling with distinct occurrence slots, independent result/configuration identity and preserved original scores | Requires --judge and explicit --dry-run to avoid live execution; original local inputs must be available |

```bash
UV_OFFLINE=1 uv run --locked python scripts/calibrate_ragas_methodology.py
UV_OFFLINE=1 uv run --locked python scripts/calibrate_secondary_judge.py
# Inspect flags without loading historical local inputs:
uv run --locked python scripts/recheck_answer_relevancy.py --help
# With the required approved prepared inputs restored in a separate workspace:
# uv run --locked python scripts/recheck_answer_relevancy.py --judge primary --dry-run
```

The primary and secondary fixed calibration suites have different expectations and
cannot be used as a judge ranking. Corrected sampling uses distinct reverse requests,
not guaranteed independent statistical samples. Consult
[judge evaluation review](../docs/results/judge-evaluation-review.md) and
[Ragas methodology](../docs/methodology/ragas-evaluation.md) for historical results.

## 4. Archive approval, accounting and local security audit

| File | Why it exists | Important constraint |
| --- | --- | --- |
| [export_review_artifacts.py](export_review_artifacts.py) | Creates selected private review snapshots from approved local artifacts, with ordered parts, hashes and sanitization | Historical preset or explicit --file selection; never run against an existing approved snapshot to replace evidence |
| [initialize_target_budget.py](initialize_target_budget.py) | Historical initialization/verification of persistent target ledger from approved 200-attempt journal | Not a way to reset the completed 645-attempt ledger; historical command only |
| [inspect_credentials.py](inspect_credentials.py) | Redacted local audit of configured secret values, tracked files, decoded response bodies and Git history | Requires actual local configuration for meaningful exact-value inspection; does not scan all ignored private files or establish rights clearance |
| [build_integrity_summary.py](build_integrity_summary.py) | Historical baseline/pre-analysis machine-readable audit | Requires local ledger, Git provenance, credential review and actual test count; its historical summary is not a generic current CI report |

The archive exporter accepts `--snapshot` for descriptive names; legacy numeric
arguments are compatibility-only. Explicit archive approval is implemented by
[archive_approval.py](../src/literature_eval/archive_approval.py). It has distinct
inspect/approve modes and checks the expected manifest hash. The existing approved
pins must not be changed to resolve a failing check.

Examples for inspecting available flags:

```bash
uv run --locked python scripts/export_review_artifacts.py --help
uv run --locked python scripts/initialize_target_budget.py --help
uv run --locked python -m literature_eval.archive_approval --help
```

For the authorized local credential audit:

```bash
uv run --locked python scripts/inspect_credentials.py \
  --output results/private/credential-audit.json
```

Do not print or share secret values, private service URLs or unredacted logs.
A clean automated scan is not evidence that publication is authorized.

## 5. Script versus module responsibilities

Use package modules for the main data and analysis pipeline. For example:

```bash
UV_OFFLINE=1 uv run --locked python -m literature_eval.evidence_consolidation
UV_OFFLINE=1 uv run --locked python -m literature_eval.metric_statistics
UV_OFFLINE=1 uv run --locked python -m literature_eval.integrated_analysis
UV_OFFLINE=1 uv run --locked python -m literature_eval.evaluation_visualization
```

The [implementation README](../src/literature_eval/README.md) lists all modules,
their dependency roles and execution modes. A failed gate should be investigated,
not bypassed by resetting budgets, editing input hashes, dropping failures or
converting null scores to zero. Historical API runners are not the same as offline
reproduction utilities.

## 6. Adding or changing utilities

Keep execution explicit and separate from imports. Default to non-network operation
when practical; require explicit live authorization flags. Use locked dependencies,
bounded retries, provenance fingerprints, atomic writes and separate output identities.
Preserve existing immutable archives and give new empirical studies distinct identities.
Add appropriate regression tests, then run `bash scripts/verify_offline.sh`.
Use the documentation layout checker to keep this directory guide and links consistent.
