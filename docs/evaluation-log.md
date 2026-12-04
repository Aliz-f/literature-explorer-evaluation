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
| 1.3 — Document validation | Approved for sampling; local test/lint evidence pending |
| 1.4 — Document sampling | Approved; selection independently reproduced |
| 1.5 — Question design | Structural blueprint approved; generation preflight required |
| 1.6 — Question generation | Approved — 100/100 preliminary candidates |
| 1.7 — Dataset validation | Approved with documented exceptions (98 automated passes, 2 source-reviewed false-premise items) |
| 1.8 — Dataset finalization | Approved — 100 frozen questions, 98 automated passes and 2 documented exceptions |
| 2.1–2.4 — RAG response collection | Complete and frozen — 100 generation and 100 independent-retrieval responses; 200 target attempts |
| 3.1–3.7.5 — Ragas evaluation | Complete and approved — corrected relevancy, calibration, canonical results and freeze verified |
| Pre-Phase-4 hardening | Complete for agreed scope — locally verified at `ad92b09` |
| 4 — Overall system tests | Complete; all experiments and synthesis approved |
| 5 — Comprehensive analysis | Complete; all eight subphases verified and merged into main |
| 6 — Report and submission | 6.1–6.4 draft complete; 6.5–6.6 implemented; 6.7–6.8 pending |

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


## Phase 1.3 — Document validation (review)

Recorded 2026-12-01. Reviewed branch `phase1`, implementation commit `99b04d7e2bfc2a2275212a4f9af38b952ebae5ce`.

**Purpose:** validate extractability, corroborate catalog associations and construct a deduplicated, provenance-preserving candidate corpus for sampling. No target endpoint evaluation is performed.

**Implementation:** `src/literature_eval/document_validation.py` extracts sorted page text with PyMuPDF, records page-level statistics and processing warnings, checks file existence and size with optional hash verification, groups inventory hashes, verifies identities using initial-page/filename/metadata/identifier evidence, enriches metadata and applies configurable eligibility rules. The canonical path is the lexicographically smallest original path; stable document IDs use the full SHA-256. No new dependencies. README documents method and limitations.

**Reproduction:** `uv run python -m literature_eval.document_validation` (optional `--verify-hashes`). Outputs under ignored data/private/: page_validation.jsonl, extracted_text/, document_validation.jsonl, validated_document_manifest.jsonl, document_validation_summary.json, document_validation_issues.jsonl.

**Evidence:** supplied summary, manifest and issue JSONL analyzed programmatically by reviewer. Verified 180 unique IDs and hashes, 183 unique paths and catalog row references, canonical IDs/path rule, aggregate page statistics, category coverage, warning and eligibility counts, and that all 124 issue records refer to manifest IDs. The original PDFs, page-level text and full extraction run were not independently inspected/reproduced.

| Measure | Result |
| --- | ---: |
| Original files / distinct contents | 183 / 180 |
| Pages processed / successful | 5,867 / 5,867 |
| Text-bearing pages | 5,849 (99.69%) |
| Empty / sparse or limited pages | 11 / 7 |
| Extraction errors | 0 |
| Pages with images | 1,166 |
| Processing warnings | 71 pages, 19 documents |
| Extracted characters / words | 26,154,346 / 3,118,573 |
| Replacement characters | 1 |
| Possible OCR requirements by heuristic | 0 |
| Identity verified / supported / insufficient | 171 / 4 / 5 |
| Offset associations verified / supported / insufficient | 87 / 1 / 3 (91 total) |
| Eligible / eligible with warnings / requires review | 72 / 103 / 5 |
| Ineligible | 0 |
| Categories before / after eligibility | 28 / 28 |
| Category assignments before / after | 182 / 177 |

Three duplicate groups remain unchanged; 149 repeated pages were avoided. All 183 source files exist and match inventory sizes; hash verification was disabled (zero hashes independently rechecked in this run). Thresholds: 50 non-whitespace characters for text-bearing pages, 200 minimum words, 0.5 minimum text-bearing ratio, OCR flag below 0.2 with images, 1% maximum replacement-character ratio, median-page character warning threshold 20,000. These are heuristic screening rules, not guarantees of text quality.

**Issue records:** 91 numbering warnings, 19 PyMuPDF warnings, 5 embedded-title conflicts, 4 supported-but-not-fully-verified warnings, and 5 identity-review records; total 124. Five review-required PDF prefixes: 012, 033, 139, 173, 183. Four supported-only: 006, 045, 069, 110. Preserve all originals and categories; attempt evidence-based resolution of these cases without forcing approval.

**Metadata findings:** current manifest populates title 175, authors 125, DOI 32, arXiv identifier 137, preprint year 137, purported publication year 54, and purported venue/publisher 36; revision year 0. These are field availability counts, not accuracy guarantees. Reviewer identified suspicious publication-year candidates for PDFs 076 (2018 vs arXiv year 2025) and 167 (2018 vs arXiv year 2024), and subject fields containing classification tags or topical descriptions incorrectly assigned as venues (e.g. 132, 025, 060, 116). Do not use current publication-year or venue data as verified sampling strata.

**Review findings / fixes pending:**
1. `validate_paths` checks output directory against source root and equal-path collisions, but not protected input/source descendants of extracted_text or .extracted_text.tmp; these directories are recursively deleted. Reject ancestor/descendant overlaps before any write/delete, prevent unsafe inventory-relative paths and symlink escapes, and restrict cleanup to owned generated artifacts. Use unique safe staging, preserve existing valid outputs on failure where practical. Default paths are not affected by the identified overlap case.
2. Identity verification calls the first 4,000 extracted characters a title area, and uses a raw substring test for catalog arXiv IDs on initial pages. This can mistake a mention/citation for self-identification. Require actual title-block or self-identifier evidence, preserve page/snippet/method provenance, downgrade uncertain cases, evaluate each catalog association separately, and ensure the configurable initial-pages count is not silently capped at five. Add regression cases.
3. Enrichment treats the first DOI/arXiv occurrence as the paper's own and arbitrary PDF subject as venue. Publication/copyright regex can capture unrelated dates. Separate candidates from confirmed fields, retain evidence, use null if uncertain, avoid equating copyright and publication year, and flag conflicting dates. Review two suspicious dates and non-venue subjects; avoid year stratification unless reliable.
4. Re-run with `--verify-hashes` for final corpus integrity, report refreshed aggregate statistics and tests/Ruff output. Review nine nonverified identity groups using local evidence (five require review, four supported); retain unresolved cases rather than fabricating corroboration.

**Verification status:** uploaded outputs internally consistent; source code and ten new test definitions reviewed (40 tests total with earlier phases), execution logs not supplied. Final approval pending targeted identity/metadata/path-safety fixes and regenerated evidence. No new endpoint requests reported. ChatGPT designed and reviewed methodology, code and outputs; Codex implemented locally.


### Phase 1.3 — Follow-up code verification

Recorded 2026-12-02. Reviewed fix commit `8119526e941ce73c19664c75cf1200f87cec9ebf` on `phase1`.

- Filesystem safety: source inventory paths are validated against absolute paths, traversal and symlink aliases. Output artifacts are checked for ancestor/descendant overlaps with protected inputs and source paths. Unique staging and backup directories, generated-artifact ownership checks and rollback improve protection for normal local use.
- Identity: layout-derived first-page title candidates replace the arbitrary first-4,000-character substring test. Identifier candidates are classified using header/layout heuristics and compared with catalog identifiers. Each catalog association is assessed separately and the group retains the least certain status. Initial-page retention is configurable. These remain heuristics, not definitive bibliographic verification.
- Metadata: candidate and accepted values are separated; publication, copyright, revision and preprint years are distinguished; arbitrary embedded subjects are no longer accepted as venues; identifiers require corroboration with catalog URLs; suspicious publication-year candidates are flagged. Missing or uncertain metadata must not become a sampling requirement.
- Nine additional test definitions cover unsafe paths, protected input overlap, unowned cleanup, prior-output preservation, initial-page limit, cited titles/identifiers, conflicting associations and metadata reliability. Total defined tests: 49 (19 document validation, 30 earlier).
- README documents the updated rules and hash-verification command. No new dependencies or evaluation endpoint calls are evident in the reviewed changes.

**Status:** requested code fixes accepted on static review for the intended local workflow. Final Phase 1.3 data approval remains pending regenerated artifacts and execution evidence. The earlier 175 eligible documents, 171 verified identities and metadata counts are pre-fix observations; stricter heuristics can change them. The updated summary, issue log and manifest are correctly absent from GitHub and have not yet been supplied separately. No fresh SHA-256 integrity results or test/Ruff logs were supplied. Do not claim the nine uncertain identities were resolved or that all hashes were reverified without the new outputs.

**Next action:** run `uv run python -m literature_eval.document_validation --verify-hashes`, verify the full suite and Ruff, then review the regenerated summary, issue log and manifest. Phase 1.4 sampling should consume only the refreshed manifest; unresolved identities may remain excluded with documented reasons, and all 28 category coverage should be reassessed. No requirement to force perfect identity or metadata coverage.


### Phase 1.3 — Refreshed corpus verification and approval

Recorded 2026-12-02. Code reviewed at `8119526e941ce73c19664c75cf1200f87cec9ebf`. Refreshed student-supplied summary, issues and manifest (second upload) were parsed and cross-checked independently.

| Measure | Before fixes | After fixes |
| --- | ---: | ---: |
| Original files / distinct contents | 183 / 180 | 183 / 180 |
| Source hashes rechecked | 0 | 183 |
| Missing / size changed / hash mismatched | 0 / 0 / not checked | 0 / 0 / 0 |
| Successful pages / text-bearing pages | 5,867 / 5,849 | 5,867 / 5,849 |
| Extraction errors | 0 | 0 |
| Identity verified by rules | 171 | 164 |
| Supported but not fully verified | 4 | 15 |
| Insufficient evidence | 5 | 1 |
| Eligible without warnings | 72 | 57 |
| Eligible with warnings | 103 | 122 |
| Requires review | 5 | 1 |
| Eligible total | 175 | 179 |
| Categories represented after eligibility | 28 | 28 |
| Eligible category assignments | 177 | 181 |
| Issue records | 124 | 165 |

All 91 offset associations are now either verified (85) or supported (6) by the automated rules. The remaining review-required document is PDF 012, A warning about ‘model welfare’ (Fundamentals, Sheet1!14). Of the five originally review-required documents, 033 and 183 are now verified, 139 and 173 supported, and 012 remains insufficient. Of the original four supported-only documents, 006 and 069 are now verified; 045 and 110 remain supported. No unsupported identity was forced to pass.

Metadata populated after revision: title 179, authors 125, arXiv identifier/preprint year 134 each, DOI 7, publication year 16, copyright year 14, revision year 79, venue/publisher 0. PDF 076 and 167 now have null publication years; the 2018 candidates were rejected/flagged as copyright or publication timeline conflicts respectively. All 36 arbitrary embedded subjects are no longer accepted as venues. Bibliographic metadata remains heuristic and is not required for sampling strata.

**Independent checks on uploaded artifacts:** 180 manifest rows with unique SHA-256 and document IDs; all IDs equal sha256- plus hash and all canonical paths follow the lexical rule; 183 distinct original paths and 183 catalog row references. All 165 issue rows reference existing manifest IDs. Recomputed eligibility, identity counts, page totals, category frequencies and metadata availability agree with summary. Text totals remain 26,154,346 characters and 3,118,573 words, 11 empty and 7 sparse/limited pages, 71 pages with processing warnings, 1 replacement character. The 183 matching hashes are reported by the student's local run, not independently recomputed from PDFs. The full unit-test/Ruff logs are still not supplied; 49 test definitions reviewed, no independent locked-environment run claimed.

**Decision:** approve Phase 1.3 for sampling, conditional on successful local development checks. Use the refreshed manifest, exclude the one unresolved identity from automatic selection, retain all 180 records and exclusion provenance. The 179 eligible documents include 164 rule-verified and 15 supported identities; all 28 categories remain represented even within the rule-verified subset. Do not silently exclude eligible warning-bearing documents. Preserve multi-category associations and verify the actual evidence for any sampled supported-only document before final question/reference acceptance. No year-based quotas due to limited reliable publication-year coverage. No endpoint calls are reported.

**Next:** Phase 1.4 document sampling. Proposed design is a reproducible 40-content-document sample with at least one per category where feasible and extra allocation toward larger categories, based on the 179 eligible content groups rather than catalog row counts. This is a methodological choice, not a required sample size; category-balanced coverage is intentional, not a probability-representative estimate. Preserve separate coverage and sampling denominators, seed and input fingerprint, and avoid using any target endpoint response to select documents.


## Phase 1.4 — Document sampling (approved)

Recorded 2026-12-02. Reviewed implementation commit `55a18623d9e58b4790170f6dcd3067d577a948d7` on `phase1`.

**Purpose:** select a diverse, reproducible document sample independently of LiteratureExplorer's behavior. **Implementation:** `src/literature_eval/document_sampling.py` validates manifest/provenance, excludes review-required and ineligible records, selects minimum category coverage first using inverse-category-population rarity, seeded random ranks for ties, then distributes additional slots in proportion to eligible category-assignment counts via largest remainders, seeded random candidate selection and redistribution if needed. Multi-category documents contribute to all their categories but count once in sample size. No new dependencies.

**Reproduction:** `uv run python -m literature_eval.document_sampling --sample-size 40 --seed 42`. Minimum coverage 1; algorithm category-stratified-v1. Exact input manifest SHA-256: `ba680ad0145fae022f7caf530e482ed601257f1cc7e5286d891e07aa3256164c`.

**Artifacts:** selected_documents.jsonl, document_sampling_summary.json, sampling_category_distribution.csv/.png, document_sampling_config.json under ignored data/private/. Reviewer received all except PNG. All results below refer to these supplied artifacts.

| Measure | Result |
| --- | ---: |
| Eligible population / excluded | 179 / 1 |
| Selected distinct documents | 40 (22.35% of eligible population) |
| Eligible categories covered | 28/28 |
| Coverage-stage / additional-stage selections | 27 / 13 |
| Additional allocation redistributions | 0 |
| Category assignments in population / sample | 181 / 41 |
| Verified / supported-only identities in sample | 37 / 3 |
| Eligible / eligible with warnings in sample | 12 / 28 |
| Selected pages / extracted words | 1,314 / 652,698 |
| Sample median pages / words | 27 / 14,818.5 |
| Population median pages / words | 25 / 14,414 |

One selected multi-category content group is ReAct (PDFs 017/037, Building Agents and Prompt Engineering/Context Engineering). The three supported-only selections are PDF 179 (Emergent Abilities / In-Context Learning), 029 (Sufficient Context), 172 (Ethical Coordination of LLM Multi-Agent Systems). Retain source corroboration requirements before accepting any associated question/reference. No source was removed because it had ordinary warnings. The largest categories Building Agents, Applications: Science and Evaluating Agents each have three selected documents; small categories are deliberately overrepresented. The 28 category proportions use unique document denominators (179 and 40) and overlap, so they need not sum to one.

**Independent verification:** reviewer parsed all four artifacts and previous refreshed manifest in Python, recalculated the exact manifest SHA-256, checked 40 unique IDs/hashes and sequential order against both config and summary, compared every selected record's retained provenance, metadata, eligibility, warnings and text statistics against its manifest entry, recomputed category frequencies and proportions, and compared CSV rows against JSON. Independently reimplemented the selection procedure from reviewed code on the exact manifest: seed 42 produced the identical ordered 40 IDs and additional quotas. No discrepancies found. This is an independent replay of selection logic, not execution of the full locked CLI against local PDFs or extracted text.

**Limitations:** no probability-representative claim; coverage selection is greedy, so for tighter configurations a failure to find coverage is not a proof of mathematical infeasibility. Input validation currently expects original and extracted-text files even for excluded records; this is not a blocker for the supplied intact corpus but limits use with missing/unreadable ineligible records. Filesystem ownership and staging reviewed for intended normal local use. Thirteen new test definitions reviewed, bringing total to 62; full local test/Ruff logs not supplied. No independent locked test run or extracted-text file existence checks performed by reviewer. No evaluation endpoint requests reported.

**Decision:** approve Phase 1.4 for progression, conditional on local checks passing. Freeze this sample/configuration; do not tune seed or replace sources based on target behavior. Use the sample for question/reference construction and preserve independent wider-corpus coverage checks for later system testing. Next Phase 1.5: define question types, quotas, difficulty and evidence requirements before generation; no endpoint queries.


## Phase 1.5 — Question design (structural approval; generation preflight required)

Recorded 2026-12-02. Reviewed implementation commit `ca856d2b9a0d92c01d0708201da84c0c64ef9e13` on `phase1`.

**Purpose:** establish a frozen question-design blueprint independently of LiteratureExplorer. Implementation: `src/literature_eval/question_design.py`, `docs/question-design.md`, two versioned JSON schemas, updated README and evaluation plan. Deterministic quota expansion, round-robin source allocation, category-based cross-document pairing and local keyword/heading/numeric-token page heuristics. No new dependencies. Reproduce with `uv run python -m literature_eval.question_design`. Outputs are ignored under data/private/: question_design_config.json, document_question_suitability.jsonl, question_specifications.jsonl, question_design_summary.json, question_design_distribution.csv/.png.

| Type | Easy | Medium | Hard | Total |
| --- | ---: | ---: | ---: | ---: |
| Conceptual | 10 | 8 | 2 | 20 |
| Paper-specific | 10 | 10 | 5 | 25 |
| Comparative | 0 | 10 | 10 | 20 |
| Multi-hop | 0 | 7 | 8 | 15 |
| Numerical/technical | 5 | 3 | 2 | 10 |
| Unanswerable | 5 | 2 | 3 | 10 |
| Total | 30 | 40 | 30 | 100 |

**Independent artifact review:** parsed all five supplied outputs and compared with prior frozen sample/manifest. Exactly 100 unique specification IDs, 40 suitability records, quota matrix matches config/summary/CSV; 90 planned-answerable and 10 planned-unanswerable. Answerable assignments cover all 40 documents and 28 categories; 72 single-document and 18 cross-document (10 comparative, 8 multi-hop). Eight planned-unanswerable slots have one assigned source and two have none. All question and reference-answer fields remain null. All 583 candidate locations in suitability records are preliminary; specification locations match their suitability records, assigned document IDs and physical page numbering, and are within manifest page counts. Five prior-input SHA-256 fingerprints were independently recalculated and match (selected documents, sampling config, sampling summary, category CSV, refreshed validation manifest). Normalized catalog and extracted-text bytes were not independently accessible. No claim of independent full CLI execution or verification of passages in original PDFs.

