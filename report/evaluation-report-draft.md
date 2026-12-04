# AI Engineering IC00BD87-3002 Assignment 2: Evaluation report

System under test: LiteratureExplorer RAG endpoint (XYZ Inc.)

Student name: [confirm before submission]  
Student ID: [student to provide]  
Code and data: AI-Engineering-Assignment-2.zip (planned filename)

## 1. Evaluation approach

LiteratureExplorer was evaluated as a black box, testing both retrieval and generated answers before UI development. The system uses Titan Text Embeddings v2 and Amazon Nova Lite v1:0. I constructed a source-based benchmark of 100 questions from 40 selected scientific papers across 28 categories: 20 conceptual, 25 paper-specific, 20 comparative, 15 multi-hop, 10 numerical/technical and 10 unanswerable. Difficulty was distributed as 30 easy, 40 medium and 30 hard. AI-assisted question generation and validation used source/page evidence and structured reference claims; numerical evidence underwent PDF review. The frozen set retained 98 automated validation passes and two documented source-reviewed structured-output exceptions. Unanswerable items have expected response strategies rather than invented references. The dataset was frozen before target testing.

| Approach | What it checks and why | How |
| --- | --- | --- |
| Context precision and recall | Relevant, well-ranked passages and coverage of reference claims | Ragas reference-based precision/recall on independent retrieval contexts |
| Faithfulness | Whether answer claims are supported by exposed context | Ragas on generation-associated contexts |
| Answer relevancy and factual correctness | Whether the response addresses the question and matches reference facts | Ragas corrected Answer Relevancy (strictness 3), Factual Correctness F1 |
| Abstention | Appropriate handling of insufficient evidence or false premises | Separate structured expected-behavior checks on 10 questions |
| System tests | Integration, response time, source coverage and robustness | Both API routes; baseline, invalid inputs, document probes, repeated, paraphrased, translated and source-explicit queries |

Ragas 0.4.4 used GPT OSS 120B as primary judge and Gemma4 26B MoE as secondary judge, with Lehmus AI embeddings for answer relevancy. Main metric summaries use the same 90 answerable questions per judge; unanswerable and conditional explanation scores are separate. Fixed calibration cases and paired judge scores assess evaluator reliability. The baseline contains 100 responses from each route. In total, 645 target attempts include baseline (200), functionality (25), retrievability (120), repeats (120), paraphrases (60), translations (80) and explicit-source queries (40). Responses and evaluation outputs were cached.

## 2. Findings

**Answer quality.** Both judges identify factual correctness as the weakest of the five standard metrics. Grounded or relevant responses are not necessarily complete or correct.

| Mean Ragas score (n=90 each) | Primary | Secondary |
| --- | ---: | ---: |
| Context precision | 0.648 | 0.531 |
| Context recall | 0.652 | 0.671 |
| Faithfulness | 0.729 | 0.816 |
| Answer relevancy | 0.749 | 0.724 |
| Factual correctness | 0.417 | 0.512 |

| Question type | n | Primary correctness | Secondary correctness |
| --- | ---: | ---: | ---: |
| Conceptual | 20 | 0.486 | 0.644 |
| Paper-specific | 25 | 0.600 | 0.646 |
| Comparative | 20 | 0.178 | 0.306 |
| Multi-hop | 15 | 0.355 | 0.449 |
| Numerical/technical | 10 | 0.391 | 0.420 |

Comparative questions are particularly weak. A post-hoc numerical field check found all requested fields matched for only 3/10 questions, some for 4/10 and none for 3/10; 12/90 answerable questions received bare abstentions. In Q-058, asking about Copilot and AGENTS.md file sizes and styles, the answer gave 287 instead of the reference 142 lines for AGENTS.md and omitted a complete style comparison. Naming the source or paraphrasing recovered 142 but not the full style comparison.

**Retrieval.** Each route retrieved at least one expected paper for 83/90 questions and all expected papers for 71/90 (MRR 0.881). Primary correctness averaged 0.452 for source hits (n=83) versus 0 for misses (n=7); this association is not causal. Three of the 40 selected papers were never observed across 120 targeted probes, not proof of missing index entries. In Q-033, asking how Deliberate Lab mitigated faster agents dominating a conversation, the expected paper appeared but none of five exposed chunks contained literal words-per-minute or typing-delay terms. The answer was "I don't know." rather than the reference's configurable WPM setting. This suggests a passage-coverage gap, not proof of semantic absence.

**System behavior.** All 200 baseline requests succeeded. For 100 requests per route, generation median latency was 1.025 s (Q1–Q3: 0.781–1.327; p95 2.142), retrieval 0.334 s (0.293–0.370; p95 0.422). These are historical observations, not a production SLA. Of 24 functionality cases, six returned HTTP 502: spaces, tabs and newlines on both routes; empty strings returned 400. This indicates inconsistent input-error handling. Exact answer matches occurred in 44/90 repeated pairs and 5/30 paraphrased pairs (token Jaccard 0.900 and 0.502). For 18 matched answerable questions, Finnish and Persian expected-source hits dropped to 12 and 13 from English's 18; only 13/20 and 14/20 responses used the requested languages. Source naming improved any-source hits from 18/20 to 19/20. In Q-053, the multi-agent coordination-overhead comparison, paraphrasing recovered both expected papers and a substantive comparison from a baseline abstention; Persian retrieved neither and discussed unrelated SKILLSBENCH material.

**Evaluator reliability and limits.** Factual correctness judge correlation was 0.809 (Pearson), but mean absolute difference was 0.140 (n=90). In Q-085, VOYAGER's three speed-up factors (15.3×, 8.5×, 6.4×) matched the reference, although the answer omitted the prompting-iteration unit; judges scored it 0 and 0.86. Such disagreement calls for evidence-based adjudication. Structured abstention passed 8/10 and 10/10 respectively. Primary calibration met 12/12 expectations and secondary 15/16 on different synthetic suites. Scores are not accuracy percentages or human judgments. The fixed, purposive benchmark and small subgroups limit generalization; observed source matches do not prove claim support, and lexical overlap is not semantic accuracy. No internal index or logs, human user evaluation or load test was available. The cases illustrate problems, not their prevalence or verified internal causes.

## 3. Final verdict and areas to improve

LiteratureExplorer is suitable for a guarded UI prototype, not unrestricted factual production use. Ordinary API requests succeeded with encouraging observed latency, but incomplete or incorrect answers, retrieval gaps, language sensitivity and invalid-input failures make unconditional release premature. The prototype should expose evidence, uncertainty and a clear no-answer state.

| Priority | Improvement | How to check |
| --- | --- | --- |
| P0 | Trim and validate blank input; return controlled client errors | Repeat empty/space/tab/newline tests on both routes; documented 4xx without retries |
| P0 | Verify numerical claims, units, completeness and abstention | Predeclare field-level checks on held-out numerical/comparative questions |
| P1 | Improve document recall, passage coverage, deduplication and reranking | Repeat targeted probes and claim-level context recall checks, including unobserved papers |
| P1 | Improve multilingual query normalization and response language | Matched multilingual tests for source recall, language and semantic correctness |
| P1 | Add source attribution, clarification and uncertainty display | Verify ambiguous/unanswerable requests and source links; assess UI separately |
| P2 | Improve judge calibration and adjudication | Independently review high-disagreement cases and extend fixed calibration |

## Use of AI tools

ChatGPT assisted with evaluation planning, code development, result analysis and drafting this report; Lehmus AI models assisted with question generation, validation and Ragas evaluation. [Student to confirm or amend this statement before submission.]
