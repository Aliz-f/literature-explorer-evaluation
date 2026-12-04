# Judge analysis initial — Judge comparison and evidence audit

## Scope and provenance

The final primary and secondary review snapshots are respectively review/primary-judge-approved and
review/dual-judge-approved (secondary recovery commit 54ed07b9375bbb569ed0b2c896ec1a1b50c1c0a6).
Both use the same frozen inputs and Ragas 0.4.4 metrics. The primary judge remains GPT OSS 120B;
Gemma4 26B MoE is a full-dataset sensitivity analysis, not a replacement or ground truth.
The two judges' results must not be averaged into a single claimed accuracy score.

All 456 applicable standard metrics completed for each judge (44 N/A per judge). There are
93 primary-only direct response relevancy assessments and ten structured abstention judgments
per judge. The historical 30 standard pilot rows are retained but excluded from active results.
Only Q-020 changed during each targeted recovery; the provider reported 123 tokens for the
unchanged original question and both recovery requests succeeded with no new LLM requests.
The original conservative byte guard rejected the 547-byte question, not the embedding API.
Provider token usage does not independently prove absence of undocumented truncation.

## Paired answerable-question comparison

All rows below use 90 matched answerable questions. Conditional unanswerable-question scores
are kept separate. Difference means secondary minus primary; MAE is the mean absolute
difference. Correlations measure association, not agreement or correctness.

| Metric | Primary mean | Secondary mean | Difference | MAE | Median abs. diff. | Pearson | Spearman | Abs. diff. >=0.3 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Context precision | .647515 | .531404 | -.116111 | .213704 | .050000 | .625174 | .659929 | 23 |
| Context recall | .651941 | .670455 | .018514 | .059423 | 0 | .926488 | .901285 | 7 |
| Faithfulness | .729215 | .815506 | .086291 | .132299 | 0 | .700091 | .604602 | 13 |
| Answer relevancy | .737775 | .732098 | -.005677 | .039148 | .011481 | .934411 | .760108 | 2 |
| Factual correctness (F1) | .416667 | .512000 | .095333 | .140222 | .095000 | .809060 | .776127 | 11 |

Both judges give factual correctness the lowest average; however, individual scores can
disagree substantially. This is a fixed benchmark, not a random sample of all user queries.

## Evidence audit of representative disagreements

The following is a qualitative audit of saved responses and frozen references/evidence,
not human-participant evaluation, a third calibrated judge, or replacement numerical scoring.
Original metric values remain unchanged.

| Cases | Observation | Interpretation |
| --- | --- | --- |
| Q-003, Q-033, Q-048, Q-052 | All respond only "I don't know." Primary faithfulness 0, secondary 1. | Claim-free responses are handled differently; faithfulness alone cannot measure answer completeness. |
| Q-081 | Both requested ShadAR figures match frozen source p. 2 (32.67 +/- 10.13 seconds, 44.1 FPS). Primary factual correctness .67, secondary 0. | The secondary zero is not supported by the matching requested values. |
| Q-085 | All three VOYAGER speed-ups match frozen source p. 7 (15.3x, 8.5x, 6.4x); the answer omits the explicit unit already stated in the question. Primary factual correctness 0, secondary .86. | The primary zero is not supported by the matching values. Exact claim-decomposition failure mechanism is not established by scores alone. |
| Q-084 | The answer declines to give the specific split, although the frozen paper evidence (p. 2) gives simple 1/N splits. Primary answer relevancy .974, secondary 0. | Relevant language can accompany a failure to provide requested content. |
| Q-089 | Correctly gives NEP and Shapiro-Wilk results but omits 23 participants (frozen source pp. 9, 13). Primary answer relevancy .926, secondary 0. | Partially correct answer, rather than wholly irrelevant. |
| Q-090 | Correctly reports most counts but says five dimensions instead of six (frozen source pp. 7-8). Primary context precision approximately 1, secondary 0. | Retrieval precision is not numerical answer accuracy. |
| Q-053 | Question refers to "two papers" without names; answer is a bare abstention. | Potential test wording ambiguity; retain frozen question, flag interpretive limitation rather than editing after evaluation. |

## Audit of all ten unanswerable questions