**Review findings:** all 100 slots are explicitly pending evidence validation; 29 have additional feasibility concerns (18 cross-document relationships, 10 unanswerable slots, and QSPEC-064 within-document comparison of AI Agent Traps lacking a second candidate passage). The information-target text is generic (11 distinct templates across 100 slots); QSPEC-094 and QSPEC-098 have the same generic out-of-scope target but different planned difficulty. Category membership is not sufficient scientific evidence for comparison: QSPEC-047 pairs Sufficient Context with Language Models Do Not Embed Numbers Continuously; QSPEC-066 pairs ShadAR with Autodata; these require a substantive shared dimension or reassignment within the frozen sample, not forced questions. Nine specifications reference at least one supported-only identity; retain corroboration for PDFs 029, 172 and 179. Page heuristic can select references or misleading section headings. No actual evidence, answerability, difficulty or scientific relationship is considered verified.

**Schema/engineering limitations:** finalized-question schema currently allows answerable records with null reference answers and empty claim/evidence lists, and inconsistent answerability/status combinations; its custom validator implements only a subset of JSON Schema. Require a real schema validator or explicit equivalent semantic checks before accepting generated items (nonempty references and essential claims, verified evidence with valid page provenance, bidirectional claim/evidence linkage, answerability consistency, validated status). Faithfulness and response relevancy are planned, not guaranteed computable for abstentions or empty contexts; separate non-applicability from failure at execution. Output final paths are protected, but predictable temporary paths (especially chart writer) lack complete collision/symlink protection; use unique temp paths or validate them before rerunning with custom destinations. Frozen-sample observations are hard-coded, which limits generality but is acceptable for this specific experiment. Eleven additional test definitions (73 total); local execution and Ruff logs not supplied. No target endpoint or external AI calls reported.

**Decision:** accept the structural blueprint and quotas; ready to begin Phase 1.6 with a mandatory source-grounding preflight rather than another extensive offline design iteration. Preserve sample and IDs, quotas, document/category coverage and cross-document targets. Verify or revise provisional source assignments/evidence plans using actual source content before generating each item. Log rejected plans and replacements; if targets are genuinely infeasible, obtain explicit review rather than silently relaxing them. Strengthen schema/semantic validation and safe artifact handling as part of generation setup, before accepting any candidates. Distinguish source-reference verification from human evaluation of target outputs (not permitted). Freeze the final verified dataset before target requests. No new RAG requests reported.


## Phase 1.6 — Question generation (initial run; repairs required)

Recorded 2026-12-02. Reviewed implementation commit `d67bb93cf29202f64de95ad6107043e0963bc7d9` on `phase1`.

**Purpose and implementation:** generate preliminary questions and source-grounded reference answers without contacting LiteratureExplorer. New generation, evidence preparation, candidate validation and Lehmus client modules, versioned prompts, separate candidate/final schemas and documentation. Uses local evidence packages and provided Gemma4/GPT OSS models; default two workers, maximum four, timeout 90s, configured 250-attempt budget, one repair per slot, two transport retries, temperature 0.1. Original source/sample inputs retained. Run commands: `uv run python -m literature_eval.question_generation --dry-run`, `--pilot`, `--resume`. Exact model output is not deterministic. All seven supplied generation artifacts were parsed; raw cache, local extracted texts, PDFs, pilot execution logs and local test/lint execution evidence were not independently accessible.

| Measure | Target | Observed |
| --- | ---: | ---: |
| Candidate slots | 100 | 100 |
| Usable preliminary candidates | 100 | 73 |
| Unresolved | 0 | 27 |
| Answerable / unanswerable | 90 / 10 | 72 / 1 |
| Conceptual | 20 | 18 |
| Paper-specific | 25 | 25 |
| Comparative | 20 | 15 |
| Multi-hop | 15 | 6 |
| Numerical/technical | 10 | 8 |
| Easy / medium / hard | 30 / 40 / 30 | 24 / 29 / 20 |
| Answerable source / category coverage | 40 / 28 | 39 / 27 |
| Cross-document comparative / multi-hop | 10 / 8 | 6 / 4 |

**Independent artifact checks:** all 100 candidate IDs and original type/difficulty assignments match Phase 1.5; four available input fingerprints (design config, original specifications, selected documents and refreshed manifest) match. 73 candidates have pending-independent-validation status and passed preliminary checks; seven additional unresolved unanswerable candidates also have passed structural checks, so 80 pass flags must not be interpreted as 80 usable candidates. All 177 evidence records of the 73 usable candidates have consistent document hash/path/catalog reference/page range, and all 222 essential claims have corresponding bidirectional evidence links. Quotation presence is reported by the implementation, not independently rechecked. 49 usable candidates record 111 replacements of approximate quotations by exact excerpts via lexical matching; these require semantic re-grounding, not automatic endorsement. Zero original-PDF visual checks recorded. Two source reassignments: QSPEC-047 substitutes RhinoInsight for the number-embedding paper; QSPEC-066 substitutes the multimodal human-prompting paper for Autodata. QSPEC-070 and QSPEC-064 retained with feasibility explanations. Missing coverage: We need a new ethics for a world of AI agents (Ethics). Five usable candidates use supported-only source identities; title corroboration remains preliminary (Q-021, 037, 038, 052, 061).

**Requests:** supplied summary reports 247 consumed attempts/unique cache entries (245 successful, two failed), 305 cache hits, 568 attempt rows, 0 retries and 2,167,916 tokens. Attempt rows sum to 246 reported actual requests, with 240 unique keys among rows recording a request (six repeated keys); token sums restricted to recorded actual-request rows are 2,174,586. Current reviewed summary code groups requests by max per cache key and sums token usage across replay rows; uploaded summary includes cache-derived accounting not fully reproducible from this code/artifact set. These discrepancies must be reconciled, not treated as exact API billing/usage. Failed calls and retries must count at transport boundary; cache hits do not consume requests or tokens. Budget is nearly exhausted; 3 nominal attempts remaining based on reported 247. No LiteratureExplorer requests reported.

**Blocking findings:**
- 27 unresolved slots; 18 answerable failures include exact-quotation, missing/empty question, insufficient evidence, out-of-package citations, claim coverage and multi-hop explanation failures. Nine planned-unanswerable cases remain unresolved. Resume currently replays cached failed-to-screen completions; it needs explicit targeted repair/re-generation with a new versioned attempt identity, preserving valid candidates/history.
- Preliminary screen accepts invalid questions: Q-067 repeats the generic information-target instruction instead of a self-contained question; Q-046/Q-053 refer to unidentified 'two studies/papers'. Multi-hop validator counts evidence records and checks nonempty relationship text rather than real independent reasoning; generic fallback rationale is injected automatically. Q-086 numeric_details lacks actual value/unit/conditions/tolerance schema enforcement; Q-081 reports experimental variability as answer tolerance. Three usable records (Q-072, Q-081, Q-083) contain single-character concern fragments, suggesting earlier-run normalization issues; current helper handles string inputs correctly, so revalidate saved candidates without assuming they reflect current code.
- Low-threshold fuzzy replacement of model excerpts can select exact but irrelevant passages; 49 usable candidates with 111 replacement notices need targeted semantic checks. Use app-assigned source passage IDs and extract exact text locally, not model transcription or fuzzy replacement as correctness proof. Do not equate exact quotation presence with entailment.
- Full-corpus investigation is performed before actual question generation using generic specification/title terms (e.g. not, sources, when), no alternative terminology, first 25 matches rather than ranked relevant evidence. All ten report 180 searched, but cannot establish answerability of generated questions. Search actual wording/claim/entities after generation, inspect relevant passages, record contradiction or scope evidence. Q-091 (ShadAR scripting language/framework) may be answerable; Q-092 and Q-096 are yes/no premise checks, not necessarily unanswerable. Q-094's espresso-bean wording is awkward; use natural defensible out-of-scope requests. Keep unresolved if evidence insufficient.
- Current code does not enforce all frozen extracted-text fingerprints, true per-HTTP-attempt durable accounting, complete claim semantic support, or per-slot checkpoint/retry history. Output directory safety check is weaker than previous phases for custom aliases: validate each output/cache against inputs/source and ownership, not directory containment alone. Keep corrections targeted to actual workflow.
- Sixteen new test definitions (89 total); no actual locked unit-test/Ruff logs supplied. Code review confirms implementation but not all requirements are independently executed.

**Decision:** Phase 1.6 not approved. Preserve artifacts/cache/history and freeze original sample/specifications. Repair offline first: use current schema and semantic screening on all candidates, identify specific actual evidence and question defects, repair 27 unresolved plus any newly flagged candidates only. Reconcile usage and fix request accounting/retry-cache semantics before any more live calls. Prefer local evidence selection and concise slot-specific prompts; use bounded incremental Lehmus budget only as explicitly configured and justified. Do not weaken quotas, semantic checks or final validation to get 100. No target endpoint testing until frozen final dataset. Phase 1.7 remains not started; independent scientific support validation will follow once usable candidate coverage and quotas are established.


### Phase 1.6 — Corrective implementation follow-up

Recorded 2026-12-02. Reviewed corrective commit `0b937d49b5c358ba73e47c55419dfa7e3b346cb8` on `phase1`.

**Artifact comparison:** independently read all seven refreshed uploads in Python and compared against previous uploaded files. Candidates, issues, revised specifications, unanswerable checks and attempts are byte-for-byte identical. The summary still reports 73 usable, 27 unresolved, 72 answerable and one out-of-scope candidate; 39/40 source documents, 27/28 categories, six cross-document comparative and four cross-document multi-hop candidates. All 100 IDs remain unique. Attempt log still has 568 rows, 246 recorded request attempts and 305 cache hits; summary reports 247 consumed attempts and zero consumed in its recorded process. Configuration has a newer run ID and changed conceptual/paper-specific prompt fingerprint, but still records budget 250 and full mode. The supplied output set does not establish a completed corrective generation run. Codex allowance exhaustion was reported by the student; precise stopping point is unknown.

**Implemented corrections on static review:** local PASS-* evidence IDs with unknown-ID rejection and strict exact bounded passage checks replacing automatic fuzzy substitution in new attachment path; conceptual/paper-specific prompt requests passage IDs; offline revalidation output and `--offline-revalidate` CLI; additional question and numerical checks; append-only HTTP attempt journal; conservative historical budget floor 247; two new test definitions (18 generation tests, 91 total). Original source verification and prior independent validation boundaries remain in documentation.

**Remaining blocking workflow issues:**
- Offline revalidation records findings but does not feed failed previously accepted slots into resume selection; `guarded` still skips all candidates with pending-independent-validation status, even if a new screen fails. Candidate and attempt writes still occur after gather completes. Do not run full generation or plain dry-run on the existing output directory: existing candidates are loaded only for resume/offline-revalidate, and dry-run can overwrite them with placeholders.
- New passage-ID contract applies only to the changed conceptual/paper-specific prompt. Comparative, multi-hop, numerical and repair prompts still instruct the model to transcribe quotes. Existing attachment supports legacy exact quotations; uniform passage-ID output is not yet enforced. Unchanged generation provenance has no explicit fresh repair attempt identity beyond repair index/package fingerprint.
- Unanswerable investigation still precedes candidate generation and searches generic specification terms, capped first matches, with no alternate terminology. It does not evaluate actual generated question wording.
- HTTP journal records responses/transport failures, but budget initialization does not consume journal history and summary still deduplicates attempts by max per key and sums cached usage. Journal itself does not include usage totals. New durable accounting is incomplete.
- New standalone-reference heuristic can accept ambiguous references merely because the sentence starts with a capitalized word. Previously accepted Q-046, Q-053, Q-067, Q-081, Q-086 and fragmented concerns remain unchanged in uploaded candidates. Numerical shape and multi-hop checks remain preliminary; original-PDF visuals and semantic entailment are not validated.
- Frozen extracted-text fingerprints and full per-artifact ownership checks are not yet implemented. No revalidation file, HTTP journal, new execution logs, or actual test/Ruff results supplied for this follow-up.

**Decision:** Phase 1.6 remains unapproved. Avoid another large Codex prompt. Preserve the student's snapshot and live cache. First run the explicit offline-only `uv run python -m literature_eval.question_generation --offline-revalidate` after syncing and preserving existing artifacts; inspect question_generation_revalidation.jsonl and local test/lint results. Use focused direct GitHub changes to address the necessary generation workflow blockers before another bounded live run. Keep the agreed 100-slot design and frozen sample. No new LiteratureExplorer requests are evidenced. No independent execution of local tests, PDFs, or Lehmus calls in this review.


### Phase 1.6 — Targeted repair results and final four slots (2026-12-02)

Following the student's report of exhausted Codex allowance, targeted fixes were implemented directly on phase1. Offline revalidation/repair planning identified 38 slots, preserving 62 preliminary candidates. Passage-ID prompts, incremental candidate persistence, request-start/finish/usage journal, bounded cumulative budget, and actual-question corpus investigation with preliminary answerability assessment were introduced.

**Run evidence:** six newly supplied artifacts (candidate, summary, issues, HTTP event journal, unanswerable checks, repair plan) were directly parsed in Python. 100 unique candidate IDs, 96 pending-independent-validation candidates and four unresolved records. The 83 previously usable question/answer pairs remain unchanged. Current usable distribution: 20 conceptual, 25 paper-specific, 20 comparative, 15 multi-hop, 8 numerical/technical, 8 planned-unanswerable (six insufficient evidence and two contradiction). Usable answerable count is 88, not the summary's raw 89 candidate_answerable status count, which includes unresolved Q-085. Difficulty counts 28 easy, 39 medium, 29 hard. Full 40-document and 28-category coverage; ten cross-document comparative and eight cross-document multi-hop slots. 265 essential claims and 253 evidence records, all bidirectional links internally consistent. Original-PDF visual checks still zero; exact extracted quotation presence reported by local validator, not independently rechecked here.

**Usage:** 80 journaled request-start records, 80 matching finish records (all HTTP 200), 80 usage records, no reported retries, 1,431,042 journaled tokens (1,346,729 prompt; 84,313 completion). Conservative historical baseline 247 plus 80 = 327 cumulative attempts, remaining 73 of our self-imposed 400-attempt generation allowance. This is Lehmus generation, not LiteratureExplorer usage. Pre-journal usage is uncertain. No target calls reported.

**Unanswerability:** all ten actual generated questions have recorded searches across 180 distinct contents. Eight passed the preliminary subtype check. This does not prove corpus-wide absence: ranking/short excerpts can miss evidence. Q-092 and Q-096 are ordinary yes/no premise checks, despite instructions; Q-095 may be answerable in Voyager; Q-093, Q-097 and Q-100 need closer comparison feasibility and source inspection. Resolve these in Phase 1.7; do not treat provisional status as scientific validation. Standalone question wording (e.g. Q-053, Q-082) and internal PASS IDs in some reference answers (e.g. Q-048) also need review.

**Four outstanding generation slots:** Q-085 has correct-looking quoted speed-up factors (15.3x, 8.5x, 6.4x) but legacy incomplete numeric metadata; Q-088 lacks a quantitative candidate in the assigned ethics commentary; Q-094/Q-098 are clearly unrelated subject questions for which the assessment returned insufficient evidence instead of out_of_scope. Committed narrow changes cbace7fe57341088f6259ac9ec4efeb5bf0b0049 (decimal-preserving passage boundaries, Q-085 scope and Q-088 source reassignment to Deliberate Lab, with exact local check of its deployment counts) and 2355ed778fa1c5727c9fc0f31afc682b6107d106 (clarify out-of-scope classification and assessment version). Q-088 stays in the frozen 40-document sample and Ethics remains covered by Q-008. The revised Q-088 numerical interpretation is the aggregate experiments/experimenters ratio, not a participant-level estimate. Changes are source-informed but not yet execution-tested locally.

**Decision:** 96/100 preliminary candidates, not approved yet. Repair the four remaining IDs only; preserve existing usable records and quota matrix. Re-run local tests/lint and offline repair plan. Full independent claim entailment, answerability, original-PDF visuals, question quality, and reference cleaning remain Phase 1.7 work. No new target system requests. 


### Phase 1.6 — Completion and approval (2026-12-02)

Reviewed the five final uploaded artifacts and repository head dcd89259f9443192f77dad15ab37c12b9b6836b6. All artifacts were read directly in Python. Final candidate count is 100; 100 unique question and specification IDs; all 100 candidate_pending_independent_validation and preliminary_check_results.passed=true. Offline repair plan has zero selected and unresolved slots. The 96 previously accepted records are byte-content equivalent as parsed JSON objects; exactly four question/reference pairs changed (Q-085, Q-088, Q-094, Q-098).

**Design adherence:** 90 answerable and ten planned-unanswerable (six no_sufficient_evidence_found, two confirmed_contradiction, two out_of_scope). Type/difficulty matrix exactly matches Phase 1.5: conceptual 10/8/2, paper-specific 10/10/5, comparative 0/10/10, multi-hop 0/7/8, numerical/technical 5/3/2, unanswerable 5/2/3 (easy/medium/hard). All 40 sampled documents and 28 categories represented by answerable records; ten cross-document comparative and eight cross-document multi-hop. Three source reassignments reported. No exact duplicate question texts and no near-duplicates reported by local summary. 272 essential claims, 255 evidence records, zero broken bidirectional links, and no internal source ID/hash or physical-page/index discrepancies found. All 255 evidence records marked exact_match_extracted_text by the local implementation; original PDF visual checks zero. The ten unanswerable check records match candidate answerability_evidence, all actual question strings match their investigated strings, all report 180 searched distinct contents and search_complete=true.

**Final repairs:** Q-085 now supplies separate structured numerical metadata for Voyager's reported wooden/stone/iron speed-up factors 15.3x, 8.5x and 6.4x. Q-088 uses Deliberate Lab's quoted 88 experimenters and 597 created experiments, giving 597/88=6.78409... rounded to 6.8 and explicitly qualifying the aggregate ratio. Phase 1.7 should distinguish reported experimenters from accounts (not explicitly established by the quoted passage), mark 6.8 as derived rather than directly reported, and supply appropriate count metadata. Q-094 and Q-098 now have actual-question investigations and out_of_scope assessments; Q-094's premise about a historical pigment-production enzyme may be artificial and warrants review. Out-of-domain questions need natural wording, and the planned difficulty remains a design label rather than measured performance.

