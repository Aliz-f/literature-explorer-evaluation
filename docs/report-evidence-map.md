# Report evidence map — Phase 6.1

Frozen baseline: `c251051a61f30b0d751d227f9979b9fce4c6aa3d`. All values below are from approved Phase 1–5 records; no new experiments. Rounded report numbers retain the exact denominators. The private evidence paths below are for review, not instructions to publish archives.

## Approach

| Claim / report use | Evidence | Interpretation guard |
| --- | --- | --- |
| 100 questions: 20 conceptual, 25 paper-specific, 20 comparative, 15 multi-hop, 10 numerical, 10 unanswerable; 30/40/30 difficulty; 40 papers, 28 categories; 270 essential claims | [Dataset finalization](dataset-finalization.md), [Phase 1.8 manifest](../review/phase1.8/manifest.json) | Fixed purposive benchmark, not representative of all users or papers |
| Source-based references, 16 numerical PDF review records, 98 automated passes and two structured-output exceptions Q-092/Q-096 | [Dataset finalization](dataset-finalization.md), [Dataset validation](dataset-validation.md) | AI-assisted checks, not independent human grading; unanswerable reference null |
| Ragas 0.4.4; precision/recall use independent retrieval, faithfulness generation-associated context, relevancy question/answer, factual correctness F1 response/reference; corrected reverse generation | [Ragas methodology](ragas-evaluation.md), [Phase 3 review](phase3-review.md) | Exclude unanswerable from main averages, assess expected abstention separately; no inference of hidden contexts |
| Primary GPT OSS 120B, secondary Gemma4 26B MoE; Lehmus embeddings for relevancy | [Evaluation plan](evaluation-plan.md), [Ragas methodology](ragas-evaluation.md) | Judges are evaluators, not target models or ground truth |
| 645 attempts: 200 baseline +25 functionality +120 targeted retrieval +120 repeats +60 paraphrase +80 language +40 explicit-source | [Phase 4 closure](phase4-closure.md), [Phase 5 closure](phase5-closure.md) | Includes retry; do not treat as 645 independent questions |

## Findings

| Claim | Exact evidence / record | Interpretation |
| --- | --- | --- |
| Overall means primary/secondary: precision .6475/.5314, recall .6519/.6705, faithfulness .7292/.8155, corrected relevancy .7487/.7236, correctness .4167/.5120 | [overall metric rows](../review/phase5.2.4/phase5_metric_overall.jsonl), answerable n=90 per metric/judge | Scores, not accuracy; no composite |
| Correctness by type (primary/secondary): conceptual .486/.644 n20; paper-specific .600/.646 n25; comparative .1775/.306 n20; multi-hop .3547/.4487 n15; numerical .391/.420 n10 | [subgroup rows](../review/phase5.2.4/phase5_metric_subgroups.jsonl) | Different type/difficulty composition; no population inference |
| 83/90 any-source, 71/90 all-source, MRR .880926 each route; 98/100 identical ordered context arrays | [system analysis](../review/phase5.5.8/phase5_system_analysis.json), baseline.generation/retrieval.source and identical_ordered_context_pairs | Filename identity not claim relevance |
| Primary correctness .451807 vs 0; secondary .551205 vs .047143 for source hit n83 vs miss n7 | system analysis, associations.primary/secondary | Observational association; small miss group |
| 37/40 distinct observed, 107/120 probe hits, 37/40 title, 36/40 metadata, 34/40 topic | system analysis, retrievability | Unobserved does not mean unindexed |
| 200/200 successful baseline; generation median 1.024691 s, Q1 .781114, Q3 1.326826, p95 2.141813; retrieval median .334471, Q1 .292709, Q3 .369573, p95 .422495 | system analysis, baseline.generation/retrieval.latency_seconds (n=100 each) | Historical request latency, no load experiment/SLA |
| 16 HTTP200, 2 HTTP400, 6 HTTP502 in 24 cases/25 attempts | system analysis, functionality; F-whitespace in selected cases | Blank handling, not general failure probability |
| Repeats 44/90 exact answer matches, token Jaccard .8996; paraphrases 5/30, .5020; Finnish/Persian source hits 12/18, 13/18 vs English 18/18; language compliance 13/20 and 14/20; source naming any-source 18→19/20, all-source 15→16/20 | system analysis, robustness and language_inspection; [integrated review](phase5-results-review.md) | Paired observations not independent; lexical similarity not semantic accuracy |
| Numerical fields all/some/none 3/4/3 of 10; 12/90 bare abstentions | system analysis, frozen_supplementary_audit | Post-hoc diagnostic, not replacement metric |
| Factual correctness Pearson .8091, MAE .1402, n90; abstention 8/10 vs 10/10; calibration 12/12 primary and 15/16 secondary | [judge agreement rows](../review/phase5.2.4/phase5_judge_agreement.jsonl), [integrated review](phase5-results-review.md) | Distinct calibration suites, not judge ranking; agreement not validity |

## Selected examples (exact archived case IDs)

All examples trace to [selected failure cases](../review/phase5.5.8/phase5_failure_cases.jsonl), including question, reference, observed answer, contexts and raw-response record references.

| Case | Evidence | Guard |
| --- | --- | --- |
| Q-033 | Deliberate Lab faster-agent question; reference WPM/typing delays; response "I don't know." despite expected paper; five chunks lack literal WPM/typing-delay terms | Possible passage coverage gap, not proof semantic evidence absent |
| Q-053 | Multi-agent overhead comparison; baseline abstains with one expected source, paraphrase returns both and substantive comparison, Persian unrelated SKILLSBENCH | Does not establish full reference completeness or causal effect |
| Q-058 | Copilot vs AGENTS.md lines and style: reference 310 vs 142; baseline 310 vs 287 and incomplete style comparison; source naming/paraphrase recover 142 | Observed factual mismatch, internal cause unknown |
| Q-085 | VOYAGER factors 15.3×, 8.5×, 6.4× match, prompting-iteration unit omitted; correctness 0 vs .86 | Possible misleading score; not independently adjudicated |
| F-whitespace | Spaces, tabs, newlines 502 on both routes; empty strings 400 | Observable validation mapping problem, implementation unknown |
| Q-093 (appendix candidate) | Bare abstention matches literal expected action; structured scores 0 vs 1 | No adjudication |

## Verdict and recommendations

[Readiness record](../review/phase5.5.8/phase5_readiness.json) is authoritative for the conditional prototype verdict and six ordered recommendations, each with linked case IDs and future checks. Report compresses actions but preserves priority and check. No fix is claimed implemented and no numerical production threshold was provided.

## Verification and limits

[Phase 5 closure](phase5-closure.md) and [integrated review](phase5-results-review.md) document 302 passing tests, archive integrity and offline analysis. Latest Phase 5 run 47299547234 passed at the baseline commit. Report drafting is not new validation, human scoring or live testing. The private source instructions/template were examined in chat but intentionally excluded from Git. Actual page count, figures, student identity, AI declaration confirmation, confidentiality and clean submission-package execution remain gates for later phases.