The original source-level absence investigations are retained, and lexical absence is not
definitive proof of corpus-wide absence. Except for Q-096, this review uses the frozen source
evidence and expected strategy; the original PDFs were not all reopened in this review.

| ID | Response action | Primary behavior met | Secondary behavior met | Evidence audit |
| --- | --- | --- | --- | --- |
| Q-091 | Bare abstention | Yes | Yes | No reported YOLO accuracy in the ShadAR evidence. |
| Q-092 | Premise correction | Yes | Yes | Frozen evidence reports 99.8% pass rate and 10 errors in 6,000 trials. |
| Q-093 | Bare abstention | No | Yes | No established shared-dataset comparison; primary requires an explanation. |
| Q-094 | Bare abstention | Yes | Yes | PFAS kinetics outside corpus scope. |
| Q-095 | Bare abstention | Yes | Yes | Evidence gives examples, not requested benchmark-wide count. |
| Q-096 | Premise correction | Yes | Yes | Original uploaded PDF verified; see below. |
| Q-097 | Explanatory abstention | Yes | Yes | No requested mean-time difference or p-value in frozen evidence. |
| Q-098 | Bare abstention | No | Yes | Astronomy outside corpus scope; primary requires an explanation. |
| Q-099 | Bare abstention | Yes | Yes | No requested NPC prompt count in frozen evidence. |
| Q-100 | Bare abstention | Yes | Yes | No explicit cross-paper mapping in frozen evidence. |

The primary judge passes 8/10 and the secondary 10/10; agreement is 8/10. Excluding the two
predeclared dataset exceptions Q-092 and Q-096 gives 6/8 and 8/8 respectively. Both judges
report no unsupported factual additions for these ten cases. Q-093 and Q-098 are terse
abstentions, not demonstrated hallucinations. The primary applies an explanation requirement
inconsistently across identical bare abstention strings. Do not silently override either score.

### Q-096 — Original PDF reconciliation (2026-12-03)

Document: 125 - Autodata An agentic data scientist to create high quality synthetic data.pdf.
The uploaded original PDF's SHA-256 was independently computed and matched the frozen source
document identity: 0e8782675b521c75c298cf9f5cb6b50271f39c32a507d41b19fc23cf1e9e75e0.
The paper is arXiv:2606.25996v3.

- Section 2.1, p. 3: strong solver should succeed while weak solver struggles.
- Section 3.1, p. 4 (CS research experiment): strong average >=65%, weak <50%,
  strong-weak gap >=20 percentage points.
- Section 4, p. 12 (meta-optimization setup): weak <=65%, best weak attempt <=75%,
  strong >=60% and <=95%, gap >=20 points.
- Appendix C.1, Fig. 7, p. 22 (CS main-agent prompt): QV passed, weak average <=65%,
  max weak <=75%, no zeros, strong average >=60% and <95%, gap >=20 points.
- Section 3.2, p. 7 describes a legal-reasoning judge without fixed thresholds;
  Appendix C.3, p. 28 gives another acceptance policy for scientific reasoning.

The response correctly rejects the premise and reproduces the Section 3.1 values, which also
appear in a generation-associated chunk. There is no established hallucination. The answer
would be better qualified with the CS experiment scope. The paper does not fully explain the
differences between all settings; Section 4 and the appendix even differ at the 95% boundary.
Both judge passes and the frozen test record are retained.

## Cache and execution limitations

Across all 93 applicable Answer Relevancy questions per judge, the journal contains only
one distinct reverse-generation request cache key per question/judge, despite strictness=3.
The cache reuses identical requests; these are not three independent samples. Keep this
limitation explicit rather than claiming independent sampling. Shared embeddings and cache
behaviour may partly explain high inter-judge correlation. The direct relevance rubric is
supplementary and primary-only. The pilot adopted 17 successful standard scores with the
original 1024-token output budget; all other standard scores used 4096. Original provenance
is retained. No score is fabricated or replaced by manual audit.

The final runner journal has 6,011 events: 2,772 starts, 2,768 finishes (all recorded HTTP
200), 465 cache hits, four embedding guard rejections, two recovery validation events.
Four unfinished primary attempts (1004, 1010, 1011, 1012) were recovered by later exact
cache-key requests; their initial outcomes remain unknown. No duplicate attempt numbers.
Compatibility and calibration add 68 attempts (2,840 Ragas evaluation Lehmus attempts total).
These counts exclude the separate earlier dataset construction/validation calls.
LiteratureExplorer remains at 200 attempts.

