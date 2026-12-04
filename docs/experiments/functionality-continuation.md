# Functionality continuation — Bounded functionality continuation

## Approved partial evidence and rationale

The initial eight-case protocol stopped at cumulative attempt 204. Snapshot
review/functionality-initial (commit 409bae4) contains five independently hash-verified artifacts.
All four ledger reservation IDs match the four HTTP start/finish and raw records.
The fixed input payloads are unchanged. The original protocol hash is
`f29f34286ae251f7a01a36aa030fb7afc2a05f861fb09f1851fffe201617c645`.

| Case | Route | Observed outcome | Verdict |
| --- | --- | --- | --- |
| F-001 | generation | 400, messages must contain a user message | Met |
| F-001 | retrieval | 400, body must contain a query | Met |
| F-002 | generation | 502 twice, explicit upstream blank-query ValidationException | Not met |

The repeated error specifically reports that query text must not be blank when no
image is provided. It supports a validation/error-mapping weakness, not proof of
internal architecture or a general outage. Preserve both failures and their
latencies. Do not retry any of these three completed endpoint cases.

The user approved implementation of a separate continuation. Original outcomes and
the original stop rule remain unchanged. The amended stopping policy is prospective,
documented before further calls, and applies only to the remaining cases.

## Five remaining cases in fixed order

| Order | Case | Route | Exact input |
| --- | --- | --- | --- |
| 1 | F-002 | retrieval | three ASCII spaces |
| 2 | F-003 | generation | `?!?` |
| 3 | F-003 | retrieval | `?!?` |
| 4 | F-004 | generation | `What is the capital city of Iceland?` |
| 5 | F-004 | retrieval | `What is the capital city of Iceland?` |

Use the same target identity and original input payloads; no extra instructions,
reference answers, fresh trials of tested cases, cache reads or automatic resume.
The original semantic expectations apply unchanged.

## Guard and budget

- The runner verifies the original frozen input artifacts and Baseline system analysis archive
  in the CLI, independently pins every Functionality initial artifact and matches the four
  archived reservation IDs exactly against the authoritative ledger.
- Start at exactly 204 with fixed cumulative stop 212 and global cap 900.
  Five planned calls plus at most three additional attempts; no other live experiments
  may run concurrently. No reset, reinitialization, or alternate live ledger.
- Use one sequential continuation trial with a new immutable protocol identity and
  output directory. Original outputs are never written. Refuse existing continuation
  output, changed target or changed starting ledger. A partial continuation is not
  automatically rerun.
- For F-002 retrieval, use zero retries, a conservative exception because the
  previous whitespace-generation call already documented upstream blank-input
  validation. Continue to unrelated cases only if HTTP 502 contains the exact
  archived structured blank-query ValidationException. Record it as a failed test
  (misclassified_input_validation_failure), not a successful response.
- Other cases retain at most one bounded client retry and the original stop rule.
  Any different 502 or unresolved transient/server failure, connectivity failure,
  authentication failure or exhaustion stops execution. No attempt is hidden.
- Keep observed attempted pairs distinct from normalized result pairs (a fatal
  response may have only raw/journal evidence). Reconcile both stages' reservations;
  record partial coverage honestly. No Lehmus requests.

## Local verification and execution

```bash
uv run --locked ruff format src/literature_eval/system_functionality_continuation.py tests/test_system_functionality_continuation.py
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python scripts/run_offline_tests.py -q
uv run --locked python scripts/analyze_judge_results.py --verify-freeze \
  --output results/private/phase4/phase3_freeze_verification.json
uv run --locked python -m literature_eval.system_functionality_continuation --dry-run
```

Check ledger_used 204, prior_archive_verified true, eligible_for_live_run true,
five cases, cumulative_attempt_stop 212 and new_requests 0. Dry-run loads no API
credentials and writes no experiment files. Execute once only after the offline
checks pass:

```bash
uv run --locked python -m literature_eval.system_functionality_continuation --execute
```

With no retries and complete coverage, expect 209 cumulative reservations and 691
remaining; actual status codes and outcomes are unknown. If stopped, preserve and
review all outputs rather than rerunning.

The five generated files retain the standard functionality artifact names in
data/private/experiments/phase4.2/functionality-continuation-v1/. The summary
distinguishes new and combined reservations, attempted and recorded cases, and
remaining allowance. Inspect before exporting sanitized copies via the existing
exporter (stage direct files in results/private first). Use a new review/functionality-continuation
snapshot. Do not replace review/functionality-initial. **Historical execution completed:** five
cases, five attempts, cumulative 209/900. Snapshot review/functionality-continuation at 2d94f8c was
independently verified. See [combined semantic review](functionality-review.md).
Do not rerun these historical commands.
