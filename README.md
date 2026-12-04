# LiteratureExplorer Evaluation

A reproducible, black-box evaluation of LiteratureExplorer, a scientific-paper RAG system, for the AI Engineering course (IC00BD87-3002), University of Oulu.

## Objective

Assess retrieval quality, generated answers, and observable API behaviour, then provide evidence-based recommendations about readiness for a user interface. The system uses Titan Text Embeddings v2 for retrieval and Amazon Nova Lite v1:0 for generation. The completed baseline uses Ragas and separate Lehmus AI judge models.

## Status

Phases 1.1–1.8 and 2.1–2.4 are complete: 100 generation and 100 independent-retrieval responses are
frozen and approved. Phase 3.1 compatibility checks passed 6/6 with 14 Lehmus LLM and two embedding
requests, all HTTP 200. Both judges have completed all 456 applicable standard Ragas scores and ten abstention assessments;
the primary judge additionally completed 93 direct-relevancy assessments. The baseline evaluation
and integrity audit are complete. The corrected reverse-generation sampling sensitivity check is complete (186/186). The complementary
secondary calibration completed 22/22 assessments, meeting 15/16 fixed expectations.
Phase 3 results are approved and pinned in [the freeze manifest](docs/phase3-freeze.json). See [Phase 3 review](docs/phase3-review.md).
The pre-Phase-4 audit and hardening are complete for the agreed scope. Final local verification on
implementation commit `ad92b09` passed 205/205 offline tests, Ruff lint, and formatting for all
73 Python files checked. The follow-up verified 79 frozen artifacts across 16 snapshots,
38 restorable artifacts, and 1,113 canonical evaluation rows; approved scores and frozen
inputs are unchanged. H1, H2, H3, H5, and H6 were implemented and tested; H4 and H7 remain
intentionally deferred. GitHub Actions reported failures without accessible job details;
the approval at that time was based on successful locally reported checks. The later Phase 5
clean-checkout CI pass is documented below.

**Completed Phase 4 experiments:** Phase 4.1 offline baseline analysis is complete and
locally verified (213 tests passed; the formatting commit is `292c071`). Both routes returned
100/100 HTTP 200 and parsed responses; median historical latencies were 1.025 s (generation)
and 0.334 s (retrieval). Each route observed 37/40 selected documents, and 98/100 paired
context arrays were identical. The Phase 4.1 archive was independently hash-verified.
Initial Phase 4.2 is complete and independently reviewed: eight endpoint cases, nine reconciled
attempts, four expectations met. Both routes rejected empty input, misclassified blank-query
validation failures as HTTP 502, and generation abstained appropriately on punctuation and
out-of-domain input despite irrelevant retrieval. See [the combined review](docs/phase4-functionality-review.md).
Initial Phase 4.3 is complete: all 40 retrieval requests returned HTTP 200; 37 expected documents
were matched at rank one (MRR 0.925), and the same three documents remained unobserved.
See [the verified review](docs/phase4-retrievability-review.md). Phase 4.4 consistency is complete
for the 30-question descriptive sample: 120 fresh requests, 44/90 exact answer comparisons,
176/180 ordered text/source comparisons equal. See [combined review](docs/phase4-consistency-review.md).
The [supplementary functionality review](docs/phase4-functionality-expansion-review.md) is complete:
24 combined endpoint cases; six nonempty whitespace cases returned HTTP 502.
[Supplementary retrievability](docs/phase4-retrievability-expansion-review.md) is complete and independently reviewed:
80 successful supplementary probes, 107/120 combined target hits, MRR 0.865278, 37/40 unique
selected documents observed; the same three documents remained unobserved.
[Phase 4.5 paraphrase robustness](docs/phase4-paraphrase-review.md),
[Phase 4.6 multilingual robustness](docs/phase4-multilingual-review.md), and
[Phase 4.7 source-explicit evaluation](docs/phase4-source-explicit-review.md) are complete and
independently reviewed. Both Phase 4.8 and 4.8.1 offline syntheses are complete, verified and
explicitly pinned. All target experiments are complete at 645 cumulative LiteratureExplorer
requests. Phase 4 is closed for the agreed experimental and evidence scope; see the
[closure and verification record](docs/phase4-closure.md) for all 14 snapshots, results, approvals
and successful final local regression sign-off (284 tests, Ruff lint and formatting for 122 files). Remote CI had not yet passed at Phase 4 closure; the subsequent Phase 5 CI pass is documented below.
See the [Phase 4 experiment plan](docs/phase4-plan.md) for the proposed sequence, offline
commands, acceptance criteria and accounting. The final verified LiteratureExplorer accounting is
645 requests: 200 baseline plus 25 Phase 4.2, 120 Phase 4.3, 120 Phase 4.4, 60 Phase 4.5,
80 Phase 4.6 and 40 Phase 4.7. No further live experiments are required. Mocked test output does
not represent live requests. No additional target or judge calls were made
during hardening. See [the audit report](docs/pre-phase4-audit.md) and
[the evaluation log](docs/evaluation-log.md) for verification evidence and limitations.