**Request accounting:** final 276 journal rows = 92 distinct started, 92 finished (all status 200), 92 usage; event-ID sets identical. Zero recorded retries. Latest increment 12 HTTP attempts; 247 conservative historical baseline + 92 journaled = 339 cumulative of 400, remaining 61. Journaled token totals verified: 1,471,445 prompt, 93,828 completion, 1,565,273 total. Older pre-journal usage uncertain. These are Lehmus generation/assessment requests, not LiteratureExplorer calls. No target calls reported.

**Decision:** approve Phase 1.6 as candidate generation complete, not final dataset approval. No additional generation run required. Keep candidate file, prior snapshots, evidence provenance, request journal and configuration unchanged as Phase 1.7 inputs. Phase 1.7 must assess claim entailment and reference completeness, standalone question clarity, comparison and multi-hop scientific reasoning, all ten unanswerability classifications (especially ordinary yes/no Q-092 and Q-096 and possible answerability of Q-095, Q-093, Q-097, Q-100), numerical PDF verification, and supported-only source identities. 43 candidates still carry the historical approximate-quotation replacement concern and merit specific entailment review. Numerical metadata for Q-088 and Q-090 remains incomplete at individual claim level. All reference_answer strings were rechecked for literal PASS- identifiers and none contained them. This review verifies uploaded artifact structure, not the underlying local PDF text, semantic truth of all reference answers, or independent execution of local tests. Missing final issues JSONL was not supplied; final offline plan and actual candidate statuses independently confirm no unresolved slots. Preserve planned 100-slot design and do not query target until Phase 1.8 finalization.


### Phase 1.7 — Initial implementation review (2026-12-02)

Static source review of commit f1825e1a94ed81150f7f12d90d9b8f00c6cf6748. Five new files implement a focused validation module, prompt, schema, documentation and four unit tests. The evidence_preparation.py changes are formatting only. Structural screening reuses the candidate validator, checks stable IDs, quota matrix, duplicate wording and coverage counts; the CLI provides offline, six-question pilot, resume and selective execution. A separate cache/journal, alternative-model routing, bounded source context and numerical PDF checklist are present.

**Blocking findings before semantic pilot:**
- The semantic schema is fingerprinted but not used to validate responses. Nested quality/reference/relationship criteria have no required keys or status constraints. The parser compares sets of claim IDs, permitting duplicate IDs and not validating evidence links. The new response-parser test accepts a claim-only response. decide_status can accept incomplete assessments; ignores relationship assessment and several failed/uncertain reference criteria.
- Unanswerable records have no dedicated semantic classification/verdict, and deterministic investigation checks do not gate acceptance. The investigation checker permits missing wording/empty search details, and does not check all 180 sources or subtype consistency. Unanswerable questions must not be certified from generic question-quality results.
- RequestBudget(maximum_attempts) resets the allowance per invocation rather than subtracting journaled Phase 1.7 request starts. The summary counts journal rows rather than HTTP attempts, retries, cache hits and usage separately.
- semantic_validate appends results only after gather completes. Resume identity is candidate hash alone, not prompt/schema/specification/context/model identity. Successful HTTP responses with invalid semantic JSON may stay cached and replay unchanged. Summary uses last result by question ID without checking current candidate fingerprint and counts history rows as evaluated candidates.
- main always recreates the validation candidate copy from Phase 1.6 and rewrites PDF checklist decisions; no implemented mechanism loads reviewed candidate revisions or incorporates explicit PDF review decisions. The PDF checklist only includes evidence linked to claims with numeric_details; numerical claims with missing metadata may be omitted. Deterministic derived arithmetic validation is absent.
- Dataset issues and per-question structural/unanswerability errors are not all incorporated into final readiness and remaining issue counts. Summary does not report semantic failure reasons, status breakdown by type/difficulty or true validated unanswerability decisions. Manifest is fingerprinted but not used for source validation. Fingerprints are recorded, not enforced across resumes.
- Only four new tests, none exercising live-path mock resume, cumulative budget, incremental persistence, schema completeness, or immutable inputs. Native JSON mode is requested without a verified compatibility pilot; Phase 1.6 used plain JSON instructions and local parsing.

**Decision:** implementation foundation accepted for further correction; Phase 1.7 not approved. Do not execute live pilot yet. Make a narrow corrective pass on acceptance gates, semantic schema, answerability, journal-based budget, resume/persistence, reviewed revisions and PDF review integration, then run offline tests and provide the actual structural summary/issues/checklist. No local execution results or Phase 1.7 output artifacts were supplied for this review. No target system calls reported.


### Phase 1.7 — Corrective implementation review (2026-12-02)

Static review of commit ce0b742a240e449e681dc3a72de87e2cb69d5066. Corrective changes cover the five Phase 1.7 files. Strict JSON response schema is now enforced; duplicate/missing essential claim IDs and unknown evidence IDs are rejected; all applicable assessment statuses are used in decision logic. A dedicated unanswerability assessment is present. RequestBudget is initialized from the cumulative journal start count, with retries/cache hits/token accounting. Per-question atomic checkpointing and provenance fingerprints (candidate/specification/prompt/schema/context/model) are implemented. Reviewed candidate copies and fingerprint-matched PDF decisions are preserved. Seven Phase 1.7 unit test methods are defined, up from four.

**Remaining issues found in actual source:** (1) semantic_validate passes numerical_reviewed=(candidate_id in numerical_reviewed_ids) for every candidate, so the 90 nonnumerical candidates necessarily remain pending even if all semantic checks pass. (2) numerical_reviewed_ids accepts any one approved evidence row with complete metadata, not all required rows; a rejected or pending second row is not a gate. build_summary reuses stored validation_status and therefore does not recompute the status after PDF review decisions change. (3) validate_unanswerability findings are appended to issues but not incorporated into structural/acceptance gating; checks do not compare the candidate's embedded investigation with the external record or enforce subtype/status agreement. The semantic payload includes the prior assessment and classification, risking anchoring. It omits candidate expected_behavior. (4) semantic response uses native_json=True and default max_tokens=1800 for a 22-criterion structured response, with possible compatibility/truncation issues. No live pilot has verified this. (5) summary filters current results by candidate hash alone, counts historical completed records, ignores current structural errors when stored results exist, and remaining_issues excludes structural and semantic findings; status breakdown by type/difficulty is still absent. (6) partially supported essential claims are classified minor revision; scientific support defects need major revision. Claim verdict evidence IDs are globally checked but supported verdicts can have no evidence or unrelated linked evidence. Numerical arithmetic verification and explicit independent review of ambiguous/unanswerable items remain pending.

**Decision:** core infrastructure materially improved, but final validation statuses are not reliable until the narrow decision/reporting corrections above. No need for another architectural rewrite. Recommend a small corrective Codex task, local offline tests and structural artifacts, followed by a bounded six-question pilot only (cumulative cap 12, concurrency two), stopping before full validation. No test outputs or offline artifacts were supplied for this review; seven test methods inspected statically, not executed. No Phase 1.7 live requests or LiteratureExplorer requests evidenced.


### Phase 1.7 — Offline and first semantic pilot review (2026-12-02)

Reviewed source commit 5c52a95c7656da7b8da278e04c2983a3c562cd97 and six uploaded Phase 1.7 artifacts directly. Corrections implement strict claim-linked evidence acceptance, nonnumerical exemption from PDF review, all-row numerical review readiness, unanswerability investigation gating, plain JSON with max_tokens=3200, major revision for partial essential claim support, and status breakdowns. Eight Phase 1.7 test methods defined; no independent execution or user test transcript supplied.

**Offline gate:** uploaded summary reports 100/100 structural passes, exact planned type/difficulty distribution, 40 documents and 28 categories; ten unanswerability investigation records have empty error arrays. Numerical checklist has 16 pending evidence rows across all ten numerical questions. Missing numerical metadata flags on Q-088 CLAIM-001/002/004 and Q-090 CLAIM-001/003/004/005/006 require review (not necessarily every linked claim is numerical). No original PDF visual review evidenced. Approve 1.7.1 based on local structural outputs, not independent source access.

**Pilot evidence:** actual HTTP journal has six distinct starts, six matching finishes (all HTTP 200), six matching usage records, zero retries/cache hits; 50,632 prompt and 8,572 completion tokens = 59,204 total. Six of temporary cap 12 consumed; six remaining, or 194 of proposed total 200. No LiteratureExplorer calls evidenced. Results JSONL actually contains five records: Q-001 and Q-021 invalid_response/StructuredOutputError, Q-046 complete/requires_major_revision, Q-066 complete/validated, Q-081 complete/pending_review. Issues JSONL additionally reports Q-091 invalid_response, absent from uploaded results file. All three Gemma requests produced complete records; all three GPT OSS requests reportedly failed response parsing/validation. Exact exception messages and cached completion contents unavailable; cannot infer JSON syntax versus schema/claim-link failures from error class alone. Nine supported claims and one partial across the three complete assessments. Q-046 unsupported statement concerning confidence intervals/standardization needs source review. Q-081 latency 32.67 +/-10.13 seconds and 44.1 FPS need original PDF verification, especially fragmented table quotation. Q-066 passed semantic pilot, not independent original-source verification.

**Artifact consistency:** uploaded summary reports zero requests and zero semantic results while config records live mode and cap 12, and journal/results show completed calls. Issues file has 15 entries including ten investigation review notices and five semantic issues, but summary remaining_issues=10. Q-091 is present only in issues/journal. Files may come from different snapshots; regenerate summary offline and provide consistent exports. Latest source also passes only base issues into build_summary, retains stored decisions after PDF review, filters history by candidate hash alone rather than full current provenance, and suppresses precise StructuredOutputError details. Invalid responses are indexed as completed-for-resume, so ordinary pilot resume will not retry them; inspect cached responses using cache keys from journal and current schema before deciding minimal fix. Preserve cache and journal, do not delete request history. Prompt asks for verbose 22-criterion JSON; simplify only if diagnostics justify it, explicitly define applicability and avoid previous verdict anchoring. Native JSON disabled, so HTTP success does not imply valid structured response.

**Decision:** structural stage approved; semantic pilot not yet approved (3 complete semantic records, 3 reported invalid). First obtain exact offline parser diagnostics from the three cached responses; refresh summary and consistent results. Make focused fix only, then retry failed pilot slots with a fresh provenance/request key, preserving three successful results and cumulative cap 12 (remaining six). Do not run full semantic evaluation until pilot response compliance and reporting are confirmed. Final decision aggregation/PDF gate recomputation and independent numerical and unanswerability review remain required.


### Phase 1.7 — Pilot parser diagnostics review (2026-12-02)

Reviewed commit fe46cdde750871b82d9a7b4495bf8a684fb92309, the student's Codex diagnostic report and four refreshed artifacts (summary, issues, configuration, PDF checklist), read directly in Python and compared with prior uploaded results/configuration. Codex reports 99 passing unit tests, Ruff pass and offline validation success; these tests were not independently executed in this review.

The diagnostic artifacts confirm three recorded parser errors: Q-001 supported claim cited its linked evidence plus other valid evidence; Q-021 and Q-091 used scientific_meaningful rather than scientific_meaningfulness. All three diagnostics record finish_reason=stop. Raw cached completions were not supplied, so their completeness and exact content rely on Codex's local inspection. Static source review confirms narrowly scoped alias normalization, intersection-based linked-evidence requirement for supported claims, unchanged strict schema, cached diagnostic records, and explicit retry identity. No new HTTP requests reported. Current accounting remains six attempts, zero retries/cache hits, 50,632 prompt and 8,572 completion tokens (59,204 total), with six remaining under pilot cap 12. All seven input fingerprints and schema fingerprint match the previous configuration; prompt fingerprint changed from 48135adad834f83cf9087de80abf2a25e723e5fa99727e619e252e12ded28623 to c3e91b2f472bd9a4e9cd5af06a06512115a900d353593c2a2243d025ea6a6ad2.

**Remaining reporting/efficiency blocker:** new exact prompt-fingerprint filtering excludes all three previously complete assessments; summary therefore reports zero evaluated and 100 pending. The 13 issue records are ten investigation review notices with no errors and three historical parser diagnostics. New code diagnoses cached responses but does not recover them as completed semantic assessments. Fresh retry identity also prevents ordinary resume from recognizing recovered/retried results by exact provenance unless explicitly handled. Retry-invalid selection uses any historical invalid record, not the latest applicable status. Numerical decision recomputation still uses stored statuses in summary. The four newly uploaded files do not include the refreshed results JSONL, so preservation of all latest result records cannot be independently established.

**Decision:** no new requests yet. Replay all six original cached completions offline with the corrected parser; preserve original request/prompt provenance and record explicit compatibility/replay provenance rather than misrepresenting historical prompts. Count compatible complete records in summary/resume and keep historical diagnostics distinct from current issues. Recompute current acceptance gates. If all six parse, approve pilot execution readiness after reviewing actual replay results; only retry genuinely unrecoverable responses with explicit cumulative cap 12. Structural gate remains approved; semantic pilot approval pending. No LiteratureExplorer requests evidenced.


### Phase 1.7 — Offline pilot recovery approved (2026-12-02)

Reviewed source commit 6480c9e2b59007b3d80ae061439c2018e4e6c3d4 and three newly uploaded artifacts by directly parsing the JSON/JSONL files. All six pilot questions now have complete structured assessments. The results history has 21 rows: 3 original invalid responses, 3 diagnostic records, 3 original complete assessments and 12 replay records. The 12 replay records refer to six unique cached responses; replay-of-replay duplicates are not new independent assessments. The latest result per question yields 15 supported and one partially supported essential claim, matching the summary. All replay records report zero HTTP attempts. Original request provenance and separate replay provenance are retained. The summary reports six total HTTP attempts, zero retries and 59,204 tokens, unchanged from the previous verified journal; no new journal was uploaded in this review.

**Individual decisions:** Q-001 and Q-021 validated (four and two supported claims respectively); Q-046 requires major revision (one partially supported of three claims, confidence-interval/standardization assertion needs source review); Q-066 validated (five supported claims); Q-081 pending original PDF review (two supported claims); Q-091 recorded as major revision because all five ordinary reference-answer criteria fail solely due to the intentionally null reference answer. All its question-quality and unanswerability criteria pass. This last result is an applicability defect in decide_status, not evidence that the question itself requires revision. Do not invent a factual reference answer; assess expected abstention and actual answerability instead. All ten unanswerable questions still require independent investigation review.

**Remaining implementation caveats:** semantic_validate still skips only exact request provenance, not compatible replay records; unrestricted --resume may resend the six pilot questions after the prompt change. Use explicit selection of the remaining 94 IDs for the initial full semantic screening. The replay function replays its own historical replay records on subsequent invocations, and maps cache keys by question ID rather than original request provenance. This causes duplicate history and can misattribute responses after candidate revisions or multiple calls per ID. Do not apply revisions until replay provenance is tightened. Summary still uses stored decisions rather than recomputing after PDF reviews. Uploaded issues file has 16 rows (10 unanswerability review notices, 3 current semantic findings, 3 historical diagnostics); summary correctly excludes the historical diagnostics from its count of 13 current issue records, but unevaluated questions are tracked separately.

**Decision:** approve 1.7.2 pilot execution/response-format gate (six of six recovered, no extra requests), not final scientific acceptance. Proceed to initial semantic screening of the remaining 94 unchanged candidates with explicit question-ID selection, separate cumulative Phase 1.7 cap 200, concurrency 2. Treat results as preliminary; fix applicability/status recomputation and replay identity before targeted revisions/final acceptance, using already recorded assessments wherever possible. Preserve all artifacts and request history. No additional generation or LiteratureExplorer evaluation requests. No independent execution of local tests or original PDF inspection in this review.


### Phase 1.7 — Initial full semantic screening review (2026-12-02)

Reviewed six uploaded artifacts directly in Python and repository head 4feb4d6aaeb4521e4145c17e5ee2f26ec5e51481 (validation implementation remains 6480c9e2b59007b3d80ae061439c2018e4e6c3d4). All 100 candidate IDs have results; latest per-question records: 94 complete, six invalid_response (Q-002, Q-064, Q-086, Q-093, Q-096, Q-097). All 100 latest candidate fingerprints match the approved Phase 1.6 candidate records; original candidate-file SHA-256 2fb062047c94fa312bfd479e385cf3639c05c04157cc07c1fc47d9bd28d2e5f7 also matches the uploaded configuration. All 100 structural passes, 40-document and 28-category coverage retained. Status counts 71 validated by current judge/logic, 10 major revision, 19 pending (13 with completed assessments and six invalid). Claim verdicts: 254 supported, six partially supported, five insufficient evidence, zero contradicted across 265 of 272 claims; seven unassessed. These are preliminary validator judgments, not target-system evaluation scores.

**Request journal:** 304 events, 104 distinct starts, 100 distinct finishes (all HTTP 200), 100 usage events; matching finish/usage IDs. Four starts without recorded finish (Q-002, Q-003, Q-019, Q-020), each later attempted again. Cause not proven by journal; count all starts conservatively. 785,605 prompt +147,605 completion =933,210 recorded tokens. Zero retry_index>0 events; four additional attempts across invocations are not client retries. 96 of our 200-attempt Phase 1.7 allowance remain. No target calls evidenced.

**Scientific issues:** ten answerable candidates require focused source inspection: Q-003,009,011,013,026,039,046,068,073,077. Judge findings include fragmented/insufficient evidence, extra unsupported statements, or scientific reasoning not sufficiently linked. Inspect full local pages and original sources before removing or replacing facts; judge disagreement alone is not proof of error. Q-046 uses unidentified 'two studies'; Q-077 includes internal PASS identifiers with Unicode dash, missed by previous literal checks. Nine numerical assessments complete, Q-086 invalid. Sixteen PDF checklist rows still pending across all ten numerical candidates. Q-088 and Q-090 metadata flags need distinction between numerical and nonnumerical claims.

**Unanswerability:** seven complete, three invalid (Q-093,096,097). All seven complete unanswerability assessment sections pass, but Q-091,092,094,095 recorded major revision, largely because ordinary reference-answer criteria penalize intentionally absent factual references; Q-094 also penalized for being out-of-scope. Fix criterion applicability without treating that as scientific validation. Q-092 and Q-096 are ordinary yes/no premise questions with explicitly supported negative answers in their expected behavior; rewrite as substantive false-premise questions while preserving subtype and verify against sources. Check Q-093,095,097,100 feasibility/answerability using actual source papers; Q-094's unrelated historical-enzyme premise is artificial. Lexical absence and agreement by a judge do not establish absence.

