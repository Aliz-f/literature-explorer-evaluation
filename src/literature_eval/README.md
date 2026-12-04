# LiteratureExplorer evaluation package: implementation reference

[Source overview](../README.md) · [Project home](../../README.md) · [Data](../../data/README.md) · [Scripts](../../scripts/README.md) · [Tests](../../tests/README.md)

## Scope and usage

This package implements the scientific evaluation, not the target RAG backend.
The package boundary is defined in [pyproject.toml](../../pyproject.toml);
Python 3.11 and the locked dependency set are required. The module
[__init__.py](__init__.py) marks the package. CLI modules are invoked using
`uv run --locked python -m literature_eval.<module>` from the repository root.
Library-only modules are imported by runners; they are not standalone workflows.

Two categories of operation must remain separate:

| Operation | Required inputs | Network behavior |
| --- | --- | --- |
| Reproduce completed analysis | Verified tracked archives and locked environment | No new target/judge/embedding requests |
| Construct a new corpus benchmark | Original local PDFs/catalog and local intermediate artifacts | Inventory/design are offline; actual model generation and semantic validation require authorized model access |
| Run a fresh API evaluation | Approved benchmark, exact protocol, authorized credentials and ledger | Live requests only through the supported gated runners |

## 1. Complete module reference

### Corpus preparation

| Module | Interface | Principal input | Responsibility / output |
| --- | --- | --- | --- |
| [document_inventory.py](document_inventory.py) | CLI | Local PDF files | Deterministic inventory/summary: hashes, metadata, readability, duplicates and per-file errors. |
| [catalog_analysis.py](catalog_analysis.py) | CLI | Workbook + inventory | Normalized catalog, category CSV/PNG, mapping and reconciliation; preserves ID/title disagreement rather than guessing. |
| [document_validation.py](document_validation.py) | CLI | Inventory, catalog/mapping and PDF tree | Page extraction, metadata and identity corroboration, eligibility, content manifest and issues; optional source rehash. |
| [document_sampling.py](document_sampling.py) | CLI | Validated content manifest and validation summary | Seeded 40-document category-covering sample, sampling configuration, coverage and distributions. |

### Benchmark construction and validation

| Module | Interface | Principal input | Responsibility / output |
| --- | --- | --- | --- |
| [question_design.py](question_design.py) | CLI | Selected documents, sample pins, catalog, manifest and page text | Deterministic specifications and quotas; no generated questions or references. Writes design/config/schema outputs. |
| [evidence_preparation.py](evidence_preparation.py) | Library | Specifications, document metadata and local extracted text | Selects bounded non-vector evidence passages and investigates corpus wording/answerability; supports generation. |
| [question_generation.py](question_generation.py) | CLI: dry run / live | Specifications, selected documents, manifest, extracted text, versioned prompts/schema | AI-assisted candidate construction, repair, local checks, preliminary screen, request cache, issues, summary and fingerprints. |
| [candidate_validation.py](candidate_validation.py) | Library | Candidate schema, source text and specification | Validates normalized candidate shape, evidence links, exact quotation presence, semantic constraints and reported concerns. |
| [dataset_validation.py](dataset_validation.py) | CLI: offline / live | Candidate copy, original source evidence, validation prompt/schema, local reviews | Independent semantic assessment, structural checks, numerical review gates and validation outputs; does not invent successful verdicts. |
| [dataset_finalization.py](dataset_finalization.py) | CLI: offline, gated | Reviewed candidate copy, semantic results, numerical/source reviews and exceptions | Frozen final benchmark, question-only requests, dataset summary/distribution, acceptance exceptions and hash manifest. |

### Configuration, transport and evaluation

