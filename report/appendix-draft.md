# Appendix — LiteratureExplorer evaluation

Working appendix for the report. Numbers reuse the frozen Phase 5 evidence; no new experiments.
The main report remains separate and follows the original three headings. Figures are generated
from the pinned Phase 5 chart data; filenames below refer to the selected report/figures files in
the submission staging directory. Final placement and visual review remain Phase 6.7 gates.

## A. Benchmark and metric scope

| Question type | Count | Main Ragas denominator |
| --- | ---: | ---: |
| Conceptual | 20 | 20 |
| Paper-specific | 25 | 25 |
| Comparative | 20 | 20 |
| Multi-hop | 15 | 15 |
| Numerical/technical | 10 | 10 |
| Unanswerable | 10 | Separate assessment |
| Total | 100 | 90 |

Difficulty counts 30 easy, 40 medium, 30 hard; answerable counts 25/38/27. Forty selected papers,
28 categories and 270 essential reference claims. Ten cross-document comparisons and eight
cross-document multi-hop questions. The frozen dataset includes 98 automated validation passes
and two source-reviewed structured-output exceptions (Q-092/Q-096), not human adjudication.
Sixteen numerical PDF-review records are retained. The final test set, reference evidence and
actual experiment inputs accompany the package.

## B. Output quality and question-type differences

| Metric (n=90 per judge) | GPT OSS 120B | Gemma4 26B MoE |
| --- | ---: | ---: |
| Context precision | .6475 | .5314 |
| Context recall | .6519 | .6705 |
| Faithfulness | .7292 | .8155 |
| Corrected answer relevancy | .7487 | .7236 |
| Factual correctness F1 | .4167 | .5120 |

Figure A1 — `01_overall_metrics.png`: mean scores and exploratory conditional bootstrap
intervals. These are descriptive resamples of the fixed benchmark, not population confidence
guarantees or percentages of correct answers.

| Question type | n | Primary factual correctness | Secondary |
| --- | ---: | ---: | ---: |
| Conceptual | 20 | .4860 | .6440 |
| Paper-specific | 25 | .6000 | .6460 |
| Comparative | 20 | .1775 | .3060 |
| Multi-hop | 15 | .3547 | .4487 |
| Numerical/technical | 10 | .3910 | .4200 |

Easy/medium/hard factual correctness: primary .4744/.3803/.4144; secondary
.5304/.4826/.5363. Type and difficulty overlap; do not infer an independent difficulty effect.
Figure A2 — `03_subgroup_heatmaps.png`: all five metrics by type and difficulty, both judges.
Full descriptive statistics, distributions and individual scores are included as machine-readable
evidence in the package.

## C. Judge agreement and calibration

| Metric | Pearson | Spearman | Mean absolute difference |
| --- | ---: | ---: | ---: |
| Precision | .6252 | .6599 | .2137 |
| Recall | .9265 | .9013 | .0594 |
| Faithfulness | .7001 | .6046 | .1323 |
| Relevancy | .8826 | .7571 | .0585 |
| Correctness | .8091 | .7761 | .1402 |

Each pairwise comparison uses 90 answerable questions. Structured abstention passes 8/10
(primary) and 10/10 (secondary); observed agreement 80%, kappa 0 because the secondary uses
only one category. Different synthetic calibration suites met 12/12 and 15/16 fixed expectations;
not a ranking of the judges. Corrected reverse generation used distinct requests, not guaranteed
independent samples. Figure A3 — `06_judge_agreement.png`: judge disagreement across metrics.
Q-085 and Q-093 (section G) illustrate the need for review, not independently established judge errors.

## D. Retrieval and responsiveness

| Indicator | Result |
| --- | --- |
| Any / all expected papers (each route) | 83/90; 71/90 |
| Mean reciprocal rank | .8809 |
| Identical ordered normalized contexts | 98/100 |
| Targeted probes | 107/120 expected-paper hits |
| Distinct papers observed | 37/40 |
| Title / metadata / topic hits | 37/40; 36/40; 34/40 |
| Primary correctness, source hit / miss | .4518 (n83) / .0000 (n7) |
| Secondary correctness, source hit / miss | .5512 (n83) / .0471 (n7) |

Source identifiers do not measure semantic passage relevance. Observed associations do not
establish causality; unobserved papers may still be indexed.

| Latency (seconds, n=100 per route) | Generation | Retrieval |
| --- | ---: | ---: |
| Mean | 1.129 | .366 |
| Median | 1.025 | .334 |
| Q1 | .781 | .293 |
| Q3 | 1.327 | .370 |
| p95 | 2.142 | .422 |
| Maximum | 2.591 | 1.979 |