**Implementation caveats:** result history has 150 rows (137 complete, nine invalid, four diagnostics), including 46 replay records for only 22 distinct cache keys. Deduplicate interpretation by current candidate and original request. Current replay function can replay replay records and selects latest cache key by question ID; do not use that association after revisions. Require exact original request/cache provenance, no recursive replay, preserve immutable history, use a single current compatible result. Current summary still uses saved decisions rather than recomputing current PDF/structural gates. Four historical diagnostics are separate from 39 current issue entries; 10 of those entries are investigation review notices with no errors, not 10 detected failures.

**Decision:** initial semantic screening reviewed, not yet approved as complete (94/100 parsed). Recover the six invalid responses offline using strict claim/schema checks and record exact diagnostics; fix applicability and replay/current-decision handling before edits. In parallel prepare source-grounded correction proposals for the ten scientific flags and actual original-PDF review checklist. Keep the 100-slot design and original generation artifacts; only retry/revalidate unresolved or changed candidates with remaining cumulative budget. No full regeneration or full repeat of semantic screening. Independent local source-PDF inspection and actual cache content remain unavailable to this reviewer. No independently executed local tests in this review.


### Phase 1.7 — Offline recovery and revision proposal review (2026-12-02)

Reviewed source commit b1bd5789fb679a62b2a4064a69453ddb14821fb1 and all five uploaded artifacts by parsing their complete JSON/JSONL contents. All 100 latest result candidate fingerprints match the approved Phase 1.6 candidate file (SHA-256 2fb062047c94fa312bfd479e385cf3639c05c04157cc07c1fc47d9bd28d2e5f7). No candidate revisions have been applied. Latest result coverage: 95 complete and five invalid. Current effective summary: 75 validated (including seven unanswerable), seven major revision, 18 pending; 255 supported, seven partially supported and five insufficient-evidence claims among 267 assessed of 272 original claims. All 100 structural passes, 40 documents, 28 categories and quotas preserved. Reported request accounting unchanged at 104 starts and 933,210 recorded tokens; 96 of 200 self-imposed Phase 1.7 attempts remain. No new HTTP journal uploaded; unchanged accounting is confirmed from the summary, not independently re-counted for this turn.

**Recovery and code:** Q-064 recovered through nonapplicable unanswerability status normalization. Its two claim verdicts (one supported, one partial) expose a potential misattribution of the 86% WASP result to dynamic cloaking; add Q-064 to scientific correction proposals. Q-064 is comparative, not multi-hop. Five unrecoverable cached responses have finish_reason=stop: Q-002 lacks claim-linked citations; Q-086 has empty internal-identifiers assessment explanation; Q-093/096/097 have unexpected essential claim IDs. Do not waive applicable scientific checks. Ordinary reference-answer criteria are now excluded for unanswerable candidates, and relevance is excluded for out-of-scope subtype; effective decisions are recomputed from current structural/PDF/semantic gates. Replay skips replay-of-replay records and matches original cache provenance. History contains 233 records, including 119 replay records for 95 distinct cache keys; prior duplicated history remains, appropriately preserved. Current summary reports 26 semantic issues using saved decisions, whereas issues file and effective statuses have 25; fix reporting from same effective decision map. Ensure replay only uses an unchanged candidate fingerprint and original request provenance, and current result selection/resume respects current applicable inputs rather than any historical success. The latest commit changes only dataset_validation.py; no new test execution evidence supplied.

**Proposal review:** 30 records: ten scientific, ten numerical, ten unanswerable. Ten scientific proposals offer useful relinking or constrained content corrections, not complete executable revisions. Add Q-064 and inspect Q-002, for a maximum 32 distinct focused review IDs. Verify exact local excerpts/full document hashes/page indexes and preserve meaningful cross-source contributions (especially Q-073, whose proposed TOOLUNIVERSE-only evidence could undermine its cross-document multi-hop design). Q-046 needs named sources and scientifically comparable dimensions; do not retain unsupported confidence-interval or standardization claims. Q-084 should remain numerical/technical within the frozen quota, using a justified technical 1/N split or a source-supported replacement, not simply reclassify. Q-088 and Q-090 proposals report original rendered-page inspection but request metadata/evidence changes; no accepted PDF review decisions yet. All 16 checklist rows remain pending; eight claim-level metadata flags across Q-088/Q-090 require distinction between numerical and nonnumerical claims.

**Unanswerability:** seven automated passes are not independent acceptance. Q-092/096 confirmed from original candidate wording to be answerable yes/no questions with negative expected answers; replace with substantive false-premise test items preserving subtype. Q-093/095/097/100 require genuine feasibility/answerability checks; proposals to ask whether a comparison is supported risk producing ordinary answerable questions. Preserve the 90/10 design and subtype quotas: replace unsuitable unanswerable candidates within the same slot instead of converting them to answerable. Refresh actual-question searches against all 180 contents for changed unanswerable wording and preserve original investigations separately. Record explicit source-based review of all ten unanswerable questions, not just model agreement.

**Decision:** accept proposals as useful working drafts, not scientifically approved corrections. Apply minimal source-grounded revisions only to the separate Phase 1.7 candidate copy; retain immutable Phase 1.6 artifacts and exact before/after hashes. Visually inspect all numerical evidence pages and record candidate-specific PDF review decisions only after revisions are finalized. Revalidate changed candidates and the five invalid IDs, skipping unchanged completed results; use remaining 96 attempts conservatively. Avoid further large infrastructure tasks. Do not finalize until unresolved support, source grounding and answerability issues are resolved or explicitly documented. No target evaluation requests evidenced. Reviewer inspected uploaded artifacts and repository source, not local original PDFs or raw cached completions; source-review findings rely on the supplied proposals.


### Phase 1.7 — Applied candidate revisions reviewed (2026-12-02)

Reviewed source commit 80747850959e45f0e099593f7c994afdccc9329b and all five new artifacts by directly parsing the complete files. Compared the revised candidate copy against the approved Phase 1.6 upload (original file SHA-256 2fb062047c94fa312bfd479e385cf3639c05c04157cc07c1fc47d9bd28d2e5f7). Exactly 32 records differ, exactly matching the plan; all 32 before/after canonical JSON SHA-256 fingerprints match. The other 68 records are unchanged. All type/difficulty quotas, 90/10 classification, 40-document and 28-category coverage, ten cross-document comparative and eight cross-document multi-hop slots remain intact. No source assignment changes, duplicate question strings, broken bidirectional claim links, or missing assigned-document evidence in answerable records. Essential claims now 270 (previously 272). Offline summary reports 100 structural passes, 68 current validated and 32 pending new assessments; 206 supported claims for unchanged candidates. Reported usage remains 104 starts and 933,210 recorded tokens, 96 remaining of 200. No fresh journal supplied; no new requests reported. Codex reports 99 passing unittest tests and Ruff; not independently executed.

**Numerical review:** 16/16 review entries marked original_pdf_reviewed for all ten numerical candidates, all candidate/evidence fingerprints match, no missing metadata flags. The student's local agent reports inspecting rendered pages; the recording script stamps decisions and does not itself inspect pages. Actual rendered pages were not supplied to reviewer. Q-088 correctly computes 597/88 rounded to 6.8 and no longer calls experimenters accounts; however its derived-ratio numeric_details still uses exact-as-reported tolerance and directly-reported justification, which must be corrected to derived arithmetic with rounding. The qualitative distribution caveat is not itself a numerical measurement.

**Important remaining source/payload issue:** all ten revised unanswerable candidates contain updated question_searched strings, 180 searched documents and local review statements. However their ranked candidate_matches and prior assessment are unchanged from the Phase 1.6 records. review_unanswerable_phase17.py searches wording-derived terms across the extracted corpus but only updates term-document counts and review notes in the separate overlay; it does not regenerate ranked matches or write these updated search details to the candidate copy. build_validation_messages uses embedded candidate investigation, not the overlay; it removes prior assessment/classification but still sends old ranked excerpts and old selected-match IDs. Thus fresh search provenance is not fully reflected in the semantic input. For changed questions, regenerate relevant excerpts using the existing corpus investigation helper and actual new wording, inspect them, preserve historical evidence separately, and synchronize candidate/overlay records before revalidation. The external overlay itself and actual local source pages were not supplied. Q-093 and Q-097 still ask whether a shared metric exists; prefer asking for an actual unavailable head-to-head numerical result so the abstention design is unambiguous. Q-092 premise should explicitly claim a majority failed, rather than imply no failures occurred, since ten errors were reported. Q-068 still presupposes both benchmarks advocate configuration-level evaluation while the revised reference correctly distinguishes ALE's motivation; revise question and ensure all limitation claims have supporting excerpts. These are narrow content/provenance corrections, not reasons to rerun all generation.

**Code:** revised-fingerprint check prevents replaying old assessments against modified candidates. Effective current decision counts now used in summary; summary reports 42 issue/notice records (32 unassessed candidates, ten investigation notices) while issues JSONL contains only ten investigation notices and nine historical diagnostics, so summary and actual issue list use different accounting; distinguish pending work from errors. Selective --resume with all 32 changed IDs is safe against reuse of the original candidate fingerprints; preserve 68 previously accepted records. No additional architecture changes needed.

**Decision:** accept the applied revisions and reported numerical review records as structurally consistent, subject to the focused remaining content/evidence corrections above. Refresh the revalidation plan after any further edits, including fingerprints and any affected numerical review decisions. Then run only the 32 revised slots (or actual plan IDs) with a cumulative cap of 200, concurrency 2; no full repeat. Expected 136 total attempts without retries, leaving 64 for unresolved cases. No LiteratureExplorer requests evidenced. Final Phase 1.7 approval remains contingent on current semantic assessments and defensible source-grounded questions; no claim of independent PDF inspection or independent test execution.


### Phase 1.7 — Selective revalidation connectivity failure (2026-12-02)

Reviewed source commit 401ac7edf95086f03e09763e5c838731b26cb2b3 and all eight uploaded files by directly parsing the complete JSON/JSONL artifacts. The 100 current candidates are intact; exactly 32 differ from the approved Phase 1.6 original, matching all before/after canonical JSON SHA-256 fingerprints in the revised plan. All 16 numerical review entries are marked reviewed and match current candidate and evidence fingerprints. All ten unanswerability overlay records match the embedded evidence objects, each reports 180 searched documents and 12 ranked candidate matches; all ten ranked match lists differ from their Phase 1.6 predecessors. Q-068 question wording, Q-088 calculated/rounded ratio metadata, Q-093 and Q-097 measurement requests are corrected. Q-092 now states the reported pass rate in the question itself and asks how it contradicts a false premise; this supplies its own answer and should be made a natural false-premise request without revealing the result (e.g. ask for the documented causes of the alleged majority of attention-check failures), with refreshed wording-specific evidence and ledger entry. Q-096 is now a substantive false-premise question. The actual original PDF pages and local corpus are not available to the reviewer; review records establish reported local inspection, not independent visual verification.

**Failure diagnosis:** 492 HTTP journal events = 200 distinct starts, 192 finishes, 100 usage events. The first 104 starts belong to prior screening; the subsequent 96 starts (18:43:35–19:42:43 EET) produced 92 ConnectTimeout transport failures and four starts without recorded completion, zero HTTP responses, zero new token usage. All 60 automatic retries in the cumulative journal belong to this failed period. Only 14 distinct revised questions had HTTP attempts before the cap was reached; the other 18 did not. Repeated invocations and retries compounded the loss. Total recorded token consumption remains 933,210. Current applicable results: 68 complete, 12 failed with TransientRequestFailure, 20 failed with RequestBudgetExceeded. The summary correctly shows 68 validated, 32 pending, 100 structural passes, 206 supported essential claims for unchanged records, no PDF reviews pending. Revalidation plan still contains pre-run accounting (104 used/96 left); journal is the source of truth and the actual remaining allowance is zero.

**Code review:** LehmusClient defaults to a 90-second HTTP timeout and two automatic retries; all transport timeouts/network errors are treated as retryable. dataset_validation catches failures per candidate and continues scheduling remaining items without a circuit breaker. Concurrency cannot remedy unreachable service. Cause of connection timeout (VPN, routing, endpoint availability, etc.) is not established by the journal. No data loss detected. No new LiteratureExplorer calls evidenced. A 200-attempt cap is a self-imposed Phase 1.7 control, not a course-imposed Lehmus cap; do not erase or discount failed attempts. If the student chooses to extend the cap, record that decision explicitly. First restore university connectivity and run a single selected candidate with cumulative cap 201 and concurrency one, allowing only one additional journaled HTTP attempt. Only on a successful connection proceed to a narrowly extended cap (proposed 240, for 32 revised items plus a small reserve), concurrency two, with fail-fast protection or bounded batches. Do not retry the entire dataset or use --retry-invalid for transport-failed revised records. Correct Q-092 answer leakage before the bulk run. If service remains inaccessible, stop requests and document the limitation; a 68-only dataset excludes all numerical and unanswerable slots, so do not silently substitute it for the original balanced 100-item design. A source-reviewed subset/tier with clearly distinguished validation status may be used if necessary, with sensitivity analysis and transparent limitations.

**Decision:** structural revision verification accepted; semantic revalidation blocked by connectivity and exhausted self-imposed attempt budget, not candidate quality. Prior 68 accepted assessments remain applicable. No independently executed local tests in this review.


### Phase 1.7 — VPN recovery and selective revalidation review (2026-12-02)

The student confirmed that the university VPN had been disconnected during the earlier timeout period. Reviewed the eight newly uploaded artifacts and existing Phase 1.7 implementation (repository head before this review: 1ac7d5db4cd5aeac853dff24aa35b7f24591f481; latest substantive validation commit 401ac7edf95086f03e09763e5c838731b26cb2b3). Parsed the complete JSON/JSONL files locally. Candidate file is byte-identical to the previous revised upload (SHA-256 4c6a77a096fce7c2d339d253f901af2a5658cc4e8057d6389b1d9cd442593811); exactly 32 records differ from the original Phase 1.6 set and all 32 fingerprints match the plan. The two uploaded revalidation plans are byte-identical and still report pre-run accounting; journal is authoritative. All ten unanswerability overlay evidence objects match the current candidates. The earlier 16 PDF-review records remain applicable because candidate bytes are unchanged; actual rendered pages were not independently inspected. Quotas, 90/10 answerability, 40-document and 28-category coverage are preserved.

**Results:** 100 structural passes reported; 95 complete current semantic assessments, 92 validated, two complete but pending evidence review, one major revision, five invalid structured responses. Of 270 essential claims, 261 assessed: 259 supported and two insufficient evidence. No unsupported verdict is waived. The remaining eight IDs are Q-011, Q-077, Q-085, Q-090, Q-092, Q-096, Q-097, Q-100. Q-011 contextual-modification claim is not supported by the revised interleaved page-1 excerpt; original candidate used page index 2 for response analysis/pattern identification, so inspect the actual source and relink or narrow the claim. Q-077 links its truncation trend to the abstract; validator also describes a potentially different trend, so verify the actual section/figure and correct answer, claim and evidence rather than relinking blindly. Q-097's relevance failed; the prior 180-document manifest contains ChoiceMates but no paper titled AgentVerse, so choose a scientifically meaningful unavailable comparison with another actual in-corpus system (or substantiate existing question against the corpus), preserving subtype/difficulty. Q-092 still leaks the pass rate in its question and must be rewritten to a substantive false-premise request without the answer. Q-085/090/092/096/100 have StructuredOutputError; exact current failure reasons require offline replay of the matching cached completions. Preserve existing scientific checks and do not invent missing assessments.

**Journal:** 588 events = 232 distinct starts, 224 finishes, 132 usage records. 132 HTTP 200 responses, 92 ConnectTimeout transport failures, eight starts without recorded completion. Last 32 starts cover exactly 32 distinct revised candidates and all finished HTTP 200. Cumulative 60 retry-index-positive events belong to the previous connectivity failure; 990,095 prompt +193,142 completion =1,183,237 recorded tokens. Under the extended 240-attempt cap, eight attempts remain. No LiteratureExplorer requests evidenced. Recover cached responses offline before spending this reserve; revalidate only unresolved or changed candidates, with exact selection and a fresh retry identity when needed. If further independent semantic checks cannot be completed, document source-reviewed vs judge-validated status transparently before finalizing, rather than describing every candidate as validated or repeatedly rerunning all 100. Phase 1.7 is near completion but not fully approved.

**Review workflow change requested by student:** confirmed repository visibility is private. Added scripts/export_review_artifacts.py (commits 6d69ae537e846e0290db000a1bac1091a3fc3241 and f6eb771a510707e4e1c38e98f0094b7e0cd2f9af), README instructions (08dc08ffa4c6006baa43f04352f4e6745f486240), and three exporter regression tests (ebdef67b937d1a94315725f355ffb4e5e0a60091). Existing secret, source-corpus and private-output ignore rules remain unchanged. The exporter creates a separate tracked review/phase1.7 snapshot of selected generated artifacts, includes only exact-provenance cached successful completions of current invalid semantic responses (unless disabled), splits large files at UTF-8-safe boundaries up to 256 KiB and records ordered part and original SHA-256 hashes. Explicit --file selections support later phases. It checks configured endpoint/key values and sensitive fields; this is not a complete secret scanner. Local reproduction of the splitting algorithm on the current 807,223-byte candidate file and 1,268,057-byte results file recovered exact original bytes in four and five parts, respectively; the UTF-8 long-line case passed. The repository's new tests and end-to-end exporter have not been independently executed in the student's environment. The student must pull, run exporter, inspect content and push the snapshot; no local artifacts were copied to GitHub by the reviewer. Keep this repository private, including its history; use a separately sanitized submission ZIP/repository if public distribution is desired.


### Phase 1.7 — Final offline corrections reviewed through GitHub (2026-12-02)

Reviewed commit f0abf2e058c18d3dcae810a8e9b78a0b41563f08 via the new private review/phase1.7 snapshot, without manual file uploads. Reconstructed the complete candidate and result files and original Phase 1.6 candidate file from ordered manifest parts. Independently verified SHA-256 and byte counts of all 17 parts across six artifacts (current candidates, results, original candidates, numerical reviews, change ledger, validation config), including combined SHA-256. All matched. Original candidate file remains SHA-256 2fb062047c94fa312bfd479e385cf3639c05c04157cc07c1fc47d9bd28d2e5f7; current candidate file SHA-256 6b2e6f91811323230853ecb6e8478e0a84911d390170726ebaa9cc3b94ef29ae. The 32 before/after fingerprints match the change ledger. Exactly 32 modified/68 unchanged versus Phase 1.6, 100 unique IDs, 90 answerable/10 unanswerable, all type and difficulty quotas, 40 documents/28 categories retained. 270 essential claims. All ten unanswerability overlay records match the embedded evidence objects and report 180-document searches; 16 PDF-review records marked reviewed, all current candidate fingerprints match. Original rendered PDFs and full extracted corpus were not independently inspected. Structural passes 100/100 reported by offline summary; local test execution not independently reproduced.

