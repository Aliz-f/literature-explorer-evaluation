# Implementation map

| Area | Modules |
| --- | --- |
| Corpus | document_inventory, catalog_analysis, document_validation, document_sampling |
| Benchmark | question_design, evidence_preparation, question_generation, candidate_validation, dataset_validation, dataset_finalization |
| Service transport | config, rag_client, lehmus_client, rag_collection |
| Output evaluation | ragas_evaluation, canonical_results |
| API diagnostics | system_analysis, system_functionality, system_retrievability, system_consistency |
| Robustness | system_paraphrase, system_multilingual, system_source_explicit, expansion/continuation/reanalysis modules |
| Evidence and analysis | artifact_integrity, phase4_archive, phase4_synthesis, phase4_supplementary, phase5_evidence, phase5_statistics, phase5_final_analysis, phase5_visualization |
| Friendly export | evidence_layout |

Numerical module names are stable historical interfaces used by the frozen evaluation and tests.
The user-facing documentation and export use descriptive experiment names without changing
those interfaces. See the [methodology index](../../docs/README.md) for input/output contracts.