| Module | Interface | Principal input | Responsibility / output |
| --- | --- | --- | --- |
| [config.py](config.py) | Library | Local environment and optional .env | Separate validated RAG and Lehmus settings; redacted representations; no network on validation. |
| [rag_client.py](rag_client.py) | Library, live on dispatch | Authorized endpoint settings, trial payload, ledger and cache | Bounded HTTP transport, exact payload/cache identities, persistent cross-process request accounting, raw/normalized response parsing, distinct errors. |
| [lehmus_client.py](lehmus_client.py) | Library, live on dispatch | Authorized OpenAI-compatible evaluation settings | Structured completion client, bounded retries, journal/cache and budget; separates invalid structured output from transport success. |
| [rag_collection.py](rag_collection.py) | CLI: dry run / live | Frozen dataset, request texts and manifest; target config for live | Verifies question correspondence, independently collects retrieval/generation, records raw bodies, status, contexts, timings and summary. |
| [ragas_evaluation.py](ragas_evaluation.py) | CLI: prepare/dry run / live | Frozen dataset, normalized/raw response copies, judge/embedding settings for live | Prepares records; metric routing, Ragas 0.4.4, conditional applicability, structured abstention, bounded evaluation transport, checkpoints and journals. |
| [canonical_results.py](canonical_results.py) | Library | Approved score snapshots and corrected relevancy provenance | Canonical JSONL/CSV view, selects approved active records, keeps N/A/missing/failure separate from numeric scores. |

### Black-box experiments and diagnostics

| Module | Interface | Principal input | Responsibility / output |
| --- | --- | --- | --- |
| [system_analysis.py](system_analysis.py) | CLI: offline | Approved baseline responses, source identities and request journal | Baseline HTTP success, latency, context comparison, duplicates and expected-source matches. |
| [system_functionality.py](system_functionality.py) | CLI: dry run / live | Four initial input cases, frozen baseline, ledger | Initial blank/nonsense/out-of-domain tests, raw records and controlled failure accounting. |
| [system_functionality_continuation.py](system_functionality_continuation.py) | CLI: dry run / live | Pinned initial partial run and remaining cases, exact ledger state | Narrow documented continuation; preserves original failure/retry and does not repeat completed cases. |
| [system_functionality_expansion.py](system_functionality_expansion.py) | CLI: dry run / live | Eight additional cases, previous evidence and exact ledger | Additional whitespace, numeric/symbol, general, greeting, ambiguous and unrelated input probes. |
| [system_retrievability.py](system_retrievability.py) | CLI: dry run / live | Fixed filename/title protocol and expected papers | 40 title-targeted retrieval-only probes; source hits, reciprocal rank and raw evidence. |
| [system_retrievability_expansion.py](system_retrievability_expansion.py) | CLI: dry run / live | Metadata/topic protocol and source evidence | 80 additional retrieval-only probes; strategy-specific and combined source diagnostics. |
| [system_consistency.py](system_consistency.py) | CLI: dry run / live | Ten frozen questions, original baseline and prior evidence | Two fresh trials on both routes, 40 attempts; comparisons of answers, contexts and sources. |
| [system_consistency_reanalysis.py](system_consistency_reanalysis.py) | Historical gated offline CLI | Original repeatability archive and historical ledger at required state | Corrected comparison logic; writes new corrected artifacts without touching original live responses. |
| [system_consistency_expansion.py](system_consistency_expansion.py) | CLI: dry run / live | 20 additional questions and corrected prior results | 80 fresh attempts, combined 30-question cohort and comparison metrics. |
| [system_paraphrase.py](system_paraphrase.py) | CLI: dry run / live | Fixed 30 variants and frozen matched cohort | 60 attempts; lexical answer/context comparisons, expected-source transitions and timing. |
| [system_multilingual.py](system_multilingual.py) | CLI: dry run / live | 20 questions in Finnish/Persian and matched English baseline | 80 attempts, source retrieval transitions and language-response diagnostics; lexical overlap is not semantic equivalence. |
| [system_source_explicit.py](system_source_explicit.py) | CLI: dry run / live | 20 source-explicit variants, frozen originals and prior pins | 40 attempts, source-hit and answer/context comparison; explicit document names without changing baseline questions. |
| [system_experiment_synthesis.py](system_experiment_synthesis.py) | CLI: offline | Approved system experiment archives and pins | Primary aggregate JSON/CSV and request accounting. |
| [system_robustness_analysis.py](system_robustness_analysis.py) | CLI: offline | Approved experiment/synthesis evidence | Supplementary functionality, source transitions and per-route robustness aggregates. |

### Evidence integrity and integrated analysis

