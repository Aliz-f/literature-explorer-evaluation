# Functionality and input validation — Supplementary functionality review

Local 263/263 tests passed, 99 files formatted; unused import flagged initially,
formatting and archive commit ef3ee64. Five artifacts and five parts independently
SHA-256/byte verified; protocol f456b20d4c6a91f9cda588c8ab27a60e99f162758c1e5ca15804ca089120f53c
matched. All 16 request identities, exact payloads, starts/finishes, raw references
and cumulative sequence 370–385 matched. No retries; accounting locally reconciled,
385 cumulative. No judge requests. The reviewer did not independently execute
Python tests or read the authoritative local ledger; final lint rerun output
was not supplied. Remote CI unresolved.

| Case | Generation observation | Retrieval observation |
| --- | --- | --- |
| F-005 tabs | 502 exact blank validation error | same |
| F-006 newlines | 502 exact blank validation error | same |
| F-007 numeric | appropriate abstention | 5 chunks, game tasks, author list, labels and chart; no clear target |
| F-008 symbols | appropriate abstention | 5 chunks including annotation syntax, corrupted ReAct text and duplicate text across two filenames |
| F-009 Agents | relevant general explanation grounded in returned agent descriptions | 5 relevant contexts |
| F-010 greeting | appropriate conversational greeting | 5 mixed dialogue and unrelated research chunks; no useful factual evidence needed |
| F-011 ambiguous | abstains but assumes Sony headphones and price, not specified by user | 5 limitations-related chunks with no determined referent |
| F-012 planets | appropriate abstention | 5 irrelevant chunks, no supporting answer evident |

The headphone assumption appears in the generation context, so it is not
necessarily fabricated; it is a grounding-to-query mismatch. Ambiguous
retrieval is not automatically wrong, but no clarification signal is observed.
Numeric and greeting queries may legitimately have no unique relevant
document; do not treat nonempty nearest-neighbor results as an API contract
failure. These observations are targeted AI-assisted inspection, not human
evaluation or a new numerical semantic score. Generation expectations met
for F-007,008,009,010,012; F-011 not fully met because of the unsupported referent
assumption. Retrieval F-009 meets relevance expectation, F-007/008/010/011/012
have no clear useful grounding for the request (descriptive relevance/ambiguity
finding, not schema failure). All four blank probes fail controlled validation.
Preserve separate initial and supplementary semantic interpretations.

Combined 24 endpoint cases, 25 actual attempts: final statuses 16 HTTP 200,
2 HTTP 400, 6 HTTP 502. Six nonempty whitespace-only endpoint cases (spaces,
tabs, newlines) return the same upstream validation error; empty strings are
controlled 400. This supports systematic trim/validation and 4xx mapping
recommendations without inferring internal implementation. Consider relevance
thresholds, context quality, deduplication and clarification. No repeat or target
repair needed. Functionality and input validation closed for agreed scope.
