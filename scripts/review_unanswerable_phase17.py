"""Record fresh, wording-specific Phase 1.7 corpus investigations.

This deliberately writes a Phase 1.7 overlay, never the Phase 1.6 checks.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/private"


def jsonl(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


TERMS = {
    "Q-091": ["ShadAR", "YOLO", "accuracy", "object detection"],
    "Q-092": ["autonomous synthetic respondent", "attention check", "ACQ", "99.8%"],
    "Q-093": ["EduAgentQG", "DataFactory", "mathematics", "shared metric"],
    "Q-094": ["PFAS", "enzyme", "catalytic turnover", "room temperature"],
    "Q-095": ["VOYAGER", "automatic curriculum", "hallucinated", "armor recipe"],
    "Q-096": ["Agentic Self-Instruct", "weak solver", "strong solver", "both fail"],
    "Q-097": ["ChoiceMates", "AgentVerse", "user satisfaction", "statistical"],
    "Q-098": ["exoplanet", "white dwarf", "2021"],
    "Q-099": ["EcoEcho", "Security Guard", "dialogue", "30-minute"],
    "Q-100": ["mixed-initiative", "visual analytics", "SCP", "mapping"],
}


DECISIONS = {
    "Q-091": "No ShadAR passage reports a YOLO accuracy percentage; its rendered technical table reports latency, syntax errors, code-generation latency, and FPS.",
    "Q-092": "The autonomous-synthetic-respondent paper directly contradicts the premise: it reports 10 errors over 6,000 trials and a 99.8% pass rate.",
    "Q-093": "The corpus does not establish a shared metric-and-dataset evaluation linking EduAgentQG and DataFactory, so no direct quality comparison follows.",
    "Q-094": "No corpus source establishes the PFAS enzyme or the requested kinetic measurement; this is out of scope.",
    "Q-095": "VOYAGER discusses automatic-curriculum behavior, but the corpus does not report a benchmark-wide count of hallucinated armor recipes.",
    "Q-096": "The Agentic Self-Instruct paper contradicts the premise: it seeks questions that distinguish weak from strong solvers, not questions both fail.",
    "Q-097": "The corpus does not establish a shared statistically tested user-satisfaction metric for ChoiceMates and AgentVerse.",
    "Q-098": "No corpus source establishes the requested exoplanet count; this is out of scope.",
    "Q-099": "EcoEcho reports free-form NPC dialogue but no exact count of Security Guard prompts per 30-minute session.",
    "Q-100": "The two papers describe their own frameworks, but the corpus provides no explicit dimension-by-dimension mapping between them.",
}


def main() -> None:
    candidates = {
        item["question_id"]: item for item in jsonl(PRIVATE / "dataset_validation_candidates.jsonl")
    }
    corpus = {}
    for path in sorted((PRIVATE / "extracted_text").glob("sha256-*.jsonl")):
        pages = []
        for line in path.read_text(errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                pages.append(json.loads(line).get("text", ""))
            except json.JSONDecodeError:
                continue
        corpus[path.stem] = "\n".join(pages)
    if len(corpus) != 180:
        raise RuntimeError(f"Expected 180 distinct extracted documents, found {len(corpus)}")
    rows = []
    for question_id, terms in TERMS.items():
        candidate = candidates[question_id]
        counts = {
            term: sum(term.casefold() in text.casefold() for text in corpus.values())
            for term in terms
        }
        full = dict(candidate["answerability_evidence"]["full_corpus_investigation"])
        full.update(
            {
                "question_searched": candidate["question"],
                "subtype": candidate["question_subtype"],
                "search_complete": True,
                "documents_searched": 180,
                "distinct_document_contents_available": 180,
                "phase1_7_local_corpus_investigation": {
                    "method": "Case-insensitive wording-derived term search over every extracted page of all 180 distinct documents, followed by source-specific review of the assigned paper(s).",
                    "search_terms": terms,
                    "term_document_counts": counts,
                    "direct_source_document_ids_reviewed": candidate["source_document_ids"],
                },
                "phase1_7_source_review_decision": DECISIONS[question_id],
            }
        )
        candidate["answerability_evidence"]["full_corpus_investigation"] = full
        rows.append(
            {
                "question_id": question_id,
                "specification_id": candidate["specification_id"],
                "question": candidate["question"],
                "answerability_evidence": candidate["answerability_evidence"],
                "status": "phase1_7_source_reviewed",
                "reviewed_document_count": 180,
            }
        )
    (PRIVATE / "dataset_validation_unanswerability_reviews_phase1_7.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows)
    )


if __name__ == "__main__":
    main()
