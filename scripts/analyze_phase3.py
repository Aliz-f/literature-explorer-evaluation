"""Offline integrity audit and paired judge analysis of the private review snapshots."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT_HASH = "d73774a6743df8b903b0e58af1dedd3f57ae16b0da4a65f4344e60616764caf4"
METRICS = (
    "context_precision_with_reference",
    "context_recall",
    "faithfulness",
    "answer_relevancy",
    "factual_correctness",
)
CONDITIONAL = {"Q-092", "Q-096", "Q-097"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_snapshot(directory):
    manifest = json.loads((directory / "manifest.json").read_bytes())
    artifacts = {}
    part_count = 0
    for item in manifest["artifacts"]:
        name = item["artifact"]
        require(name not in artifacts, f"Duplicate artifact: {directory.name}/{name}")
        parts = []
        for part in item["parts"]:
            filename = part["file"]
            require(Path(filename).name == filename, "Unsafe manifest part path")
            path = directory / filename
            require(not path.is_symlink(), f"Symlinked part: {filename}")
            data = path.read_bytes()
            require(
                len(data) == part["bytes"] and digest(data) == part["sha256"],
                f"Part integrity mismatch: {directory.name}/{filename}",
            )
            parts.append(data)
            part_count += 1
        data = b"".join(parts)
        require(
            len(data) == item["bytes"] and digest(data) == item["sha256"],
            f"Artifact integrity mismatch: {directory.name}/{name}",
        )
        artifacts[name] = data
    return artifacts, part_count


def rows(data):
    return [json.loads(line) for line in data.decode("utf-8").split("\n") if line.strip()]


def keyed(records, fields):
    output = {}
    for row in records:
        key = tuple(row[field] for field in fields)
        require(key not in output, f"Duplicate key: {key}")
        output[key] = row
    return output


def ranks(values):
    order = sorted(range(len(values)), key=values.__getitem__)
    output = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        for index in order[i:j]:
            output[index] = (i + j + 1) / 2
        i = j
    return output


def correlation(x, y):
    if len(x) < 2 or len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return statistics.correlation(x, y)


def paired_statistics(pairs):
    primary = [row["primary"] for row in pairs]
    secondary = [row["secondary"] for row in pairs]
    difference = [s - p for p, s in zip(primary, secondary, strict=True)]
    absolute = [abs(value) for value in difference]
    return {
        "n": len(pairs),
        "primary_mean": statistics.mean(primary),
        "secondary_mean": statistics.mean(secondary),
        "secondary_minus_primary_mean": statistics.mean(difference),
        "mean_absolute_difference": statistics.mean(absolute),
        "median_absolute_difference": statistics.median(absolute),
        "pearson": correlation(primary, secondary),
        "spearman": correlation(ranks(primary), ranks(secondary)),
        "absolute_difference_at_least_0_3": sum(value >= 0.3 for value in absolute),
        "largest_disagreements": sorted(
            pairs, key=lambda row: abs(row["secondary"] - row["primary"]), reverse=True
        )[:5],
    }


def analyze(review):
    snapshots = {}
    verified = {}
    directories = sorted(
        set(review.glob("phase3*/manifest.json"))
        | {review / "phase1.8/manifest.json", review / "phase2.3/manifest.json"}
    )
    for manifest in directories:
        artifacts, parts = read_snapshot(manifest.parent)
        snapshots[manifest.parent.name] = artifacts
        verified[manifest.parent.name] = {"artifacts": len(artifacts), "parts": parts}

    data = snapshots["phase1.8"]
    target = snapshots["phase2.3"]
    frozen = snapshots["phase3.4.4"]
    primary = snapshots["phase3.5.1"]
    secondary = snapshots["phase3.6.1"]
    require(
        digest(data["final_evaluation_dataset.jsonl"])
        == "af55cf52a887a9a8153a271dc6c47fa1a10de9f74ef6b6e1d4cb227ed2dc18d0",
        "Frozen dataset mismatch",
    )
    require(
        digest(data["final_rag_requests.jsonl"])
        == "9bc14b298d81db54711693c7e4b94000d00215874e3d58ffa8f78018dca2a060",
        "Frozen request dataset mismatch",
    )
    require(
        digest(target["rag_raw_responses.jsonl"])
        == "fbf342ca377dec5a49ca334c6401ee92f7741104a2a069542d9b46e077680ea2",
        "Frozen raw responses mismatch",
    )
    require(
        digest(target["rag_collection_results.jsonl"])
        == "a05cf172c1267db19a7bf269a17ef61a8a5895c19b76d83f08227ace4eaaa724",
        "Frozen normalized responses mismatch",
    )
    inputs = frozen["ragas_evaluation_inputs.jsonl"]
    require(digest(inputs) == INPUT_HASH, "Frozen evaluation input mismatch")
    questions = keyed(rows(inputs), ("question_id",))
    ids = {f"Q-{i:03d}" for i in range(1, 101)}
    require(set(questions) == {(q,) for q in ids}, "Unexpected question IDs")
    answerable = {q for q in ids if questions[(q,)]["question_type"] != "unanswerable"}
    unanswerable = ids - answerable
    require(len(answerable) == 90 and len(unanswerable) == 10, "Question count mismatch")
    configs = {
        role: json.loads(snapshot["ragas_evaluation_config.json"])
        for role, snapshot in (("primary", primary), ("secondary", secondary))
    }
    for role, config in configs.items():
        require(config["judge_role"] == role, "Judge role mismatch")
        require(config["input_fingerprint"] == INPUT_HASH, "Judge input mismatch")
    fields = ("config_fingerprint", "judge_role", "question_id", "metric")
    all_scores = keyed(rows(secondary["ragas_scores.jsonl"]), fields)
    primary_scores = keyed(rows(primary["ragas_scores.jsonl"]), fields)
    require(
        all(all_scores.get(key) == value for key, value in primary_scores.items()),
        "Primary or historical score changed",
    )
    require(len(all_scores) == 1030 and len(primary_scores) == 530, "Score count mismatch")
    active = {}
    for role, config in configs.items():
        fp = config["config_fingerprint"]
        active[role] = {
            (row["question_id"], row["metric"]): row
            for key, row in all_scores.items()
            if key[:2] == (fp, role)
        }
        require(
            set(active[role]) == {(q, m) for q in ids for m in METRICS},
            f"Incomplete active grid: {role}",
        )
        for (q, m), row in active[role].items():
            applicable = q in answerable or (
                q in CONDITIONAL and m in {"faithfulness", "answer_relevancy"}
            )
            require(row["input_fingerprint"] == INPUT_HASH, "Score input mismatch")
            require(row["applicable"] == applicable, f"Applicability mismatch: {q}/{m}")
            require(
                row["status"] == ("success" if applicable else "not_applicable"),
                f"Invalid final status: {role}/{q}/{m}",
            )
            score = row["score"]
            require(
                (type(score) in (int, float) and math.isfinite(score))
                if applicable
                else score is None,
                f"Invalid score: {role}/{q}/{m}",
            )
    comparison = {}
    for metric in METRICS:
        pairs = [
            {
                "question_id": q,
                "primary": active["primary"][(q, metric)]["score"],
                "secondary": active["secondary"][(q, metric)]["score"],
            }
            for q in sorted(answerable)
        ]
        comparison[metric] = paired_statistics(pairs)
    conditional = [
        {
            "question_id": q,
            "metric": metric,
            "primary": active["primary"][(q, metric)]["score"],
            "secondary": active["secondary"][(q, metric)]["score"],
        }
        for q in sorted(CONDITIONAL)
        for metric in ("faithfulness", "answer_relevancy")
    ]
    abstentions = keyed(
        rows(secondary["ragas_abstention_results.jsonl"]),
        ("config_fingerprint", "judge_role", "question_id"),
    )
    abstention_pairs = []
    for q in sorted(unanswerable):
        pair = {"question_id": q}
        for role, config in configs.items():
            row = abstentions[(config["config_fingerprint"], role, q)]
            require(row["status"] == "success", "Incomplete abstention assessment")
            require(row["input_fingerprint"] == INPUT_HASH, "Abstention input mismatch")
            pair[role] = row["behavior_met"]
        abstention_pairs.append(pair)
    direct = keyed(rows(primary["ragas_direct_relevancy_results.jsonl"]), ("question_id",))
    require(set(direct) == {(q,) for q in answerable | CONDITIONAL}, "Direct coverage mismatch")
    require(
        all(
            row["status"] == "success" and row["input_fingerprint"] == INPUT_HASH
            for row in direct.values()
        ),
        "Invalid direct relevancy result",
    )
    events = rows(secondary["ragas_http_events.jsonl"])
    starts = keyed(
        [row for row in events if row["event_kind"] == "http_attempt_started"],
        ("event_id",),
    )
    finishes = keyed(
        [row for row in events if row["event_kind"] == "http_attempt_finished"],
        ("event_id",),
    )
    require(set(finishes) <= set(starts), "Finish without start")
    attempt_numbers = {row["cumulative_attempt_number"] for row in starts.values()}
    require(attempt_numbers == set(range(1, len(starts) + 1)), "Attempt numbering mismatch")
    require(len(starts) == len(attempt_numbers), "Duplicate attempt numbers")
    cache_keys = {}
    for row in events:
        if (
            row.get("metric") == "answer_relevancy"
            and row.get("route_kind") == "llm"
            and row["event_kind"] in {"http_attempt_started", "cache_hit"}
        ):
            key = (row["judge_role"], row["question_id"])
            cache_keys.setdefault(key, set()).add(row["cache_key"])
    cache_diversity = {
        role: dict(Counter(len(keys) for (r, _), keys in cache_keys.items() if r == role))
        for role in configs
    }
    return {
        "status": "verified",
        "input_fingerprint": INPUT_HASH,
        "verified_snapshots": verified,
        "active_standard_scores": {role: 456 for role in configs},
        "active_not_applicable": {role: 44 for role in configs},
        "historical_standard_rows": 30,
        "primary_direct_relevancy_count": len(direct),
        "paired_answerable_metrics": comparison,
        "conditional_scores": conditional,
        "abstention_pairs": abstention_pairs,
        "abstention_agreement": sum(row["primary"] == row["secondary"] for row in abstention_pairs),
        "abstention_behavior_met": {
            role: sum(row[role] for row in abstention_pairs) for role in configs
        },
        "runner_attempts": len(starts),
        "finished_attempts": len(finishes),
        "runner_attempts_by_route": dict(Counter(row["route_kind"] for row in starts.values())),
        "unfinished_attempt_numbers": sorted(
            starts[key]["cumulative_attempt_number"] for key in starts.keys() - finishes.keys()
        ),
        "event_counts": dict(Counter(row["event_kind"] for row in events)),
        "answer_relevancy_distinct_reverse_request_keys": cache_diversity,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, default=ROOT / "review")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "results/private/phase3_final_analysis.json"
    )
    args = parser.parse_args()
    report = analyze(args.review)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