## Evaluation roadmap

| Phase | Deliverable | Status |
| --- | --- | --- |
| 1. Create a test dataset | Source-traceable questions and reference answers | Complete (Phase 1.8) |
| 2. Send questions to the RAG system | Cached raw responses and request metadata | Complete (Phase 2.4) |
| 3. Evaluate the outputs using Ragas | Per-question metric scores and judge validation | Complete (Phase 3.7.5; results frozen) |
| Pre-Phase-4 hardening | Verified safeguards and regression tests | Complete (agreed scope; locally verified) |
| 4. Test the overall system | Black-box test results | Complete; evidence approved and final local checks passed |
| 5. Analyze the results | Statistics, failure analysis and recommendations | Complete; all eight subphases, verified archives and passing full offline CI |
| 6. Write a report | Report and reproducible submission | 6.1–6.4 draft complete; 6.5–6.6 implemented; 6.7–6.8 pending |

See [evaluation plan](docs/evaluation-plan.md), [Phase 4 experiment plan](docs/phase4-plan.md) and [assignment constraints](docs/assignment-constraints.md) for scope and operating rules.

**Current stage:** Phase 5 is complete and merged into `main`. All eight subphases and the three private
archives (`review/phase5.1`, `review/phase5.2.4`, `review/phase5.5.8`) are verified. The [successful clean-checkout run 47298891964](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47298891964) at `0074e97` passed 302 tests without skips, Ruff lint and formatting (132 Python files), all
36 review snapshots (195 artifacts, 416 physical parts), and all three Phase 5 export comparisons.
The cumulative accounting is 645 target attempts and zero new Phase 5 requests. See the
[closure record](docs/phase5-closure.md), [roadmap](docs/phase5-plan.md) and
[integrated results review](docs/phase5-results-review.md). Phase 6.1–6.4 report planning and drafting are complete on `phase6`; see the
[Phase 6 plan](docs/phase6-plan.md), [evidence map](docs/report-evidence-map.md) and
[report draft](report/evaluation-report-draft.md). Appendix and submission staging tools are implemented; see [figure selection](docs/phase6-appendix.md) and [staging instructions](docs/phase6-submission.md). Final visual review, credential audit, template rendering and submission remain pending. The local report figure files still require local verification
and visual inspection before report use; the figure renderer and temporary outputs passed CI.

For the complete local equivalent of GitHub Actions (including all historical review snapshots), run
`bash scripts/verify_offline.sh` with uv installed. No live evaluation credentials are required.

For read-only offline verification of all Phase 5 archives after `uv sync --locked`:

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
uv run --locked python -m literature_eval.phase5_evidence --verify-export
uv run --locked python -m literature_eval.phase5_statistics --verify-export
uv run --locked python -m literature_eval.phase5_final_analysis --verify-export
```

Local figures are intentionally ignored by Git; their 20 PNG/PDF files and manifest can be
generated and checked using the commands in the roadmap. Do not re-export approved snapshots
or repeat any live experiments. See the closure record for the successful verification and historical CI diagnostics.

## Local setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first. The project targets Python 3.11 (managed by uv through `.python-version`).

From the repository root:

```bash
uv python install 3.11
uv sync --locked
# Create .env only if it does not already exist:
[ -e .env ] || cp .env.example .env
```

On Windows PowerShell, use `if (-not (Test-Path .env)) { Copy-Item .env.example .env }`.

Fill in `.env` locally from the private assignment instructions. Never commit credentials or either API base URL. Access to Lehmus AI requires the University of Oulu network or VPN.

Dependencies and Ruff configuration are declared in `pyproject.toml`; `uv.lock` pins the approved
Python 3.11 evaluation environment. `instructor` and `tiktoken` are explicit direct dependencies at
their already-approved locked versions. Use `uv sync --locked` and `uv run --locked` for current
verification and evaluation work. Commands such as `uv lock`, `uv add`, and `uv remove`
change or may change the approved environment; they are development operations, not current
setup steps. Do not run them against the approved baseline without a separately reviewed
dependency change. No dependency changes are needed for the completed Phase 5 analysis or its verification.


## Publish evaluation artifacts for GitHub review

The working repository is private. Keep it private: review snapshots may include source excerpts,
reference answers, raw model responses, and research provenance. Do not make its history public.
Use a separately sanitized submission repository or ZIP for public distribution.

The commands below are historical examples of how approved snapshots were exported, not current
instructions to repeat those runs or commits. Existing snapshot identities are immutable.
For new Phase 4 evidence, use a separately approved new review identity after inspecting it.

```bash
uv run python scripts/export_review_artifacts.py --phase 1.7
git add review/phase1.7/
git diff --cached --stat
git commit -m "Publish Phase 1.7 review snapshot"
git push origin phase1
```

The exporter selects Phase 1.7 candidates, results, summary, issues, configuration, HTTP journal,
numerical review, revalidation plan and unanswerability records, plus available supporting
artifacts. It includes cached raw responses only for current invalid semantic results, matched
by exact request provenance, unless `--no-invalid-cache` is specified. The manifest at
`review/phase1.7/manifest.json` lists each original file, its SHA-256, size and ordered parts.
Files larger than 256 KiB are split into UTF-8 parts, preferably at line boundaries; concatenate
parts in manifest order to recover the exact original bytes. Review snapshots do not replace
local inputs or outputs.

Phase 1.8 has a dedicated preset:

```bash
uv run python scripts/export_review_artifacts.py --phase 1.8
```

It exports the final dataset, question-only request set, summary, final manifest, documented
exceptions and distribution CSV. Commit the corresponding review directory on your working branch.
Do not export the original PDF collection, catalog workbook, full extracted text, entire caches, or
credentials. Existing ignore rules remain unchanged. The exporter checks for configured secret
values, private API endpoints, and several sensitive field names; this is a safeguard, not a
guarantee of complete secret detection. Inspect the exported content before committing. Do not use
a public repository for these intermediate snapshots.

Phase 2.2 has a preset for the seven collection artifacts. It sanitizes configured secrets and the
private endpoint in the review-only copy without changing local raw responses:

```bash
uv run python scripts/export_review_artifacts.py --phase 2.2
```

See [LiteratureExplorer response collection](docs/rag-collection.md) for frozen-input verification,
pilot/resume commands, request accounting, cache identity, response parsing and limitations.

## Development checks

Run the offline tests, linter and formatter from the repository root:

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
```

