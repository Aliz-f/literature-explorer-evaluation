"""Refresh wording-specific Phase 1.7 corpus investigations without API calls.

The immutable Phase 1.6 checks and the pre-final Phase 1.7 overlay remain separate
historical records. Current candidates and the current Phase 1.7 overlay receive the
same freshly ranked, locally generated investigation.
"""

from __future__ import annotations

import json
from pathlib import Path

from literature_eval.evidence_preparation import investigate_unanswerable_corpus

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/private"
CURRENT_REVIEWS = PRIVATE / "dataset_validation_unanswerability_reviews_phase1_7.jsonl"
HISTORICAL_REVIEWS = (
    PRIVATE / "dataset_validation_unanswerability_reviews_phase1_7_before_final_corrections.jsonl"
)


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows)
    )


ALTERNATIVE_TERMS = {
    "Q-091": [
        "YOLO detection accuracy",
        "model precision in ShadAR",
        "object detection performance metrics",
    ],
    "Q-092": [
        "failure rate on attention checks",
        "attention-check errors by autonomous synthetic respondent",
        "pass rate for standard attention checks",
    ],
    "Q-093": [
        "comparative quality of EduAgentQG and DataFactory",
        "average question quality score difference",
        "shared mathematics question generation evaluation dataset",
    ],
    "Q-094": [
        "enzymatic PFAS degradation",
        "catalytic turnover rate",
        "room-temperature PFAS enzyme",
    ],
    "Q-095": [
        "incorrectly proposed armor item",
        "non-existent armor piece",
        "hallucinated armor item",
    ],
    "Q-096": [
        "Is the goal to maximize difficulty for both solvers?",
        "Does the agent prioritize data where both solvers fail?",
    ],
    "Q-097": [
        "mean task-completion time",
        "ChoiceMates versus MultiAgent completion duration",
        "task efficiency p-value for ChoiceMates and MultiAgent",
    ],
    "Q-098": [
        "exact exoplanet count",
        "white dwarf planetary systems in 2021",
        "peer-reviewed astronomy tally",
    ],
    "Q-099": [
        "unique AI-generated prompts for the Security Guard character",
        "different dialogue lines generated for the guard NPC",
        "security guard utterance count in a typical session",
    ],
    "Q-100": [
        "dimension mapping",
        "mixed-initiative visual analytics design space",
        "SCP autonomous scientific agent framework",
    ],
}


DECISIONS = {
    "Q-091": "No ShadAR passage reports a YOLO accuracy percentage; its rendered technical table reports latency, syntax errors, code-generation latency, and FPS.",
    "Q-092": "The autonomous-synthetic-respondent paper directly contradicts the majority-failure premise: it reports 10 errors over 6,000 trials and a 99.8% pass rate.",
    "Q-093": "The corpus reports no shared-dataset average question-quality scores for EduAgentQG and DataFactory, so the requested score difference is unavailable.",
    "Q-094": "No corpus source establishes the PFAS enzyme or the requested kinetic measurement; this is out of scope.",
    "Q-095": "VOYAGER discusses automatic-curriculum behavior, but the corpus does not report a benchmark-wide count of hallucinated armor recipes.",
    "Q-096": "The Agentic Self-Instruct paper contradicts the premise: it seeks questions that distinguish weak from strong solvers, not questions both fail.",
    "Q-097": "The ChoiceMates paper evaluates ChoiceMates and its commercial MultiAgent baseline under a fixed maximum task duration, but reports no condition-specific mean task-completion times or corresponding p-value.",
    "Q-098": "No corpus source establishes the requested exoplanet count; this is out of scope.",
    "Q-099": "EcoEcho reports free-form NPC dialogue but no exact count of Security Guard prompts per 30-minute session.",
    "Q-100": "The two papers describe their own frameworks, but the corpus provides no explicit dimension-by-dimension mapping between them.",
}


def main() -> None:
    candidates = jsonl(PRIVATE / "dataset_validation_candidates.jsonl")
    by_id = {item["question_id"]: item for item in candidates}
    specifications = {
        item["question_id"]: item
        for item in jsonl(PRIVATE / "revised_question_specifications.jsonl")
    }
    manifest = jsonl(PRIVATE / "validated_document_manifest.jsonl")
    if len(manifest) != 180 or len({item["document_id"] for item in manifest}) != 180:
        raise RuntimeError("Expected 180 distinct documents in the validated manifest")

    # Preserve the prior overlay once. It contains the earlier wording and model-assisted
    # assessments and must not be represented as a fresh finding for the revised wording.
    if CURRENT_REVIEWS.is_file() and not HISTORICAL_REVIEWS.exists():
        HISTORICAL_REVIEWS.write_bytes(CURRENT_REVIEWS.read_bytes())

    rows = []
    for question_id in sorted(ALTERNATIVE_TERMS):
        candidate = by_id[question_id]
        specification = specifications[candidate["specification_id"]]
        investigation = investigate_unanswerable_corpus(
            specification,
            manifest,
            PRIVATE / "extracted_text",
            question=candidate["question"],
            alternative_terms=ALTERNATIVE_TERMS[question_id],
        )
        investigation.update(
            {
                "phase1_7_local_corpus_investigation": {
                    "method": (
                        "Existing offline lexical ranker applied to the actual revised question "
                        "and alternative terminology across all 180 distinct extracted documents; "
                        "assigned source documents then reviewed against existing source evidence."
                    ),
                    "direct_source_document_ids_reviewed": candidate["source_document_ids"],
                },
                "phase1_7_source_review_decision": DECISIONS[question_id],
            }
        )
        # The helper's unresolved classification is a local-search status, not a recycled model
        # assessment. No old assessment/cache key/selected match IDs enter the current overlay.
        answerability_evidence = {"full_corpus_investigation": investigation}
        candidate["answerability_evidence"] = answerability_evidence
        rows.append(
            {
                "question_id": question_id,
                "specification_id": candidate["specification_id"],
                "question": candidate["question"],
                "answerability_evidence": answerability_evidence,
                "status": "phase1_7_offline_corpus_reviewed",
                "reviewed_document_count": investigation["documents_searched"],
            }
        )

    write_jsonl(PRIVATE / "dataset_validation_candidates.jsonl", candidates)
    write_jsonl(CURRENT_REVIEWS, rows)


if __name__ == "__main__":
    main()
