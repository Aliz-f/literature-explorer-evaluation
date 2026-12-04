# Documentation: research design, protocols, evidence and interpretation

[Project home](../README.md) · [Data](../data/README.md) · [Results](../results/README.md) · [Archive catalog](../review/README.md)

## Purpose and reading order

This directory explains the scientific and engineering rationale of the evaluation.
The root README is the self-contained overview; these documents supply the detailed
protocols, observed outcomes, corrections, provenance and executable instructions.
Markdown is explanatory material. Root JSON files are machine-consumed frozen protocols
and approval pins, not optional documentation or mutable settings.

| Reader's goal | Start here | Continue with |
| --- | --- | --- |
| Understand the study | [Scientific evaluation report](results/evaluation-report.md) | [Benchmark](methodology/benchmark-freeze.md), [metrics](methodology/ragas-evaluation.md) |
| Reproduce all results | [Reproduction guide](guides/reproduce.md) | [Evidence export](guides/evidence-export.md), [results directory](../results/README.md) |
| Reconstruct source-to-benchmark workflow | [Experimental pipeline](guides/experimental-pipeline.md) | All methodology documents in dependency order |
| Inspect a particular test question or raw response | [Experiment catalog](experiments/README.md) | [Archive catalog](../review/README.md) |
| Modify or extend the software | [Implementation map](../src/README.md) | [Scripts](../scripts/README.md), [tests](../tests/README.md) |
| Audit scientific claims and provenance | [Provenance index](provenance/README.md) | Frozen manifests, correction records and final statistics |

## Organization

```text
docs/
├── guides/         # Installation, offline reproduction, original pipeline, operating constraints
├── methodology/    # Source preparation → benchmark → collection → metric policy
├── experiments/    # Test protocols, continuation/correction records, measured results
├── results/        # Scientific report, judge audit, system synthesis
├── provenance/     # Immutable identities, integrity and historical verification
└── *.json          # Exact experiment designs, evidence pins and freeze contracts
```

## 1. Guides: executable entry points

| File | Why it exists and what it covers |
| --- | --- |
| [reproduce.md](guides/reproduce.md) | Verified clean-clone offline workflow, locked dependencies, every analysis command, byte verification, figures and export |
| [experimental-pipeline.md](guides/experimental-pipeline.md) | Original source PDF/catalog preparation, question generation, validation, collection and metric runner interfaces; distinguishes new authorized work from cached reproduction |
| [evidence-export.md](guides/evidence-export.md) | Standalone README copied into the generated evidence package; documents its independent verifier and files |
| [operating-constraints.md](guides/operating-constraints.md) | Service authorization, private input handling, bounded requests, confidentiality and frozen-result restrictions |

## 2. Methodology: dependency order

| Document | Inputs / scientific role | Downstream evidence |
| --- | --- | --- |
| [corpus-preparation.md](methodology/corpus-preparation.md) | PDFs and catalog; exact duplicate detection, title/ID reconciliation, page extraction, eligibility and deterministic sampling | Validated content manifest and 40-paper sample |
| [question-design.md](methodology/question-design.md) | Sample and extracted text; fixed type/difficulty quotas and source relationships before generation | Planned specifications |
| [question-generation.md](methodology/question-generation.md) | Specifications and bounded source evidence; AI-assisted candidates, claim links, screening, repair and corpus search | Candidate records and request provenance |
| [benchmark-validation.md](methodology/benchmark-validation.md) | Independent validation of claims, question quality, numerical evidence and answerability; corrections and exceptions | Reviewed candidate copy and validation results |
| [benchmark-freeze.md](methodology/benchmark-freeze.md) | Deterministic approval gate; exact dataset/requests, references and applicability | Frozen 100-question set |
| [response-collection.md](methodology/response-collection.md) | Frozen questions only; two authorized routes, cache, persistent budget, parsing and response provenance | 200 baseline HTTP attempts and normalized records |
| [ragas-evaluation.md](methodology/ragas-evaluation.md) | Frozen responses and references; Ragas 0.4.4, context routing, primary/secondary judges, calibration, retries, corrected relevancy | Approved scores and conditional abstention evidence |

The design separates source evidence from observed target contexts, target responses from
judge assessments, and answerable metrics from unanswerable expectations. The methodology
does not claim independently human-graded ground truth or access to hidden target internals.

## 3. Experiment protocols and reviews

[Experiment catalog](experiments/README.md) links every cohort to raw archives and readable
exports. Read the protocol first, then its review and any corrections. Historical partial
runs are preserved, not repeated or counted twice.

| Experiment | Protocol files | Results/review files |
| --- | --- | --- |
| Functionality (12 inputs, 24 endpoint cases, 25 attempts) | [functionality](experiments/functionality.md), [continuation](experiments/functionality-continuation.md), [expansion](experiments/functionality-expansion.md) | [combined review](experiments/functionality-review.md), [expanded review](experiments/functionality-expansion-review.md) |
| Retrievability (40 papers × 3 strategies) | [filename/title](experiments/retrievability.md), [metadata/topic](experiments/retrievability-expansion.md) | [initial review](experiments/retrievability-review.md), [combined review](experiments/retrievability-expansion-review.md) |
| Repeatability (30 questions, two fresh trials per route) | [consistency](experiments/consistency.md), [correction](experiments/consistency-correction.md), [expansion](experiments/consistency-expansion.md) | [review](experiments/consistency-review.md) |
| Paraphrase (30 questions) | [paraphrase](experiments/paraphrase.md) | [review](experiments/paraphrase-review.md) |
| Multilingual (20 questions, Finnish/Persian) | [multilingual](experiments/multilingual.md) | [review](experiments/multilingual-review.md) |
| Explicit source (20 questions) | [source-explicit](experiments/source-explicit.md) | [review](experiments/source-explicit-review.md) |

