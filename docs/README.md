# Documentation

## Getting started

- [Reproduction guide](guides/reproduce.md) — clean clone, installation, analysis, figure generation and verification
- [Experimental pipeline](guides/experimental-pipeline.md) — original steps from corpus to analysis
- [Operating constraints](guides/operating-constraints.md) — safe use, confidentiality and frozen evidence

## Methodology

- [Corpus preparation](methodology/corpus-preparation.md) — inventory, catalog reconciliation, content validation and sampling
- [Question design](methodology/question-design.md)
- [Question generation](methodology/question-generation.md)
- [Benchmark validation](methodology/benchmark-validation.md)
- [Benchmark freeze](methodology/benchmark-freeze.md)
- [Response collection](methodology/response-collection.md)
- [Ragas evaluation](methodology/ragas-evaluation.md)

## Experiments and data

- [Experiment catalog](experiments/README.md) — exact questions, raw responses, protocols, normalized data and observations
- [Evidence export README](guides/evidence-export.md) — readable local folder layout
- [Immutable snapshots](provenance/evidence-archives.md) — archive format and reconstruction

## Results

- [Scientific evaluation report](results/evaluation-report.md)
- [Judge evaluation review](results/judge-evaluation-review.md)
- [System synthesis](results/system-synthesis.md)

## Provenance

- [Integrity and historical record](provenance/README.md)
- [System verification](provenance/system-verification.md)
- [Analysis verification](provenance/analysis-verification.md)
- [System experiment history](provenance/system-experiment-history.md)
- [Analysis workflow](provenance/analysis-workflow.md)
- [Pre-analysis audit](provenance/pre-analysis-audit.md)

JSON files at the root of docs/ retain their exact historical paths and fingerprints because
evaluation code validates these protocol and approval identities. Do not rename or edit them.