**Current assessment verification:** independently selected latest applicable results using candidate SHA-256 and prompt/schema fingerprints. 93 complete, all 93 stored as validated; 258 supported essential claims, no partial/insufficient/contradicted verdicts among current complete records. Two current invalid_response records (Q-096, Q-100), five candidates with no current assessment (Q-011, Q-077, Q-090, Q-092, Q-097). Previous 92 passes preserved, Q-085 recovered by canonicalizing the misspelled relationship key. The 352 historical result rows (265 complete, 14 invalid, 14 diagnostics, nine unrecoverable replays, 50 failed) are not independent assessments. Seven remaining IDs exactly match the revalidation plan. The 10 investigation notices in the summary contain no recorded errors; they are not ten additional failed questions.

**Source review:** Q-011 now includes RedAgent page index 2 evidence on contextual response analysis, pattern identification and prompt-suffix critics. Q-077 uses Figure 2 evidence; reported sufficiency percentages are unchanged from 10k to 6k and decrease at 2k (FreshQA 77.4/77.4/63.7, HotpotQA 46.2/46.2/45.4, Musique 44.6/44.6/33.4). Q-090 links 90 articles, agreement and six dimensions to EVID-001, other counts to EVID-002. Q-092 now asks why the synthetic respondent failed most attention checks, without supplying the pass rate. Q-097 now requests a missing mean completion-time difference and p-value for ChoiceMates vs its commercial MultiAgent baseline; local source-review note states no such condition-specific result reported. Its ranked corpus matches are not themselves proof of absence. These changes are reasonable for fresh assessment; no scientific failures remain in applicable complete results.

**Cached responses:** Q-096 returns a non-reference 'premise' claim with verdict contradicted and MATCH evidence IDs, while its candidate intentionally has zero reference claims; question-quality and unanswerability criteria pass. Q-100 returns zero claims and passing statuses but empty explanations in several fields, including unanswerability fields. Strict parser rejects them correctly; substantive content is encouraging but do not label them as schema-valid assessments. Use a fresh retry identity for these current invalid records: the generated command lacking a retry identity would skip their exact historical invalid provenance. No need for a new prompt/schema fingerprint or another full run. Use explicit seven-ID selection with --retry-identity phase17-final-20261202, --resume, cumulative cap 240, concurrency 2. Do not use --retry-invalid alone, since five revised questions need first assessments and historical invalid filtering is not current-fingerprint aware.

**Request accounting:** journal independently parsed 232 starts, 224 finishes, 132 usage entries, 132 HTTP 200, 92 ConnectTimeout, eight starts without finishes, 60 automatic retries. Recorded 1,183,237 tokens unchanged. Eight attempts remain; seven targeted requests would bring cumulative starts to 239 without retries. Stop on connectivity failures. If the last bounded run leaves unresolved items, finalize using transparent eligibility decisions, retain exclusions and reasons or clearly separate source-reviewed items from independently validated ones, preserving useful question-type coverage; do not extend repeated repair cycles solely to attain 100/100. No target calls evidenced.

**Decision:** approve offline corrections and GitHub artifact review workflow; Phase 1.7 scientific acceptance remains pending only for seven current candidates. Proceed with one last bounded selective run, then Phase 1.8 finalization. No further framework changes requested. Full manifest verification was limited to the six core artifacts above; an attempt to retrieve all auxiliary parts in one call hit a tool-call limit. HTTP journal, unanswerability overlay, summary, plan, issues and invalid-response cache were read directly; their full manifest SHA-256 checks were not independently repeated in this review.


### Phase 1.7 — Final acceptance with documented parser exceptions (2026-12-02)

Reviewed commit 2455b981509000f2b5c3a2caf62df67b244fc7ca and its GitHub review snapshot. Compared manifests with the previous reviewed commit f0abf2e058c18d3dcae810a8e9b78a0b41563f08: all candidate parts and their declared fingerprints are unchanged (candidate-file SHA-256 6b2e6f91811323230853ecb6e8478e0a84911d390170726ebaa9cc3b94ef29ae); first five semantic-result parts unchanged by manifest; fetched the prior and current sixth result part and verified that the latter extends the former by exactly seven records. No candidate revisions occurred. Prior verified 93 completed results are preserved, five more complete/validated records were appended (Q-011, Q-077, Q-090, Q-097, Q-100); Q-092 and Q-096 remain invalid_response. Summary: 100 structural passes, 98 schema-valid semantic assessments, all 90 answerable questions and 270 essential claims supported, eight of ten unanswerable candidates schema-valid, no major revisions, two pending parser exceptions. All six question-type quotas, 30/40/30 difficulty distribution, 40-document and 28-category coverage retained. All 16 recorded PDF reviews remain applicable to unchanged candidates. The ten investigation notices carry no errors.

**Final two exceptions:** retrieved latest cached completions matching the final retry identity and candidate fingerprints (Q-092 7d9015f457bda85e08c08a79687f0a9173e8d1095c8a8e356b047f257ae887fa; Q-096 94f841428b8ad6a5b5d42aaf2b76e6afef05822053336bdaee4158b5ba4be842). Both finish_reason=stop, all seven question-quality and six unanswerability statuses pass. Both include an additional claim verdict on the false premise, although zero reference claims are expected for these unanswerable candidates; Q-092 uses C1 and Q-096 uses premise, with verdict contradicted. Failures on ordinary reference-answer criteria are inapplicable to null reference answers. Reviewed actual embedded source excerpts, not just model verdicts: Q-092 MATCH-002/003 from assigned paper, page indices 0/4, support 10 errors in 6,000 attention-check trials and reported 99.8% pass rate, contradicting majority-failure premise. Q-096 MATCH-003/004 from assigned paper, page indices 20/21, establish objective of separating weak and strong solvers and acceptance criteria requiring strong-solver average at least 60% and a gap of at least 20 percentage points in the quoted criteria. The specified both-fail-only policy is contradicted. Original PDFs were not independently inspected by this reviewer. Accept both as AI-assisted source-reviewed false-premise items with explicitly documented structured-output exceptions, not as schema-valid automated passes. Preserve raw cached responses, source evidence, original invalid statuses and distinction between 98 automated passes and two source-reviewed exceptions. This is dataset ground-truth quality review, not human evaluation of LiteratureExplorer outputs.

**Journal:** independently parsed 239 request starts, 231 finishes and 139 usage events. 139 HTTP 200 responses, 92 prior ConnectTimeout failures, eight starts without recorded completion. All seven final requests returned HTTP 200 and used retry_index=0. Total token counts independently summed: 1,029,857 prompt +203,817 completion =1,233,674. Last seven requests consumed 50,437 recorded tokens. Cumulative 60 retry-index-positive attempts remain attributable to the earlier VPN failure. One attempt remains under the self-imposed 240 cap; do not spend it. No LiteratureExplorer requests evidenced.

**Decision:** close Phase 1.7 with documented exceptions and approve progression to Phase 1.8. Retain all 100 candidates (90 answerable, ten unanswerable, including both false-premise cases); do not change raw semantic validation outcomes, relax parser rules, or repeat API requests merely to achieve a perfect pass count. Finalize with explicit separate acceptance labels for the 98 schema-valid and two source-reviewed exceptions, exact provenance and frozen fingerprints, and report abstention results with a sensitivity comparison excluding the two exceptions. No independently executed local tests in this review. Integrity verification relies on previous checksum verification of unchanged data, manifest comparisons and direct inspection of newly appended records; the complete latest snapshot was not independently rehashed.


### Phase 1.8 — Final dataset verified and approved (2026-12-02)

Reviewed source commit f46dabe0c8f8a92c93dd7aeb07a32d92b68a905f, finalization implementation, five new focused finalization tests, documentation and exported review/phase1.8 snapshot. Independently fetched all six exported artifacts, reconstructed the four-part final dataset, and recomputed UTF-8 byte lengths and SHA-256 for all nine parts and six whole files. All match the review manifest; all five finalization-manifest output hashes match; six input artifact hashes match the previously reviewed Phase 1.7 snapshot manifest. Approved final dataset: 911,600 bytes, SHA-256 af55cf52a887a9a8153a271dc6c47fa1a10de9f74ef6b6e1d4cb227ed2dc18d0. Approved request file: 26,520 bytes, SHA-256 9bc14b298d81db54711693c7e4b94000d00215874e3d58ffa8f78018dca2a060. Freeze these exact bytes before any target requests.

Independently parsed all 100 final records and compared against the 100 approved Phase 1.7 candidate records: zero differences across question text, type, subtype, difficulty, answerability, reference answer, reference claims, expected behavior, document IDs, categories, source evidence and answerability evidence. 100 distinct IDs and normalized question texts; 90 answerable and ten unanswerable (six no sufficient evidence, two contradicted premise, two out of scope); question types 20 conceptual/25 paper-specific/20 comparative/15 multi-hop/10 numerical-technical/10 unanswerable; 30 easy/40 medium/30 hard; 40 source documents, 28 categories; 270 supported claim verdicts; 16 numerical review records. All 100 request records contain exactly question_id and question, with identical IDs/texts and ordering. The future client must retain IDs locally and send only question text to the API.

Acceptance distinction preserved: 98 automated semantic passes and two source-reviewed structured-output exceptions Q-092 and Q-096, whose automated semantic_status=invalid_response, validation_status=pending_review, automated_pass=false remain intact. Separate exceptions artifact retains source excerpts and cached responses/provenance; primary abstention analysis uses ten items, sensitivity analysis excludes Q-092 and Q-096 (n=8). Reference-based context precision, context recall and factual correctness enabled for 90 answerable records and not applicable to ten unanswerable records. Faithfulness/relevancy conditional on required inputs and meaningful responses, with abstention results separate. Latency and request success applicable to all 100. If chat does not expose the exact generation context, label independently retrieved /v1/context results as retrieval proxies rather than assert causal faithfulness to hidden generator context.

Implementation is offline and does not instantiate API clients. It validates quotas, preserved content, provenance, applicable numerical review records, accepted result counts, and separate request records, writes deterministic outputs and records their hashes. Reviewed five test definitions but did not independently execute the local suite or reproduce the finalization command against private source files/caches; original rendered PDFs were not independently inspected. Current snapshot accepted as verified. Code allows rerunning finalization and overwriting final files, and selects decisive results by candidate fingerprint rather than independently checking current prompt/schema compatibility; this is not a blocker for the already-reviewed frozen snapshot. Do not rerun or regenerate dataset after target evaluation begins. Next-phase client must check both approved hashes and matching request IDs/texts before live calls and refuse any mismatch. No target calls evidenced; Phase 1.7 journal accounting remains 239 attempts. No additional Phase 1.8 API calls needed.

**Decision:** approve Phase 1.8 and close Step 1 (test dataset creation). Proceed to Step 2, collecting raw LiteratureExplorer generation and retrieval responses with bounded concurrency, request journaling, latency measurements, cached/resumable execution, separate retrieval provenance and no ground-truth leakage. Preserve the 100-item frozen dataset and documented exceptions; no further dataset design/validation cycles required.


### Phases 2.1–2.2 — LiteratureExplorer client and pilot review (2026-12-02)

Reviewed commit def4ad35e4fb2991216c223e639662fb7db99db9, RAG client, collection implementation, configuration, review exporter, test definitions and all seven pilot artifacts. The approved frozen dataset/request fingerprints are recorded correctly. Independently parsed 12 raw records, six normalized results and 24 HTTP events. All twelve payloads match the exact frozen question texts and authorized endpoint shapes, without question IDs, reference answers or evaluation metadata. All twelve attempts have matching finish events and raw-response references, HTTP 200, no retries, maximum observed outstanding starts minus finishes of two. No issues recorded. The selected questions are Q-001/021/046/066/081/091. Current normalized results were rebuilt from twelve cache hits, with zero additional attempts; their latency measurements remain those of the original HTTP calls. Cumulative LiteratureExplorer accounting is twelve (historical baseline zero reported), separate from Lehmus.

Both endpoint schemas were directly inspected. Generation returns choices, contexts, sources, usage, model, id, created, object; retrieval returns query and contexts. Each context list contains five ordered objects with text, score, source PDF filename and page. All six normalized answers and generation contexts match raw response content; independent retrieval text, order, source, score and page metadata are preserved. For all six paired requests the generation-associated and independent retrieval context arrays are identical, including metadata and ordering. The API exposes generation-associated contexts, enabling faithfulness evaluation against those returned contexts without substituting independent retrieval results. This is an observable response contract, not proof of hidden prompt contents. Preserve the two provenance labels. Generation reports model literatureexplorer. All six finish reasons are stop.

Pilot median generation latency 1.094611 s (min .715663, p95 2.390586, max 2.590968), retrieval median .342170 s (min .297653, p95 .402788, max .422325), n=6 each. Generation median approximately 3.2 times retrieval. These are preliminary measurements under the chosen two-request paired schedule, not service capacity conclusions. Q-091 response is "I don't know."; Q-081 reports the expected numerical values; Q-046 returns sources from both named papers; Q-066 warrants grounding checks. No quality metrics calculated or dataset alterations requested.

**Code review limitations:** Retry-After is capped by maximum retry delay, potentially retrying earlier than instructed; honor it or stop safely when too large. A targeted invocation writes only selected question results and may discard other normalized records; preserve global checkpoints while reporting selected scope explicitly. Fatal exit returns before refreshing summary/schema observations; finalize partial-run accounting and retain any completed counterpart response via cache/raw records. The CLI intentionally requires --pilot or --full-collection even for --dry-run. For full collection, extend the Phase 2.2 preset and sanitization to Phase 2.3/2.4; do not export raw base64 bodies without decoded-secret checking. Keep raw originals local and private sanitized review copies separately. Authentication and repeated transport failures stop at the current question pair. No independent local test execution or full manifest checksum recomputation in this review.

**Decision:** accept the pilot evidence and observed API response contract. Approve Phases 2.1 and 2.2 subject to the small reliability fixes before bulk collection. Retain all twelve successful cached responses; collect only the remaining 188 logical endpoint responses in Phase 2.3 by using --full-collection --resume, maximum cumulative Step 2 budget 240, maximum concurrency two. Expected total 200 HTTP attempts without retries; preserve forty-attempt reserve. Do not send new pilot requests or call Ragas yet. Use a no-network dry run after the fixes, then full collection. Keep dataset frozen.


### Phase 2.3 — Direct GitHub reliability corrections (2026-12-02)

The student reported exhausted Codex credits. Applied focused changes directly on phase2 rather than require another Codex task: 17a6a55c27a69e3910112bd71be26acfb9f02436 honors server Retry-After even when longer than local backoff cap; e1449503db2b7334ab2fbe2b434091af2eb66921 preserves existing normalized records during selective runs, records the current question pair before controlled fatal stop, refreshes partial summaries, labels full runs phase 2.3, adds latency quartiles/IQR and ordered normalized context-array comparison; 150d6cf21494d2b30fde8999f6d98a0e40509e3d enables Phase 2.3/2.4 presets with existing sanitized review export; 42ace0700a4fb8f4c1eb580cf77b2576a0e98ef5 adds a mocked Retry-After regression test. The pilot snapshot, approved dataset and existing local cache/journal are unchanged. No API requests performed by these changes. New tests were not independently executed; student should run local unittest and Ruff, then dry-run and resume full collection with cumulative cap 240 and concurrency two. If a long Retry-After delay is returned, the client honors it; student may interrupt and resume rather than retry early. Full collection results and finalization remain pending review. Phase 2.4 can be completed by reviewing the collected artifacts and recording final response fingerprints, without another Codex implementation cycle unless a substantive defect is found.


### Phases 2.3–2.4 — Full collection verified and responses frozen (2026-12-03)

Reviewed collection commit 6414ffc8790a1b2714c4df0b66b5eba805e67bca. Independently fetched all seven exported artifacts and all 28 file parts, recomputed SHA-256 and UTF-8 byte lengths; every part and reconstructed artifact matched the review manifest. Raw response file 3,940,440 bytes, SHA-256 fbf342ca377dec5a49ca334c6401ee92f7741104a2a069542d9b46e077680ea2; normalized results file 1,790,550 bytes, SHA-256 a05cf172c1267db19a7bf269a17ef61a8a5895c19b76d83f08227ace4eaaa724; HTTP journal SHA-256 a64699cebf7340c6c9bf09a68b5f5ee877b6ab7d112f0c48b50eedc1cbac27b2. The original 240,585-byte pilot raw artifact is preserved byte for byte as a prefix of the full raw file. These hashes describe sanitized private review exports; local original bytes were not independently inspected.

**Collection and data integrity:** independently parsed 100 unique normalized results, 200 unique raw response records and 400 HTTP events (200 starts and 200 matching finishes). Each question has exactly one generation and one retrieval response. All normalized IDs/texts match the previously frozen request dataset; all 200 actual recorded payloads match the authorized minimal request schemas and frozen question text. Directly compared every raw response against its normalized result, including text, generation answer/sources/usage, ordered context text/source/page/score, status, latency and record reference: zero mismatches. Base64 body bytes match UTF-8 body text in every exported raw record. All 200 HTTP statuses 200, no retries, maximum observed outstanding starts minus finishes two, final outstanding zero. All 100 generation answers nonempty, finish_reason stop; five generation-associated contexts and five independent retrieval contexts per question; all 200 parses reported successful, issues file empty. Twelve pilot cache hits preserved, 188 additional calls, 200 cumulative target attempts. No Lehmus or Ragas calls made by the review.

**Latency and context findings:** independently recalculated generation median 1.024691 s (min .489644, Q1 .781114, Q3 1.326826, IQR .545712, P95 2.141813, max 2.590968), retrieval median .334471 s (min .247157, Q1 .292709, Q3 .369573, IQR .076864, P95 .422495, max 1.978558), n=100 per endpoint. Two unusually slow retrievals Q-002 1.978558 s and Q-070 1.897080 s; investigate later without inferring a cause. All 100 paired context arrays have identical ordered text; 98 also have identical source metadata and scores. Q-015 varies ReAct duplicate filenames 017/037; Q-058 varies Agent Harness duplicate filenames 043/058, corresponding to exact duplicate contents previously identified in Phase 1.1. Four generation context lists have repeated exact text (Q-015 has three unique texts, Q-018/Q-054/Q-071 four each), five redundant slots among 500. Independent retrieval text lists are identical to the corresponding generation lists. Preserve raw duplicate occurrences in the primary evaluation; analyze redundancy/deduplicated sensitivity separately. Returned generation-associated contexts are observable API output, not proof of hidden prompt contents. Recorded generation token usage: 164,625 prompt + 14,205 completion = 178,830 total, as reported by API.

