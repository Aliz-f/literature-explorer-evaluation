# Phase 6.6 — Private submission staging and reproducibility

The package builder selects the 16 Phase 3 freeze snapshots, 14 Phase 4 pinned snapshots and
three Phase 5 archives (33 total), plus code, protocol inputs, methodology and selected figures.
The three historical snapshots outside that dependency closure are omitted. Retaining full
required snapshot groups preserves original hashes and allows the existing Phase 5 analysis
to run on a clean package, rather than modifying archived records. Direct reconstructed files
make assessment easier; they are redundant with the pinned parts, not new experiments.

Run locally after fetching phase6 from a clean committed checkout (untracked files are not included):

```bash
uv sync --locked --python 3.11
UV_OFFLINE=1 uv run --locked python scripts/build_submission.py --destination dist/literature-explorer-submission --secrets-file .env
```

Provide the actual endpoint/key values in the local .env; never upload or print that file.
The output path must not exist. To make a private CI-style preview without credential values:

```bash
UV_OFFLINE=1 uv run --locked python scripts/build_submission.py --destination dist/submission-preview --internal-preview
```

The preview is not a completed credential audit. Both modes scan staged text and encoded raw
response bodies for credential-like patterns; configured mode additionally scans for all four
actual secret values. Detection fails closed with the relative file path, not matched secret
text. No silent redaction or mutation of approved evidence. A blocked artifact must be reviewed
and an explicitly documented shareable copy created in a later revision, preserving the original.
The generated charts are checked against the pinned chart hash and figure bytes; PDFs/PNGs are
not treated as arbitrary UTF-8 text. Automated scanning is not a guarantee of no confidential
information. The student must review source excerpts, response payloads and publication rights
before submission. Keep all staging private; do not publish Git history or upload preview artifacts.

The builder stages in a temporary directory, verifies the package with its own code and data,
then moves the successful directory into place. The independent verifier checks the full file
manifest, exact frozen test set, all 645 raw records, all 17 recomputed analysis artifacts and
12 selected figure binaries, with a network guard. It reuses cached judge outcomes, not fresh
judge calls. The final PDF/DOCX, visual inspection, actual configured audit and final ZIP
extraction check remain Phase 6.7; do not submit the draft package. No final ZIP is created yet.

See [submission README](submission-readme.md), [appendix](../report/appendix-draft.md),
and [figure selection](phase6-appendix.md).

## First successful automated verification

At `da50631`, [run 47305395740](https://github.com/Aliz-f/literature-explorer-evaluation/actions/runs/47305395740) passed Ruff, 304 tests, all 36 historical snapshots and all 17 Phase 5 exports. The internal staging preview reproduced 100 questions, 645 raw attempts and 17 analysis artifacts, verified 12 selected figure binaries and 533 manifest-listed files, and scanned 520 text files. No credentials were supplied to CI. The subsequent hardening restricts source selection to committed files and omits the redundant integrated review document; its run must be checked separately. Neither run constitutes a configured local credential audit or human source-sharing/visual review.
