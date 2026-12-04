# Question generation — Question generation

Question generation generates preliminary, source-grounded candidates for the 100 frozen Question design slots. It
preserves every `QSPEC-NNN` and derives the stable final ID `Q-NNN`, type, difficulty, and quota. It
never queries LiteratureExplorer or embeddings and never treats generation success as independent
validation.

## Provenance and evidence preparation

The command verifies Question design fingerprints for selected documents, the validated manifest, and the
normalized catalog before writing. Outputs use uniquely created same-directory temporary files and
atomic replacement; original PDFs, extracted text, specifications, and unrelated files are protected.
Source paths must remain relative, and source metadata is attached locally rather than accepted from
model output.

For each assigned source, local keyword/section scoring expands preliminary locations to neighboring
pages and relevant methods, results, discussion, and limitation pages. Each package records physical
and displayed pages separately, section labels, limitations, identity warnings, and a SHA-256 package
fingerprint. Paper text is explicitly treated as untrusted data. Packages are bounded excerpts rather
than entire documents or a new retrieval system.

The Question design review cases receive explicit preflight decisions. QSPEC-047 replaces the unrelated
number-embedding source with RhinoInsight for a qualified context-sufficiency versus context-control
comparison. QSPEC-066 replaces Autodata with the multimodal human-prompting study for an interactive
prompt/action synthesis. QSPEC-070 retains Autodata and EduAgentQG because both use iterative
generation/evaluation pipelines, without comparing incompatible benchmark values. QSPEC-064 retains
AI Agent Traps because its framework has independent passages for distinct trap targets and
mechanisms. These are generation-feasibility decisions, not validated scientific claims.

## Generation, validation, and repair

Versioned prompts are stored under `prompts/` by primary question type, plus repair and preliminary
quality prompts. Bulk conceptual, paper-specific, numerical, and straightforward unanswerable slots
route to `LEHMUS_SECONDARY_MODEL`; comparative, multi-hop, and all hard slots route to
`LEHMUS_JUDGE_MODEL`. The OpenAI-compatible client uses one application retry loop, bounded delayed
exponential backoff, timeout classification, two workers by default, a four-worker hard maximum,
persistent caching, and a run-wide attempt budget.

The application parses JSON locally and does not assume native structured-output support. It accepts
only exact normalized quotations; normalization covers whitespace, line breaks, soft hyphens, common
ligatures, and line-end word hyphenation. This proves quotation presence only, not entailment. Every
essential claim must link bidirectionally to evidence with a valid document hash and page. Comparative
and cross-document multi-hop items require each source to contribute. Multi-hop candidates must state
the intermediate relationship and why one passage is insufficient. Numerical claims require value,
unit, conditions, and justified tolerance metadata; table/formula correctness remains flagged until
visual PDF inspection is recorded.

Failed formatting, evidence, scientific-suitability, or construction checks are retained and passed
to a bounded repair. Exhausted slots remain explicit unresolved records. Lexical duplicate screening
checks exact and near-duplicate wording across current candidates. Any LLM semantic screen is labeled
preliminary because a generator agreeing with itself is not independent validation.

## Unanswerable investigation

Each of the ten planned-unanswerable slots searches all 180 distinct extracted contents, including
the content excluded from automatic sampling. Records retain search terms, alternative terminology,
candidate matches, document coverage, and limitations. Negative lexical search is not proof of
absence. Candidates distinguish confirmed contradiction, clearly out-of-scope, no sufficient evidence
found after documented investigation, and unresolved answerability. They never receive fabricated
reference answers or claims.

## Status boundary

The candidate schema uses `candidate_pending_independent_validation`, `unresolved`, and `rejected`.
It is separate from the strengthened finalized-question schema, which requires validated answerability,
nonempty answer/reference/claims/evidence for answerable records, and consistent null references for
unanswerable records. Benchmark validation must independently inspect semantic claim support, scientific
relationships, original-PDF visuals, answerability, identity corroboration, and remaining concerns.
# Question generation corrective generation method

The corrective workflow retains the original 100 specifications and all historical attempts. It first
screens every historical candidate offline and writes `question_generation_revalidation.jsonl`; this
does not overwrite the candidate evidence. Only unresolved or newly failed records are eligible for
targeted repair.

For repaired candidates, local extracted text is split into bounded sentence passages with stable
`PASS-*` IDs, page offsets, section labels, source IDs, and a package fingerprint. Models return
claim-to-passage-ID links only. The application rejects unknown IDs and resolves exact source text
locally; fuzzy quotation substitution is not used for repairs. Numerical claims require structured
value, unit, conditions, metric/dataset where applicable, reported variability, answer tolerance,
and tolerance justification.

The Lehmus client appends a credential-free HTTP event before response interpretation. The event
journal distinguishes logical requests, actual attempts, retries, cache keys and cache hits. Failed
and transport attempts are recorded; cache hits consume zero attempts and zero additional tokens.
Historical counts retain a conservative 247-attempt baseline where prior aggregate rows cannot
reconstruct individual HTTP events.

Use `--resume --question-id QSPEC-NNN --maximum-total-api-attempts 400` for bounded repairs. The
default concurrency remains two. `--dry-run` performs only the evidence rebuild and offline audit.

