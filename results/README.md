# Evaluation results

Start with the [scientific report](../docs/results/evaluation-report.md) for the full analysis,
interpretation, limitations and recommendations.

The approved results are stored in three immutable archive groups:

| Evidence | Archive |
| --- | --- |
| Per-question evidence and canonical scores | [Consolidated tables](../review/consolidated-evidence/manifest.json) |
| Overall/subgroup metrics and judge comparisons | [Statistical results](../review/metric-statistics/manifest.json) |
| System diagnostics, failure cases, readiness and chart data | [Final analysis](../review/integrated-analysis/manifest.json) |

Generate all ten figure pairs with
`uv run --locked python -m literature_eval.evaluation_visualization`.
For a single navigable tree containing results, inputs and raw responses, use the
[readable evidence export](../docs/guides/reproduce.md).

Generated analytical files under `results/private/` are ignored. Never modify frozen artifacts
to make a metric or verification check pass.
