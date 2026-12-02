# LiteratureExplorer response collection

Phase 2 collects black-box responses from the two authorized routes only. It never sends question
IDs, reference answers, evidence, labels, expected behaviour, model names, or generation settings.
The generation request contains only one user message; the retrieval request contains only the
question query.

Before loading credentials or permitting a request, the collector verifies the approved SHA-256
fingerprints of both frozen files, checks exactly 100 request records, requires their fields to be
exactly `question_id` and `question`, and compares every request with the finalized dataset. Any
mismatch stops execution. Phase 2 does not modify or regenerate either dataset.

Run the offline preflight and six-question pilot from the repository root:

```bash
uv run python -m literature_eval.rag_collection --pilot --dry-run
uv run python -m literature_eval.rag_collection --pilot --resume \
  --maximum-total-api-attempts 20 --max-concurrent-requests 2
```

The approved pilot IDs are Q-001, Q-021, Q-046, Q-066, Q-081 and Q-091, one for each question
type. `--full-collection` implements the later 100-question mode but must not be used in Phase 2.2.
Repeated `--question-id` options can narrow the explicitly selected mode. Default execution is
refused unless `--pilot` or `--full-collection` is supplied.

The client uses one reusable `httpx.AsyncClient`, does not follow redirects, and shares a maximum
of two in-flight requests across both routes. Every actual attempt is journaled against the
cumulative budget. HTTP 429, 502 and other bounded transient statuses receive delayed retries;
`Retry-After` is honored within the configured maximum delay. Authentication errors abort, and two
consecutive transport failures stop collection. Ordinary permanent 4xx responses are not retried.

Successful responses are cached by approved dataset fingerprint, endpoint, exact question and
exact payload. `--resume` reuses them with zero calls and no new latency measurement. Raw response
bytes are retained as base64 alongside decoded text, status and safe request metadata. The
retrieval parser is conservative: unknown shapes are reported, not guessed. Retrieval chunks are
always marked as originating from the independent `/v1/context` call unless contexts are separately
present in the actual generation response.

Private outputs are written incrementally under `data/private/`. The append-only
`rag_http_events.jsonl` is the LiteratureExplorer accounting journal and remains separate from all
Lehmus journals. Use the private review exporter after inspecting the outputs:

```bash
uv run python scripts/export_review_artifacts.py --phase 2.2
```

The exporter creates `review/phase2.2/`, sanitizing configured credentials and the private endpoint
in the exported copy while leaving local raw responses unchanged. The working repository and this
snapshot remain private.

## Phase 2.2 pilot observation

The approved pilot completed with 12 actual attempts, no retries, and HTTP/parsing success for all
six generation and six retrieval responses. Generation objects exposed root-level `contexts` and
`sources` in addition to the OpenAI-compatible `choices` and `usage` fields, so actual generation
contexts are available for this pilot. Retrieval objects contained `query` and an ordered
`contexts` list; each observed list had five chunks with `text`, `source`, `score`, and `page`
fields. These observations describe only the six pilot responses. The independent retrieval
contexts are retained separately and are not assumed to be the contexts used for generation.
