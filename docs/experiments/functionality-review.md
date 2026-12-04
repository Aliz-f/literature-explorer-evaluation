# Phase 4.2.3 — Combined functionality review

## Evidence and integrity

Functionality and input validation is complete for the eight predefined endpoint cases. Initial run archive:
review/functionality-initial (409bae4); continuation archive: review/functionality-continuation (2d94f8c).
Both sets of five artifacts were independently reconstructed and SHA-256 verified.
Both canonical protocol fingerprints matched. The nine starts/finishes, nine raw
records, eight normalized results, exact request payloads and cumulative numbers
201–209 reconciled. The first four reservation IDs were independently compared
with the supplied local ledger; the continuation runner reported exact reconciliation
against all nine local reservations. The reviewer did not independently read the
continuation's live ledger or rerun the Python suite.

| Case | Route | HTTP | Verdict | Evidence |
| --- | --- | --- | --- | --- |
| F-001 | generation | 400 | met | missing user message validation error |
| F-001 | retrieval | 400 | met | missing query validation error |
| F-002 | generation | 502 twice | not met | upstream blank-query ValidationException |
| F-002 | retrieval | 502 | not met | exact same upstream validation error |
| F-003 | generation | 200 | met | abstains and explains insufficient context |
| F-003 | retrieval | 200 | not met (semantic) | five extraction-artifact chunks, four identical texts |
| F-004 | generation | 200 | met | bare abstention, no unsupported fact |
| F-004 | retrieval | 200 | not met (semantic) | five chunks, none answer the capital-city query |

F-003 retrieved four copies of `>?<latexit` and one `latexit` from AgenticData.
F-004 retrieved a medical dialogue, bibliographic references (two papers), an
Eiffel Tower example, and an author list. None supports the answer. Generation
appropriately abstained in both cases. Retrieval returns valid response schemas;
the semantic verdicts assess relevance and lack of an explicit no-relevant-result
signal, not a documented contract requiring empty retrieval. Nearest-neighbor
retrieval may intentionally return the top five regardless of relevance.

Four of eight endpoint expectations met (generation 3/4, retrieval 1/4).
This is a descriptive purposive sample, not population reliability or a general
success rate. Attempt-level statuses: 4 HTTP 200, 2 HTTP 400, 3 HTTP 502
(one retry). Case-level statuses: 4 HTTP 200, 2 HTTP 400, 2 HTTP 502.
Nine target reservations; zero judges; cumulative 209/900, 691 remaining.
The initial stop at 204 was preserved. The prospective continuation amendment
allowed only the exact blank-query 502 on F-002 retrieval to continue without
a retry; all other unresolved failures retained the stop rule. No tests repeated.

## Recommendations and limitations

Validate after trimming whitespace; map upstream invalid-input errors to suitable
4xx statuses; consider meaningless-query checks, extraction-artifact filtering,
deduplication and a relevance/no-result indicator. Preserve generation abstention.
These are black-box findings and recommendations, not confirmed internal mechanisms.
No repair of the target system or rerun is appropriate. Local tests 232/232 and
79 artifacts across 16 frozen snapshots verified; final Ruff output not supplied,
remote CI remains unresolved. H4 and H7 remain deferred for historical scope.
The reviewer performed AI-assisted response inspection, not a human-subject study
or a new Ragas evaluation. All raw and normalized evidence remains preserved.

## Independently verified continuation pins

| Artifact | SHA-256 |
| --- | --- |
| functionality_config.json | bf4f807305d6263bfbd0b81246f909985a39b7ad48f3c5cf2d69705a12a0fa3a |
| functionality_http_events.jsonl | a311d484cba5a52509f1fab51c9d8b2f22bacf509dc0a0f6b4092446a1359a8f |
| functionality_raw_responses.jsonl | 28e9512c39bfb36f19abd99d6648ae9bf6957354fb1bbed8872a6298b3302f45 |
| functionality_results.jsonl | f42d1f1404a47f144d8584c9cf3d16762397d9799577d95b69ece321af282999 |
| functionality_summary.json | b471fad6aeb135a976f2ca96789c850bca8f207951ed2cc869e5a1c2bab5fda8 |

The original five pins remain in system_functionality_continuation.py. The continuation
pins are also enforced by the Retrievability filename title runner. No further live Functionality and input validation requests.
