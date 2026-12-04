# Source explicit robustness — Source-explicit evaluation protocol

**Status: complete and independently reviewed.** See the
[verified source-explicit review](source-explicit-review.md).

The 20 fixed cases include Q-053, Q-060, Q-063, Q-082, Q-083, Q-089 and Q-090. The remaining
13 are the lowest non-mandatory IDs from the deterministic Multilingual robustness cohort. All are answer-bearing
questions with expected papers. Each variant names the exact frozen supporting-paper title or
titles while retaining the original request and without revealing reference-answer content.

After the approved Multilingual robustness archive is fully verified, derive the authoritative start from its
reconciled summary. Dispatch ascending question ID, generation then retrieval, sequentially under
`phase4.7-source-explicit-v1` / `source-explicit-01`. Plan 40 requests, allow one retry per case,
and set the cumulative stop to the verified start plus 50. Cache reads and automatic resume are
disabled. The computed stop must remain below the project 900-attempt safeguard.

Compare with frozen English baseline responses using the existing exact/lexical context and answer
metrics, expected-source hits/ranks, source overlap and observed latency. Preserve missing responses
and denominators. Naming sources is a wording intervention; differences do not prove an underlying
retrieval mechanism or cause. No new judge, embedding or factuality requests.

The seven-artifact archive was inspected and explicitly pinned. All 40 requests completed without
retries, ending at cumulative attempt 645. Preserve the archive and approval pin unchanged.

