# Source code: LiteratureExplorer evaluation implementation

[Project home](../README.md) · [Detailed package reference](literature_eval/README.md) · [Scripts](../scripts/README.md) · [Tests](../tests/README.md)

## Purpose and package structure

The source directory contains the Python implementation of the evaluation pipeline.
It does not contain the LiteratureExplorer server, vector database, target model weights
or hidden generation prompts. The system under test is accessed only through authorized
retrieval and generation API endpoints. The implementation separates local data
preparation, bounded live collection/evaluation, immutable evidence verification and
offline statistical analysis.

```text
src/
├── README.md
└── literature_eval/
    ├── README.md               # Every module, input/output and execution mode
    ├── __init__.py
    ├── document_*.py           # Inventory, validation, sampling
    ├── catalog_analysis.py
    ├── question_*.py           # Design and generation
    ├── evidence_preparation.py
    ├── candidate_validation.py
    ├── dataset_*.py            # Validation and finalization
    ├── config.py
    ├── rag_client.py
    ├── lehmus_client.py
    ├── rag_collection.py
    ├── ragas_evaluation.py
    ├── canonical_results.py
    ├── system_*.py             # Black-box diagnostics and experiments
    ├── artifact_integrity.py
    ├── archive_approval.py
    ├── historical_paths.py
    ├── baseline_integrity_audit.py
    ├── evidence_layout.py
    ├── evidence_consolidation.py
    ├── metric_statistics.py
    ├── integrated_analysis.py
    └── evaluation_visualization.py
```

The package is installed through the src layout declared in
[pyproject.toml](../pyproject.toml) with Hatchling and Python 3.11.
The exact dependency versions are governed by [uv.lock](../uv.lock), not by
unconstrained pip installs. The detailed implementation catalog is in
[literature_eval/README.md](literature_eval/README.md).

## Architecture and data boundaries

```mermaid
flowchart TD
  A[Local PDFs and article catalog] --> B[Corpus and benchmark modules]
  B --> C[Frozen question-only requests]
  C --> D[Target client and collector]
  D --> E[Approved cached raw and normalized responses]
  B --> F[Frozen reference and source evidence]
  E --> G[Ragas and evaluator transport]
  F --> G
  C --> H[System experiment runners]
  H --> I[Additional approved cached responses]
  G --> J[Canonical score reconstruction]
  E --> K[Offline evidence consolidation]
  I --> K
  J --> K
  K --> L[Statistics and integrated analysis]
  L --> M[Figures and readiness evidence]
```

| Layer | Responsibility |
| --- | --- |
| Data preparation | Local PDF extraction, catalog matching, exact content identity, seeded coverage sample |
| Benchmark | Planned question specifications, source-grounded candidate generation, structural/semantic checks and deterministic freeze |
| Transport | Validated local configuration, exact request identity, bounded concurrency/retries, persistent journals and cache |
| Evaluation | Separate independent retrieval and generation contexts, Ragas 0.4.4, primary/secondary judges and structured abstention |
| Black-box experiments | Fixed cohorts, paired comparisons, errors, expected sources and observed latency |
| Evidence integrity | Manifest/hash verification, historical identity resolution, safe restoration and approval pins |
| Analysis and visualization | Canonical scores, descriptive statistics, case diagnostics, readiness and deterministic chart data |

Inputs under `data/private/` are working data, not a second source of approved truth.
The completed-study analysis reads verified archived evidence. Derived output goes
under ignored `results/private/` or the explicit readable export destination.
References and supporting evidence never go to the target API as question payloads.

## How to run the package

From the repository root:

```bash
uv python install 3.11
uv sync --locked --python 3.11
bash scripts/verify_offline.sh

# Regenerate the completed analysis, no target or judge calls
export UV_OFFLINE=1
uv run --locked python -m literature_eval.system_analysis
uv run --locked python -m literature_eval.system_experiment_synthesis
uv run --locked python -m literature_eval.system_robustness_analysis
uv run --locked python -m literature_eval.evidence_consolidation
uv run --locked python -m literature_eval.metric_statistics
uv run --locked python -m literature_eval.integrated_analysis
uv run --locked python -m literature_eval.evaluation_visualization
```

See [results](../results/README.md) for exact generated output paths. The original source
workflow is documented in [data](../data/README.md) and
[experimental pipeline](../docs/guides/experimental-pipeline.md). Live runners require
authorized service configuration, appropriate local inputs, approved trial identities
and request budgets. Do not replay the completed experiments or reset the ledger.
UV_OFFLINE governs package resolution, not arbitrary application network activity.

## Engineering principles

The source preserves explicit record identity and provenance, does not infer unavailable
metadata, retains failed and not-applicable observations, and rejects conflicting
approved bytes. Historical identifiers are compatible with named archive paths;
serialized evidence is not rewritten merely to improve naming. Network operations
are separated from offline computation, and tests use synthetic fixtures, mocks
and verified frozen records.

When extending the package, identify which layer owns the change, add regression
coverage, preserve frozen inputs, document new output contracts and use a separate
experiment protocol for fresh measurements. See the [complete package reference](literature_eval/README.md)
and [testing guide](../tests/README.md).
