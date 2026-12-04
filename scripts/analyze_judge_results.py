"""Offline integrity audit and paired judge analysis of the private review snapshots."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
from collections import Counter
from pathlib import Path

from literature_eval.historical_paths import archive_identity, archive_manifest, archive_path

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
    directory = archive_path(directory)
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


# Post-hoc, case-specific checks of requested fields against frozen source evidence.
# These are deliberately not a replacement general-purpose factual-correctness metric.
NUMERIC_FIELD_PATTERNS = {
    "Q-081": {
        "latency_with_uncertainty": r"32\.67\s*±\s*10\.13\s*seconds",
        "fps": r"44\.1\s*(?:FPS|frames per second)",
    },
    "Q-082": {
        "evaluations": r"43,?800\s+(?:distinct\s+)?evaluations",
        "questions": r"139\s+questions",
        "trials": r"6,?700\s+trials",
    },
    "Q-083": {
        "questions": r"10,?273\s+questions",
        "concepts": r"634\s+(?:distinct\s+)?knowledge concepts",
    },
    "Q-084": {
        "split": r"\b1\s*/\s*N\b",
        "description": r"\brudimentary\b",
    },
    "Q-085": {
        "wooden": r"wooden level\s+15\.3\s*×",
        "stone": r"stone level\s+8\.5\s*×",
        "iron": r"iron level\s+6\.4\s*×",
    },
    "Q-086": {
        "agentic_test_mean_at_3": r"Agentic test set.*?is\s+0\.632\b",
        "training_examples": r"(?:1\.3\s*k|1,?300)\b",
    },
    "Q-087": {
        "messages": r"\b439\b",
        "objective_inaccuracy_pair": r"Factual Inaccuracy\s*\(Objective Information\):\s*- Count:\s*8\s*- Percentage:\s*1\.82%",
        "irrelevant_pair": r"Irrelevant Response:\s*- Count:\s*21\s*- Percentage:\s*4\.78%",
        "self_contradiction_pair": r"Self.Contradiction:\s*- Count:\s*5\s*- Percentage:\s*1\.14%",
    },
    "Q-088": {
        "experimenters": r"88\s+experimenter",
        "experiments": r"597\s+experiments",
        "derived_ratio": r"6\.8\b",
        "distribution_caveat": r"does not show the distribution",
    },
    "Q-089": {
        "participants": r"23\s+participants",
        "nep_mean_sd": r"NEP mean is\s*3\.30\s+with a standard deviation\s*\(SD\)\s*of\s*0\.562",
        "geb_shapiro_wilk": r"W\s*=\s*0\.894\s+and\s+p\s*=\s*0\.019",
    },
    "Q-090": {
        "articles": r"90\s+articles",
        "agreement_sd": r"93\.5%\s+with a standard deviation of\s*0\.04",
        "dimensions": r"(?:6|six)\s+dimensions",
        "categories_codes": r"29\s+categories,\s+and\s+117\s+codes",
        "systems": r"90\s+systems",
        "agents": r"207\s+agents",
    },
}


def check_requested_fields(question_id, response):
    return {
        label: bool(re.search(pattern, response, flags=re.IGNORECASE))
        for label, pattern in NUMERIC_FIELD_PATTERNS[question_id].items()
    }


def supplementary_audit(questions, active, answerable, unanswerable):
    bare_ids = sorted(
        q for q in answerable if questions[(q,)]["response"].strip().casefold() == "i don't know."
    )
    non_bare = sorted(answerable - set(bare_ids))
    behavior = {
        "bare_abstention_ids": bare_ids,
        "bare_abstention_count": len(bare_ids),
        "non_bare_answerable_count": len(non_bare),
        "faithfulness_by_response_group": {
            role: {
                "bare_abstention_mean": statistics.mean(
                    records[(q, "faithfulness")]["score"] for q in bare_ids
                ),
                "non_bare_response_mean": statistics.mean(
                    records[(q, "faithfulness")]["score"] for q in non_bare
                ),
            }
            for role, records in active.items()
        },
    }
    # Literal behavior classification only; this does not certify truth or complete explanation.
    actions = {}
    for q in sorted(unanswerable):
        response = questions[(q,)]["response"].strip().casefold()
        if response == "i don't know.":
            action = "bare_abstention"
        elif q == "Q-092" and "did not fail most" in response:
            action = "premise_rejection"
        elif q == "Q-096" and "does not explicitly state" in response:
            action = "premise_rejection"
        elif q == "Q-097" and "does not provide information" in response:
            action = "explanatory_abstention"
        else:
            action = "requires_review"
        actions[q] = action
    numeric = {}
    for q in sorted(NUMERIC_FIELD_PATTERNS):
        fields = check_requested_fields(q, questions[(q,)]["response"])
        count = sum(fields.values())
        numeric[q] = {
            "requested_field_matches": fields,
            "matched": count,
            "total": len(fields),
            "classification": (
                "all_fields_matched"
                if count == len(fields)
                else "some_fields_matched"
                if count
                else "no_fields_matched"
            ),
            "primary_factual_correctness": active["primary"][(q, "factual_correctness")]["score"],
            "secondary_factual_correctness": active["secondary"][(q, "factual_correctness")][
                "score"
            ],
        }
    return {
        "answerable_response_groups": behavior,
        "unanswerable_literal_response_actions": actions,
        "numerical_requested_fields": numeric,
        "numerical_question_classification_counts": dict(
            Counter(row["classification"] for row in numeric.values())
        ),
        "scope": "post_hoc_case_specific_diagnostic_not_replacement_scores",
    }


def sampling_sensitivity(snapshot, baseline, answerable, unanswerable):
    """Compare separately executed reverse-generation sensitivity scores to frozen baseline."""
    journal = rows(snapshot["ragas_http_events.jsonl"])
    events = {
        row["cache_key"]: row
        for row in journal
        if row["event_kind"] == "http_attempt_finished"
        and row.get("status_code") == 200
        and row.get("reverse_sampling_policy") == "per_question_body_occurrence_v1"
        and not row.get("truncated")
    }
    output = {}
    corrected = {}
    applicable = answerable | CONDITIONAL
    for role in ("primary", "secondary"):
        name = f"ragas_relevancy_sensitivity_{role}"
        summary = json.loads(snapshot[f"{name}_summary.json"])
        require(summary["successful"] == len(applicable), f"Incomplete sensitivity: {role}")
        require(summary["configuration"]["input_fingerprint"] == INPUT_HASH, "Input mismatch")
        fp = summary["config_fingerprint"]
        records = keyed(
            [row for row in rows(snapshot[f"{name}.jsonl"]) if row["config_fingerprint"] == fp],
            ("question_id",),
        )
        require(set(records) == {(q,) for q in applicable}, f"Invalid sensitivity scope: {role}")
        for (q,), row in records.items():
            require(row["status"] == "success", "Unsuccessful sensitivity result")
            require(
                row["judge_role"] == role and row["input_fingerprint"] == INPUT_HASH, "Mismatch"
            )
            require(
                type(row["score"]) in (int, float)
                and math.isfinite(row["score"])
                and -1.000000001 <= row["score"] <= 1.000000001,
                "Invalid sensitivity score",
            )
            keys = set(row["distinct_successful_reverse_request_keys"])
            require(len(keys) >= 3, "Insufficient distinct reverse request keys")
            require(
                all(
                    k in events
                    and events[k]["question_id"] == q
                    and events[k]["judge_role"] == role
                    for k in keys
                ),
                "Missing matching successful reverse requests",
            )
        corrected[role] = records
        comparison = paired_statistics(
            [
                {
                    "question_id": q,
                    "primary": baseline[role][(q, "answer_relevancy")]["score"],
                    "secondary": records[(q,)]["score"],
                }
                for q in sorted(answerable)
            ]
        )
        output[role] = {
            "comparison_labels": {"primary": "cached_baseline", "secondary": "separate_requests"},
            "answerable_comparison": comparison,
            "conditional": [
                {
                    "question_id": q,
                    "baseline": baseline[role][(q, "answer_relevancy")]["score"],
                    "separate_requests": records[(q,)]["score"],
                }
                for q in sorted(CONDITIONAL & unanswerable)
            ],
            "distinct_request_key_counts": dict(
                Counter(
                    len(set(row["distinct_successful_reverse_request_keys"]))
                    for row in records.values()
                )
            ),
        }
    output["corrected_interjudge_answerable_comparison"] = paired_statistics(
        [
            {
                "question_id": q,
                "primary": corrected["primary"][(q,)]["score"],
                "secondary": corrected["secondary"][(q,)]["score"],
            }
            for q in sorted(answerable)
        ]
    )
    output["cumulative_runner_attempts"] = sum(
        row["event_kind"] == "http_attempt_started" for row in journal
    )
    output["scope"] = "separate_reverse_requests_not_guaranteed_statistical_independence"
    return output


def secondary_calibration_audit(snapshot):
    summary = json.loads(snapshot["ragas_secondary_calibration_summary.json"])
    fp = summary["config_fingerprint"]
    require(
        digest(
            json.dumps(
                summary["configuration"], ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
        )
        == fp,
        "Secondary calibration configuration mismatch",
    )
    plan = keyed(summary["case_plan"], ("case_id",))
    records = keyed(rows(snapshot["ragas_secondary_calibration_results.jsonl"]), ("case_id",))
    require(len(plan) == 22 and plan.keys() == records.keys(), "Calibration coverage mismatch")
    require(
        len(records) == summary["successful"] == 22
        and summary["failed"] == summary["pending"] == 0,
        "Incomplete secondary calibration",
    )
    journal = rows(snapshot["ragas_secondary_calibration_http_events.jsonl"])
    starts = keyed([r for r in journal if r["event_kind"] == "http_attempt_started"], ("event_id",))
    finishes = keyed(
        [r for r in journal if r["event_kind"] == "http_attempt_finished"], ("event_id",)
    )
    require(set(finishes) <= set(starts), "Calibration finish without start")
    require(len(starts) == summary["cumulative_attempts"], "Calibration attempt count mismatch")
    numbers = {row["cumulative_attempt_number"] for row in starts.values()}
    require(numbers == set(range(1, len(starts) + 1)), "Calibration attempt numbering mismatch")
    successful_keys = {
        row["cache_key"]: row
        for row in finishes.values()
        if row.get("status_code") == 200 and not row.get("truncated")
    }
    diagnostics = []
    for key, case in plan.items():
        row = records[key]
        require(
            row["config_fingerprint"] == fp
            and row["status"] == "success"
            and row["metric"] == case["metric"]
            and row["expected"] == case["expected"],
            "Secondary calibration record mismatch",
        )
        expected = case["expected"]
        value = row["score"]
        require(type(value) in (float, int) and math.isfinite(value), "Invalid calibration score")
        if expected.get("observational"):
            verdict = None
            keys = set(row["distinct_successful_reverse_request_keys"])
            require(
                len(keys) >= 3
                and all(
                    k in successful_keys
                    and successful_keys[k]["question_id"] == key[0]
                    and successful_keys[k]["judge_role"] == "secondary"
                    for k in keys
                ),
                "Missing calibration reverse-generation evidence",
            )
        elif "behavior_met" in expected:
            verdict = row["behavior_met"] is expected["behavior_met"]
        else:
            lo, hi = expected["range"]
            verdict = lo <= value <= hi
        require(row["expectation_met"] is verdict, "Calibration expectation mismatch")
        diagnostics.append(
            {
                "case_id": key[0],
                "metric": row["metric"],
                "score": value,
                "expected": expected,
                "expectation_met": verdict,
            }
        )
    fixed = [row for row in diagnostics if row["expectation_met"] is not None]
    require(
        len(fixed) == summary["fixed_expectations_evaluated"] == 16
        and sum(row["expectation_met"] for row in fixed) == summary["fixed_expectations_met"],
        "Calibration summary expectation mismatch",
    )
    return {
        "execution_successful": len(records),
        "fixed_expectations_evaluated": len(fixed),
        "fixed_expectations_met": sum(row["expectation_met"] for row in fixed),
        "observational_cases": 6,
        "http_attempts": len(starts),
        "finished_attempts": len(finishes),
        "cases": diagnostics,
        "scope": "synthetic_calibration_not_independent_benchmark_validation",
    }


def analyze(review):
    snapshots = {}
    verified = {}
    directories = sorted(
        {
            directory / "manifest.json"
            for directory in review.iterdir()
            if archive_identity(directory.name).startswith("phase3")
        }
        | {archive_manifest(review / "phase1.8"), archive_manifest(review / "phase2.3")}
    )
    for manifest in directories:
        artifacts, parts = read_snapshot(manifest.parent)
        snapshots[archive_identity(manifest.parent.name)] = artifacts
        verified[archive_identity(manifest.parent.name)] = {
            "artifacts": len(artifacts),
            "parts": parts,
        }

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
            if applicable:
                lower = -1.0 if m == "answer_relevancy" else 0.0
                require(lower - 1e-9 <= score <= 1.0 + 1e-9, f"Out-of-range score: {q}/{m}")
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
    sensitivity = None
    if "phase3.7.3.1" in snapshots:
        sensitivity = sampling_sensitivity(
            snapshots["phase3.7.3.1"], active, answerable, unanswerable
        )
    calibration = None
    if "phase3.7.3.3" in snapshots:
        calibration = secondary_calibration_audit(snapshots["phase3.7.3.3"])
    return {
        "status": "verified",
        "secondary_calibration": calibration,
        "input_fingerprint": INPUT_HASH,
        "answer_relevancy_sampling_sensitivity": sensitivity,
        "verified_snapshots": verified,
        "active_standard_scores": {role: 456 for role in configs},
        "active_not_applicable": {role: 44 for role in configs},
        "historical_standard_rows": 30,
        "primary_direct_relevancy_count": len(direct),
        "paired_answerable_metrics": comparison,
        "supplementary_audit": supplementary_audit(questions, active, answerable, unanswerable),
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


def verify_freeze(review):
    freeze = json.loads((ROOT / "docs/judge-results-freeze.json").read_bytes())
    require(freeze["status"] == "approved", "Phase 3 freeze is not approved")
    count = 0
    for snapshot in freeze["snapshots"]:
        directory = review / Path(snapshot["directory"]).name
        artifacts, _ = read_snapshot(directory)
        expected = {item["artifact"]: item for item in snapshot["artifacts"]}
        require(artifacts.keys() == expected.keys(), f"Frozen artifact scope: {directory.name}")
        for name, data in artifacts.items():
            item = expected[name]
            require(
                len(data) == item["bytes"] and digest(data) == item["sha256"],
                f"Frozen artifact mismatch: {directory.name}/{name}",
            )
            count += 1
    return {"status": "verified", "snapshots": len(freeze["snapshots"]), "artifacts": count}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, default=ROOT / "review")
    parser.add_argument("--verify-freeze", action="store_true")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "results/private/phase3_final_analysis.json"
    )
    args = parser.parse_args()
    report = analyze(args.review)
    if args.verify_freeze:
        report["freeze_verification"] = verify_freeze(args.review)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
