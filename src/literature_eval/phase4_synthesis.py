"""Phase 4.8: verify and synthesize Phase 4 archives without network requests."""

from __future__ import annotations

import argparse
import csv
import json
import os
import tempfile
from pathlib import Path

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.phase4_archive import load_approved_archive, verify_trial_archive
from literature_eval.rag_collection import atomic_write
from literature_eval.system_analysis import ROOT, require
from literature_eval.system_source_explicit import (
    load_design as load_source_design,
)
from literature_eval.system_source_explicit import (
    plan as source_plan,
)
from literature_eval.system_source_explicit import (
    verify_previous as verify_pre_source,
)

OUTPUT_DIRECTORY = ROOT / "results/private/phase4/4.8"
BASELINE_PIN = "579ecf610a43c65773f8d210dd4bc92fb66d99188ff2f752f3dae9bff240022a"


def _json(artifacts, name):
    return json.loads(artifacts[name].data)


def _snapshot(root, phase):
    artifacts = verify_snapshot(root / f"review/{phase}")
    return artifacts, {name: item.sha256 for name, item in sorted(artifacts.items())}


def verify_inputs(root: Path = ROOT):
    prior, start, multilingual_approval = verify_pre_source(root)
    design = load_source_design(root)
    spec = source_plan(design[0], start, multilingual_approval)
    source_artifacts, source_approval = load_approved_archive(root, "4.7")
    reservations, source_summary, _ = verify_trial_archive(
        source_artifacts,
        prior,
        spec,
        design[0],
        prefix="source_explicit",
        query_fields={"source-explicit-01": "source_explicit"},
        expected_start=start,
    )
    require(
        len(reservations) == source_summary["project_wide_cumulative_reserved_attempts"] - 200,
        "Final Phase 4 reservation coverage mismatch",
    )
    archives = {}
    for phase in (
        "phase4.1",
        "phase4.2.1",
        "phase4.2.2",
        "phase4.2.4",
        "phase4.3",
        "phase4.3.2",
        "phase4.4.4",
        "phase4.5",
    ):
        archives[phase] = _snapshot(root, phase)
    require(
        archives["phase4.1"][0]["baseline_system_analysis.json"].sha256 == BASELINE_PIN,
        "Phase 4.1 archive changed",
    )
    multilingual_artifacts, multilingual_approval = load_approved_archive(root, "4.6")
    archives["phase4.6"] = (multilingual_artifacts, multilingual_approval["artifact_sha256"])
    archives["phase4.7"] = (source_artifacts, source_approval["artifact_sha256"])
    return archives, source_summary


def _row(
    phase,
    label,
    planned,
    observed,
    missing,
    attempts,
    cumulative,
    status,
    protocol,
    provenance,
    limitation,
):
    return {
        "phase": phase,
        "experiment": label,
        "planned_denominator": planned,
        "observed_denominator": observed,
        "missing_responses": missing,
        "reserved_attempts": attempts,
        "cumulative_reserved_attempts": cumulative,
        "status": status,
        "protocol_sha256": protocol,
        "provenance": provenance,
        "limitation": limitation,
    }