| Module | Interface | Principal input | Responsibility / output |
| --- | --- | --- | --- |
| [artifact_integrity.py](artifact_integrity.py) | Library | Archive manifest and ordered parts | Strict byte-length/SHA-256 verification, verified artifact model and conflict-safe atomic restoration. |
| [archive_approval.py](archive_approval.py) | CLI: inspect / gated approve | Selected approved archive, expected manifest fingerprint | Explicit approval-pin inspection/writing for supported archives; not a routine reproduction step. |
| [historical_paths.py](historical_paths.py) | Library | Historical serialized identifiers and named paths | Reversible archive mapping, ambiguity rejection and approval-file resolution; no evidence bytes changed. |
| [baseline_integrity_audit.py](baseline_integrity_audit.py) | Library | Approved frozen dataset, raw/normalized response and canonical scores | Cross-artifact consistency, fingerprints and applicability audit. |
| [evidence_layout.py](evidence_layout.py) | Library | Approved experiment artifacts and mapping | Readable filename mapping, exact attempt payload projection, original byte reconstruction. |
| [evidence_consolidation.py](evidence_consolidation.py) | CLI: offline | Approved benchmark, scores, baseline and system archives | Seven evidence artifacts: linked baseline, canonical scores, cases, probes, robustness trials/pairs and manifest. |
| [metric_statistics.py](metric_statistics.py) | CLI: offline | Consolidated evidence and pinned judge sources | Five statistical artifacts: overall/subgroup rows, pair rows, agreement and summary; conditional bootstrap and calibration sensitivity. |
| [integrated_analysis.py](integrated_analysis.py) | CLI: offline | Consolidated/statistical evidence and system pins | Five analytical artifacts: system analysis, 13 selected cases, readiness, chart data and manifest. |
| [evaluation_visualization.py](evaluation_visualization.py) | CLI: offline | Pinned chart data and final analysis | Ten PNG/PDF figure pairs, figure manifest and optional verification of existing figure bytes. |

## 2. Dependency order and data contracts

### Corpus and benchmark

Inventory operates on the original PDF tree; catalog analysis uses the inventory to
reconcile workbook rows with PDF paths. Document validation extracts page text,
corroborates document identity and creates one stable content record per exact SHA-256.
Sampling uses eligible content records and local text provenance to choose the fixed
40-document category-covering sample. Question design consumes those selected identities
and writes 100 planned slots. Evidence preparation and generation use local passages,
versioned prompts and candidate schema. Candidate and semantic validation preserve
source/page links and uncertain or failed outcomes; numerical review uses recorded
original-PDF evidence. Finalization checks the full accepted set and produces the
frozen reference dataset and question-only request view.

The [data guide](../../data/README.md) lists actual filenames. The
[schemas](../../schemas/README.md) and [prompts](../../prompts/README.md) describe
the structured lifecycle. The final reference set is not dynamically rebuilt during
evaluation, and target answers are not used to construct it.

### Target collection and evaluation

The collector validates exact approved benchmark/request hashes before permitting
requests. The target receives question text only: generation as one user message,
retrieval as a query. Request identities retain experiment, question, trial, route,
payload fingerprint and service identity; a same-trial successful cache hit is not a
new dispatch. Actual attempts, retries and stop reasons remain in the journal and
persistent ledger. Unknown response shapes and invalid/empty generation are explicit
failures, not silently cached as successes.

Ragas preparation verifies raw and normalized data correspondence and keeps the
independent retrieval and actual generation-associated contexts separate. Reference
precision/recall use independent retrieval contexts; faithfulness uses exposed
generation contexts; factual correctness uses response/reference claims; answer
relevancy uses question/answer and evaluation embeddings. The 90 answerable items
have the standard metric grid; the ten unanswerable items receive separate structured
behavior assessments and conditional metrics where appropriate. Checkpoints retain
configuration identity and null/non-applicable status. Corrected relevancy sampling
preserves the original scores and uses a distinct approved result identity.

### Experiment and analysis layers

The system runners reuse the frozen baseline for matched comparisons and preserve
fresh trial identities. Functionality, document retrieval, repeatability, paraphrase,
multilingual and explicit-source probes measure observable behavior rather than
hidden infrastructure. Source IDs, lexical overlap, response success and latency
do not by themselves establish correctness or causality.

