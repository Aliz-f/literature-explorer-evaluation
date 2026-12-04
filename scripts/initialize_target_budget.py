"""Initialize/verify the global target-attempt ledger from the approved 200-attempt journal."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from literature_eval.rag_client import GLOBAL_REQUEST_CAP, PersistentRequestBudget

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL_JOURNAL = ROOT / "review/baseline-responses/rag_http_events.jsonl"
HISTORICAL_SHA256 = "a64699cebf7340c6c9bf09a68b5f5ee877b6ab7d112f0c48b50eedc1cbac27b2"
DEFAULT_LEDGER = ROOT / "data/private/literatureexplorer_attempt_ledger.jsonl"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    parser.add_argument("--journal", type=Path, default=HISTORICAL_JOURNAL)
    args = parser.parse_args()
    budget = PersistentRequestBudget.initialize(
        args.ledger,
        args.journal,
        expected_journal_sha256=HISTORICAL_SHA256,
        expected_historical_attempts=200,
    )
    print(
        json.dumps(
            {
                "status": "verified",
                "global_cap": GLOBAL_REQUEST_CAP,
                "historical_attempts": budget.historical_attempts,
                "used": budget.used,
                "remaining": GLOBAL_REQUEST_CAP - budget.used,
                "ledger": str(args.ledger),
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
