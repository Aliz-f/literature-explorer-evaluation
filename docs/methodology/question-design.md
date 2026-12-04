# Question design — Question design

This phase freezes a reproducible blueprint for 100 future evaluation questions. It does not create question wording, reference answers, target responses, embeddings, or metric scores. The Document sampling sample remains frozen.

## Taxonomy and quotas

Each future item has exactly one primary type; overlapping properties use subtypes and reasoning metadata. Conceptual (20) covers source-grounded concepts and architectures; paper-specific (25) covers a clearly identified work; comparative (20) requires an explicit supported dimension; multi-hop (15) requires at least two independent evidence passages; numerical and technical (10) preserves values, units and conditions; unanswerable (10) tests abstention, qualification, or premise correction.

| Type | Easy | Medium | Hard | Total |
| --- | ---: | ---: | ---: | ---: |
| Conceptual | 10 | 8 | 2 | 20 |
| Paper-specific | 10 | 10 | 5 | 25 |
| Comparative | 0 | 10 | 10 | 20 |
| Multi-hop | 0 | 7 | 8 | 15 |
| Numerical and technical | 5 | 3 | 2 | 10 |
| Unanswerable | 5 | 2 | 3 | 10 |

Difficulty is determined before target testing. Easy uses one direct, clearly localized fact or explanation. Medium needs qualified interpretation, multiple details, or two reasonably local evidence passages. Hard needs synthesis across distant sections or papers, careful comparison, technical interpretation, or difficult answerability/premise analysis. Target-system success never changes difficulty.

## Deterministic allocation and coverage

`question-design-allocation-v1` expands the fixed type/difficulty matrix in declared order into IDs `QSPEC-001` through `QSPEC-100`. The 90 answerable slots rotate through the 40 selected document IDs. Comparative and multi-hop cross-document slots use deterministic relationships from shared categories, followed by the broad Applications family. This produces at least ten cross-document comparative and eight cross-document multi-hop plans. These are candidate relationships, not semantic proof: generation must reject artificial comparisons and incompatible experimental results.

Planned coverage targets all 40 selected documents and all 28 represented categories. A source may be primary or supporting, but a multi-source specification counts only once toward the 100-item quota. Coverage is reported as planned allocation and must not be described as validated final-dataset coverage. Page candidates are found from local extracted text with deterministic heading, keyword and numeric-token heuristics. Such candidates are preliminary; they do not prove semantic suitability or correct PDF reading order.

## Evidence and reference answers

Every answerable item must ultimately have concise, unambiguous, independently written reference text and structured essential claims. Each essential claim maps to one or more verified evidence records containing stable document ID, SHA-256, canonical relative PDF path, catalog reference, paper title, section, zero-based PDF page index, one-based physical page number, displayed label, passage, claim IDs, and verification status. Physical pages and displayed labels remain distinct.

Numerical claims retain exact value, unit, experimental conditions and an explicitly justified tolerance. Values from tables and formulas are checked in the original PDF. Comparative claims name the dimension and retain evidence for every approach; score comparisons require compatible datasets, metrics and conditions. Multi-hop items require at least two independent passages rather than merely long answers or multiple clauses.

Unanswerable items do not receive fabricated factual references. They instead record expected abstention, qualification, contradiction, or premise correction and the evidence for that classification. Absence from the selected 40 papers never establishes corpus-level absence; later validation checks the full available collection and leaves uncertainty unresolved where necessary.

The supported-only identities for PDFs 029, 172 and 179 remain unchanged. Any associated question or reference requires title and cited-source corroboration against the original PDF before acceptance.

## Metric applicability

Answerable items plan reference-based Context Precision, Context Recall, Faithfulness, Response Relevancy and Factual Correctness, subject to later Ragas/version verification. Planned-unanswerable items use response relevancy, faithfulness where contexts and claims permit it, and a separate abstention/unsupported-claim assessment. Reference-based metrics are marked not applicable when no valid factual reference exists; non-applicability is distinct from execution failure.

Ragas construction later maps `question` to `user_input`, validated `reference_answer` to `reference`, the observed LiteratureExplorer answer to `response`, and observed retrieval results to `retrieved_contexts`. Contexts returned by a separate retrieval-only endpoint may only proxy what the generation endpoint actually used; reports must state that limitation.

## Bias prevention and acceptance

A specification is accepted for generation only when it has a clear information target, non-leading wording plan, source assignment, feasible evidence requirement, type/difficulty fit, and no near-duplicate. Final questions must require corpus grounding rather than unrestricted general knowledge and avoid familiar-topic overrepresentation, triviality, ambiguity, subjective grading, disclosure of the answer, excessive single-paper dependence, target-performance cherry-picking, invented citations or numbers, and artificial comparison or multi-hop structure.

The test dataset is generated independently of LiteratureExplorer and frozen before target-system testing. No quota is silently weakened: infeasible evidence, coverage, or cross-document relationships are reported for independent review. Acceptance in Phases 1.6–1.7 requires original-source verification, structured claims, duplicate review, answerability validation, identity corroboration where flagged, and schema validity.

## Instructions for Question generation generation

Work slot by slot without changing the fixed primary type or difficulty quota. Inspect every assigned candidate page and neighboring original-PDF pages, then either establish suitable evidence or record the slot as infeasible for review. Write one clear, non-leading question whose answer depends on the assigned scientific source. Do not copy the information target as question wording, expose the expected answer, use target-system output, or fill a quota with a merely long or multi-clause prompt.

Draft essential reference claims before prose reference text. For each claim, capture exact passages and page provenance; independently compose the concise answer from those claims. Check numeric values, tables and formulas visually in the PDF. For comparisons, name one meaningful dimension and gather evidence for each approach; for multi-hop items, demonstrate why at least two independent passages are necessary. Search the complete local collection for planned-unanswerable cases and classify confirmed contradiction, out-of-scope, insufficient evidence, or unresolved uncertainty. Run duplicate and near-duplicate review across all generated items. Do not query LiteratureExplorer until the validated dataset has been frozen.

## Known limitations

Extracted-text headings and keywords can miss sections or misread tables, formulas and multi-column layouts. Shared categories suggest, but do not prove, meaningful cross-paper relationships. The design establishes planned coverage, not retrievability or endpoint indexing. Ten unanswerable slots remain deliberately unresolved pending full-corpus checks. Actual evidence passages, claim mappings, questions and references are deferred to Phases 1.6–1.7.
