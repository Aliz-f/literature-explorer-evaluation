# Multilingual robustness — Multilingual robustness protocol

**Status: complete and independently reviewed.** See the
[verified multilingual review](multilingual-review.md).

Use the deterministic 20-question Response repeatability supplementary cohort: it was selected with fixed
combined type/difficulty quotas and evenly spaced IDs without response outcomes. It covers all six
question types and easy, medium and hard difficulty. The pinned case file contains one reviewed
Finnish and one reviewed Persian translation per question. Translations preserve requested claims,
ambiguity, named entities, numerical requirements and answerability; frozen English questions,
references and responses remain unchanged.

Dispatch Finnish then Persian, ascending question ID, generation then retrieval, sequentially.
Experiment identity is `phase4.6-multilingual-v1`; trial identities are `finnish-01` and
`persian-01`. Start at the verified ledger position 525, plan 80 fresh requests, permit at most one
retry per case, and stop at 625. Cache reads and automatic resume are disabled. Paraphrase robustness's seven
pinned artifacts and all request provenance are verified before dispatch.

Compare each translated response with the frozen English baseline using paired contexts, source
identifiers, expected-source hits/ranks and observed latency. Preserve lexical answer comparisons
only as descriptive diagnostics: exact match and token Jaccard across languages are not semantic
equivalence measures. Evaluate response language separately with a conservative local script/word
marker diagnostic; undetermined Finnish is not counted as a failure. No judge or embedding calls.
Twenty questions per language cannot establish corpus-wide multilingual performance.

After execution, export all seven generated artifacts, inspect them, then run the archive inspector.
The seven-artifact archive was inspected and explicitly pinned. All 80 requests completed without
retries, ending at cumulative attempt 605. Preserve the archive and approval pin unchanged.

