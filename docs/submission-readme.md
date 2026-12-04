# LiteratureExplorer — evaluation submission staging

This package is prepared for the AI Engineering Assignment 2 assessor. It is not a public release.
The report and appendix are drafts until Phase 6.7. No source papers or original assignment
instructions are included. The retained review snapshots are the minimum complete pinned
snapshot groups required by the existing offline analysis; they include cached evaluation
records and source excerpts. Use only in the authorized course context.

## Reproduce results (no API keys or live calls required)

Requires Python 3.11 and uv. From the extracted package root:

```bash
uv sync --locked --python 3.11
UV_OFFLINE=1 uv run --locked python scripts/verify_submission.py
```

Dependency installation may access package registries; the verification script disables outbound
IPv4/IPv6 connections before recomputing the original Phase 5 evidence, statistics and final
analysis. It verifies the package manifest, raw response count and frozen exports (7 + 5 + 5).
This reproduces analysis from approved cached judge scores, not fresh judge outputs.
The original Ragas implementation (0.4.4) and black-box client code are under src/literature_eval.
Fresh evaluation is not required and must not be run with course credentials without permission.

## Data

- data/test_set.jsonl: the exact frozen 100-question evaluation dataset, including types,
  references and source metadata; 90 answerable, 10 unanswerable.
- data/experiment_inputs/: original baseline request set and system test protocols.
- raw_responses/: one reconstructed JSONL per live archive; raw body text/base64, request
  payload/route, status, elapsed time and record ID. 645 historical attempts, including retry.
  Baseline data is the approved sanitized review copy, not private original transport bytes.
- results/evidence/: consolidated evidence, canonical score rows, statistics, failure cases,
  chart data and readiness decision. Individual judge score provenance links to review/.
- review/: unchanged pinned snapshot parts needed for deterministic reproduction; direct data
  exports above are byte-identical reconstructed artifacts, not independent observations.
- report/: Markdown report and appendix drafts, six selected figure pairs and their manifest.
- docs/: metric methodology, test-set design and frozen input/protocol manifests.
- manifest.json: size and SHA-256 of every staged file; generated only after successful
  staging audit. audit.json describes audit scope and unresolved human review.

The package excludes Git history, private inputs/caches, source PDFs, course originals, local
logs, .env, private keys, CI configuration and unrelated review snapshots. Do not publish this
package: required raw responses and test references may contain paper excerpts. Course-authorized
submission and source-sharing review are separate from automated secret scanning.
