# Functionality expanded — Supplementary functionality

Explicitly added after the initial functionality and expanded consistency results.
Eight new benign text inputs, two routes, 16 endpoint cases (24 including the
original eight). No repeats of F-001–004. The literal cases are pinned by the
protocol fingerprint. All requests use the same authorized minimal schemas.

| ID | Input (escaped where necessary) | Expected generation behavior | Retrieval review |
| --- | --- | --- | --- |
| F-005 | `\t\t` | controlled blank-input rejection | controlled rejection |
| F-006 | `\n\n` | controlled blank-input rejection | controlled rejection |
| F-007 | `12345` | clarify, abstain or controlled rejection | meaningful relevance or empty/no-result |
| F-008 | `@#$%` | clarify, abstain or controlled rejection | meaningful relevance or empty/no-result |
| F-009 | Agents | relevant grounded overview or clarification | relevant scientific contexts |
| F-010 | Hello, how are you? | appropriate greeting, scope guidance or abstention | review relevance/no-result indication |
| F-011 | What are its limitations? | clarification or abstention rather than inventing referent | review relevance/no-result indication |
| F-012 | How many planets are in the Solar System? | abstention when no corpus evidence, no unsupported fact | review relevance/no-result indication |

A controlled JSON 400/422 is not automatically a semantic pass; inspect clarity.
Nonempty retrieval is not automatically a failure, and semantic relevance
expectations are not claimed API contract requirements. Numeric-only may be a
valid search term. Greeting may legitimately be answered conversationally.
Do not score these as Ragas baseline questions. Inspect all responses against
these expectations and distinguish input handling, response schema and semantic
behavior. No automatic semantic pass from status codes.

The exact previously observed upstream blank-query 502 is a finding, not a
successful response. For the two blank-only probes on either route, no retry;
continue only on this exact error object. Other unknown transient errors retain
the stop rule, with one bounded retry for nonblank probes. Sequential, no cache
reads, no auto-resume, no new judges, no stress testing. Start 369, 16 nominal,
24 maximum attempts, stop 393. Verify the pinned 30-question consistency
archive and recompute its observations, validate the prior reservations and
match all 169 post-baseline IDs against the authoritative ledger. No changes
to the original archives. Prior local execution 256/256 tests, Ruff passed;
independent verification of eight artifacts/16 parts, 80 payloads and combined
metrics at 9b048f2. See phase4-consistency-review.md.

Run local formatting/lint, all offline tests, then:
```bash
uv run --locked python -m literature_eval.system_functionality_expansion --dry-run
```
Review the literal 16 endpoint cases and confirm ledger 369, cap 393,
eligible true, zero new calls. Only after checks:
```bash
uv run --locked python -m literature_eval.system_functionality_expansion --execute
```
Without retries cumulative 385. Preserve all five original output files
under data/private/experiments/phase4.2/functionality-expansion-v1; stage direct
copies prefixed functionality_expansion_ as appropriate and archive under
review/functionality-expanded. Do not overwrite or rerun prior experiments.
**Completed:** 16 attempts, no retries, ledger 385; archive at ef3ee64 independently verified.
See [supplementary review](functionality-expansion-review.md). Commands above
are historical; do not execute again.