def build_synthesis(root: Path = ROOT):
    archives, final_summary = verify_inputs(root)
    baseline = _json(archives["phase4.1"][0], "baseline_system_analysis.json")
    f1 = _json(archives["phase4.2.1"][0], "functionality_summary.json")
    f2 = _json(archives["phase4.2.2"][0], "functionality_summary.json")
    fx = _json(archives["phase4.2.4"][0], "expansion_functionality_summary.json")
    r1 = _json(archives["phase4.3"][0], "retrievability_summary.json")
    rx = _json(archives["phase4.3.2"][0], "expansion_retrievability_combined_summary.json")
    consistency = _json(archives["phase4.4.4"][0], "expansion_consistency_combined_summary.json")
    paraphrase = _json(archives["phase4.5"][0], "paraphrase_summary.json")
    paraphrase_pairs = _json(archives["phase4.5"][0], "paraphrase_paired_summary.json")
    multilingual = _json(archives["phase4.6"][0], "multilingual_summary.json")
    multilingual_language = _json(archives["phase4.6"][0], "multilingual_language_summary.json")
    source = _json(archives["phase4.7"][0], "source_explicit_summary.json")
    source_pairs = _json(archives["phase4.7"][0], "source_explicit_paired_summary.json")
    rows = [
        _row(
            "4.1",
            "frozen baseline",
            200,
            200,
            0,
            0,
            200,
            baseline["status"],
            None,
            {"archive": "review/phase4.1", "artifact_sha256": archives["phase4.1"][1]},
            "Historical latency may include queue time; filename hits do not establish relevance.",
        ),
        _row(
            "4.2.1",
            "initial functionality",
            f1["planned_cases"],
            f1["recorded_cases"],
            len(f1["unexecuted_cases"]),
            f1["experiment_reserved_attempts"],
            f1["project_wide_cumulative_reserved_attempts"],
            f1["status"],
            f1["protocol_sha256"],
            {"archive": "review/phase4.2.1", "artifact_sha256": archives["phase4.2.1"][1]},
            "HTTP success is not semantic success; deliberately malformed inputs were excluded.",
        ),
        _row(
            "4.2.2",
            "functionality continuation",
            f2["planned_cases"],
            f2["recorded_cases"],
            len(f2["unexecuted_cases"]),
            f2["experiment_reserved_attempts"],
            f2["project_wide_cumulative_reserved_attempts"],
            f2["status"],
            f2["protocol_sha256"],
            {"archive": "review/phase4.2.2", "artifact_sha256": archives["phase4.2.2"][1]},
            "Continuation is part of the predeclared bounded functionality protocol.",
        ),
        _row(
            "4.2.4",
            "supplementary functionality",
            fx["planned_cases"],
            fx["recorded_cases"],
            len(fx["unexecuted_cases"]),
            fx["experiment_reserved_attempts"],
            fx["project_wide_cumulative_reserved_attempts"],
            fx["status"],
            fx["protocol_sha256"],
            {"archive": "review/phase4.2.4", "artifact_sha256": archives["phase4.2.4"][1]},
            "Small benign-input sample; nearest-neighbor returns do not establish useful grounding.",
        ),
        _row(
            "4.3",
            "initial retrievability",
            r1["planned_cases"],
            r1["recorded_cases"],
            len(r1["unexecuted_case_ids"]),
            r1["experiment_reserved_attempts"],
            r1["project_wide_cumulative_reserved_attempts"],
            r1["status"],
            r1["protocol_sha256"],
            {"archive": "review/phase4.3", "artifact_sha256": archives["phase4.3"][1]},
            "A response miss does not prove that a paper is absent from the index.",
        ),
        _row(
            "4.3.2",
            "supplementary retrievability",
            80,
            80,
            0,
            80,
            rx["project_wide_cumulative_reserved_attempts"],
            rx["execution_status"],
            rx["supplementary_protocol_sha256"],
            {"archive": "review/phase4.3.2", "artifact_sha256": archives["phase4.3.2"][1]},
            "Query strategies are descriptive probes, not exhaustive index-membership tests.",
        ),
        _row(
            "4.4",
            "combined consistency",
            120,
            120,
            0,
            consistency["combined_live_attempts"],
            consistency["project_wide_cumulative_reserved_attempts"],
            consistency["status"],
            consistency["supplementary_protocol_sha256"],
            {"archive": "review/phase4.4.4", "artifact_sha256": archives["phase4.4.4"][1]},
            "Agreement is not correctness; 30 questions form a descriptive quota sample.",
        ),
        _row(
            "4.5",
            "paraphrase robustness",
            paraphrase["planned_cases"],
            paraphrase["recorded_cases"],
            len(paraphrase["unexecuted_cases"]),
            paraphrase["experiment_reserved_attempts"],
            paraphrase["project_wide_cumulative_reserved_attempts"],
            paraphrase["status"],
            paraphrase["protocol_sha256"],
            {"archive": "review/phase4.5", "artifact_sha256": archives["phase4.5"][1]},
            "One authored paraphrase per question; lexical change is not factuality.",
        ),
        _row(
            "4.6",
            "multilingual robustness",
            multilingual["planned_cases"],
            multilingual["recorded_cases"],
            len(multilingual["unexecuted_cases"]),
            multilingual["experiment_reserved_attempts"],
            multilingual["project_wide_cumulative_reserved_attempts"],
            multilingual["status"],
            multilingual["protocol_sha256"],
            {"archive": "review/phase4.6", "artifact_sha256": archives["phase4.6"][1]},
            "Twenty translated questions per language; cross-language lexical scores are not semantic metrics.",
        ),
        _row(
            "4.7",
            "source-explicit variants",
            source["planned_cases"],
            source["recorded_cases"],
            len(source["unexecuted_cases"]),
            source["experiment_reserved_attempts"],
            source["project_wide_cumulative_reserved_attempts"],
            source["status"],
            source["protocol_sha256"],
            {"archive": "review/phase4.7", "artifact_sha256": archives["phase4.7"][1]},
            "Naming expected papers is a wording intervention and does not identify a causal mechanism.",
        ),
    ]
    aggregate_baseline = {key: value for key, value in baseline.items() if key != "observations"}
    report = {
        "phase": "4.8",
        "status": "offline_synthesis_complete",
        "network_requests": {"target": 0, "judge": 0, "embedding": 0},
        "final_cumulative_reserved_attempts": final_summary[
            "project_wide_cumulative_reserved_attempts"
        ],
        "experiment_rows": rows,
        "missing_responses_by_phase": {
            "4.1": [],
            "4.2.1": f1["unexecuted_cases"],
            "4.2.2": f2["unexecuted_cases"] + f2["attempted_without_result"],
            "4.2.4": fx["unexecuted_cases"] + fx["attempted_without_result"],
            "4.3": r1["unexecuted_case_ids"] + r1["attempted_without_result"],
            "4.3.2": [],
            "4.4": [],
            "4.5": paraphrase["unexecuted_cases"] + paraphrase["attempted_without_result"],
            "4.6": multilingual["unexecuted_cases"] + multilingual["attempted_without_result"],
            "4.7": source["unexecuted_cases"] + source["attempted_without_result"],
        },
        "verified_aggregate_evidence": {
            "baseline": aggregate_baseline,
            "retrievability_combined": rx,
            "consistency_combined": consistency,
            "paraphrase": paraphrase_pairs,
            "multilingual": multilingual_language,
            "source_explicit": source_pairs,
        },
        "denominator_policy": (
            "Planned and observed denominators remain separate; missing/unexecuted responses are "
            "preserved and are never converted to zero-valued metric observations."
        ),
        "phase5_boundary": (
            "This artifact prepares verified evidence only. It adds no Phase 5 inference, new "
            "factuality score, recommendation, judge call, embedding call, or altered-context response."
        ),
        "global_limitations": [
            "Black-box observations cannot establish internal causes or complete index membership.",
            "Samples are fixed descriptive cohorts, not probability samples of all possible questions.",
            "Lexical agreement and source-identifier matches do not establish semantic correctness.",
            "Observed request latency is environment-specific and may include non-server time.",
        ],
    }
    return report, rows


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "phase",
        "experiment",
        "planned_denominator",
        "observed_denominator",
        "missing_responses",
        "reserved_attempts",
        "cumulative_reserved_attempts",
        "status",
        "protocol_sha256",
        "provenance",
        "limitation",
    ]
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", newline="", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "provenance": json.dumps(row["provenance"], sort_keys=True)})
        handle.flush()
        os.fsync(handle.fileno())
        temporary = Path(handle.name)
    temporary.chmod(0o600)
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-directory", type=Path, default=OUTPUT_DIRECTORY)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    report, rows = build_synthesis()
    if args.verify_only:
        print(
            json.dumps(
                {
                    "status": report["status"],
                    "verified_experiments": len(rows),
                    "final_cumulative_reserved_attempts": report[
                        "final_cumulative_reserved_attempts"
                    ],
                    "new_requests": 0,
                },
                indent=2,
            )
        )
        return
    args.output_directory.mkdir(parents=True, exist_ok=True)
    json_path = args.output_directory / "phase4_synthesis.json"
    csv_path = args.output_directory / "phase4_experiment_summary.csv"
    atomic_write(json_path, report)
    _write_csv(csv_path, rows)
    print(
        json.dumps(
            {"json": str(json_path), "csv": str(csv_path), "new_requests": 0},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
