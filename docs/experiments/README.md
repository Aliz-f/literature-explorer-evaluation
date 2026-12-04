# Experiment and evidence catalog

This is the navigation index for the completed empirical study. Use the readable export
described in the [reproduction guide](../guides/reproduce.md) to access complete, reconstructed
JSONL files. Original review manifests identify ordered file parts, byte counts and SHA-256
fingerprints. No live calls are required.

| Experiment | Actual cases / attempts | Protocol and results | Original archive | Readable export folder |
| --- | --- | --- | --- | --- |
| Baseline | 100 questions × 2 routes; 200 | [Collection](../methodology/response-collection.md); [report](../results/evaluation-report.md) | [Frozen responses](../../review/phase2.3/manifest.json) | experiments/baseline/ |
| Functionality | 12 inputs × 2 routes, 24 cases; 25 attempts | [Initial](functionality.md), [continuation](functionality-continuation.md), [combined review](functionality-review.md), [expansion](functionality-expansion.md), [expanded review](functionality-expansion-review.md) | [Initial](../../review/phase4.2.1/manifest.json), [continuation](../../review/phase4.2.2/manifest.json), [expansion](../../review/phase4.2.4/manifest.json) | experiments/functionality/{initial,continuation,expanded}/ |
| Document retrievability | 40 papers × 3 strategies; 120 | [Protocol](retrievability.md), [review](retrievability-review.md), [expansion](retrievability-expansion.md), [combined review](retrievability-expansion-review.md) | [Title](../../review/phase4.3/manifest.json), [metadata/topic](../../review/phase4.3.2/manifest.json) | experiments/retrievability/{filename-title,metadata-topic}/ |
| Repeatability | 30 questions, two fresh trials, two routes; 120 | [Protocol](consistency.md), [correction](consistency-correction.md), [expansion](consistency-expansion.md), [review](consistency-review.md) | [Initial](../../review/phase4.4.1/manifest.json), [corrected comparisons](../../review/phase4.4.2/manifest.json), [expanded](../../review/phase4.4.4/manifest.json) | experiments/repeatability/{initial,expanded}/ |
| Paraphrase | 30 questions × 2 routes; 60 | [Protocol](paraphrase.md), [review](paraphrase-review.md) | [Archive](../../review/phase4.5/manifest.json) | experiments/paraphrase/ |
| Multilingual | 20 questions × 2 languages × 2 routes; 80 | [Protocol](multilingual.md), [review](multilingual-review.md) | [Archive](../../review/phase4.6/manifest.json) | experiments/multilingual/ |
| Explicit source | 20 questions × 2 routes; 40 | [Protocol](source-explicit.md), [review](source-explicit-review.md) | [Archive](../../review/phase4.7/manifest.json) | experiments/source-explicit/ |

Total 645 historical target attempts including the single functionality retry.

## Questions and reference answers

- [Frozen benchmark manifest](../../review/phase1.8/manifest.json) — full dataset, request texts,
  distribution, exceptions and provenance; exported as benchmark/test_set.jsonl and
  benchmark/requests.jsonl.
- Literal protocol files: [title queries](../phase4-retrievability-cases.json),
  [expanded document queries](../phase4-retrievability-expansion-cases.json),
  [repeatability](../phase4-consistency-cases.json),
  [expanded repeatability](../phase4-consistency-expansion-cases.json),
  [paraphrases](../phase4-paraphrase-cases.json), [translations](../phase4-multilingual-cases.json),
  [explicit source](../phase4-source-explicit-cases.json). Functionality inputs are in their
  protocol/configuration and actual request records.

Every named experiment export has requests.jsonl (one exact payload per historical attempt,
with record ID and retry index), raw_responses.jsonl (original approved cached body and status),
normalized_responses.jsonl, http_events.jsonl, configuration.json and summary.json.
Use record_id, question_id, endpoint and trial provenance to trace a case. Request rows include
retries; they are not unique questions. Original approved transport metadata sanitization
is preserved. A protocol file can contain planned cases, whereas requests.jsonl records
what was actually sent. No data are regenerated from a model.

## Evaluation and analysis evidence

| Evidence | Original archive | Readable location |
| --- | --- | --- |
| Ragas prepared inputs | [Manifest](../../review/phase3.2/manifest.json) | evaluation/inputs.jsonl |
| Primary and secondary approved score records | [Primary](../../review/phase3.5.1/manifest.json), [Secondary](../../review/phase3.6.1/manifest.json), [corrected relevancy](../../review/phase3.7.3.1/manifest.json) | evaluation/canonical_scores.jsonl and pinned review/ |
| Linked observations | [Evidence manifest](../../review/phase5.1/manifest.json) | results/evidence/ |
| Descriptive statistics, judge pairs, subgroup results | [Statistics manifest](../../review/phase5.2.4/manifest.json) | results/evidence/ |
| System analysis, selected cases, chart data, readiness | [Final manifest](../../review/phase5.5.8/manifest.json) | results/evidence/ |
| Ten figure pairs | Recreated from pinned chart data | figures/ |

[Scientific report](../results/evaluation-report.md) interprets these measurements; [provenance](../provenance/README.md)
describes integrity and limitations.

The named results include `metric-overall.jsonl`, `metric-subgroups.jsonl`, `judge-agreement.jsonl`, `judge-pairs.jsonl`, `linked-baseline.jsonl`, `robustness-pairs.jsonl`, `system-analysis.json`, `failure-cases.jsonl`, `readiness.json` and `chart-data.json` under `results/evidence/`. All map one-to-one to their original archived bytes; embedded historical provenance paths remain unchanged.