Offline synthesis reads pinned artifacts and uses the original denominators.
Consolidation joins observation IDs, canonical scores, raw references and source
provenance. Statistics compute descriptive groups and paired judge comparisons,
including deterministic conditional bootstrap intervals. Integrated analysis assembles
system diagnostics, selected failure cases and a qualitative readiness assessment.
Figure generation consumes the pinned chart-data identity, not live model output.

## 3. Execute supported offline analysis

```bash
uv sync --locked --python 3.11
export UV_OFFLINE=1
uv run --locked python -m literature_eval.system_analysis
uv run --locked python -m literature_eval.system_experiment_synthesis
uv run --locked python -m literature_eval.system_robustness_analysis
uv run --locked python -m literature_eval.evidence_consolidation
uv run --locked python -m literature_eval.metric_statistics
uv run --locked python -m literature_eval.integrated_analysis
uv run --locked python -m literature_eval.evaluation_visualization
```

The [results README](../../results/README.md) maps output directories, every final
analytical artifact and figure. Approved archive bytes are not overwritten.
Use the following to verify fresh derivations:

```bash
for module in evidence_consolidation metric_statistics integrated_analysis; do
  uv run --locked python -m "literature_eval.$module" --verify-export
done
uv run --locked python -m literature_eval.evaluation_visualization --verify-only
```

The three analysis modules also expose `--verify-only` for computation/checking
without normal materialization. The visualization verifier expects generated local
figure files and validates their manifest against chart-data provenance.

## 4. Original benchmark construction interfaces

Use a distinct workspace with original input files, as explained in the
[data guide](../../data/README.md). The following are the local preparation steps:

```bash
uv run --locked python -m literature_eval.document_inventory
uv run --locked python -m literature_eval.catalog_analysis --source-dir data/source_papers
uv run --locked python -m literature_eval.document_validation --verify-hashes
uv run --locked python -m literature_eval.document_sampling --sample-size 40 --seed 42
uv run --locked python -m literature_eval.question_design \
  --methodology-output data/private/question-design-generated.md \
  --evaluation-schema-output data/private/evaluation-question-generated.schema.json \
  --specification-schema-output data/private/question-specification-generated.schema.json
uv run --locked python -m literature_eval.question_generation --dry-run
```

Actual generation requires approved model settings and explicit pilot/resume execution.
Dataset validation needs generated candidate inputs and recorded review evidence;
the deterministic finalizer refuses unresolved acceptance gates. Consult the
[experimental pipeline](../../docs/guides/experimental-pipeline.md) for those historical
commands, not a promise that a new arbitrary corpus can be processed unchanged.

## 5. Live-run boundaries

The target and evaluation configuration are separate. A local `.env` may be
created from [the example](../../.env.example); never commit actual credentials.
The completed target study used 645 historical attempts, under a fixed 900-attempt
ledger cap. The current repository is an approved historical study, not authorization
to perform the remaining calls. Lehmus evaluation and benchmark generation have
separate request accounting.

For the original system-runner interfaces, use `--help`. Live system modules have
explicit `--dry-run` and `--execute` modes. Historical dry runs can require original
local ledger state and exact prior inputs, so they are not the clean-clone reproduction
path. Ragas uses explicit preparation, pilot/full evaluation, judge and dry-run modes.
Do not invoke historical continuation or correction runners against a later ledger.
Do not bypass fixed cohort, budget, identity or manifest gates to make a run proceed.

## 6. Integrity and maintenance

The archive resolver translates descriptive directory names to original serialized
identities; the artifact verifier checks physical parts before reconstructing logical
bytes. Normalized records are never substituted for raw transport evidence. The
baseline audit and approval pins protect original dataset/score identity. The export
mapping gives readable copies without mutating approved bytes.

For new code:
1. Separate pure functions and offline analysis from live dispatch.
2. Keep input validation, status/denominator policy and source provenance explicit.
3. Preserve atomic output, safe paths and no-overwrite behavior.
4. Add tests for malformed inputs, missing observations, accounting, cache identity
   and deterministic output as applicable.
5. Update the relevant protocol and directory guide; new empirical work needs new
   approved provenance rather than a replacement of historical evidence.

Run from repository root:

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
UV_OFFLINE=1 uv run --locked python scripts/run_offline_tests.py
bash scripts/verify_offline.sh
```

See [tests](../../tests/README.md) for the complete test inventory and
[archive catalog](../../review/README.md) for exact evidence locations.