Run the complete offline integrity workflow with no API credentials. Verify the pinned freeze
first (H4 is deferred):

```bash
uv run --locked python scripts/analyze_phase3.py --verify-freeze \
  --output results/private/pre_phase4_freeze_verification.json
uv run --locked python scripts/verify_pre_phase4.py \
  --output results/private/pre_phase4_consistency.json
uv run --locked python scripts/build_canonical_results.py \
  --output results/private/pre_phase4_canonical
uv run --locked python scripts/restore_frozen_artifacts.py \
  --destination /tmp/literature-eval-restored --verify-only
uv run --locked python scripts/verify_historical_provenance.py
uv run --locked python scripts/run_offline_tests.py -q
```

Before any later target-system experiment, inspect the existing ignored, project-wide ledger.
Final verified accounting is 645 target requests. The initialization command below
verifies an existing ledger or initializes a genuinely unused workspace from the approved journal.
Do not recreate a missing ledger or initialize an independent clone after live attempts without
explicit accounting reconciliation; the historical 200-attempt journal is not a record of later
reservations. Collection fails closed on absent, empty, or inconsistent ledger state.

```bash
uv run --locked python scripts/initialize_target_budget.py
```

Development-only commands (modify source files; not required for baseline verification):

```bash
uv run --locked ruff check --fix .
uv run --locked ruff format .
```

## Historical Phases 1–3 procedures

The sections below preserve the original implementation and experimental workflow for provenance.
Phases 1–3 are already approved. Do not rerun live generation, validation, target collection,
calibration, or Ragas evaluation commands; do not overwrite frozen artifacts. Offline procedures
are retained for reproducibility, not a requirement to repeat completed work. Use the current
verification commands above. Any new experiment requires a separate approved scope and outputs.

## Phase 1.6 corrective repair

Phase 1.6 repair is targeted: accepted historical candidates are preserved, while the offline screen
records current failures separately before any repair request. New completions receive bounded local
evidence passages with application-assigned IDs; the client resolves their exact text and provenance
locally. Run a no-network audit first, then explicitly target unresolved IDs if credentials and the
separate cumulative budget permit it:

```bash
uv run python -m literature_eval.question_generation --resume --dry-run --maximum-total-api-attempts 400
# Historical live repair command — do not rerun:
# uv run python -m literature_eval.question_generation --resume --question-id QSPEC-008 --maximum-total-api-attempts 400
```

`question_generation_http_events.jsonl` is an append-only private journal of actual HTTP attempts;
cache hits are not events and never add cached token usage to consumption.

## Phase 1.1: document inventory

Place the extracted source documents under `data/source_papers/`. The supplied original catalog is
`data/private/AI Engineering Literature.xlsx`: it contains one worksheet, a title row, the columns
`Num`, `Title`, `URL`, and `Category`, 183 populated catalog entries, and 182 unique identifiers.
These private inputs are ignored by Git.

Create the inventory from the repository root:

```bash
uv run python -m literature_eval.document_inventory
```

The default command recursively reads `data/source_papers/` and writes these unreviewed, ignored
artifacts:

- `data/private/document_inventory.jsonl`: one deterministic JSON record per file, including its
  relative path, size, SHA-256 hash, readability, errors, duplicate relationship, and PDF page and
  metadata fields.
- `data/private/document_inventory_summary.json`: collection counts, bytes, formats, PDF
  readability and pages, exact duplicates, missing PDF metadata, and discovery errors.

Paths and processing settings are configurable. Output paths should remain outside the source tree:

