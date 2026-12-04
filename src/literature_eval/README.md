# Implementation map

| Area | Modules |
| --- | --- |
| Corpus | document_inventory, catalog_analysis, document_validation, document_sampling |
| Benchmark | question_design, evidence_preparation, question_generation, candidate_validation, dataset_validation, dataset_finalization |
| Service transport | config, rag_client, lehmus_client, rag_collection |
| Output evaluation | ragas_evaluation, canonical_results |
| API diagnostics | system_analysis, system_functionality, system_retrievability, system_consistency |
| Robustness | system_paraphrase, system_multilingual, system_source_explicit, expansion/continuation/reanalysis modules |
| Evidence and analysis | artifact_integrity, archive_approval, system_experiment_synthesis, system_robustness_analysis, evidence_consolidation, metric_statistics, integrated_analysis, evaluation_visualization |
| Friendly export | evidence_layout |

Modules and commands use descriptive names. Historical identifiers are preserved in immutable
artifacts and resolved by the compatibility mapping. See the [methodology index](../../docs/README.md) for input/output contracts.
