# Phase 6 — Report and submission

Status: 6.1–6.4 implemented as a reviewable Markdown report draft; 6.5–6.6 implemented; local audit/visual review and 6.7–6.8 pending.
Baseline: `c251051a61f30b0d751d227f9979b9fce4c6aa3d` (Phase 5 merged into main, all 302 tests passed).
No additional target, judge or embedding requests; no changes to frozen evidence.

## Assignment and format

Deliver report (PDF or DOCX), executable code with README, complete actual test set (types, references and source documents where applicable), and raw endpoint responses through Moodle. Use a sanitized ZIP; keep the working repository private. The assignment permits three pages excluding an optional appendix; the template independently says at most two. The student explicitly requested a maximum of three pages for planning and drafting on 2026-12-04. This is a draft budget, not confirmation of instructor permission to exceed the template. Confirm before submission; if unresolved, compress the body to two pages in 6.7 and move detail to the appendix. Keep the three original headings, student details, code/data identifier and truthful AI-use declaration; remove all instructional text. Do not copy the confidential assignment file into Git.

## Subphases and acceptance

| Phase | Deliverable / acceptance | Status |
| --- | --- | --- |
| 6.1 | Plan and [evidence map](report-evidence-map.md); explicit page policy and verified case selection | Complete |
| 6.2 | Approach: dataset, reference provenance, metric selection and routing, judge models, system test design | Draft complete |
| 6.3 | Findings: numeric results with denominators, median and spread, concrete cases, limitations | Draft complete |
| 6.4 | Conditional UI verdict, six prioritized actions with verification checks | Draft complete |
| 6.5 | [Appendix and figure selection](phase6-appendix.md); automated rendering and integrity checks; local visual review pending | Implemented |
| 6.6 | [Private staging builder and independent verifier](phase6-submission.md); configured audit and source-sharing review pending locally | Implemented |
| 6.7 | Populate supplied DOCX template, render PDF, inspect pages, verify all numbers, run independent clean-package reproduction and test ZIP | Pending |
| 6.8 | Final student review, Moodle handoff, closure record, merge only after approval | Pending |

## Report structure

The [draft](../report/evaluation-report-draft.md) is the authoritative text for 6.2–6.4, not a rendered or submission-ready report. Budget up to three body pages: roughly 0.75 page for approach; 1.5 pages for findings; 0.75 page for verdict/recommendations and AI use. If the template limit remains binding, retain essential numbers and representative examples in two pages and move supplementary details to appendix. Avoid claiming actual pagination until the supplied template is rendered. The student name and ID require verification; the planned ZIP filename and AI statement are provisional.

## Frozen evidence and guards

100 questions (90 answerable); 200 baseline responses; 645 cumulative target attempts; 1,113 canonical score rows; 36 verified archives / 195 logical artifacts / 416 parts. Prior CI passed 302/302 tests. All subsequent operations must be offline after dependency installation. Preserve the approved source hashes, historical scores and raw response bytes. No rerun or mutation of live experiments. See [Phase 5 closure](phase5-closure.md).

## Remaining package decisions

Use a separate staging directory with compatible paths and explicit offline entrypoint. Include final dataset and experiment inputs, baseline and all system-experiment response bodies and statuses, runnable code and locked environment, approved metric results and sufficient cached judge evidence to reproduce offline calculations. Do not include original course files, credentials, private API URLs, full source papers or unnecessary intermediate data. Audit every staged file including logs and response metadata; preserve response content with documented redaction if necessary. Verify package independently of the original repository. Report generation and page count are not part of 6.1–6.4.