```bash
uv run python -m literature_eval.document_inventory \
  --source-dir data/source_papers \
  --inventory-output data/private/document_inventory.jsonl \
  --summary-output data/private/document_inventory_summary.json \
  --progress-every 10
```

The command resolves output and atomic temporary paths before document discovery. It rejects paths
inside the source tree (including paths reached through symbolic links), identical inventory and
summary destinations, and any collision between requested and temporary outputs.

Run `uv run python -m literature_eval.document_inventory --help` for all options. Hashing is
streamed in 1 MiB chunks by default; files are processed individually and in sorted relative-path
order. A PDF is readable when PyMuPDF can open it without a password and load every page. The
missing-metadata count includes PDFs lacking either an embedded title or author value. Duplicate
file counts exclude the first (canonical) path in each exact SHA-256 group.

## Phase 1.2: catalog analysis

Phase 1.2 normalizes the original Excel catalog, reports catalog and category quality, and
reconciles catalog rows with the Phase 1.1 inventory. It requires these ignored local inputs:

- `data/private/AI Engineering Literature.xlsx`
- `data/private/document_inventory.jsonl`
- `data/source_papers/` (protected source root; PDF contents are not read by this phase)

Run the analysis from the repository root:

```bash
uv run python -m literature_eval.catalog_analysis --source-dir data/source_papers
```

The command writes six unreviewed, Git-ignored artifacts under `data/private/`:

- `catalog_normalized.jsonl`: one record per populated catalog row.
- `catalog_summary.json`: workbook structure, quality findings, duplicate candidates, and category
  statistics.
- `category_distribution.csv`: category counts and percentages.
- `category_distribution.png`: horizontal frequency chart.
- `catalog_document_mapping.jsonl`: one deterministic catalog-to-PDF mapping record per catalog
  row.
- `catalog_reconciliation_summary.json`: aggregate match, inconsistency, unmatched-file, and exact
  content-duplicate findings.

Use `uv run python -m literature_eval.catalog_analysis --help` to see all configurable input and
per-artifact output arguments. All inputs, outputs, and atomic temporary paths are resolved before
loading the workbook. `--source-dir` configures the protected original-PDF root and defaults to
`data/source_papers/`. Input aliases, output collisions, directories, temporary-output symlinks,
and final or temporary outputs inside that source tree are rejected after symbolic-link resolution.

### Catalog normalization and counting

Header detection scans each worksheet for the required case-insensitive columns `Num`, `Title`,
`URL`, and `Category`, allowing introductory and empty rows. Each JSONL record retains workbook,
worksheet, header-row and Excel-row provenance. The `original` object preserves formulas and cell
values, cached display values, and hyperlink destinations; `normalized` stores a positive-integer
identifier, punctuation-insensitive title, offline-validated HTTP(S) URL, and whitespace-normalized
category. Validation errors remain on malformed records rather than causing rows to be dropped.

Each populated Category cell is preserved and counted as one label. No delimiter is assumed or
split because the inspected workbook uses one label per cell. Percentages use the number of
non-empty category assignments as the denominator. The summary reports the largest-to-smallest
count ratio and range without assigning an arbitrary imbalance threshold. Repeated normalized
titles or URLs are potential duplicates; only rows identical across normalized identifier, title,
URL, and category are reported as confirmed catalog duplicates.

### Document matching

Matching first compares normalized catalog identifiers with numeric PDF filename prefixes, then
compares normalized catalog titles with filename titles. Exact embedded PDF titles are supporting
evidence. Deliberately shortened filenames may match a leading title prefix of at least two words,
or a single token of at least four characters. For filenames at least 80 normalized characters
long, the last token may be a prefix of at least three characters. The output records this evidence
as a prefix method rather than silently treating it as an exact title.

A unique identifier/title agreement is `confirmed`. A unique title pointing somewhere other than
the identifier is retained as `matched_with_inconsistency`, with the identifier candidate preserved
as an alternative. Identifier-only, title-only, and embedded-title-only evidence is
`potential_match`; multiple viable title candidates are `ambiguous`. No edit-distance, semantic,
network, or AI matching is used.

Known limitations: URL validation is syntactic and offline; no catalog link is fetched. The catalog
has no publication-year column, so years are not inferred from identifiers, URLs, filenames, or PDF
metadata. Filename-prefix evidence does not establish that different paper versions are identical,
and embedded metadata can be incomplete. Phase 1.2 does not inspect full PDF text.

### Verified catalog findings

The workbook contains 183 populated catalog entries but only 182 unique identifiers because
identifier `92` appears twice. The first `92` aligns with PDF prefix `092`; the second aligns by
title with prefix `093`. From that second row through catalog identifier `182`, 91 catalog entries
have a PDF filename prefix one greater than the catalog identifier. The reconciliation preserves
both the original identifiers and filenames and records these rows as matches with inconsistencies.

