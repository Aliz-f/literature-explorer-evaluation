# Dataset finalization

Frozen benchmark converts the approved Benchmark validation candidate copy into a frozen, private evaluation dataset.
It is a deterministic offline transformation: it does not generate questions, call Lehmus, call
LiteratureExplorer, or change candidate wording, answers, claims, evidence, or classifications.

Run from the repository root:

```bash
uv run python -m literature_eval.dataset_finalization
```

## Inputs and acceptance

The command consumes the finalized candidates, semantic results, 16 numerical PDF-review records,
ten unanswerability investigations, validation summary, 180-content source manifest, and the two
exact-provenance cached exception responses. It checks 100 unique IDs; 90 answerable and ten
unanswerable items; type quotas 20/25/20/15/10/10; difficulty quotas 30/40/30; 40 documents and 28
categories; 270 essential claims; preserved question content and fingerprints; source, evidence,
and page links; and identical IDs/texts in the evaluation and request files.

For 98 records, the latest decisive result for the final candidate fingerprint must be `complete`
and `validated`. Q-092 and Q-096 must remain `invalid_response` and `pending_review`; they receive a
separate `source_reviewed_structured_output_exception` acceptance label. Their exception rows retain
the raw cached response and exact request provenance plus the reviewed source excerpts. This does
not convert either response into an automated pass.

## Outputs

- `final_evaluation_dataset.jsonl`: 100 complete evaluation records.
- `final_rag_requests.jsonl`: only `question_id` and `question`; this is the future client input.
- `final_dataset_summary.json`: distributions, coverage, methods, limitations, and exceptions.
- `final_dataset_manifest.json`: SHA-256 and byte counts for inputs and generated artifacts.
- `final_dataset_exceptions.jsonl`: the two structured-output exceptions and cached responses.
- `final_dataset_distribution.csv`: auditable type, subtype, difficulty, answerability, acceptance,
  and category counts.

All outputs remain under the ignored private-data directory. Use
`uv run python scripts/export_review_artifacts.py --snapshot frozen-benchmark` to create the tracked private review
snapshot after inspecting the generated files.
Finalization is now conflict-safe: an identical deterministic reproduction is idempotent, while a
different file at an approved output identity is refused. Revisions must use a new output/review
identity; the frozen Benchmark development dataset is never regenerated in place.

The future client keeps `question_id` only for local correlation and sends only the value of
`question` to LiteratureExplorer. It must not send reference answers, evidence, labels, expected
behavior, metric policy, or any other final-dataset field.

## Metric policy

The 90 answerable records enable reference-based context precision, context recall, factual
correctness, faithfulness, and response relevancy once target responses and contexts exist. The ten
unanswerable records have no invented reference: ordinary reference-based metrics are disabled and
separate abstention/unsupported-claim evaluation is enabled. Faithfulness and response relevancy are
conditional for substantive abstention explanations and must be reported separately. Latency and
request success apply to every future target request.

Primary abstention reporting uses all ten records. A planned sensitivity analysis repeats the
abstention summary without Q-092 and Q-096 and explicitly uses an eight-question denominator.
