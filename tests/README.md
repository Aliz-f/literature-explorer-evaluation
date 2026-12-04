# Tests: network-guarded regression and scientific integrity checks

[Project home](../README.md) · [Source implementation](../src/README.md) · [Scripts](../scripts/README.md) · [Evidence archive](../review/README.md)

## Why these tests exist

The project evaluates an external RAG system, so software correctness and evidence
integrity are necessary for meaningful scientific conclusions. The tests ensure that
input data, reference provenance, API payloads, retries, cache identities, evaluation
applicability, statistical denominators and exported evidence remain consistent.
They also detect regressions that could otherwise silently change the completed study.
They are **not** tests of the live target's current availability or new human
evaluation of answer correctness.

The suite uses Python's unittest, including asynchronous test cases, synthetic
temporary files and mocked transport. Some integration-style tests restore approved
historical artifacts into temporary directories and recompute actual frozen analysis.
No original PDF collection, workbook, private ledger or API credentials are required
for the supported full offline suite.

## 1. Run the tests

From the original repository root:

```bash
uv python install 3.11
uv sync --locked --python 3.11

# Recommended: full suite with outbound connection guard
UV_OFFLINE=1 uv run --locked python scripts/run_offline_tests.py

# Quiet output
UV_OFFLINE=1 uv run --locked python scripts/run_offline_tests.py -q

# Full CI-equivalent verification, including tests and scientific evidence
bash scripts/verify_offline.sh
```

The wrapper uses unittest discovery on `tests/` and replaces IPv4/IPv6 socket
connection methods and socket.create_connection with blocking guards. It is not
a general OS sandbox, but prevents ordinary outbound network connections during
the suite. UV_OFFLINE controls dependency resolution, not the Python network guard.
Use the wrapper for all routine tests. It supports quiet or verbose full discovery,
not arbitrary per-test selection flags.

For focused debugging while keeping the same connection guard, use unittest
discovery in a short Python process. The example runs only the statistics module:

```bash
UV_OFFLINE=1 uv run --locked python - <<'PY'
import socket
import unittest
from scripts.run_offline_tests import OfflineSocket, _blocked_create_connection

socket.socket = OfflineSocket
socket.create_connection = _blocked_create_connection
suite = unittest.defaultTestLoader.discover("tests", pattern="test_metric_statistics.py")
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() else 1)
PY
```

Change the discovery pattern to an actual test filename when investigating a failure.
Do not use the historical live runners as substitutes for unit tests.

## 2. Complete test inventory

The test modules are organized by the layer they validate. The counts below are
the test method inventory at documentation time; the actual current unittest run
is authoritative. These tests are in addition to the repository-level archive,
link and byte-derivation checks in the CI script.

### Corpus, configuration and benchmark

| Test module | Test methods | Principal coverage |
| --- | ---: | --- |
| [test_config.py](test_config.py) | 7 | Configuration validation, missing/invalid settings, secret redaction, separation of RAG and Lehmus credentials. |
| [test_document_inventory.py](test_document_inventory.py) | 12 | Recursive deterministic discovery, metadata/hash extraction, duplicate/unreadable PDFs, protected output paths. |
| [test_catalog_analysis.py](test_catalog_analysis.py) | 14 | Workbook headers, malformed rows, formulas and identifiers, categories, ambiguous matches and title-prefix logic. |
| [test_document_validation.py](test_document_validation.py) | 19 | Page extraction, corrupt/missing/changed files, content hashes, title normalization and identity/eligibility safeguards. |
| [test_document_sampling.py](test_document_sampling.py) | 13 | Eligibility, deterministic seed, category coverage, imbalance allocation, infeasible and duplicate input rejection. |
| [test_question_design.py](test_question_design.py) | 11 | Exact taxonomy/difficulty quotas, stable IDs, source/category coverage, multi-document design and metric applicability. |
| [test_question_generation.py](test_question_generation.py) | 18 | Prompt fingerprints/routing, structured parsing, source quote checks, candidate schema, secrets and generation workflow. |
| [test_dataset_validation.py](test_dataset_validation.py) | 8 | Exact claim coverage, uncertain/pending decisions, numerical review completeness, wording/fingerprint correspondence and cumulative journal accounting. |
| [test_dataset_finalization.py](test_dataset_finalization.py) | 5 | Final metric policy, latest matching validation fingerprint, exact exception provenance, schema and deterministic serialization. |

