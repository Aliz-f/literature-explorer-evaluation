# Response repeatability — Offline analysis correction

The 40 live calls completed successfully, no retries, ledger 289/900, no judge calls.
Local 249 tests passed; the original tests did not assert historical baseline
comparability. Local Ruff identified unused Any and ambiguous l. The original
historical schema lacks application_success; the analyzer incorrectly excluded
all baseline pairs. Fresh trial comparison (7/10 exact answer agreement,
0.906654 token overlap, 10/10 ordered context agreement per route) remains
unchanged. Full historical freeze verified (79 artifacts, 16 snapshots).

Correct only the analysis, never rerun the live experiment or edit original
responses, summaries or frozen artifacts. Derive modern success from the pinned
historical raw body, HTTP status, current application validation and raw reparse
agreement with frozen normalized fields. Fail closed if selected baseline invalid.
The new tests explicitly exercise the actual frozen schema and ensure an HTTP 200
application error is not accepted. The offline correction verifies original
archive, exact protocol, raw/journal identities, payload, trial identity,
full authoritative ledger, and raw reparse; requires all baseline denominators
10 and unchanged fresh observations/metrics. It writes separate immutable
corrected outputs, including original archive fingerprints. No credentials,
network or new attempts. Original archive review/repeatability-initial; correction
review/repeatability-corrected. The original result files are retained unchanged.

## Procedure

1. Run Ruff and offline tests. Do not execute system_consistency again.
2. Stage direct copies of the six original files in results/private and export
   using scripts/export_review_artifacts.py --Repeatability initial (all six original files).
3. Run `uv run --locked python -m literature_eval.system_consistency_reanalysis`.
4. Export consistency_comparisons_corrected.json and
   consistency_summary_corrected.json under review/repeatability-corrected.
5. Commit both sanitized snapshots and formatting. **Completed:** both snapshots at
   cd39276 independently verified. All ten baseline pairs per metric restored;
   fresh trial observations unchanged. See [supplementary protocol](consistency-expansion.md).

The 400 cumulative working ceiling was a project planning choice, not an
external quota; the repository's operating constraints record guidance
to remain below approximately 1,000 target attempts, while 900 is our own
conservative enforcement cap. These are distinct from the chosen per-experiment
allocations. Do not confuse the working allocation with a external requirement.
A separately labeled post-initial-result expansion is now prepared. Do not rerun
this historical correction after the ledger has advanced. No repeat of initial trials.
