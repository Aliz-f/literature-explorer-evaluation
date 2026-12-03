"""Offline, redacted credential inspection of tracked files and Git history."""

from __future__ import annotations

import argparse
import base64
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
SECRET_NAMES = ("RAG_BASE_URL", "RAG_API_KEY", "LEHMUS_BASE_URL", "LEHMUS_API_KEY")


def _tracked(root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=root,
        check=True,
        capture_output=True,
    )
    return [root / item.decode() for item in result.stdout.split(b"\0") if item]


def _structured_encoded_bodies(value: Any) -> list[bytes]:
    output = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key.casefold() == "body_base64" and isinstance(child, str):
                try:
                    output.append(base64.b64decode(child, validate=True))
                except ValueError:
                    output.append(b"<malformed-base64>")
            output.extend(_structured_encoded_bodies(child))
    elif isinstance(value, list):
        for child in value:
            output.extend(_structured_encoded_bodies(child))
    return output


def inspect(root: Path = ROOT) -> dict[str, Any]:
    env = dotenv_values(root / ".env") if (root / ".env").is_file() else {}
    secrets = {
        name: str(env[name]).encode()
        for name in SECRET_NAMES
        if env.get(name) and str(env[name]).strip()
    }
    findings = []
    scanned = 0
    decoded_bodies = 0
    for path in _tracked(root):
        if not path.is_file() or path.is_symlink():
            continue
        data = path.read_bytes()
        scanned += 1
        for name, secret in secrets.items():
            if secret in data:
                findings.append({"location": str(path.relative_to(root)), "type": name})
        if path.suffix in {".json", ".jsonl"}:
            try:
                values = (
                    [json.loads(data)]
                    if path.suffix == ".json"
                    else [json.loads(line) for line in data.splitlines() if line.strip()]
                )
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            for value in values:
                for decoded in _structured_encoded_bodies(value):
                    decoded_bodies += 1
                    for name, secret in secrets.items():
                        if secret in decoded:
                            findings.append(
                                {
                                    "location": str(path.relative_to(root)),
                                    "type": f"{name}_in_decoded_response_body",
                                }
                            )
                    if re.search(rb"(?i)authorization\s*[:=]\s*bearer\s+\S+", decoded):
                        findings.append(
                            {
                                "location": str(path.relative_to(root)),
                                "type": "authorization_in_decoded_response_body",
                            }
                        )
    history_findings = []
    for name, secret in secrets.items():
        result = subprocess.run(
            ["git", "log", "--all", "-p", "--no-ext-diff", "--text"],
            cwd=root,
            check=True,
            capture_output=True,
        )
        if secret in result.stdout:
            history_findings.append({"scope": "all_commits", "type": name})
    unique = sorted({(row["location"], row["type"]) for row in findings})
    return {
        "status": "clear" if not unique and not history_findings else "findings",
        "configured_secret_values_loaded": len(secrets),
        "tracked_worktree_files_scanned": scanned,
        "decoded_response_bodies_scanned": decoded_bodies,
        "worktree_findings": [
            {"location": location, "type": finding_type} for location, finding_type in unique
        ],
        "git_history_findings": history_findings,
        "values_redacted": True,
        "scope_limitations": [
            "Pattern inspection is limited to configured secret values and decoded body authorization markers.",
            "Ignored private files other than .env are not scanned by this tracked-file audit.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = inspect(args.root)
    encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")
    if report["status"] != "clear":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
