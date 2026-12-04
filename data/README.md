# Data: source corpus, benchmark and request evidence

[Project home](../README.md) · [Corpus methodology](../docs/methodology/corpus-preparation.md) · [Evidence archive](../review/README.md) · [Results](../results/README.md)

## Purpose

This directory defines the local data workspace used to turn scientific papers into a
validated, frozen benchmark and collect external RAG responses. It is intentionally not a
public data dump. Original PDFs, the spreadsheet, extracted passages, working candidates,
unredacted HTTP bodies, credentials and mutable journals must remain local. The reviewed
benchmark and sanitized approved response evidence are tracked under `review/`, not here.
The `.gitkeep` only preserves the directory in a clean clone.

There are two distinct use cases:

| Task | Original PDFs/catalog | API credentials | Where to start |
| --- | --- | --- | --- |
| Inspect or reproduce the completed evaluation | No | No | Approved evidence and offline analysis |
| Reconstruct corpus and question specifications | Yes | No for local preparation | Local source files |
| Generate new questions or collect fresh responses | Yes for benchmark creation | Yes for the relevant service | Separately authorized experimental workspace |

## Directory layout

```text
data/
├── README.md
├── .gitkeep
├── source_papers/               # Ignored; original PDF collection, recursively scanned
│   ├── 001 - Example paper.pdf
│   └── ...
└── private/                     # Ignored; local working artifacts
    ├── AI Engineering Literature.xlsx
    ├── document_inventory.jsonl
    ├── catalog_normalized.jsonl
    ├── catalog_document_mapping.jsonl
    ├── validated_document_manifest.jsonl
    ├── extracted_text/
    ├── selected_documents.jsonl
    ├── question_specifications.jsonl
    ├── question_generation_candidates.jsonl
    ├── dataset_validation_candidates.jsonl
    ├── final_evaluation_dataset.jsonl
    ├── final_rag_requests.jsonl
    ├── rag_raw_responses.jsonl
    ├── literatureexplorer_attempt_ledger.jsonl
    └── experiments/             # Separate identities for new authorized trials
```

Files shown under ignored directories are generated or supplied locally; they are not
promised to exist in a fresh clone. PDF names above are illustrative. Do not copy a source ZIP
into the scan directory. Preserve the original paths and bytes for historical source checks.

## 1. Access the complete approved benchmark without source papers

From the repository root, install the locked environment and reconstruct the frozen data:

```bash
uv python install 3.11
uv sync --locked --python 3.11
UV_OFFLINE=1 uv run --locked python scripts/export_evidence.py \
  --destination dist/evaluation-evidence --internal-preview
```

Use a new destination and a clean committed checkout. This creates
`dist/evaluation-evidence/benchmark/test_set.jsonl`, the complete 100-record benchmark,
and `benchmark/requests.jsonl`, the exact question-only input set. Experiment requests,
responses and evaluation scores are in sibling folders. The export is private.

For benchmark-development records not included in the standard analysis dependency
export, restore the dedicated snapshot:

```bash
UV_OFFLINE=1 uv run --locked python scripts/restore_frozen_artifacts.py \
  --snapshot benchmark-validation --snapshot frozen-benchmark \
  --destination dist/benchmark-development-evidence
```

Restoration verifies manifest hashes and concatenates the ordered parts without changing
their bytes. Identical destinations are accepted; conflicting data are rejected.

| Approved data | Source |
| --- | --- |
| Selected documents, validated content identities, candidate questions, semantic review, numerical review and correction records | [Benchmark validation archive](../review/benchmark-validation/manifest.json) |
| Full final dataset, question-only input, counts, exceptions and input/output hashes | [Frozen benchmark archive](../review/frozen-benchmark/manifest.json) |
| Original baseline response evidence | [Baseline response archive](../review/baseline-responses/manifest.json) |
| All other experiments | [Experiment catalog](../docs/experiments/README.md) |

## 2. Original corpus input requirements

Create the local directories with `mkdir -p data/source_papers data/private results/private`.
Obtain the source collection and workbook through an authorized channel. The historical default
workbook is `data/private/AI Engineering Literature.xlsx`; another filename can be supplied
with `catalog_analysis --catalog`. Header detection accepts the following required columns
case-insensitively and can find a header after introductory rows.

