# Review: immutable scientific evidence archive

[Project home](../README.md) · [Data lifecycle](../data/README.md) · [Experiment catalog](../docs/experiments/README.md) · [Results](../results/README.md)

## Why this directory exists

This is the authoritative tracked evidence store for the completed LiteratureExplorer
study. It holds reviewed benchmark records, approved cached responses, score records,
experiment protocols/configurations, intermediate investigations and derived analyses.
The raw and normalized evidence is preserved so that another authorized researcher
can reproduce results without the original APIs, credentials or source PDF collection.

There are **36 archive directories, 195 logical artifacts and 416 physical parts**.
Not every archive represents a new live experiment: some preserve pilots, partial
runs, corrected analysis, calibration or later approval of the same observations.
The completed target experiment total is **645 HTTP attempts**, not the sum of all
records appearing across every version of an archive. Never double-count earlier
and approved score checkpoints or reused baseline observations.

The descriptive directory names are navigation names. Original logical filenames
and historical identifiers embedded in approved bytes remain unchanged. The
[historical identifier mapping](../docs/provenance/evidence-archives.md) and
[resolver implementation](../src/literature_eval/historical_paths.py) retain
compatibility with the original fingerprints.

## 1. Archive anatomy and integrity contract

```text
review/
├── README.md
├── frozen-benchmark/
│   ├── manifest.json
│   ├── final_evaluation_dataset.part001.jsonl
│   ├── final_evaluation_dataset.part002.jsonl
│   ├── ...
│   └── final_rag_requests.jsonl
├── baseline-responses/
│   ├── manifest.json
│   ├── rag_raw_responses.part001.jsonl
│   └── ...
└── ...                         # Other named immutable snapshots
```

Each manifest declares the original artifact name, ordered parts, byte count and SHA-256
fingerprint. Large JSONL files are split only for storage. Reconstruct in manifest
order as raw bytes; do not insert separators, normalize newlines, rewrite JSON, change
encoding or sort records. A successful parse does not establish a matching fingerprint.

The verifier rejects changed bytes, unsafe paths, symlinked snapshots/targets and
conflicting destinations. The full repository verifier additionally rejects undeclared
files inside each snapshot. This root README is documentation, not a snapshot member.

## 2. Reconstruct the evidence

Run all commands from the original repository root with the locked environment.

```bash
uv sync --locked --python 3.11
export UV_OFFLINE=1

# Materialize the complete analysis evidence with readable filenames.
uv run --locked python scripts/export_evidence.py \
  --destination dist/evaluation-evidence --internal-preview

# Restore selected original logical artifacts, retaining historical filenames.
uv run --locked python scripts/restore_frozen_artifacts.py \
  --snapshot frozen-benchmark --snapshot baseline-responses \
  --destination dist/restored-evidence

# Verify selected artifacts without writing them.
uv run --locked python scripts/restore_frozen_artifacts.py \
  --snapshot integrated-analysis \
  --destination dist/verification-preview --verify-only
```

The standard readable export retains the analysis dependency closure (33 snapshots),
rather than all 36 historical snapshots. To inspect benchmark development separately,
restore `benchmark-validation`. All 36 remain available in this repository.
Restoring selected snapshots writes full logical files under
`dist/restored-evidence/<snapshot-name>/` and never modifies the tracked evidence.

For full verification:

```bash
bash scripts/verify_offline.sh
```

This validates all 36 archives, frozen score/input pins, 17 fresh analytical artifacts
and the independently reconstructed evidence package. It performs no target, judge or
embedding requests. Installation may access dependency registries.

## 3. Complete archive catalog

Every archive below links to its exact manifest. Physical part counts exclude the manifest.
Use the manifest for the complete ordered artifact inventory and expected hashes.

### Corpus and baseline

| Archive | Purpose | Physical parts |
| --- | --- | ---: |
| [pre-analysis-audit](pre-analysis-audit/manifest.json) | Historical baseline integrity audit before the black-box study. | 4 |
| [benchmark-validation](benchmark-validation/manifest.json) | Selected papers, validated content identities, candidate construction, source/semantic/PDF reviews, corrections and revalidation. | 35 |
| [frozen-benchmark](frozen-benchmark/manifest.json) | Authoritative final 100 questions, question-only inputs, manifest, distributions and exceptions. | 9 |
| [baseline-collection-intermediate](baseline-collection-intermediate/manifest.json) | Intermediate collection evidence, kept for historical provenance rather than counted as a second baseline. | 7 |
| [baseline-responses](baseline-responses/manifest.json) | Approved 200 baseline attempts: raw transport copies, parsed responses, request journal, summary, configuration and observed schema. | 28 |

### Ragas and judge evidence

