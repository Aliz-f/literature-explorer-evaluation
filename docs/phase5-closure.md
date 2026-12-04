# Phase 5 — Closure and verification record

**Scope:** All eight subphases implemented. All three Phase 5 review archives independently
integrity-checked. Final execution sign-off remains outstanding: the student reports running
the final commands, but the actual final Ruff, 302-test and local figure output is unavailable,
and remote GitHub Actions has not passed. This is not a claim that the tests failed. No further
live experiments are needed; Phase 6 report preparation can use the reviewed results.

## Evidence and acceptance

| Subphase | Deliverable | Status |
| --- | --- | --- |
| 5.1 | Seven linked evidence artifacts; 100 questions, 1,113 canonical score rows | Archive verified |
| 5.2 | Overall descriptive statistics | Archive verified |
| 5.3 | Question-type and difficulty summaries | Archive verified |
| 5.4 | Judge pairs and reliability | Archive verified |
| 5.5 | Integrated system diagnostics and robustness | Archive verified |
| 5.6 | 13 selected evidence-linked cases | Archive verified |
| 5.7 | Deterministic chart inputs and ten figure renderers | Chart archive verified; local binaries not independently checked |
| 5.8 | Conditional readiness verdict and six prioritized recommendations | Archive verified |

The final archive at commit [239589c](https://github.com/Aliz-f/literature-explorer-evaluation/commit/239589cad648f2aa26ab1472b1573083d4fa52c8)
contains five logical artifacts and five physical parts plus its outer manifest. Independent
SHA-256 and length checks matched all five. Both earlier Phase 5 manifest hashes match their pins.
The earlier verified evidence is documented in the [roadmap](phase5-plan.md).

| Final artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| phase5_chart_data.json | 223336 | edd87dfb6c361431cd72da37c171f2b9b4825030c4a29c5327c3585c9ac745e0 |
| phase5_failure_cases.jsonl | 78642 | e56a6da82e5b094c78912bf87d8011fd4a6b3cf47393ad8312f49ed31c25be9d |
| phase5_final_analysis_manifest.json | 2090 | 0fded82308cb6560671a1dfc1b002be49ee50557307e4671dcbc63e337537fbb |
| phase5_readiness.json | 5903 | 8f105f2bb5c5914f463a38557cdd587d3574ddad8d6ddf934d0d4977c8b9299a |
| phase5_system_analysis.json | 69465 | 4c70525f9f2d9a7e978537c06723c784a9a761c6096ee41f24c1778a52c9159c |

The reviewer independently recalculated 100/100 baseline successes per route, mean latencies
1.128929/0.366477 seconds, 83/90 any and 71/90 all expected-source hits per route, MRR 0.880926,
98/100 identical ordered context pairs and the two factual correctness means (0.416667 and
0.512000). Ten overall and 80 subgroup chart summaries match the earlier statistics exactly;
450 projected judge pairs and all five plotted agreement MAE values also match. The evidence
tables contain 300 fresh robustness responses, 400 paired observations, 120 retrievability
probes and 24 functionality endpoint cases. These checks do not constitute a fresh execution of
the entire Python pipeline or independent human grading. The [integrated results review](phase5-results-review.md)
retains the interpretation, limitations and recommendations.

Archives: [5.1](../review/phase5.1/manifest.json),
[5.2–5.4](../review/phase5.2.4/manifest.json),
[5.5–5.8](../review/phase5.5.8/manifest.json).

## Repository consistency audit

The full tracked tree at `239589c` was enumerated. The returned recursive listing contained
613 blobs and 49 directories (662 entries); 44 non-review Markdown documents/prompts and 127
relative Markdown link paths were checked with no missing target paths. This checks paths,
not heading anchors, external links or every claim. No tracked files matching the ignored private
input/output prefixes, non-example environment files, private-key extensions, PDF/DOCX/XLSX
extensions, symlinks or submodules were found. This is not a complete secret or copyright audit;
the private repository must remain private.

All 36 tracked review manifests were additionally enumerated: 195 logical artifacts and 416
physical parts. Every declared part exists, its Git tree byte size matches the manifest,
part-byte totals match the logical artifact lengths, and all part digests have valid SHA-256
syntax. No unlisted files or duplicate part declarations were found within these snapshots.
This is a repository-wide metadata/inventory check, not an independent SHA-256 recomputation
of all 416 parts. The full offline workflow now verifies every declared part and reconstructed
artifact with the existing integrity verifier and rejects undeclared entries.

Comparison with the approved Phase 4 closure `5e1b489` showed only new Phase 5 code, tests,
archives and documentation changes: no earlier archive, frozen dataset, dependency or approval
pin changed. The lockfile uses the public PyPI index and retains the approved environment.
Current README, evaluation plan, results review and Phase 5 plan now distinguish completed
archive verification from outstanding execution evidence. Historical log entries retain their
original status at the time of writing.

## Offline execution sign-off

The last supplied terminal transcript reports 295 passing tests. The final implementation added
seven tests (expected 302). The student reports having executed all final commands, but this
review cannot independently assert that the 302 tests or Ruff checks passed or that the 20
local PNG/PDF files match their local figure manifest.

From a clean checkout, after pulling the current branch:

```bash
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
uv run --locked python -m literature_eval.phase5_evidence --verify-export
uv run --locked python -m literature_eval.phase5_statistics --verify-export
uv run --locked python -m literature_eval.phase5_final_analysis --verify-export
```

Expect 302 passing tests, and respectively seven, five and five verified export artifacts.
Each Phase 5 verifier must report zero new requests and 645 cumulative target attempts.
Do not rerun live collection or replace frozen archives. The figure test renders to a temporary
directory; the report figures are local, separate from the archive, and are not uploaded by CI.

If already generated, verify the local report figures:

```bash
uv run --locked python -m literature_eval.phase5_visualization --verify-only
```

If absent, generate them first without contacting the target or judges:

```bash
uv run --locked python -m literature_eval.phase5_visualization
uv run --locked python -m literature_eval.phase5_visualization --verify-only
```

Expect status `phase5_figures_verified` and 20 figure files. Inspect them visually before report
use. Preserve their local manifest; binary hashes are environment-dependent.

## GitHub Actions diagnostic and remediation

[Run 120](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47295650977)
at `239589c` has status completed/failure with created, started and updated timestamps all
2026-12-04 08:13:24 UTC. Its all-attempt jobs endpoint returned zero jobs; commit check-runs
also returned zero. The workflow is active; the ten latest Phase 5 runs all reported failure.
This establishes a pre-job symptom, not a particular billing, syntax, permission or runner cause.
No failing Python command or job log is available.

The revised [workflow](../.github/workflows/offline-verify.yml) and shared verification script retain lint, formatting,
network-guarded tests, the Phase 3 freeze, canonical results, frozen restoration, pre-Phase-4
audit and historical provenance checks. It adds named stages, manual dispatch, headless plotting,
a 30-minute timeout, read-only permissions, all-snapshot integrity checks, and explicit
reconstruction/byte comparison of each Phase 5 export whenever its implementation or archive
is present. A missing required archive or implementation causes failure, not a silent skip. The workflow requires package downloads for dependency setup but
does not require evaluation credentials or live target/judge calls. Git attributes protect
frozen review and approval JSON bytes against checkout line-ending conversion.

The first revised workflow at commit `9550999` produced [run 47297234782](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47297234782).
It also completed/failure at the same recorded second (08:24:17 UTC), with zero jobs and
zero check runs. As a further diagnostic, the workflow now installs the same pinned uv
version using pip after the official GitHub Python setup action, removing the third-party
setup action as a possible policy restriction without changing the lockfile. A separate
[runner smoke workflow](../.github/workflows/runner-smoke.yml) contains no checkout, action
dependency, package installation, secrets or repository access. It runs only when its own
file changes or by manual dispatch once on the default branch. If it also fails before a job
starts, the problem is not established to be a Python test or dependency failure; the
run-level error and account/repository runner configuration require inspection.

The minimal runner smoke check [passed](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47297715778)
at `0aa3ecd5` with one successfully completed runner job and three successful steps. A hosted
runner can therefore execute in this repository. The original integrity workflow did not
produce a new run for that same commit. To eliminate stale workflow registration and simplify
trigger/step validation, the integrity workflow is replaced by `offline-verify.yml`, retaining
all checks and using a plain event list plus a shell guard for historical phase availability.
The old workflow file is removed; its historical run links are retained. The complete workflow
still needs its own successful run; a smoke pass alone is not regression sign-off.

The new workflow was registered and triggered at `c8d6b49`, but [run 47297933975](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47297933975)
also failed immediately (08:29:09 UTC), with zero jobs/check runs. Since the independent
runner smoke check passed and removing the third-party uv action alone did not establish
a full pass, the full workflow now avoids all reusable actions. It checks out the exact
event commit via Git using the automatically issued read-only GitHub token in a step-local
environment and a masked, non-persisted authorization header. A temporary bootstrap
environment installs the same pinned uv and Python 3.11, then syncs the unchanged lockfile.
This removes reusable-action allowlist dependencies without requesting extra access or
skipping checks. It is not proof of the original failure cause.

The shell-only checkout/setup experiment at `6128ab3` also failed before any job
([run 47298106197](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47298106197)).
Reusable actions are therefore not established as the cause. The maintained solution is a
small workflow using the official GitHub checkout and Python setup actions, pinned uv
installed from PyPI, and the shared [offline verification script](../scripts/verify_offline.sh).
The custom checkout/token workaround was removed. The script runs identical fail-fast checks
locally and on CI, uses temporary directories for generated audit outputs, and disables uv
network access after the locked dependency setup. It adds no target/judge calls or dependencies.
Use `bash scripts/verify_offline.sh` from the repository root as the complete local CI equivalent.

The simplified shared-script workflow at `89e2b70` finally created a runner job
([run 47298469254](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47298469254)).
Checkout, Python setup, uv installation, locked sync, Ruff lint and formatting passed
(132 formatted files). The regression suite executed 302 tests but reported four errors and
one skip. All four errors were missing ignored `data/private/final_evaluation_dataset.jsonl`
fixtures in collection tests; the Ragas preparation integration test skipped because its
private input files were absent. This is a confirmed clean-checkout defect, distinct from
the earlier unobservable pre-job failures.

The affected collection tests now restore the exact verified Phase 1.8 dataset, request file
and manifest into temporary directories and pass explicit paths, including dry-run and mocked
resume tests. The Ragas preparation integration test reconstructs the approved Phase 1.8 and
Phase 2.3 review copies and runs without the old private-file skip. All fingerprint and
correspondence checks remain active; no ignored data is committed, no live request is made,
and the expected suite count remains 302. A new full run is needed to confirm this fix.

If the next full run still has zero jobs, open its Actions summary in the repository and inspect
the run-level error banner. Check repository Settings > Actions > General for allowed actions
and runner policy, and personal Settings > Billing and licensing for usage, budgets or payment
restrictions. No account policy or billing change was made. If the run reports a workflow
validation error, address the reported file/line. If a job starts, inspect its first failed
named step and fix that failure offline without weakening checks. Manual dispatch is available
once the revised workflow is present on the default branch; until then a push to phase5
triggers the workflow. Do not disable Actions, add continue-on-error, expose secrets or make the
repository public to obtain a green badge.

GitHub references: [workflow logs](https://docs.github.com/en/actions/how-tos/monitor-workflows/use-workflow-run-logs),
[troubleshooting workflows](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows).

## Final status

The analysis and archive-review scope is complete; the guarded-prototype-only verdict is
unchanged. Formal execution sign-off is not claimed before the final command outputs or a
successful remote run, and the local figure files must be verified separately. Total target
accounting is 645, with zero new Phase 5 target, judge or embedding requests. Phase 6
(report and sanitized submission) is the remaining implementation work. The private
working repository and its historical evidence must not be published.
