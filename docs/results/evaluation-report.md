# Scientific evaluation report — LiteratureExplorer

## Abstract

This study evaluates a scientific-literature RAG system through its external API. A frozen
100-question benchmark, two Ragas judges and a suite of black-box experiments provide
a reproducible comparison of retrieval quality, answer quality and observable system behavior.
The 645 historical target attempts are cached; all analyses are reproducible without new
target or judge requests. The principal finding is weak factual correctness despite stronger
faithfulness and relevancy. Guarded UI prototyping is reasonable, but unrestricted factual
production use is premature.

## Study design and methodology

**System.** LiteratureExplorer uses Titan Text Embeddings v2 for retrieval and Amazon Nova
Lite v1:0 for generation. The independent retrieval route is `POST /v1/context`; generation
uses `POST /v1/chat/completions`. No internal index or hidden generation prompt was inspected.

**Corpus and benchmark.** The catalog has 183 rows and 182 unique identifiers; 183 PDF paths
represent 180 distinct byte contents. A duplicate identifier causes 91 catalog/PDF numbering
inconsistencies. Content hashes and source evidence, not numeric IDs alone, establish identity.
A deterministic seed-42 category-coverage sample selected 40 papers representing 28 categories.
The final dataset was frozen before target response collection: 100 questions, 30 easy / 40
medium / 30 hard; 20 conceptual, 25 paper-specific, 20 comparative, 15 multi-hop, 10 numerical
and 10 unanswerable. The reference set includes 270 essential claims, 16 numerical PDF review
records, 98 automated validation passes and two source-reviewed structured-output exceptions.
AI-assisted construction and validation use exact page evidence, documented limitations and
separate expected abstention strategies. The sample is purposive and not a population survey.

**Metrics and judges.** Ragas 0.4.4 uses reference-based Context Precision and Context Recall
on independent retrieval contexts; Faithfulness on generation-associated contexts; Answer
Relevancy on question/answer with three reverse-generation slots and evaluation embeddings;
Factual Correctness in F1 mode on response/reference claims. The target's own embedding
model is distinct from the evaluation embedding model. Primary judge GPT OSS 120B and
secondary Gemma4 26B MoE assess the same 90 answerable items. Unanswerable expected behavior
is separate; no invented reference. Direct relevancy, calibration and corrected reverse
generation retain separate provenance. See [Ragas methodology](../methodology/ragas-evaluation.md)
and [benchmark freeze](../methodology/benchmark-freeze.md).

**Black-box experiments.** Test protocols cover ordinary response success, latency and schema,
invalid inputs, targeted document probes, repeated requests, meaning-preserving paraphrases,
Finnish/Persian queries and explicit source naming. Cache identities include experiment, case,
trial, route and payload. The historical accounting below includes retries, not cache hits.

| Experiment | Target attempts |
| --- | ---: |
| Baseline | 200 |
| Functionality | 25 |
| Retrievability | 120 |
| Repeatability | 120 |
| Paraphrase | 60 |
| Multilingual | 80 |
| Explicit source | 40 |
| Total | 645 |

See the [experiment catalog](../experiments/README.md) for precise protocols and raw evidence.
The analyses use sample sizes, descriptive subgroup statistics, matched paired comparisons and
conditional bootstrap intervals; no arbitrary composite quality score or population inference.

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
| Baseline latency (n=100/route) | Median generation 1.025 s, retrieval 0.334 s; p95 2.142 s and 0.422 s |
| Ordinary consistency | 44/90 exact generation answer matches; mean token Jaccard 0.8996, context-text Jaccard 1.0000 |
| Paraphrases | 5/30 exact answer matches; token Jaccard 0.5020, context-text Jaccard 0.6738 |
| Paraphrase source retrieval | 23/27 any-source hits unchanged; all-source hits 19 to 20 of 27 |
| Finnish | 18 matched answerable English queries hit 18/18; Finnish 12/18, MRR 0.6296 |
| Persian | Same English baseline; Persian 13/18, MRR 0.6852 |
| Source explicit | Any-source hits 18 to 19 of 20; all-source hits 15 to 16; MRR 0.90 to 0.95 |

| Latency (seconds, n=100 per route) | Generation | Retrieval |
| --- | ---: | ---: |
| Mean | 1.129 | 0.366 |
| Median | 1.025 | 0.334 |
| Q1 | 0.781 | 0.293 |
| Q3 | 1.327 | 0.370 |
| p95 | 2.142 | 0.422 |
| Maximum | 2.591 | 1.979 |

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

## Recommended verification

| Priority | Improvement | Evidence-based acceptance check |
| --- | --- | --- |
| P0 | Blank-input validation | All blank variants return documented 4xx without retries |
| P0 | Numerical and claim completeness | Predeclared held-out exact field, unit and unsupported-claim checks |
| P1 | Document recall and reranking | Matched document and passage-level evidence tests, including unobserved papers |
| P1 | Language normalization | Matched multilingual retrieval, language compliance and semantic checks |
| P1 | Source attribution and clarification | Verify ambiguous/unanswerable requests and source links; assess prototype UI separately |
| P2 | Judge calibration | Independent claim-level adjudication of high-disagreement cases and expanded calibration |

## Provenance and reproducibility

The frozen results can be regenerated using the [offline reproduction guide](../guides/reproduce.md).
The [evidence catalog](../experiments/README.md) maps exact raw records and inputs to experiments.
The [integrity record](../provenance/analysis-verification.md) documents the approved archive
fingerprints and clean-checkout verification. Historical identifiers are mapped to descriptive archive directories.
No new target, judge or embedding requests were made in preparing the standalone documentation.