| Archive | Purpose | Physical parts |
| --- | --- | ---: |
| [dual-judge-approved](dual-judge-approved/manifest.json) | Approved dual-judge evaluation records and recovered applicable scores. | 23 |
| [judge-analysis-final](judge-analysis-final/manifest.json) | Final judge analysis and calibration/diagnostic provenance used by downstream analysis. | 1 |
| [judge-analysis-initial](judge-analysis-initial/manifest.json) | Initial paired analysis and numerical/abstention diagnostics. | 1 |
| [judge-analysis-revised](judge-analysis-revised/manifest.json) | Revised judge analysis and evidence audit. | 1 |
| [primary-judge-approved](primary-judge-approved/manifest.json) | Approved primary full evaluation and recovery evidence. | 16 |
| [primary-judge-calibration](primary-judge-calibration/manifest.json) | Synthetic primary methodology calibration and structured abstention/direct relevancy checks. | 2 |
| [primary-judge-initial](primary-judge-initial/manifest.json) | Historical initial full primary evaluation records. | 16 |
| [primary-judge-pilot-refined](primary-judge-pilot-refined/manifest.json) | Refined pilot and corrected token-budget execution; successful earlier checkpoints preserved. | 24 |
| [primary-judge-pilot](primary-judge-pilot/manifest.json) | Original six-question primary pilot; includes output truncation/failures and initial metric checkpoints. | 23 |
| [ragas-inputs](ragas-inputs/manifest.json) | Prepared Ragas input records, preserving independent retrieval and generation-associated contexts. | 17 |
| [relevancy-sensitivity-corrected](relevancy-sensitivity-corrected/manifest.json) | Approved corrected Answer Relevancy sampling results; original scores remain available. | 24 |
| [relevancy-sensitivity-initial](relevancy-sensitivity-initial/manifest.json) | Initial reverse-generation sensitivity work, before corrected completion. | 20 |
| [secondary-judge-calibration](secondary-judge-calibration/manifest.json) | Secondary synthetic calibration fixtures and observed metric behavior. | 3 |
| [secondary-judge-initial](secondary-judge-initial/manifest.json) | Historical initial secondary evaluation records. | 23 |

### System experiments

| Archive | Purpose | Physical parts |
| --- | --- | ---: |
| [baseline-system-analysis](baseline-system-analysis/manifest.json) | Offline baseline success, latency, context comparison and expected-source observations. | 2 |
| [functionality-initial](functionality-initial/manifest.json) | Original partial edge-input run, including retained failed attempt and retry. | 5 |
| [functionality-continuation](functionality-continuation/manifest.json) | Remaining initial cases under the documented narrow continuation rule. | 5 |
| [functionality-expanded](functionality-expanded/manifest.json) | Eight additional inputs on both routes, 16 new attempts. | 5 |
| [retrievability-filename-title](retrievability-filename-title/manifest.json) | 40 retrieval-route filename/title probes. | 8 |
| [retrievability-metadata-topic](retrievability-metadata-topic/manifest.json) | 80 additional metadata and topic queries (40 papers × two strategies). | 13 |
| [repeatability-initial](repeatability-initial/manifest.json) | Ten frozen questions, two fresh trials per route. | 10 |
| [repeatability-corrected](repeatability-corrected/manifest.json) | Offline corrected comparisons of original repeatability records; no new target calls. | 2 |
| [repeatability-expanded](repeatability-expanded/manifest.json) | 20 additional questions, two fresh trials per route. | 16 |
| [paraphrase-robustness](paraphrase-robustness/manifest.json) | 30 meaning-preserving variants on both routes, 60 attempts. | 13 |
| [multilingual-robustness](multilingual-robustness/manifest.json) | 20 questions in Finnish and Persian, both routes, 80 attempts. | 17 |
| [source-explicit-robustness](source-explicit-robustness/manifest.json) | 20 source-named variants on both routes, 40 attempts. | 11 |
| [system-synthesis](system-synthesis/manifest.json) | Primary aggregate system experiment evidence and accounting. | 2 |
| [supplementary-system-synthesis](supplementary-system-synthesis/manifest.json) | Supplementary functionality, source-transition and robustness synthesis. | 3 |

### Integrated analysis

| Archive | Purpose | Physical parts |
| --- | --- | ---: |
| [consolidated-evidence](consolidated-evidence/manifest.json) | Linked baseline, canonical scores, functionality, retrieval probes, robustness trials and pairs. | 16 |
| [metric-statistics](metric-statistics/manifest.json) | Overall/subgroup distributions, matched judge pairs, agreement and statistical summary. | 6 |
| [integrated-analysis](integrated-analysis/manifest.json) | Integrated system diagnostics, selected failures, readiness and exact chart inputs. | 5 |

## 4. Where to find the required evidence

