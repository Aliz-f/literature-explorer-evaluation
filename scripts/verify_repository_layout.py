"""Check descriptive archive layout, current filenames and relative documentation links."""

from __future__ import annotations

import re
from pathlib import Path

from literature_eval.historical_paths import ARCHIVE_NAMES, archive_identity, archive_path

ROOT = Path(__file__).resolve().parents[1]


def verify(root: Path) -> None:
    archives = root / "review"
    names = {path.name for path in archives.iterdir() if path.is_dir()}
    if names != set(ARCHIVE_NAMES.values()):
        raise ValueError("Missing or unexpected descriptive archive directories")
    expected_entries = set(ARCHIVE_NAMES.values()) | {"README.md"}
    if {path.name for path in archives.iterdir()} != expected_entries:
        raise ValueError("Unexpected review root entry")
    required_readmes = (
        "data",
        "docs",
        "prompts",
        "results",
        "review",
        "schemas",
        "scripts",
        "src",
        "src/literature_eval",
        "tests",
    )
    for folder in required_readmes:
        readme = root / folder / "README.md"
        if not readme.is_file() or readme.is_symlink():
            raise ValueError(f"Missing or unsafe directory README: {folder}")
    for old, new in ARCHIVE_NAMES.items():
        if archive_path(archives / old) != archives / new or archive_identity(new) != old:
            raise ValueError(f"Incorrect archive mapping: {new}")
    legacy = [
        path.relative_to(root).as_posix()
        for folder in ("docs", "src", "scripts", "tests")
        for path in (root / folder).rglob("*")
        if path.is_file()
        and re.search(r"phase\d", path.name)
        and path.suffix in {".py", ".md", ".json"}
    ]
    if legacy:
        raise ValueError(f"Legacy active filenames: {legacy}")
    documents = [root / "README.md"]
    for folder in ("docs", "data", "results", "src", "scripts", "prompts", "schemas", "tests"):
        documents.extend((root / folder).rglob("*.md"))
    documents.append(archives / "README.md")
    missing = []
    count = 0
    for document in documents:
        for target in re.findall(
            r"\[[^\]\n]*\]\(([^)\s]+)\)", document.read_text(encoding="utf-8")
        ):
            path = target.split("#", 1)[0]
            if not path or re.match(r"^[a-zA-Z]+:|^//", path):
                continue
            count += 1
            if not (document.parent / path).exists():
                missing.append(f"{document.relative_to(root)}: {target}")
    if missing:
        raise ValueError("Broken documentation links:\n" + "\n".join(missing))
    print(f"Verified {len(ARCHIVE_NAMES)} descriptive archives and {count} relative links")


if __name__ == "__main__":
    verify(ROOT)
