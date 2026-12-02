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

    q002 = by_id["Q-002"]
    links = {"CLAIM-001": ["EVID-002"], "CLAIM-002": ["EVID-001"], "CLAIM-003": ["EVID-003"]}
    for claim in q002["reference_claims"]:
        claim["evidence_ids"] = links[claim["claim_id"]]

    q013 = by_id["Q-013"]
    q013["source_evidence"][0]["supported_reference_claim_ids"] = ["CLAIM-001", "CLAIM-002"]

    q064 = by_id["Q-064"]
    q064["question"] = q064["question"].rstrip(".") + "?"
    q064["reference_claims"][1]["evidence_ids"] = ["EVID-003"]
    q064["source_evidence"] = [
        item for item in q064["source_evidence"] if item["evidence_id"] != "EVID-004"
    ]

    q068 = by_id["Q-068"]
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

    q073 = by_id["Q-073"]
    q073["source_evidence"] = [
        item for item in q073["source_evidence"] if item["evidence_id"] in {"EVID-001", "EVID-003"}
    ]
    q073["reference_claims"][0]["evidence_ids"] = ["EVID-001"]
    q073["reference_claims"][1]["evidence_ids"] = ["EVID-003"]

    q077 = by_id["Q-077"]
    q077["reference_answer"] = (
        "Sufficient context is defined as the existence of a plausible answer A′ to the query Q "
        "given the context C, without presupposing a known answer. Because this definition does not "
        "require ground-truth answers, the autorater can label sufficiency using only the query and "
        "context. When retrieved contexts are truncated, the proportion of instances with sufficient "
        "context drops modestly from 10 k to 6 k tokens and more sharply from 6 k to 2 k tokens."
    )

    q089 = by_id["Q-089"]
    e089 = q089["source_evidence"][1]
    source089 = rows(PRIVATE / "extracted_text" / f"{e089['document_id']}.jsonl")
    page089 = next(item for item in source089 if item["pdf_page_index"] == e089["pdf_page_index"])
    start089 = page089["text"].find("The results showed that the post-test scores")
    e089["supporting_text_passage"] = page089["text"][start089 : start089 + 140]

    q090 = by_id["Q-090"]
    q090["reference_claims"][4]["evidence_ids"] = ["EVID-002"]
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