All 183 catalog rows select distinct PDF paths, and all 183 PDFs are represented. Three redundant
byte-identical PDF copies leave 180 distinct PDF contents, all represented by the catalog. Numeric
catalog identifiers are therefore not sufficient for reliable document identity; downstream work
must also retain the unique catalog row reference, PDF relative path, normalized title evidence,
and SHA-256 content hash.

## Phase 1.3: document validation

Phase 1.3 establishes a trustworthy, content-addressed corpus for later question generation. It
validates inventory state, extracts page text from each distinct PDF content, corroborates catalog
mappings against PDF content, conservatively enriches bibliographic metadata, consolidates exact
duplicates, and assigns automatic eligibility. It does not sample papers, generate questions,
perform OCR, create embeddings, or contact any network service.

Required ignored inputs are `data/source_papers/`, `data/private/document_inventory.jsonl`,
`data/private/catalog_normalized.jsonl`, and `data/private/catalog_document_mapping.jsonl`. Run:

```bash
uv run python -m literature_eval.document_validation
```

The command accepts `--source-dir`, `--inventory`, `--catalog`, `--mapping`, and `--output-dir`.
Quality controls include `--text-bearing-chars`, `--sparse-chars`,
`--minimum-document-words`, `--minimum-text-bearing-ratio`,
`--ocr-text-bearing-ratio`, and `--maximum-replacement-ratio`.
`--initial-pages` controls identity inspection, `--progress-every 0` disables intermediate progress,
and `--verify-hashes` recalculates source hashes. By default every source file is checked for
existence and inventory-size agreement without needlessly rehashing about 1.1 GB of data.
For a complete integrity audit, run:

```bash
uv run python -m literature_eval.document_validation --verify-hashes
```

The ignored outputs are:

- `page_validation.jsonl`: extraction measurements and errors for every page of each distinct
  content.
- `extracted_text/`: one content-ID JSONL file per document, with page index, displayed PDF page
  label, and extracted text.
- `document_validation.jsonl`: one record per original PDF, including source state, Phase 1.2
  associations, identity evidence, shared extraction results, metadata, warnings, and eligibility.
- `validated_document_manifest.jsonl`: one record per distinct SHA-256 content; this is the primary
  Phase 1.4 input.
- `document_validation_summary.json`: aggregate counts with original-file and distinct-content
  denominators.
- `document_validation_issues.jsonl`: deterministic review items with evidence and follow-up.

### Extraction and quality rules

PyMuPDF opens one document at a time and extracts one page at a time. Page boundaries are retained.
With defaults, an empty page has zero non-whitespace characters, a sparse or limited page has fewer
than 50, and a text-bearing page has at least 50. Sparse cover, figure, and intentionally blank pages
are observations, not automatic failures. A document is flagged for possible OCR only when its
text-bearing ratio is below 0.2 and at least one page contains an image. Other review indicators are
page errors, fewer than 200 extracted words, a text-bearing ratio below 0.5, replacement characters
above 1% of extracted characters, or median page text above 20,000 characters. These thresholds are
configurable heuristics. Recoverable MuPDF parser warnings are recorded separately from extraction
failures. None of these signals claims that reading order, columns, formulas, or tables are correct.

### Identity, metadata, deduplication, and eligibility

Comparison normalizes Unicode compatibility characters and ligatures, punctuation, whitespace, and
case. Plausible titles are built from adjacent first-page text blocks of at least 13.5-point font,
retaining bounding boxes, page labels, font sizes, matching methods, and short snippets. This
supports multiline titles without treating abstract, introduction, or reference occurrences as the
paper title. `verified` requires an exact layout-title match or a catalog DOI/arXiv value matching an
explicitly self-identifying PDF header. Strong layout or embedded-title similarity is only
`supported_but_not_fully_verified`; filename evidence and raw identifier substrings cannot verify a
document. Every catalog association is evaluated separately, and the content-group status retains
the least certain association so one match cannot hide a conflict. `--initial-pages` is honored
without an internal five-page cap. The original Phase 1.2 status and all evidence remain separate,
especially for the 91 numbering inconsistencies.

Enriched values use only the original catalog, embedded metadata, and local initial-page layout.
Candidates are retained separately from accepted values. DOI and arXiv values require a
self-identifying PDF header corroborated by the catalog URL; citations do not qualify. Explicit
first-page publication, copyright, and revision statements populate separate fields, while a
corroborated arXiv identifier supplies only `preprint_year`. Conflicts such as a template publication
year preceding the paper's preprint year are flagged and left null. Embedded PDF subjects are
preserved as candidates but are not accepted as venues because they often contain classifications,
topics, or full citations. Provenance includes page numbers and short snippets. PDF creation
timestamps and unrelated reference years are never publication-year evidence.

Exact byte duplicates are grouped by inventory SHA-256. Their stable ID is `sha256-` plus the full
digest, the lexicographically first relative path is canonical, all original paths/catalog rows/
identifiers/categories are preserved, and content is extracted once. Similar titles alone never
merge files.

