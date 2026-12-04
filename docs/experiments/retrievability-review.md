# Retrievability filename title — Verified document retrievability results

Complete for the fixed 40-document diagnostic. Local Ruff checks passed, 86 Python
files formatted, 240/240 offline tests passed, and 79 frozen artifacts across 16
snapshots verified. No judge requests. Archive review/retrievability-filename-title at 1d2781f contains
five artifacts in eight parts; each part and complete SHA-256/byte count independently
verified. Original protocol fingerprint 8da55b986d68ed90c61854dfba650b94d5c36666caa694220f225ddd166c7283
matched. All 40 exact query payloads, unique start/finish and raw response identities,
normalized result references, attempt numbers 210–249 and source diagnostics matched.
The review recalculated metrics from normalized responses; it did not independently
execute Python tests, directly read the current local ledger or redo parsing of all
raw bodies. Local summary reports complete ledger reconciliation. Remote CI unresolved.

| Measurement | Result |
| --- | ---: |
| Valid HTTP 200 retrieval responses | 40/40 |
| Target source hits | 37/40 (92.5%) |
| First-rank target hits | 37/40 |
| Mean reciprocal rank (valid misses zero) | 0.925 |
| Selected documents observed, baseline and title probes combined | 37/40 |
| Chunks | 200 |
| Exact duplicate text excess | 2 |
| Unmatched selected-source labels | 29 |
| Missing / ambiguous source labels | 0 / 0 |
| Mean / median / p95 observed latency (s) | 0.370571 / 0.350542 / 0.464104 |

R-012 AgentSociety 2: returned LLM Agents as Social Scientists (3 chunks), Apodex
(1), AgentSquare (1). R-014 The Anatomy of a Personal Health Agent: returned Agent
Hospital (3), Towards autonomous medical artificial intelligence agents (2).
R-018 EduAgentQG: returned RAAS (1), Generative Agents (1), ChoiceMates (1),
AutoGen (2). All three were also unobserved in the frozen baseline. This is a
persistent observed retrieval gap across these two designs, not proof that the
documents are absent from the index. Title labels derive from filenames; exact
source matching is not passage relevance. Other documents may legitimately
appear among retrieved results. No retry or target repair required.

40 live attempts, no retries, cumulative 249/900, 651 remaining. The Retrievability filename title
maximum was 50, so ten allowed retries were not consumed. Preserve all artifacts.
Retrievability filename title is closed for agreed scope. Independently verified complete pins:

| Artifact | SHA-256 |
| --- | --- |
| retrievability_config.json | da1b43bf0d3c816060293bf824e62e42b88dda541fa56f10c0fb7b9b4df70448 |
| retrievability_http_events.jsonl | 2dfb315d2aacd07f7fe51377b965971021ce8610a2a4a0222401e57c4f91cf55 |
| retrievability_raw_responses.jsonl | 8ff779092328b54392b2cbcf177780c5f39393b0223698042addace091e2983b |
| retrievability_results.jsonl | 8d32b3f865df15c2c5c34b0bec63ad6ff530fdcc7598cab4a42b9ca61f394e85 |
| retrievability_summary.json | eee755c43500bb62fdc6f90d6ccacb865037431002205d40111c0f24732d751f |
