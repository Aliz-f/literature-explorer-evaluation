# Evaluation plan — baseline phases 1–3 executed

The six phases below describe the agreed workflow. Phases 1 and 2 are frozen; the full primary and secondary Phase 3 baseline and offline integrity audit are complete. The corrected sampling sensitivity and complementary secondary calibration are complete; Phase 3 is approved and pinned in docs/phase3-freeze.json. Phase 4 onward is planned, not executed. See the Phase 3 review for measured results.

## 1. Create a test dataset

The approved Phase 1.5 design fixes 100 planned slots: conceptual 20, paper-specific 25,
comparative 20, multi-hop 15, numerical/technical 10, and unanswerable 10, with 30 easy, 40 medium,
and 30 hard. Exactly 90 slots are planned answerable. The blueprint targets every frozen selected
document and represented category, including at least ten cross-document comparative and eight
cross-document multi-hop specifications. These are proposed specifications rather than generated
questions: wording, evidence passages, structured reference claims, and reference answers are
deferred to generation and validation.

Generate questions independently of target-system behavior. Verify each essential claim against
the original PDF; retain stable document, hash, catalog, and page provenance; deduplicate; and freeze
the final set before endpoint testing. Numerical/table/formula evidence requires original-PDF
inspection. Comparative results require compatible datasets, metrics, and conditions. Multi-hop
items require multiple independent evidence passages. The supported-only identities for PDFs 029,
172, and 179 require source-title corroboration before associated items are accepted.

Unanswerable specifications require later full-corpus checks: failure to find information in the
selected sample does not establish absence. Do not invent references to make metrics computable.
Record expected abstention, qualification, contradiction, or premise correction separately.
Preserve infeasible quotas or relationships as review findings rather than silently changing the
design.

## 2. Send questions to the RAG system

Inspect response schemas using a small pilot. Build a reusable client with bounded delayed retries, timeout handling, concurrency 2, a persistent global request counter, and per-request caching. Store responses, status, elapsed time, question ID, route, trial ID, timestamps and errors. Keep secrets out of logs. Determine whether generation returns its actual context; otherwise use retrieval-only chunks explicitly as a proxy for grounding evaluation.

## 3. Evaluate the outputs using Ragas

Candidate metrics: reference-based context precision, context recall, faithfulness, response relevancy, factual correctness (F1). Check requirements and compatibility of the installed Ragas version and Lehmus models before selecting final metrics. Use GPT OSS 120B as the predefined primary judge and Gemma4 26B MoE as the secondary judge on all 100 frozen questions (expanded from the original subset proposal). Use the supplied embedding model only where required and respect its input limit. Calibrate judges with controlled cases, compare all applicable paired scores, cache judge calls and record failed or undefined scores. The final corrective check uses distinct resumable reverse-generation cache slots for Answer Relevancy, retains the original scores, and documents remaining limitations. Evaluate abstention separately where reference-based metrics do not apply. Pin and record dependencies and run settings.

## 4. Test the overall system

Candidate tests: API functionality and schema, latency (both routes), error handling and input validation, sampled document retrievability, repeated-question consistency, paraphrase robustness, multi-hop and numerical accuracy, citation attribution if exposed, hallucinations and appropriate abstention, multilingual robustness, and benign task-boundary probes if relevant to the intended product. Do not stress test or perform invasive security testing. Define expected behaviour, document any assumptions and record raw results. Reuse evidence from phase 2 where possible.

## 5. Analyze the results

Aggregate scores by question type and difficulty with sample sizes and missing-score counts. Analyze latency median/spread/tails, document hit rates, consistency, paraphrase robustness and judge disagreement. Review representative concrete failures, including misleading metric scores. Distinguish observed behaviour from suspected retrieval, indexing or generation causes. Discuss uncertainty, sampling limitations and judge limitations. Produce prioritized recommendations supported by evidence and suggest verification tests.

## 6. Write a report and prepare submission

Use the supplied template with Evaluation approach, Findings, Final verdict and areas to improve, plus AI-use declaration. Target two pages excluding optional appendix. Include complete reproducible code, README, test set and shareable raw responses. Audit secrets and publication rights before making the repository public or packaging a ZIP.

## Provisional endpoint request budget

| Purpose | Requests reserved |
| --- | ---: |
| 100 questions, two routes | 200 |
| 10 questions, two additional trials, two routes | 40 |
| Additional system and paraphrase tests | 30 |
| Pilot, development and retry allowance | 50 |
| Total initial estimate | 320 |

All actual endpoint attempts will count, including errors and retries. This is a planning estimate, not a measured total. Maintain a conservative hard stop below 1,000; judge and embedding requests are separate.
