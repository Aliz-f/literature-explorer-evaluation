# Response repeatability — Combined consistency review

Initial and supplementary phases complete for the 30-question sample.
User reported 256/256 tests, all Ruff checks, 95 formatted files. Supplementary
archive at 9b048f2 independently verified: eight complete artifacts and 16 parts,
SHA-256 and byte counts; protocol fingerprint, 80 unique trial/endpoint identities,
exact payloads, starts/finishes, raw response references and 290–369 cumulative
attempt sequence. Combined observations equal union of the corrected initial
and supplementary cohorts. Aggregate metrics independently recomputed from
the combined observations. No additional target or judge calls. Local ledger
reconciliation reported; no independent Python execution or exhaustive new
raw-body reparse by reviewer. Remote CI unresolved.

| Pair | Exact answer equality | Answer token Jaccard | Generation ordered text/source equality | Retrieval ordered text/source equality |
| --- | ---: | ---: | ---: | ---: |
| Baseline / trial 1 | 13/30 | .902169 | 30/30 | 29/30 |
| Baseline / trial 2 | 17/30 | .900489 | 29/30 | 29/30 |
| Trial 1 / trial 2 | 14/30 | .896260 | 29/30 | 30/30 |

44/90 exact answer comparisons (48.89%); 13/30 questions identical across
all three versions. 176/180 ordered text/source comparisons equal, all
180 text-set overlaps 1.0; this is not proof of identical internal prompts.
All four source-identifier differences concern Q-058; expected source hit
and first expected rank 1 unchanged. This matches the earlier observation
of duplicate-file aliases for that question; do not infer an internal cause.
Three comparisons per question are dependent, not 90 independent questions.
The supplementary cohort had lower exact answer agreement (6/20,10/20,7/20)
than the original ten (7/10 each); selection sensitivity, not proof of a
system-wide change. 120 live consistency attempts, 60 generation and 60
retrieval, no retries. Cumulative total 369/900.

## Case-level inspection against frozen references

The 17 changed-answer groups are Q-006,012,017,020,022,025,026,029,038,050,
058,063,069,070,075,079,084. The other 13 are exact matches across versions.
Illustrative findings (AI-assisted evidence inspection, not a new judge score):
- Q-017: same complexity reduction O(2^n) to O(n), wording differs.
- Q-022: wording differs; high violation frequency and explanation inadequacy
  persist, but fewest not-applicable instances are not stated explicitly.
- Q-025 and Q-070: consistent substantive abstentions despite answerable
  reference questions; Q-084 also repeatedly omits the requested simple 1/N split.
- Q-006: baseline refers to avoiding tasks too hard for the strong solver,
  whereas both fresh trials state neither too easy nor too hard for the weak
  solver, matching the frozen reference wording more closely.
- Q-020: stable three metrics and qualitative numeric degradation, but all
  omit provider-specific explained-variance results; fresh answers emphasize
  sign effects instead of explaining the requested provider comparison.
- Q-050: variable detail about design guideline validation, but all omit the
  concrete distinction between rapid simulated prototypes and functional
  field trials requested by the reference.
- Q-058: all three report 287 lines for AGENTS.md versus reference 142.
  Copilot 310 lines agrees with reference. Trial 1 adds an explicit statement
  about missing Copilot style information; none gives the requested predominant
  Copilot style. Consistent numeric error is not reliability.
- Q-063: prompting effects 4.3%/5.2% stable, but none gives the reference social
  skills range 20–34%; trial 1 explicitly says percentages not provided.
- Q-075: common explanation of extrapolation and overhead; trial 2 adds index
  75 example supported by reference. Q-069 varies proposed analogy.
- Q-079: common scalability and limitations; trial 1 adds neuron interpretation
  example, whose relevance/support would require closer source inspection.

These are targeted diagnostic comparisons, not exhaustive claim-level scoring
of all 90 answers. No new Ragas metrics or human evaluation. Preserve all
cohorts and the original frozen baseline. The consistency experiment is closed
for its descriptive scope; further claim-level assessment can be included in
Comprehensive analysis offline synthesis.
