# Paraphrase robustness — Verified paraphrase review

Paraphrase robustness is complete. The independently verified `review/paraphrase-robustness/` archive contains all
seven artifacts in 13 physical parts. All 60 planned calls returned HTTP 200 without retries;
request accounting reconciles at 525 cumulative target attempts. Payloads, cache identities,
raw-response references and the fixed protocol were independently checked. No target calls were
repeated and no judge or embedding requests were made.

Across 30 paired questions, five generated answers were exactly equal to baseline and mean answer
token-set Jaccard was 0.5020. Six ordered context/source arrays were equal; mean context-text
Jaccard was 0.6738 and mean source-identifier Jaccard was 0.8417. Ordinary same-wording repeats
on the same cohort had substantially higher lexical/context agreement, so wording sensitivity is
observable in this fixed sample. For the 27 answerable pairs, baseline and paraphrase any-source
hit rates were both 23/27; all-source hits changed from 19/27 to 20/27. There were no any-hit
transitions: the same 23 cases hit at least one expected source in both versions.

Concise reference review found mixed semantic effects rather than a uniform gain or loss. The
paraphrase corrected the AGENTS.md mean length in Q-058 and recovered the stated 1/N split in
Q-084. It also introduced or retained material omissions/errors: Q-087 confused category counts,
and Q-090 omitted requested design-space/system/agent counts. Q-006 preserved the core weak/strong
solver distinction but gave less procedural detail; Q-070 changed from an explanatory abstention
to a terse abstention. The three unanswerable cases Q-093, Q-097 and Q-099 continued to abstain.
These are qualitative checks against frozen references, not new factuality scores or exhaustive
claim grading.

Limitations: one authored paraphrase per question, a fixed non-probability cohort, lexical metrics
that do not establish meaning or correctness, source identifiers that do not establish relevance,
and historical-versus-new latency that may contain environment effects. Wording is a plausible
contributor to observed differences, not a proven cause.