### API transport and Ragas

| Test module | Test methods | Principal coverage |
| --- | ---: | --- |
| [test_rag_client.py](test_rag_client.py) | 23 | Exact route/payload, cache and fresh-trial identities, malformed HTTP200/empty generation handling, retries and persistent request accounting. |
| [test_rag_collection.py](test_rag_collection.py) | 13 | Frozen dataset and request correspondence, tamper rejection, generation/retrieval parsing and approved collection evidence. |
| [test_ragas_evaluation.py](test_ragas_evaluation.py) | 38 | Prepared frozen inputs, embedded Unicode separators, response hashes/sanitization, metric routing, applicability, transport/cache/checkpoint and recovery behavior. |
| [test_secondary_calibration.py](test_secondary_calibration.py) | 2 | Fixed synthetic calibration plan coverage, unique IDs and expectations/observations. |
| [test_judge_analysis.py](test_judge_analysis.py) | 6 | Matched statistics, tied ranks and constant correlations, numerical field context, duplicate keys and snapshot reconstruction. |

### Black-box system experiments

| Test module | Test methods | Principal coverage |
| --- | ---: | --- |
| [test_system_analysis.py](test_system_analysis.py) | 8 | Distributions, missing observations, duplicate text, source alias matching, source misses and independent archive pins. |
| [test_system_functionality.py](test_system_functionality.py) | 9 | Exact edge inputs/routes, semantic versus HTTP success, auth/server stop and raw evidence. |
| [test_system_functionality_continuation.py](test_system_functionality_continuation.py) | 10 | Pinned partial run, exact remaining pairs, narrow known-error exception, ledger identities and stop behavior. |
| [test_system_functionality_expansion.py](test_system_functionality_expansion.py) | 7 | Expanded design, blank-case behavior, unrelated server failure, retry budget and ledger gate. |
| [test_system_retrievability.py](test_system_retrievability.py) | 8 | Fixed title probes, prior evidence, exact payload/hits, valid empty vs invalid results and budget. |
| [test_system_retrievability_expansion.py](test_system_retrievability_expansion.py) | 6 | Fixed metadata/topic strategy, missing versus valid miss, partial runs, ledger and output-directory gate. |
| [test_system_consistency.py](test_system_consistency.py) | 11 | Fixed strata, comparable prior baseline, missing versus empty, overlap interpretation and complete trial comparison. |
| [test_system_consistency_expansion.py](test_system_consistency_expansion.py) | 5 | Expanded design and corrected prior, fresh identities, combined metrics and stop/ledger/directory guards. |
| [test_system_paraphrase.py](test_system_paraphrase.py) | 7 | Matched cohort, applicability, exact variant payloads, partial evidence and cap protection. |
| [test_system_multilingual.py](test_system_multilingual.py) | 3 | Representative fixed translations, separate response-language handling and each variant/route exactly once. |
| [test_system_source_explicit.py](test_system_source_explicit.py) | 3 | Source-named variants preserve frozen originals, missing denominator and exact variant-only dispatch. |
| [test_system_robustness_analysis.py](test_system_robustness_analysis.py) | 2 | Verified robustness metrics and denominators, functionality closure and CSV accounting. |

### Archive integrity, export and final analytics

| Test module | Test methods | Principal coverage |
| --- | ---: | --- |
| [test_baseline_integrity.py](test_baseline_integrity.py) | 8 | Cross-artifact consistency, canonical selection, safe/idempotent restoration, modified hashes, symlink rejection and supplementary provenance. |
| [test_historical_paths.py](test_historical_paths.py) | 3 | Descriptive/legacy identity equivalence, reversible unique mapping and ambiguous directory rejection. |
| [test_review_export.py](test_review_export.py) | 8 | Approved export presets, JSONL sanitization, decoded/encoded transport redaction and large UTF-8 round trips. |
| [test_evidence_export.py](test_evidence_export.py) | 3 | Exact secret/encoded-body checks, package manifest tampering and precise request view with retry identity. |
| [test_evidence_consolidation.py](test_evidence_consolidation.py) | 4 | Baseline/canonical denominators, trial and pair links, diagnostics/accounting and deterministic conflict-safe serialization. |
| [test_metric_statistics.py](test_metric_statistics.py) | 7 | Applicability, missing-vs-zero, empty strata, pairing/ties, calibration/sensitivity and output integrity. |
| [test_integrated_analysis.py](test_integrated_analysis.py) | 7 | Baseline/functionality, retrieval associations, paired robustness, case evidence, readiness, safe serialization and figure rendering/verification. |

