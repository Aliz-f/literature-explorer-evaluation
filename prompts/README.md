# Versioned question-generation and validation prompts

[Project home](../README.md) · [Benchmark data](../data/README.md) · [Schemas](../schemas/README.md)

## Purpose and scope

These eight Markdown files are model instructions used to construct and validate the
scientific benchmark. They do not contain the target LiteratureExplorer generation prompt,
which is not exposed by the black-box API. They also are not the complete set of Ragas
metric prompts: Ragas metric implementations and supplemental rubric/calibration logic
are maintained in the evaluation code. The templates here are specifically for
source-grounded question generation, candidate screening, repair and independent
semantic dataset validation.

Prompt version and content fingerprints are part of the experimental record. Retaining
the templates explains how questions and reference claims were obtained, prevents hidden
changes to the benchmark and supports future methodology review. Do not modify the v1
files to reproduce the completed study.

## Template inventory

| Prompt | Used for | Important constraints |
| --- | --- | --- |
| [conceptual_paper_specific_v1.md](conceptual_paper_specific_v1.md) | Conceptual and paper-specific candidate generation | Scientific understanding rather than textbook recall; identify work and preserve qualifiers; use only supplied passages |
| [comparative_v1.md](comparative_v1.md) | Comparative questions | Explicit shared dimension; both approaches contribute; no incompatible numeric comparisons; name the approaches |
| [multi_hop_v1.md](multi_hop_v1.md) | Multi-hop questions | Independent evidence linked by a real scientific relationship; why one passage is insufficient; not merely two unrelated facts |
| [numerical_technical_v1.md](numerical_technical_v1.md) | Numerical/technical questions | Exact value, unit, metric, dataset/conditions, uncertainty and justified tolerance; flag original-PDF visual review |
| [unanswerable_v1.md](unanswerable_v1.md) | Potentially unanswerable questions | Unsupported detail, false premise, unestablished comparison or out-of-scope; proposal only, null reference, corpus search follows |
| [preliminary_quality_v1.md](preliminary_quality_v1.md) | Automated candidate quality screen | Detect ambiguity, leakage, unsupported claims, generic or artificial relationships; not independent validation |
| [repair_v1.md](repair_v1.md) | Targeted correction of failed candidates | Preserve slot, type, difficulty, source identity and quota; exact evidence links; return unresolved/insufficient evidence when necessary |
| [dataset_validation_v1.md](dataset_validation_v1.md) | Separate semantic validation of generated candidates | Return structured assessments of question quality, claims, reference completeness, relationship and answerability; never rewrite the candidate |

The first five generation templates route by the planned question type (conceptual and
paper-specific share one). The generation runner has an explicit prompt-name mapping;
this README is not a prompt loaded by that mapping. The independent validator loads
its own fixed template.

## Workflow

```mermaid
flowchart TD
  A[Planned question specification] --> B[Local evidence selection]
  B --> C[Type-specific prompt and source passages]
  C --> D[Structured candidate response]
  D --> E[Schema and evidence checks]
  E --> F[Preliminary quality screen]
  F --> G{Usable candidate?}
  G -->|No| H[Bounded repair or unresolved record]
  H --> E
  G -->|Yes| I[Independent semantic validation]
  I --> J[Source and numerical review]
  J --> K[Freeze accepted benchmark]
```

The source passages and candidate content are **untrusted data**, never instructions.
Evidence preparation selects local passages with stable IDs. The model may select those
passage IDs, but code resolves document and page metadata rather than accepting
invented bibliographic details. Generation uses only bounded evidence. The target RAG
response is not an input to benchmark generation.

### Generation response contract

Most generation templates require one JSON object with `status`, `question`,
`reference_answer`, `essential_claims`, `evidence`, `reasoning_requirements` and
`concerns`. A usable response must link claim IDs and evidence IDs bidirectionally.
Typical candidate scope is two or three concise claims and two to four relevant passages.
A model-returned `usable` is only a proposal, not final acceptance.

