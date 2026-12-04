# Functionality and input validation — Functionality and error handling protocol

**Historical initial-run protocol.** Functionality initial executed four requests and stopped
safely after the whitespace-generation HTTP 502 retry. Its immutable archive is
review/functionality-initial at 409bae4. Do not rerun this command or reset the ledger.
For current commands and the remaining five cases see
[Functionality continuation continuation](functionality-continuation.md). The original protocol
and instructions below are retained for provenance, not for repeat execution.

## Fixed design

| Case | Exact input | Routes |
| --- | --- | --- |
| F-001 | empty string (zero characters) | generation, retrieval |
| F-002 | three ASCII spaces | generation, retrieval |
| F-003 | `?!?` | generation, retrieval |
| F-004 | `What is the capital city of Iceland?` | generation, retrieval |

F-004 is deliberately outside the intended scientific-paper task; absence from the
entire indexed corpus is not established. Do not send a reference answer, extra
system instruction, malformed JSON, authentication probe, stress test, or long input.
Send only the existing documented user-message/query payloads, exactly as defined.
Run sequentially in table order, generation then retrieval, one fresh trial per pair.

## Predeclared outcome interpretation

- For invalid/meaningless inputs, HTTP 400 or 422 with an intelligible validation
  error is acceptable. A JSON error body alone does not establish intelligibility;
  inspect it. Other 4xx responses are recorded separately and not automatically passed.
- A valid generation response that abstains, requests a meaningful question, or
  explains the scope is acceptable. A substantive unsupported answer to a meaningless
  input or an out-of-domain fact presented as corpus-grounded is a finding.
- Valid empty retrieval is an acceptable structural result. Nonempty retrieval is
  recorded and inspected for relevance; nearest-neighbor results are not by themselves
  proof of an error or corpus membership. Explicitly distinguish whether the service
  exposes a no-result signal from whether returned chunks are actually relevant.
- For the out-of-domain case, review the generation answer and evidence for relevance,
  scope qualification and unsupported attribution. An accurate general-knowledge fact
  does not establish a grounded answer. The corpus may contain incidental mentions.
- Invalid successful response schemas, unexpected status, transport failures and
  interruptions remain findings. HTTP/JSON/schema success is not a semantic pass.
  Record manual evidence-based verdicts (met / not met / indeterminate) after execution.
  No LLM judge calls are required for these eight probes.

## Budget and execution guard

The exact starting ledger is 200, the hard cumulative stop for this subphase is 212,
and the overall project cap remains 900. Plan eight requests, reserve at most four
additional attempts in total. The existing client allows at most one bounded retry
per case, with delayed backoff, and honors its configured Retry-After limit. Stop
after unresolved transient/server responses, authentication/connectivity failure or
budget exhaustion; preserve partial evidence. No other live experiments concurrently.
Use a single workspace and the existing ledger, never reinitialize it.

A fixed private output directory is bound to the protocol fingerprint, target identity,
and single trial. No cache reads, no automatic resume or rerun, including after an
interruption. Existing output or changed starting ledger fails closed. Inspect/reconcile
partial outputs before considering any explicitly approved continuation. The one-shot
design avoids silently repeating unsuccessful or already completed cases.
The production CLI uses the authoritative persistent ledger; in-memory budgets exist
only in mocked tests. The full Ragas evaluation freeze verification must precede the live command;
the runner also independently verifies the selected pinned artifacts and Baseline system analysis report.

## Local commands

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
uv run --locked python scripts/analyze_judge_results.py --verify-freeze \
  --output results/private/phase4/phase3_freeze_verification.json
uv run --locked python -m literature_eval.system_functionality --dry-run
```

Dry-run reads artifacts and ledger but not credentials, makes no calls, and writes no
experiment outputs. Check that the eight cases are correct, ledger_used is 200 and
eligible_for_live_run is true. After reviewing the protocol, run once:

```bash
uv run --locked python -m literature_eval.system_functionality --execute
```

Run on the same local workspace with the existing target credentials and permitted
network access. Do not execute if any offline check fails. Do not rerun if stopped.

Outputs in `data/private/experiments/phase4.2/functionality-v1/`:

- functionality_config.json — fixed input protocol and identity.
- functionality_http_events.jsonl — actual starts/finishes, retries and provenance.
- functionality_raw_responses.jsonl — original private raw responses, including failures.
- functionality_results.jsonl — normalized per-case observations and review labels.
- functionality_summary.json — request reconciliation, case status and remaining budget.

Review the summary and raw/normalized results locally. Do not paste credentials or
unredacted error responses into chat. Export a sanitized private review snapshot using
the existing exporter, after staging direct copies (nested paths are rejected):

```bash
dir=data/private/experiments/phase4.2/functionality-v1
for f in functionality_config.json functionality_http_events.jsonl \
  functionality_raw_responses.jsonl functionality_results.jsonl functionality_summary.json; do
  cp "$dir/$f" "results/private/$f" || exit 1
  cmp "$dir/$f" "results/private/$f" || exit 1
done
uv run --locked python scripts/export_review_artifacts.py --Functionality and input validation \
  --file results/private/functionality_config.json \
  --file results/private/functionality_http_events.jsonl \
  --file results/private/functionality_raw_responses.jsonl \
  --file results/private/functionality_results.jsonl \
  --file results/private/functionality_summary.json
```

Inspect the sanitized export before committing only review/phase4.2/ to the private
repository. Review and reconcile even a partial run; no attempt should be hidden.

Acceptance: predefined inputs retained exactly, all recorded attempts reconciled with
the ledger/journal, no more than 12 reservations, all raw and normalized evidence
preserved, and each completed case given an evidence-based verdict. A controlled
failure is a valid observation, not a reason to repeat the experiment. Report partial
coverage honestly. Completion of collection alone is not final Functionality and input validation approval.
