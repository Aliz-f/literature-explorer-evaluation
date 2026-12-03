"""Offline Phase 4.8.1 robustness and functionality supplement."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

from literature_eval.rag_collection import atomic_write
from literature_eval.system_analysis import ROOT, ROUTES, require

SUPPLEMENTARY_DIRECTORY = ROOT / "results/private/phase4/4.8.1"
FIXED_ARTIFACTS = {
    "phase4.2.1": {
        "functionality_summary.json": "e53b8e40532bc25eb9524ddba0a39aef568ccb395d10c4883deac79168adb797"
    },
    "phase4.2.2": {
        "functionality_summary.json": "b471fad6aeb135a976f2ca96789c850bca8f207951ed2cc869e5a1c2bab5fda8"
    },
    "phase4.2.4": {
        "expansion_functionality_summary.json": "d92b168ab80f4cae6bb6918f2c3d5805df6b8f1b40b8135e363d81e603be0f48"
    },
    "phase4.3": {
        "retrievability_summary.json": "eee755c43500bb62fdc6f90d6ccacb865037431002205d40111c0f24732d751f"
    },
    "phase4.3.2": {
        "expansion_retrievability_summary.json": "686346fbf2a1249062ec8e0e2aee1655b825c49355d11d437fa5e302f61ea76c"
    },
    "phase4.4.4": {
        "expansion_consistency_combined_summary.json": "8b756fa6e596aab480c7dfa27a61b190080b5ae4e0368cab901f8fb7919cb3d3"
    },
    "phase4.5": {
        "paraphrase_summary.json": "fbeb7cd74b4148357e5d3074d16104a3f0fdf5f6f9b776a9dbe49e8e999785ca"
    },
}


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_artifact(root: Path, phase: str, name: str, expected: str):
    directory = root / f"review/{phase}"
    manifest_path = directory / "manifest.json"
    require(not directory.is_symlink() and not manifest_path.is_symlink(), "Unsafe archive")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = [item for item in manifest["artifacts"] if item["artifact"] == name]
    require(len(entries) == 1 and entries[0]["sha256"] == expected, "Artifact pin mismatch")
    chunks = []
    for part in entries[0]["parts"]:
        path = directory / part["file"]
        require(not path.is_symlink() and path.is_file(), "Missing or unsafe artifact part")
        data = path.read_bytes()
        require(
            len(data) == part["bytes"] and _digest(data) == part["sha256"],
            "Artifact part integrity mismatch",
        )
        chunks.append(data)
    data = b"".join(chunks)
    require(
        len(data) == entries[0]["bytes"] and _digest(data) == expected,
        "Artifact integrity mismatch",
    )
    return {"data": data, "sha256": expected}


def _approved_pins(root: Path, phase: str, names: tuple[str, ...]):
    approval_path = root / f"docs/{phase}-approved-archive.json"
    manifest_path = root / f"review/{phase}/manifest.json"
    approval = json.loads(approval_path.read_text(encoding="utf-8"))
    require(
        approval["phase"] == phase.removeprefix("phase")
        and approval["manifest_sha256"] == _digest(manifest_path.read_bytes()),
        "Archive approval mismatch",
    )
    return {name: approval["artifact_sha256"][name] for name in names}


def load_inputs(root: Path = ROOT):
    pins = dict(FIXED_ARTIFACTS)
    pins["phase4.6"] = _approved_pins(
        root,
        "phase4.6",
        ("multilingual_comparisons.json", "multilingual_summary.json"),
    )
    pins["phase4.7"] = _approved_pins(
        root,
        "phase4.7",
        ("source_explicit_comparisons.json", "source_explicit_summary.json"),
    )
    archives = {
        phase: {
            name: _read_artifact(root, phase, name, digest)
            for name, digest in artifacts.items()
        }
        for phase, artifacts in pins.items()
    }
    return archives


def _json(archives, phase, name):
    return json.loads(archives[phase][name]["data"])


def _transition(before: bool, after: bool) -> str:
    if before and after:
        return "both_hit"
    if before:
        return "baseline_only"
    if after:
        return "variant_only"
    return "neither_hit"


def paired_source_metrics(comparisons, variants):
    result = {}
    for endpoint in ROUTES:
        endpoint_rows = [row for row in comparisons if row["endpoint"] == endpoint]
        result[endpoint] = {}
        for label, version in variants.items():
            pairs = []
            for row in endpoint_rows:
                baseline = row["versions"]["baseline"]["source_diagnostic"]
                variant = row["versions"][version]["source_diagnostic"]
                if (
                    baseline is not None
                    and variant is not None
                    and baseline["expected_document_count"] > 0
                ):
                    require(
                        baseline["expected_document_count"]
                        == variant["expected_document_count"],
                        "Expected-source denominator changed",
                    )
                    pairs.append((baseline, variant))
            require(bool(pairs), "No comparable expected-source pairs")
            any_transitions = Counter()
            all_transitions = Counter()
            for baseline, variant in pairs:
                any_transitions[
                    _transition(
                        baseline["expected_document_hits"] > 0,
                        variant["expected_document_hits"] > 0,
                    )
                ] += 1
                all_transitions[
                    _transition(
                        baseline["expected_document_hits"]
                        == baseline["expected_document_count"],
                        variant["expected_document_hits"]
                        == variant["expected_document_count"],
                    )
                ] += 1

            def metrics(position):
                selected = [pair[position] for pair in pairs]
                denominator = len(selected)
                return {
                    "answerable_questions": denominator,
                    "any_source_hits": sum(item["expected_document_hits"] > 0 for item in selected),
                    "all_source_hits": sum(
                        item["expected_document_hits"] == item["expected_document_count"]
                        for item in selected
                    ),
                    "mrr": sum(
                        1 / item["first_expected_source_rank"]
                        for item in selected
                        if item["first_expected_source_rank"] is not None
                    )
                    / denominator,
                }

            result[endpoint][label] = {
                "baseline": metrics(0),
                "variant": metrics(1),
                "any_source_transitions": {
                    key: any_transitions[key]
                    for key in ("both_hit", "baseline_only", "variant_only", "neither_hit")
                },
                "all_source_transitions": {
                    key: all_transitions[key]
                    for key in ("both_hit", "baseline_only", "variant_only", "neither_hit")
                },
            }
    return result


def functionality_aggregate(initial, continuation, expansion):
    def identity(row):
        return row["case_id"], row["endpoint"]

    initially_missing = {identity(row) for row in initial["unexecuted_cases"]}
    continuation_completed = {identity(row) for row in continuation["cases"]}
    require(
        initially_missing == continuation_completed
        and continuation["combined_recorded_cases"] == initial["planned_cases"] == 8,
        "Functionality continuation does not exactly close the initial missing cases",
    )
    original_cases = initial["cases"] + continuation["cases"]
    all_cases = original_cases + expansion["cases"]
    require(
        len(original_cases) == 8
        and len({identity(row) for row in original_cases}) == 8
        and len(all_cases) == len({identity(row) for row in all_cases}) == 24,
        "Functionality aggregate denominator mismatch",
    )
    return {
        "initial_stage": {
            "planned_endpoint_cases": initial["planned_cases"],
            "recorded_endpoint_cases": initial["recorded_cases"],
            "missing_endpoint_cases": [
                {"case_id": case_id, "endpoint": endpoint}
                for case_id, endpoint in sorted(initially_missing)
            ],
            "reserved_attempts": initial["experiment_reserved_attempts"],
            "cumulative_attempts_after_stage": initial[
                "project_wide_cumulative_reserved_attempts"
            ],
        },
        "continuation_stage": {
            "planned_endpoint_cases": continuation["planned_cases"],
            "recorded_endpoint_cases": continuation["recorded_cases"],
            "completed_initially_missing_cases": [
                {"case_id": case_id, "endpoint": endpoint}
                for case_id, endpoint in sorted(continuation_completed)
            ],
            "remaining_initial_missing_cases": [],
            "reserved_attempts": continuation["experiment_reserved_attempts"],
            "cumulative_attempts_after_stage": continuation[
                "project_wide_cumulative_reserved_attempts"
            ],
        },
        "combined": {
            "endpoint_cases": len(all_cases),
            "original_endpoint_cases": len(original_cases),
            "supplementary_endpoint_cases": len(expansion["cases"]),
            "application_successes": sum(
                row["application_success"] is True for row in all_cases
            ),
            "status_counts": dict(
                sorted(Counter(str(row["status_code"]) for row in all_cases).items())
            ),
            "outcome_counts": dict(
                sorted(Counter(row["outcome"] for row in all_cases).items())
            ),
            "reserved_attempts": continuation["combined_reserved_attempts"]
            + expansion["experiment_reserved_attempts"],
            "missing_endpoint_cases_after_continuation": [],
        },
    }


def _accounting(archives, final_summary):
    r1 = _json(archives, "phase4.3", "retrievability_summary.json")
    rx = _json(
        archives, "phase4.3.2", "expansion_retrievability_summary.json"
    )
    consistency = _json(
        archives, "phase4.4.4", "expansion_consistency_combined_summary.json"
    )
    paraphrase = _json(archives, "phase4.5", "paraphrase_summary.json")
    multilingual = _json(archives, "phase4.6", "multilingual_summary.json")
    source = _json(archives, "phase4.7", "source_explicit_summary.json")

    def segment(phase, label, attempts, end):
        return {
            "phase": phase,
            "experiment": label,
            "reserved_attempts": attempts,
            "cumulative_start": end - attempts,
            "cumulative_end": end,
        }

    segments = [
        segment("1-2", "frozen baseline collection", 200, 200),
        segment("4.2.1", "initial functionality", 4, 204),
        segment("4.2.2", "functionality continuation", 5, 209),
        segment("4.3", "initial retrievability", r1["experiment_reserved_attempts"], 249),
        segment("4.4", "initial consistency", consistency["initial_live_attempts"], 289),
        segment(
            "4.4.4",
            "supplementary consistency",
            consistency["supplementary_live_attempts"],
            consistency["project_wide_cumulative_reserved_attempts"],
        ),
        segment("4.2.4", "supplementary functionality", 16, 385),
        segment(
            "4.3.2",
            "supplementary retrievability",
            rx["experiment_reserved_attempts"],
            rx["project_wide_cumulative_reserved_attempts"],
        ),
        segment(
            "4.5",
            "paraphrases",
            paraphrase["experiment_reserved_attempts"],
            paraphrase["project_wide_cumulative_reserved_attempts"],
        ),
        segment(
            "4.6",
            "multilingual",
            multilingual["experiment_reserved_attempts"],
            multilingual["project_wide_cumulative_reserved_attempts"],
        ),
        segment(
            "4.7",
            "source explicit",
            source["experiment_reserved_attempts"],
            source["project_wide_cumulative_reserved_attempts"],
        ),
    ]
    require(
        all(left["cumulative_end"] == right["cumulative_start"] for left, right in zip(segments, segments[1:], strict=True))
        and segments[-1]["cumulative_end"]
        == final_summary["project_wide_cumulative_reserved_attempts"]
        == 645,
        "Chronological request accounting is not contiguous",
    )
    return segments


def build_supplementary(root: Path = ROOT):
    archives = load_inputs(root)
    multilingual_comparisons = _json(
        archives, "phase4.6", "multilingual_comparisons.json"
    )
    source_comparisons = _json(
        archives, "phase4.7", "source_explicit_comparisons.json"
    )
    initial = _json(archives, "phase4.2.1", "functionality_summary.json")
    continuation = _json(archives, "phase4.2.2", "functionality_summary.json")
    expansion = _json(
        archives, "phase4.2.4", "expansion_functionality_summary.json"
    )
    final_summary = _json(archives, "phase4.7", "source_explicit_summary.json")
    multilingual = paired_source_metrics(
        multilingual_comparisons,
        {"finnish": "finnish-01", "persian": "persian-01"},
    )
    source_explicit = paired_source_metrics(
        source_comparisons, {"source_explicit": "source-explicit-01"}
    )
    functionality = functionality_aggregate(initial, continuation, expansion)
    provenance = {
        phase: {
            "archive": f"review/{phase}",
            "artifact_sha256": {
                name: artifact["sha256"] for name, artifact in sorted(artifacts.items())
            },
        }
        for phase, artifacts in sorted(archives.items())
    }
    report = {
        "phase": "4.8.1",
        "status": "offline_supplementary_synthesis_complete",
        "network_requests": {"target": 0, "judge": 0, "embedding": 0},
        "multilingual_source_metrics": multilingual,
        "source_explicit_metrics": source_explicit,
        "functionality_aggregate": functionality,
        "chronological_request_accounting": _accounting(archives, final_summary),
        "final_cumulative_target_attempts": 645,
        "provenance": provenance,
        "limitations": [
            "Expected-source matches are identifier diagnostics, not relevance or correctness scores.",
            "MRR uses the fixed answerable denominators and assigns zero contribution to misses.",
            "Language and source-explicit cohorts are fixed descriptive samples.",
            "Source naming and translation differences do not establish causal mechanisms.",
            "Functionality HTTP/application outcomes are not exhaustive semantic quality judgments.",
        ],
        "phase5_boundary": "No Phase 5 or Phase 6 analysis is implemented.",
    }
    return report


def source_metric_rows(report):
    rows = []
    for experiment, metrics in (
        ("multilingual", report["multilingual_source_metrics"]),
        ("source_explicit", report["source_explicit_metrics"]),
    ):
        for endpoint, variants in metrics.items():
            for variant, values in variants.items():
                for version in ("baseline", "variant"):
                    metric = values[version]
                    rows.append(
                        {
                            "experiment": experiment,
                            "endpoint": endpoint,
                            "variant": variant,
                            "version": version,
                            **metric,
                            "any_source_transitions": json.dumps(
                                values["any_source_transitions"], sort_keys=True
                            ),
                            "all_source_transitions": json.dumps(
                                values["all_source_transitions"], sort_keys=True
                            ),
                        }
                    )
    return rows


def functionality_rows(report):
    result = []
    for stage in ("initial_stage", "continuation_stage", "combined"):
        values = report["functionality_aggregate"][stage]
        result.append(
            {
                "stage": stage,
                "planned_endpoint_cases": values.get("planned_endpoint_cases"),
                "recorded_endpoint_cases": values.get("recorded_endpoint_cases"),
                "endpoint_cases": values.get("endpoint_cases"),
                "application_successes": values.get("application_successes"),
                "reserved_attempts": values["reserved_attempts"],
                "missing_or_remaining_cases": json.dumps(
                    values.get(
                        "missing_endpoint_cases",
                        values.get("remaining_initial_missing_cases", []),
                    ),
                    sort_keys=True,
                ),
                "status_counts": json.dumps(values.get("status_counts", {}), sort_keys=True),
                "outcome_counts": json.dumps(values.get("outcome_counts", {}), sort_keys=True),
            }
        )
    return result


def _write_csv(path: Path, rows: list[dict]) -> None:
    require(bool(rows), "Cannot write empty supplementary CSV")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        newline="",
        dir=path.parent,
        prefix=f".{path.name}.",
        delete=False,
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        handle.flush()
        os.fsync(handle.fileno())
        temporary = Path(handle.name)
    temporary.chmod(0o600)
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-directory", type=Path, default=SUPPLEMENTARY_DIRECTORY)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    report = build_supplementary()
    if args.verify_only:
        print(
            json.dumps(
                {
                    "status": report["status"],
                    "final_cumulative_target_attempts": report[
                        "final_cumulative_target_attempts"
                    ],
                    "new_requests": 0,
                },
                indent=2,
            )
        )
        return
    args.output_directory.mkdir(parents=True, exist_ok=True)
    json_path = args.output_directory / "phase4_supplementary_synthesis.json"
    source_csv = args.output_directory / "phase4_robustness_source_metrics.csv"
    functionality_csv = args.output_directory / "phase4_functionality_aggregate.csv"
    atomic_write(json_path, report)
    _write_csv(source_csv, source_metric_rows(report))
    _write_csv(functionality_csv, functionality_rows(report))
    print(
        json.dumps(
            {
                "json": str(json_path),
                "source_metrics_csv": str(source_csv),
                "functionality_csv": str(functionality_csv),
                "new_requests": 0,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
