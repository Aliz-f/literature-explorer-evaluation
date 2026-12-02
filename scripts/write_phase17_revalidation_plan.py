"""Write the no-network semantic revalidation handoff for Phase 1.7."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/private"


def main() -> None:
    changes = json.loads((PRIVATE / "dataset_validation_phase1_7_changes.json").read_text())
    modified = [item["question_id"] for item in changes]
    plan = {
        "phase": "1.7",
        "api_requests_made_by_this_task": 0,
        "api_attempts_already_used": 104,
        "remaining_api_allowance": 96,
        "modified_candidates": changes,
        "unchanged_candidates_with_invalid_semantic_responses": [],
        "semantic_revalidation_required_ids": modified,
        "pending_numerical_reviews": [],
        "pending_unanswerability_reviews": [],
        "preserved_successfully_assessed_unchanged_candidates": 68,
        "instructions": {
            "command": (
                "PYTHONPATH=src .venv/bin/python -m literature_eval.dataset_validation "
                "--resume --maximum-total-api-attempts 200 "
                + " ".join(f"--question-id {question_id}" for question_id in modified)
            ),
            "guardrail": (
                "Run only after review. Do not replay cached semantic responses for revised "
                "candidate fingerprints; preserve original request provenance for unchanged candidates."
            ),
        },
    }
    (PRIVATE / "dataset_validation_revalidation_plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    main()
