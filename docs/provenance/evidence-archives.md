# Immutable evidence archives

These snapshots are the original evidence store, not a phase-based navigation requirement.
The [experiment catalog](../experiments/README.md) maps descriptive names to every
dataset, request, response and evaluation archive.

Each manifest declares artifact names, exact byte counts, SHA-256 and ordered physical parts.
Larger JSONL files are split only for storage; reconstruct in manifest order without adding
newlines or changing encodings. `literature_eval.artifact_integrity.verify_snapshot` verifies
and reconstructs each artifact. Do not edit manifests or parts. Descriptive directory names resolve to the original immutable
identifiers used in the approval pins.

To materialize the full readable evidence tree, use
`uv run --locked python scripts/export_evidence.py --destination dist/evaluation-evidence --internal-preview`.
See [reproduction instructions](../guides/reproduce.md). These private records may contain
paper excerpts and model responses; no publication is authorized by the integrity checks.

## Historical identifier mapping

The original IDs appear inside archived manifests, raw records and serialized evidence links. They are retained for byte-level reproducibility. Use the actual directory listed here.

| Historical ID | Descriptive directory |
| --- | --- |
| `phase0.1` | [pre-analysis-audit](../../review/pre-analysis-audit/manifest.json) |
| `phase1.7` | [benchmark-validation](../../review/benchmark-validation/manifest.json) |
| `phase1.8` | [frozen-benchmark](../../review/frozen-benchmark/manifest.json) |
| `phase2.2` | [baseline-collection-intermediate](../../review/baseline-collection-intermediate/manifest.json) |
| `phase2.3` | [baseline-responses](../../review/baseline-responses/manifest.json) |
| `phase3.2` | [ragas-inputs](../../review/ragas-inputs/manifest.json) |
| `phase3.4` | [primary-judge-pilot](../../review/primary-judge-pilot/manifest.json) |
| `phase3.4.1.1` | [primary-judge-calibration](../../review/primary-judge-calibration/manifest.json) |
| `phase3.4.4` | [primary-judge-pilot-refined](../../review/primary-judge-pilot-refined/manifest.json) |
| `phase3.5` | [primary-judge-initial](../../review/primary-judge-initial/manifest.json) |
| `phase3.5.1` | [primary-judge-approved](../../review/primary-judge-approved/manifest.json) |
| `phase3.6` | [secondary-judge-initial](../../review/secondary-judge-initial/manifest.json) |
| `phase3.6.1` | [dual-judge-approved](../../review/dual-judge-approved/manifest.json) |
| `phase3.7` | [judge-analysis-initial](../../review/judge-analysis-initial/manifest.json) |
| `phase3.7.3.0` | [relevancy-sensitivity-initial](../../review/relevancy-sensitivity-initial/manifest.json) |
| `phase3.7.3.1` | [relevancy-sensitivity-corrected](../../review/relevancy-sensitivity-corrected/manifest.json) |
| `phase3.7.3.2` | [judge-analysis-revised](../../review/judge-analysis-revised/manifest.json) |
| `phase3.7.3.3` | [secondary-judge-calibration](../../review/secondary-judge-calibration/manifest.json) |
| `phase3.7.3.4` | [judge-analysis-final](../../review/judge-analysis-final/manifest.json) |
| `phase4.1` | [baseline-system-analysis](../../review/baseline-system-analysis/manifest.json) |
| `phase4.2.1` | [functionality-initial](../../review/functionality-initial/manifest.json) |
| `phase4.2.2` | [functionality-continuation](../../review/functionality-continuation/manifest.json) |
| `phase4.2.4` | [functionality-expanded](../../review/functionality-expanded/manifest.json) |
| `phase4.3` | [retrievability-filename-title](../../review/retrievability-filename-title/manifest.json) |
| `phase4.3.2` | [retrievability-metadata-topic](../../review/retrievability-metadata-topic/manifest.json) |
| `phase4.4.1` | [repeatability-initial](../../review/repeatability-initial/manifest.json) |
| `phase4.4.2` | [repeatability-corrected](../../review/repeatability-corrected/manifest.json) |
| `phase4.4.4` | [repeatability-expanded](../../review/repeatability-expanded/manifest.json) |
| `phase4.5` | [paraphrase-robustness](../../review/paraphrase-robustness/manifest.json) |
| `phase4.6` | [multilingual-robustness](../../review/multilingual-robustness/manifest.json) |
| `phase4.7` | [source-explicit-robustness](../../review/source-explicit-robustness/manifest.json) |
| `phase4.8` | [system-synthesis](../../review/system-synthesis/manifest.json) |
| `phase4.8.1` | [supplementary-system-synthesis](../../review/supplementary-system-synthesis/manifest.json) |
| `phase5.1` | [consolidated-evidence](../../review/consolidated-evidence/manifest.json) |
| `phase5.2.4` | [metric-statistics](../../review/metric-statistics/manifest.json) |
| `phase5.5.8` | [integrated-analysis](../../review/integrated-analysis/manifest.json) |
