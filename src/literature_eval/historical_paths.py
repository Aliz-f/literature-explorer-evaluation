"""Resolve historical identifiers without modifying frozen evidence bytes."""

from __future__ import annotations

from pathlib import Path

ARCHIVE_NAMES = {
    "phase0.1": "pre-analysis-audit",
    "phase1.7": "benchmark-validation",
    "phase1.8": "frozen-benchmark",
    "phase2.2": "baseline-collection-intermediate",
    "phase2.3": "baseline-responses",
    "phase3.2": "ragas-inputs",
    "phase3.4": "primary-judge-pilot",
    "phase3.4.1.1": "primary-judge-calibration",
    "phase3.4.4": "primary-judge-pilot-refined",
    "phase3.5": "primary-judge-initial",
    "phase3.5.1": "primary-judge-approved",
    "phase3.6": "secondary-judge-initial",
    "phase3.6.1": "dual-judge-approved",
    "phase3.7": "judge-analysis-initial",
    "phase3.7.3.0": "relevancy-sensitivity-initial",
    "phase3.7.3.1": "relevancy-sensitivity-corrected",
    "phase3.7.3.2": "judge-analysis-revised",
    "phase3.7.3.3": "secondary-judge-calibration",
    "phase3.7.3.4": "judge-analysis-final",
    "phase4.1": "baseline-system-analysis",
    "phase4.2.1": "functionality-initial",
    "phase4.2.2": "functionality-continuation",
    "phase4.2.4": "functionality-expanded",
    "phase4.3": "retrievability-filename-title",
    "phase4.3.2": "retrievability-metadata-topic",
    "phase4.4.1": "repeatability-initial",
    "phase4.4.2": "repeatability-corrected",
    "phase4.4.4": "repeatability-expanded",
    "phase4.5": "paraphrase-robustness",
    "phase4.6": "multilingual-robustness",
    "phase4.7": "source-explicit-robustness",
    "phase4.8": "system-synthesis",
    "phase4.8.1": "supplementary-system-synthesis",
    "phase5.1": "consolidated-evidence",
    "phase5.2.4": "metric-statistics",
    "phase5.5.8": "integrated-analysis",
}

LEGACY_NAMES = {name: legacy for legacy, name in ARCHIVE_NAMES.items()}


def archive_identity(name: str) -> str:
    """Return the original immutable identifier used in serialized provenance."""
    return LEGACY_NAMES.get(name, name)


def archive_path(path: Path) -> Path:
    """Translate a historical archive directory into its descriptive physical name.

    The legacy form remains readable in isolated historical fixtures and older exports.
    Never follow symlinks or silently prefer one of two competing directories.
    """
    name = ARCHIVE_NAMES.get(path.name)
    if name is None:
        return path
    replacement = path.with_name(name)
    if path.exists() or path.is_symlink():
        if replacement.exists() or replacement.is_symlink():
            raise ValueError(f"Ambiguous archive layout: {path.name}")
        return path
    return replacement


def archive_manifest(path: Path) -> Path:
    return archive_path(path) / "manifest.json"


APPROVAL_FILENAMES = {
    "4.6": "multilingual-archive-approval.json",
    "4.7": "source-explicit-archive-approval.json",
    "4.8": "system-synthesis-archive-approval.json",
    "4.8.1": "supplementary-system-synthesis-archive-approval.json",
}


def approval_filename(identity: str) -> str:
    return APPROVAL_FILENAMES[identity]
