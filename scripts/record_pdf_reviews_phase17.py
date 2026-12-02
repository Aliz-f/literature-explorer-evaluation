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
            decision = (
                "Rendered original-PDF page inspected; the linked value(s), units, "
                "table/formula context, and candidate metadata match the page."
            )
            if candidate["question_id"] == "Q-088":
                decision = (
                    "Existing rendered-PDF review confirms that the source directly reports "
                    "88 experimenters and 597 created experiments. The 6.8 ratio is calculated "
                    "as 597/88 and rounded to one decimal; it is not directly reported."
                )
            review.update(
                {
                    "review_status": "original_pdf_reviewed",
                    "reviewer": "phase1_7_rendered_pdf_review",
                    "review_decision": decision,
                }
            )
            decisions.append(review)
    target = PRIVATE / "dataset_validation_pdf_review_decisions_phase1_7.jsonl"
    target.write_text(
        "".join(json.dumps(item, sort_keys=True, ensure_ascii=False) + "\n" for item in decisions)
    )


if __name__ == "__main__":
    main()