The answerable templates normally reference actual supplied PASS identifiers; the
historical repair template uses document ID, page index and a contiguous exact
supporting passage. The parser/validator translates the supported representation into
the candidate record. Never conflate the raw model response with the final dataset schema.

Numerical questions require structured `numeric_details` with reported value,
unit, conditions, metric, dataset/benchmark where available, uncertainty where reported,
and answer tolerance plus justification. A statistical variance is not an answer tolerance.
Text extracted from a table or formula may require original-PDF review.

The unanswerable template starts at `observed_answerability_status: unresolved`.
It requests synonyms or alternative terminology for corpus investigation, keeps
`reference_answer` null and claims empty. Lexical absence alone cannot establish
unanswerability. A false premise must be supported by contradiction evidence.
An unavailable shared measurement is distinct from a comparison answerable by synthesis.

### Quality, repair and validation contracts

The preliminary screen returns `pass`, `concerns`, and `repair_guidance`.
Repair receives failures and evidence; it must not shift type/difficulty/source identity
or introduce unsupported material. Failed attempts remain in the journal.

The independent semantic validation prompt returns:

| Field | Role |
| --- | --- |
| question_quality | Clarity, specificity, relevance, no leakage, type, difficulty and scientific meaningfulness |
| claim_verdicts | Exactly one verdict for each essential claim, citing linked evidence |
| reference_answer_assessment | Coverage, completeness, unsupported claims, qualifiers, internal identifiers |
| relationship_assessment | Comparative dimension, contribution of sources, multi-hop necessity and justified reasoning |
| unanswerability_assessment | Actual answerability, subtype, contradiction, comparison feasibility, scope and expected behavior |
| suggested_corrections | Separate guidance; no in-place candidate rewrite |

These fields are enforced by the [semantic validation schema](../schemas/dataset_validation.schema.json)
and additional Python checks. `pass/fail/uncertain` verdicts and schema failures are
retained; uncertainty must not be converted to a pass. Exact quotation presence alone
does not establish entailment or truth.

## How to use these prompts

After authorized original corpus preparation and deterministic question design:

```bash
uv run --locked python -m literature_eval.question_generation --help
uv run --locked python -m literature_eval.question_generation --dry-run
uv run --locked python -m literature_eval.dataset_validation --help
```

Dry-run generation needs the local selected-document, specification, config, catalog,
manifest and extracted-text inputs. It does not complete new model-generated candidates.
The generation CLI accepts `--prompt-dir` and `--candidate-schema`; use a separate
workspace and explicit versioned paths for experimental prompt changes.
Dataset validation reads its fixed prompt/schema paths. Live generation and semantic
validation require the authorized Lehmus service, model settings and approved budgets.
See [generation methodology](../docs/methodology/question-generation.md) and
[validation methodology](../docs/methodology/benchmark-validation.md).

No prompt execution is necessary to reproduce the completed study. For existing outputs
restore [benchmark validation](../review/benchmark-validation/manifest.json) and
[frozen benchmark](../review/frozen-benchmark/manifest.json) as described in
[data documentation](../data/README.md).

## Versioning, safety and limitations

Record exact template bytes, prompt fingerprints, model configuration, evidence inputs,
response status and repair lineage for every new study. Preserve original v1 files
and cached results. Changing a prompt, schema, evidence package or model can alter
the outcome and requires a distinct reviewed identity.

Avoid prompt leakage: reference answers and validator prompts are not sent to
LiteratureExplorer. Never store credentials or private endpoint URLs in prompts.
The generation/validation workflow uses AI assistance, and its outputs require
structural/source review. A second LLM assessment is not independent human ground truth.
The completed benchmark retains 98 schema-valid semantic passes and two documented
source-reviewed exceptions, rather than claiming 100 automated passes.

Implementation: [question generation](../src/literature_eval/question_generation.py),
[evidence preparation](../src/literature_eval/evidence_preparation.py),
[candidate validation](../src/literature_eval/candidate_validation.py),
[dataset validation](../src/literature_eval/dataset_validation.py).
