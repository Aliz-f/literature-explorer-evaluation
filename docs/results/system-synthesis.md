# Phase 4.8 — Offline synthesis protocol

The offline analyzer verifies the complete prior-archive chain, including explicit local approval
pins for Phases 4.6 and 4.7, then writes analysis-ready JSON and CSV. It keeps planned and observed
denominators separate, lists missing responses, records reserved and cumulative target attempts,
and embeds archive/artifact SHA-256 provenance. Verified aggregate evidence is retained for baseline,
retrievability, consistency, paraphrase, multilingual and source-explicit work.

The synthesis performs no target, judge or embedding requests. It does not create new factuality
scores, treat missing observations as zeros, infer index absence from response misses, interpret
cross-language lexical similarity as semantic quality, or implement Phase 5/6 recommendations.
After export, the same inspect-and-explicitly-approve procedure can pin Phase 4.8 for later Phase 5
work; no hash is predeclared.

The primary Phase 4.8 JSON/CSV synthesis has been generated and its corrected CSV bytes independently
verified. A separate Phase 4.8.1 supplement adds per-language/per-endpoint source hits, reciprocal
ranks and transitions, source-explicit transitions, the omitted functionality aggregate, and
chronological request accounting. It writes new artifacts and never modifies Phase 4.8 or earlier
archives. Both synthesis snapshots are exported and independently verified; the primary
[4.8 approval pin](../phase4.8-approved-archive.json) and
[supplementary 4.8.1 approval pin](../phase4.8.1-approved-archive.json) are committed.
The [closure record](../provenance/system-verification.md) records archive approval and successful final local
regression sign-off; remote CI remains unresolved. Do not regenerate or replace these snapshots.

