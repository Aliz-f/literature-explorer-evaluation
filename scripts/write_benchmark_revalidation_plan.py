"""Write the no-network semantic revalidation handoff for Phase 1.7."""

from __future__ import annotations

import json
from pathlib import Path

from literature_eval.dataset_validation import (
    OUTPUTS,
    _fingerprint_value,
    _is_current_compatible_result,
    _journal_accounting,
)

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/private"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> None:
    changes = json.loads((PRIVATE / "dataset_validation_phase1_7_changes.json").read_text())
    candidates = rows(PRIVATE / OUTPUTS["candidates"])
    results = rows(PRIVATE / OUTPUTS["results"])
    issues = rows(PRIVATE / OUTPUTS["issues"])
    config = json.loads((PRIVATE / OUTPUTS["config"]).read_text())
    current_fingerprints = {item["question_id"]: _fingerprint_value(item) for item in candidates}
    compatible_complete = {
        item["question_id"]
        for item in results
        if item.get("semantic_status") == "complete"
        and _is_current_compatible_result(
            item, current_fingerprints.get(str(item.get("question_id")), "")
        )
    }
    current_semantic_issues = {
        str(item["question_id"])
        for item in issues
        if item.get("code") == "semantic_validation" and item.get("status") != "validated"
    }
    required = sorted(
        {item["question_id"] for item in candidates} - compatible_complete | current_semantic_issues
    )
    current_invalid = {
        str(item["question_id"])
        for item in results
        if item.get("semantic_status") == "invalid_response"
        and item.get("provenance", {}).get("candidate_fingerprint")
        == current_fingerprints.get(str(item.get("question_id")))
    }
    current_invalid -= compatible_complete
    diagnostics = {
        str(item.get("diagnostic_of_provenance")): str(item.get("error_message"))
        for item in results
        if item.get("semantic_status") == "invalid_response_diagnostic"
    }
    current_records = {}
    for item in results:
        question_id = str(item.get("question_id"))
        if item.get("semantic_status") not in {"complete", "invalid_response"}:
            continue
        if _is_current_compatible_result(item, current_fingerprints.get(question_id, "")):
            current_records[question_id] = item
    revalidation_reasons = {}
    for question_id in required:
        record = current_records.get(question_id)
        if not record:
            revalidation_reasons[question_id] = (
                "Current candidate fingerprint has no compatible completed semantic assessment."
            )
        elif record.get("semantic_status") == "invalid_response":
            parser_error = diagnostics.get(str(record.get("provenance_fingerprint")))
            revalidation_reasons[question_id] = (
                f"Cached structured response rejected: {parser_error}"
                if parser_error
                else "Cached structured response was rejected by the strict parser."
            )
        else:
            revalidation_reasons[question_id] = (
                "Compatible semantic assessment remains non-validated after offline checks."
            )
    attempts = _journal_accounting(PRIVATE / OUTPUTS["events"])["request_attempts"]
    maximum_attempts = int(config["maximum_total_api_attempts"])
    remaining = max(0, maximum_attempts - attempts)
    selected_changes = [item for item in changes if item["question_id"] in required]
    plan = {
        "phase": "1.7",
        "api_requests_made_by_this_task": 0,
        "api_attempts_already_used": attempts,
        "maximum_total_api_attempts": maximum_attempts,
        "remaining_api_allowance": remaining,
        "request_accounting_source": "dataset_validation_http_events.jsonl http_attempt_started events",
        "modified_candidates": selected_changes,
        "current_invalid_response_ids": sorted(current_invalid),
        "semantic_revalidation_required_ids": required,
        "revalidation_reasons": revalidation_reasons,
        "pending_numerical_reviews": [],
        "pending_unanswerability_reviews": [],
        "preserved_validated_candidates": len(candidates) - len(required),
        "instructions": {
            "command": (
                "PYTHONPATH=src .venv/bin/python -m literature_eval.dataset_validation "
                f"--resume --maximum-total-api-attempts {maximum_attempts} "
                + " ".join(f"--question-id {question_id}" for question_id in required)
            ),
            "guardrail": (
                "Run only after review. The command is bounded by the cumulative HTTP journal. "
                "Do not replay cached semantic responses for revised candidate fingerprints; "
                "preserve original request provenance and all validated candidates."
            ),
        },
    }
    (PRIVATE / "dataset_validation_revalidation_plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    main()