Automatic eligibility is `ineligible` for unavailable/changed files, unreadable PDFs, or no
successfully processed pages; `requires_review` for unresolved identity, extraction errors, likely
OCR needs, too little text, or low text-bearing coverage; `eligible_with_warnings` for otherwise
usable documents with non-blocking warnings; and `eligible` when none apply. Missing bibliographic
metadata alone does not exclude or warn a usable document. Manual review remains separate, and all
documents stay in the manifest.

Known limitations: PyMuPDF text success does not establish correct multi-column order, formula or
table fidelity. Embedded metadata may be stale, large-font title detection remains heuristic, DOI
and arXiv extraction is pattern-based, and no OCR, table reconstruction, near-duplicate merging, or
external bibliographic lookup is performed. Inventory paths must be relative, traversal-free, and
free of source-tree symbolic-link aliases. Output artifacts are checked for ancestor/descendant
overlap with the source and inputs. Each run uses a unique staging directory, publishes only after
successful processing, validates an ownership marker (or the complete legacy artifact set), refuses
unknown files in `extracted_text/`, and removes only owned generated artifacts. Prior valid outputs
are restored if publication fails where practical.

## Phase 1.4: document sampling

Phase 1.4 deterministically selects distinct, validated PDF contents for later dataset construction.
Its primary input is the ignored `data/private/validated_document_manifest.jsonl`; it cross-checks
`document_validation_summary.json`, source-file provenance, and every extracted-text reference.
Only `eligible` and `eligible_with_warnings` documents enter the population. `requires_review` and
`ineligible` records remain reported as exclusions. Missing bibliographic metadata, recoverable
warnings, catalog-number inconsistencies, and supported-but-not-fully-verified identity do not by
themselves exclude a document. Supported-only selections carry a requirement to corroborate source
evidence before accepting later questions or reference answers.

Run the default 40-document, seed-42 sample from the repository root:

```bash
uv run python -m literature_eval.document_sampling --sample-size 40 --seed 42
```

The CLI accepts `--manifest`, `--validation-summary`, `--source-dir`, `--output-dir`,
`--sample-size`, `--seed`, and `--minimum-category-coverage`. The minimum defaults to one selected
document per eligible category. If the population or requested size cannot satisfy the configured
coverage, the command fails instead of weakening the constraint.

The algorithm first performs adaptive coverage selection. At each step it chooses a document that
covers still-deficient categories, prioritizing inverse category population, then the number of
categories covered; seeded random ranks break substantive ties. Remaining slots are allocated in
proportion to eligible category-assignment counts using the largest-remainder method. Allocation
tokens and candidate choices use Python's seeded `random.Random` over sorted inputs. An exhausted
category's unused allocation is recorded and redistributed to a category with remaining candidates.
No catalog number, publication metadata, target-system response, expected difficulty, popularity,
or seed search influences selection.

A multi-category content group is selected at most once but contributes coverage and descriptive
counts to every associated category. Category proportions use unique eligible or selected document
counts as their denominators; because assignments overlap, those proportions need not sum to one.
The sample improves topic coverage deliberately and is not an unbiased or statistically
representative estimate of whole-corpus performance. The sequential coverage and redistribution
steps also mean no simple closed-form inclusion probability is claimed.

Generated ignored artifacts under `data/private/` are:

- `selected_documents.jsonl`: selected content groups in selection order with document/catalog
  provenance, metadata, extraction statistics, selection rationale, and source-verification needs.
- `document_sampling_summary.json`: population exclusions, coverage, allocations, distribution
  comparisons, identity/eligibility mix, page/word distributions, metadata availability, and
  limitations.
- `sampling_category_distribution.csv` and `.png`: eligible-population versus sample category
  counts and proportions.
- `document_sampling_config.json`: algorithm version, configuration, exact input-manifest SHA-256,
  and ordered selected document IDs.

Identical manifest bytes and configuration produce identical ordered selections and artifacts.
Changing the seed can produce another valid sample where candidates permit it. Input IDs and hashes
must be unique and content-derived; categories must be nonempty; original/canonical PDFs and
content-named extracted-text files must exist without symbolic-link escapes. Output names are
checked against protected inputs and source paths. Publication uses a unique staging directory and
an ownership marker, refuses unrelated existing files, and restores prior owned outputs on a failed
publish where practical.

Known limitations: category labels and eligibility inherit Phase 1.3 judgments; category imbalance
and overlap create unequal, coupled inclusion chances; minimum coverage intentionally oversamples
small categories; and sampling does not establish that LiteratureExplorer indexed or can retrieve a
selected paper. Phase 1.4 does not inspect endpoint behavior, generate questions, or validate the
semantic correctness of extracted text.

## Phase 1.5: question design

Phase 1.5 creates a reproducible blueprint for later question generation without creating question
wording or reference answers. It consumes the frozen Phase 1.4 artifacts, validated manifest and
catalog, and selected documents' page-level extracted text. It never calls LiteratureExplorer, an
external AI service, an embedding model, or Ragas.

Run from the repository root:

```bash
uv run python -m literature_eval.question_design
```

