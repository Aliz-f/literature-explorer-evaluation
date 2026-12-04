# Evaluation command-line tools

All commands are run from the repository root with the locked Python 3.11 environment.
See the [reproduction guide](../docs/guides/reproduce.md) for complete instructions.

| Tool | Purpose |
| --- | --- |
| `verify_offline.sh` | Full CI-equivalent offline verification |
| `export_evidence.py` | Reconstruct descriptive experiment directories, benchmark, evaluation data and charts |
| `verify_evidence.py` | Verify a materialized evidence export without live calls |
| `build_canonical_results.py` | Reconstruct approved per-question score rows |
| `analyze_judge_results.py` | Check frozen judge results and their input fingerprints |
| `restore_frozen_artifacts.py` | Verify and restore exact approved files into a separate destination |
| `verify_historical_provenance.py`, `verify_baseline_integrity.py` | Check immutable provenance and baseline integrity |
| `run_offline_tests.py` | Run regression suite with outbound connection guard |

Use descriptive snapshot names with `restore_frozen_artifacts.py --snapshot frozen-benchmark`.
The archive exporter accepts `--snapshot frozen-benchmark` (historical examples only),
and archive approval accepts `--archive multilingual-robustness`. Legacy numeric arguments
remain supported solely for compatibility.

Original data-generation, validation, calibration, correction and archive utilities remain for
historical reproducibility; they are not required to reproduce completed numerical findings.
See the [experimental pipeline](../docs/guides/experimental-pipeline.md) before any new work.
Do not replay completed live experiments or reset historical request accounting.
