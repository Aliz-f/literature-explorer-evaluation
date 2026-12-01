# Evaluation log

Living record of implementation, verification, methodology decisions and evidence for the LiteratureExplorer evaluation. This is a working record for the final report, not the report itself.

## Recording protocol

After each phase is implemented and reviewed, append an entry containing its date, reviewed commit, purpose, implementation, commands and artifacts, measured findings, decisions, limitations, and verification status. Distinguish locally reported results from independently reproduced results. Preserve earlier entries and record corrections explicitly. Do not mark planned tests as executed. Never record private API URLs, credentials, or full private source documents here. Keep unreviewed output in the ignored directories. Track actual endpoint attempts including retries once endpoint testing begins; no stress testing. Record AI assistance accurately for the report's AI-use declaration.

## Progress

| Phase | Status |
| --- | --- |
| 0 — Project initialization | Foundation approved; locked environment verification local |
| 1.1 — Document inventory | Approved for normal use; local test/lint execution not independently verified |
| 1.2 — Catalog analysis | Approved for workflow; local rerun/test evidence pending |
| 1.3 — Document validation | Ready; not started |
| 1.4 — Document sampling | Not started |
| 1.5 — Question design | Not started |
| 1.6 — Question generation | Not started |
| 1.7 — Dataset validation | Not started |
| 1.8 — Dataset finalization | Not started |
| Steps 2–6 | Not started |

## Phase 0 — Project initialization

Recorded 2026-12-01.

**Purpose:** establish reproducible, safe project foundations before experiments.