| Question | Authoritative logical artifact | Archive |
| --- | --- | --- |
| What were the final test questions and references? | final_evaluation_dataset.jsonl | [frozen-benchmark](frozen-benchmark/manifest.json) |
| What exact questions were sent in the baseline? | final_rag_requests.jsonl | [frozen-benchmark](frozen-benchmark/manifest.json) |
| What were the original approved response bodies? | rag_raw_responses.jsonl | [baseline-responses](baseline-responses/manifest.json) |
| What did parsing produce? | rag_collection_results.jsonl | [baseline-responses](baseline-responses/manifest.json) |
| What was the request status/timing? | rag_http_events.jsonl | [baseline-responses](baseline-responses/manifest.json) |
| Which papers and candidate evidence were used? | selected_documents.jsonl, validated_document_manifest.jsonl, question_generation_candidates.jsonl | [benchmark-validation](benchmark-validation/manifest.json) |
| What was supplied to Ragas? | ragas_evaluation_inputs.jsonl | [ragas-inputs](ragas-inputs/manifest.json) |
| What is the approved per-question score view? | canonical_scores.jsonl | [consolidated-evidence](consolidated-evidence/manifest.json) |
| What is the complete statistical analysis? | Overall, subgroup, judge-pair and agreement artifacts | [metric-statistics](metric-statistics/manifest.json) |
| Where are individual diagnostic cases and readiness? | Failure cases, readiness, system analysis and chart data | [integrated-analysis](integrated-analysis/manifest.json) |

### Raw response evidence for each live experiment

| Experiment | Raw attempts | Archive(s) |
| --- | ---: | --- |
| Baseline | 200 | [baseline-responses](baseline-responses/manifest.json) |
| Functionality | 25 | [initial](functionality-initial/manifest.json), [continuation](functionality-continuation/manifest.json), [expanded](functionality-expanded/manifest.json) |
| Retrievability | 120 | [filename/title](retrievability-filename-title/manifest.json), [metadata/topic](retrievability-metadata-topic/manifest.json) |
| Repeatability | 120 | [initial](repeatability-initial/manifest.json), [expanded](repeatability-expanded/manifest.json) |
| Paraphrase | 60 | [paraphrase-robustness](paraphrase-robustness/manifest.json) |
| Multilingual | 80 | [multilingual-robustness](multilingual-robustness/manifest.json) |
| Explicit source | 40 | [source-explicit-robustness](source-explicit-robustness/manifest.json) |
| Total | 645 | Includes the functionality retry |

The normalized comparison corrections are not additional raw requests. The exporter
reconstructs each experiment's original approved raw bodies, status and request provenance
as `raw_responses.jsonl`, and creates the exact attempt payload view in
`requests.jsonl`. Raw baseline records are approved sanitized transport copies, not
unredacted private HTTP logs. A record may carry encoded body content as well as decoded
text; both are evidence, not independent responses.

## 5. How to follow a single question

After exporting, begin with `benchmark/test_set.jsonl`, select a question ID, inspect the
reference and source/page evidence, then use the experiment's `requests.jsonl` and
`normalized_responses.jsonl`. Match the raw record ID, endpoint and trial/retry identity
in `raw_responses.jsonl`. Check the judge role, metric, status and input provenance in
`evaluation/canonical_scores.jsonl`. The integrated failure-case records link selected
diagnostics back to these observations.

For example, with jq installed:

```bash
jq -c 'select(.question_id == "Q-090")' dist/evaluation-evidence/benchmark/test_set.jsonl
jq -c 'select(.question_id == "Q-090")' dist/evaluation-evidence/experiments/baseline/raw_responses.jsonl
jq -c 'select(.question_id == "Q-090")' dist/evaluation-evidence/evaluation/canonical_scores.jsonl
```

Read JSONL using physical LF separators, not a Unicode-aware splitlines operation that
can misinterpret embedded separators as records.

## 6. Preservation and responsible use

- Do not edit archive parts, manifests or pinned hashes; an integrity failure must be investigated.
- A newly approved experiment needs a new reviewed identity, protocol and recorded provenance.
- Restoration and export do not imply permission to publish. These records contain paper excerpts and model responses.
- Keep original PDFs, workbook, private endpoints, credentials, unredacted transport and local caches outside Git.
- The configured-secret scan is not a comprehensive confidentiality/source-rights audit.
- Preserve failures, N/A, unresolved records, retries and earlier versions; do not turn missing observations into zeros.
- Evidence hashes establish byte identity, not independent human validation or correctness.

See [archive integrity implementation](../src/literature_eval/artifact_integrity.py),
[restoration script](../scripts/restore_frozen_artifacts.py),
[exporter](../scripts/export_evidence.py) and [scientific report](../docs/results/evaluation-report.md).
