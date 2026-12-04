# LiteratureExplorer Evaluation

Reproducible black-box evaluation of a scientific-literature retrieval-augmented generation
(RAG) system. The project separates retrieval quality, answer quality and observable API
behavior, combines Ragas with two LLM judges, and provides an auditable benchmark and cached
response evidence.

[![Offline verification](https://github.com/Aliz-f/literature-explorer-evaluation/actions/workflows/offline-verify.yml/badge.svg?branch=main)](https://github.com/Aliz-f/literature-explorer-evaluation/actions/workflows/offline-verify.yml)

## Overview

| Benchmark | Evaluation | System evidence |
| --- | --- | --- |
| 100 questions; 90 answerable | Five standard Ragas metrics; two judges | 645 historical target attempts |
| 40 selected papers; 28 categories | 1,113 canonical score rows | Seven live experiment groups |
| Six question types; three difficulty levels | Calibration and matched judge agreement | 13 evidence-linked diagnostic cases |

**Principal finding:** LiteratureExplorer is suitable for a guarded UI prototype, not
unrestricted factual production use. Ordinary requests succeeded, but factual correctness,
passage coverage, numerical completeness, multilingual robustness and input handling require
improvement. This is a fixed-benchmark assessment, not a production certification.

## Start here

| Resource | Contents |
| --- | --- |
| [Scientific evaluation report](docs/results/evaluation-report.md) | Methodology, quantitative results, failure cases, limitations and recommendations |
| [Documentation index](docs/README.md) | Organized methods, experiment protocols, evidence and provenance |
| [Reproduction guide](docs/guides/reproduce.md) | From an empty clone to verified analysis and figures |
| [Experimental pipeline](docs/guides/experimental-pipeline.md) | How the original benchmark, collection and evaluation were constructed; prerequisites for a new study |
| [Evidence catalog](docs/experiments/README.md) | Locate every question set, raw response, protocol, normalized result and score |
| [Operating constraints](docs/guides/operating-constraints.md) | Confidentiality, bounded requests, safe reuse and limitations |

## Quick start — reproduce everything offline

Python 3.11, Git and [uv](https://docs.astral.sh/uv/getting-started/installation/) are required.
Clone the authorized repository, then run:

```bash
git clone https://github.com/Aliz-f/literature-explorer-evaluation.git
cd literature-explorer-evaluation
uv python install 3.11
uv sync --locked --python 3.11

# All regression tests, frozen input checks, archive hashes, and reproducible analysis
bash scripts/verify_offline.sh

# Regenerate all tables and figures from approved cached evidence
export UV_OFFLINE=1
uv run --locked python -m literature_eval.evidence_consolidation
uv run --locked python -m literature_eval.metric_statistics
uv run --locked python -m literature_eval.integrated_analysis
uv run --locked python -m literature_eval.evaluation_visualization

# Build a readable evidence directory with experiment names instead of archive IDs
uv run --locked python scripts/export_evidence.py --destination dist/evaluation-evidence --internal-preview
```

Dependency installation may access registries; the evaluation above makes no new target, judge
or embedding requests. No API credentials, source-paper ZIP, or local historical cache are
needed to reproduce the frozen analysis. An internal preview is private and is not a
publication clearance. For a configured secret scan, use `--secrets-file .env` instead of
`--internal-preview`. See the [reproduction guide](docs/guides/reproduce.md) for precise
commands, expected outputs, integrity checks and original experiment prerequisites.

## Results at a glance

### RAG outputs

| Metric (90 answerable questions per judge) | GPT OSS 120B | Gemma4 26B MoE |
| --- | ---: | ---: |
| Context precision | 0.6475 | 0.5314 |
| Context recall | 0.6519 | 0.6705 |
| Faithfulness | 0.7292 | 0.8155 |
| Answer relevancy (corrected) | 0.7487 | 0.7236 |
| Factual correctness F1 | 0.4167 | 0.5120 |

These are mean metric scores, not percentages of correct answers. Comparative questions
perform worst under both judges (0.1775/0.3060). Paper-specific questions perform better
(0.6000/0.6460). Separate structured abstention results are 8/10 and 10/10.

### System behavior

| Indicator | Result |
| --- | --- |
| Baseline success | 200/200 requests across generation and retrieval |
| Expected source retrieval | Any: 83/90; all: 71/90 per route; MRR 0.8809 |
| Targeted document probes | 107/120 hits; 37/40 distinct expected papers observed |
| Generation latency | Median 1.025 s; Q1–Q3 0.781–1.327; p95 2.142 |
| Retrieval latency | Median 0.334 s; Q1–Q3 0.293–0.370; p95 0.422 |
| Functionality | 24 cases, 25 attempts; 16 HTTP200, 2 HTTP400, 6 HTTP502 |
| Numerical field diagnostic | All/some/none matched: 3/4/3 of ten |
| Matched multilingual retrieval | English 18/18; Finnish 12/18; Persian 13/18 |

Source identifier matches are not semantic passage relevance. Observed timings are not
controlled load measurements or an SLA. The [full scientific report](docs/results/evaluation-report.md)
contains the complete interpretation and detailed findings.

## Method in brief

The target uses Titan Text Embeddings v2 and Amazon Nova Lite v1:0. Its two routes expose
independent retrieval and retrieval plus generation. The dataset was constructed and
frozen before collecting target answers, using AI-assisted source-based question generation
and validation, explicit reference claims and page provenance. Ragas 0.4.4 evaluates
retrieval context precision/recall, faithfulness, relevancy and factual correctness.
Two separate Lehmus AI judges score the same frozen benchmark; unanswerable items receive
separate structured assessments. The experiment suite includes edge inputs, document
retrievability, repeatability, paraphrases, Finnish/Persian queries and explicit source naming.

```mermaid
flowchart LR
  A[Source corpus] --> B[Validated benchmark]
  B --> C[Independent retrieval]
  B --> D[Retrieval plus generation]
  C --> E[Cached responses]
  D --> E
  E --> F[Ragas and two judges]
  E --> G[Black-box diagnostics]
  F --> H[Canonical evidence]
  G --> H
  H --> I[Statistics and figures]
  I --> J[Readiness findings]
```

## Workflow and naming

The evaluation follows five named workstreams: benchmark development, baseline response
collection, Ragas evaluation, black-box system experiments, and integrated analysis.
Every experiment archive has a descriptive directory name. For example, `review/frozen-benchmark/`,
`review/baseline-responses/`, `review/multilingual-robustness/`, `review/metric-statistics/` and
`review/integrated-analysis/` contain the original verified evidence. The
[historical identifier mapping](docs/provenance/evidence-archives.md) resolves older references
inside immutable records.

## Repository organization

```text
docs/
  guides/          Setup, reproduction, operating constraints
  methodology/     Dataset construction and evaluation protocols
  experiments/     Experiment catalog and detailed protocols/results
  results/         Scientific report and supporting analysis
  provenance/      Technical verification and historical integrity records
  *.json           Immutable configuration/protocol/freeze pins
src/literature_eval/   Evaluation implementation
scripts/              Offline verification and evidence export
tests/                Network-guarded regression tests
schemas/              Dataset and validation schemas
prompts/              Versioned evaluation prompts
review/               Immutable content-addressed evidence snapshots
dist/                 Generated readable evidence export (ignored)
data/private/         Local private inputs (ignored)
results/private/      Local derived analysis and figures (ignored)
```

Archive directories, Python modules, commands and protocol files use descriptive names.
The original numerical identifiers remain only in immutable evidence and compatibility metadata. Original source documents, credentials and local caches are not tracked.

## Responsible use and provenance

The working repository is private because its evidence includes scientific paper excerpts,
reference answers and raw model responses. Do not publish the working history or generated
evidence without an explicit confidentiality and source-rights review. API URLs and keys
belong only in local environment variables. The completed study used bounded concurrency,
cached results and a persistent request ledger; do not reset it or repeat historical live
calls. A new experiment needs its own approved dataset, budget, identity and provenance.

The original evaluation implementation and immutable results are preserved. AI-assisted
question generation, validation and evaluation are documented as methodological facts;
the scores are not independent human ground truth. See [provenance](docs/provenance/README.md).
