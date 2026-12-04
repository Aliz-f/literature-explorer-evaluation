# Pre-Phase-4 audit and hardening report

## Verdict

Benchmark, collection and Ragas evaluation are internally consistent, reproducible from the tracked private review snapshots, and
ready to serve as the approved baseline for Black-box system evaluation after review of this hardening commit. Black-box system evaluation
was not implemented or executed. This audit made zero LiteratureExplorer requests and zero Lehmus
LLM/embedding requests.

The audit started from the clean `pre-phase4-hardening` branch at approved commit
`17ce68a921b4feabf0dd7db047b5cba395bad513`. The baseline passed 177 unit tests, Ruff lint and
format checks, and the Ragas evaluation freeze verification (16 snapshots, 79 artifacts). Existing failures:
none. The first `uv` invocation was blocked before execution by a read-only cache directory; this
was an environment issue and was resolved by selecting a writable isolated cache.

## Confirmed issues and corrections

| Severity | Confirmed issue | Affected implementation | Correction |
| --- | --- | --- | --- |
| High | Target request accounting was process-local and tied to an experiment output journal, so another process/directory could reset the effective budget. | `rag_client.py`, `rag_collection.py` | Added one fail-closed, cross-process locked ledger, initialized from the approved 200-attempt journal, with a fixed global cap of 900 and lower per-run cumulative stops. Added two cross-process dispatch slots. |
| High | HTTP 2xx was cached before JSON/schema/content validation; malformed responses could become successful resume checkpoints. | `rag_client.py`, `rag_collection.py` | Separated transport, HTTP, JSON, schema, meaningful-content and application success. Invalid 2xx responses are preserved but not cached; valid empty retrieval remains successful. |
| High | Cache identity did not distinguish experiment, logical case, and trial. | `rag_client.py` | Added experiment/test-case/trial/service/input/payload identity while retaining read compatibility with validated legacy cache records. |
| Medium | HTTP latency began before semaphore acquisition and included local queue time. | `rag_client.py` | Added separate queue, actual HTTP, retry/backoff and logical end-to-end durations. Historical Baseline response collection values were not recalculated. |
| Medium | Retry behavior had no conservative maximum server-requested waiting threshold and did not explicitly cover protocol interruption evidence. | `rag_client.py` | Added bounded Retry-After deferral, transport/protocol handling, and interrupted-attempt recording. Permanent/authentication/application errors are not retried. |
| High | Review export replaced an existing snapshot directory recursively. | `export_review_artifacts.py` | Existing review identities are immutable: byte-identical reproduction is idempotent; conflicts require a new identity. |
| High | Secret sanitization was phase-specific and decoded base64 response bodies were not part of final fail-closed validation. | `export_review_artifacts.py` | Applied recursive sanitization and secret screening to every future phase, including decoded response bodies and authorization/API-token patterns. |
| Medium | Frozen dataset finalization could publish different bytes at the approved output names. | `dataset_finalization.py` | Identical deterministic output is idempotent; conflicting existing output is refused. |
| Medium | No canonical analysis-ready result view selected approved active configurations and corrected Answer Relevancy deterministically. | new canonical loader | Added strict JSONL/CSV generation with explicit N/A, source/config/record provenance, original-score sensitivity, metadata joins and range/coverage rejection. |
| Medium | Fresh clones had no strict restoration workflow for split review artifacts. | new restoration utility | Added part/artifact size and SHA verification, safe snapshot-scoped destinations, atomic writes, idempotency, symlink/traversal/conflict refusal and sanitized-copy notices. |
| Low | Benchmark validation and 2.2 were outside the final Ragas evaluation freeze list. | provenance documentation | Added a separate supplementary historical-provenance manifest and verifier; the approved freeze was not changed. |
| Low | `instructor` and `tiktoken` were direct imports declared only transitively. | `pyproject.toml`, `uv.lock` | Declared their already-locked versions (1.18.0 and 0.14.0) without dependency upgrades. |

The immutable-export and direct-dependency findings were independently discovered beyond the
supplied defect list. No architecture-wide refactor or speculative Black-box system evaluation feature was introduced.

## Dataset and response integrity