**Preliminary answer observations, not scored:** seven unanswerable answers are exactly "I don't know.", Q-097 reports absent comparison statistics, Q-092 and Q-096 challenge the false premise. Q-096 includes specific threshold numbers that require source-grounding review; no automatic correctness score assigned. In Step 3 assess abstention/correction and unsupported additions separately, primary n=10 with n=8 sensitivity excluding the two documented dataset exceptions.

**Decision:** approve Phases 2.3 and 2.4 and close Step 2. Added docs/rag-response-freeze.json (commit d3776b893895611205587e155144d95ee16edb18) recording exact verified artifact fingerprints, source commit, dataset linkage and verification counts. No further target calls needed for Step 3. Preserve existing snapshot and local originals; use frozen associated generation contexts for faithfulness and independent retrieval contexts for retrieval analysis. The self-imposed Step 2 maximum was 240; 200 actual cumulative target attempts, approximately 800 below the assignment's approximate 1000-request limit. Future Step 4 calls must share the same journal and remain bounded. No independent execution of local tests, live endpoint calls, or Ragas metrics in this review. Proceed to Step 3 with separate Lehmus judge accounting, cached/resumable evaluation and a small compatibility pilot; avoid re-running collection or modifying approved dataset/response bytes.


### Phase 3.1 — Ragas/Lehmus compatibility approved (2026-12-03)

The approved compatibility run passed all 6/6 checks for the selected Ragas 0.4.4 collection APIs,
structured judge output and modern embedding interface. It made 14 Lehmus LLM requests and two
Lehmus embedding requests; all 16 returned HTTP 200. These are Lehmus requests, remain separate
from the frozen LiteratureExplorer journal, and are not repeated by Phases 3.2–3.3 implementation.


### Phases 3.2–3.3 — Preparation and evaluation implementation (2026-12-03)

Implemented deterministic fail-closed preparation and the Ragas evaluation runner. Offline
preparation verified the approved dataset/request SHA-256 values, exact approved normalized/raw
response SHA-256 values, 100 unique normalized records, 200 unique raw records and all 200
raw-to-normalized correspondences. The prepared input contains 90 answerable and ten unanswerable
records, keeps independent retrieval and generation-associated contexts separate with order and
duplicates intact, preserves evidence and acceptance metadata, and leaves every unanswerable
reference null. Three unanswerable responses currently meet the deterministic substantive-response
gate for separately reported conditional faithfulness/relevancy. Q-092/Q-096 remain marked for the
n=8 sensitivity view.

The evaluation runner uses the five approved Ragas 0.4.4 collection metrics, async `ascore()` and
`MetricResult.value`; primary/secondary judge names are mapped directly to the Phase 3 environment
variables. It supports explicit preparation/pilot/full modes, dry-run, resume, targeted IDs,
transport-boundary concurrency and cumulative attempt caps, persistent successful HTTP caches,
per-metric checkpoints, safe retry/Retry-After behavior, route restrictions, and a non-truncating
512-token embedding guard. Missing, failed, undefined and not-applicable results stay distinct.
Added Phase 3.2/3.4 review-export presets and physical-LF JSONL regression coverage for the six
embedded U+2028 characters.

No live evaluation, calibration, pilot, full evaluation, LiteratureExplorer request, dependency
change or dataset regeneration was performed. The next action, only after explicit approval, is the
six-question primary-judge pilot with `--resume`; review its private outputs before any full run.


### Phase 3.3 — Targeted reliability corrections (2026-12-03)

Reviewed the committed implementation and all sixteen prepared-input snapshot parts. Observed 100
unique records, 90 non-null and ten null references, 500 independent retrieval chunks and 500
generation-associated chunks. Conditional unanswerable IDs are Q-092, Q-096 and Q-097. Phase 3.2
is approved. The student reported 143 passing offline tests before the corrective patch; the
reviewer did not independently rerun those tests or recompute every snapshot checksum.

Applied targeted corrections directly on phase3 without Codex: preserve HTTPX request extensions
and bound each metric/abstention execution; validate the full configured HTTPS origin and allowed
paths; rebuild decoded responses without stale compression and length headers; add explicit
--resume --refresh-failed recovery for failed/undefined checkpoints; stop new requests on HTTP
401/403, excessive Retry-After or budget exhaustion; record question/metric/judge provenance, UTC
timestamps, available token usage and cancellation events. Added seven offline regressions, made
the frozen-input integration test skip if private files are unavailable, and prevented extra
abstention judge fields from overwriting checkpoint metadata. Default concurrency is now two.
The dry-run no longer rewrites prepared files. No frozen dataset/response changes, dependency
changes, LiteratureExplorer requests, or Lehmus requests were made. Local lint/test execution and
review are required before approving Phase 3.3 and commencing calibration/pilot. The existing
compatibility run's 16 Lehmus requests are separate from runner-journal accounting.


### Phase 3.4.1.1 — Methodology correction implemented (2026-12-03)

Phase 3.3 subsequently passed all 150 offline tests. The completed Phase 3.4.1 calibration ran
16/16 tasks with 29 successful Lehmus HTTP requests. It found weak discrimination in the frozen
Ragas AnswerRelevancy metric: the correct workshop/Oulu response scored 0.886178 while an unrelated
response scored 0.834373. It also found that the original structured abstention judge could produce
contradictory `refusal_or_correction_appropriate` and `response_action` values even while correctly
classifying expected behavior and unsupported additions. These are calibration findings, not
held-out validation results, and do not authorize threshold tuning.

Implemented a focused version-2 abstention rubric. The judge now returns exactly action,
`expected_behavior_met`, unsupported factual additions, and explanation. Action definitions are
explicit. Python alone derives final `behavior_met` and the retained compatibility appropriateness
field, so unsupported additions always prevent success and a correct false-premise rejection can
pass without numbers unless frozen expected behavior requires them. The raw validated judgment is
stored separately. Verified frozen evidence and supplementary target-provided generation contexts
are distinguished, and lack of supplied support is not treated as proof of corpus-wide falsity.
The exact rubric fingerprint is included in configuration and cache/checkpoint identity. Frozen
questions and LiteratureExplorer responses are unchanged.

Kept all five Ragas metrics unchanged, including AnswerRelevancy strictness 3, and added an explicit
primary-only `--include-direct-relevancy` option. The supplementary reference-free judge uses only
question and response, validates an integer 0–4 rating and nonempty explanation, normalizes by four
without clamping, and records to `ragas_direct_relevancy_results.jsonl`. Its applicability matches
AnswerRelevancy (90 answerable plus three conditional unanswerable records), while counts,
configuration fingerprint and checkpoints remain separate from standard Ragas scores.

Added an offline-first fixed synthetic calibration script. Its default prints six relevancy and six
abstention cases and makes no environment, LiteratureExplorer, or Lehmus request. Only `--live`
enables the primary Lehmus judge. The live path is resumable, concurrency one, capped cumulatively at
80 by default, records per-case explanations/outcomes/model/rubric/request/token/cache accounting,
and uses version-2 cache, checkpoint and HTTP journal paths without replacing version-1 artifacts.
Reused examples are labeled calibration cases rather than held-out cases. Acceptance criteria are
fixed in code before observation. Review export support covers the supplementary checkpoint and
new calibration artifacts when present.

No live calibration, pilot, full evaluation, LiteratureExplorer request, dependency change, data
regeneration, commit, or push was performed for this correction. Offline verification results for
the new implementation are recorded at handoff rather than predeclared here.


### Phase 3.4.4 — Pilot reliability correction (2026-12-03)

The six-question primary-judge pilot recorded 17 successful standard Ragas scores out of 25
applicable scores, eight `IncompleteOutputException` failures, and five not-applicable scores. It
also completed five custom direct-response-relevancy assessments and one structured abstention
assessment. The HTTP journal contains 73 actual Lehmus requests, all HTTP 200; HTTP success did not
guarantee that Instructor could parse a complete structured metric response.

Metadata-only inspection of the eight corresponding local cache entries confirmed truncation. Each
reported exactly 1024 completion tokens and `finish_reason=length`: Q-001 factual correctness and
faithfulness; Q-021 faithfulness; Q-046 factual correctness and faithfulness; and Q-066 context
recall, factual correctness, and faithfulness. No prompt or response content was needed for this
diagnosis. Offline inspection of installed Ragas 0.4.4 confirmed that `InstructorModelArgs` defaults
`max_tokens` to 1024 and that `llm_factory` forwards keyword model arguments to `InstructorLLM`.

The evaluator now passes an explicit configurable `max_tokens` through `llm_factory`.
`--judge-max-tokens` defaults to 4096 and is included in semantic configuration, fingerprints,
cache provenance, checkpoints, summaries, and exportable invocation configuration. Safe HTTP
diagnostics now include the requested limit, finish reason, completion tokens, question ID, metric,
and judge role. Token-limit/incomplete responses are not reusable successful cache entries. If a
4096-token call still truncates, its metric remains a null-score failure with explicit diagnostics;
there is no automatic unlimited retry.

`--resume --adopt-legacy-successes` preserves the original 1024-token successes only after exact
input, judge, Ragas-version, metric, and rubric compatibility checks establish that the output
limit is the sole relevant difference. Original success and failure rows remain; adopted active
rows retain their original execution fingerprint and 1024-token budget and are distinguished from
new execution. Active-configuration summary filtering prevents double counting. The five successful
supplementary relevancy rows reuse their unchanged separate configuration, and the successful
800-token abstention row is adopted because its rubric and request configuration did not change.
Only failed or missing work is eligible for new requests.

The Phase 3.4 export preset now includes `ragas_direct_relevancy_results.jsonl`; a Phase 3.4.4
preset includes inputs, current score/configuration/summary/issues, abstention and supplementary
relevancy results, and the safe HTTP journal. `review/phase3.4` is not regenerated and remains the
original failed-pilot snapshot. Raw judge-cache directories, `.env`, credentials, and endpoint URLs
are excluded. Ragas AnswerRelevancy cache reuse can reduce effective sampling diversity. The custom
direct-response-relevancy result remains supplementary and separately reported, not a replacement
for standard Ragas. This correction performs no live calibration, pilot, full evaluation, or
LiteratureExplorer request and changes no frozen data or dependencies.


### Phase 3.5.1 — Full primary review and targeted embedding recovery (2026-12-03)

The committed Phase 3.5 snapshot has 500 unique active standard rows (455 successful, one failed,
44 N/A), 93 successful direct-relevancy rows and ten completed abstention assessments. The input
fingerprint is unchanged. The 1,433 started runner requests include four unfinished Q-063 attempts
(1004, 1010, 1011, 1012), all matched by later successful exact-cache-key requests (1014, 1016,
1013, 1015 respectively); their original outcomes remain unknown. The primary abstention judge
passed 8/10 (6/8 excluding Q-092 and Q-096). Q-096's numerical thresholds are supported by a
retrieved main-text passage; appendix criteria differ, so preserve the pass and discuss source
qualification rather than asserting hallucination. Q-093 and Q-098 are safe but terse abstentions
that the judge marked as not meeting the expected strategy; compare secondary verdicts.

Q-020's sole missing metric was blocked by the conservative UTF-8 byte guard, not a provider
rejection. The user measured 547 bytes, 91 cl100k_base and 92 o200k_base estimated tokens.
Portal access is unavailable, so the exact tokenizer is unknown. A narrowly scoped opt-in
recovery path permits only the unchanged Q-020 singleton question on a targeted primary resume,
with two estimates <=128, <=600 bytes and mandatory positive provider-reported input usage <=512.
Provider token usage does not prove absence of undocumented truncation. All other requests keep
the original guard. Record recovery provenance in the score and journal, fail closed on missing
or excessive usage, and preserve the original failed review snapshot. Three offline regression
tests cover scoped recovery, usage validation, and rejection of other inputs. No live requests,
frozen data or dependency changes were made by the patch. Local tests and a single controlled
recovery attempt remain required.


### Phase 3.6.1 — Secondary embedding recovery (2026-12-03)

The full primary evaluation recovered Q-020 Answer Relevancy (0.9187260517026893) with 123
provider-reported question tokens; both new embedding requests returned HTTP 200. No new LLM
request was needed. Comparing the 530 score rows before and after recovery found only Q-020
changed. All 559 applicable primary assessments are successful. The secondary evaluation of all
100 questions used 1,335 additional attempts, completed 455/456 applicable Ragas scores and ten
abstention assessments, and had only the expected Q-020 embedding guard failure. Both judges
use the same embedding model. This patch extends the existing narrowly scoped recovery option
to the secondary judge; all original input, token, provider validation, caching and resume
restrictions remain. The regression test now checks that secondary recovery is allowed and an
unknown judge role is rejected. No live requests or frozen data/dependency changes are made by
this patch. Execute local offline checks before attempting recovery.


### Phase 3.7 — Corrective audit before final freeze (2026-12-03)

The user's offline integrity analysis was exported at review/phase3.7 (commit b7d1c7f),
confirming 10 snapshots, 62 artifacts and 181 parts verified, 1,025/1,025 applicable assessments
complete, original frozen hashes preserved, and all prior primary rows unchanged. The final
review identified the reverse-question cache collapse as an implementation issue rather than
only an inherent metric limitation. Add separate resumable occurrence-keyed reverse-generation
sensitivity for all 93 applicable items per judge. Keep original configurations and score
snapshots intact. Also add offline numerical field diagnostics, response-group faithfulness,
literal abstention action reporting, range checks, a role-neutral future abstention summary label,
and updated status documentation. The known source ambiguity and judge disagreement are not
silently removed. Local regression checks and the sensitivity run are pending; no live requests
or frozen dataset/response changes were made by the patch.


### Phase 3.7.3 — Corrected sampling completed; complementary calibration prepared

The corrected pilot and full sensitivity results were committed at 700a920 and b6e0b4d.
Review verified 186/186 successful assessments, exactly three separate successful reverse
requests per assessment, 925 additional HTTP 200 attempts (558 LLM, 367 embedding), no new
unfinished or truncated responses, unchanged input fingerprint and preserved pilot rows.
Runner total 3,697, Phase 3 Lehmus total before complementary calibration 3,765; target 200.
Use corrected Answer Relevancy in main analysis while preserving baseline sensitivity results.
Added a fixed secondary calibration plan of 22 synthetic assessments and regression tests;
expectations are predeclared and discrepancies will be reported, not tuned away. Separate
calibration cap 120, no target calls. Offline analyzer verifies calibration coverage, recorded
expectations, journal and reverse-generation keys, and computes corrected cross-judge statistics.
No live requests, frozen artifacts or dependencies changed by this patch. Local tests and
calibration execution are required before final freeze.


### Phase 3.7.5 — Final approval and freeze (2026-12-03)

Reviewed commit b8283a9: 22/22 complementary secondary calibration executions, 15/16 fixed
expectations, six observational relevancy cases, 44 HTTP 200 attempts (38 LLM, six embedding),
12 cache hits. The negative factual correctness case scored .50 instead of 0–.01; retained as
an observed judge limitation. Latest code changes were formatting only. V4 local analysis passed
15 snapshots/78 artifacts/230 parts and corrected cross-judge statistics. All 1,025 baseline
and 186 corrected applicable assessments are complete. Phase 3 Lehmus total 3,809 attempts;
LiteratureExplorer total 200. Freeze manifest pins 16 snapshots/79 artifacts including exported
v4 analysis. Approved Phase 3; run final offline pinned-hash verification before merging.
No new live calls or frozen artifact edits. Phase 4 and Phase 5 work remains in scope as planned.

### Pre-Phase-4 audit and hardening (2026-12-03)

Starting from approved commit `17ce68a`, the clean baseline passed 177 offline tests, Ruff lint and
format checks, and the 16-snapshot/79-artifact Phase 3 freeze verification. The independent audit
confirmed the frozen dataset, request, normalized response, prepared-input and score provenance.
Hardening added the persistent 900-attempt target ledger initialized at 200, trial-specific caches,
application-level response validation, separated timing, safe snapshot restoration, deterministic
canonical results, supplementary Phase 1.7/2.2 provenance, immutable review identities, recursive
secret screening, and offline CI. Frozen questions, references, responses, scores, historical
failures, calibration mismatch and approved freeze manifest were not modified. Phase 4 remains
unimplemented and unexecuted.

### Pre-Phase-4 hardening — final local verification and approval (2026-12-03)

The initial hardening audit at `afc51f9` reported 195 tests. The targeted follow-up fixed
H1 (cancellation accounting), H2 (experiment isolation), H3 (ledger validation),
H5 (accounting labels), and H6 (application response validation). H4 (artifact trust boundary)
and H7 (verification reporting) remain intentionally deferred. The follow-up added ten
regression tests. Formatting was committed at `f9bf024`; the final B023 loop-variable bindings
in regression tests were corrected at `ad92b09840f1d57403def3fc4e6c6f4022372b82`.
The main, pre-phase4-hardening and phase4 branches were synchronized to that implementation
commit without force pushes.

The user supplied final local terminal output on the phase4 branch: `uv run --locked ruff check .`
passed, `uv run --locked ruff format --check .` reported 73 files already formatted, and
`uv run --locked python scripts/run_offline_tests.py -q` passed all 205 tests (2.104 s).
Earlier follow-up verification confirmed the pinned 16 snapshots/79 artifacts, 38 restorable
artifacts, supplementary historical provenance, dataset and response fingerprints, and
1,113 canonical rows (88 explicit N/A). The final lint-only commit modified just three lines
in tests; it did not change production code, approved manifests, review artifacts, or dependencies.
The five answerable metric means for each judge remain unchanged. The local ledger inspection
reported 200 cumulative target attempts out of 900, leaving 700; the 202 shown by the mocked
regression test is not a live reservation. No live LiteratureExplorer or Lehmus requests were
made during these corrections.

Approval relies on user-reported local execution and independent inspection of the GitHub
diffs, not an independently executed test suite. GitHub Actions still reported failed workflows
and returned no job details, so CI is unresolved. The separate pinned freeze verifier remains
required before canonical loading/restoration when verifying the baseline (H4); use actual
command results rather than the historical summary builder (H7). See the final verification
addendum in [pre-phase4-audit.md](pre-phase4-audit.md).

Phase 4 is approved for development, not executed. The next step is to define and approve
its specific cases, expected behavior, trial identities, request allocations and stopping
rules before making any live requests. The provisional original budget is historical;
700 target attempts remain available as of the last verified ledger, not a mandate to spend them.
Phase 5 and Phase 6 remain planned. Preserve all frozen artifacts and historical findings.

