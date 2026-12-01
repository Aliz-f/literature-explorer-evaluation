# LiteratureExplorer Evaluation

A reproducible, black-box evaluation of LiteratureExplorer, a scientific-paper RAG system, for the AI Engineering course (IC00BD87-3002), University of Oulu.

## Objective

Assess retrieval quality, generated answers, and observable API behaviour, then provide evidence-based recommendations about readiness for a user interface. The system uses Titan Text Embeddings v2 for retrieval and Amazon Nova Lite v1:0 for generation. Evaluation will use Ragas and separate Lehmus AI judge models.

## Status

Repository foundation only. No test questions have been generated, no source documents have been collected, and no endpoint or judge requests have been made. There are no experimental results yet.

## Evaluation roadmap

| Phase | Deliverable | Status |
| --- | --- | --- |
| 1. Create a test dataset | Source-traceable questions and reference answers | Not started |
| 2. Send questions to the RAG system | Cached raw responses and request metadata | Not started |
| 3. Evaluate the outputs using Ragas | Per-question metric scores and judge validation | Not started |
| 4. Test the overall system | Black-box test results | Not started |
| 5. Analyze the results | Statistics, failure analysis and recommendations | Not started |
| 6. Write a report | Report and reproducible submission | Not started |

See [evaluation plan](docs/evaluation-plan.md) for the proposed scope and [assignment constraints](docs/assignment-constraints.md) for the operating rules.

## Local setup

Python 3.11 is the initial development target. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
cp .env.example .env
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1` and copy using `Copy-Item .env.example .env`.

Fill in `.env` locally from the private assignment instructions. Never commit credentials or either API base URL. Access to Lehmus AI requires the University of Oulu network or VPN.

The starter package uses only the Python standard library. The dependency list in `requirements.in` is provisional; exact versions will be selected and locked after a small compatibility check in the relevant implementation phase. To install the candidate evaluation dependencies when needed:

```bash
python -m pip install -r requirements.in
```

Run the current offline setup tests (no API calls):

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

The configuration loader reads process environment variables; a future entry point will load `.env` using python-dotenv. No live evaluation command exists yet.

## Layout

```text
.
├── .env.example           # Blank configuration template
├── .gitignore             # Private data, credentials and generated caches
├── requirements.in       # Candidate dependencies (not yet locked)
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
