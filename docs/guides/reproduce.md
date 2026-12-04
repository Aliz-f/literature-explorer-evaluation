# Reproduce the evaluation from a clean clone

## 1. Environment

Install Git and uv. Python 3.11 is pinned in `.python-version`; dependencies are locked in
`uv.lock`. Run from the repository root:

```bash
uv python install 3.11
uv sync --locked --python 3.11
export UV_OFFLINE=1
```

Installing dependencies can download packages. The study reproduction does not use either
service. Do not create a new lockfile or modify dependencies to reproduce the historical run.

## 2. Complete integrity and regression verification

```bash
bash scripts/verify_offline.sh
```

The script verifies the locked environment, Ruff, network-guarded tests, frozen input
fingerprints, canonical results, all 36 review snapshots (195 artifacts / 416 parts),
historical provenance, and fresh derivations of the 17 analysis artifacts. The standalone
evidence preview is independently checked using its own extracted source tree and evidence.
Expected original study counts: 100 questions, 1,113 canonical rows, 645 target attempts,
zero new API calls. CI runs the same entrypoint. Mocked outputs do not represent live calls.

## 3. Reproduce in individual steps

All these commands read the immutable evidence. Outputs are under ignored local directories;
existing conflicting approved output bytes are rejected.

| Step | Command | Output |
| --- | --- | --- |
| Freeze integrity | `uv run --locked python scripts/analyze_judge_results.py --verify-freeze --output results/private/freeze-check.json` | Historical score/input verification |
| Canonical scores | `uv run --locked python scripts/build_canonical_results.py --output results/private/canonical` | Per-question metric records |
| Baseline API diagnostics | `uv run --locked python -m literature_eval.system_analysis` | Baseline latency, source matches and context comparison |
| System experiment synthesis | `uv run --locked python -m literature_eval.system_experiment_synthesis` | Experiment accounting |
| Supplementary system synthesis | `uv run --locked python -m literature_eval.system_robustness_analysis` | Robustness, error and source diagnostics |
| Consolidate evidence | `uv run --locked python -m literature_eval.evidence_consolidation` | Linked tables |
| Statistics | `uv run --locked python -m literature_eval.metric_statistics` | Overall, subgroup, paired judge statistics |
| Final analysis | `uv run --locked python -m literature_eval.integrated_analysis` | System analysis, selected cases, readiness, chart data |
| Figures | `uv run --locked python -m literature_eval.evaluation_visualization` | Ten PNG/PDF figure pairs |

For exact byte comparison of the three derived exports:

```bash
for module in evidence_consolidation metric_statistics integrated_analysis; do
  uv run --locked python -m literature_eval.$module --verify-export
done
uv run --locked python -m literature_eval.evaluation_visualization --verify-only
```

Figure binary hashes depend on the rendering environment. The manifest checks the local
rendered bytes against the exact chart-data fingerprint. Visual inspection is separate.

## 4. Browse reconstructed evidence

```bash
uv run --locked python scripts/export_evidence.py \
  --destination dist/evaluation-evidence --internal-preview
```

The directory must not exist; the source checkout must have no tracked modifications.
The export creates named experiment folders with exact raw records, normalized responses,
request inputs and summaries, the complete benchmark and canonical scores, and the original
snapshot dependency closure. Only research evidence and reproducibility code are included.

To verify from the exported tree (after its own dependency installation):

```bash
cd dist/evaluation-evidence
uv sync --locked --python 3.11
UV_OFFLINE=1 uv run --locked python scripts/verify_evidence.py
```

For a local exact-value secret audit, run the exporter from the original repository with
`--secrets-file .env` in place of `--internal-preview`. The real credential values never
belong in commands, logs or exported files. The pattern scan and exact-match scan are not
a comprehensive confidentiality or copyright clearance. Keep output private.

## 5. Original pipeline or new experiment?

The complete historical experiment is already measured. The [experimental pipeline](experimental-pipeline.md)
documents the original construction and live runner interfaces. Rebuilding the original dataset
from the source corpus or rerunning the judges is not necessary to reproduce the results and
cannot be guaranteed bit-identical. New live work requires authorization and distinct inputs,
protocol and request accounting. Do not initialize a new ledger to bypass the existing budget.