| Column | Meaning |
| --- | --- |
| Num | Positive-integer catalog identifier; not a unique content identifier |
| Title | Scientific work title used for reconciliation |
| URL | Original HTTP(S) link or hyperlink; checked syntactically, not downloaded |
| Category | One category label per populated cell |

The historical workbook contains 183 populated rows, 182 unique identifiers and 28 categories.
Identifier 92 repeats; 91 subsequent mappings disagree with numeric PDF prefixes. All 183
PDF paths represent 180 distinct byte contents. Stable SHA-256 document IDs and recorded
title evidence resolve identity more reliably than the catalog number. Of 180 distinct
contents, 179 were eligible (including warnings); seed-42 category-coverage sampling
selected 40 papers representing all 28 categories.

## 3. Generate corpus and design artifacts locally

Run from the root of a separate working copy with authorized original files:

```bash
uv run --locked python -m literature_eval.document_inventory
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

The design output overrides prevent changes to tracked documentation or schemas. The
generation dry run prepares/validates inputs without dispatching model requests; it does not
produce a completed new benchmark. Consult the [experimental pipeline](../docs/guides/experimental-pipeline.md)
for authorized generation, independent validation and finalization prerequisites.

### Corpus file inventory (all paths relative to data/private/)

| File or directory | Producer | Purpose / consumer |
| --- | --- | --- |
| document_inventory.jsonl | document_inventory | Per-file path, bytes, hash, readability, pages, metadata, duplicate relationships; input to catalog and validation |
| document_inventory_summary.json | document_inventory | Aggregate inventory counts, failures and duplicates |
| catalog_normalized.jsonl | catalog_analysis | Original row provenance and normalized identifier/title/URL/category |
| catalog_summary.json | catalog_analysis | Catalog quality, duplicates and category statistics |
| category_distribution.csv / .png | catalog_analysis | Tabular and visual category frequency |
| catalog_document_mapping.jsonl | catalog_analysis | Catalog-to-PDF matching evidence and ambiguities |
| catalog_reconciliation_summary.json | catalog_analysis | Counts of conflicts, unmatched paths and duplicate contents |
| page_validation.jsonl | document_validation | Per-page extraction diagnostics |
| extracted_text/ | document_validation | One content-ID JSONL file per distinct PDF, preserving page boundaries |
| document_validation.jsonl | document_validation | Per-original-file validation and source associations |
| validated_document_manifest.jsonl | document_validation | One record per distinct content; identity, eligibility and extraction references |
| document_validation_summary.json / document_validation_issues.jsonl | document_validation | Aggregate counts and explicit review items |
| selected_documents.jsonl | document_sampling | Selected 40 content identities, categories and source provenance |
| document_sampling_config.json / document_sampling_summary.json | document_sampling | Seed, configuration, allocation and selected coverage |
| sampling_category_distribution.csv / .png | document_sampling | Eligible-population vs sampled category distribution |

### Benchmark development artifacts

| File | Purpose |
| --- | --- |
| question_design_config.json | Input fingerprints and deterministic design policy |
| document_question_suitability.jsonl | Local evidence opportunities and suitability constraints |
| question_specifications.jsonl | Planned slots, source identities, type, difficulty and reasoning requirements; no actual question/reference yet |
| question_design_summary.json / question_design_distribution.csv | Allocation and planned coverage |
| revised_question_specifications.jsonl | Recorded source/relationship adjustments during candidate generation |
| question_generation_candidates.jsonl | Structured candidate questions, references, claims, evidence and concerns; not validated ground truth |
| question_generation_attempts.jsonl / question_generation_http_events.jsonl | Candidate-generation decisions and request accounting |
| question_generation_issues.jsonl / question_generation_revalidation.jsonl | Failures, remaining concerns and offline revalidation |
| unanswerable_question_checks.jsonl | Corpus investigations and expected behavior proposals |
| question_generation_summary.json / question_generation_config.json | Candidate coverage, settings, prompt/input fingerprints and request usage |
| dataset_validation_candidates.jsonl | Separate candidate copy for reviewed corrections |
| dataset_validation_results.jsonl / dataset_validation_issues.jsonl | Semantic outcomes and unresolved problems |
| dataset_validation_config.json / dataset_validation_summary.json / dataset_validation_http_events.jsonl | Validation fingerprints, outcomes and cumulative attempts |
| dataset_validation_pdf_review.jsonl | Numerical evidence review checklist, not proof of visual inspection |
| dataset_validation_pdf_review_decisions_phase1_7.jsonl | Recorded original-PDF visual-review decisions |
| dataset_validation_unanswerability_reviews_phase1_7.jsonl | Wording-specific corpus investigations |
| dataset_validation_phase1_7_changes.json / dataset_validation_revalidation_plan.json | Historical correction provenance and revalidation handoff |

Historical filenames in this table are retained for exact compatibility with existing
artifacts and runner contracts. They should not be renamed or edited in an approved snapshot.

## 4. Final benchmark and request contract

The [final record schema](../schemas/final_evaluation_record.schema.json) is the authoritative
structural contract for the frozen test set. The benchmark contains:

| Question type | Count |
| --- | ---: |
| Conceptual | 20 |
| Paper-specific | 25 |
| Comparative | 20 |
| Multi-hop | 15 |
| Numerical/technical | 10 |
| Unanswerable | 10 |

Difficulty: 30 easy, 40 medium, 30 hard. There are 90 answerable and ten unanswerable
questions, 270 essential reference claims, 16 numerical review records, 98 schema-valid
semantic passes and two explicitly source-reviewed structured-output exceptions.
Unanswerable references remain null rather than fabricated.

| Final file | Meaning |
| --- | --- |
| final_evaluation_dataset.jsonl | Full records: question, reference, claims, source identity/page evidence, expected behavior, metric applicability and acceptance provenance |
| final_rag_requests.jsonl | Exactly question_id and question; question ID stays local |
| final_dataset_summary.json | Counts, coverage, validation methods and limitations |
| final_dataset_manifest.json | Input/output byte lengths and SHA-256 |
| final_dataset_exceptions.jsonl | Documented Q-092 and Q-096 structured-output exceptions |
| final_dataset_distribution.csv | Auditable distributions |

The target receives only question text, encoded according to its endpoint. Reference
answers, supporting passages, expected behavior, labels and judge prompts are never sent
to the target. Retrieval and generation are collected independently.

## 5. Raw response and experiment data

The baseline collector writes `rag_raw_responses.jsonl`, `rag_collection_results.jsonl`,
`rag_http_events.jsonl`, `rag_collection_summary.json`, `rag_collection_config.json`,
`rag_response_schema_observations.json` and `rag_collection_issues.jsonl`. Raw records
preserve request/response correspondence, status and original approved body (including
encoded transport content); normalized rows preserve answers, contexts, source/citation
metadata and parse status. A successful HTTP status is not automatically semantic success.

The local persistent `literatureexplorer_attempt_ledger.jsonl` is authoritative for
dispatch accounting and must never be recreated from an incomplete historic journal to
regain budget. The completed study used 645 target attempts, including one retry.
Separate trial identities are required for new authorized measurements. Use the
[collection protocol](../docs/methodology/response-collection.md) for all safeguards.

## 6. Data handling rules and troubleshooting

- A clean clone with no PDFs or private data is normal; use frozen evidence for reproduction.
- If inventory cannot find the corpus, verify the extracted PDF path, not the archive name.
- If catalog matching is ambiguous, review source titles and content hashes rather than force a numeric match.
- A schema-valid question is not necessarily factually supported; inspect evidence and recorded validation.
- Do not silently drop malformed records, infer missing metadata, fill missing scores with zero or change frozen references.
- JSONL is UTF-8 with physical LF record separators; embedded Unicode separators can occur inside JSON strings.
- Do not commit local source material, credentials or caches; automated scans are not rights clearance.

See [schemas](../schemas/README.md), [prompts](../prompts/README.md),
[implementation](../src/README.md) and [repository reproduction](../docs/guides/reproduce.md).
