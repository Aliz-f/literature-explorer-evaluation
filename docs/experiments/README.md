# Experiment and evidence catalog

This is the navigation index for the completed empirical study. Use the readable export
described in the [reproduction guide](../guides/reproduce.md) to access complete, reconstructed
JSONL files. Original review manifests identify ordered file parts, byte counts and SHA-256
fingerprints. No live calls are required.

| Experiment | Actual cases / attempts | Protocol and results | Original archive | Readable export folder |
| --- | --- | --- | --- | --- |
| Baseline | 100 questions × 2 routes; 200 | [Collection](../methodology/response-collection.md); [report](../results/evaluation-report.md) | [Frozen responses](../../review/baseline-responses/manifest.json) | experiments/baseline/ |
| Functionality | 12 inputs × 2 routes, 24 cases; 25 attempts | [Initial](functionality.md), [continuation](functionality-continuation.md), [combined review](functionality-review.md), [expansion](functionality-expansion.md), [expanded review](functionality-expansion-review.md) | [Initial](../../review/functionality-initial/manifest.json), [continuation](../../review/functionality-continuation/manifest.json), [expansion](../../review/functionality-expanded/manifest.json) | experiments/functionality/{initial,continuation,expanded}/ |
| Document retrievability | 40 papers × 3 strategies; 120 | [Protocol](retrievability.md), [review](retrievability-review.md), [expansion](retrievability-expansion.md), [combined review](retrievability-expansion-review.md) | [Title](../../review/retrievability-filename-title/manifest.json), [metadata/topic](../../review/retrievability-metadata-topic/manifest.json) | experiments/retrievability/{filename-title,metadata-topic}/ |
| Repeatability | 30 questions, two fresh trials, two routes; 120 | [Protocol](consistency.md), [correction](consistency-correction.md), [expansion](consistency-expansion.md), [review](consistency-review.md) | [Initial](../../review/repeatability-initial/manifest.json), [corrected comparisons](../../review/repeatability-corrected/manifest.json), [expanded](../../review/repeatability-expanded/manifest.json) | experiments/repeatability/{initial,expanded}/ |
| Paraphrase | 30 questions × 2 routes; 60 | [Protocol](paraphrase.md), [review](paraphrase-review.md) | [Archive](../../review/paraphrase-robustness/manifest.json) | experiments/paraphrase/ |
| Multilingual | 20 questions × 2 languages × 2 routes; 80 | [Protocol](multilingual.md), [review](multilingual-review.md) | [Archive](../../review/multilingual-robustness/manifest.json) | experiments/multilingual/ |
| Explicit source | 20 questions × 2 routes; 40 | [Protocol](source-explicit.md), [review](source-explicit-review.md) | [Archive](../../review/source-explicit-robustness/manifest.json) | experiments/source-explicit/ |

Total 645 historical target attempts including the single functionality retry.

## Questions and reference answers

- [Frozen benchmark manifest](../../review/frozen-benchmark/manifest.json) — full dataset, request texts,
  distribution, exceptions and provenance; exported as benchmark/test_set.jsonl and
  benchmark/requests.jsonl.
- Literal protocol files: [title queries](../retrievability-filename-title-cases.json),
  [expanded document queries](../retrievability-metadata-topic-cases.json),
  [repeatability](../repeatability-initial-cases.json),
  [expanded repeatability](../repeatability-expanded-cases.json),
  [paraphrases](../paraphrase-cases.json), [translations](../multilingual-cases.json),
  [explicit source](../source-explicit-cases.json). Functionality inputs are in their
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
| Ragas prepared inputs | [Manifest](../../review/ragas-inputs/manifest.json) | evaluation/inputs.jsonl |
| Primary and secondary approved score records | [Primary](../../review/primary-judge-approved/manifest.json), [Secondary](../../review/dual-judge-approved/manifest.json), [corrected relevancy](../../review/relevancy-sensitivity-corrected/manifest.json) | evaluation/canonical_scores.jsonl and pinned review/ |
| Linked observations | [Evidence manifest](../../review/consolidated-evidence/manifest.json) | results/evidence/ |
| Descriptive statistics, judge pairs, subgroup results | [Statistics manifest](../../review/metric-statistics/manifest.json) | results/evidence/ |
| System analysis, selected cases, chart data, readiness | [Final manifest](../../review/integrated-analysis/manifest.json) | results/evidence/ |
| Ten figure pairs | Recreated from pinned chart data | figures/ |

[Scientific report](../results/evaluation-report.md) interprets these measurements; [provenance](../provenance/README.md)
describes integrity and limitations.

The named results include `metric-overall.jsonl`, `metric-subgroups.jsonl`, `judge-agreement.jsonl`, `judge-pairs.jsonl`, `linked-baseline.jsonl`, `robustness-pairs.jsonl`, `system-analysis.json`, `failure-cases.jsonl`, `readiness.json` and `chart-data.json` under `results/evidence/`. All map one-to-one to their original archived bytes; embedded historical provenance paths remain unchanged.