Use `--help` for configurable input and output paths. Inputs and protected source trees are resolved
before output; aliases, symbolic links, collisions, and destinations within original PDFs or
extracted text are rejected. The generated artifacts are:

- `docs/question-design.md`: methodology, acceptance rules, bias controls, and limitations.
- `schemas/evaluation_question.schema.json`: finalized-dataset schema with claims and evidence.
- `schemas/question_specification.schema.json`: planning schema requiring question and reference
  fields to remain null.
- `data/private/question_design_config.json`: quotas, targets, versions, allocation settings, and
  exact input fingerprints.
- `data/private/document_question_suitability.jsonl`: one preliminary deterministic analysis per
  selected paper.
- `data/private/question_specifications.jsonl`: exactly 100 stable planned slots.
- `data/private/question_design_summary.json`: planned coverage, metrics, verification gates, and
  unresolved concerns.
- `data/private/question_design_distribution.csv` and `.png`: exact quota table and stacked chart.

The six mutually exclusive primary types are conceptual (20), paper-specific (25), comparative
(20), multi-hop (15), numerical/technical (10), and unanswerable (10). Their fixed difficulty totals
are 30 easy, 40 medium, and 30 hard. Easy items need direct, clearly localized evidence; medium
items need qualified interpretation, multiple details, or two reasonably local passages; hard
items need distant or cross-paper synthesis, careful technical comparison, or difficult
answerability analysis. Difficulty is independent of target-system performance.

The 90 planned-answerable slots cover all 40 documents and all 28 categories. Ten comparative and
eight multi-hop slots are cross-document plans. Multi-category documents contribute to each
associated category, but every specification counts once. Primary and supporting assignments are
retained; planned allocation coverage is not final validated-dataset coverage. Deterministic
heading, keyword, and numeric-token checks locate candidate pages, but they cannot establish
semantic suitability, table/formula accuracy, or experimental comparability.

Later Ragas construction maps validated question text to `user_input`, validated reference text to
`reference`, the observed LiteratureExplorer answer to `response`, and observed retrieval output to
`retrieved_contexts`. Answerable plans support reference-based Context Precision, Context Recall,
Faithfulness, Response Relevancy, and Factual Correctness. Unanswerable plans do not receive invented
references: reference-dependent metrics remain not applicable, while response behavior uses
relevancy, conditional faithfulness, and a separate abstention/unsupported-claim assessment. A
retrieval-only endpoint's contexts may only proxy the context used by generation.

Known limitations: selected-sample absence cannot prove corpus-level unanswerability; all ten such
plans require a later full-corpus check. Shared categories do not prove a meaningful comparison.
Candidate passages, essential claims, and source identity must be verified against original PDFs in
Phases 1.6–1.7. PDFs 029, 172, and 179 retain their supported-but-not-fully-verified identity status
and an explicit corroboration gate. The frozen sample must not be changed based on anticipated or
observed evaluation performance.

Ruff is installed in the development dependency group. The Phase 1.6 entry point loads `.env` with
python-dotenv for Lehmus-only generation; target-system credentials remain independent and unused.

## Phase 1.6: question generation

Phase 1.6 turns the frozen 100-slot blueprint into source-grounded candidate questions and reference
answers. It does not query LiteratureExplorer, call embeddings, run Ragas, or claim independent
validation. It requires the Phase 1.5 private artifacts, the validated 180-content manifest,
page-level extracted text, and original PDFs under `data/source_papers/`.

Configure only these Lehmus variables in `.env`: `LEHMUS_BASE_URL`, `LEHMUS_API_KEY`,
`LEHMUS_SECONDARY_MODEL` (bulk Gemma route), and `LEHMUS_JUDGE_MODEL` (GPT OSS route).
LiteratureExplorer credentials are not required. Lehmus normally requires the University of Oulu
network or VPN. Never print or commit `.env`.

Run the offline preflight before using the request budget:

```bash
uv run python -m literature_eval.question_generation --dry-run
```

The six-type pilot and full generation were previously executed. Historical live commands
(retained for provenance only; do not rerun):

```bash
# uv run python -m literature_eval.question_generation --pilot
# uv run python -m literature_eval.question_generation --resume
```

The default is two concurrent requests (maximum four), a 90-second timeout, two delayed exponential
retries, one repair, and 250 total API attempts across resumed attempt records. Successful responses
are cached by model, prompt fingerprint, request parameters, specification ID, and evidence-package
fingerprint. Resume skips usable candidates and preserves failures. Use `--question-id`,
`--question-type`, `--maximum-total-api-attempts`, and the other CLI flags for bounded inspection.
Dry-run never loads credentials or contacts an API and lists planned model routes without revealing
private endpoint information.

Evidence packages expand candidate pages to neighbors and locally ranked methods, results,
discussion, and limitation pages; they send manageable excerpts rather than whole papers. Model
citations are accepted only when their normalized exact quotation occurs on the cited extracted
page. Hashes, paths, titles, catalog references, and physical pages are attached by the application.
Numerical/table/formula items retain an original-PDF visual-review concern until that check is
recorded. PDFs 029, 172, and 179 retain their supported-only identity status and corroboration gate.

