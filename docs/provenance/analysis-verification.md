# Comprehensive analysis — Closure and verification record

**Date:** 2026-12-04  
**Status:** Complete — all eight subphases, independent archive review and successful full
offline clean-checkout execution.  
**Reviewed evidence:** `239589c`  
**Verified execution:** `0074e978710b8af6931e9130fdfaeb5a3731f1eb`,
[successful clean-checkout run 47298891964](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47298891964) (completed 08:36:18 UTC).

No new target, judge or embedding requests were needed. The guarded-prototype-only verdict
is unchanged; see the integrated scientific evaluation report.

## Evidence and acceptance

| Subphase | Deliverable | Status |
| --- | --- | --- |
| 5.1 | Seven linked evidence artifacts; 100 questions, 1,113 canonical score rows | Complete |
| 5.2 | Overall descriptive statistics | Complete |
| 5.3 | Question-type and difficulty summaries | Complete |
| 5.4 | Judge pairs and reliability | Complete |
| 5.5 | Integrated system diagnostics and robustness | Complete |
| 5.6 | 13 selected evidence-linked cases | Complete |
| 5.7 | Deterministic chart inputs and ten figure renderers | Complete; CI-rendered figures verified, local report binaries separate |
| 5.8 | Conditional readiness verdict and six prioritized recommendations | Complete |

The final archive at commit [239589c](https://github.com/Aliz-f/literature-explorer-evaluation/commit/239589cad648f2aa26ab1472b1573083d4fa52c8)
contains five logical artifacts and five physical parts plus its outer manifest. Independent
SHA-256 and length checks matched all five. Both earlier Comprehensive analysis manifest hashes match their pins.
The earlier verified evidence is documented in the [roadmap](analysis-workflow.md).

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
probes and 24 functionality endpoint cases. These independent evidence checks were supplemented by the successful full CI execution;
neither constitutes independent human grading. The [integrated results review](../results/evaluation-report.md)
retains the interpretation, limitations and recommendations.

Archives: [5.1](../../review/consolidated-evidence/manifest.json),
[5.2–5.4](../../review/metric-statistics/manifest.json),
[5.5–5.8](../../review/integrated-analysis/manifest.json).

## Repository consistency audit

The original tracked tree at `239589c` contained 613 files and 49 directories. All 44 non-review
Markdown documents/prompts and 127 relative Markdown link paths were checked; no missing target
paths were found. Updated documentation links were rechecked. This checks paths, not heading
anchors, external links or every claim. No tracked ignored private input/output prefixes,
non-example environment files, private-key extensions, PDF/DOCX/XLSX extensions, symlinks or
submodules were found. This is not a full secret, source-paper or copyright audit; the working
repository remains private.

All 36 review manifests enumerate 195 logical artifacts and 416 physical parts. Independent
inventory checks found all declared parts, matching Git byte sizes, valid digest syntax, matching
logical length totals, no duplicate part declarations and no undeclared entries. The successful
CI job additionally verified actual SHA-256 digests and reconstructed bytes of every declared
artifact and part, including all historical snapshots. Comparison with approved Black-box system evaluation closure
`5e1b489` confirmed that earlier archives, frozen inputs, score bytes, approval pins and dependency
lock were unchanged. Git attributes protect archived bytes against checkout newline conversion.

## Successful clean-checkout verification

| Check | Observed result |
| --- | --- |
| Locked environment setup | Passed |
| Ruff lint | All checks passed |
| Ruff formatting | 132 files already formatted |
| Offline regression tests | 302 passed, 0 failures, 0 skips (16.097 s) |
| Ragas evaluation freeze | 16 snapshots, 79 artifacts verified |
| Frozen restoration | 38 artifacts verified |
| Canonical score rows | 1,113 |
| Entire review inventory and hashes | 36 snapshots, 195 artifacts, 416 parts |
| Consolidated evidence fresh export comparison | 7 artifacts verified |
| Metric statistics and judge agreement fresh export comparison | 5 artifacts verified |
| Integrated analysis fresh export comparison | 5 artifacts verified |
| Comprehensive analysis visualization regression | Passed, including temporary PNG/PDF rendering and verification |
| Cumulative target attempts | 645 |
| New Comprehensive analysis target/judge/embedding requests | 0 |

## CI remediation

Earlier runs failed before creating jobs and exposed no run-level diagnostic through the
connector; their exact cause is not established. The [runner smoke check](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47297715778)
succeeded. The simplified [offline workflow](../../.github/workflows/offline-verify.yml) and shared
[verification script](../../scripts/verify_offline.sh) then started a full job. Its
[initial execution](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47298469254) passed environment and
Ruff checks, but four collection tests errored because the ignored local frozen inputs were absent,
and one Ragas integration test skipped because its private inputs were unavailable.

Commit `0074e97` fixed these clean-checkout dependencies: collection tests restore verified
Frozen benchmark files into isolated temporary directories and supply explicit input paths; the Ragas
integration test restores the approved Frozen benchmark and 2.3 archive fixtures instead of skipping.
The original fingerprints and assertions remain active. All 302 tests subsequently passed.
No live code, data, scores or lockfile were changed to make the tests pass. No credentials,
billing, runner policies or repository visibility were changed. The workflow retains read-only
permissions and fails on verification errors. Its package setup downloads locked dependencies,
but the evaluation and test stages make no live requests. The chronological troubleshooting
history is retained in the [evaluation log](README.md).

The passing run also reported a non-blocking Node.js 20 deprecation warning for the checkout
and Python setup actions. The workflow is updated to their Node.js 24-based v6 releases;
the documented successful execution above refers to the tested commit, not a future run.

## Reproduction and report figures

Run from the repository root with uv installed:

```bash
git switch phase5
git pull --ff-only origin phase5
bash scripts/verify_offline.sh
```

This is the same verification entrypoint used by CI. It verifies all archives and regenerates
the deterministic Comprehensive analysis analysis for comparison without overwriting approved snapshots.
Do not rerun live experiments or export replacement archives.

The 20 local report PNG/PDF files are intentionally ignored by Git. CI verified temporary
rendered figures; the operator's existing local figure files were not directly inspected.
Check generated figures locally before use:

```bash
uv run --locked python -m literature_eval.evaluation_visualization --verify-only
```

If absent, generate the figures first using
`uv run --locked python -m literature_eval.evaluation_visualization`.
Expect `phase5_figures_verified` and 20 figure files. Preserve the local manifest and inspect
the figures visually. Binary hashes can differ across rendering environments.

The comprehensive analysis is complete. Publication of private
source material, responses and other historical evidence is not authorized by this sign-off.