Each experiment explains design and denominators, actual vs planned observations, how
request identities are preserved, and what the results do or do not establish. Exact
payloads belong to the raw attempt records; protocol text alone does not prove execution.

## 4. Scientific results

| File | Purpose |
| --- | --- |
| [evaluation-report.md](results/evaluation-report.md) | Overall study design, five metric means, source retrieval, system performance, robustness, failure examples, limitations and conditional UI readiness |
| [judge-evaluation-review.md](results/judge-evaluation-review.md) | Historical judge comparison, score discrepancies, correction of reverse-generation caching, calibration and numerical/abstention audits; earlier values are retained as history |
| [system-synthesis.md](results/system-synthesis.md) | Offline system experiment aggregation and supplementary accounting/source transition evidence |

The latest canonical statistics, rather than earlier pilot or pre-correction values,
govern the final numerical report. See the [metric statistics archive](../review/metric-statistics/manifest.json)
and [integrated analysis archive](../review/integrated-analysis/manifest.json).

## 5. Provenance and verification

| Document | Why it is needed |
| --- | --- |
| [README](provenance/README.md) | Entry point to historical verification |
| [evidence-archives.md](provenance/evidence-archives.md) | Mapping from immutable historical IDs to named archive directories; part reconstruction |
| [pre-analysis-audit.md](provenance/pre-analysis-audit.md) | Baseline integrity audit before system experiments |
| [system-experiment-history.md](provenance/system-experiment-history.md) | Chronological experiment scope and changes |
| [system-verification.md](provenance/system-verification.md) | System archive approval and validation |
| [analysis-workflow.md](provenance/analysis-workflow.md) | Offline consolidation, statistics, visualization and verdict methods |
| [analysis-verification.md](provenance/analysis-verification.md) | Final analysis checks and preserved evidence |

Older review records reflect the state at their recorded time; a historical CI warning
is not necessarily the current state. The repository's current CI workflow and root README
provide the latest verification entry point. Never rewrite historical observations to
make the timeline appear cleaner.

## 6. Machine-readable protocols and pins

These JSON files are checked by code and/or referenced by immutable evidence fingerprints.
They are versioned scientific inputs; changing them can invalidate cached results.
Do not hand-edit them to resolve a failing hash or alter an approved cohort.

| File | Role |
| --- | --- |
| [historical-provenance.json](historical-provenance.json) | Supplemental benchmark/intermediate collection archive and artifact fingerprints |
| [judge-results-freeze.json](judge-results-freeze.json) | Approved judge-input/score snapshot dependency closure |
| [rag-response-freeze.json](rag-response-freeze.json) | Approved baseline response identity and expected hashes |
| [retrievability-filename-title-cases.json](retrievability-filename-title-cases.json) | Fixed title/filename probes and expected documents |
| [retrievability-metadata-topic-cases.json](retrievability-metadata-topic-cases.json) | Expanded metadata and topic queries |
| [retrievability-topic-evidence.json](retrievability-topic-evidence.json) | Source evidence for topic probes |
| [repeatability-initial-cases.json](repeatability-initial-cases.json) | Initial repeated-question cohort |
| [repeatability-expanded-cases.json](repeatability-expanded-cases.json) | Additional disjoint repeatability cohort |
| [paraphrase-cases.json](paraphrase-cases.json) | Exact meaning-preserving variants |
| [multilingual-cases.json](multilingual-cases.json) | Matched Finnish/Persian variants and source expectations |
| [source-explicit-cases.json](source-explicit-cases.json) | Queries explicitly naming expected sources |
| [multilingual-archive-approval.json](multilingual-archive-approval.json) | Approved multilingual manifest/artifact pins |
| [source-explicit-archive-approval.json](source-explicit-archive-approval.json) | Approved explicit-source pins |
| [system-synthesis-archive-approval.json](system-synthesis-archive-approval.json) | Approved primary system-synthesis archive |
| [supplementary-system-synthesis-archive-approval.json](supplementary-system-synthesis-archive-approval.json) | Approved supplementary synthesis archive |

Functionality inputs are defined directly in the relevant runner and protocol, then
retained in actual requests; they do not have a separate root case JSON.

## 7. Maintain the documentation

From the repository root:

```bash
uv sync --locked --python 3.11
UV_OFFLINE=1 uv run --locked python scripts/verify_repository_layout.py
bash scripts/verify_offline.sh
```

Relative links must point to tracked existing files. Generated directories should be
described as code paths rather than links that fail in a clean clone. Clearly distinguish
planned work, measured observations and offline recomputation. Report denominator,
judge role, metric definition and scope with numerical claims. New empirical work needs
new approved provenance, not edits to frozen data. Confidential inputs and private
response records must not be copied into explanatory Markdown indiscriminately.