The audit verified exact ordered IDs Q-001–Q-100 and exact question text across the finalized
dataset, request set, normalized responses and prepared evaluation inputs. JSON Schema and
referential checks verified:

- 100 unique records: 90 answerable and 10 unanswerable;
- type distribution 20 conceptual, 25 paper-specific, 20 comparative, 15 multi-hop, 10
  numerical/technical and 10 unanswerable;
- difficulty distribution 30 easy, 40 medium and 30 hard;
- 40 distinct selected source documents, 28 categories and 270 essential claims;
- 10 cross-document comparative and 8 cross-document multi-hop questions;
- 98 automated semantic acceptances and separate source-reviewed exceptions Q-092/Q-096;
- 16 recorded original-PDF numerical evidence reviews and 10 unanswerability investigations;
- claim-to-evidence, evidence-to-claim, document hash/ID, page and numerical-tolerance links;
- no reference answers, claims or supporting evidence fabricated for unanswerable records;
- exactly 200 starts in the approved Baseline responses LiteratureExplorer journal.

Approved fingerprints remain:

- evaluation dataset: `af55cf52a887a9a8153a271dc6c47fa1a10de9f74ef6b6e1d4cb227ed2dc18d0`;
- request dataset: `9bc14b298d81db54711693c7e4b94000d00215874e3d58ffa8f78018dca2a060`;
- prepared input: `d73774a6743df8b903b0e58af1dedd3f57ae16b0da4a65f4344e60616764caf4`;
- normalized Baseline response collection responses: `a05cf172c1267db19a7bf269a17ef61a8a5895c19b76d83f08227ace4eaaa724`;
- sanitized review copy of raw responses: `fbf342ca377dec5a49ca334c6401ee92f7741104a2a069542d9b46e077680ea2`.

Q-053, Q-060, Q-063, Q-082, Q-083, Q-089 and Q-090 remain byte-for-byte unchanged and are
documented candidates for separate source-explicit Black-box system evaluation probes. Original PDFs were not available
to this audit and were not claimed as independently re-inspected.

## Canonical results and analysis verification

The canonical output contains 1,113 rows: 1,000 standard metric grid rows, 93 primary-only Direct
Response Relevancy rows and 20 structured-abstention rows. It includes 88 explicit standard N/A
rows rather than zeros. Applicable counts are 559 primary and 466 secondary; each judge has 456
applicable standard Ragas scores, 44 standard N/A rows, 93 corrected Answer Relevancy assessments
and 10 abstention assessments. Thirty historical pilot rows are excluded. There are no failed,
pending, undefined, duplicate, nonfinite or incompatible active assessments.

For the 90 answerable questions, full-precision recomputation produced:

| Metric | Primary | Secondary |
| --- | ---: | ---: |
| Context Precision | 0.647515 | 0.531404 |
| Context Recall | 0.651941 | 0.670455 |
| Faithfulness | 0.729215 | 0.815506 |
| Corrected Answer Relevancy | 0.748739 | 0.723575 |
| Factual Correctness | 0.416667 | 0.512000 |

The existing offline analyzer independently reverified paired Pearson/Spearman statistics (with
average tied ranks and null constant-series correlations), signed and absolute differences,
question joins, denominators, conditional scores, bare-abstention faithfulness groups, numerical
diagnostics, original/corrected sensitivity and abstention sensitivity. Outcomes remain primary
8/10 and secondary 10/10; excluding Q-092/Q-096, primary 6/8 and secondary 8/8. Numerical fields
remain 3 all/4 some/3 none matched.

Corrected sampling remains 186 successful assessments, three successful reverse-generation keys
per assessment, 558 added LLM and 367 added embedding requests. Final secondary calibration remains
22/22 executions, 15/16 fixed expectations met, six observational cases and the retained 0.5 versus
0–0.01 Factual Correctness mismatch. Committed journals independently establish 3,697 runner starts
and four unfinished outcomes; the 68 earlier compatibility/calibration attempts and resulting 3,809
Ragas evaluation total also rely on the approved documented accounting where no single complete journal
exists. Historical failed and unfinished evidence was preserved.

## Restoration, freeze and security verification

