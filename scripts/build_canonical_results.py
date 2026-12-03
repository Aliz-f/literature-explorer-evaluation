"""Build the approved canonical Phase 3 JSONL/CSV view without network access."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from literature_eval.canonical_results import write_canonical_results

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, default=ROOT / "review")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "results/private/pre_phase4_canonical"
    )
    args = parser.parse_args()
    manifest = write_canonical_results(args.review, args.output)
    print(json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
