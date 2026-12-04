"""Run the deterministic frozen-dataset and canonical-results consistency audit."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from literature_eval.canonical_results import load_canonical_results
from literature_eval.baseline_integrity_audit import audit_frozen_dataset

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    dataset = audit_frozen_dataset(args.root)
    _, canonical = load_canonical_results(args.root / "review")
    report = {"status": "verified", "dataset": dataset, "canonical_results": canonical}
    encoded = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")


if __name__ == "__main__":
    main()