The restoration workflow verified and reconstructed 38 required artifacts from eight snapshots in
an isolated empty destination, then returned `identical` for all 38 on a second run. It restores
Baseline response collection material explicitly as sanitized review copies, never as original private raw data.
Original PDFs, credentials, unsanitized raw responses and untracked generation caches are reported
as unavailable rather than implied to exist.

The approved Ragas evaluation freeze still verifies 16 snapshots and 79 artifacts. Supplementary provenance
verifies Benchmark validation (19 artifacts/35 parts) and Baseline collection intermediate (7 artifacts/7 parts). No artifact tracked at
the approved baseline was modified. Regression tests cover altered parts, hash mismatches,
conflicting identities, unsafe paths and successful identical reproduction.

The final suite passed 195/195 offline unit tests, locked synchronization, Ruff lint/format, the
freeze verifier, canonical generation, cross-artifact consistency, historical provenance,
restoration and credential inspection.

The final credential recheck loaded four configured values without printing them, scanned 386 tracked
or pending files, decoded 212 structured response bodies, and compared the configured values with
the complete local Git patch history. It found no configured credential/private URL or decoded
authorization match. This is not a general entropy-based secret scanner and does not inspect all
ignored private files. The repository must remain private; publication review remains separate.

## Remaining limitations and deferred work

No unresolved implementation blocker was found. The following limitations remain explicit:

- category-balanced sampling is not statistically representative;
- automated semantic validation and LLM judges can be wrong or misleading;
- lexical search cannot prove unanswerability;
- three reverse-generation requests do not guarantee statistical independence;
- Q-020 recovery relies on provider token usage because the exact tokenizer was unavailable;
- Q-092/Q-096 remain source-reviewed exceptions, not automated passes;
- the secondary calibration mismatch is a valid retained finding;
- exposed generation-associated contexts do not establish the hidden generation prompt;
- original latency measurements retain their historical timing semantics;
- ambiguous frozen questions remain unchanged.

Black-box system evaluation system testing, source-explicit probes, retrievability/coverage, repeated trials, paraphrase
and multilingual robustness, duplicate-context sensitivity, Comprehensive analysis subgroup/failure analysis,
recommendations and scientific reporting were deferred at this historical checkpoint.

## Verification commands

```bash
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python -m unittest discover -s tests -q
uv run --locked python scripts/analyze_judge_results.py --verify-freeze \
  --output results/private/pre_phase4_freeze_verification.json
uv run --locked python scripts/verify_baseline_integrity.py \
  --output results/private/pre_phase4_consistency.json
uv run --locked python scripts/build_canonical_results.py \
  --output results/private/pre_phase4_canonical
uv run --locked python scripts/restore_frozen_artifacts.py \
  --destination /tmp/literature-eval-restored --verify-only
uv run --locked python scripts/verify_historical_provenance.py
uv run --locked python scripts/initialize_target_budget.py
uv run --locked python scripts/inspect_credentials.py \
  --output results/private/pre_phase4_credential_inspection.json
```

## Targeted follow-up to the independent review

The prior audit and its reported 195 tests are historical evidence for commit
`afc51f9a2946a5dde06a12a15b93cd7feeadaad5`, not verification of this follow-up.
The independent review subsequently identified seven defects. This follow-up implements only
H1, H2, H3, H5 and H6; H4 and H7 are explicitly deferred.

| ID | Follow-up change |
| --- | --- |
| H1 | Cancellation before dispatch consumes no reservation; cancellation during an active attempt records a single interruption; cancellation in retry backoff records no duplicate completion. |
| H2 | A nonblocking process lock and immutable experiment configuration protect output directories. Incompatible reuse and unbound prior outputs are refused; successfully completed normalized rows are preserved on resume. |
| H3 | Production uses the pinned 200-attempt journal identity and default persistent ledger; invalid or empty existing ledgers fail closed. Explicit fixture identities and in-memory budgets are not accepted by the live client. The cap remains 900. |
| H5 | New summaries distinguish experiment starts, interruptions, unmatched starts and cache events from the global reserved count, historical baseline and remaining budget. |
| H6 | Generation context arrays and all recognized context text fields are validated consistently with normalization. Invalid responses cannot become successful cache checkpoints; valid empty retrieval is preserved. |
| H4 (deferred) | Canonical loading and restoration do not yet independently pin every artifact to the approved freeze manifest. Run the separate freeze verifier before using them. |
| H7 (deferred) | Historical summary builder does not independently establish mandatory check execution. Record actual command results; never infer readiness from that builder alone. |

