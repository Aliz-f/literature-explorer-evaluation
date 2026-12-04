# Phase 5 — Integrated results review

**Status:** Phase 5.1–5.8 complete; all three Phase 5 archives independently integrity-checked.
Key findings match the archived evidence at `239589c`. The [successful clean-checkout run 47298891964](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47298891964) at `0074e97` passed all
302 tests, Ruff, all review snapshot checks and fresh Phase 5 export comparisons. Local report
figures must still be verified and inspected separately before use. See the [closure record](phase5-closure.md).
This is a private analytical review, not the final course report. All results reuse frozen
evidence; cumulative target attempts 645.

## Overall answer quality

| Standard metric (90 answerable questions per judge) | Primary | Secondary |
| --- | ---: | ---: |
| Context precision | 0.6475 | 0.5314 |
| Context recall | 0.6519 | 0.6705 |
| Faithfulness | 0.7292 | 0.8155 |
| Answer relevancy (corrected) | 0.7487 | 0.7236 |
| Factual correctness | 0.4167 | 0.5120 |

Both judges agree that factual correctness is the weakest standard metric, despite stronger
faithfulness and relevancy. Being grounded in returned passages or relevant to the question does
not guarantee complete, correct claims. These are metric scores, not answer accuracy percentages.
The five metrics use different definitions and are not averaged into a single readiness score.

Factual correctness by question type:

| Type | n | Primary | Secondary |
| --- | ---: | ---: | ---: |
| Conceptual | 20 | 0.4860 | 0.6440 |
| Paper-specific | 25 | 0.6000 | 0.6460 |
| Comparative | 20 | 0.1775 | 0.3060 |
| Multi-hop | 15 | 0.3547 | 0.4487 |
| Numerical/technical | 10 | 0.3910 | 0.4200 |

Comparative questions are the lowest-scoring type under both judges. Paper-specific questions
perform better, consistent with the importance of finding relevant source-specific evidence.
Difficulty is not monotonic: easy/medium/hard means are 0.4744/0.3803/0.4144 (primary) and
0.5304/0.4826/0.5363 (secondary), with n=25/38/27 answerable questions. The type and difficulty
distributions are unequal; do not infer a difficulty effect independent of question type.

## Retrieval and answer quality

Both endpoints returned 100/100 successful baseline responses. Each exposes 500 chunks, with
five duplicate-text excess chunks. The ordered normalized context arrays agree for 98/100
questions. Per endpoint, 83/90 answerable questions hit at least one expected paper, 71/90 hit all,
and MRR is 0.8809. Seven baseline questions have no expected-source hit. In 120 document-targeted
probes, filename/title queries hit 37/40, metadata 36/40 and topic queries 34/40; combined MRR
0.8653, 107/120 hits and 37/40 distinct expected papers observed. Three papers were not observed
under these strategies; this is not evidence that they are unindexed.

| Generation source group | n | Primary factual correctness | Secondary factual correctness |
| --- | ---: | ---: | ---: |
| At least one expected source | 83 | 0.4518 | 0.5512 |
| No expected source | 7 | 0.0000 | 0.0471 |

Within-judge Pearson association of context recall and factual correctness is 0.6861 and 0.7691;
Spearman 0.6476 and 0.7024. These descriptive associations do not isolate causal effects, and
source identifiers alone do not measure relevance of the retrieved passages. The no-hit group
is small and may differ in other ways.

## System behavior and robustness

| Area | Finding |
| --- | --- |
| Functionality | 12 inputs, 24 endpoint cases, 25 attempts; 16 HTTP 200, two 400, six 502 |
| Baseline latency | Mean generation 1.129 s, retrieval 0.366 s; p95 2.142 s and 0.422 s |
| Ordinary consistency | 44/90 exact generation answer matches; mean token Jaccard 0.8996, context-text Jaccard 1.0000 |
| Paraphrases | 5/30 exact answer matches; token Jaccard 0.5020, context-text Jaccard 0.6738 |
| Paraphrase source retrieval | 23/27 any-source hits unchanged; all-source hits 19 to 20 of 27 |
| Finnish | 18 matched answerable English queries hit 18/18; Finnish 12/18, MRR 0.6296 |
| Persian | Same English baseline; Persian 13/18, MRR 0.6852 |
| Source explicit | Any-source hits 18 to 19 of 20; all-source hits 15 to 16; MRR 0.90 to 0.95 |

The multilingual and source-explicit source counts above are identical for both routes. The prior
AI-assisted language review found Finnish 13/20 and Persian 14/20 responses in the requested
language; the remaining responses were English. Multilingual lexical similarity is not a valid
semantic comparison. Ordinary repeats are three pairs per question, not 90 independent questions.
The paraphrase cohort uses one variant per question. Observed timings are request-level and
collected historically, not controlled latency experiments or a production SLA.

## Failures and counterexamples

