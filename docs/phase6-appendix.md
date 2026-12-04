# Phase 6.5 — Appendix and figure selection

The [appendix draft](../report/appendix-draft.md) supplements the three-page-budget report draft.
The existing Phase 5 renderer remains authoritative. Six figures are selected for the report
appendix, each copied as PNG and PDF with an environment-specific SHA-256 manifest.

| Label | Phase 5 figure | Purpose |
| --- | --- | --- |
| A1 | 01_overall_metrics | Compare judges and show lowest overall metric |
| A2 | 03_subgroup_heatmaps | Question-type and difficulty detail |
| A3 | 06_judge_agreement | Critical evaluation of judges |
| A4 | 07_observed_latency | Latency distribution, both routes |
| A5 | 08_expected_source_robustness | Robustness across matched cohorts |
| A6 | 10_failure_diagnostics | Distinct diagnostic outcomes and denominators |

The remaining four figures are not selected for the appendix to avoid duplication; full chart
data and renderer remain available. No original archive or renderer changed.
The builder regenerates all ten figures in an isolated temporary directory using the verified
chart artifact and copies the selected six; no live requests. It verifies all generated figure
hashes and file signatures before copying. The selected manifest records source chart hash,
rendering versions, filenames and hashes. Binary hashes can differ across environments.
Local visual inspection (axis labels, legibility, legends, clipping) and final page layout
are pending until the student reviews generated figures / Phase 6.7 rendering; automated
signature/hash validation does not replace visual inspection.
