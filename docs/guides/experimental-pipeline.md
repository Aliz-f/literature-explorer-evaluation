# Experimental pipeline — from corpus to scientific analysis

The repository has two modes: **reproduce the completed study offline** (recommended and
fully verified), and **conduct a new authorized study** (requires original input material,
credentials, new protocol and accounting; not a replay of the immutable study).
The steps below document the actual original interfaces; historical live commands are shown
as commented examples rather than instructions to repeat 645 requests.

## 0. Set up

```bash
git clone https://github.com/Aliz-f/literature-explorer-evaluation.git
cd literature-explorer-evaluation
uv python install 3.11
uv sync --locked --python 3.11
```

For offline reproduction, proceed directly to the [reproduction guide](reproduce.md). For new
authorized work, use a distinct workspace and obtain the source documents and catalog. The
original private inputs were under `data/source_papers/` and
`data/private/AI Engineering Literature.xlsx` (original filename, configurable via CLI).
Create a local `.env` from `.env.example` only if it does not exist. Fill in the two service
URLs, API keys and evaluation model IDs locally. No credential values are in this repository.
The historical implementation is pinned to the original dataset and approval fingerprints;
new data/protocols require review and corresponding new pins rather than bypassing checks.

## 1. Inventory, normalize, validate and sample the corpus

```bash
uv run --locked python -m literature_eval.document_inventory
uv run --locked python -m literature_eval.catalog_analysis --source-dir data/source_papers
uv run --locked python -m literature_eval.document_validation --verify-hashes
uv run --locked python -m literature_eval.document_sampling --sample-size 40 --seed 42
```

Read [corpus preparation](../methodology/corpus-preparation.md) for all arguments, exact output
files, catalog reconciliation, duplicate handling, page extraction and seeded coverage sampling.
The original corpus contains 183 PDFs, 180 distinct contents, and 40 selected documents.

## 2. Design and freeze the benchmark

```bash
uv run --locked python -m literature_eval.question_design \
  --methodology-output data/private/question-design-generated.md \
  --evaluation-schema-output data/private/evaluation-question-generated.schema.json \
  --specification-schema-output data/private/question-specification-generated.schema.json
uv run --locked python -m literature_eval.question_generation --dry-run
# Historical live interfaces:
# uv run --locked python -m literature_eval.question_generation --pilot
# uv run --locked python -m literature_eval.question_generation --resume
# Review candidates, source evidence, numerical PDF checks and unanswerable investigations.
# After generating candidate records:
# uv run --locked python -m literature_eval.dataset_validation --offline
# uv run --locked python -m literature_eval.dataset_validation --pilot
# uv run --locked python -m literature_eval.dataset_validation --resume --maximum-total-api-attempts 200 --max-concurrent-requests 2
# Finalize only after the documented validation/exception gates:
# uv run --locked python -m literature_eval.dataset_finalization
```

The explicit question-design output paths keep the generated methodology and schemas local,
without overwriting tracked files. [Question design](../methodology/question-design.md), [generation](../methodology/question-generation.md),
[validation](../methodology/benchmark-validation.md) and [freeze](../methodology/benchmark-freeze.md)
define the source/page evidence, review steps, schemas, expected behaviors and exact prerequisites.
A genuinely new dataset cannot be created by changing the frozen IDs or silently accepting
failed validations. Use the existing frozen benchmark for offline reproduction.

## 3. Collect target responses

See [response collection](../methodology/response-collection.md). The collector joins exact
question text and approved dataset hashes, sends only the question, caches responses and records
attempts, status, latency, request identity and raw bodies. Respect the shared ledger and
bounded retries. Do not initialize a fresh ledger from the old 200-attempt journal to bypass
the actual 645-attempt accounting.

```bash
# Historical preflight syntax; requires approved local input files restored at expected paths:
# uv run --locked python -m literature_eval.rag_collection --pilot --dry-run
# Separately approved experiment only:
# uv run --locked python -m literature_eval.rag_collection --full-collection --resume --experiment-id EXPERIMENT_ID --trial-id TRIAL_ID --private-dir data/private/experiments/EXPERIMENT_ID/TRIAL_ID
```

## 4. Evaluate output quality

[Metric methodology](../methodology/ragas-evaluation.md) defines Ragas 0.4.4, context routing,
five metrics, two judges, calibration, retries, score recovery and corrected answer relevancy.
Restore only approved data into a separate destination; see the restoration tool help and
the offline reproduction guide. Private original transport bytes and source caches are not
included. Historical command syntax:

```bash
# uv run --locked python -m literature_eval.ragas_evaluation --prepare-only
# uv run --locked python -m literature_eval.ragas_evaluation --pilot --judge primary --dry-run
# uv run --locked python -m literature_eval.ragas_evaluation --pilot --judge primary --resume
# uv run --locked python -m literature_eval.ragas_evaluation --full-evaluation --judge primary --resume
# uv run --locked python -m literature_eval.ragas_evaluation --full-evaluation --judge secondary --resume
```

The corrected reverse-generation sampling and calibration scripts are described in the
[judge evaluation review](../results/judge-evaluation-review.md). Canonical score reconstruction
uses the approved active records, not arbitrary averages over all historical runs.

## 5. Evaluate the overall system

The [experiment catalog](../experiments/README.md) provides exact cohort inputs, protocols,
normalized and raw responses, measured results and CLI module names. Original live runners
are frozen historical interfaces; `--dry-run` and `--execute` are documented in the relevant
protocols. Do not replay completed experiments. All cached system diagnostics can be reproduced
without credentials via `system_analysis`, `system_experiment_synthesis` and `system_robustness_analysis`.

## 6. Reconstruct evidence, statistics and visuals

```bash
export UV_OFFLINE=1
uv run --locked python scripts/build_canonical_results.py --output results/private/canonical
uv run --locked python -m literature_eval.evidence_consolidation
uv run --locked python -m literature_eval.metric_statistics
uv run --locked python -m literature_eval.integrated_analysis
uv run --locked python -m literature_eval.evaluation_visualization
bash scripts/verify_offline.sh
```

These are the supported end-to-end offline steps. See [scientific results](../results/evaluation-report.md)
and [reproduction](reproduce.md) for exact evidence locations, limitations and the readable export.
