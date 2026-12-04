# Retrievability metadata topic–4.3.3 — Expanded retrievability review

**Status: complete for the agreed descriptive scope.** Archive commit `cbf7084f85d525c674939419a7b62a65a807e142`. No new target or judge calls during review.

All six reconstructed artifact SHA-256 digests and sizes, and all 13 constituent part digests and sizes, independently matched the private review manifest:

| Artifact | SHA-256 |
| --- | --- |
| `expansion_retrievability_combined_summary.json` | `d99bed9a6d78b43844fafe5a8d95e8be58cdaef5fbc6843778d10465f1689ab1` |
| `expansion_retrievability_config.json` | `3aad855f12316c456ab1e8784c1655dc91ea14d9ca9cf36e4993ad15f62ad445` |
| `expansion_retrievability_http_events.jsonl` | `fc923ba687421aebcc3ec9f5cbaf1cd9694468796f20cf8e0f1af91fd03fb246` |
| `expansion_retrievability_raw_responses.jsonl` | `79aa636330d12cfb444828299e6e62019ab8a1cc0a5a268e6f7b27672022cf68` |
| `expansion_retrievability_results.jsonl` | `fff244b2792ef972cda228396164f6838ab881a3e5b214b4e916e9c84d8faaec` |
| `expansion_retrievability_summary.json` | `686346fbf2a1249062ec8e0e2aee1655b825c49355d11d437fa5e302f61ea76c` |

Protocol fingerprint independently recomputed: `3be892750fb2d20ce75a2bf9e2adf68a56b88077dbf05c7cf203ccf8aa3f539c`. The literal case file matches the recorded protocol. All 80 starts, 80 finishes, 80 raw records and 80 normalized records were inspected; the start sequence is 386–465, all start/finish event IDs are unique and paired, request queries and raw references/cache keys agree, all 80 payload and cache digests independently recomputed with no mismatches, retries are zero, and returned raw context texts and source identifiers agree with normalized results. Finish events intentionally do not contain cumulative attempt numbers. The previous archive's normalized results digest was independently recomputed and matches its approved pin. The archive commit does not change any previous review snapshot or frozen data.

| Strategy | Valid / planned | Hits | Hit rate | MRR |
| --- | ---: | ---: | ---: | ---: |
| Filename title | 40/40 | 37 | 92.5% | 0.925000 |
| Metadata/title + category | 40/40 | 36 | 90.0% | 0.875000 |
| Topic | 40/40 | 34 | 85.0% | 0.795833 |
| Combined | 120/120 | 107 | 89.17% | 0.865278 |

Hit and rank counts independently recomputed from exact returned PDF identifiers: metadata ranks 1/2 = 34/2; topic ranks 1/2/3 = 30/3/1 (combined supplementary ranks 64/5/1). All 80 supplementary responses HTTP 200; no retries, 80 reservations, cumulative 465/900, 435 remaining. Mean supplementary observed latency 0.314734 s, median 0.316014 s, p95 0.370674 s (archived summary). No new judge requests.

Unique selected-document coverage is 37/40; previously unobserved documents recovered 0/3. Papers 072 AgentSociety 2, 082 The Anatomy of a Personal Health Agent, and 114 EduAgentQG were not observed in the baseline or the targeted probes. Metadata misses also include 183 (ethics), which is hit at rank two by its topic query. Topic-only misses among previously retrieved targets: 017 ReAct, 121 Context Engineering, 144 Agents' Last Exam. Inspection of the ten failed queries shows plausible competing documents: social science simulation, healthcare agents, multi-agent education, chain-of-thought, general prompt engineering, and agent evaluation. Some topic descriptions are broad or use vocabulary shared by other papers; they are evidence-linked diagnostic probes rather than unique identifiers. Consequently lower topic hit rate is not proof of semantic retrieval failure for every natural query. None of the missing identifiers proves absence from the index. Source identity is not evidence relevance or answer quality.

No independent execution of the Python suite or inspection of the authoritative ignored local ledger was possible in the connector review; local verification reported 269 tests passed and 103 formatted files. Remote CI remains unresolved. The next live runner must verify these six pins, reparse archived responses and reconcile the authoritative ledger before dispatch. Retrievability filename title is closed; do not repeat it.