- Python 3.11, uv, Ruff, src-layout package, standard-library unittest.
- Private repository during development; public repository or ZIP only after publication review.
- Dependency declarations in `pyproject.toml`, Python target in `.python-version`, committed `uv.lock`.
- Configuration reads environment variables; `.env.example` has blank values, `.env` and private data directories are ignored. Sensitive fields are excluded from the settings representation.
- Six-step plan: dataset, endpoint collection, Ragas evaluation, black-box system tests, analysis, report. Proposed sample sizes and metrics remain subject to later verification.
- Report length decision: target two pages plus optional appendix (the report template is stricter than the assignment's three-page maximum).
- Endpoint policy: concurrency 2, total below approximately 1,000 including retries and development, bounded delayed retries for 429/502, cache responses. Judge calls counted separately; initially at most four workers. No human evaluation or stress testing.

**Evidence:** tooling migration commit `ffaa205c21dfc2c626172dd635134ce45a34f075`; lockfile commit `8d14a36f5641c089bd67ce88eb97ad09897b11d6`. Lockfile was reviewed against project declarations. Full locked environment and Ruff checks were not independently reproduced by the reviewer.

## Phase 1.1 — Document inventory

Recorded 2026-12-01.

**Purpose:** establish the available local source corpus before selecting documents or creating questions, without querying the system under test.

**Implementation:** `src/literature_eval/document_inventory.py` discovers files recursively in sorted relative-path order, calculates SHA-256 incrementally (1 MiB default), records file sizes, page counts, embedded metadata, structural readability and errors, and marks exact duplicate groups. The inventory and summary are written individually via temporary files. After review, output-path validation was added to reject destinations inside the source tree, identical destinations, and temporary-path collisions, including ordinary symbolic-link cases.

**Reproduction:** from the repository root, with the original PDFs under `data/source_papers/`:

```bash
uv run python -m literature_eval.document_inventory
uv run python -m unittest discover -s tests -v
uv run ruff check .
uv run ruff format --check .
```

**Artifacts:** `data/private/document_inventory.jsonl` (per-file inventory) and `data/private/document_inventory_summary.json` (aggregate summary). Both are ignored by Git. The aggregate summary was supplied separately by the student and reviewed; the full per-file inventory and original PDFs were not independently inspected.

**Observed local inventory results (student-supplied summary):**

| Measure | Result |
| --- | ---: |
| PDF files | 183 |
| Total bytes | 1,135,739,942 |
| Pages including duplicates | 6,016 |
| Structurally readable PDFs | 183 |
| Unreadable PDFs | 0 |
| Discovery errors | 0 |
| Redundant byte-identical copies | 3 |
| Distinct file contents | 180 |
| PDFs missing embedded title and/or author | 58 (31.7%) |

Exact duplicate pairs (IDs from filenames): 043/058 Agent Harness for Large Language Model Agents; 028/039 Precise Zero-Shot Dense Retrieval without Relevance Labels; 017/037 ReAct: Synergizing Reasoning and Acting in Language Models.

The README records 182 populated catalog entries, one worksheet and columns Num, Title, URL and Category. The original workbook has not yet been independently reconciled against the 183 PDFs. The difference is an open question, not proof of missing or extra papers.

**Decisions:** preserve all original files; use content-hash groups to avoid oversampling byte-identical copies while preserving all catalog identifiers. Do not rely solely on embedded metadata. Investigate catalog-to-file correspondence in phases 1.2–1.3 and text extractability in phase 1.3.

**Limitations:** structural readability only means PyMuPDF can open and load pages; it does not establish text/table extraction quality. Distinct file hashes do not establish distinct intellectual works or exclude near-duplicates. These are properties of the supplied local corpus, not evidence about the endpoint's indexing or retrieval. Output-path protection is intended for normal local use, not adversarial filesystem races.

**Verification:** initial implementation commit `95c09c8576fd87b9a28f1b1e76df40adae9e304e`; reviewed safety-fix commit `6fb9cf538c867a6e021894cd0c713fa7232ef1d2`. Code, documentation, 12 inventory tests and 4 configuration tests reviewed; latest full test and Ruff execution results not supplied to the reviewer. Aggregate results are internally consistent but not independently recalculated. Approved for normal workflow subject to local checks passing. No live endpoint or judge requests are reported or needed for this phase.

**AI assistance:** ChatGPT helped design the workflow and review GitHub code and the supplied summary; Codex was used for local implementation. Record actual additional AI use as phases progress.

**Next:** Phase 1.2 — Catalog analysis. No question generation, sampling or API testing yet.


## Phase 1.2 — Catalog analysis (review)

Recorded 2026-12-01. Reviewed branch `phase1`, implementation commit `e972f527cd877f3ff33ebe4f77d55f4a6b228a57`.

**Purpose:** characterize the catalog and reconcile its rows with the local source corpus before document validation and sampling.

**Implementation:** `src/literature_eval/catalog_analysis.py` loads Excel via openpyxl, preserves row references, original cell/formula values, cached values and hyperlinks, normalizes identifiers/titles/URLs/category labels, analyzes missing and duplicate values, and reconciles rows with inventory paths and SHA-256 hashes. The matching rules compare filename prefixes, normalized titles, shortened filename titles and embedded metadata; title matches conflicting with identifiers are explicitly marked. No fuzzy matching or network requests are used. openpyxl 3.1.5 is present in the lockfile.

**Reproduction:** `uv run python -m literature_eval.catalog_analysis`. Generated ignored artifacts: catalog_normalized.jsonl, catalog_summary.json, category_distribution.csv, category_distribution.png, catalog_document_mapping.jsonl, catalog_reconciliation_summary.json.

**Evidence reviewed:** student-supplied catalog_summary.json, catalog_reconciliation_summary.json and category_distribution.csv. Reviewer cross-checked all 28 CSV rows against the JSON distribution; counts and percentages match, counts sum to 183, percentages to 99.999995 due to rounding. Per-row mapping JSONL and original workbook/PDF contents not independently inspected.

| Measure | Result |
| --- | ---: |
| Populated catalog rows | 183 |
| Unique identifiers | 182 |
| Worksheets / header row | 1 / 2 |
| Extracted hyperlinks | 183 |
| Missing identifiers, titles, URLs or categories | 0 each |
| Invalid identifiers / syntactically invalid URLs | 0 / 0 |
| Duplicate identifier groups | 1 |
| Repeated normalized title groups | 3 |
| Repeated normalized URL groups | 1 |
| Completely duplicated normalized rows | 0 |
| Category labels | 28 |
| Largest category | Building Agents (28) |
| Smallest category size | 1 (seven categories) |
| Largest-to-smallest ratio | 28:1 |
| Top 3 categories | 78/183 (42.6%) |
| Top 6 categories | 121/183 (66.1%) |

Top six categories: Building Agents 28; Applications: Science 27; Evaluating Agents 23; Fundamentals 15; Applications: Simulations 14; Challenges: Safety and Security 14. These counts describe catalog rows before hash deduplication. No publication-year column; URL validation is syntactic, not a reachability check.

**Correction to Phase 1.1:** The earlier README statement of 182 populated catalog entries is incorrect according to Phase 1.2 output. There are 183 populated rows and 182 unique identifiers. ID 92 appears twice (Sheet1!94 and Sheet1!95). All 91 reported identifier conflicts have a +1 PDF-prefix offset, from catalog ID 92 / PDF prefix 93 through catalog ID 182 / PDF prefix 183. This explains the earlier apparent count mismatch and strongly suggests a numbering shift; no missing PDFs are indicated by the matching algorithm.

**Reconciliation results:** 92 rows classified confirmed by the matching rules; 91 matched_with_inconsistency; zero potential-only, ambiguous or unmatched rows; zero PDFs without selected catalog matches and zero PDFs assigned to multiple rows. 97 rows have multiple initial candidates (91 conflicting-ID rows and six rows involving three duplicate-content groups). All 180 distinct hashes are represented by selected matches. The three exact duplicate groups match Phase 1.1. These are algorithmic associations, not independent full-text confirmations.

**Decisions:** retain original catalog identifiers and source filenames; use unique row references, paths, content hashes and verified title evidence for document identity. Do not select solely by numeric ID. Validate conflicting and shortened-title associations against source text in Phase 1.3. Prefer stratified sampling with minimum category coverage after deduplication; retain multi-category provenance where duplicate content spans categories. No final sampling quotas established.

**Review findings / remaining fixes:** (1) README Phase 1.1 still states 182 populated entries; correct to 183 rows / 182 unique IDs. (2) `validate_analysis_paths` protects the two input files, output collisions and temporary symlinks, but does not prohibit output or temporary paths inside the source PDF tree, including aliases. Default destinations are safe, but arbitrary CLI paths could overwrite a source PDF; add configurable source-root protection with tests before final approval. (3) Prefix-only matching is a heuristic and must be corroborated during Phase 1.3; do not treat all selected associations as independently proven. The 11 new catalog tests were reviewed (27 tests total with prior phases); full test execution and Ruff results were not supplied or independently reproduced. Review did not execute either endpoint.

**Status:** analysis outputs accepted as internally consistent; final Phase 1.2 approval pending small safety/documentation fix and local checks. No new endpoint requests reported. ChatGPT reviewed code and supplied outputs; Codex implemented the phase.


### Phase 1.2 — Follow-up verification and approval

Recorded 2026-12-01. Reviewed fix commit `e4fdc01b11b22d8bfc3d8a859d58286b030133ae` on `phase1`.

- Both requested fixes are implemented. The catalog CLI now accepts `--source-dir` (default `data/source_papers/`); it resolves the protected root, all output paths and temporary paths and rejects destinations inside the source root, ordinary symlink aliases, temporary symlinks and existing input/output collisions before reading the workbook.
- README now correctly reports 183 populated rows, 182 unique identifiers, duplicate ID 92, 91 offset matches and 180 distinct PDF contents; it documents the source-directory option and cautions against identifier-only matching.
- Three additional regression tests cover direct output into the source directory, a symlinked source directory alias and a temporary symlink pointing at a source PDF. Total test definitions: 30 (4 configuration, 12 inventory, 14 catalog).
- Reviewed diff contains no changes to the catalog normalization, matching, or reconciliation algorithms. Earlier supplied statistics remain the working evidence; no fresh post-fix output or local test/Ruff execution logs were supplied to the reviewer. No independent rerun is claimed.

**Decision:** approve Phase 1.2 for progression to document validation, conditional on local checks passing. Phase 1.3 must corroborate selected matches with PDF content (including shortened titles and all 91 offset cases), assess text extractability and create a deduplicated, provenance-preserving candidate corpus for later sampling. Do not equate heuristic matching or text extractability with actual endpoint indexing or retrieval. No new RAG or judge requests are reported.
