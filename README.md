# LiteratureExplorer Evaluation

**Project context:** Individual AI Engineering course project at the University of Oulu, evaluating an external RAG API rather than building the target service.

**A reproducible, evidence-driven black-box evaluation of a scientific-literature retrieval-augmented generation (RAG) system.**

[![Offline verification](https://github.com/Aliz-f/literature-explorer-evaluation/actions/workflows/offline-verify.yml/badge.svg?branch=main)](https://github.com/Aliz-f/literature-explorer-evaluation/actions/workflows/offline-verify.yml)

This project investigates whether LiteratureExplorer retrieves relevant research evidence, generates
grounded and factually correct answers, handles unsupported questions, and behaves reliably under
realistic query variations. It evaluates the external API rather than implementing the target RAG
service. The evaluation pipeline, benchmark, approved raw responses, score records, statistical
analyses and visualization code are retained so the study can be independently reproduced offline.

| Study scope | Verified evidence |
| --- | --- |
| Corpus | 183 PDF paths; 180 distinct contents; 40 selected papers spanning 28 categories |
| Benchmark | 100 questions (90 answerable, 10 unanswerable); six types; three difficulty levels |
| Output quality | Five Ragas metrics, two LLM judges, separate abstention and calibration assessments |
| System behavior | Seven experiment groups; 645 historical target HTTP attempts |
| Analytical evidence | 1,113 canonical score rows; 466 paired judge rows; 322 subgroup rows; 13 diagnostic cases |
| Reproduction | 36 immutable archives; 195 logical artifacts; 416 physical parts; 17 derived artifacts; 10 PNG/PDF figure pairs |

**Main finding:** the API supports a guarded UI prototype, but is not ready for unrestricted
factual production use. Ordinary queries succeed and retrieval is generally fast; factual
correctness, claim completeness, passage coverage, whitespace validation and multilingual
robustness remain material weaknesses.

## Contents

1. [Research objectives and system under test](#1-research-objectives-and-system-under-test)
2. [How the study was conducted](#2-how-the-study-was-conducted)
3. [Reproduce the completed study from a clean clone](#3-reproduce-the-completed-study-from-a-clean-clone)
4. [Rebuild the benchmark from source PDFs and article catalog](#4-rebuild-the-benchmark-from-source-pdfs-and-article-catalog)
5. [Original live evaluation workflow](#5-original-live-evaluation-workflow)
6. [Detailed results](#6-detailed-results)
7. [Repository and evidence structure](#7-repository-and-evidence-structure)
8. [Evidence tracing, figures and integrity](#8-evidence-tracing-figures-and-integrity)
9. [Limitations, confidentiality and further documentation](#9-limitations-confidentiality-and-further-documentation)

## 1. Research objectives and system under test

The research questions are:

- Can the service retrieve the expected scientific documents and evidence for a fixed question?
- Are generated answers relevant, supported by retrieved context and factually complete?
- How consistently do two evaluation judges score the same frozen responses?
- What happens when queries are repeated, paraphrased, translated, ambiguous, blank or explicitly name a source?
- What observable limitations should be addressed before a factual UI is released?

LiteratureExplorer uses Amazon Titan Text Embeddings v2 for retrieval and Amazon Nova Lite v1:0 for
generation. Two authorized routes are evaluated independently: `POST /v1/context` returns retrieval
contexts; `POST /v1/chat/completions` returns an answer and its exposed contexts/sources. No internal
index, hidden prompt or infrastructure logs are inspected. Evaluation uses Python 3.11, uv,
PyMuPDF, Ragas 0.4.4, Lehmus AI, JSON/JSONL/CSV, NumPy/Matplotlib and GitHub Actions.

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

## 2. How the study was conducted

### 2.1 Corpus preparation and sampling

The source collection was inventoried recursively, including PDF readability, file size,
page count, metadata and SHA-256. The article workbook was normalized without fetching URLs.
A duplicate catalog number (92) shifted 91 subsequent PDF numbering associations; title
and document evidence were used instead of trusting numeric IDs. All 183 catalog rows matched
distinct PDF paths; three redundant byte-identical copies left 180 distinct contents.
Page-level text extraction and source validation preserved document identity, titles,
page indices/labels, extraction warnings and eligibility. No OCR or external bibliographic
lookup was used. The sample was selected deterministically with seed 42, prioritizing
category coverage: 179 eligible distinct contents (57 eligible, 122 eligible with warnings;
one required further identity review and was excluded). The 27 coverage selections and 13 additional proportional selections covered 40 papers and all 28 represented categories. This is a fixed purposive sample,
not a representative random population sample.

Outputs: inventory and normalized catalog, document mapping, validated manifest,
page extraction, selected documents and sampling summary. See
[corpus preparation](docs/methodology/corpus-preparation.md) and
[archived sampling summary](review/benchmark-validation/document_sampling_summary.json).

### 2.2 Benchmark design, generation and validation

Question specifications fixed the type/difficulty quotas and source allocation before any
target answers were collected. AI-assisted question generation used source-page evidence,
reference answers and essential claims; deterministic schema and exact-text checks screened
the 100 candidates, followed by separate semantic/source validation. There were 255 exact
extracted-text evidence matches in the candidate generation summary; this establishes
quotation presence, not semantic entailment. Ten comparative and eight multi-hop questions
were cross-document. The final validation retained 270 essential reference claims, 16 numerical
original-PDF review records and ten unanswerability investigations across the corpus.
All 100 records passed structural validation; 98 received schema-valid semantic assessments.
Q-092 and Q-096 were accepted as explicitly documented source-reviewed structured-output
exceptions, not converted into automated passes. The benchmark was frozen before target
collection, with independent question-only requests and SHA-256 pins.

| Question type | Count | Purpose |
| --- | ---: | --- |
| Conceptual | 20 | Explain source-grounded concepts |
| Paper-specific | 25 | Retrieve facts about a specified work |
| Comparative | 20 | Compare approaches or findings |
| Multi-hop | 15 | Combine evidence across passages or documents |
| Numerical/technical | 10 | Verify quantities, units and technical details |
| Unanswerable | 10 | Assess abstention or false-premise correction |

Difficulty: easy 30, medium 40, hard 30. The answerable subset is 25/38/27.
Unanswerable cases include unsupported paper details (3), unestablished comparisons (3),
false premises (2) and out-of-scope questions (2). Their references are null; no invented
answer is used for reference-based scoring.

Evidence: [question design](docs/methodology/question-design.md),
[generation](docs/methodology/question-generation.md),
[validation](docs/methodology/benchmark-validation.md),
[benchmark freeze](docs/methodology/benchmark-freeze.md),
[final dataset summary](review/frozen-benchmark/final_dataset_summary.json)
and [complete frozen dataset manifest](review/frozen-benchmark/manifest.json).

### 2.3 Baseline response collection

The collector sent only the frozen question text to both routes, never the reference,
supporting evidence, expected behavior or metric labels. It recorded exact request payloads,
status, body, latency, context order, citations, record IDs, retries and a persistent request
ledger. A pilot and resumable cached collection preserved completed requests rather than
repeating them. The finished baseline consists of 100 questions × two endpoints = 200
actual attempts, all successful and parsed. Exposed generation contexts and independent
retrieval contexts are preserved separately. The raw review copy has approved transport
sanitization; it is not the unredacted private transport log.

Evidence: [collection methodology](docs/methodology/response-collection.md),
[baseline summary](review/baseline-responses/rag_collection_summary.json) and
[raw response manifest](review/baseline-responses/manifest.json).

### 2.4 Ragas evaluation and judge calibration

The frozen responses were normalized into Ragas inputs. GPT OSS 120B is the primary
judge and Gemma4 26B MoE is a secondary sensitivity analysis, not a human ground truth.
The evaluation embedding model is separate from the target embedding model.

| Metric | What it assesses | Inputs |
| --- | --- | --- |
| Context precision with reference | Ranking of relevant retrieved chunks | Independent retrieval contexts and reference |
| Context recall | Coverage of essential reference evidence | Independent retrieval contexts and reference |
| Faithfulness | Support for generated claims in the available contexts | Generation-associated contexts and response |
| Answer relevancy | Relevance to the question using reverse generation and embeddings | Question and response; strictness 3 |
| Factual correctness (F1) | Agreement of response/reference claims | Response and reference |
| Structured abstention | Expected behavior, action and unsupported additions | Ten unanswerable items and their evidence |
| Direct response relevancy | Supplementary direct 0–4 rating normalized to 0–1 | Primary judge only; not a standard Ragas metric |

Both judges completed 456 applicable standard metric observations (450 for the 90
answerable questions plus six conditional unanswerable observations); 44 standard
positions per judge are N/A. A six-question pilot detected eight output-truncation
failures at 1,024 tokens; successful checkpoints were preserved and the corrected
output budget was 4,096 tokens. Synthetic calibration checked the metric behavior
and abstention rubric. A reverse-generation sensitivity rerun addressed cache reuse
of identical requests by making three distinct reverse requests, without claiming
statistical independence. Canonical reporting selects approved active records rather
than averaging pilot, failed or superseded scores. Missing and N/A remain distinct
from zero.

Evidence: [metric methodology](docs/methodology/ragas-evaluation.md),
[judge review](docs/results/judge-evaluation-review.md),
[Ragas inputs](review/ragas-inputs/manifest.json),
[primary scores](review/primary-judge-approved/manifest.json),
[dual judge scores](review/dual-judge-approved/manifest.json),
[corrected relevancy](review/relevancy-sensitivity-corrected/manifest.json).

### 2.5 Black-box system experiments

All experiments use bounded requests and cached data. The baseline is reused for matched
comparisons; it is not charged again. The initial and expanded cohorts are explicitly
distinguished. One functionality retry explains the difference between endpoint cases and
actual attempts.

| Experiment | Design | New historical target attempts | Protocol and evidence |
| --- | --- | ---: | --- |
| Baseline | 100 questions × 2 routes | 200 | [Collection](docs/methodology/response-collection.md) |
| Functionality | 12 distinct inputs × 2 routes; one retry | 25 | [Initial](docs/experiments/functionality.md), [expanded review](docs/experiments/functionality-expansion-review.md) |
| Document retrievability | 40 papers × filename/title, metadata, topic; retrieval route | 120 | [Protocol](docs/experiments/retrievability.md), [expanded review](docs/experiments/retrievability-expansion-review.md) |
| Repeatability | 30 questions × 2 fresh trials × 2 routes | 120 | [Protocol](docs/experiments/consistency.md), [review](docs/experiments/consistency-review.md) |
| Paraphrase | 30 meaning-preserving variants × 2 routes | 60 | [Protocol](docs/experiments/paraphrase.md), [review](docs/experiments/paraphrase-review.md) |
| Multilingual | 20 questions × Finnish/Persian × 2 routes | 80 | [Protocol](docs/experiments/multilingual.md), [review](docs/experiments/multilingual-review.md) |
| Explicit source | 20 queries with source names × 2 routes | 40 | [Protocol](docs/experiments/source-explicit.md), [review](docs/experiments/source-explicit-review.md) |
| **Total** | | **645** | [Experiment catalog](docs/experiments/README.md) |

### 2.6 Integrated analysis and scientific interpretation

The offline analysis links questions, score provenance, source identifiers, response records
and experiment observations. It creates descriptive means, medians, standard deviations,
quartiles, histograms, 2,000 question-level bootstrap resamples (seed 5204), type/difficulty
subgroups, paired judge differences and correlations. Source-hit metrics, response latency,
robustness comparisons and 13 purposively selected evidence-linked cases support a qualitative
readiness assessment. No new scores or target responses are invented, no arbitrary composite
metric is used, and no causal inference or production certification is claimed.

Evidence: [consolidated evidence](review/consolidated-evidence/manifest.json),
[statistics](review/metric-statistics/manifest.json),
[integrated analysis](review/integrated-analysis/manifest.json),
[scientific report](docs/results/evaluation-report.md).

## 3. Reproduce the completed study from a clean clone

### 3.1 Install and clone

Requirements: Git, uv, Python 3.11 and authorized repository access. Use a shell from the
repository root. On systems without uv, follow the [official installation guide](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone https://github.com/Aliz-f/literature-explorer-evaluation.git
cd literature-explorer-evaluation
uv python install 3.11
uv sync --locked --python 3.11
```

**No source PDFs, article workbook or credentials are required for offline reproduction.**
Dependency installation may access registries; the analysis uses only local approved archives.

### 3.2 Verify the complete repository

```bash
bash scripts/verify_offline.sh
```

This performs locked installation, lint/format checks, naming and link verification,
network-guarded regression tests, frozen input/score verification, canonical reconstruction,
all 36 archive integrity checks, reproduction of the 17 analysis artifacts, and an independent
readable evidence export with 20 figure binaries. The last verified naming migration passed
308 regression tests, 238 relative links and all 195 logical artifacts/416 physical parts;
the current CI badge is authoritative for subsequent revisions.

### 3.3 Regenerate the analyses and figures individually

```bash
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

| Generated local location | Content |
| --- | --- |
| `results/private/canonical/` | Canonical score JSONL/CSV and manifest |
| `results/private/baseline-system-analysis/` | Baseline latency, source matching and context consistency |
| `results/private/system-synthesis/` | System experiment summaries |
| `results/private/supplementary-system-synthesis/` | Functionality and robustness aggregates |
| `results/private/consolidated-evidence/` | Linked observations and canonical evidence |
| `results/private/metric-statistics/` | Overall/subgroup metrics and judge comparisons |
| `results/private/integrated-analysis/` | System analysis, selected cases, readiness and chart inputs |
| `results/private/integrated-analysis/figures/` | Ten PNG/PDF figure pairs and manifest |

To compare fresh analytical bytes with frozen evidence:

```bash
for module in evidence_consolidation metric_statistics integrated_analysis; do
  uv run --locked python -m literature_eval.$module --verify-export
done
uv run --locked python -m literature_eval.evaluation_visualization --verify-only
```

### 3.4 Export complete questions, raw responses and results

```bash
uv run --locked python scripts/export_evidence.py \
  --destination dist/evaluation-evidence --internal-preview
```

Use a new, nonexistent destination and a clean committed source checkout.
The exporter reconstructs split artifacts and creates human-readable experiment directories.
It performs an automated secret-pattern scan. If the original local `.env` is available,
use `--secrets-file .env` **instead of** `--internal-preview` to scan actual configured values.
Do not publish either export without explicit source-sharing authorization.

The output retains the 33 dependency snapshots required by the frozen analysis (the full
repository retains all 36). It includes the full benchmark, 645 raw attempts and exact request payloads,
normalized responses, 1,113 canonical score rows, all 17 approved analysis artifacts,
20 figure binaries and a SHA-256 file manifest. Verify the exported directory independently:

```bash
cd dist/evaluation-evidence
uv sync --locked --python 3.11
UV_OFFLINE=1 uv run --locked python scripts/verify_evidence.py
cd ../..
```

Expected status: `evidence_reproduction_passed`, 100 questions, 645 raw attempts,
17 verified analysis artifacts, 20 figure files and zero new API requests.

## 4. Rebuild the benchmark from source PDFs and article catalog

This is the original input-to-benchmark workflow, **not required to reproduce the archived
results**. Obtain the original corpus and spreadsheet separately. The repository does not
redistribute the PDFs or the workbook. Use a separate working copy for a new study so
approved historical identities are not overwritten. New corpora may require reviewed
configuration and approval changes; the original benchmark-specific gates are intentional.

### 4.1 Place the source data

```bash
mkdir -p data/source_papers data/private results/private
```

```text
data/
├── source_papers/
│   ├── 001 - Example paper.pdf
│   ├── 002 - Another paper.pdf
│   └── ...                         # Extract the original PDF collection here
└── private/
    └── AI Engineering Literature.xlsx  # Original default workbook filename
```

The example PDF filenames are illustrative. Preserve original names, bytes and directory
structure for the historical corpus. Do not copy the ZIP itself into the PDF folder.
The workbook must contain columns `Num`, `Title`, `URL`, `Category` (case-insensitive header
detection). Each populated category cell is a single label. The original workbook filename
above is a configurable legacy input default, not a project requirement. An alternative
workbook, e.g. `data/private/articles.xlsx`, can be supplied through `--catalog`.

### 4.2 Inventory, reconcile, validate and sample

```bash
uv run --locked python -m literature_eval.document_inventory \
  --source-dir data/source_papers
uv run --locked python -m literature_eval.catalog_analysis \
  --catalog "data/private/AI Engineering Literature.xlsx" \
  --source-dir data/source_papers
uv run --locked python -m literature_eval.document_validation --verify-hashes
uv run --locked python -m literature_eval.document_sampling --sample-size 40 --seed 42
uv run --locked python -m literature_eval.question_design \
  --methodology-output data/private/question-design-generated.md \
  --evaluation-schema-output data/private/evaluation-question-generated.schema.json \
  --specification-schema-output data/private/question-specification-generated.schema.json
uv run --locked python -m literature_eval.question_generation --dry-run
```

| Step | Principal generated private files |
| --- | --- |
| Inventory | `document_inventory.jsonl`, `document_inventory_summary.json` |
| Catalog | `catalog_normalized.jsonl`, `catalog_document_mapping.jsonl`, `catalog_summary.json`, `catalog_reconciliation_summary.json`, category CSV/PNG |
| Validation | `validated_document_manifest.jsonl`, `document_validation.jsonl`, `page_validation.jsonl`, `extracted_text/`, validation summaries/issues |
| Sampling | `selected_documents.jsonl`, `document_sampling_summary.json` |
| Question design | Question specifications and design summary |
| Generation | Candidate questions, source evidence, generation summary and journal |

The explicit question-design destinations keep generated methodology and schemas under ignored
private data instead of changing tracked documentation/schema files. The generated question
specifications are `data/private/question_specifications.jsonl`; the generation runner consumes
these plus the design config, selected papers, validated manifest, normalized catalog and extracted text.
Run each module with `--help` for alternative inputs, outputs and safeguards.
Inspect validation issues and original PDF tables/formulas before accepting references.
See [corpus preparation](docs/methodology/corpus-preparation.md) and
[question design](docs/methodology/question-design.md) for all intermediate data contracts.

## 5. Original live evaluation workflow

**Historical commands, not a recommendation to repeat the completed study.** The current
dataset and approval hashes are pinned. A new measurement needs authorized endpoints,
a separate protocol, new experiment identity and approved request budget. Live reruns may
produce different responses and scores; exact offline reproduction is the supported path.

### 5.1 Configure services locally

```bash
# Only create .env if it does not already exist:
test -e .env || cp .env.example .env
```

| Variable | Purpose |
| --- | --- |
| `RAG_BASE_URL` / `RAG_API_KEY` | Authorized LiteratureExplorer service |
| `LEHMUS_BASE_URL` / `LEHMUS_API_KEY` | Authorized evaluation/model service |
| `LEHMUS_JUDGE_MODEL` | Primary model ID |
| `LEHMUS_SECONDARY_MODEL` | Secondary model ID |
| `LEHMUS_EMBEDDING_MODEL` | Evaluation embedding model ID |

Fill values privately. Never commit `.env`, disclose private endpoints or reset historical
request accounting. The historical target runner used a 900-attempt project cap and
two concurrent requests; judge/embedding budgets are separate.

### 5.2 Generate, validate and freeze questions

```bash
# Live historical interface examples; execute only in a separately authorized study:
# uv run --locked python -m literature_eval.question_generation --pilot
# uv run --locked python -m literature_eval.question_generation --resume
# Review candidates, exact source evidence and original PDF numerical fields.
# uv run --locked python -m literature_eval.dataset_validation --offline
# uv run --locked python -m literature_eval.dataset_validation --pilot
# uv run --locked python -m literature_eval.dataset_validation --resume \
#   --maximum-total-api-attempts 200 --max-concurrent-requests 2
# Resolve and document validation issues and exceptions before finalization.
# uv run --locked python -m literature_eval.dataset_finalization
```

The deterministic finalizer consumes approved candidates, semantic results, numerical PDF
reviews, unanswerability investigations and exception provenance. Its output includes
`data/private/final_evaluation_dataset.jsonl`, `final_rag_requests.jsonl`,
`final_dataset_manifest.json`, `final_dataset_summary.json`,
`final_dataset_exceptions.jsonl`, and `final_dataset_distribution.csv`.
The historical validation accumulated 239 attempts across its runs; the 200 flag shown
is an example of the original runner interface, **not** permission to reset accounting or
a guarantee of completion under that budget. See the [validation protocol](docs/methodology/benchmark-validation.md)
and [freeze gate](docs/methodology/benchmark-freeze.md).

### 5.3 Collect baseline responses and evaluate

```bash
# Historical preflight, requires approved local input files:
# uv run --locked python -m literature_eval.rag_collection --pilot --dry-run
# Original live interfaces; only in authorized separate experiment:
# uv run --locked python -m literature_eval.rag_collection --full-collection --resume \
#   --experiment-id EXPERIMENT_ID --trial-id TRIAL_ID \
#   --private-dir data/private/experiments/EXPERIMENT_ID/TRIAL_ID
# uv run --locked python -m literature_eval.ragas_evaluation --prepare-only
# uv run --locked python -m literature_eval.ragas_evaluation --pilot --judge primary --dry-run
# uv run --locked python -m literature_eval.ragas_evaluation --pilot --judge primary --resume
# uv run --locked python -m literature_eval.ragas_evaluation --full-evaluation --judge primary --resume
# uv run --locked python -m literature_eval.ragas_evaluation --full-evaluation --judge secondary --resume
```

Preparation reads approved local response copies and checks request/response correspondence.
The generation and retrieval files must be available at the paths expected by the runner;
the [collection](docs/methodology/response-collection.md) and [Ragas methodology](docs/methodology/ragas-evaluation.md)
describe the exact input contracts. Use `scripts/restore_frozen_artifacts.py --help` to
restore archived files to a **separate** destination. Approved baseline raw copies are sanitized,
not the original unredacted transport files. Never silently replace the frozen reference or scores.

The original robustness runners expose `--dry-run` and `--execute` where documented.
Use the [experiment protocols](docs/experiments/README.md) for their cohort and prerequisite
gates; do not execute all historical live runners in succession against the completed ledger.

## 6. Detailed results

### 6.1 Overall output quality

The following values are derived from the approved canonical score records. Each standard
answerable metric uses 90 observations per judge; supplementary and conditional scores are
reported separately. Means are metric values, not percentages of correct answers.
SD is sample standard deviation; intervals are conditional bootstrap percentiles (2,000
question-level resamples), not population confidence intervals.

| Judge | Metric | n | Mean | Median | SD | Conditional 95% bootstrap interval |
| --- | --- | --- | --- | --- | --- | --- |
| primary | Context precision | 90 | 0.6475 | 0.8333 | 0.3832 | [0.5728, 0.7251] |
| primary | Context recall | 90 | 0.6519 | 0.7500 | 0.3704 | [0.5751, 0.7277] |
| primary | Faithfulness | 90 | 0.7292 | 0.8889 | 0.3432 | [0.6569, 0.7945] |
| primary | Answer relevancy (corrected) | 90 | 0.7487 | 0.9316 | 0.3777 | [0.6679, 0.8265] |
| primary | Factual correctness (F1) | 90 | 0.4167 | 0.4850 | 0.3185 | [0.3534, 0.4798] |
| secondary | Context precision | 90 | 0.5314 | 0.5694 | 0.4336 | [0.4392, 0.6192] |
| secondary | Context recall | 90 | 0.6705 | 0.7750 | 0.3757 | [0.5918, 0.7435] |
| secondary | Faithfulness | 90 | 0.8155 | 1.0000 | 0.3185 | [0.7424, 0.8809] |
| secondary | Answer relevancy (corrected) | 90 | 0.7236 | 0.9508 | 0.4144 | [0.6291, 0.8032] |
| secondary | Factual correctness (F1) | 90 | 0.5120 | 0.5950 | 0.3272 | [0.4447, 0.5778] |

Factual correctness is the weakest standard metric for both judges; high faithfulness and
relevancy do not imply complete or correct answers. The secondary judge's higher correctness
mean is a difference in judgment, not evidence that the underlying system improved.

### 6.2 All five metrics by question type

| Group | n | Judge | Precision | Recall | Faithfulness | Relevancy | Correctness F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Conceptual | 20 | primary | 0.8278 | 0.8296 | 0.8518 | 0.8535 | 0.4860 |
| Conceptual | 20 | secondary | 0.7132 | 0.8187 | 0.9501 | 0.8651 | 0.6440 |
| Paper-specific | 25 | primary | 0.6522 | 0.8020 | 0.8338 | 0.8157 | 0.6000 |
| Paper-specific | 25 | secondary | 0.6522 | 0.8073 | 0.8898 | 0.8433 | 0.6460 |
| Comparative | 20 | primary | 0.5602 | 0.4362 | 0.5651 | 0.5599 | 0.1775 |
| Comparative | 20 | secondary | 0.2671 | 0.4929 | 0.7547 | 0.5293 | 0.3060 |
| Multi-hop | 15 | primary | 0.6007 | 0.4672 | 0.5946 | 0.6885 | 0.3547 |
| Multi-hop | 15 | secondary | 0.5061 | 0.4750 | 0.6259 | 0.6368 | 0.4487 |
| Numerical/technical | 10 | primary | 0.5200 | 0.6300 | 0.7529 | 0.8396 | 0.3910 |
| Numerical/technical | 10 | secondary | 0.4325 | 0.6800 | 0.7665 | 0.6599 | 0.4200 |

### 6.3 All five metrics by difficulty

| Group | n | Judge | Precision | Recall | Faithfulness | Relevancy | Correctness F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Easy | 25 | primary | 0.6419 | 0.7400 | 0.7971 | 0.8360 | 0.4744 |
| Easy | 25 | secondary | 0.6262 | 0.7400 | 0.8680 | 0.8086 | 0.5304 |
| Medium | 38 | primary | 0.6587 | 0.5917 | 0.6706 | 0.6915 | 0.3803 |
| Medium | 38 | secondary | 0.4359 | 0.6197 | 0.7961 | 0.6821 | 0.4826 |
| Hard | 27 | primary | 0.6370 | 0.6552 | 0.7489 | 0.7486 | 0.4144 |
| Hard | 27 | secondary | 0.5781 | 0.6775 | 0.7942 | 0.7032 | 0.5363 |

Comparative questions have the weakest factual correctness; paper-specific questions perform
better. Difficulty is not monotonic. The fixed design quotas and differing question-type
composition limit independent difficulty comparisons. Full type × difficulty strata, distributions,
histograms, quartiles and applicability are in the [statistics archive](review/metric-statistics/manifest.json)
and `results/evidence/metric-subgroups.jsonl` in the readable export.

### 6.4 Judge agreement, calibration and sensitivity

| Metric | Pairs | Secondary − primary | MAE | Pearson r | Spearman ρ | Absolute difference ≥0.3 |
| --- | --- | --- | --- | --- | --- | --- |
| Context precision | 90 | -0.1161 | 0.2137 | 0.6252 | 0.6599 | 23 |
| Context recall | 90 | 0.0185 | 0.0594 | 0.9265 | 0.9013 | 7 |
| Faithfulness | 90 | 0.0863 | 0.1323 | 0.7001 | 0.6046 | 13 |
| Answer relevancy (corrected) | 90 | -0.0252 | 0.0585 | 0.8826 | 0.7571 | 4 |
| Factual correctness (F1) | 90 | 0.0953 | 0.1402 | 0.8091 | 0.7761 | 11 |

Correlation measures association, not agreement or correctness. Calibration met 12/12 fixed
primary expectations and 15/16 secondary expectations on different synthetic suites; the
secondary unsupported factual-correctness fixture returned 0.5. This is not a judge ranking.

| Relevancy sampling | Primary | Secondary |
| --- | ---: | ---: |
| Original answerable mean (one distinct cached reverse request) | 0.7378 | 0.7321 |
| Corrected mean (distinct reverse request slots) | 0.7487 | 0.7236 |
| Corrected − original | +0.0110 | −0.0085 |

Separate direct response relevancy, primary only: 0.7389 on 90 answerable records.
Unanswerable structured verdicts: 8/10 primary and 10/10 secondary; excluding the two
predeclared exceptions gives 6/8 and 8/8. Observed agreement is 80%, Cohen's kappa 0
because secondary verdicts have no category variation. Three substantive unanswerable
responses have conditional faithfulness means 1.0/1.0 and conditional corrected relevancy
0.9405/0.6390; the other seven are not applicable for those metrics. Literal response
actions: seven bare abstentions, one explanatory abstention and two premise corrections.
Both judges report no unsupported additions for the ten structured assessments.
These diagnostics do not replace the standard answerable metrics.

### 6.5 Retrieval and answer quality

Both endpoints returned 100/100 successful baseline responses. Each exposes 500 chunks, with
five duplicate-text excess chunks. The ordered normalized context arrays agree for 98/100
questions. Per endpoint, 83/90 answerable questions hit at least one expected paper, 71/90 hit all,
and MRR is 0.8809. Seven baseline questions have no expected-source hit. In 120 document-targeted
probes, filename/title queries hit 37/40, metadata 36/40 and topic queries 34/40; combined MRR
0.8653, 107/120 hits and 37/40 distinct expected papers observed. Three papers were not observed
under these strategies; this is not evidence that they are unindexed.

| Generation source group | n | Primary factual correctness | Secondary factual correctness |
| --- | ---: | ---: | ---: |
| At least one expected source | 83 | 0.4518 | 0.5512 |
| No expected source | 7 | 0.0000 | 0.0471 |

Within-judge Pearson association of context recall and factual correctness is 0.6861 and 0.7691;
Spearman 0.6476 and 0.7024. These descriptive associations do not isolate causal effects, and
source identifiers alone do not measure relevance of the retrieved passages. The no-hit group
is small and may differ in other ways.

#### Document-targeted probe details

| Probe strategy | Expected-paper hits | Hit rate | MRR | Median latency (s) | p95 (s) |
| --- | --- | --- | --- | --- | --- |
| filename title | 37/40 | 92.5% | 0.9250 | 0.351 | 0.464 |
| metadata | 36/40 | 90.0% | 0.8750 | 0.330 | 0.377 |
| topic | 34/40 | 85.0% | 0.7958 | 0.294 | 0.356 |

37/40 expected documents were observed across all three strategies. The three never observed
papers were EduAgentQG, The Anatomy of a Personal Health Agent and AgentSociety 2.
This is a retrieval observation, not proof of missing index entries.
Baseline expected-source misses: Q-003, Q-014, Q-025, Q-043, Q-065, Q-082, Q-083.
Generation has 85 and retrieval 86 unmatched source chunks against selected-document
aliases; each route returns 500 chunks and has five duplicate-text excess chunks.

### 6.6 System behavior and robustness

| Area | Finding |
| --- | --- |
| Functionality | 12 inputs, 24 endpoint cases, 25 attempts; 16 HTTP 200, two 400, six 502 |
| Baseline latency (n=100/route) | Median generation 1.025 s, retrieval 0.334 s; p95 2.142 s and 0.422 s |
| Ordinary consistency | 44/90 exact generation answer matches; mean token Jaccard 0.8996, context-text Jaccard 1.0000 |
| Paraphrases | 5/30 exact answer matches; token Jaccard 0.5020, context-text Jaccard 0.6738 |
| Paraphrase source retrieval | 23/27 any-source hits unchanged; all-source hits 19 to 20 of 27 |
| Finnish | 18 matched answerable English queries hit 18/18; Finnish 12/18, MRR 0.6296 |
| Persian | Same English baseline; Persian 13/18, MRR 0.6852 |
| Source explicit | Any-source hits 18 to 19 of 20; all-source hits 15 to 16; MRR 0.90 to 0.95 |

| Latency (seconds, n=100 per route) | Generation | Retrieval |
| --- | ---: | ---: |
| Mean | 1.129 | 0.366 |
| Median | 1.025 | 0.334 |
| Q1 | 0.781 | 0.293 |
| Q3 | 1.327 | 0.370 |
| p95 | 2.142 | 0.422 |
| Maximum | 2.591 | 1.979 |

The multilingual and source-explicit source counts above are identical for both routes. The prior
AI-assisted language review found Finnish 13/20 and Persian 14/20 responses in the requested
language; the remaining responses were English. Multilingual lexical similarity is not a valid
semantic comparison. Ordinary repeats are three pairs per question, not 90 independent questions.
The paraphrase cohort uses one variant per question. Observed timings are request-level and
collected historically, not controlled latency experiments or a production SLA.

#### Additional functionality and robustness detail

Each route returned eight HTTP 200, one HTTP 400 and three HTTP 502 among the 12 inputs.
Empty strings received controlled 400 responses; spaces, tabs and newlines received 502 on both.
The original collection stopped after the whitespace failure and then continued remaining
cases without rerunning completed ones. The matched multilingual cohort had 18 answerable
and two unanswerable questions. All-expected-source hits dropped from 15/18 English to
9/18 Finnish and 11/18 Persian, with English MRR 1.0. Explicit source naming improved one
previously missed answerable query and introduced no new expected-source miss. Source identifiers
do not establish passage relevance; cross-language lexical similarity is not semantic quality.

#### All functionality inputs

The table gives each case's final endpoint HTTP status and the descriptive response inspection.
The original review classified transport/schema success separately from semantic behavior;
nonempty retrieval is not automatically a failure, and these are not independently graded scores.

| Case | Input type | Generation status / observation | Retrieval status / observation |
| --- | --- | --- | --- |
| F-001 | Empty | 400 — Controlled rejection | 400 — Controlled rejection |
| F-002 | Spaces | 502 — 502 twice (one retry) | 502 — 502 |
| F-003 | Nonsense | 200 — Abstains with explanation | 200 — Extraction-artifact chunks |
| F-004 | Capital-city question | 200 — Appropriate bare abstention | 200 — No supporting chunk |
| F-005 | Tabs | 502 — 502 | 502 — 502 |
| F-006 | Newlines | 502 — 502 | 502 — 502 |
| F-007 | Numeric input | 200 — Appropriate abstention | 200 — No clear target in five chunks |
| F-008 | Symbols | 200 — Appropriate abstention | 200 — Annotation/extraction noise and duplicate text |
| F-009 | Agents | 200 — Relevant explanation | 200 — Relevant contexts |
| F-010 | Greeting | 200 — Appropriate greeting | 200 — Mixed dialogue and research chunks |
| F-011 | Ambiguous reference | 200 — Unsupported headphone assumption before abstention | 200 — No determined referent |
| F-012 | Planets | 200 — Appropriate abstention | 200 — No evident supporting chunk |

The exact input strings (including whitespace characters), result statuses and raw record IDs are
in [functionality cases](review/consolidated-evidence/functionality_cases.jsonl). The complete
raw attempts are in the initial, continuation and expanded archives.

#### Matched robustness results by variant

All source-hit counts use the answerable subset of the matched cohort. The two routes have the
same source-hit counts and reciprocal ranks in these trials; timings are route-specific.
The success columns count fresh observations, not the reused English baseline.

| Experiment / variant | Questions | Generation success | Retrieval success | Any-source hits (baseline → variant) | All-source hits (baseline → variant) | MRR (baseline → variant) | Generation median / p95 (s) | Retrieval median / p95 (s) |
| --- | ---: | ---: | ---: | --- | --- | --- | --- | --- |
| Repeatability / trial-01 | 30 | 30/30 | 30/30 | 23/27 → 23/27 | 19/27 → 19/27 | 0.852 → 0.852 | 0.861 / 2.080 | 0.334 / 0.389 |
| Repeatability / trial-02 | 30 | 30/30 | 30/30 | 23/27 → 23/27 | 19/27 → 19/27 | 0.852 → 0.852 | 0.814 / 1.968 | 0.320 / 0.376 |
| Multilingual / finnish-01 | 20 | 20/20 | 20/20 | 18/18 → 12/18 | 15/18 → 9/18 | 1.000 → 0.630 | 0.984 / 4.061 | 0.341 / 0.403 |
| Multilingual / persian-01 | 20 | 20/20 | 20/20 | 18/18 → 13/18 | 15/18 → 11/18 | 1.000 → 0.685 | 2.107 / 4.331 | 0.316 / 0.384 |
| Paraphrase / paraphrase-01 | 30 | 30/30 | 30/30 | 23/27 → 23/27 | 19/27 → 20/27 | 0.852 → 0.852 | 0.857 / 1.780 | 0.300 / 0.344 |
| Explicit source / source-explicit-01 | 20 | 20/20 | 20/20 | 18/20 → 19/20 | 15/20 → 16/20 | 0.900 → 0.950 | 0.910 / 1.284 | 0.319 / 0.366 |

| Generation pair comparison | Pairs | Exact answers | Mean answer token Jaccard | Mean context-text Jaccard | Identical ordered text/source | Mean source-ID Jaccard |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Repeatability | 90 | 44 | 0.8996 | 1.0000 | 88 | 0.9852 |
| Multilingual (lexical only) | 60 | 0 | 0.0631 | 0.2275 | 0 | 0.5207 |
| Paraphrase | 30 | 5 | 0.5020 | 0.6738 | 6 | 0.8417 |
| Explicit source | 20 | 4 | 0.5565 | 0.5246 | 1 | 0.8321 |

Jaccard is set overlap divided by set union. Lexical overlap across different languages
must not be interpreted as semantic equivalence. The repeated-query pairs are dependent
observations of the same 30 questions. These variant experiments did not obtain new Ragas
scores; answer quality observations are descriptive, not a second independently scored benchmark.

### 6.7 Failures and counterexamples

The frozen post-hoc numerical field audit finds all fields matched for 3/10, some for 4/10,
none for 3/10. Twelve of 90 answerable baseline responses are bare abstentions. These diagnostic
categories are not replacement Ragas scores. The new selected-case evidence retains reference
answers, exact answer text, source diagnostics and raw record links; literal checks of exposed
chunks support the selected passage-coverage findings.

| Case | Observation and interpretation |
| --- | --- |
| F-whitespace | Spaces, tabs and newlines return 502 on both routes; empty strings 400. Controlled validation is needed. |
| F-011 | Ambiguous request produces an unsupported Sony-headphone referent before abstaining. |
| Q-020 | Both translations miss the expected paper and abstain. |
| Q-033 | Correct document is retrieved, but exposed chunks lack literal WPM/words-per-minute/typing-delay terms and the answer abstains. |
| Q-053 | Paraphrase retrieves both expected papers and supplies a substantive comparison; Persian returns unrelated SKILLSBENCH material. |
| Q-058 | Baseline 287 lines versus reference 142; paraphrase/source naming correct length but leave style incomplete. |
| Q-082 | Source naming retrieves the expected paper; exposed chunks lack literal requested counts, and the answer still omits them. |
| Q-083 | Expected document absent and abstention persists across baseline, paraphrase and source-named queries. |
| Q-084 | Paraphrase supplies the rudimentary 1/N split; baseline does not; Persian discusses a different mechanism. |
| Q-085 | Three reference figures match but factual correctness 0 versus 0.86; measurement-unit detail omitted. |
| Q-087 | Baseline wrong count/percentage for irrelevant responses; paraphrase corrects percentages but repeats total count for each category. |
| Q-090 | Source naming exposes six dimensions and the answer recovers all requested fields; baseline exposed five-dimension wording and answers five. |
| Q-093 | Bare abstention is consistent with the literal expected action, yet structured judge verdicts differ. |

These 13 purposively selected studies include improvements and appropriate abstention as well
as failures; labels overlap and are not frequency estimates. Neither literal absence nor a
correct source filename proves absence/presence of all relevant semantic evidence. No new human
grading or unsupported internal root-cause claims are introduced.

### 6.8 UI readiness verdict

**Conditional guarded prototype only; not unrestricted factual production use.** The API is
functional on ordinary tested inputs and observed latency is encouraging. Material retrieval,
claim-completeness, numerical accuracy, input-validation and language-robustness weaknesses
prevent an unconditional readiness conclusion. UI prototyping can support source display,
explicit limitations, clarification and a no-answer state while system improvements are tested.

Priority order:
1. P0: trim/validate inputs and return controlled 4xx responses for blank variants.
2. P0: improve numerical verification, evidence-grounded completeness and abstention handling.
3. P1: investigate document recall, passage coverage, deduplication and retrieval/reranking.
4. P1: investigate multilingual query normalization and explicit response language.
5. P1: implement clear source attribution, ambiguity clarification and uncertainty display.
6. P2: strengthen evaluator calibration and independently adjudicate high-disagreement cases.

Each recommendation in the generated readiness artifact links to selected case IDs and a future
verification check. These are proposed actions, not implemented fixes. No strict release
threshold was supplied; the conclusion is a qualitative assessment of this fixed benchmark,
not a production certification, human UI evaluation or claim about unobserved internals.

### 6.9 Improvement priorities and future verification

| Priority | Improvement | Evidence-based acceptance check |
| --- | --- | --- |
| P0 | Blank-input validation | All blank variants return documented 4xx without retries |
| P0 | Numerical and claim completeness | Predeclared held-out exact field, unit and unsupported-claim checks |
| P1 | Document recall and reranking | Matched document and passage-level evidence tests, including unobserved papers |
| P1 | Language normalization | Matched multilingual retrieval, language compliance and semantic checks |
| P1 | Source attribution and clarification | Verify ambiguous/unanswerable requests and source links; assess prototype UI separately |
| P2 | Judge calibration | Independent claim-level adjudication of high-disagreement cases and expanded calibration |

## 7. Repository and evidence structure

### 7.1 Source tree

```text
literature-explorer-evaluation/
├── README.md
├── .env.example                  # Local service configuration template
├── pyproject.toml / uv.lock       # Dependencies and pinned environment
├── .github/workflows/            # Automated offline verification
├── data/
│   ├── source_papers/            # Local original PDF files (ignored)
│   └── private/                  # Local workbook, extracted text, benchmark and caches (ignored)
├── docs/
│   ├── guides/                   # Setup, reproduction, operating constraints
│   ├── methodology/              # Corpus, benchmark, collection and metrics
│   ├── experiments/              # Protocols, corrections and experiment reviews
│   ├── results/                  # Scientific report, judge and system analyses
│   ├── provenance/               # Archive mapping and integrity records
│   └── *.json                    # Frozen question protocols and approval pins
├── prompts/                      # Versioned generation and evaluation prompts
├── schemas/                      # JSON validation and dataset schemas
├── src/literature_eval/          # Python implementation
├── scripts/                     # Integrity, corrections, export and verification
├── tests/                       # Network-guarded regression tests
├── review/                      # 36 named immutable evidence directories (tracked)
├── results/private/             # Regenerated analysis and figures (ignored)
└── dist/evaluation-evidence/    # Generated readable evidence export (ignored)
```

### Directory reference guides

Every main directory has a dedicated README describing its purpose, complete file
inventory, usage, inputs/outputs and relevant evidence:

| Directory | Reference |
| --- | --- |
| [data/](data/README.md) | Source input setup, corpus artifacts, benchmark records, raw data |
| [docs/](docs/README.md) | Complete methodology, experiment, protocol and provenance catalog |
| [prompts/](prompts/README.md) | All versioned prompts, contracts and validation workflow |
| [results/](results/README.md) | Why outputs are local, exact regeneration commands, 17 analysis artifacts and figures |
| [review/](review/README.md) | All 36 immutable archives, raw response evidence and reconstruction |
| [schemas/](schemas/README.md) | All five schemas, record lifecycle and structural validation |
| [scripts/](scripts/README.md) | Every operational/historical utility and execution safety |
| [src/](src/README.md) | Package architecture and complete [module catalog](src/literature_eval/README.md) |
| [tests/](tests/README.md) | Every regression module, guarded execution and CI |

### 7.2 Implementation map

| Area | Main implementation files |
| --- | --- |
| Corpus | `document_inventory.py`, `catalog_analysis.py`, `document_validation.py`, `document_sampling.py` |
| Benchmark | `question_design.py`, `evidence_preparation.py`, `question_generation.py`, `candidate_validation.py`, `dataset_validation.py`, `dataset_finalization.py` |
| Service transport | `config.py`, `rag_client.py`, `lehmus_client.py`, `rag_collection.py` |
| Evaluation | `ragas_evaluation.py`, `canonical_results.py` |
| API experiments | `system_analysis.py`, `system_functionality*.py`, `system_retrievability*.py`, `system_consistency*.py`, `system_paraphrase.py`, `system_multilingual.py`, `system_source_explicit.py` |
| Synthesis | `system_experiment_synthesis.py`, `system_robustness_analysis.py` |
| Analysis and figures | `evidence_consolidation.py`, `metric_statistics.py`, `integrated_analysis.py`, `evaluation_visualization.py` |
| Integrity | `artifact_integrity.py`, `archive_approval.py`, `baseline_integrity_audit.py`, `historical_paths.py`, `evidence_layout.py` |

All modules are under [src/literature_eval](src/literature_eval/README.md). See
[scripts](scripts/README.md) for CLI utilities and [documentation index](docs/README.md)
for protocols and review records.

### 7.3 Where to find all datasets, exact questions and raw responses

The **tracked archives** are the primary evidence. Large JSONL files are split into ordered
parts for storage, and each manifest contains the logical artifact name, ordered parts,
length and SHA-256. Use the evidence exporter to obtain complete files without manual
concatenation.

| Evidence | Tracked location | Reconstructed file (relative to `dist/evaluation-evidence/`) |
| --- | --- | --- |
| Full 100-question benchmark with references, claims, sources, labels | [Frozen benchmark](review/frozen-benchmark/manifest.json) | `benchmark/test_set.jsonl` |
| Exact original question texts | [Question-only requests](review/frozen-benchmark/final_rag_requests.jsonl) | `benchmark/requests.jsonl` |
| Dataset summary and exceptions | [Summary](review/frozen-benchmark/final_dataset_summary.json) | `benchmark/final_dataset_summary.json`, `benchmark/final_dataset_exceptions.jsonl` |
| Selected 40 documents and validation evidence | [Benchmark validation](review/benchmark-validation/manifest.json) | Restore the `benchmark-validation` snapshot separately (not included in the standard 33-snapshot analysis export) |
| Baseline raw responses (200 attempts) | [Baseline responses](review/baseline-responses/manifest.json) | `experiments/baseline/raw_responses.jsonl` |
| Functionality (25 attempts) | [Initial](review/functionality-initial/manifest.json), [continuation](review/functionality-continuation/manifest.json), [expanded](review/functionality-expanded/manifest.json) | `experiments/functionality/{initial,continuation,expanded}/` |
| Retrievability (120 attempts) | [Filename/title](review/retrievability-filename-title/manifest.json), [metadata/topic](review/retrievability-metadata-topic/manifest.json) | `experiments/retrievability/{filename-title,metadata-topic}/` |
| Repeatability (120 attempts) | [Initial](review/repeatability-initial/manifest.json), [expanded](review/repeatability-expanded/manifest.json), [corrected comparisons](review/repeatability-corrected/manifest.json) | `experiments/repeatability/{initial,expanded}/` |
| Paraphrase (60 attempts) | [Paraphrase archive](review/paraphrase-robustness/manifest.json) | `experiments/paraphrase/` |
| Multilingual (80 attempts) | [Multilingual archive](review/multilingual-robustness/manifest.json) | `experiments/multilingual/` |
| Explicit source (40 attempts) | [Explicit-source archive](review/source-explicit-robustness/manifest.json) | `experiments/source-explicit/` |
| Ragas inputs | [Prepared inputs](review/ragas-inputs/manifest.json) | `evaluation/inputs.jsonl` |
| Original Ragas score records | [Primary](review/primary-judge-approved/manifest.json), [secondary](review/dual-judge-approved/manifest.json), [corrected relevancy](review/relevancy-sensitivity-corrected/manifest.json) | Pinned review archives |
| Canonical scores | [Consolidated evidence](review/consolidated-evidence/manifest.json) | `evaluation/canonical_scores.jsonl` |
| Detailed statistics | [Statistics](review/metric-statistics/manifest.json) | `results/evidence/metric-overall.jsonl`, `metric-subgroups.jsonl`, `judge-pairs.jsonl`, `judge-agreement.jsonl` |
| Failure cases and readiness | [Integrated analysis](review/integrated-analysis/manifest.json) | `results/evidence/failure-cases.jsonl`, `readiness.json`, `system-analysis.json`, `chart-data.json` |

Predefined variant question sets are directly accessible:
[title queries](docs/retrievability-filename-title-cases.json),
[metadata/topic queries](docs/retrievability-metadata-topic-cases.json),
[initial repeats](docs/repeatability-initial-cases.json),
[expanded repeats](docs/repeatability-expanded-cases.json),
[paraphrases](docs/paraphrase-cases.json),
[translations](docs/multilingual-cases.json),
[explicit-source queries](docs/source-explicit-cases.json).
The functionality payloads are defined in the protocol and raw request records.

To restore the selected-document list, source-validation evidence and original generated
candidate records in full, use the separate snapshot restoration command:

```bash
UV_OFFLINE=1 uv run --locked python scripts/restore_frozen_artifacts.py \
  --snapshot benchmark-validation --destination dist/benchmark-development-evidence
```

This produces complete logical files under `dist/benchmark-development-evidence/benchmark-validation/`.
Original PDF files and workbook are still required for source-text re-extraction.

### 7.4 Readable evidence export

```text
dist/evaluation-evidence/
├── README.md
├── benchmark/
│   ├── test_set.jsonl
│   ├── requests.jsonl
│   └── final_dataset_*           # Summary, exceptions, distribution and manifest
├── experiments/
│   ├── baseline/
│   ├── functionality/{initial,continuation,expanded}/
│   ├── retrievability/{filename-title,metadata-topic}/
│   ├── repeatability/{initial,expanded}/
│   ├── paraphrase/
│   ├── multilingual/
│   └── source-explicit/
├── evaluation/
│   ├── inputs.jsonl
│   └── canonical_scores.jsonl
├── results/evidence/
│   ├── linked-baseline.jsonl
│   ├── metric-overall.jsonl
│   ├── metric-subgroups.jsonl
│   ├── judge-agreement.jsonl
│   ├── judge-pairs.jsonl
│   ├── robustness-pairs.jsonl
│   ├── system-analysis.json
│   ├── failure-cases.jsonl
│   ├── readiness.json
│   └── ...                       # All 17 analytical artifacts
├── figures/                      # PNG + PDF and figure manifest
├── review/                       # Required immutable dependency snapshots
├── src/ / scripts/ / docs/       # Independent reproduction code and pins
├── audit.json                    # Audit scope and limitations
└── manifest.json                 # Every exported file's length and SHA-256
```

Every leaf experiment directory contains:

| File | Meaning |
| --- | --- |
| `requests.jsonl` | Exact payload, route, question ID, record ID, retry index and trial provenance for each actual attempt |
| `raw_responses.jsonl` | Approved raw response bodies, HTTP status, transport and request provenance |
| `normalized_responses.jsonl` | Parsed results, contexts, answers and case-level diagnostics |
| `http_events.jsonl` | Request accounting, latency, retries and cache events |
| `configuration.json` | Historical experiment configuration |
| `summary.json` | Aggregated observations and coverage |
| `protocol.json` | Original predefined cases where a separate literal protocol exists |

A request row represents an attempt, not necessarily a unique question. Repeated records
in immutable archives and the descriptive export are the same observations, not additional data.

## 8. Evidence tracing, figures and integrity

To inspect a particular question, locate its `question_id` in the benchmark, inspect its
reference claims and source/page evidence, then match the `question_id` and endpoint/trial
in the desired experiment's requests and normalized responses. Use the raw record reference
to locate the precise `record_id` in raw responses. Compare its canonical metric rows by
judge role, metric, status and provenance. The failure-case file links selected cases to
the same evidence. For example, after exporting, a local shell with jq installed can run:

```bash
jq -c 'select(.question_id == "Q-090")' dist/evaluation-evidence/benchmark/test_set.jsonl
jq -c 'select(.question_id == "Q-090")' dist/evaluation-evidence/experiments/baseline/raw_responses.jsonl
jq -c 'select(.question_id == "Q-090")' dist/evaluation-evidence/evaluation/canonical_scores.jsonl
```

The ten reproducible visualizations (each PNG and PDF) are generated from the exact pinned
chart data:

| Figure stem | Content |
| --- | --- |
| `01_overall_metrics` | Mean Ragas scores with conditional intervals |
| `02_metric_distributions` | Score distributions |
| `03_subgroup_heatmaps` | Question type and difficulty |
| `04_recall_correctness` | Context recall and factual correctness association |
| `05_metric_correlations` | Metric correlations |
| `06_judge_agreement` | Matched evaluator comparison |
| `07_observed_latency` | Request latency distributions |
| `08_expected_source_robustness` | Expected-source retrieval across variants |
| `09_wording_consistency` | Repeat and paraphrase similarity |
| `10_failure_diagnostics` | Numerical, functionality and abstention diagnostics |

Open `dist/evaluation-evidence/figures/` or
`results/private/integrated-analysis/figures/` after generation. Binary figure hashes
depend on the rendering environment; the figure manifest verifies actual generated bytes
against chart-data provenance. Visual inspection is separate from integrity checks.

All 36 archive directories have descriptive names. Historical numerical identifiers and
logical artifact filenames remain inside immutable evidence so byte-for-byte reconstruction
continues to work. The [archive mapping](docs/provenance/evidence-archives.md) resolves these
identities; all original archive trees and renamed protocol bytes were preserved.

## 9. Limitations, confidentiality and further documentation

The fixed category-covering sample and question quotas do not represent all user queries.
Text extraction can distort formulas, tables and reading order; lexical absence is not proof
of corpus-wide absence. Source matches do not establish passage relevance. LLM judgments
are not independent human ground truth, and judge disagreement is retained. Historical
request timings are not controlled load measurements or service-level guarantees. The
readiness verdict is conditional, not a human UI study or production certification.
AI-assisted question construction, validation, qualitative evidence review and LLM evaluation
are part of the documented methodology.

The working repository is private because raw responses and reference evidence may contain
paper excerpts. Keep credentials, private endpoints, original PDFs, workbook and caches
out of version control. The automated credential scan is not a comprehensive rights review.
Do not publish private history or export without permission. No new target, judge or
embedding requests are required to reproduce the completed results.

| Additional documentation | Purpose |
| --- | --- |
| [Scientific evaluation report](docs/results/evaluation-report.md) | Detailed interpretation and limitations |
| [Documentation index](docs/README.md) | Complete navigation |
| [Offline reproduction guide](docs/guides/reproduce.md) | Individual commands and verification |
| [Original experimental pipeline](docs/guides/experimental-pipeline.md) | Source-to-evaluation workflow |
| [Experiment catalog](docs/experiments/README.md) | Every protocol, question set and raw archive |
| [Operating constraints](docs/guides/operating-constraints.md) | Responsible API use and confidentiality |
| [Provenance](docs/provenance/README.md) | Frozen evidence and integrity |
