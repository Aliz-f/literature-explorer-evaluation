# LiteratureExplorer — readable evidence export

Private, reproducible research evidence derived from immutable review snapshots. The original
evaluation measures RAG output quality and external API behavior; no new model calls are
needed to inspect or recompute results.

## Reproduce from this directory

Requires Python 3.11 and uv.

```bash
uv sync --locked --python 3.11
UV_OFFLINE=1 uv run --locked python scripts/verify_evidence.py
```

Dependency installation may access registries. Verification checks the file manifest, exact
data exports, all 645 raw attempt records, 17 analysis artifacts and 20 figure binaries.
It blocks outbound network connections during analysis. It reproduces cached-score analysis,
not a new model-based evaluation. The original source code and pinned protocol JSON remain
available under src/ and docs/. Detailed methodology and scientific findings are maintained
in the authorized project's main documentation.

## File layout

- benchmark/test_set.jsonl — full frozen 100-question set, types, difficulties, references and source metadata.
- benchmark/requests.jsonl — question IDs and original query texts.
- benchmark/ — frozen dataset summary, manifest, distribution and documented exceptions.
- experiments/baseline/ — original 200 raw attempts.
- experiments/functionality/{initial,continuation,expanded}/ — 25 attempts.
- experiments/retrievability/{filename-title,metadata-topic}/ — 120 attempts.
- experiments/repeatability/{initial,expanded}/ — 120 attempts.
- experiments/paraphrase/ — 60 attempts.
- experiments/multilingual/ — 80 attempts.
- experiments/source-explicit/ — 40 attempts.
- evaluation/inputs.jsonl and canonical_scores.jsonl — prepared Ragas data and 1,113 canonical rows.
- results/evidence/ — all 17 approved analytical artifacts under descriptive names, including metric-overall.jsonl, metric-subgroups.jsonl, judge-agreement.jsonl, system-analysis.json, failure-cases.jsonl, readiness.json and chart-data.json.
- figures/ — ten reproducible PNG/PDF figure pairs and figure manifest.
- review/ — immutable complete snapshot groups required for original offline computations.
- manifest.json — size and SHA-256 of every staged file; audit.json records audit scope.

Each live experiment directory contains six files: requests.jsonl, raw_responses.jsonl,
normalized_responses.jsonl, http_events.jsonl, configuration.json and summary.json.
Where the original study has a separate literal protocol, protocol.json is also copied.
Requests retain exact payload, route, record ID, question ID and retry index. Raw responses
retain approved cached bodies and status. Baseline raw transport data is the approved
sanitized review copy rather than original unsanitized transport bytes. Normalized and raw
files are exact reconstructed original artifacts. Derived request views are checked against
raw records. The same records in the pinned review archives are not additional observations.

The source papers, private credentials, untracked caches and Git history are not included.
Evidence contains paper excerpts and model responses; keep private unless rights and
confidentiality review explicitly authorize distribution. Automated credential scanning
does not establish publication clearance or independent human grading.
