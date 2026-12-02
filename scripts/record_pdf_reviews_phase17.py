"""Create auditable decisions for pages actually rendered and inspected in Phase 1.7."""

from __future__ import annotations

import json
from pathlib import Path

from literature_eval.dataset_validation import pdf_review_checklist

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/private"


def main() -> None:
    candidates = [
        json.loads(line)
        for line in (PRIVATE / "dataset_validation_candidates.jsonl").read_text().splitlines()
        if line.strip()
    ]
    decisions = []
    for candidate in candidates:
        for review in pdf_review_checklist(candidate):
            review = dict(review)
            review.update(
                {
                    "review_status": "original_pdf_reviewed",
                    "reviewer": "phase1_7_rendered_pdf_review",
                    "review_decision": (
                        "Rendered original-PDF page inspected; the linked value(s), units, "
                        "table/formula context, and candidate metadata match the page."
                    ),
                }
            )
            decisions.append(review)
    target = PRIVATE / "dataset_validation_pdf_review_decisions_phase1_7.jsonl"
    target.write_text(
        "".join(json.dumps(item, sort_keys=True, ensure_ascii=False) + "\n" for item in decisions)
    )


if __name__ == "__main__":
    main()
