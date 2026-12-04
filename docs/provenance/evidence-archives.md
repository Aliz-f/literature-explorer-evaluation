# Immutable evidence archives

These snapshots are the original evidence store, not a phase-based navigation requirement.
The [experiment catalog](../experiments/README.md) maps descriptive names to every
dataset, request, response and evaluation archive.

Each manifest declares artifact names, exact byte counts, SHA-256 and ordered physical parts.
Larger JSONL files are split only for storage; reconstruct in manifest order without adding
newlines or changing encodings. `literature_eval.artifact_integrity.verify_snapshot` verifies
and reconstructs each artifact. Do not edit manifests or parts, or rename the historical
snapshot directories; hashes and paths are part of the approval pins.

To materialize the full readable evidence tree, use
`uv run --locked python scripts/export_evidence.py --destination dist/evaluation-evidence --internal-preview`.
See [reproduction instructions](../guides/reproduce.md). These private records may contain
paper excerpts and model responses; no publication is authorized by the integrity checks.
