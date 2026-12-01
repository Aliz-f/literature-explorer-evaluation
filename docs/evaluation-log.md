# Evaluation log

Living record of implementation, verification, methodology decisions and evidence for the LiteratureExplorer evaluation. This is a working record for the final report, not the report itself.

## Recording protocol

After each phase is implemented and reviewed, append an entry containing its date, reviewed commit, purpose, implementation, commands and artifacts, measured findings, decisions, limitations, and verification status. Distinguish locally reported results from independently reproduced results. Preserve earlier entries and record corrections explicitly. Do not mark planned tests as executed. Never record private API URLs, credentials, or full private source documents here. Keep unreviewed output in the ignored directories. Track actual endpoint attempts including retries once endpoint testing begins; no stress testing. Record AI assistance accurately for the report's AI-use declaration.

## Progress

| Phase | Status |
| --- | --- |
| 0 — Project initialization | Foundation approved; locked environment verification local |
| 1.1 — Document inventory | Approved for normal use; local test/lint execution not independently verified |
| 1.2 — Catalog analysis | Ready; not started |
| 1.3 — Document validation | Not started |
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
