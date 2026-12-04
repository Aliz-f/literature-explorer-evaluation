"""Descriptive metric statistics and matched judge agreement."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from collections import Counter

from literature_eval.artifact_integrity import VerifiedArtifact, restore_artifact, verify_snapshot
from literature_eval.canonical_results import (
    CONDITIONAL_IDS,
    STANDARD_METRICS,
    load_canonical_results,
)
from literature_eval.evidence_consolidation import FREEZE_PIN, PHASE4_PINS, TABLE_COUNTS, digest
from literature_eval.historical_paths import archive_path
from literature_eval.system_analysis import ROOT, percentile, require, rows, unique_index

EVIDENCE_PIN = "6ab856faba65991c7ccbbfdbd973258aa82a9a583748c583f93f9d806783e549"
PRIMARY_CALIBRATION_PIN = "7d189b87b0cfd5d6af535cea7193496962ee6cc751a8a5ff6506d698e27934a1"
FINAL_ANALYSIS_PIN = "926ec8b731ceae3eb95ba9d5b3f43ab7126ce03e8ed15266c3d828bf1ce6863b"
ROLES = ("primary", "secondary")
DIRECT = "direct_response_relevancy"
ABSTENTION = "structured_abstention"
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 5204
DISAGREEMENT_THRESHOLD = 0.3
OUTPUT = "results/private/metric-statistics"
ARCHIVE = "review/phase5.2.4"


def pinned_json(root, phase, name, pin):
    artifact = verify_snapshot(root / "review" / phase)[name]
    require(artifact.sha256 == pin, f"Approved source changed: {phase}/{name}")
    return json.loads(artifact.data)


def load_evidence(root):
    directory = archive_path(root / "review/phase5.1")
    require(
        digest((directory / "manifest.json").read_bytes()) == EVIDENCE_PIN,
        "Phase 5.1 approved manifest changed",
    )
    require(
        digest((root / "docs/judge-results-freeze.json").read_bytes()) == FREEZE_PIN,
        "Phase 3 freeze changed",
    )
    artifacts = verify_snapshot(directory)
    expected_names = {f"{name}.jsonl" for name in TABLE_COUNTS}
    require(
        set(artifacts) == expected_names | {"phase5_evidence_manifest.json"},
        "Phase 5.1 artifact scope changed",
    )
    manifest = json.loads(artifacts["phase5_evidence_manifest.json"].data)
    entries = unique_index(manifest["artifacts"], lambda item: item["file"])
    require(set(entries) == expected_names, "Inner evidence manifest scope changed")
    for name in expected_names:
        require(
            entries[name]["sha256"] == artifacts[name].sha256
            and entries[name]["bytes"] == len(artifacts[name].data),
            f"Inner evidence fingerprint mismatch: {name}",
        )
    require(
        manifest["row_counts"] == TABLE_COUNTS
        and manifest["phase3_freeze_sha256"] == FREEZE_PIN
        and manifest["phase4_manifest_sha256"] == PHASE4_PINS
        and manifest["target_attempts"] == 645
        and manifest["network_requests"] == {"target": 0, "judge": 0, "embedding": 0},
        "Evidence provenance or accounting mismatch",
    )
    questions = rows(artifacts["baseline_questions.jsonl"])
    scores = rows(artifacts["canonical_scores.jsonl"])
    canonical, summary = load_canonical_results(root / "review")
    require(scores == canonical, "Canonical score rows differ from approved original records")
    require(summary == manifest["canonical_score_summary"], "Canonical summary mismatch")
    require(len(questions) == 100 and len(scores) == 1113, "Baseline denominator changed")
    return questions, scores, manifest


def bootstrap_mean(values, key):
    """Fixed-seed question-level resampling; descriptive, not population inference."""
    if len(values) < 2:
        return None
    seed = int(digest(f"{BOOTSTRAP_SEED}:{key}".encode())[:16], 16)
    rng = random.Random(seed)
    means = [
        statistics.fmean(rng.choices(values, k=len(values))) for _ in range(BOOTSTRAP_RESAMPLES)
    ]
    return {"lower": percentile(means, 0.025), "upper": percentile(means, 0.975)}


def describe(values, *, interval_key=None):
    require(all(math.isfinite(value) for value in values), "Nonfinite metric observation")
    n = len(values)
    q1 = percentile(values, 0.25)
    q3 = percentile(values, 0.75)
    return {
        "n": n,
        "mean": statistics.fmean(values) if n else None,
        "median": statistics.median(values) if n else None,
        "sample_sd": statistics.stdev(values) if n > 1 else None,
        "minimum": min(values) if n else None,
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1 if n else None,
        "maximum": max(values) if n else None,
        "bootstrap_mean_95": bootstrap_mean(values, interval_key)
        if interval_key is not None
        else None,
    }


def histogram(values):
    bins = {"negative": 0, "[0,.2)": 0, "[.2,.4)": 0, "[.4,.6)": 0, "[.6,.8)": 0, "[.8,1]": 0}
    for value in values:
        require(-1.000000001 <= value <= 1.000000001, "Score outside supported range")
        if value < 0:
            label = "negative"
        elif value < 0.2:
            label = "[0,.2)"
        elif value < 0.4:
            label = "[.2,.4)"
        elif value < 0.6:
            label = "[.4,.6)"
        elif value < 0.8:
            label = "[.6,.8)"
        else:
            label = "[.8,1]"
        bins[label] += 1
    return bins


def score_index(questions, scores):
    qindex = unique_index(questions, lambda q: q["question_id"])
    index = unique_index(scores, lambda s: (s["judge_role"], s["question_id"], s["metric"]))
    for s in scores:
        q = qindex[s["question_id"]]
        require(
            all(s[field] == q[field] for field in ("question_type", "difficulty", "answerable"))
            and q["scores"][f"{s['judge_role']}_{s['metric']}"] == s["score"],
            "Score/question linkage mismatch",
        )
    return index


def metric_specs(answerable):
    return (
        [(role, metric) for role in ROLES for metric in STANDARD_METRICS]
        + [("primary", DIRECT)]
        + ([] if answerable else [(role, ABSTENTION) for role in ROLES])
    )


def expected_applicable(q, metric):
    if metric == ABSTENTION:
        return not q["answerable"]
    if q["answerable"]:
        return True
    return q["question_id"] in CONDITIONAL_IDS and metric in {
        "faithfulness",
        "answer_relevancy",
        DIRECT,
    }


def metric_summary(group, index, role, metric, *, interval_key=None):
    counts = Counter()
    values = []
    for q in sorted(group, key=lambda row: row["question_id"]):
        applicable = expected_applicable(q, metric)
        row = index.get((role, q["question_id"], metric))
        if not applicable:
            counts["not_applicable"] += 1
            require(
                row is None or (not row["applicable"] and row["score"] is None),
                "Unexpected score for inapplicable metric",
            )
            continue
        if row is None or row["score"] is None or row["status"] != "success":
            counts["missing"] += 1
            continue
        require(row["applicable"], "Applicable score marked not applicable")
        values.append(row["score"])
    return {
        "judge_role": role,
        "metric": metric,
        "metric_family": (
            "standard_ragas"
            if metric in STANDARD_METRICS
            else "structured_abstention"
            if metric == ABSTENTION
            else "supplementary_direct_relevancy"
        ),
        "question_count": len(group),
        "applicable_count": len(group) - counts["not_applicable"],
        "observed_count": len(values),
        "missing_count": counts["missing"],
        "not_applicable_count": counts["not_applicable"],
        **describe(values, interval_key=interval_key),
        "histogram": histogram(values),
    }


def group_rows(group, index, *, grouping, question_type=None, difficulty=None, intervals=False):
    if not group:
        return []
    answerable = group[0]["answerable"]
    require(all(q["answerable"] == answerable for q in group), "Mixed answerability stratum")
    scope = "answerable" if answerable else "unanswerable"
    output = []
    for role, metric in metric_specs(answerable):
        interval_key = f"{scope}:{role}:{metric}" if intervals and answerable else None
        output.append(
            {
                "grouping": grouping,
                "scope": scope,
                "question_type": question_type,
                "difficulty": difficulty,
                **metric_summary(group, index, role, metric, interval_key=interval_key),
            }
        )
    return output


def descriptive_tables(questions, index):
    overall, subgroups, strata = [], [], []
    for answerable in (True, False):
        group = [q for q in questions if q["answerable"] == answerable]
        overall.extend(group_rows(group, index, grouping="overall", intervals=True))
        types = sorted({q["question_type"] for q in group})
        for kind in types:
            selected = [q for q in group if q["question_type"] == kind]
            subgroups.extend(
                group_rows(selected, index, grouping="question_type", question_type=kind)
            )
            for difficulty in ("easy", "medium", "hard"):
                subset = [q for q in selected if q["difficulty"] == difficulty]
                strata.append(
                    {
                        "scope": "answerable" if answerable else "unanswerable",
                        "question_type": kind,
                        "difficulty": difficulty,
                        "question_count": len(subset),
                    }
                )
                subgroups.extend(
                    group_rows(
                        subset,
                        index,
                        grouping="type_by_difficulty",
                        question_type=kind,
                        difficulty=difficulty,
                    )
                )
        for difficulty in ("easy", "medium", "hard"):
            subset = [q for q in group if q["difficulty"] == difficulty]
            subgroups.extend(
                group_rows(subset, index, grouping="difficulty", difficulty=difficulty)
            )
    return overall, subgroups, strata


def tied_ranks(values):
    ordered = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.0] * len(values)
    start = 0
    while start < len(values):
        end = start + 1
        while end < len(values) and values[ordered[end]] == values[ordered[start]]:
            end += 1
        rank = (start + 1 + end) / 2
        for position in ordered[start:end]:
            ranks[position] = rank
        start = end
    return ranks


def correlation(left, right):
    if len(left) < 2 or len(set(left)) < 2 or len(set(right)) < 2:
        return None
    return statistics.correlation(left, right)


def paired_summary(pairs, *, key, interval=False):
    left = [p["primary"] for p in pairs]
    right = [p["secondary"] for p in pairs]
    differences = [b - a for a, b in zip(left, right, strict=True)]
    absolute = [abs(value) for value in differences]
    n = len(pairs)
    ranked = sorted(pairs, key=lambda p: (-abs(p["secondary"] - p["primary"]), p["question_id"]))
    return {
        "paired_n": n,
        "primary_mean": statistics.fmean(left) if n else None,
        "secondary_mean": statistics.fmean(right) if n else None,
        "secondary_minus_primary": describe(differences, interval_key=key if interval else None),
        "absolute_difference": describe(absolute),
        "pearson": correlation(left, right),
        "spearman": correlation(tied_ranks(left), tied_ranks(right)),
        "exact_equal_count": sum(a == b for a, b in zip(left, right, strict=True)),
        "absolute_difference_at_least_0_3": sum(
            value >= DISAGREEMENT_THRESHOLD for value in absolute
        ),
        "largest_disagreements": ranked[:5],
    }


def abstention_agreement(pairs):
    n = len(pairs)
    require(all(p[role] in (0, 1) for p in pairs for role in ROLES), "Invalid binary score")
    cells = Counter((int(p["primary"]), int(p["secondary"])) for p in pairs)
    observed = (cells[0, 0] + cells[1, 1]) / n if n else None
    p1 = sum(p["primary"] for p in pairs) / n if n else None
    p2 = sum(p["secondary"] for p in pairs) / n if n else None
    chance = p1 * p2 + (1 - p1) * (1 - p2) if n else None
    return {
        "paired_n": n,
        "primary_behavior_met": sum(p["primary"] for p in pairs),
        "secondary_behavior_met": sum(p["secondary"] for p in pairs),
        "both_met": cells[1, 1],
        "primary_only": cells[1, 0],
        "secondary_only": cells[0, 1],
        "neither_met": cells[0, 0],
        "observed_agreement": observed,
        "cohen_kappa": (observed - chance) / (1 - chance)
        if chance is not None and chance != 1
        else None,
    }


def judge_tables(questions, index):
    pairs, summaries = [], []
    for scope, metric in [
        *[("answerable", metric) for metric in STANDARD_METRICS],
        ("conditional_unanswerable", "faithfulness"),
        ("conditional_unanswerable", "answer_relevancy"),
        ("unanswerable", ABSTENTION),
    ]:
        eligible = [
            q
            for q in questions
            if (scope == "answerable" and q["answerable"])
            or (scope == "conditional_unanswerable" and q["question_id"] in CONDITIONAL_IDS)
            or (scope == "unanswerable" and not q["answerable"])
        ]
        matched = []
        for q in sorted(eligible, key=lambda row: row["question_id"]):
            qid = q["question_id"]
            selected = [index.get((role, qid, metric)) for role in ROLES]
            if any(
                row is None
                or not row["applicable"]
                or row["score"] is None
                or row["status"] != "success"
                for row in selected
            ):
                continue
            primary, secondary = selected
            item = {
                "scope": scope,
                "metric": metric,
                "question_id": qid,
                "question_type": q["question_type"],
                "difficulty": q["difficulty"],
                "primary": primary["score"],
                "secondary": secondary["score"],
                "difference": secondary["score"] - primary["score"],
                "absolute_difference": abs(secondary["score"] - primary["score"]),
                "primary_source_record_id": primary["source_record_id"],
                "secondary_source_record_id": secondary["source_record_id"],
                "primary_configuration_fingerprint": primary["configuration_fingerprint"],
                "secondary_configuration_fingerprint": secondary["configuration_fingerprint"],
            }
            matched.append(item)
        pairs.extend(matched)
        summary = (
            abstention_agreement(matched)
            if metric == ABSTENTION
            else paired_summary(
                matched, key=f"paired:{scope}:{metric}", interval=scope == "answerable"
            )
        )
        summaries.append(
            {
                "scope": scope,
                "metric": metric,
                "eligible_n": len(eligible),
                "missing_pairs": len(eligible) - len(matched),
                **summary,
            }
        )
    return pairs, summaries


def sensitivity(questions, index):
    output = {}
    for role in ROLES:
        output[role] = {}
        for scope in ("answerable", "conditional_unanswerable"):
            qids = sorted(
                q["question_id"]
                for q in questions
                if (
                    q["answerable"]
                    if scope == "answerable"
                    else q["question_id"] in CONDITIONAL_IDS
                )
            )
            selected = []
            for qid in qids:
                row = index[role, qid, "answer_relevancy"]
                require(
                    row["reporting_policy"] == "corrected_separate_reverse_requests",
                    "Corrected relevancy policy changed",
                )
                selected.append(
                    {
                        "question_id": qid,
                        "original": row["original_score"],
                        "corrected": row["score"],
                    }
                )
            differences = [row["corrected"] - row["original"] for row in selected]
            output[role][scope] = {
                "n": len(selected),
                "original_mean": statistics.fmean(row["original"] for row in selected),
                "corrected_mean": statistics.fmean(row["corrected"] for row in selected),
                "corrected_minus_original": describe(differences),
                "mean_absolute_difference": statistics.fmean(map(abs, differences)),
                "largest_changes": sorted(
                    selected,
                    key=lambda row: (-abs(row["corrected"] - row["original"]), row["question_id"]),
                )[:5],
            }
    return output


def calibration(root):
    primary = pinned_json(
        root, "phase3.4.1.1", "ragas_methodology_calibration_summary.json", PRIMARY_CALIBRATION_PIN
    )
    final = pinned_json(root, "phase3.7.3.4", "phase3_final_analysis_v4.json", FINAL_ANALYSIS_PIN)
    secondary = final["secondary_calibration"]
    relevant = (
        "case_id",
        "assessment_kind",
        "actual_outcome",
        "expected_outcome",
        "passed",
        "execution_passed",
        "acceptance_applicable",
        "score",
        "case_provenance",
    )
    primary_cases = [{key: row.get(key) for key in relevant} for row in primary["results"]]
    require(
        len(primary_cases) == 18 and len(secondary["cases"]) == 22, "Calibration coverage changed"
    )
    return {
        "primary": {
            "source_artifact": "review/phase3.4.1.1/ragas_methodology_calibration_summary.json",
            "source_sha256": PRIMARY_CALIBRATION_PIN,
            "acceptance": primary["acceptance"],
            "fixed_expectations_evaluated": sum(r["acceptance_applicable"] for r in primary_cases),
            "fixed_expectations_met": sum(r["passed"] is True for r in primary_cases),
            "cases": primary_cases,
        },
        "secondary": {
            "source_artifact": "review/phase3.7.3.4/phase3_final_analysis_v4.json",
            "source_sha256": FINAL_ANALYSIS_PIN,
            **secondary,
        },
        "historical_sampling_scope": final["answer_relevancy_sampling_sensitivity"]["scope"],
        "limitations": [
            "Synthetic calibration is not independent validation or human ground truth.",
            "Primary and secondary calibration suites differ; their pass fractions are not comparable rankings.",
            "Correct and incorrect responses can both be relevant; relevancy is not correctness.",
            "Secondary factual correctness failed the unsupported synthetic case (0.5).",
            "Distinct reverse requests do not guarantee statistical independence.",
        ],
    }


def build_statistics(root=ROOT):
    questions, scores, manifest = load_evidence(root)
    index = score_index(questions, scores)
    overall, subgroups, strata = descriptive_tables(questions, index)
    pairs, agreement = judge_tables(questions, index)
    require(
        len(overall) == 24 and len(subgroups) == 322 and len(pairs) == 466 and len(agreement) == 8,
        "Statistics denominator changed",
    )
    require(
        all(row["missing_count"] == 0 for row in overall + subgroups)
        and all(row["missing_pairs"] == 0 for row in agreement),
        "Missing approved observations",
    )
    for row in overall:
        if row["scope"] == "answerable" and row["metric"] in STANDARD_METRICS:
            expected = manifest["canonical_score_summary"]["answerable_means"][row["judge_role"]][
                row["metric"]
            ]
            require(
                row["n"] == 90 and math.isclose(row["mean"], expected, abs_tol=1e-12),
                "Overall mean differs from approved canonical result",
            )
    tables = {
        "phase5_metric_overall": overall,
        "phase5_metric_subgroups": subgroups,
        "phase5_judge_pairs": pairs,
        "phase5_judge_agreement": agreement,
    }
    summary = {
        "phases": ["5.2", "5.3", "5.4"],
        "status": "offline_statistics_complete",
        "schema_version": "1.0.0",
        "row_counts": {name: len(table) for name, table in tables.items()},
        "source_manifest_sha256": EVIDENCE_PIN,
        "source_artifact_sha256": {item["file"]: item["sha256"] for item in manifest["artifacts"]},
        "phase3_freeze_sha256": FREEZE_PIN,
        "question_type_counts": dict(
            sorted(Counter(q["question_type"] for q in questions).items())
        ),
        "difficulty_counts": dict(sorted(Counter(q["difficulty"] for q in questions).items())),
        "strata_counts": strata,
        "answer_relevancy_sensitivity": sensitivity(questions, index),
        "calibration": calibration(root),
        "bootstrap": {
            "resamples": BOOTSTRAP_RESAMPLES,
            "base_seed": BOOTSTRAP_SEED,
            "method": "percentile, question-level resampling with replacement",
            "scope": "answerable overall means and matched signed judge differences only",
            "interpretation": "exploratory conditional resampling; not population confidence intervals",
        },
        "limitations": [
            "Fixed quota benchmark; repeated robustness observations excluded from score denominators.",
            "Judge roles are separate; no pooled judge score or accuracy threshold is implied.",
            "Unanswerable conditional metrics and structured abstention are separately reported.",
            "Direct Response Relevancy is primary-only, supplementary and not standard Ragas.",
            "Subgroup sizes are descriptive; no significance tests or multiplicity claims.",
            "Sample SD uses n-1; quartiles use linear interpolation; undefined statistics are null.",
            "Correlation measures association, not agreement or judge validity.",
            "A difference of 0.3 is a descriptive diagnostic, not a validated failure threshold.",
        ],
        "target_attempts": 645,
        "network_requests": {"target": 0, "judge": 0, "embedding": 0},
    }
    return tables, summary


def serialized_outputs(tables, summary):
    output = {
        f"{name}.jsonl": "".join(
            json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
            for row in table
        ).encode("utf-8")
        for name, table in tables.items()
    }
    manifest = {
        **summary,
        "artifacts": [
            {"file": name, "bytes": len(data), "sha256": digest(data)}
            for name, data in sorted(output.items())
        ],
    }
    output["phase5_statistics_summary.json"] = (
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"
    ).encode("utf-8")
    return output


def write_outputs(root, tables, summary):
    destination = root / OUTPUT
    require(
        not any(p.is_symlink() for p in (destination, *destination.parents)),
        "Unsafe statistics output ancestry",
    )
    artifacts = [
        VerifiedArtifact(name, data, digest(data), "offline Phases 5.2-5.4", "phase5.2.4", False)
        for name, data in serialized_outputs(tables, summary).items()
    ]
    for artifact in artifacts:
        restore_artifact(artifact, destination, verify_only=True)
    for artifact in artifacts:
        restore_artifact(artifact, destination)
    return destination


def verify_export(root, tables, summary):
    exported = verify_snapshot(root / ARCHIVE)
    expected = serialized_outputs(tables, summary)
    require(exported.keys() == expected.keys(), "Statistics archive scope mismatch")
    for name, data in expected.items():
        require(exported[name].data == data, f"Statistics export differs: {name}")
    return len(exported)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-only", action="store_true")
    mode.add_argument("--verify-export", action="store_true")
    args = parser.parse_args()
    tables, summary = build_statistics()
    count = verify_export(ROOT, tables, summary) if args.verify_export else None
    destination = (
        None
        if args.verify_only or args.verify_export
        else str(write_outputs(ROOT, tables, summary))
    )
    print(
        json.dumps(
            {
                "status": summary["status"],
                "row_counts": summary["row_counts"],
                "target_attempts": summary["target_attempts"],
                "new_requests": 0,
                "verified_export_artifacts": count,
                "output": destination,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
