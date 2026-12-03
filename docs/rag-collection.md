# LiteratureExplorer response collection

Phase 2 collects black-box responses from the two authorized routes only. It never sends question
IDs, reference answers, evidence, labels, expected behaviour, model names, or generation settings.
The generation request contains only one user message; the retrieval request contains only the
question query.

Before loading credentials or permitting a request, the collector verifies the approved SHA-256
fingerprints of both frozen files, checks exactly 100 request records, requires their fields to be
exactly `question_id` and `question`, and compares every request with the finalized dataset. Any
mismatch stops execution. Phase 2 does not modify or regenerate either dataset.

The following pilot collection command is historical and must not be rerun. The offline preflight
remains safe:

```bash
uv run python -m literature_eval.rag_collection --pilot --dry-run
```

The approved pilot IDs are Q-001, Q-021, Q-046, Q-066, Q-081 and Q-091, one for each question
type. `--full-collection` implements the later 100-question mode but must not be used in Phase 2.2.
Repeated `--question-id` options can narrow the explicitly selected mode. Default execution is
refused unless `--pilot` or `--full-collection` is supplied.

The hardened client uses one reusable `httpx.AsyncClient`, does not follow redirects, and shares a
maximum of two in-flight requests across both routes and cooperating processes. Every actual
dispatch is first reserved in one authoritative, cross-process locked ledger. Initialize it once
with `scripts/initialize_target_budget.py`; missing, corrupt or inconsistent state fails closed.
The ledger starts at the approved 200 historical attempts and has a fixed cap of 900. Selecting a
different experiment output directory cannot reset it. HTTP 429, 502 and other bounded transient
statuses receive delayed retries. A valid `Retry-After` is respected; a delay beyond the configured
waiting threshold defers/stops rather than sleeping indefinitely or retrying early. Authentication
and permanent errors are not retried, and bounded transport/protocol failures stop collection.

New experiment responses are cached by experiment ID, logical test-case ID, trial ID, endpoint,
exact payload fingerprint, input fingerprint and a non-secret target-service identity. `--resume`
reuses the same completed trial with zero calls; a different explicit trial is fresh. Legacy cache
keys remain readable, and frozen baseline entries are not rewritten. Raw response
bytes are retained as base64 alongside decoded text, status and safe request metadata. The
client records transport, HTTP, JSON, schema, meaningful-content and application success
separately. Malformed HTTP 200 responses and empty generations are preserved but never cached as
successful checkpoints. Structurally valid empty retrieval is valid. The retrieval parser is
conservative: unknown shapes are reported, not guessed. Retrieval chunks are
always marked as originating from the independent `/v1/context` call unless contexts are separately
present in the actual generation response.

Frozen Phase 2 files under `data/private/` are read-only to the supported collector. Any later
experiment must use a new output directory plus explicit `--experiment-id` and `--trial-id`.
Queue wait, actual HTTP latency, retry/backoff, and logical end-to-end duration are recorded
separately. Historical Phase 2 latency values retain their original semantics. The experiment
event journal remains separate from the authoritative global ledger and every Lehmus journal.
Use the private review exporter after inspecting new outputs:

```bash
# Syntax for a separately approved future experiment; do not run during this audit.
uv run --locked python -m literature_eval.rag_collection --full-collection --resume \
  --experiment-id EXPERIMENT_ID --trial-id TRIAL_ID \
  --private-dir data/private/experiments/EXPERIMENT_ID/TRIAL_ID
```

`RAG_SERVICE_ID` may name the target with a short non-secret identifier for cache provenance; it
must never contain the private base URL or credentials.

```bash
uv run python scripts/export_review_artifacts.py --phase 2.2
```

The exporter recursively sanitizes every future phase, including decoded base64 response bodies,
while leaving local originals unchanged. An existing snapshot identity is immutable: identical
reproduction is idempotent and conflicting content requires a new identity. The working repository
and every review snapshot remain private.

## Phase 2.2 pilot observation

The approved pilot completed with 12 actual attempts, no retries, and HTTP/parsing success for all
six generation and six retrieval responses. Generation objects exposed root-level `contexts` and
`sources` in addition to the OpenAI-compatible `choices` and `usage` fields, so actual generation
contexts are available for this pilot. Retrieval objects contained `query` and an ordered
`contexts` list; each observed list had five chunks with `text`, `source`, `score`, and `page`
fields. These observations describe only the six pilot responses. The independent retrieval
contexts are retained separately and are not assumed to be the contexts used for generation.
