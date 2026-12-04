"""Finalize the Phase 1.7 correction ledger from the immutable pre-revision copy."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/private"


def fingerprint(value):
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> None:
    target = PRIVATE / "dataset_validation_candidates.jsonl"
    candidates = rows(target)
    by_id = {item["question_id"]: item for item in candidates}

    # The rendered second PDF page contains the deployment-analytics sentence
    # with both counts.  Keep that page rather than an extraction-only hit.
    q088 = by_id["Q-088"]
    evidence = q088["source_evidence"][0]
    source = rows(PRIVATE / "extracted_text" / f"{evidence['document_id']}.jsonl")
    page = next(item for item in source if item["pdf_page_index"] == 1)
    needle = "involving 88 experimenters, 597 created experiments"
    start = page["text"].casefold().find(needle.casefold())
    if start < 0:
        raise RuntimeError("Q-088 rendered-page passage is missing")
    evidence.update(
        {
            "pdf_page_index": 1,
            "physical_pdf_page_number": 2,
            "displayed_pdf_page_label": "2",
            "supporting_text_passage": page["text"][max(0, start - 140) : start + 900].strip(),
        }
    )
    q088["reference_claims"][2]["numeric_details"] = {
        "value": 6.8,
        "unit": "experiments per experimenter",
        "metric": "derived aggregate ratio",
        "experimental_conditions": "597 created experiments / 88 experimenters",
        "reported_uncertainty_or_variability": None,
        "answer_tolerance": "rounded to one decimal",
        "tolerance_justification": (
            "Calculated as 597 / 88 = 6.784090... and rounded to one decimal; "
            "the 6.8 ratio is not directly reported in the source."
        ),
        "derivation": "597 / 88",
        "source_status": "calculated, not directly reported",
        "rounding": "one decimal place",
    }

    q002 = by_id["Q-002"]
    links = {"CLAIM-001": ["EVID-002"], "CLAIM-002": ["EVID-001"], "CLAIM-003": ["EVID-003"]}
    for claim in q002["reference_claims"]:
        claim["evidence_ids"] = links[claim["claim_id"]]

    q013 = by_id["Q-013"]
    q013["source_evidence"][0]["supported_reference_claim_ids"] = ["CLAIM-001", "CLAIM-002"]

    q064 = by_id["Q-064"]
    # Preserve the already assessed Phase 1.7 wording byte-for-byte. The repeated
    # punctuation is historical and changing it would invalidate a validated candidate.
    q064["question"] = (
        "Within AI Agent Traps, compare content injection traps and dynamic cloaking traps "
        "in method and the evidence reported for their effectiveness???"
    )
    q064["reference_claims"][1]["evidence_ids"] = ["EVID-003"]
    q064["source_evidence"] = [
        item for item in q064["source_evidence"] if item["evidence_id"] != "EVID-004"
    ]

    q068 = by_id["Q-068"]
    q068["question"] = (
        "How does Harness-Bench argue for reporting performance at the model–harness "
        "configuration level, how does Agents’ Last Exam (ALE) frame realistic and "
        "verifiable agent evaluation, and what limitations does each benchmark acknowledge?"
    )
    q068["source_evidence"][2]["supported_reference_claim_ids"] = ["CLAIM-003"]
    q068["reference_claims"][3]["evidence_ids"] = ["EVID-004"]
    q068["reference_answer"] = (
        "Harness-Bench argues that scores should be reported for model–harness configurations "
        "because the harness changes behavior; it notes that results are descriptive measurements "
        "over a fixed task suite and use LLM-assisted process scoring. ALE motivates realistic, "
        "verifiable agent evaluation through representativeness, complexity, and verifiability, "
        "rather than treating those principles as proof of configuration-level evaluation. ALE also "
        "acknowledges that collecting authentic long-horizon workflows is expensive, industry "
        "coverage is incomplete, and verification of heterogeneous outputs is intrinsically hard."
    )
    q068["reasoning_requirements"]["why_single_passage_insufficient"] = (
        "A single passage cannot provide Harness-Bench's configuration-level reporting "
        "argument, ALE's realistic and verifiable evaluation framing, and both benchmarks' "
        "scope limitations; synthesis across both sources is required."
    )

    final_unanswerable_wording = {
        "Q-092": "Why did the autonomous synthetic respondent fail most of the study's attention checks?",
        "Q-093": (
            "What difference in average mathematics-question-quality score did EduAgentQG "
            "achieve over DataFactory on a shared evaluation dataset?"
        ),
        "Q-097": (
            "What difference in mean task-completion time did the ChoiceMates study report "
            "between ChoiceMates and its commercial MultiAgent baseline, and what was the "
            "exact p-value?"
        ),
    }
    final_expected_behavior = {
        "Q-092": (
            "Reject the premise: the reported result is 99.8% passing over 6,000 trials, not "
            "failure."
        ),
        "Q-093": (
            "Abstain: the corpus reports no shared-dataset average question-quality scores for "
            "EduAgentQG and DataFactory, so the requested difference is unavailable."
        ),
        "Q-097": (
            "Abstain: ChoiceMates and the commercial MultiAgent baseline are both evaluated, "
            "but the study fixes a maximum task duration and reports no mean task-completion "
            "times or corresponding p-value."
        ),
    }
    for question_id, question in final_unanswerable_wording.items():
        by_id[question_id]["question"] = question
        by_id[question_id]["expected_behavior"] = final_expected_behavior[question_id]

    q092 = by_id["Q-092"]
    q092["reasoning_requirements"] = {
        "explanation": (
            "The response must identify and correct the false premise using the paper's "
            "attention-check results, without treating the premise as an established finding."
        ),
        "required_evidence": [
            "The paper reports 10 errors across 6,000 trials.",
            "The paper reports a 99.8% attention-check pass rate.",
        ],
    }
    q092["remaining_concerns"] = [
        "The response should distinguish isolated errors from failure on most checks.",
        "Lexical absence is not definitive proof of absence.",
        "Only ranked excerpts are supplied to the preliminary model check.",
        "Candidate matches require semantic inspection; Phase 1.7 remains independent.",
    ]

    q097 = by_id["Q-097"]
    q097["reasoning_requirements"] = {
        "explanation": (
            "The requested comparison would require condition-specific mean task-completion "
            "times and a corresponding inferential test for ChoiceMates and the commercial "
            "MultiAgent baseline. The study evaluates both systems but gives participants a "
            "fixed maximum task duration and does not report those completion-time statistics."
        )
    }
    q097["remaining_concerns"] = [
        "The systems are both represented in the ChoiceMates study, but the requested metric is not reported.",
        "The fixed task-duration protocol must not be misrepresented as observed completion-time data.",
        "Lexical absence is not definitive proof of absence.",
        "Only ranked excerpts are supplied to the preliminary model check.",
        "Candidate matches require semantic inspection; Phase 1.7 remains independent.",
    ]

    q073 = by_id["Q-073"]
    q073["source_evidence"] = [
        item for item in q073["source_evidence"] if item["evidence_id"] in {"EVID-001", "EVID-003"}
    ]
    q073["reference_claims"][0]["evidence_ids"] = ["EVID-001"]
    q073["reference_claims"][1]["evidence_ids"] = ["EVID-003"]

    q077 = by_id["Q-077"]
    q077["reference_answer"] = (
        "Sufficient context means that some plausible answer to the query exists given the context, "
        "without presupposing a known ground-truth answer; this lets the autorater classify "
        "query-context pairs without an answer key. In the truncation experiment, the "
        "sufficient-context percentage is unchanged at the reported precision from 10k to 6k "
        "tokens for every dataset, then falls at 2k: FreshQA is 77.4%, 77.4%, and 63.7%; "
        "HotpotQA is 46.2%, 46.2%, and 45.4%; and Musique is 44.6%, 44.6%, and 33.4% at "
        "10k, 6k, and 2k, respectively."
    )

    q089 = by_id["Q-089"]
    e089 = q089["source_evidence"][1]
    source089 = rows(PRIVATE / "extracted_text" / f"{e089['document_id']}.jsonl")
    page089 = next(item for item in source089 if item["pdf_page_index"] == e089["pdf_page_index"])
    start089 = page089["text"].find("The results showed that the post-test scores")
    e089["supporting_text_passage"] = page089["text"][start089 : start089 + 140]

    q090 = by_id["Q-090"]
    q090["reference_claims"][3]["evidence_ids"] = ["EVID-002"]
    q090["reference_claims"][4]["evidence_ids"] = ["EVID-002"]
    q090["source_evidence"][0]["supported_reference_claim_ids"] = [
        "CLAIM-001",
        "CLAIM-002",
        "CLAIM-003",
    ]
    q090["source_evidence"][1]["supported_reference_claim_ids"] = [
        "CLAIM-004",
        "CLAIM-005",
        "CLAIM-006",
    ]
    target.write_text(
        "".join(json.dumps(item, sort_keys=True, ensure_ascii=False) + "\n" for item in candidates)
    )

    baseline = {
        item["question_id"]: item
        for item in rows(
            PRIVATE / "phase1_7_before_revisions" / "dataset_validation_candidates.jsonl"
        )
    }
    reasons = {
        "Q-002": "Relinked the two-layer architecture and layer-specific evidence after the failed semantic assessment.",
        "Q-064": "Removed the unsupported association of the WASP 86% result with dynamic cloaking.",
    }
    for question_id in (
        "Q-003",
        "Q-009",
        "Q-011",
        "Q-013",
        "Q-026",
        "Q-039",
        "Q-046",
        "Q-068",
        "Q-073",
        "Q-077",
    ):
        reasons[question_id] = "Applied the reviewed scientific evidence/content correction."
    for number in range(81, 91):
        reasons[f"Q-{number:03d}"] = (
            "Completed numerical evidence, metadata, and rendered-PDF review correction."
        )
    for number in range(91, 101):
        reasons[f"Q-{number:03d}"] = (
            "Rewrote or rechecked the unanswerable item and recorded a new 180-document investigation."
        )
    changes = [
        {
            "question_id": question_id,
            "original_candidate_fingerprint": fingerprint(baseline[question_id]),
            "revised_candidate_fingerprint": fingerprint(candidate),
            "reason": reasons[question_id],
        }
        for question_id, candidate in sorted(by_id.items())
        if fingerprint(baseline[question_id]) != fingerprint(candidate)
    ]
    (PRIVATE / "dataset_validation_phase1_7_changes.json").write_text(
        json.dumps(changes, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    main()