### Phase 4.1 — Offline system analysis implementation (2026-12-03)

On the phase4 branch, added [phase4-plan.md](phase4-plan.md), the deterministic
`literature_eval.system_analysis` module, and regression tests at implementation commit
`e99465e`. The proposed 158 target attempts plus 42 retry allowances are a planning ceiling
of 200 additional attempts, subject to approval of exact cases and cumulative stops.
No live Phase 4 testing is authorized by the plan alone.

The offline analysis reads pinned Phase 1.8/2.3 review artifacts, joins the normalized and
sanitized raw responses to original event IDs, and measures historical endpoint timing,
HTTP/JSON/parse outcomes, context counts/duplication, exact source coverage and expected
source hits, answer lengths, citation/source exposure, and context agreement. Repository
inspection confirmed 100 normalized records, 200 original start/finish pairs, 12 cached
normalized records and 200 unique raw response records with matching journal identity,
status and timing. These are inspection findings, not proof that the new Python test suite
or full analyzer has run. Local lint, formatting, network-blocked tests, full freeze
verification, report generation and review remain required. No credentials were accessed
and no new LiteratureExplorer or Lehmus requests were made. Preserve the frozen baseline.

### Phase 4.1 — Local execution and aggregate review (2026-12-03)

User-reported local execution passed Ruff lint, formatting (76 files reported) and all
213 network-blocked tests in 2.200 s. The separate pinned freeze verifier confirmed
79 artifacts across 16 snapshots. The local analyzer produced
`results/private/phase4/4.1/baseline_system_analysis.json` with status
`computed_offline`. Reviewed GitHub commit `292c071` against `af3b7dd`:
only formatting changes to the new analyzer and its tests. The aggregate output
satisfies the planned Phase 4.1 checks. No target or judge requests were made;
the user inspected the ledger and reported 200 used, 700 remaining.

| Measurement | Generation | Retrieval |
| --- | ---: | ---: |
| HTTP 200 / JSON / parse successes | 100/100 each | 100/100 each |
| Mean historical latency, s | 1.128929 | 0.366477 |
| Median historical latency, s | 1.024691 | 0.334471 |
| P95 historical latency, s | 2.141813 | 0.422495 |
| Maximum historical latency, s | 2.590968 | 1.978558 |
| Selected documents observed | 37/40 | 37/40 |
| At least one expected source | 83/90 | 83/90 |
| All expected sources | 71/90 | 71/90 |
| Excess duplicate text chunks | 5/500 | 5/500 |
| Responses with duplicates | 4/100 | 4/100 |
| Unmatched source chunks | 85/500 | 86/500 |

All responses exposed five contexts; no missing or ambiguous source identifiers were
reported. The first matching expected source had median rank 1 and p95 rank 2 among
83 hits on each route. Ordered normalized contexts were identical in 98/100 pairs.
Generation answers averaged 106.39 whitespace-delimited words, median 84, range 3–328.
Source fields were exposed in 100/100 generation responses; citation fields in 0/100.
This does not establish absence of in-text citations or correctness of attribution.

Seven answerable questions had no expected source match; twelve had some but not all.
Three selected documents were not observed on each route. These are filename/ID
matching diagnostics, not semantic recall, proof of missing index entries, or
evidence of specific internal failure mechanisms. Historical latency may include
queue wait. Exact-text duplication excludes semantic near-duplicates. The normalized
generation and retrieval context comparison does not expose the hidden prompt.

Phase 4.1 approved on locally reported outputs and independent GitHub diff inspection;
the full generated private report has not yet been received or independently rerun.
Archive it under a new private review identity after inspecting its contents, without
changing any frozen Phase 1–3 snapshot. No live Phase 4 tests are approved yet.
Phase 4.2 requires exact literal inputs, per-route expectations, and a bounded
execution protocol before dispatch.

### Phase 4.1 — Independent snapshot verification (2026-12-03)

At commit `f160229`, review/phase4.1 contains the manifest and two UTF-8 parts.
Independently reconstructed all 264,077 bytes and verified both part hashes and the
artifact SHA-256 `579ecf610a43c65773f8d210dd4bc92fb66d99188ff2f752f3dae9bff240022a`.
The four input hashes match the approved baseline; 200 endpoint observations and
12 cached normalized results are retained. Independently recomputed source coverage,
any/all expected source hits and duplicate excess from the per-case observations;
all agree with the reported summary. Q-015 and Q-058 are the two unequal normalized
context pairs. No independent rerun of the Python suite was performed. Phase 4.1
archival is complete.

### Phase 4.2 — Fixed functionality protocol implementation (2026-12-03)

At the user's request to implement the next subphase, prepared the
[fixed protocol](phase4-functionality.md), runner and offline tests. The eight
literal cases are empty, three spaces, punctuation-only `?!?`, and a deliberately
out-of-domain capital-city question, each sent to both authorized routes.
One fresh sequential trial, starting ledger 200, cumulative stop 212, at most
one bounded retry per case and no cache reads or automatic resume. Existing output
or a changed ledger requires reconciliation, not repetition. Separate transport,
schema and manual semantic findings. The code uses the existing persistent ledger,
client, raw journal, and experiment lock. Local tests, pinned freeze verification,
dry-run and explicit live execution are required; no new API calls made during
implementation. The exact protocol and expected behavior are recorded before dispatch.

### Phase 4.2.1 — Partial live execution and independent review

Local user output: 222/222 offline tests passed; 79 Python files formatted; one
Ruff import-order finding remained. Full freeze verification confirmed 79 artifacts
across 16 snapshots. The local ledger advanced from 200 to 204 during the initial
functionality experiment, not during the mocked tests. The four reservation IDs
match the archived HTTP journal exactly. At commit `409bae4` the five artifacts
in review/phase4.2.1 were independently SHA-256 verified; the original protocol
fingerprint, exact payloads, and four start/finish/raw-record pairs were reconciled.
The eight planned endpoint cases yielded three normalized results and five untested
cases. No judge requests. Ledger 204/900; remaining 696.

Both empty-input cases returned HTTP 400 with intelligible missing-message/query
errors (expectation met). The whitespace-generation case returned HTTP 502
on both attempts with the same explicit upstream blank-query ValidationException
(expectation not met). The original stopping policy correctly stopped the run.
The error supports an input-validation/error-mapping concern, but does not
establish internal architecture. Preserve all original responses and failures.

### Phase 4.2.2 — Bounded continuation implementation

The user approved implementation of the five remaining endpoint cases. Added
[the continuation protocol](phase4-functionality-continuation.md), separate runner
and ten offline tests. The user's concurrent formatting/import-order commit
`e782a48` is preserved without modification.
The runner independently pins the five Phase 4.2.1 artifacts, checks all four
prior reservation IDs, requires starting ledger 204 and the same target identity,
and refuses existing continuation outputs. No cache reads or automatic resume.
The original cumulative stop remains 212. The whitespace retrieval probe uses
zero retries; only the exact archived structured blank-query HTTP 502 for this
case permits continuing, recorded as a validation failure. All other unresolved
transient failures retain the original stopping policy and bounded retries.
This prospective amendment does not alter the original experiment. No new live
requests or local test execution during implementation; local verification and
explicit execution remain pending.

### Phase 4.2.2–4.2.3 — Execution, archival and combined review

Local outputs: 232/232 offline tests passed; the full freeze verified 79 artifacts
across 16 snapshots. Final Ruff output was not supplied; remote CI remains
unresolved. The continuation ran the five remaining cases once each, including
the exact blank-query HTTP 502 on retrieval. The amended stopping policy operated
as planned. All eight endpoint cases have now been recorded, nine total reservations
including the original retry. No Lehmus requests. Local accounting 209/900, 691
remaining. The archived continuation at `2d94f8c` was independently inspected:
five fingerprints, both stages' protocol hashes, nine start/finish and raw
response identities, exact payloads, unique case coverage and sequence 201–209
all matched. The first four ledger IDs were directly compared with user-provided
ledger rows; the continuation ledger reconciliation is locally reported and will
be checked directly again by the Phase 4.3 runner. No independent Python test rerun.

[Combined functionality review](phase4-functionality-review.md) records the eight
evidence-based verdicts and artifact pins. Both empty-input cases met expectations;
both whitespace cases did not. Generation appropriately abstained on punctuation
and out-of-domain input, whereas retrieval returned meaningless or irrelevant
contexts. Retrieval semantic verdicts are not response-schema failures or proof
of violating a documented nearest-neighbor contract. Four of eight expectations
met (3/4 generation, 1/4 retrieval), descriptive only. No target repair or repeated
request is warranted. Phase 4.2 closed for agreed scope.

### Phase 4.3 — Fixed retrievability implementation

Prepared the [retrievability protocol](phase4-retrievability.md), 40 fixed literal
queries in phase4-retrievability-cases.json, a runner and eight offline tests.
All selected documents are included once, ordered by canonical filename. Query
labels derive from filenames, not independently verified bibliographic titles.
Only independent retrieval; no reference answers, generation calls or new judges.
Starting ledger 209; 40 planned calls and up to ten additional attempts, cumulative
stop 259; no cache reads or automatic resume. Verify prior pinned archives and
all nine ledger IDs. Exact document-source match/rank diagnostics compare the
previous 37/40 baseline coverage with title-assisted observations without
inferring index membership or claim relevance. Implementation and documentation
only; no new API requests or independent local Python execution. Local checks and
explicit execution remain pending.

### Phase 4.3 — Execution and independent archive review

Local Ruff lint and formatting passed (86 files), 240/240 offline tests passed,
79 frozen artifacts across 16 snapshots verified. All 40 planned retrieval probes
completed with HTTP 200, no retries, 40 start/finish pairs, 40 raw and normalized
records, cumulative 249/900 and 651 remaining. At commit `1d2781f`, the five
archived artifacts in eight parts were independently hash-verified and every
request's identity, exact payload, protocol fingerprint, raw reference and
diagnostic recomputed from normalized results. No discrepancy. The verified hit
rate is 37/40 (92.5%), all at rank one; MRR 0.925, 200 chunks, 2 duplicate excess,
29 unmatched selected-document labels, zero missing/ambiguous labels. Median
observed latency 0.350542 s, p95 0.464104 s. The same three selected documents
remained unobserved: AgentSociety 2 (R-012), The Anatomy of a Personal Health
Agent (R-014), EduAgentQG (R-018). See [review](phase4-retrievability-review.md)
for alternative returned sources, pins and limitations. No proof of index
absence. Phase 4.3 complete; no repeated live requests required.

### Phase 4.4 — Fixed consistency implementation

Prepared [protocol](phase4-consistency.md), exact ten-question case file,
runner and nine mock-only tests. Selected lower median question ID in each
of ten predefined type/difficulty strata (all six question types, 3 easy,
4 medium, 3 hard); selection independent of baseline scores/outcomes. Two fresh
trials with distinct cache/request identity, exact original wording and both
routes, sequential; 40 planned calls, 10 retry allowance, ledger start 249,
cumulative stop 299. Pin the retrievability archive and verify all 49
post-baseline reservation IDs. Compare original and fresh trials, preserving
explicit pair denominators, missing vs empty contexts, exact normalized answer
and ordered context agreement, token/context/source overlap, source diagnostics
and observed latency. Lexical consistency is not factual equivalence; examine
changed claims and abstention offline after execution. No new target/judge calls
or independent Python test execution during implementation. Local checks and
explicit execution remain pending.

### Phase 4.4 — Live execution and offline analyzer correction

Locally reported 249/249 offline tests passed and 79 artifacts/16 snapshots
verified; Ruff flagged unused Any and ambiguous l. The 40 live calls completed
with HTTP 200, no retries, reconciled ledger 289/900, no judge calls. Fresh trials
showed 7/10 exact normalized answers, mean answer token Jaccard 0.906654 and
10/10 ordered context agreement per route. All baseline comparison denominators
were zero because the historical normalized schema lacks application_success.
This is an analyzer defect, not target behavior. Fixed lint and historical
validation in code, added two tests and an offline reanalysis runner that verifies
original evidence and produces separate corrected artifacts; no new API calls.
See [correction procedure](phase4-consistency-correction.md). Local correction
and independent review still pending. No rerun of the initial live experiment.
The 400 cumulative ceiling is a project planning allocation, not an assignment
quota. Further consistency sampling may be a separately documented expansion
after the corrected evidence is verified.

### Phase 4.4 — Corrected initial results and supplementary implementation

User reported all Ruff checks passed, 92 files formatted, 251/251 tests passed.
Both original and corrected snapshots archived at cd39276. Independent review:
eight complete artifacts, twelve parts, protocol, 40 unique endpoint/trial
identities, exact payloads, starts/finishes, raw references and corrected archive
links verified. Corrected baseline denominators ten per metric, fresh
observations unchanged. All three pairwise exact answer agreements 7/10, token
Jaccard 0.949916 / 0.906026 / 0.906654; all ordered context agreements 10/10 per
pair per route. Q-025 varied abstention wording; Q-050 and Q-069 varied detail
and emphasis, with added methodological claims or proposed analogies. Factual
correctness is a separate assessment. No new requests; ledger 289/900, 611
remaining. Local raw reparsing and ledger check reported successful; no
independent Python execution. Remote CI unresolved.

Prepared a supplementary 20-question run to bring consistency coverage to 30,
with explicit post-initial-result design. All 16 nonempty type/difficulty
strata covered; 9 easy, 12 medium, 9 hard. Fixed quotas and evenly spaced IDs
selected without baseline quality outcomes. Five mock-only tests added.
The shared runner retains original protocol and guards, derives subphase
accounting from the fixed spec, and uses the corrected frozen baseline adapter.
The supplementary module pins both initial snapshots, recomputes corrected
observations, checks all 89 post-baseline reservation IDs, and produces
separate and combined metrics. 80 new planned calls, 100 maximum including
retries, cumulative stop 389; revised overall Phase 4 planning allocation
500 cumulative, project hard cap 900 unchanged. No live dispatch or independent
Python execution during implementation. See [supplementary protocol](phase4-consistency-expansion.md).

### Phase 4.4.4–4.4.5 — Supplementary execution and combined consistency review

Local Ruff checks passed, 95 formatted files, 256/256 tests. All 80 supplementary
requests completed successfully without retries; cumulative ledger 369/900,
531 remaining. Archived at 9b048f2; independent verification of eight artifacts,
16 parts, protocol, 80 unique trial/endpoint identities, raw references and exact
payloads, request sequence 290–369. Combined observations equal union of initial
corrected and supplementary observations; independent aggregate recalculation
matched. All three pair comparisons use 30 questions. 44/90 exact answer matches
(48.89%), 13/30 identical across all three versions; 176/180 ordered text/source
matches, all text-set Jaccard 1.0. All four source mismatches concern Q-058, whose
expected source hit and first rank are stable. The answer sample reveals stable
errors (Q-058 AGENTS.md length 287 vs reference 142), stable abstention (Q-025,
Q-070), and variation in detail and omissions. See [combined review](phase4-consistency-review.md).
Targeted AI-assisted case inspection, not exhaustive scoring of all 90 answers.
Phase 4.4 closed for descriptive scope. No independent Python execution; remote
CI unresolved.

### Phase 4.2.4 — Supplementary functionality implementation

User approved expanding the earlier functionality and retrievability experiments.
Eight new benign inputs F-005–012, both routes, 16 new endpoint cases, 24 combined.
Tab and newline probes do not retry; only the exact known blank-query 502 can
continue, recorded as misclassified validation failure. Other errors retain stop
policy. Pin all eight supplementary consistency artifacts, recheck request
provenance and recompute combined metrics; reconcile all 169 post-baseline
reservations. Seven mock-only tests. Start 369, 16 planned calls, 24 maximum
(cumulative stop 393). Separate outputs and semantic expectations. No live
dispatch yet. See [protocol](phase4-functionality-expansion.md).
Supplementary retrievability planned: 40 metadata/title and 40 topic probes
with exact evidence-supported query wording to be reviewed before dispatch.

### Phase 4.2.4 — Supplementary execution and semantic review

Locally reported 263/263 tests, 99 formatted files; unused import initially
flagged, removed in archive commit ef3ee64 (final local lint output not supplied).
Five artifacts and five parts independently SHA-256 verified. Exact protocol,
16 request/response identities and payloads, starts/finishes and sequence 370–385
verified. Four HTTP 502 blank-only cases returned the exact known upstream error;
12 HTTP 200 cases parsed. No retries, cumulative 385/900, no judge calls. Combined
24 endpoint cases and 25 attempts. All six nonempty whitespace cases returned
502; both empty strings returned 400. AI-assisted response inspection found
appropriate abstentions, relevant agent overview, greeting response and an
ambiguous-query response assuming a Sony headphone referent visible in context
but not requested. Retrieved chunks often had no clear useful grounding for
underspecified queries. See [review](phase4-functionality-expansion-review.md).
Do not conflate nearest-neighbor return behavior with schema failure. Phase 4.2
closed for expanded scope. No independent local test execution, remote CI unresolved.

### Phase 4.3.2 — Supplementary retrievability implementation

Prepared 80 new retrieval-only probes across all 40 papers. Metadata/title
queries use the full title field in frozen supporting evidence and catalog
categories (not verified author/year). Topic phrases authored from answerable
single-source questions and reference answers, no full reference answer or
evidence passage dispatched. Exact evidence mapping and literal queries
committed; title/category/source identities checked at runtime. Shared original
runner parameterized without changing its original protocol. Six mock-only
tests. Separate combined per-strategy and per-document report, preserve initial
40 probes and all baseline artifacts. Verify previous five functionality pins
and all 185 post-baseline ledger IDs. Start 385, 80 nominal calls, 100 maximum,
stop 485. No new target/judge calls; local tests and explicit execution pending.
See [protocol](phase4-retrievability-expansion.md). Upcoming sample sizes approved
in principle: 30 paraphrases, 20 questions in each of Finnish/Persian, 20
source-explicit probes. Exact variants and per-phase execution still require
review. Expected nominal final cumulative 645; future maxima 715.

### Phase 4.3.2–4.3.3 — Execution and independent archive review

Local checks reported 269 passing tests, 103 formatted files and completed
80 new retrieval-only probes. Archive at cbf7084: six reconstructed artifacts,
13 parts and byte counts independently verified; protocol hash and case file
matched. 80 starts/finishes, raw records and normalized records; sequence
386–465, no retries. Raw response context texts and source identifiers agree
with normalized records. Recomputed target hits/ranks: original 37/40 (MRR .925),
metadata 36/40 (.875), topic 34/40 (.795833); combined 107/120 (.865278).
Coverage 37/40, no recovery of papers 072, 082, 114. Ten supplementary misses
reviewed; broad topic wording and competing relevant documents limit causal
interpretation. See [review](phase4-retrievability-expansion-review.md) for all
six pins. Phase 4.3 closed. Cumulative 465/900, 435 remaining. No new requests
in review, no independent Python suite or authoritative local ledger execution;
remote CI unresolved.