Regression tests have been added but the new suite, Ruff and offline verification must be
executed before merge. No new live target or judge calls were made to implement the follow-up.
No Black-box system evaluation implementation or changes to frozen artifacts, dependency versions, or approved
scores are intended. Check the actual branch diff and the freeze verifier before approval.
Do not declare readiness until all mandatory verification passes. The previously approved
historical scores and 1,113 canonical rows remain the acceptance criteria.

The global ledger is a local cooperating-process safeguard, not cross-machine accounting.
Do not delete, truncate or replace the ledger or initialize an independent clone after live
experiments have started without explicit accounting reconciliation. The original 200-attempt
journal is a historical baseline, not a reconstruction of later reservations.
Use the separate experiment identity for each target, with a different non-secret
`RAG_SERVICE_ID` if the service changes. Existing experiment directories from before the
binding change are not automatically adopted: use a fresh directory or reconcile them manually.
A completed trial can be resumed with no new requests. Changing the selected cases, service,
retry policy, timeout, concurrency, dataset or trial requires a new output directory.

## Final verification and readiness addendum (2026-12-03)

**Decision:** pre-Phase-4 hardening is complete for the agreed scope and approved for Black-box system evaluation
development. This addendum supersedes the pending-verification status in the targeted follow-up
above; the original 177- and 195-test results remain historical records.

The verified implementation commit is
`ad92b09840f1d57403def3fc4e6c6f4022372b82` (final test-only B023 corrections).
At verification, main, pre-phase4-hardening and phase4 pointed to that commit.

| Check | Evidence/result |
| --- | --- |
| Locked environment | Existing locked dependencies retained; no dependency changes in the follow-up |
| Ruff lint | All checks passed (user-reported final local output) |
| Ruff formatting | 73 files already formatted (user-reported final local output) |
| Network-blocked offline tests | 205/205 passed in 2.104 s at the final implementation commit |
| Pinned Ragas evaluation freeze | 16 snapshots, 79 artifacts verified in the earlier follow-up run |
| Historical provenance | Verified: Benchmark validation (19 artifacts, 35 parts), Baseline collection intermediate (7 artifacts, 7 parts) |
| Restoration verification | 38 artifacts verified across eight snapshots |
| Dataset and response consistency | Verified; approved hashes unchanged |
| Canonical results | 1,113 rows, including 88 explicit N/A; 559/466 applicable primary/secondary baseline assessments |
| Target request ledger | 200 historical and cumulative, 900 cap, 700 remaining at last local inspection |
| GitHub Actions | Failed workflow status; job details unavailable; CI is not approved |

The 202 cumulative attempts in the offline test output are from a mocked regression test.
They did not consume the real target budget. No new live target or judge calls were made
during the hardening follow-up. The final implementation commit only changed three regression
test lines to bind loop variables; earlier successful integrity evidence therefore remains
applicable to the unchanged production implementation and frozen artifacts.

The five targeted corrections H1/H2/H3/H5/H6 are implemented and covered by the passing
regression suite. H4 and H7 remain explicitly deferred. Continue to run the pinned freeze
verifier before using canonical data or restoration as verification evidence, and record
actual command outputs rather than relying on unconditional historical summary fields.
The local ledger does not provide cross-machine guarantees.

For clarity, the final check commands were:

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
```

The canonical answerable means remain:

| Metric | Primary | Secondary |
| --- | ---: | ---: |
| Context precision | 0.647515 | 0.531404 |
| Context recall | 0.651941 | 0.670455 |
| Faithfulness | 0.729215 | 0.815506 |
| Corrected Answer Relevancy | 0.748739 | 0.723575 |
| Factual Correctness | 0.416667 | 0.512000 |

These results are based on the user's supplied local verification output and independent
repository diff inspection, not on independent reruns in the review environment. No claim is
made that remote CI passed or that deferred improvements were implemented. Black-box system evaluation experiments
have not been executed. A detailed Black-box system evaluation protocol and budget allocation must be approved
before live execution.