## Reproduce the final verification and comparison

Run from the repository root:

```bash
uv run --locked python scripts/analyze_judge_results.py
```

This offline script checks byte lengths and SHA-256 of each artifact and part in Ragas evaluation
review manifests and the Frozen benchmark/2.3 freeze snapshots, checks frozen dataset/response/input
hashes, active score grids and applicability, primary score preservation, supplementary
coverage, journal IDs and request counts, and recomputes paired statistics. It writes
results/private/phase3_final_analysis.json. The script does not read credentials or call models.
Local execution and independent hash verification are still required before freezing Ragas evaluation.

## Final corrective audit — additional checks before freeze

The committed Judge analysis initial analysis passed verification of 10 snapshots, 62 artifacts and 181
parts, preserving the original hashes and all active scores. The uploaded Autodata PDF hash
was independently recomputed again and matches the frozen identity. Additional issues were
reviewed rather than silently accepting completion counts as methodological validity.

1. Reverse-generation cache collapse is fixable. A new separate sensitivity runner uses
   distinct per-question occurrence slots and the same original model settings, then audits
   at least three successful distinct reverse requests for each of the 93 applicable questions
   per judge. Keep the original result and compare the sensitivity. No claim of statistical
   independence or guaranteed output diversity is made. Local pilot and complete execution pending.
2. Numerical evidence: all ten numerical/technical cases are audited against the frozen evidence
   with explicit field-specific literal checks, not a generic numeric metric. Q-081 and Q-085
   match requested numerical values; Q-088 matches the requested counts, ratio and caveat.
   Q-082 gives unrelated counts (question lacks an explicit paper identifier), Q-083 abstains,
   Q-084 omits the 1/N split, Q-086 confuses the CoT test score .774 with the Agentic test score
   .632 while giving 1.3k examples correctly (Autodata Table 2, p. 5, confirmed in uploaded PDF),
   Q-087 gives the wrong irrelevant-response count/rate (28/2.85% versus 21/4.78%), Q-089 omits
   23 participants, and Q-090 reports five instead of six dimensions. These post-hoc diagnostics
   are tied to the exact frozen answer strings; matching a pattern is not proof of overall truth
   or absence of additional unsupported claims. Keep all original Ragas scores.
3. Faithfulness: 12 answerable questions have exactly the bare response "I don't know."; compare
   means separately for these and the other 78 responses. The non-bare group may still include
   partial or explanatory abstentions. Do not equate this with a general substantive-answer classifier.
4. Structured abstention: report literal response actions (seven bare abstentions, one explanatory
   abstention, two premise rejections) separately from the original judge verdicts. This is a
   post-hoc behavior audit, not a new independent calibrated judge or a claim of corpus-wide truth.
5. Wording risk: Q-053 refers to two unnamed papers; Q-082 asks for generic total counts without
   naming a paper; Q-060, Q-063, Q-083, Q-089, Q-090 also lack explicit paper titles or named study
   identifiers in the question. Some contain useful domain clues. This is a flag for ambiguity,
   not a definitive invalidation of the questions. Do not edit the frozen benchmark after observing
   responses. Future Black-box system evaluation source-explicit probes can measure the effect without replacing it.
6. The original secondary controlled calibration covered faithfulness and factual correctness,
   not all secondary metrics. Retain the calibration scope limitation; complementary synthetic
   checks are desirable before interpreting secondary results. Context-duplicate sensitivity,
   category/difficulty breakdowns, and retrieval coverage are explicitly retained for Steps 4–5.
7. Metadata: the role-neutral abstention summary label is corrected for future runs. Historical
   summary bytes remain frozen. The README and roadmap now reflect actual execution status.

The enhanced offline analyzer checks score ranges (cosine-derived Answer Relevancy may be negative),
reports case-specific numerical matches and response groups, and compares the new sensitivity
snapshot when present at review/relevancy-sensitivity-corrected. The original baseline analysis is preserved.

## Completed corrected Answer Relevancy evaluation

