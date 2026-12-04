# Benchmark and source data

The complete frozen 100-question dataset, reference answers, source provenance and question-only
requests are stored in the [benchmark archive](../review/frozen-benchmark/manifest.json).

For readable, reconstructed files:

```bash
uv run --locked python scripts/export_evidence.py --destination dist/evaluation-evidence --internal-preview
```

Open `dist/evaluation-evidence/benchmark/test_set.jsonl` for the full dataset and
`benchmark/requests.jsonl` for the original question-only inputs. Other experiment inputs and
exact historical requests are organized under `experiments/` in that export.

See the [corpus methodology](../docs/methodology/corpus-preparation.md),
[benchmark validation](../docs/methodology/benchmark-validation.md) and
[experiment catalog](../docs/experiments/README.md).
Original papers, catalog workbook and local extracted text must remain in ignored
`data/source_papers/` or `data/private/`. They are not required for offline reproduction.
