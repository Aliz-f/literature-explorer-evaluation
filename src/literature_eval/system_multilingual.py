"""Phase 4.6: Finnish and Persian robustness on 20 frozen questions."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from literature_eval.artifact_integrity import verify_snapshot
from literature_eval.config import RAGSettings
from literature_eval.archive_approval import verify_trial_archive
from literature_eval.rag_client import DEFAULT_ATTEMPT_LEDGER, PersistentRequestBudget
from literature_eval.rag_collection import atomic_write
from literature_eval.system_analysis import (
    ROOT,
    ROUTES,
    distribution,
    ratio,
    read_pinned,
    require,
    rows,
)
from literature_eval.system_consistency import _run_trials, check_start, load_selected_baseline
from literature_eval.system_consistency_expansion import build_expansion
from literature_eval.system_functionality import fingerprint, verify_inputs
from literature_eval.system_paraphrase import (
    EXPERIMENT as PARAPHRASE_EXPERIMENT,
)
from literature_eval.system_paraphrase import (
    load_design as load_paraphrase_design,
)
from literature_eval.system_paraphrase import (
    plan as paraphrase_plan,
)
from literature_eval.system_paraphrase import (
    verify_previous as verify_pre_paraphrase,
)

START = 525
STOP = 625
EXPERIMENT = "phase4.6-multilingual-v1"
TRIALS = ("finnish-01", "persian-01")
QUERY_FIELDS = {"finnish-01": "finnish", "persian-01": "persian"}
DIRECTORY = ROOT / "data/private/experiments/phase4.6/multilingual-v1"
CASE_FILE = "docs/phase4-multilingual-cases.json"
CASE_SHA256 = "f66c1f6e00036da240611f576676e0b6d747f25e2648358db480ab2512ca86c3"
PARAPHRASE_PINS = {
    "paraphrase_comparisons.json": "5fa0a83fbf429203bc2a31f4066579e84b4b77eb79df19ffb9800e525aebf556",
    "paraphrase_config.json": "d132e5f3d54cff6d1990bf15ae99b74c1b6fe58584478a970a4a729ecfa2aff0",
    "paraphrase_http_events.jsonl": "dc5a45b7965c7b40666ccbb6258fc955286ee44e8eee508a4aba23349fc2c7dd",
    "paraphrase_paired_summary.json": "3dd90332ba5ca96ad19e7ed1f98d3c5da4c2e14ebb5c70012e69ff55d2a59134",
    "paraphrase_raw_responses.jsonl": "2abb188f2d2242106cc8dea648e7c5217d2458f67dfe08ec5df1e28b694c4a40",
    "paraphrase_results.jsonl": "67f9280c243ca0ccb44bffa10ee8110d6c4fe687c26d3ae04df81a20ac6d8a3e",
    "paraphrase_summary.json": "fbeb7cd74b4148357e5d3074d16104a3f0fdf5f6f9b776a9dbe49e8e999785ca",
}
FINNISH_MARKERS = {
    "ja",
    "on",
    "ovat",
    "miten",
    "mikä",
    "mitkä",
    "miksi",
    "sekä",
    "että",
    "kun",
    "mukaan",
    "välillä",
    "tutkimuksessa",
    "järjestelmä",
    "käyttää",
    "vaikutus",
    "kuinka",
    "verrattuna",
    "tulokset",
    "tutkimuksen",
    "kaksi",
    "mitä",
    "niiden",
    "tässä",
}


def _ascii_digits(text: str) -> list[str]:
    table = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return re.findall(r"\d+(?:\.\d+)?", text.translate(table))


def load_design(root: Path = ROOT):
    artifacts = read_pinned(root)
    dataset = rows(artifacts["final_evaluation_dataset.jsonl"])
    selected = build_expansion(dataset)
    data = (root / CASE_FILE).read_bytes()
    require(hashlib.sha256(data).hexdigest() == CASE_SHA256, "Multilingual case file changed")
    cases = json.loads(data)
    require(len(cases) == len(selected) == 20, "Multilingual coverage mismatch")
    for case, original in zip(cases, selected, strict=True):
        require(
            set(case) == set(original) | {"finnish", "persian"}
            and all(case[key] == value for key, value in original.items())
            and all(
                isinstance(case[key], str) and case[key].strip() for key in ("finnish", "persian")
            )
            and case["finnish"] != case["question"] != case["persian"]
            and _ascii_digits(case["finnish"]) == _ascii_digits(case["question"])
            and _ascii_digits(case["persian"]) == _ascii_digits(case["question"])
            and re.search(r"[\u0600-\u06ff]", case["persian"]),
            f"Invalid multilingual case: {case.get('question_id')}",
        )
    require(
        len({case["finnish"] for case in cases}) == len({case["persian"] for case in cases}) == 20,
        "Duplicate translation",
    )
    return load_selected_baseline(artifacts, dataset, cases)


def plan(cases):
    return {
        "phase": "4.6",
        "experiment_id": EXPERIMENT,
        "trials": list(TRIALS),
        "languages": {"finnish-01": "fi", "persian-01": "fa"},
        "endpoints": list(ROUTES),
        "cases": cases,
        "case_file_sha256": CASE_SHA256,
        "dispatch_order": "language, ascending question ID, generation then retrieval",
        "query_field_by_trial": QUERY_FIELDS,
        "selection_rule": (
            "reuse the deterministic 20-question Phase 4.4 supplementary cohort, selected by "
            "fixed combined type/difficulty quotas and evenly spaced IDs without outcome data"
        ),
        "required_ledger_at_start": START,
        "cumulative_attempt_stop": STOP,
        "planned_requests": 80,
        "maximum_concurrent_requests": 1,
        "maximum_retries": 1,
        "timeout_seconds": 60,
        "use_cache": False,
        "resume": False,
        "metrics": (
            "paired context/source hits and ranks, observed latency, descriptive lexical answer "
            "comparison, and separate conservative response-language diagnostics; no judges"
        ),
        "cross_language_lexical_limitation": (
            "answer exact match and token Jaccard across languages are not semantic-equivalence metrics"
        ),
        "prior_archive_sha256": PARAPHRASE_PINS,
    }


def verify_previous(root: Path = ROOT):
    prior = verify_pre_paraphrase(root)
    design = load_paraphrase_design(root)
    spec = paraphrase_plan(design[0])
    require(spec["experiment_id"] == PARAPHRASE_EXPERIMENT, "Paraphrase identity changed")
    artifacts = verify_snapshot(root / "review/phase4.5")
    require(
        set(artifacts) == set(PARAPHRASE_PINS)
        and all(artifacts[name].sha256 == digest for name, digest in PARAPHRASE_PINS.items()),
        "Phase 4.5 archive pins changed",
    )
    reservations, summary, _ = verify_trial_archive(
        artifacts,
        prior,
        spec,
        design[0],
        prefix="paraphrase",
        query_fields={"paraphrase-01": "paraphrase"},
        expected_start=465,
    )
    require(
        summary["project_wide_cumulative_reserved_attempts"] == START
        and summary["experiment_reserved_attempts"] == 60
        and summary["http_status_counts"] == {"200": 60},
        "Verified Phase 4.5 results or accounting changed",
    )
    return reservations


def response_language(answer: str | None, expected: str) -> dict:
    if not answer:
        return {"classification": "missing", "matches_expected": None, "signals": {}}
    letters = [char for char in answer if char.isalpha()]
    persian = sum("\u0600" <= char <= "\u06ff" for char in letters)
    if expected == "fa":
        share = ratio(persian, len(letters))
        return {
            "classification": "persian_script" if share is not None and share >= 0.5 else "other",
            "matches_expected": share is not None and share >= 0.5,
            "signals": {"persian_script_letter_share": share},
        }
    words = re.findall(r"[^\W\d_]+", answer.casefold(), flags=re.UNICODE)
    markers = sorted(set(words) & FINNISH_MARKERS)
    special = sum(char in "äö" for char in answer.casefold())
    matched = len(markers) >= 2 or (len(markers) >= 1 and special >= 2)
    classification = "likely_finnish" if matched else "other_or_undetermined"
    return {
        "classification": classification,
        "matches_expected": True if matched else None,
        "signals": {"marker_words": markers, "finnish_special_character_count": special},
    }


def multilingual_report(comparisons, summary):
    by_language = {}
    for trial, language in (("finnish-01", "fi"), ("persian-01", "fa")):
        generation = [row for row in comparisons if row["endpoint"] == "generation"]
        diagnostics = [
            response_language(row["versions"][trial]["answer"], language) for row in generation
        ]
        latency = [
            row["versions"][trial]["latency_seconds"]
            - row["versions"]["baseline"]["latency_seconds"]
            for row in comparisons
            if row["versions"][trial]["application_success"] is True
            and row["versions"]["baseline"]["application_success"] is True
            and row["versions"][trial]["latency_seconds"] is not None
            and row["versions"]["baseline"]["latency_seconds"] is not None
        ]
        source_pairs = []
        for row in comparisons:
            left = row["versions"]["baseline"]["source_diagnostic"]
            right = row["versions"][trial]["source_diagnostic"]
            if left is not None and right is not None and left["expected_document_count"] > 0:
                source_pairs.append((left, right))
        by_language[language] = {
            "question_count": 20,
            "generation_response_language": {
                "observed": len(diagnostics),
                "expected_language_matches": sum(
                    item["matches_expected"] is True for item in diagnostics
                ),
                "not_established": sum(item["matches_expected"] is None for item in diagnostics),
                "explicit_mismatches": sum(
                    item["matches_expected"] is False for item in diagnostics
                ),
                "classifications": dict(
                    sorted(Counter(item["classification"] for item in diagnostics).items())
                ),
                "method_limitation": (
                    "conservative script/marker heuristic; undetermined is not counted as a language failure"
                ),
            },
            "comparable_expected_source_pairs": len(source_pairs),
            "baseline_any_source_hit_rate": ratio(
                sum(left["expected_document_hits"] > 0 for left, _ in source_pairs),
                len(source_pairs),
            ),
            "translated_any_source_hit_rate": ratio(
                sum(right["expected_document_hits"] > 0 for _, right in source_pairs),
                len(source_pairs),
            ),
            "paired_observed_latency_delta_seconds": distribution(latency),
        }
    return {
        "phase": "4.6",
        "execution_status": summary["status"],
        "protocol_sha256": summary["protocol_sha256"],
        "experiment_denominator": {
            "questions": 20,
            "languages": 2,
            "endpoints": 2,
            "planned_requests": 80,
        },
        "by_language": by_language,
        "lexical_comparisons": summary["comparisons"],
        "lexical_interpretation": (
            "Cross-language answer exact match and token Jaccard are descriptive diagnostics only; "
            "they do not measure semantic answer equivalence. Context/source comparisons remain separate."
        ),
        "missing_responses": summary["unexecuted_cases"] + summary["attempted_without_result"],
        "new_judge_requests": 0,
    }


async def run(directory, settings, budget, *, transport=None, sleep=asyncio.sleep):
    prior = verify_previous()
    design = load_design()
    summary = await _run_trials(
        directory,
        settings,
        budget,
        prior,
        design,
        plan(design[0]),
        DIRECTORY,
        transport=transport,
        sleep=sleep,
        trials=TRIALS,
        artifact_prefix="multilingual",
        query_field=QUERY_FIELDS,
    )
    comparisons = json.loads((directory / "multilingual_comparisons.json").read_text())
    atomic_write(
        directory / "multilingual_language_summary.json",
        multilingual_report(comparisons, summary),
    )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    verify_inputs()
    prior = verify_previous()
    cases, _, _, _ = load_design()
    budget = PersistentRequestBudget(DEFAULT_ATTEMPT_LEDGER, STOP)
    if args.dry_run:
        blocker = None
        try:
            check_start(budget, prior, start=START, stop=STOP)
            require(not DIRECTORY.exists(), "Multilingual output already exists")
        except ValueError as error:
            blocker = str(error)
        print(
            json.dumps(
                {
                    "protocol": plan(cases),
                    "protocol_sha256": fingerprint(plan(cases)),
                    "ledger_used": budget.used,
                    "prior_archives_verified": True,
                    "eligible_for_live_run": blocker is None,
                    "blocker": blocker,
                    "new_requests": 0,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return
    check_start(budget, prior, start=START, stop=STOP)
    require(not DIRECTORY.exists(), "Multilingual output already exists")
    summary = asyncio.run(run(DIRECTORY, RAGSettings.from_env(), budget))
    print(json.dumps(summary, indent=2, sort_keys=True))
    print((DIRECTORY / "multilingual_language_summary.json").read_text())
    if summary["status"] != "executed_pending_review":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
