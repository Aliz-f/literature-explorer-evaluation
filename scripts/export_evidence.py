"""Export private, readable and reproducible evidence from immutable snapshots."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from dotenv import dotenv_values

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.evaluation_visualization import FIGURES, render_figures
from literature_eval.evidence_consolidation import PHASE4_PINS
from literature_eval.evidence_layout import (
    EXPERIMENT_PATHS,
    PROTOCOLS,
    RESULT_PATHS,
    SOURCES,
    experiment_files,
)
from literature_eval.historical_paths import ARCHIVE_NAMES, archive_path
from literature_eval.integrated_analysis import OUTPUT, build_analysis, serialized_outputs

ROOT = Path(__file__).resolve().parents[1]
SECRET_NAMES = ("RAG_BASE_URL", "RAG_API_KEY", "LEHMUS_BASE_URL", "LEHMUS_API_KEY")
PATTERNS = (
    rb"https?://[a-z0-9.-]+\.lambda-url\.[a-z0-9.-]+\.on\.aws",
    rb"https?://api\.lehmus-ai\.oulu\.fi",
    rb"cm_api_[A-Za-z0-9_-]{20,}",
    rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    rb"gh[pousr]_[A-Za-z0-9]{30,}",
    rb"github_pat_[A-Za-z0-9_]{30,}",
    rb"AKIA[A-Z0-9]{16}",
)
BODY_PATTERN = re.compile(rb'"body_base64"\s*:\s*"([A-Za-z0-9+/=]+)"')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def scan_bytes(data, secrets):
    """Report only a category, never a secret value or matching snippet."""
    if any(secret in data for secret in secrets):
        return "configured credential or endpoint"
    if any(re.search(pattern, data, re.IGNORECASE) for pattern in PATTERNS):
        return "credential-like pattern"
    for match in BODY_PATTERN.finditer(data):
        decoded = base64.b64decode(match.group(1), validate=True)
        if any(secret in decoded for secret in secrets):
            return "configured credential in encoded response"
        if any(re.search(pattern, decoded, re.IGNORECASE) for pattern in PATTERNS):
            return "credential-like pattern in encoded response"
    return None


def load_secrets(path, preview):
    if preview:
        return ()
    values = dotenv_values(path, interpolate=False) if path else os.environ
    if not all(values.get(name) for name in SECRET_NAMES):
        raise ValueError("Supply all four real endpoint/credential values in a local .env file")
    return tuple(str(values[name]).encode() for name in SECRET_NAMES)


def copy_file(source, destination):
    if not source.is_file() or any(path.is_symlink() for path in (source, *source.parents)):
        raise ValueError(f"Missing or unsafe source: {source.name}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def write_artifact(directory, name, artifact):
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name
    target.write_bytes(artifact.data)


def stage_files(source, stage):
    # Stage only from a clean committed source tree, never arbitrary local files.
    subprocess.run(["git", "diff", "--quiet", "HEAD", "--"], cwd=source, check=True)
    listing = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", "-z", "HEAD"], cwd=source
    )
    tracked = {Path(os.fsdecode(path)) for path in listing.split(b"\0") if path}
    for name in ("pyproject.toml", "uv.lock", ".python-version", ".env.example", ".gitattributes"):
        copy_file(source / name, stage / name)
    copy_file(source / "docs/guides/evidence-export.md", stage / "README.md")
    for folder, suffix in (("src", ".py"), ("schemas", ".json"), ("prompts", ".md")):
        for relative in sorted(tracked):
            if (
                relative.parts[0] == folder
                and relative.suffix == suffix
                and relative.name != "README.md"
            ):
                copy_file(source / relative, stage / relative)
    for relative in sorted(tracked):
        if relative.parent == Path("docs") and relative.suffix == ".json":
            if relative.name != "historical-provenance.json":
                copy_file(source / relative, stage / relative)
    for name in (
        "build_canonical_results.py",
        "verify_evidence.py",
        "recheck_answer_relevancy.py",
    ):
        copy_file(source / "scripts" / name, stage / "scripts" / name)

    freeze = json.loads((source / "docs/judge-results-freeze.json").read_bytes())
    snapshots = {Path(item["directory"]).name for item in freeze["snapshots"]}
    snapshots.update(f"phase{phase}" for phase in PHASE4_PINS)
    snapshots.update(("phase5.1", "phase5.2.4", "phase5.5.8"))
    verified = {}
    for name in sorted(snapshots):
        directory = archive_path(source / "review" / name)
        artifacts = verify_snapshot(directory)
        manifest = json.loads((directory / "manifest.json").read_bytes())
        parts = {p["file"] for entry in manifest["artifacts"] for p in entry["parts"]}
        if {path.name for path in directory.iterdir()} != parts | {"manifest.json"}:
            raise ValueError(f"Unexpected snapshot files: {name}")
        for filename in sorted(parts | {"manifest.json"}):
            copy_file(
                directory / filename, stage / "review" / ARCHIVE_NAMES.get(name, name) / filename
            )
        verified[name] = artifacts

    dataset = verified["phase1.8"]
    for name, artifact in dataset.items():
        friendly = {
            "final_evaluation_dataset.jsonl": "test_set.jsonl",
            "final_rag_requests.jsonl": "requests.jsonl",
        }.get(name, name)
        write_artifact(stage / "benchmark", friendly, artifact)
    for phase, prefix, _attempts in SOURCES:
        directory = stage / "experiments" / EXPERIMENT_PATHS[phase]
        directory.mkdir(parents=True, exist_ok=True)
        for name, data in experiment_files(phase, prefix, verified[f"phase{phase}"]).items():
            (directory / name).write_bytes(data)
    for filename, folder in PROTOCOLS.items():
        copy_file(source / "docs" / filename, stage / "experiments" / folder / "protocol.json")
    write_artifact(
        stage / "evaluation",
        "inputs.jsonl",
        verified["phase3.2"]["ragas_evaluation_inputs.jsonl"],
    )
    write_artifact(
        stage / "evaluation",
        "canonical_scores.jsonl",
        verified["phase5.1"]["canonical_scores.jsonl"],
    )
    for phase in ("phase5.1", "phase5.2.4", "phase5.5.8"):
        for name, artifact in verified[phase].items():
            write_artifact(stage / "results/evidence", RESULT_PATHS[name], artifact)
    return len(snapshots)


def stage_figures(source, stage):
    analysis = build_analysis(source)
    chart = serialized_outputs(analysis)["phase5_chart_data.json"]
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        manifest = render_figures(root, analysis[3], digest(chart))
        origin = root / OUTPUT / "figures"
        destination = stage / "figures"
        selected = [item for item in manifest["artifacts"] if Path(item["file"]).stem in FIGURES]
        if len(selected) != 2 * len(FIGURES):
            raise ValueError("Figure selection incomplete")
        for item in selected:
            copy_file(origin / item["file"], destination / item["file"])
        write_json(destination / "figure_manifest.json", {**manifest, "artifacts": selected})


def build(source, destination, secrets, preview):
    source = source.resolve()
    destination = destination.absolute()
    if destination.exists() or any(
        path.is_symlink() for path in (destination, *destination.parents)
    ):
        raise ValueError("Destination must be new and have no symlink ancestry")
    if destination == source or destination in source.parents:
        raise ValueError("Destination must not replace the source checkout")
    if source in destination.parents and destination.relative_to(source).parts[0] != "dist":
        raise ValueError("Inside the checkout, stage only under ignored dist/")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / "evidence"
        stage.mkdir(mode=0o700)
        count = stage_files(source, stage)
        stage_figures(source, stage)
        checked = 0
        for path in sorted(stage.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix not in {".pdf", ".png"}:
                failure = scan_bytes(path.read_bytes(), secrets)
                if failure:
                    raise ValueError(f"Audit blocked: {path.relative_to(stage)} ({failure})")
                checked += 1
        audit = {
            "status": "internal_preview" if preview else "configured_secret_scan_passed",
            "text_files_scanned": checked,
            "exact_configured_secret_scan": not preview,
            "encoded_raw_body_scan": True,
            "generated_figure_binaries": 2 * len(FIGURES),
            "retained_review_snapshots": count,
            "human_source_sharing_review": "pending",
            "visual_review": "not_performed",
            "note": "Pattern and exact-value scans are not proof of absence of all secrets.",
        }
        write_json(stage / "audit.json", audit)
        entries = []
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                data = path.read_bytes()
                entries.append(
                    {
                        "path": path.relative_to(stage).as_posix(),
                        "bytes": len(data),
                        "sha256": digest(data),
                    }
                )
        write_json(
            stage / "manifest.json",
            {"status": "private_evidence_export", "files": entries},
        )
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        for name in SECRET_NAMES:
            env.pop(name, None)
        subprocess.run(
            [sys.executable, str(stage / "scripts/verify_evidence.py")],
            cwd=stage,
            env=env,
            check=True,
        )
        stage.rename(destination)
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--secrets-file", type=Path)
    parser.add_argument("--internal-preview", action="store_true")
    args = parser.parse_args()
    if args.internal_preview and args.secrets_file:
        parser.error("Use a configured audit or internal preview, not both")
    secrets = load_secrets(args.secrets_file, args.internal_preview)
    report = build(ROOT, args.destination, secrets, args.internal_preview)
    print(json.dumps({**report, "new_requests": 0}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
