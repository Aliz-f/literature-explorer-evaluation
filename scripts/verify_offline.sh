#!/usr/bin/env bash
# Verify the approved repository without target, judge or embedding requests.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
work_dir="$(mktemp -d)"
trap 'rm -rf -- "$work_dir"' EXIT

export MPLBACKEND=Agg
export MPLCONFIGDIR="$work_dir/matplotlib"
export PYTHONUTF8=1

echo "== Locked environment =="
uv sync --locked --python 3.11
# Dependency installation is complete; subsequent uv invocations must use local packages.
export UV_OFFLINE=1

echo "== Ruff lint and formatting =="
uv run --locked ruff check .
uv run --locked ruff format --check .

echo "== Repository naming and documentation links =="
uv run --locked python scripts/verify_repository_layout.py

echo "== Network-guarded regression tests =="
NO_PROXY="*" no_proxy="*" uv run --locked python scripts/run_offline_tests.py -q

echo "== Frozen results and historical provenance =="
uv run --locked python scripts/analyze_judge_results.py --verify-freeze --output "$work_dir/judge-results-freeze.json"
uv run --locked python scripts/verify_baseline_integrity.py --output "$work_dir/baseline-integrity.json"
uv run --locked python scripts/build_canonical_results.py --output "$work_dir/canonical"
uv run --locked python scripts/restore_frozen_artifacts.py --destination "$work_dir/restored" --verify-only
uv run --locked python scripts/verify_historical_provenance.py

echo "== All review snapshots and physical parts =="
uv run --locked python - <<'PY'
import json
from pathlib import Path

from literature_eval.artifact_integrity import verify_snapshot

entries = sorted(Path("review").iterdir())
readme = Path("review/README.md")
if not readme.is_file() or readme.is_symlink():
    raise ValueError("Missing or unsafe review README")
snapshots = [entry for entry in entries if entry != readme]
if not snapshots:
    raise ValueError("No review snapshots found")
artifact_count = part_count = 0
for directory in snapshots:
    artifacts = verify_snapshot(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    parts = {
        part["file"]
        for entry in manifest["artifacts"]
        for part in entry["parts"]
    }
    if {path.name for path in directory.iterdir()} != parts | {"manifest.json"}:
        raise ValueError(f"Undeclared or missing snapshot entry: {directory.name}")
    artifact_count += len(artifacts)
    part_count += len(parts)
print(f"Verified {len(snapshots)} snapshots, {artifact_count} artifacts, {part_count} parts")
PY

echo "== Analytical exports against fresh derivations =="
for module in evidence_consolidation metric_statistics integrated_analysis; do
    uv run --locked python -m "literature_eval.$module" --verify-export
done

echo "== Descriptive evidence export and standalone reproduction =="
uv run --locked python scripts/export_evidence.py --destination "$work_dir/evidence" --internal-preview

echo "Offline repository verification passed."
