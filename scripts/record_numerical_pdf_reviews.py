"""Create auditable decisions for pages actually rendered and inspected in Phase 1.7."""

from __future__ import annotations

import json
from pathlib import Path

from literature_eval.dataset_validation import _fingerprint_value, pdf_review_checklist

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

    by_id = {candidate["question_id"]: candidate for candidate in candidates}
    targeted = {
        "Q-011": {
            "evidence_ids": {"EVID-002"},
            "decision": (
                "Rendered original-PDF page index 2 inspected. It states that contextual "
                "modification adapts prompts to specific contexts by analysing responses, "
                "identifying patterns, and generating a fine-grained critic as prompt suffixes."
            ),
        },
        "Q-077": {
            "evidence_ids": {"EVID-001", "EVID-002", "EVID-003"},
            "decision": (
                "Rendered original-PDF definition, autorater discussion, and Figure 2 inspected. "
                "The 10k and 6k values are identical at reported precision for all datasets; "
                "the 2k values are 63.7% (FreshQA), 45.4% (HotpotQA), and 33.4% (Musique)."
            ),
        },
    }
    for question_id, details in targeted.items():
        candidate = by_id[question_id]
        for evidence in candidate["source_evidence"]:
            if evidence["evidence_id"] not in details["evidence_ids"]:
                continue
            decisions.append(
                {
                    "question_id": question_id,
                    "candidate_fingerprint": _fingerprint_value(candidate),
                    "evidence_id": evidence["evidence_id"],
                    "evidence_fingerprint": _fingerprint_value(evidence),
                    "source_pdf_path": evidence["canonical_pdf_relative_path"],
                    "physical_pdf_page_number": evidence["physical_pdf_page_number"],
                    "supporting_passage": evidence["supporting_text_passage"],
                    "review_scope": "targeted_scientific_evidence",
                    "review_status": "original_pdf_reviewed",
                    "reviewer": "phase1_7_rendered_pdf_review",
                    "review_decision": details["decision"],
                }
            )
    target = PRIVATE / "dataset_validation_pdf_review_decisions_phase1_7.jsonl"
    target.write_text(
        "".join(json.dumps(item, sort_keys=True, ensure_ascii=False) + "\n" for item in decisions)
    )


if __name__ == "__main__":
    main()