Planned-unanswerable items receive no fabricated factual reference. The preflight searches all 180
distinct extracted contents with recorded terms and candidate matches, distinguishes contradiction,
out-of-scope, insufficient-evidence, and unresolved cases, and states that lexical absence cannot
prove absence. Schema and semantic screens check IDs, quotas, answerability, exact evidence,
bidirectional links, cross-document contributions, numerical metadata, and lexical duplicates.
Model quality checks, when used, remain preliminary rather than independent validation.

Ignored outputs under `data/private/` are:

- `revised_question_specifications.jsonl`: original and revised assignments plus reasons.
- `question_generation_candidates.jsonl`: one candidate or explicit unresolved record per slot.
- `question_generation_attempts.jsonl`: generation/repair provenance and usage.
- `question_generation_cache/`: persistent secret-free responses.
- `question_generation_issues.jsonl`: unresolved and rejected slots.
- `unanswerable_question_checks.jsonl`: full-corpus investigation records.
- `question_generation_summary.json`: counts, coverage, evidence, duplicates, usage, and limitations.
- `question_generation_config.json`: fingerprints, routing, request policy, and run metadata.

See [question-generation methodology](docs/question-generation.md). Known limitations are that
lexical search can miss synonyms, extracted text can misrepresent tables/formulas, model-generated
claims can be semantically wrong despite exact quotation presence, and all candidates still require
independent Phase 1.7 validation.

## Phase 1.8: dataset finalization

Phase 1.8 freezes the approved Phase 1.7 records without generation, semantic revalidation, or any
network request. Run:

```bash
uv run python -m literature_eval.dataset_finalization
```

The command fails unless all 100 IDs, answerability/type/difficulty quotas, 40-document and
28-category coverage, 270 claims, 16 numerical PDF reviews, source/page provenance, 98 compatible
automated passes, and the two exact documented exceptions are intact. It writes the six ignored
`data/private/final_*` artifacts, including a question-ID/text-only RAG request file and a manifest
of SHA-256 fingerprints. Re-running with unchanged inputs is byte-deterministic. See the
[dataset finalization methodology](docs/dataset-finalization.md).

## Phases 3.2–3.3: Ragas input preparation and evaluation

Preparation verifies the approved dataset/request hashes and both frozen response fingerprints,
reparses all 200 raw responses, joins the 100 records by exact ID/text, and writes deterministic
private inputs without contacting either service:

```bash
uv run python -m literature_eval.ragas_evaluation --prepare-only
```

Live evaluation always requires an explicit scope and judge. The original pilot and full evaluations
are complete. The dry-run remains offline; the commented historical live commands must not be rerun:

```bash
uv run python -m literature_eval.ragas_evaluation --pilot --judge primary --dry-run
# Historical live commands — do not rerun:
# uv run python -m literature_eval.ragas_evaluation --pilot --judge primary --resume
# uv run python -m literature_eval.ragas_evaluation --full-evaluation --judge primary --resume
```

The evaluator uses Ragas 0.4.4 collection metrics, keeps independent retrieval contexts separate
from generation-associated contexts, records unanswerable reference metrics as not applicable, and
assesses abstention/correction separately. Lehmus HTTP calls are endpoint-restricted, cached,
bounded at the actual transport boundary, and journaled separately from LiteratureExplorer. See
the [Ragas evaluation methodology](docs/ragas-evaluation.md).

## Layout

```text
.
├── .env.example           # Blank configuration template
├── .gitignore             # Private data, credentials and generated caches
├── .python-version       # Python 3.11
├── pyproject.toml        # Dependencies, packaging and Ruff configuration
├── uv.lock               # Generated by the first successful uv sync
├── README.md
├── docs/                  # Scope and evaluation plan
├── data/                  # Ignored private working artifacts
├── src/literature_eval/   # Evaluation package
├── tests/                 # Offline tests
├── results/               # Ignored derived verification/results artifacts
└── report/                # Report draft; final rendering pending
```

## Safety and reproducibility

- Use only the two authorized routes; never stress test or access internals.
- Limit endpoint concurrency to two. The supported collector enforces a conservative project-wide
  hard cap of 900 LiteratureExplorer attempts, including retries and failures.
- Cache target responses by experiment, logical test case, trial, endpoint, exact payload and input
  fingerprint. A new trial receives a fresh response; resuming the same trial reuses it.
- Keep original private data and any unredacted response metadata outside tracked files. Before submission, audit shareable raw responses for secrets and document any necessary redactions.
- Report only measured results, distinguish observations from possible causes, and record versions, test-set provenance and run settings.

## Submission

The final deliverables will be the report, executable evaluation code with instructions, complete test set and raw responses. The assignment permits a ZIP or public GitHub repository. The repository should remain private until its contents are reviewed for publication; the original course materials and credentials must not be published.
