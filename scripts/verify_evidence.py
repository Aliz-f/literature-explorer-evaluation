"""Verify the readable evidence export and reproduce frozen analysis offline."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def jsonl(data):
    return [json.loads(line) for line in data.decode("utf-8").split("\n") if line.strip()]


def files(root):
    result = set()
    for directory, dirs, names in os.walk(root):
        dirs[:] = [name for name in dirs if name not in {".venv", "__pycache__", ".ruff_cache"}]
        for name in dirs + names:
            require(not (Path(directory) / name).is_symlink(), "Unsafe package symlink")
        for name in names:
            relative = (Path(directory) / name).relative_to(root).as_posix()
            if relative != "manifest.json":
                result.add(relative)
    return result


def verify_manifest(root):
    manifest = json.loads((root / "manifest.json").read_bytes())
    entries = manifest["files"]
    paths = {item["path"] for item in entries}
    require(len(paths) == len(entries), "Duplicate manifest entry")
    require(paths == files(root), "Package file inventory differs from manifest")
    for item in entries:
        data = (root / item["path"]).read_bytes()
        require(
            len(data) == item["bytes"] and digest(data) == item["sha256"],
            f"Package hash mismatch: {item['path']}",
        )
    return len(entries)


class OfflineSocket(socket.socket):
    def connect(self, address):
        if self.family in {socket.AF_INET, socket.AF_INET6}:
            raise RuntimeError("Evidence reproduction forbids outbound connections")
        return super().connect(address)

    def connect_ex(self, address):
        if self.family in {socket.AF_INET, socket.AF_INET6}:
            raise RuntimeError("Evidence reproduction forbids outbound connections")
        return super().connect_ex(address)


def blocked_connection(*args, **kwargs):
    raise RuntimeError("Evidence reproduction forbids outbound connections")


def verify(root):
    count = verify_manifest(root)
    sys.path.insert(0, str(root / "src"))
    socket.socket = OfflineSocket
    socket.create_connection = blocked_connection
    # Import from the extracted source tree, not the original checkout.
    from literature_eval import evidence_consolidation, integrated_analysis, metric_statistics
    from literature_eval.artifact_integrity import verify_snapshot
    from literature_eval.evidence_layout import (
        EXPERIMENT_PATHS,
        PROTOCOLS,
        RESULT_PATHS,
        SOURCES,
        experiment_files,
    )
    from literature_eval.evaluation_visualization import verify_figures

    dataset = verify_snapshot(root / "review/phase1.8")
    direct = (root / "benchmark/test_set.jsonl").read_bytes()
    require(direct == dataset["final_evaluation_dataset.jsonl"].data, "Dataset export mismatch")
    questions = jsonl(direct)
    require(
        len(questions) == 100
        and len({row["question_id"] for row in questions}) == 100
        and sum(row["question_type"] == "unanswerable" for row in questions) == 10,
        "Dataset scope mismatch",
    )
    require(
        (root / "benchmark/requests.jsonl").read_bytes()
        == dataset["final_rag_requests.jsonl"].data,
        "Benchmark request export mismatch",
    )
    ids = set()
    for phase, prefix, attempts in SOURCES:
        directory = root / "experiments" / EXPERIMENT_PATHS[phase]
        artifacts = verify_snapshot(root / f"review/phase{phase}")
        views = experiment_files(phase, prefix, artifacts)
        for name, data in views.items():
            require(
                (directory / name).read_bytes() == data,
                f"Experiment view mismatch: {phase}/{name}",
            )
        records = jsonl(views["raw_responses.jsonl"])
        require(len(records) == attempts, f"Raw attempt count mismatch: {phase}")
        for row in records:
            identity = row["record_id"]
            require(identity not in ids, "Duplicate raw record ID")
            ids.add(identity)
    for filename, folder in PROTOCOLS.items():
        require(
            (root / "experiments" / folder / "protocol.json").read_bytes()
            == (root / "docs" / filename).read_bytes(),
            f"Protocol export mismatch: {folder}",
        )
    require(
        (root / "evaluation/inputs.jsonl").read_bytes()
        == verify_snapshot(root / "review/phase3.2")["ragas_evaluation_inputs.jsonl"].data,
        "Ragas input export mismatch",
    )
    require(
        (root / "evaluation/canonical_scores.jsonl").read_bytes()
        == verify_snapshot(root / "review/phase5.1")["canonical_scores.jsonl"].data,
        "Canonical score export mismatch",
    )
    require(len(ids) == 645, "Historical raw attempt total differs")
    for phase in ("phase5.1", "phase5.2.4", "phase5.5.8"):
        for name, artifact in verify_snapshot(root / "review" / phase).items():
            require(
                (root / "results/evidence" / RESULT_PATHS[name]).read_bytes() == artifact.data,
                f"Evidence export mismatch: {name}",
            )
    tables, summary = evidence_consolidation.build_evidence(root)
    evidence = evidence_consolidation.verify_export(root, tables, summary)
    statistics, summary = metric_statistics.build_statistics(root)
    metrics = metric_statistics.verify_export(root, statistics, summary)
    analysis = integrated_analysis.build_analysis(root)
    final = integrated_analysis.verify_export(root, analysis)
    require((evidence, metrics, final) == (7, 5, 5), "Unexpected analysis export counts")
    chart = (root / "results/evidence/chart-data.json").read_bytes()
    manifest = verify_figures(root / "figures", digest(chart))
    return {
        "status": "evidence_reproduction_passed",
        "manifest_files": count,
        "questions": len(questions),
        "raw_attempts": len(ids),
        "verified_analysis_artifacts": evidence + metrics + final,
        "figure_files": len(manifest["artifacts"]),
        "experiment_groups": len(SOURCES),
        "new_requests": 0,
    }


if __name__ == "__main__":
    print(json.dumps(verify(ROOT), indent=2, sort_keys=True))