Figure A4 — `07_observed_latency.png`: measured baseline request latencies, not controlled load
testing or an SLA. All 200 baseline responses succeeded; the two routes have different purposes.

## E. Functionality and robustness

| Test | Result |
| --- | --- |
| Functionality | 24 cases, 25 attempts; HTTP 200: 16, 400: 2, 502: 6 |
| Repeat generation | 44/90 exact answer matches; mean token Jaccard .8996 |
| Repeat context | Mean context-text Jaccard 1.0000 |
| Paraphrase generation | 5/30 exact matches; mean token Jaccard .5020 |
| Paraphrase context | Mean context-text Jaccard .6738 |
| Paraphrase expected source | Any 23/27 unchanged; all 19 to 20/27 |
| Finnish | 12/18 expected source vs English 18/18; language 13/20 |
| Persian | 13/18 expected source vs English 18/18; language 14/20 |
| Explicit source naming | Any 18 to 19/20; all 15 to 16/20; MRR .90 to .95 |

Figure A5 — `08_expected_source_robustness.png`: paired expected-source outcomes by experiment.
Repeat pairs overlap; lexical similarity is not semantic correctness; language compliance was
AI-assisted inspection. No multilingual semantic accuracy claim is made.

## F. Diagnostic outcomes and accounting

Numerical fields matched all/some/none for 3/4/3 of ten questions; 12 of 90 answerable responses
are bare abstentions. Figure A6 — `10_failure_diagnostics.png`: separate denominators for HTTP
status, numerical field audit, bare abstention and document-targeted retrieval. These are
post-hoc diagnostics, not replacement Ragas scores or pooled error rates.

| Experiment | Historical target attempts |
| --- | ---: |
| Baseline | 200 |
| Functionality | 25 |
| Document probes | 120 |
| Repeats | 120 |
| Paraphrases | 60 |
| Multilingual | 80 |
| Explicit source | 40 |
| Total | 645 |

## G. Evidence-linked examples

Full questions, references, observed responses and exposed chunks are retained in
`results/evidence/phase5_failure_cases.jsonl`, with raw record IDs and source archive paths.
These purposively selected cases illustrate issues and improvements; not frequency estimates.

| Case | Expected / observed | Interpretation |
| --- | --- | --- |
| Q-020 | Finnish and Persian versions miss expected paper and abstain | Language sensitivity |
| Q-033 | Faster agents: configurable WPM setting; actual "I don't know." even with expected paper | Five chunks lack literal WPM/typing-delay terms; possible passage gap |
| Q-053 | Multi-agent overhead comparison; baseline abstains, paraphrase returns both expected papers, Persian unrelated SKILLSBENCH | Query sensitivity; paraphrase completeness not established |
| Q-058 | Copilot/AGENTS.md 310/142 lines; actual 310/287 and incomplete style comparison; source naming recovers 142 | Numeric and completeness weakness |
| Q-082 | Source naming retrieves paper; requested literal counts absent in exposed chunks and omitted in answer | Possible passage coverage gap |
| Q-083 | Expected paper absent; abstention persists across baseline, paraphrase and source naming | Retrieval investigation needed |
| Q-084 | Paraphrase recovers 1/N split; baseline omits; Persian different mechanism | Wording and language sensitivity |
| Q-085 | VOYAGER factors 15.3×, 8.5×, 6.4× match; prompting-iteration unit omitted; judge scores 0/.86 | Disagreement requires adjudication |
| Q-087 | Baseline wrong count/percentage; paraphrase corrects percentages but repeats total count | Partial numerical recovery |
| Q-090 | Source naming exposes six dimensions and recovers requested fields; baseline exposes and answers five | Passage coverage sensitivity |
| Q-093 | "I don't know." matches literal expected action; structured verdicts 0/1 | Abstention rubric disagreement |
| F-whitespace | Spaces/tabs/newlines 502 on both routes, empty strings 400 | Inconsistent validation mapping |
| F-011 | Ambiguous query produces unsupported Sony-headphone referent before abstention | Clarification needed |

## H. Limitations and future verification

Black-box evidence cannot establish hidden retrieval/generation internals or causality. No
human evaluation, internal logs, controlled load testing or independent production certification.
The benchmark is non-probability, small subgroups and overlapping paired cohorts limit
generalization. Judge scores are not ground-truth accuracy. Source matches and literal
term checks cannot establish semantic support or absence; examples are not prevalence estimates.
The six proposed improvements in the report should be tested on predeclared matched and
held-out cases before wider deployment.