## 3. What is tested and what is not

### Synthetic and mocked tests

Small generated PDFs/workbooks and JSON/JSONL fixtures allow repeatable checks of
parsing, input validation, duplicate handling, path safety and structural rules.
Mocked HTTP transports simulate success, invalid body, authentication, retries,
rate limits and server failures without using the target service. Test assertions
check exact payload and identity behavior, cumulative request caps, absence of
fabricated observations, and refusal to overwrite existing output identities.
A mocked successful response is not a new measured service result.

### Frozen-evidence regression tests

Selected tests use the approved snapshots under `review/`. The restoration helper
verifies the manifest and ordered parts and writes reconstructed logical files into
temporary directories. This permits testing actual historical inputs without
requiring ignored private files in a clean clone. Frozen data, expected hashes
and raw response bytes are never edited to make a test pass.

The canonical and analytical tests cover the distinctions among answerable and
unanswerable metrics, failed/missing/not-applicable statuses, matched question
denominators, judge roles, repeated trials, source hits, selected diagnostic cases
and exact derived evidence. For figure checks the renderer uses deterministic
pinned chart data and verifies produced bytes against its manifest.

### Repository-wide verification beyond unittest

The [offline entry point](../scripts/verify_offline.sh) also checks:

- Locked installation and Ruff lint/format.
- Required directory documentation, archive names and relative documentation links.
- Frozen benchmark, response and judge-input/score fingerprint consistency.
- All 36 archive directories, 195 logical artifacts and 416 physical parts.
- Canonical score reconstruction (1,113 rows) and zero-call derivation of 17 final artifacts.
- Independent readable evidence export containing 645 historical target attempts and 20 figure binaries.

The test suite cannot establish population-level correctness, current live service
availability, independent human ground truth, copyright permissions or production
readiness. Those limitations belong in the scientific interpretation.

## 4. Add new regression tests

Use `test_<component>.py`, unittest.TestCase or IsolatedAsyncioTestCase as appropriate,
and descriptive test method names. Keep tests deterministic and isolated with
TemporaryDirectory or mocks; do not require actual .env values or network calls.
Prefer explicit assertions of status, input/output identity and denominator rather
than broad success-only checks. Include negative cases:

- Invalid/missing values, malformed response shapes, ambiguous identity and unsafe paths.
- Cache hits versus actual new attempts, bounded retries, stop conditions and ledger integrity.
- Missing, undefined, failed and not-applicable scores versus observed zero.
- Frozen hash mismatch, duplicate records, conflicting output and source provenance.
- Exact input/response/metric linkage and reproducible serialization.

When introducing a new experiment, test its exact protocol and payloads, partial
results, budget, provenance, source matching and matched analysis before any live
execution. Historical fixtures must stay immutable; new fixtures must have their
own explicit identity.

## 5. Troubleshooting and continuous integration

If dependencies are missing, synchronize the locked environment before setting
UV_OFFLINE. If a test fails because an ignored private file is absent, use the
approved archive-restoration fixture pattern rather than committing private data.
If the connection guard fails, inspect the code path and replace unintended live
transport with a fixture/mock. If a hash fails, investigate source and derived bytes;
never change a pinned hash merely to accept an unexpected result.

GitHub Actions uses [offline-verify.yml](../.github/workflows/offline-verify.yml)
to run the same shell entry point on pushes and pull requests. The
[runner smoke workflow](../.github/workflows/runner-smoke.yml) checks runner
execution separately. An absent CI job is not evidence that tests passed.
A successful CI run verifies the checked commit; consult the current run rather
than a historical status statement.

Before committing:
```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
bash scripts/verify_offline.sh
```