The frozen post-hoc numerical field audit finds all fields matched for 3/10, some for 4/10,
none for 3/10. Twelve of 90 answerable baseline responses are bare abstentions. These diagnostic
categories are not replacement Ragas scores. The new selected-case evidence retains reference
answers, exact answer text, source diagnostics and raw record links; literal checks of exposed
chunks support the selected passage-coverage findings.

| Case | Observation and interpretation |
| --- | --- |
| F-whitespace | Spaces, tabs and newlines return 502 on both routes; empty strings 400. Controlled validation is needed. |
| F-011 | Ambiguous request produces an unsupported Sony-headphone referent before abstaining. |
| Q-020 | Both translations miss the expected paper and abstain. |
| Q-033 | Correct document is retrieved, but exposed chunks lack literal WPM/words-per-minute/typing-delay terms and the answer abstains. |
| Q-053 | Paraphrase retrieves both expected papers and supplies a substantive comparison; Persian returns unrelated SKILLSBENCH material. |
| Q-058 | Baseline 287 lines versus reference 142; paraphrase/source naming correct length but leave style incomplete. |
| Q-082 | Source naming retrieves the expected paper; exposed chunks lack literal requested counts, and the answer still omits them. |
| Q-083 | Expected document absent and abstention persists across baseline, paraphrase and source-named queries. |
| Q-084 | Paraphrase supplies the rudimentary 1/N split; baseline does not; Persian discusses a different mechanism. |
| Q-085 | Three reference figures match but factual correctness 0 versus 0.86; measurement-unit detail omitted. |
| Q-087 | Baseline wrong count/percentage for irrelevant responses; paraphrase corrects percentages but repeats total count for each category. |
| Q-090 | Source naming exposes six dimensions and the answer recovers all requested fields; baseline exposed five-dimension wording and answers five. |
| Q-093 | Bare abstention is consistent with the literal expected action, yet structured judge verdicts differ. |

These 13 purposively selected studies include improvements and appropriate abstention as well
as failures; labels overlap and are not frequency estimates. Neither literal absence nor a
correct source filename proves absence/presence of all relevant semantic evidence. No new human
grading or unsupported internal root-cause claims are introduced.

## Judge reliability

Matched Pearson/Spearman/MAE for 90 answerable questions per standard metric:
precision .6252/.6599/.2137, recall .9265/.9013/.0594, faithfulness .7001/.6046/.1323,
corrected relevancy .8826/.7571/.0585, factual correctness .8091/.7761/.1402. Primary structured
abstention passes 8/10 versus secondary 10/10; observed agreement 80%, kappa 0 because the
secondary gives only one category. The primary methodology calibration meets 12/12 fixed
expectations, the complementary secondary 15/16; these are different synthetic suites, not a
judge ranking. The secondary unsupported factual-correctness fixture scores 0.5. Corrected
Answer Relevancy uses distinct reverse requests, not guaranteed independent samples.
The selected Q-085 and Q-093 examples demonstrate why disagreement needs evidence-based review.

## UI readiness verdict

**Conditional guarded prototype only; not unrestricted factual production use.** The API is
functional on ordinary tested inputs and observed latency is encouraging. Material retrieval,
claim-completeness, numerical accuracy, input-validation and language-robustness weaknesses
prevent an unconditional readiness conclusion. UI prototyping can support source display,
explicit limitations, clarification and a no-answer state while system improvements are tested.

Priority order:
1. P0: trim/validate inputs and return controlled 4xx responses for blank variants.
2. P0: improve numerical verification, evidence-grounded completeness and abstention handling.
3. P1: investigate document recall, passage coverage, deduplication and retrieval/reranking.
4. P1: investigate multilingual query normalization and explicit response language.
5. P1: implement clear source attribution, ambiguity clarification and uncertainty display.
6. P2: strengthen evaluator calibration and independently adjudicate high-disagreement cases.

Each recommendation in the generated readiness artifact links to selected case IDs and a future
verification check. These are proposed actions, not implemented fixes. No strict release
threshold was supplied; the conclusion is a qualitative assessment of this fixed benchmark,
not a production certification, human UI evaluation or claim about unobserved internals.

## Provenance and reproducibility

- [Phase 5.1 archive](../review/phase5.1/manifest.json), manifest SHA-256
  `6ab856faba65991c7ccbbfdbd973258aa82a9a583748c583f93f9d806783e549`.
- [Phase 5.2–5.4 archive](../review/phase5.2.4/manifest.json), manifest SHA-256
  `6130446de50fbab09b8439386c6453002ed98931bca7bad78648ec13fb06891c`.
- [Phase 5.5–5.8 archive](../review/phase5.5.8/manifest.json), five reconstructed artifacts
  independently verified at commit `239589c` (all SHA-256 hashes and lengths matched).
- [Phase 4 closure](phase4-closure.md) and existing experiment review documents.
- [Phase 5 plan](phase5-plan.md) contains the final analysis, rendering and private export commands.
  The [closure record](phase5-closure.md) records the completed archive review and successful
  clean-checkout execution. No historical archive or score changed.
