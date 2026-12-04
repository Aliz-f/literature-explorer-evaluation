"""Offline system-level analysis of the approved Phase 2 response snapshots."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from literature_eval.artifact_integrity import VerifiedArtifact, restore_artifact, verify_snapshot
from literature_eval.rag_collection import _normalize_chunk

ROOT = Path(__file__).resolve().parents[2]
ROUTES = ("generation", "retrieval")
QUESTION_IDS = tuple(f"Q-{number:03d}" for number in range(1, 101))
# Pin the selected artifacts independently of their mutable local snapshot manifests.
PINS = {
    "phase1.8": {
        "final_evaluation_dataset.jsonl": "af55cf52a887a9a8153a271dc6c47fa1a10de9f74ef6b6e1d4cb227ed2dc18d0",
    },
    "phase2.3": {
        "rag_collection_results.jsonl": "a05cf172c1267db19a7bf269a17ef61a8a5895c19b76d83f08227ace4eaaa724",
        "rag_http_events.jsonl": "a64699cebf7340c6c9bf09a68b5f5ee877b6ab7d112f0c48b50eedc1cbac27b2",
        "rag_raw_responses.jsonl": "fbf342ca377dec5a49ca334c6401ee92f7741104a2a069542d9b46e077680ea2",
    },
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read_pinned(root: Path) -> dict[str, VerifiedArtifact]:
    artifacts = {}
    for snapshot, pins in PINS.items():
        verified = verify_snapshot(root / "review" / snapshot)
        for name, fingerprint in pins.items():
            artifact = verified[name]
            require(artifact.sha256 == fingerprint, f"Approved fingerprint mismatch: {name}")
            artifacts[name] = artifact
    return artifacts


def rows(artifact: VerifiedArtifact) -> list[dict[str, Any]]:
    result = [json.loads(line) for line in artifact.data.decode().split("\n") if line.strip()]
    require(all(isinstance(row, dict) for row in result), "Expected JSONL objects")
    return result


def unique_index(records, key):
    result = {}
    for row in records:
        identifier = key(row)
        require(identifier not in result, "Duplicate record identity")
        result[identifier] = row
    return result


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def distribution(values: list[float]) -> dict[str, Any]:
    return {
        "count": len(values),
        "mean": statistics.fmean(values) if values else None,
        "minimum": min(values) if values else None,
        "median": statistics.median(values) if values else None,
        "p95": percentile(values, 0.95),
        "q1": percentile(values, 0.25),
        "q3": percentile(values, 0.75),
        "maximum": max(values) if values else None,
    }


def ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def source_key(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip() or "://" in value:
        return None
    basename = value.strip().replace("\\", "/").rsplit("/", 1)[-1]
    return unicodedata.normalize("NFC", basename).casefold()


def source_index(dataset: list[dict[str, Any]]) -> tuple[dict[str, set[str]], set[str]]:
    aliases: dict[str, set[str]] = {}
    selected = set()
    for question in dataset:
        for document in question["source_documents"]:
            doc_id = document["document_id"]
            selected.add(doc_id)
            for value in (doc_id, document["canonical_pdf_path"]):
                key = source_key(value)
                if key is not None:
                    aliases.setdefault(key, set()).add(doc_id)
    return aliases, selected


def context_details(
    contexts: list[dict[str, Any]], aliases: dict[str, set[str]], expected: set[str]
) -> dict[str, Any]:
    texts = []
    matched = set()
    missing = 0
    unmatched = 0
    ambiguous = 0
    expected_ranks = []
    for rank, chunk in enumerate(contexts, start=1):
        text = " ".join(chunk["text"].split())
        if text:
            texts.append(text)
        source = chunk.get("source_identifier")
        if not isinstance(source, str) or not source.strip():
            missing += 1
            continue
        key = source_key(source)
        if key is None:
            unmatched += 1
            continue
        candidates = aliases.get(key, set())
        if len(candidates) != 1:
            if candidates:
                ambiguous += 1
            else:
                unmatched += 1
            continue
        doc_id = next(iter(candidates))
        matched.add(doc_id)
        if doc_id in expected:
            expected_ranks.append(rank)
    hits = matched & expected
    return {
        "chunk_count": len(contexts),
        "nonempty_text_count": len(texts),
        "duplicate_text_excess": len(texts) - len(set(texts)),
        "matched_selected_document_ids": sorted(matched),
        "missing_source_chunks": missing,
        "unmatched_source_chunks": unmatched,
        "ambiguous_source_chunks": ambiguous,
        "expected_document_count": len(expected),
        "expected_document_hits": len(hits),
        "first_expected_source_rank": min(expected_ranks) if expected_ranks else None,
    }


def normalized_contexts(response: dict[str, Any], route: str) -> list[dict[str, Any]] | None:
    if route == "generation" and not response.get("actual_generation_contexts_exposed"):
        return None
    field = "generation_contexts" if route == "generation" else "retrieved_contexts"
    contexts = response.get(field)
    if contexts is None:
        return None
    require(isinstance(contexts, list), "Invalid frozen context container")
    if route == "generation":
        normalized = [_normalize_chunk(chunk, i) for i, chunk in enumerate(contexts)]
    else:
        normalized = contexts
    require(
        all(isinstance(chunk, dict) and isinstance(chunk.get("text"), str) for chunk in normalized),
        "Invalid frozen context chunk",
    )
    return normalized


def analyze(root: Path = ROOT) -> dict[str, Any]:
    artifacts = read_pinned(root)
    dataset = rows(artifacts["final_evaluation_dataset.jsonl"])
    results = rows(artifacts["rag_collection_results.jsonl"])
    journal = rows(artifacts["rag_http_events.jsonl"])
    raw = rows(artifacts["rag_raw_responses.jsonl"])
    require(tuple(row["question_id"] for row in dataset) == QUESTION_IDS, "Dataset ID mismatch")
    require(tuple(row["question_id"] for row in results) == QUESTION_IDS, "Response ID mismatch")
    expected_pairs = {(question_id, route) for question_id in QUESTION_IDS for route in ROUTES}
    starts = unique_index(
        [row for row in journal if row["event_kind"] == "http_attempt_started"],
        lambda row: row["event_id"],
    )
    finishes = unique_index(
        [row for row in journal if row["event_kind"] == "http_attempt_finished"],
        lambda row: row["event_id"],
    )
    require(len(starts) == 200 and starts.keys() == finishes.keys(), "HTTP journal mismatch")
    require(
        sorted(row["cumulative_attempt_number"] for row in starts.values()) == list(range(1, 201)),
        "Historical attempt sequence mismatch",
    )
    events = unique_index(
        list(finishes.values()), lambda row: (row["question_id"], row["endpoint"])
    )
    require(set(events) == expected_pairs, "Historical endpoint coverage mismatch")
    raw_by_id = unique_index(raw, lambda row: row["record_id"])
    require(len(raw_by_id) == 200, "Raw response count mismatch")
    aliases, selected = source_index(dataset)
    require(len(selected) == 40, "Selected document count mismatch")
    observations = []
    comparable = []
    for question, result in zip(dataset, results, strict=True):
        qid = question["question_id"]
        require(
            question["question"] == result["question"]
            and question["question_type"] == result["question_type"]
            and result["dataset_sha256"] == PINS["phase1.8"]["final_evaluation_dataset.jsonl"],
            f"Question provenance mismatch: {qid}",
        )
        expected = (
            set(question["source_document_ids"])
            if question["question_type"] != "unanswerable"
            else set()
        )
        contexts_by_route = {}
        for route in ROUTES:
            part = result[route]
            event = events[(qid, route)]
            start = starts[event["event_id"]]
            raw_id = part["raw_response_record_reference"]
            raw_row = raw_by_id[raw_id]
            require(
                start["question_id"] == raw_row["question_id"] == qid
                and start["endpoint"] == raw_row["endpoint"] == route
                and start["raw_response_record_id"] == event["raw_response_record_id"] == raw_id
                and start["cache_key"]
                == event["cache_key"]
                == raw_row["cache_key"]
                == part["cache_key"]
                and event["status_code"]
                == part["status_code"]
                == raw_row["response"]["status_code"],
                f"Response/journal identity mismatch: {qid}/{route}",
            )
            latency = event["latency_seconds"]
            require(
                isinstance(latency, int | float)
                and math.isfinite(latency)
                and latency >= 0
                and latency == raw_row["latency_seconds"] == part["latency_seconds"],
                f"Historical latency mismatch: {qid}/{route}",
            )
            contexts = normalized_contexts(part, route)
            contexts_by_route[route] = contexts
            details = context_details(contexts, aliases, expected) if contexts is not None else None
            try:
                body = json.loads(raw_row["response"]["body_text"])
                json_success = True
            except json.JSONDecodeError:
                body = None
                json_success = False
            answer = part.get("generated_answer")
            observations.append(
                {
                    "question_id": qid,
                    "question_type": question["question_type"],
                    "difficulty": question["difficulty"],
                    "endpoint": route,
                    "status_code": part["status_code"],
                    "http_success": part["http_success"],
                    "parse_status": part["parse_status"],
                    "json_decode_success": json_success,
                    "json_root_type": type(body).__name__ if json_success else None,
                    "json_object_keys": sorted(body) if isinstance(body, dict) else None,
                    "historical_latency_seconds": latency,
                    "normalized_result_cache_hit": part["cache_hit"],
                    "answer_characters": len(answer) if isinstance(answer, str) else None,
                    "answer_words_whitespace": len(answer.split())
                    if isinstance(answer, str)
                    else None,
                    "finish_reason": part.get("finish_reason"),
                    "citations_exposed": part.get("citations") is not None
                    if route == "generation"
                    else None,
                    "sources_exposed": part.get("sources") is not None
                    if route == "generation"
                    else None,
                    "context": details,
                }
            )
        generation = contexts_by_route["generation"]
        retrieval = contexts_by_route["retrieval"]
        if generation is not None and retrieval is not None:
            comparable.append(
                {
                    "question_id": qid,
                    "identical_ordered_normalized_contexts": generation == retrieval,
                }
            )

    endpoint_summary = {}
    document_coverage = {}
    for route in ROUTES:
        parts = [row for row in observations if row["endpoint"] == route]
        contexts = [row["context"] for row in parts if row["context"] is not None]
        eligible = [row for row in contexts if row["expected_document_count"] > 0]
        hits = Counter(doc for row in contexts for doc in row["matched_selected_document_ids"])
        document_coverage[route] = [
            {"document_id": doc, "questions_with_source": hits[doc]} for doc in sorted(selected)
        ]
        duplicates = sum(row["duplicate_text_excess"] for row in contexts)
        nonempty = sum(row["nonempty_text_count"] for row in contexts)
        first_ranks = [
            row["first_expected_source_rank"]
            for row in eligible
            if row["first_expected_source_rank"] is not None
        ]
        endpoint_summary[route] = {
            "response_count": len(parts),
            "http_successes": sum(row["http_success"] is True for row in parts),
            "parse_successes": sum(
                row["parse_status"] in {"parsed", "parsed_empty"} for row in parts
            ),
            "json_successes": sum(row["json_decode_success"] for row in parts),
            "status_codes": dict(sorted(Counter(str(row["status_code"]) for row in parts).items())),
            "historical_latency_seconds": distribution(
                [row["historical_latency_seconds"] for row in parts]
            ),
            "context_observations": len(contexts),
            "chunk_counts": distribution([row["chunk_count"] for row in contexts]),
            "duplicate_text_excess": duplicates,
            "nonempty_text_chunks": nonempty,
            "duplicate_text_excess_rate": ratio(duplicates, nonempty),
            "responses_with_duplicate_text": sum(
                row["duplicate_text_excess"] > 0 for row in contexts
            ),
            "missing_source_chunks": sum(row["missing_source_chunks"] for row in contexts),
            "unmatched_source_chunks": sum(row["unmatched_source_chunks"] for row in contexts),
            "ambiguous_source_chunks": sum(row["ambiguous_source_chunks"] for row in contexts),
            "selected_documents_observed": len(hits),
            "selected_document_count": len(selected),
            "expected_source_eligible_questions": len(eligible),
            "any_expected_source_hit_questions": sum(
                row["expected_document_hits"] > 0 for row in eligible
            ),
            "all_expected_sources_hit_questions": sum(
                row["expected_document_hits"] == row["expected_document_count"] for row in eligible
            ),
            "first_expected_source_rank_on_hits": distribution(first_ranks),
            "answer_characters": distribution(
                [row["answer_characters"] for row in parts if row["answer_characters"] is not None]
            ),
            "answer_words_whitespace": distribution(
                [
                    row["answer_words_whitespace"]
                    for row in parts
                    if row["answer_words_whitespace"] is not None
                ]
            ),
            "citations_exposed_responses": (
                sum(row["citations_exposed"] is True for row in parts)
                if route == "generation"
                else None
            ),
            "sources_exposed_responses": (
                sum(row["sources_exposed"] is True for row in parts)
                if route == "generation"
                else None
            ),
        }
    return {
        "phase": "4.1",
        "status": "computed_offline",
        "new_target_requests": 0,
        "new_judge_requests": 0,
        "historical_http_attempts": len(starts),
        "historical_cache_hits_in_normalized_results": sum(
            row["normalized_result_cache_hit"] for row in observations
        ),
        "input_sha256": {name: artifact.sha256 for name, artifact in sorted(artifacts.items())},
        "endpoint_summary": endpoint_summary,
        "document_coverage": document_coverage,
        "context_comparison": {
            "comparable_pairs": len(comparable),
            "identical_pairs": sum(
                row["identical_ordered_normalized_contexts"] for row in comparable
            ),
            "per_question": comparable,
        },
        "observations": observations,
        "limitations": [
            "Historical latency uses original HTTP journal timing; local queue time may be included.",
            "Cached normalized rows are joined to original dispatches, not treated as new HTTP attempts.",
            "Raw response data is the approved sanitized review copy, not private original bytes.",
            "Duplicate text means exact whitespace-normalized, case-sensitive equality within one response.",
            "Source matches use unique normalized document IDs or filenames, not semantic relevance.",
            "Unmatched source identifiers may refer to other corpus documents or unmatched aliases.",
            "Source coverage is observed only for these queries; absence does not prove non-indexing.",
            "Expected-source hits are not claim recall or Ragas Context Recall.",
            "Citation/source field presence does not establish attribution correctness.",
            "Exposed generation contexts do not establish the hidden generation prompt.",
        ],
    }


def write_report(root: Path, report: dict[str, Any]) -> Path:
    destination = root.resolve() / "results/private/baseline-system-analysis"
    for path in (destination, *destination.parents):
        if path.is_symlink():
            raise ValueError("Unsafe output ancestry")
    data = (json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    artifact = VerifiedArtifact(
        name="baseline_system_analysis.json",
        data=data,
        sha256=hashlib.sha256(data).hexdigest(),
        source="offline Phase 4.1",
        snapshot="phase4.1",
        sanitized_review_copy=False,
    )
    restore_artifact(artifact, destination)
    return destination / artifact.name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="Compute without writing output")
    args = parser.parse_args()
    report = analyze()
    output = None if args.verify_only else str(write_report(ROOT, report))
    print(
        json.dumps(
            {
                "status": report["status"],
                "new_target_requests": report["new_target_requests"],
                "new_judge_requests": report["new_judge_requests"],
                "historical_http_attempts": report["historical_http_attempts"],
                "endpoint_summary": report["endpoint_summary"],
                "context_comparison": {
                    key: value
                    for key, value in report["context_comparison"].items()
                    if key != "per_question"
                },
                "output": output,
            },
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