### Phase 4.5 — Paraphrase robustness implementation

Reuse the 30-question Phase 4.4 cohort (six types, all 16 strata, 9/12/9
difficulty, 27 answerable and three unanswerable). Selection not based on
quality outcomes; same-cohort ordinary variation available for comparison.
AI-authored paraphrases preserve originals; four drafts tightened before
live execution. Pin final case file c62b505... and all six Phase 4.3.2
artifacts. Independent connector review also recomputed all 80 payload and
cache identities with zero mismatches. Reuse shared sequential trial runner
with optional trial IDs, query field and output prefix; original defaults
preserved. New runner verifies previous archives, raw reparsing, combined
retrievability recalculation, 265 post-baseline reservations and authoritative
ledger. Seven mock-only tests added. 60 nominal requests, at most 80, start
465, expected 525, stop 545; no cache reads, no automatic resume, no judges.
Paired lexical/context/expected-source/latency metrics, ordinary-repeat
comparison, reference review pending. See [protocol](phase4-paraphrase.md).
No independent Python/Ruff execution or target calls; local gates and wording
review remain pending; remote CI unresolved.

### Phase 4.5 — Execution, verification and closure

Local execution completed all 60 planned requests with HTTP 200, no retries and reconciled
cumulative accounting of 525. Commit `205b1fe` archives seven artifacts in 13 parts. Independent
review verified the manifest, protocol, payloads, cache identities, raw/result references and
request accounting. Paired source any-hit status was unchanged for all 27 answerable questions;
lexical and ordered-context agreement was lower than ordinary same-wording repeats. A concise
frozen-reference review recorded mixed changes, including improvements for Q-058/Q-084 and
omissions or errors for Q-087/Q-090, without creating factuality scores. See
[the closure review](phase4-paraphrase-review.md). Do not repeat the experiment.

### Phases 4.6–4.8 — Remaining Phase 4 implementation

Prepared a deterministic outcome-independent 20-question multilingual cohort by reusing the
supplementary consistency selection (all six types and all three difficulties). Added reviewed
Finnish and Persian variants, 80 planned calls across both endpoints, start 525 and stop 625.
Response language is evaluated separately with a conservative offline diagnostic; cross-language
answer lexical similarity is explicitly non-semantic. Added 20 source-explicit variants, including
Q-053, Q-060, Q-063, Q-082, Q-083, Q-089 and Q-090; expected paper titles are named without
answer content. Its start is derived from the approved Phase 4.6 archive, with 40 planned calls and
a start+50 bound. Both retain sequential dispatch, distinct identities, one retry, no cache reads,
no resume and no judge/embedding calls.

Implemented fail-closed sequential archive verification and a two-step local inspect/approval pin
procedure so future hashes are never invented. Implemented Phase 4.8 offline JSON/CSV synthesis
with preserved denominators, missing responses, limitations and artifact provenance, without
Phase 5/6 analysis. Added focused mock-only regressions. No tests, Ruff, live APIs, artifact exports,
commits or pushes were run during this implementation turn.

### Phases 4.6–4.8 — Verified execution and final offline supplement

Phase 4.6 completed 80/80 requests without retries and Phase 4.7 completed 40/40 without retries;
all archives and pins were independently verified. Final LiteratureExplorer accounting is 645.
The multilingual review records 18 answerable questions per language, any-source hits of 18/12/13
and all-source hits of 15/9/11 for English/Finnish/Persian, with MRR 1.0000/.6296/.6852.
Manual response-language inspection found 13/20 Finnish and 14/20 Persian answers. The
source-explicit intervention changed any/all hits from 18/15 to 19/16 and MRR from .90 to .95.
Semantic observations remain qualitative; see the dedicated reviews.

Phase 4.8 synthesis was generated and the corrected CSV bytes independently verified. Implemented
a separate Phase 4.8.1 offline supplement for per-language/per-endpoint transitions, source-explicit
transitions, the previously omitted functionality aggregate, chronological accounting and archive
provenance. Existing archives and pins remain unchanged. No target, judge, embedding, Phase 5 or
Phase 6 work was added. Final Phase 4 approval remains pending local checks, supplement generation,
export and explicit pinning. No tests, Ruff, synthesis, exports, approval commands, commits or
pushes were run during this implementation turn.

### 2026-12-04 — Phase 4 final evidence closure

Reviewed evidence commit `cbcb103`, including the supplementary synthesis and corrected
accounting. Across cumulative independent reviews and fresh final checks, all 14 Phase 4
snapshot manifests, 69 reconstructed artifacts and 112 physical parts were verified. Git
comparison confirmed the frozen Phase 1–3 review data is unchanged; 79 frozen artifacts
across 16 snapshots remain pinned. Both final synthesis archives and all eleven supplementary
input fingerprints matched; recalculated robustness transitions and functionality aggregates
matched their archived results. Eleven chronological segments reconcile to 645 target attempts
(445 Phase 4; 200 baseline). All five initially unexecuted functionality endpoint cases were
covered by the continuation. No further target, judge or embedding requests are required.
The repository connector committed exact approval pins for 4.8 and 4.8.1 on the owner's instruction.
See [Phase 4 closure and verification record](phase4-closure.md) for the full audit, findings,
provenance and offline checks. The latest CI run reported failure without accessible job details;
final local Python/Ruff execution and authoritative local ledger were not independently inspected.
Phase 4 experimental/evidence scope is complete; final local regression sign-off remains
unconfirmed. No Phase 5/6 implementation or new live calls during closure.

### 2026-12-04 — Final Phase 4 local sign-off

Student-reported terminal output at `e707178` established 284 passing offline tests, 122 formatted Python files, the 79-artifact/16-snapshot freeze verification, both synthesis verifiers and four approval pins. Ruff identified one B023 lint warning. Commit `3539932` fixed it by passing paired observations explicitly without changing calculations. The student then pulled `5194afa` and reported Ruff lint passed, 122 files formatted, all 284 offline tests passed in 9.196 seconds, and supplementary synthesis verification passed with 645 cumulative target attempts and zero new requests. Phase 4 local acceptance criteria are satisfied and the agreed scope is closed. Remote CI remains unresolved; no CI pass or reviewer-executed local test run is claimed. No new experiments or changes to frozen evidence. Phase 5/6 remain planned.

### 2026-12-04 — Phase 5.1 evidence preparation implementation

The `phase5` branch starts from the approved Phase 4 closure commit `5e1b489`. Implemented
`literature_eval.phase5_evidence` using the existing canonical score loader, archive verifier,
historical response adapter, baseline analysis, comparison functions and synthesis builders.
The runner pins all 14 Phase 4 manifests and the Phase 3 freeze, checks 79 frozen and 69 Phase 4
artifacts, compares rebuilt reports with archived approvals, validates linked records and
reconciles all 645 target attempts. Six deterministic JSONL tables preserve 100 baseline questions,
1,113 canonical score rows, 300 fresh robustness endpoint trials, 400 pair comparisons,
120 retrievability probes and 24 functionality cases with explicit statistical units and provenance.
The manifest records exact bytes and SHA-256; conflicting outputs are refused, and export
verification reconstructs the new private snapshot and checks exact derived bytes. Four focused
regressions were added. See [Phase 5 plan](phase5-plan.md). Implementation and static repository
review only: local Python/Ruff execution and artifact generation/export remain pending. No new
target, judge or embedding requests; no edits to historical archives, inputs, pins or scores.

### 2026-12-04 — Phase 5.1 evidence review and Phases 5.2–5.4 implementation

Reviewed the Phase 5.1 archive at `ea72e1d`: all seven reconstructed artifacts and 16 parts
matched byte counts and SHA-256; both manifests agreed. All 2,057 analysis rows matched expected
denominators with unique identities and consistent score/pair links. All 100 baseline question
metadata records matched frozen dataset fields. The ten answerable Ragas means, 88 null standard
scores, 186 corrected relevancy records, 107/120 retrievability hits and 25 functionality
reservations matched previously approved results. Total target accounting remained 645.
The archive is pinned by the new statistics runner; the previous individual-score source check
was limited by connector call limits, so exact canonical-source equality is enforced at execution.

Implemented `literature_eval.phase5_statistics` for 5.2–5.4, with seven regression tests.
The runner preserves judge roles and applicability, calculates descriptive summaries and fixed-seed
exploratory bootstrap intervals, records 18 type/difficulty strata (16 populated), separates
unanswerable and conditional cases, computes matched paired differences, tied-rank Spearman,
Pearson and binary abstention agreement, and carries pinned calibration and corrected-relevancy
sensitivity evidence. Expected outputs: 24 overall summaries, 322 subgroup summaries, 466
individual judge pairs, eight agreement summaries and a manifest. Independent connector-side
recalculation of individual scores reproduced all ten means, five MAEs and large-disagreement
counts (precision 23, recall 7, faithfulness 13, relevancy 4, correctness 11 of 90). Primary
and secondary abstention passes were 8/10 and 10/10. No new requests or changes to prior archives,
frozen inputs, approval pins or dependencies. Local Ruff, 295-test suite and new archive
generation/verification remain pending; remote CI has historically failed without job details.
See [Phase 5 plan](phase5-plan.md) for reproduction and export commands.

### 2026-12-04 — Phase 5.2–5.4 archive verification and final Phase 5 implementation

At `a2d2796`, student-reported 295/295 tests and statistics generation passed. The repository
review independently verified all five artifacts and six physical parts in the combined
statistics archive (manifest SHA-256 `6130446de50fbab09b8439386c6453002ed98931bca7bad78648ec13fb06891c`).
All 346 descriptive rows, 466 judge pairs, eight agreement summaries, histograms, differences
and correlations matched independent recalculation from Phase 5.1. Exact bootstrap random
sequences were not independently repeated. The one unused-import warning was fixed at
`a425d36`. No protected evidence changed.

Implemented `phase5_final_analysis.py` and `phase5_visualization.py` with seven focused tests.
Final system analysis separates baseline/functional/probe/trial/pair units, computes latency
and expected-source transitions and judge-specific retrieval/correctness associations, and
preserves the frozen numerical and abstention diagnostics. The 13 purposively selected case
studies include exact response/reference anchors and raw record links; eight selected context
records have literal passage checks. Independent source inspection confirmed Q-033 WPM literal
absence, Q-082 missing requested numeric terms despite source recovery, Q-085 prompting-iteration
evidence and Q-090 six-dimension evidence under explicit naming. These are AI-assisted
qualitative findings, not new grading or proof of internal causes. The integrated review
documents a conditional guarded-prototype verdict and priorities. Ten figures are implemented
for local PNG/PDF rendering; archive deterministic chart data, not environment-dependent
binary figures. The final archive will contain five JSON/JSONL artifacts, with figure files
separately hash-verified locally. Local Ruff, expected 302-test suite, rendering and export
verification remain pending. No new target, judge or embedding requests; total 645.
See [integrated review](phase5-results-review.md) and [Phase 5 plan](phase5-plan.md).
Phase 6 is not implemented. Remote CI has historically failed without accessible job details.

### 2026-12-04 — Final Phase 5 archive review and CI hardening

The student reports executing the final local commands and pushed `239589c`. All five artifacts
in `review/phase5.5.8` were independently downloaded, parsed and verified against their recorded
SHA-256 hashes and byte counts. Both prior Phase 5 manifest hashes match their pins. Recalculation
of baseline success, mean latency, expected-document any/all hits, MRR and both factual correctness
means matched the archive. Chart inputs match 10 overall summaries, 80 subgroup summaries, 450
matched judge score projections and five agreement MAE values. The 13 selected case identities and
300 fresh/400 paired robustness counts match their expected scope. No historical archive or
dependency changed. The previous 295-test local output remains the latest supplied transcript;
302-test, Ruff and figure output are expected but not independently observed.

Actions run 120 (`47295650977`) completed as failure in the same recorded second it started, with
zero jobs and zero commit check runs. The workflow is active. The accessible evidence does not
identify the pre-job failure cause; account billing, runner/policy restrictions and workflow
validation require inspection of the run-page diagnostic. The workflow was revised to expose
named stages, support manual dispatch, use a headless plotting backend and explicitly check all
three Phase 5 exports without changing historical verification. Archive and pinned JSON checkout
bytes are protected by Git attributes. No passing CI result is asserted. See
[Phase 5 closure](phase5-closure.md) for status and troubleshooting. No new target, judge or
embedding requests; total target accounting remains 645. Phase 6 is not implemented.

Follow-up: the first hardened workflow at `9550999` also failed in the same recorded second
(08:24:17 UTC; run `47297234782`), with zero jobs and zero check runs. The whole tracked review
inventory was checked: 36 manifests, 195 logical artifacts, 416 physical parts, all recorded
part byte sizes and declared paths matched, with no extras or duplicate parts. A generic full
review-integrity stage now checks SHA-256 bytes and inventory on the runner. The third-party
uv setup action was replaced by installation of the same pinned uv version through pip, and
a minimal independent runner smoke workflow was added to help distinguish runner-start
problems from repository code. No payment, permissions, repository visibility, frozen data,
score, dependency lock or approval pin changed. Remote execution remains unverified.

Runner smoke [run 47297715778](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47297715778)
at `0aa3ecd5` succeeded (one job and three successful steps). A hosted runner is available
for the private repository; the old full workflow had no run for the same commit. Replaced
the old workflow file with `offline-verify.yml`, simplified event registration and Phase 5
shell guards, and retained every required verification stage. This is a workflow-level
remediation attempt, not a confirmed root cause or a claim that the full suite passed.

The re-registered full workflow run `47297933975` at `c8d6b49` failed before creating jobs
(08:29:09 UTC). Replaced checkout/setup actions with shell-only exact-SHA checkout using
the masked, ephemeral read-only job token, pinned uv bootstrap and Python 3.11 installation.
No reusable action dependencies remain, all integrity checks are retained, and no policy,
billing or dependency lock changes were made. Full CI success remains to be established.

The shell-only experiment at `6128ab3` (run `47298106197`) also produced zero jobs.
Restored the official GitHub setup actions and consolidated all integrity checks into
`scripts/verify_offline.sh`, invoked by a minimal workflow wrapper and usable locally.
The script verifies the locked environment, Ruff, network-guarded tests, historical
provenance, all declared review bytes and Phase 5 export regeneration, failing on any error.
The evaluation code, dependencies, approved data and score archives remain unchanged.
The successful runner smoke check is not a full CI pass; the exact pre-job diagnostic
remains unavailable.

The shared-script workflow at `89e2b70` successfully started a real job (run `47298469254`).
Locked setup and Ruff passed (132 formatted files), but the offline suite reported 302 tests,
four FileNotFoundError errors and one skip. The collection tests incorrectly depended on
ignored local Phase 1.8 inputs; the Ragas preparation integration test skipped when private
files were unavailable. Refactored these five tests to restore verified archived inputs
and approved sanitized response copies into isolated temporary directories and supply explicit
paths. Removed the integration skip, retained all assertions and the 302-test count.
No live collection/evaluation code, approved dataset, response bytes, scores or lockfile
changed. The next full run will independently verify the clean-checkout fix.

### Final Phase 5 clean-checkout sign-off — 2026-12-04

The [successful clean-checkout run 47298891964](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47298891964) at commit `0074e97` completed at 08:36:18 UTC. Ruff lint passed, 132 Python files
were already formatted, and all 302 tests passed (16.097 s), with no failures or skips. The full
archive stage verified 36 snapshots, 195 logical artifacts and 416 physical parts. The frozen
Phase 3 and restoration checks passed; 1,113 canonical score rows and all 17 Phase 5 export
artifacts (7 + 5 + 5) were verified. Each Phase 5 verifier reported 645 cumulative target
attempts and zero new requests. The figure-rendering regression passed; the local report
binaries still require local verification and visual inspection. Phase 5 is complete for its
agreed analysis and verification scope. No historical archive, score, approval pin or dependency
lock changed. The Node.js 20 deprecation warning in the otherwise successful run motivates
updating the official checkout/setup-python actions to v6; no new run is claimed until observed.
See [Phase 5 closure](phase5-closure.md). Phase 6 is next.

## Phase 6.1–6.4 — 2026-12-04

Phase 5 merged into main at `c251051a61f30b0d751d227f9979b9fce4c6aa3d`; latest Phase 5 CI run 47299547234 completed successfully. Created phase6 from that baseline. Reviewed supplied private assignment and report template, and frozen Phase 5 results, exact case records, dataset and metric methodology. Added the [Phase 6 plan](phase6-plan.md), [evidence map](report-evidence-map.md) and [report draft](../report/evaluation-report-draft.md) with three required sections, measured results, six prioritized actions and provisional AI-use declaration. The student requested a maximum three-page draft; template says two pages, so final page allowance remains a submission gate. Actual page count not rendered. Student details and AI statement require confirmation. No new requests, no code, archive, score or dependency changes. Remaining phases: appendix/figure inspection, sanitized package, template rendering, independent reproduction, final review and submission.

## Phase 6.5–6.6 — 2026-12-04

Added the appendix draft, six-figure selection and private submission builder/independent verifier. The staging design retains 33 pinned dependency snapshots, complete final dataset and reconstructed raw attempt records, original evaluation code, cached score evidence and selected figures. Automated text and encoded-body scanning fails closed; the configured local scan requires actual four secret values. CI can execute internal preview only, without credentials or publication approval. Added regression tests and integrated staging verification into offline CI. Final visual inspection, configured local audit, source-sharing review, student details, rendered report and final ZIP remain pending. No new target, judge or embedding requests; no frozen artifact changes.

### Phase 6 staging verification — 2026-12-04

Initial run 47305259596 stopped at Ruff formatting (two layout changes in the new builder); fixed at `da50631`. [Run 47305395740](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47305395740) passed all 304 tests, 142 formatted Python files, 36 snapshots/195 artifacts/416 parts, and 17 Phase 5 exports. The internal staging preview passed with 533 manifest-listed files, 520 scanned text files, 100 questions, 645 raw attempts, 17 reproduced analysis artifacts and 12 figure files. No configured secret values or live requests. Subsequent hardening uses only committed source/protocol files in a clean checkout, restricts staging directory permissions, and excludes a redundant development review document with unresolved local links. Final run and actual local credential audit remain separate verification gates.
