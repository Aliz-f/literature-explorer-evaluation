# LiteratureExplorer Evaluation

A reproducible, black-box evaluation of LiteratureExplorer, a scientific-paper RAG system, for the AI Engineering course (IC00BD87-3002), University of Oulu.

## Objective

Assess retrieval quality, generated answers, and observable API behaviour, then provide evidence-based recommendations about readiness for a user interface. The system uses Titan Text Embeddings v2 for retrieval and Amazon Nova Lite v1:0 for generation. Evaluation will use Ragas and separate Lehmus AI judge models.

## Status

Phase 1.1 document inventory tooling is implemented. No test questions have been generated, and no endpoint or judge requests have been made. There are no experimental results yet.

## Evaluation roadmap

| Phase | Deliverable | Status |
| --- | --- | --- |
| 1. Create a test dataset | Source-traceable questions and reference answers | Phase 1.1 only |
| 2. Send questions to the RAG system | Cached raw responses and request metadata | Not started |
| 3. Evaluate the outputs using Ragas | Per-question metric scores and judge validation | Not started |
| 4. Test the overall system | Black-box test results | Not started |
| 5. Analyze the results | Statistics, failure analysis and recommendations | Not started |
| 6. Write a report | Report and reproducible submission | Not started |

See [evaluation plan](docs/evaluation-plan.md) for the proposed scope and [assignment constraints](docs/assignment-constraints.md) for the operating rules.

## Local setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first. The project targets Python 3.11 (managed by uv through `.python-version`).

From the repository root:

```bash
uv python install 3.11
uv sync
cp .env.example .env
```

On Windows PowerShell, use `Copy-Item .env.example .env` instead of `cp`.

Fill in `.env` locally from the private assignment instructions. Never commit credentials or either API base URL. Access to Lehmus AI requires the University of Oulu network or VPN.

Dependencies and Ruff configuration are declared in `pyproject.toml`. The first successful `uv sync` generates `uv.lock`; commit it for reproducible installations. The initial evaluation dependency set is provisional until API compatibility is verified.

```bash
uv lock
git add uv.lock
git commit -m "Lock Python dependencies"
uv sync --locked
```

Manage dependencies using `uv add PACKAGE`, `uv add --dev PACKAGE`, and `uv remove PACKAGE`. Use `uv run` instead of manually activating a virtual environment.

## Development checks

Run the offline tests, linter and formatter from the repository root:

```bash
uv run python -m unittest discover -s tests -v
uv run ruff check .
uv run ruff format --check .
```

To apply automatic fixes and formatting:

```bash
uv run ruff check --fix .
uv run ruff format .
```

## Phase 1.1: document inventory

Place the extracted source documents under `data/source_papers/`. The supplied original catalog is
`data/private/AI Engineering Literature.xlsx`: it contains one worksheet, a title row, the columns
`Num`, `Title`, `URL`, and `Category`, and 182 populated catalog entries. These private inputs are
ignored by Git.

Create the inventory from the repository root:

```bash
uv run python -m literature_eval.document_inventory
```

The default command recursively reads `data/source_papers/` and writes these unreviewed, ignored
artifacts:

- `data/private/document_inventory.jsonl`: one deterministic JSON record per file, including its
  relative path, size, SHA-256 hash, readability, errors, duplicate relationship, and PDF page and
  metadata fields.
- `data/private/document_inventory_summary.json`: collection counts, bytes, formats, PDF
  readability and pages, exact duplicates, missing PDF metadata, and discovery errors.

Paths and processing settings are configurable. Output paths should remain outside the source tree:

```bash
uv run python -m literature_eval.document_inventory \
  --source-dir data/source_papers \
  --inventory-output data/private/document_inventory.jsonl \
  --summary-output data/private/document_inventory_summary.json \
  --progress-every 10
```

The command resolves output and atomic temporary paths before document discovery. It rejects paths
inside the source tree (including paths reached through symbolic links), identical inventory and
summary destinations, and any collision between requested and temporary outputs.

Run `uv run python -m literature_eval.document_inventory --help` for all options. Hashing is
streamed in 1 MiB chunks by default; files are processed individually and in sorted relative-path
order. A PDF is readable when PyMuPDF can open it without a password and load every page. The
missing-metadata count includes PDFs lacking either an embedded title or author value. Duplicate
file counts exclude the first (canonical) path in each exact SHA-256 group.

Ruff is installed in the development dependency group. The configuration loader reads process environment variables; a future entry point will load `.env` using python-dotenv. No live evaluation command exists yet.

## Layout

```text
.
├── .env.example           # Blank configuration template
├── .gitignore             # Private data, credentials and generated caches
├── .python-version       # Python 3.11
├── pyproject.toml        # Dependencies, packaging and Ruff configuration
├── uv.lock               # Generated by the first successful uv sync
├── README.md
├── docs/                  # Scope and evaluation plan
├── data/                  # Future verified test set
├── src/literature_eval/   # Evaluation package
├── tests/                 # Offline tests
├── results/               # Future shareable raw responses and scores
└── report/                # Future report
```

## Safety and reproducibility

- Use only the two authorized routes; never stress test or access internals.
- Limit endpoint concurrency to two and keep the total request count below approximately 1,000, including retries and development.
- Cache endpoint and judge responses. Explicit consistency-test repetitions must bypass prior trial cache entries.
- Keep original private data and any unredacted response metadata outside tracked files. Before submission, audit shareable raw responses for secrets and document any necessary redactions.
- Report only measured results, distinguish observations from possible causes, and record versions, test-set provenance and run settings.

## Submission

The final deliverables will be the report, executable evaluation code with instructions, complete test set and raw responses. The assignment permits a ZIP or public GitHub repository. The repository should remain private until its contents are reviewed for publication; the original course materials and credentials must not be published.