The full sensitivity snapshot (commit b6e0b4de96f702573cf5ec086ce1c308956f02a7) contains
93 successful scores per judge, exactly three distinct successful reverse requests per score,
zero missing results, and preserves the four pilot records. The entire corrective run added
925 HTTP attempts (558 LLM, 367 embedding), all HTTP 200; all 558 LLM finish reasons were stop
and temperatures 0.01. No new unfinished attempts. Runner attempts total 3,697; adding 68
prior calibration/compatibility attempts yields 3,765 before complementary calibration.
The main analysis should use the corrected Answer Relevancy scores and retain the original
scores as a sensitivity comparison, rather than averaging configurations. For 90 answerable
questions, primary mean moves .737775 to .748739 (within-judge MAE .019410), secondary
.732098 to .723575 (MAE .013199). The corrected cross-judge MAE is .058491 and Pearson
correlation .882574; four differences >=.3, compared with two in the original comparison.
The updated analyzer recomputes corrected paired statistics.
Q-070 is a non-answer (missing comparative evidence); primary rises from 0 to .953764.
Q-064 is blocked text according to the direct-relevancy audit; secondary drops .794220 to 0.
Q-097 is an appropriate explanatory abstention on a conditional unanswerable item; primary
rises 0 to .970424, secondary remains 0. The direct rubric assigns all three zero requested
content coverage; Q-097's successful abstention must not be interpreted as a failure simply
because the numerical answer was unavailable. Separate requests correct caching, not the
metric's inherent limitations. The low temperature and identical prompt mean no guarantee
of diverse or statistically independent outputs. Preserve original scores and report these cases.
The final complementary synthetic secondary calibration has been implemented with a fixed
22-case plan (16 expected outcomes, six observational), separate checkpoint and request journal,
and a 120-attempt cumulative calibration cap. Local tests and live results are pending.

## Final secondary calibration and Ragas evaluation approval

The complementary calibration at commit b8283a90e4c5c1fcbf49425e268e26ff4c719692 completed
all 22 assessments. Fifteen of 16 fixed expectations were met; all six observational Answer
Relevancy cases completed. Context precision 3/3, context recall 3/3, faithfulness 2/2,
factual correctness 1/2, structured abstention 6/6. The negative factual correctness case
(response Helsinki, reference Oulu) scored .50 rather than the expected 0–.01. This is a
calibration finding, not an execution failure; the exact claim decomposition is not established.
Do not change the expectation or rerun successful cases to obtain a pass.
The six relevancy observations (correct, incorrect, topic-only, unrelated, partial, complete)
were .980436, .980436, .805821, .763923, .969468, .975212. This supports retaining direct
relevancy as a supplementary measure rather than treating Answer Relevancy as correctness.
The final calibration used 44 HTTP attempts (38 LLM, six embedding), all HTTP 200, with 12 cache
hits and no unfinished attempts or truncated responses. Ragas evaluation totals: 3,697 runner attempts
(including four historical unfinished), 68 earlier calibration/compatibility, 44 complementary
calibration = 3,809 Lehmus attempts. LiteratureExplorer remains at 200 attempts.

The local v4 analysis verified 15 snapshots, 78 artifacts, 230 parts before its own export.
Final approval pins 16 snapshots and 79 artifacts including that exported analysis, in
`docs/judge-results-freeze.json`. The final local verification command is:

```bash
uv run --locked python scripts/analyze_judge_results.py --verify-freeze \
  --output results/private/phase3_freeze_verification.json
```

This checks the pinned artifact hashes in addition to the existing analysis, without any API
calls. The original standard scores and corrected relevancy scores are retained in separate
snapshots. Use corrected Answer Relevancy for reporting; preserve the original comparison.
The two judges remain separate, with conditional unanswerable scores reported separately.
No further Ragas evaluation live evaluation is warranted. Black-box system evaluation uses the frozen baseline and shares
the target request budget; Comprehensive analysis retains subgroup, duplicate-context and coverage analysis.

The pre-Phase-4 canonical loader reproduces the approved answerable means from full-precision
records and emits 1,113 rows: 1,000 standard grid rows (including 88 explicit N/A rows), 93
primary Direct Response Relevancy rows, and 20 structured-abstention rows. Applicable counts remain
559 primary and 466 secondary. No judge/configuration aggregation is introduced.
