"""Phases 5.5--5.8: offline system analysis, evidence-linked cases and readiness."""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter

from literature_eval.artifact_integrity import VerifiedArtifact, restore_artifact, verify_snapshot
from literature_eval.historical_paths import archive_path
from literature_eval.phase5_evidence import PHASE4_PINS, TABLE_COUNTS, digest
from literature_eval.phase5_statistics import (
    EVIDENCE_PIN,
    FINAL_ANALYSIS_PIN,
    ROLES,
    correlation,
    describe,
    load_evidence,
    pinned_json,
    tied_ranks,
)
from literature_eval.system_analysis import (
    ROOT,
    ROUTES,
    percentile,
    read_pinned,
    require,
    rows,
    unique_index,
)

STATISTICS_PIN = "6130446de50fbab09b8439386c6453002ed98931bca7bad78648ec13fb06891c"
OUTPUT = "results/private/phase5/5.5-5.8"
ARCHIVE = "review/phase5.5.8"
EXPERIMENTS = ("consistency", "paraphrase", "multilingual", "source_explicit")
SIMILARITIES = (
    "answer_exact_equal",
    "answer_token_jaccard",
    "ordered_text_source_equal",
    "context_text_jaccard",
    "source_identifier_jaccard",
)
METRICS = (
    "context_precision_with_reference",
    "context_recall",
    "faithfulness",
    "answer_relevancy",
    "factual_correctness",
)
STRATEGIES = ("filename_title", "metadata", "topic")


def load_inputs(root):
    questions, scores, evidence = load_evidence(root)
    tables = {
        name: rows(artifact)
        for name, artifact in verify_snapshot(root / "review/phase5.1").items()
        if name.endswith(".jsonl")
    }
    require(
        {name.removesuffix(".jsonl"): len(table) for name, table in tables.items()} == TABLE_COUNTS,
        "Evidence table counts changed",
    )
    directory = archive_path(root / "review/phase5.2.4")
    require(
        digest((directory / "manifest.json").read_bytes()) == STATISTICS_PIN,
        "Approved statistics manifest changed",
    )
    artifacts = verify_snapshot(directory)
    summary = json.loads(artifacts["phase5_statistics_summary.json"].data)
    inner = unique_index(summary["artifacts"], lambda item: item["file"])
    require(
        set(inner) | {"phase5_statistics_summary.json"} == set(artifacts),
        "Statistics artifact scope changed",
    )
    for name, item in inner.items():
        require(
            item["sha256"] == artifacts[name].sha256 and item["bytes"] == len(artifacts[name].data),
            f"Statistics inner manifest mismatch: {name}",
        )
    require(
        summary["source_manifest_sha256"] == EVIDENCE_PIN
        and summary["source_artifact_sha256"]
        == {item["file"]: item["sha256"] for item in evidence["artifacts"]}
        and summary["target_attempts"] == 645
        and summary["network_requests"] == {"target": 0, "judge": 0, "embedding": 0},
        "Statistics provenance changed",
    )
    stats = {name: rows(a) for name, a in artifacts.items() if name.endswith(".jsonl")}
    require(
        {name.removesuffix(".jsonl"): len(table) for name, table in stats.items()}
        == summary["row_counts"],
        "Statistics row counts changed",
    )
    phase3 = pinned_json(root, "phase3.7.3.4", "phase3_final_analysis_v4.json", FINAL_ANALYSIS_PIN)
    return questions, scores, tables, stats, summary, phase3


def latency(values):
    result = describe(values)
    result["p95"] = percentile(values, 0.95)
    return result


def source_summary(diags):
    eligible = [d for d in diags if d is not None and d["expected_document_count"] > 0]
    n = len(eligible)
    any_hits = sum(d["expected_document_hits"] > 0 for d in eligible)
    all_hits = sum(d["expected_document_hits"] == d["expected_document_count"] for d in eligible)
    return {
        "eligible": n,
        "any_hits": any_hits,
        "all_hits": all_hits,
        "any_hit_rate": any_hits / n if n else None,
        "all_hit_rate": all_hits / n if n else None,
        "mrr": statistics.fmean(
            1 / d["first_expected_source_rank"] if d["first_expected_source_rank"] else 0
            for d in eligible
        )
        if n
        else None,
    }


def transitions(left, right, *, all_sources=False):
    counts = Counter()
    require(len(left) == len(right), "Paired source denominators differ")
    for a, b in zip(left, right, strict=True):
        require(a is not None and b is not None, "Missing source diagnostics")
        require(
            a["expected_document_count"] == b["expected_document_count"],
            "Expected document denominator changed",
        )
        if not a["expected_document_count"]:
            continue
        if all_sources:
            key = (
                a["expected_document_hits"] == a["expected_document_count"],
                b["expected_document_hits"] == b["expected_document_count"],
            )
        else:
            key = (a["expected_document_hits"] > 0, b["expected_document_hits"] > 0)
        counts[key] += 1
    return {
        "both_hit": counts[True, True],
        "lost": counts[True, False],
        "gained": counts[False, True],
        "neither_hit": counts[False, False],
    }


def baseline_analysis(questions):
    output = {}
    for route in ROUTES:
        obs = [q["endpoints"][route] for q in questions]
        diags = [r["context"] for r in obs]
        docs = {doc for d in diags for doc in d["matched_selected_document_ids"]}
        output[route] = {
            "questions": len(obs),
            "http_status_counts": dict(sorted(Counter(str(r["status_code"]) for r in obs).items())),
            "application_successes": sum(r["application_success"] for r in obs),
            "latency_seconds": latency([r["historical_latency_seconds"] for r in obs]),
            "slowest_five": [
                {
                    "question_id": row["question_id"],
                    "latency_seconds": row["historical_latency_seconds"],
                }
                for row in sorted(
                    obs, key=lambda row: (-row["historical_latency_seconds"], row["question_id"])
                )[:5]
            ],
            "source": source_summary(diags),
            "selected_documents_observed": len(docs),
            "chunk_count": sum(d["chunk_count"] for d in diags),
            "duplicate_text_excess": sum(d["duplicate_text_excess"] for d in diags),
            "missing_source_chunks": sum(d["missing_source_chunks"] for d in diags),
            "ambiguous_source_chunks": sum(d["ambiguous_source_chunks"] for d in diags),
            "unmatched_source_chunks": sum(d["unmatched_source_chunks"] for d in diags),
            "no_expected_hit_ids": [
                q["question_id"]
                for q in questions
                if q["answerable"]
                and not q["endpoints"][route]["context"]["expected_document_hits"]
            ],
        }
    output["identical_ordered_context_pairs"] = sum(
        q["identical_ordered_normalized_contexts"] is True for q in questions
    )
    return output


def functionality_analysis(records):
    return {
        "inputs": len({r["case_id"] for r in records}),
        "endpoint_cases": len(records),
        "attempts": sum(r["request_attempts"] for r in records),
        "status_counts": dict(sorted(Counter(str(r["status_code"]) for r in records).items())),
        "outcome_counts": dict(sorted(Counter(r["outcome"] for r in records).items())),
        "by_endpoint": {
            route: dict(
                sorted(
                    Counter(
                        str(r["status_code"]) for r in records if r["endpoint"] == route
                    ).items()
                )
            )
            for route in ROUTES
        },
        "blank_cases": [
            {
                "case_id": r["case_id"],
                "endpoint": r["endpoint"],
                "input_repr": repr(r["question"]),
                "status_code": r["status_code"],
                "raw_response_record_reference": r["raw_response_record_reference"],
            }
            for r in records
            if not r["question"].strip()
        ],
    }


def retrievability_analysis(records):
    by_strategy = {}
    for strategy in STRATEGIES:
        selected = [r for r in records if r["strategy"] == strategy]
        require(len(selected) == 40, "Retrievability cohort changed")
        by_strategy[strategy] = {
            **source_summary([r["source_diagnostic"] for r in selected]),
            "latency_seconds": latency([r["latency_seconds"] for r in selected]),
            "missed_case_ids": [
                r["case_id"]
                for r in selected
                if not r["source_diagnostic"]["expected_document_hits"]
            ],
        }
    by_doc = {}
    for row in records:
        by_doc.setdefault(row["document_id"], []).append(row)
    require(
        len(by_doc) == 40 and all(len(group) == 3 for group in by_doc.values()),
        "Retrievability document grid changed",
    )
    return {
        "strategies": by_strategy,
        "combined": source_summary([r["source_diagnostic"] for r in records]),
        "documents_observed": sum(
            any(r["source_diagnostic"]["expected_document_hits"] > 0 for r in group)
            for group in by_doc.values()
        ),
        "never_observed": [
            {"document_id": doc, "canonical_pdf_path": group[0]["canonical_pdf_path"]}
            for doc, group in sorted(by_doc.items())
            if not any(r["source_diagnostic"]["expected_document_hits"] for r in group)
        ],
    }


def similarity_summary(pairs):
    output = {}
    for field in SIMILARITIES:
        values = [r[field] for r in pairs if r.get(field) is not None]
        output[field] = {
            "comparable": len(values),
            "mean": statistics.fmean(values) if values else None,
            **({"equal_count": sum(values)} if field.endswith("_equal") else {}),
        }
    return output


def robustness_analysis(questions, trials, pairs):
    qindex = unique_index(questions, lambda q: q["question_id"])
    output = {}
    for experiment in EXPERIMENTS:
        t = [r for r in trials if r["experiment"] == experiment]
        p = [r for r in pairs if r["experiment"] == experiment]
        routes = {}
        for route in ROUTES:
            selected = [r for r in t if r["endpoint"] == route]
            comparisons = [r for r in p if r["endpoint"] == route]
            by_trial = {}
            for trial in sorted({r["trial_id"] for r in selected}):
                cohort = [r for r in selected if r["trial_id"] == trial]
                base = [qindex[r["question_id"]]["endpoints"][route] for r in cohort]
                before = [r["context"] for r in base]
                after = [r["source_diagnostic"] for r in cohort]
                by_trial[trial] = {
                    "n": len(cohort),
                    "baseline_source": source_summary(before),
                    "variant_source": source_summary(after),
                    "any_hit_transitions": transitions(before, after),
                    "all_hit_transitions": transitions(before, after, all_sources=True),
                    "latency_seconds": latency([r["latency_seconds"] for r in cohort]),
                    "baseline_latency_seconds": latency(
                        [r["historical_latency_seconds"] for r in base]
                    ),
                    "paired_latency_delta_seconds": latency(
                        [
                            r["latency_seconds"] - b["historical_latency_seconds"]
                            for r, b in zip(cohort, base, strict=True)
                        ]
                    ),
                    "application_successes": sum(r["application_success"] for r in cohort),
                }
            by_pair = {}
            for left, right in sorted({(r["left_trial"], r["right_trial"]) for r in comparisons}):
                matching = [
                    r for r in comparisons if r["left_trial"] == left and r["right_trial"] == right
                ]
                by_pair[f"{left}__{right}"] = similarity_summary(matching)
            routes[route] = {
                "trials": by_trial,
                "pairs": by_pair,
                "pooled_pair_descriptive": similarity_summary(comparisons),
            }
        output[experiment] = {"fresh_endpoint_rows": len(t), "pair_rows": len(p), "routes": routes}
    return output


def associations(questions):
    eligible = [q for q in questions if q["answerable"]]
    result = {}
    for role in ROLES:
        scores = [q["scores"][f"{role}_factual_correctness"] for q in eligible]
        links = {}
        for metric in ("context_precision_with_reference", "context_recall", "faithfulness"):
            values = [q["scores"][f"{role}_{metric}"] for q in eligible]
            links[metric] = {
                "n": len(values),
                "pearson": correlation(values, scores),
                "spearman": correlation(tied_ranks(values), tied_ranks(scores)),
            }
        groups = {}
        for name, condition in (
            ("any_expected_source_hit", lambda d: d["expected_document_hits"] > 0),
            ("no_expected_source_hit", lambda d: d["expected_document_hits"] == 0),
            (
                "all_expected_sources_hit",
                lambda d: d["expected_document_hits"] == d["expected_document_count"],
            ),
            (
                "not_all_expected_sources_hit",
                lambda d: d["expected_document_hits"] < d["expected_document_count"],
            ),
        ):
            groups[name] = describe(
                [
                    q["scores"][f"{role}_factual_correctness"]
                    for q in eligible
                    if condition(q["endpoints"]["generation"]["context"])
                ]
            )
        result[role] = {"metric_associations": links, "factual_correctness_by_source_group": groups}
    return result


# AI-assisted, purposively selected case reviews of already archived responses.
# Quoted anchors are checked against the exact reference/answer before writing.
CASE_SPECS = (
    (
        "Q-020",
        "RAG answer loses grounding in translation",
        ("source_miss", "answerable_abstention", "language_robustness"),
        "Three metrics and provider-specific findings are requested. English retrieves the expected paper; both translations miss it and abstain. This is a joint wording/language and retrieval change, not isolated causation.",
        "Voyage models are the exception",
        (
            ("baseline", "Linear R²"),
            ("finnish-01", "I don't know"),
            ("persian-01", "I don't know."),
        ),
    ),
    (
        "Q-033",
        "Expected paper present but answer unavailable",
        ("answerable_abstention", "evidence_insufficiency_possible"),
        "The expected document is returned, yet the response abstains. None of the five exposed chunks in baseline or source-explicit output literally matches WPM, words per minute or typing delays. This is evidence of a possible passage-coverage gap, not proof of semantic absence.",
        "words per minute",
        (("baseline", "I don't know."), ("source-explicit-01", "I don't know.")),
    ),
    (
        "Q-053",
        "Comparative answer changes with wording",
        ("partial_source_coverage", "answerable_abstention", "language_robustness"),
        "Baseline abstains with one of two expected sources. Paraphrasing retrieves both and discusses coordination, but does not establish full reference completeness. Persian retrieves neither and discusses SKILLSBENCH.",
        "15",
        (("baseline", "I don't know."), ("paraphrase-01", "37.27%"), ("persian-01", "SKILLSBENCH")),
    ),
    (
        "Q-058",
        "Numerical correction with incomplete style comparison",
        ("incorrect_number", "incomplete_answer", "language_robustness"),
        "Baseline gives 287 rather than 142 lines for AGENTS.md. Source naming and paraphrasing recover 142 but omit a complete comparison of instruction styles. Both translations abstain despite expected-source hits.",
        "142 lines",
        (
            ("baseline", "287 lines"),
            ("paraphrase-01", "142 lines"),
            ("source-explicit-01", "142 lines"),
            ("finnish-01", "I don't know"),
            ("persian-01", "I don't have information"),
        ),
    ),
    (
        "Q-082",
        "Source recovered without requested numbers",
        ("source_miss", "incorrect_number", "incomplete_answer"),
        "The baseline misses the expected paper and gives unrelated counts. Source-explicit retrieval recovers the expected document at rank one, yet the response still omits all three requested numbers. The exposed chunks contain the alternative counts but lack literal matches for the requested 43,800, 139 questions and 6,700 trials. Passage coverage and answer synthesis remain possible explanations.",
        "43,800",
        (("baseline", "1,691"), ("source-explicit-01", "6,000 trials")),
    ),
    (
        "Q-083",
        "Persistent expected-source miss",
        ("source_miss", "answerable_abstention"),
        "Baseline, paraphrase and explicit source naming all fail to return the expected document and all abstain. This does not prove that the paper is absent from the index.",
        "10,273",
        (
            ("baseline", "I don't know."),
            ("paraphrase-01", "I don't know."),
            ("source-explicit-01", "I don't know."),
        ),
    ),
    (
        "Q-084",
        "Paraphrase improves a specific answer",
        ("incomplete_answer", "language_robustness"),
        "Baseline retrieves the expected paper but does not state the simple 1/N split. Paraphrasing supplies the reference answer; Persian discusses a different allocation mechanism.",
        "1/N splits",
        (
            ("baseline", "does not provide specific details"),
            ("paraphrase-01", "simple 1/N split"),
            ("persian-01", "Division-of-Thought"),
        ),
    ),
    (
        "Q-085",
        "Judge disagreement despite requested figures",
        ("judge_disagreement",),
        "The three speed-up figures match the reference, while factual correctness is 0 versus 0.86. The measurement-unit detail is not explicit in the generated response. This is a review candidate, not an adjudicated judge error.",
        "15.3×",
        (("baseline", "15.3× faster"),),
    ),
    (
        "Q-087",
        "Counts and percentages confused",
        ("incorrect_number", "incomplete_answer"),
        "Baseline gives irrelevant responses as 28/2.85% rather than 21/4.78%. Paraphrase recovers the percentages but repeats the total 439 as each category count.",
        "21 messages (4.78%)",
        (("baseline", "Count: 28"), ("paraphrase-01", "Total count: 439")),
    ),
    (
        "Q-090",
        "Source naming corrects a numerical error",
        ("incorrect_number", "incomplete_answer", "format_variation"),
        "Baseline reports five rather than six dimensions. Paraphrase omits most requested fields in a JSON code fence; source-explicit output supplies all frozen reference fields. The source-explicit chunks contain the six-dimension statement and also refer to five agent dimensions; the baseline only literally matches five dimensions. This is a selected improvement, not an estimated success rate.",
        "six dimensions",
        (
            ("baseline", "5 dimensions"),
            ("paraphrase-01", "```json"),
            ("source-explicit-01", "six dimensions"),
        ),
    ),
    (
        "Q-093",
        "Appropriate abstention with evaluator disagreement",
        ("appropriate_abstention", "judge_disagreement"),
        "The question asks for an unavailable shared-dataset difference. The bare abstention is consistent with the literal expected action, yet primary structured abstention is 0 and secondary is 1. No human adjudication is claimed.",
        None,
        (("baseline", "I don't know."), ("paraphrase-01", "don't have information")),
    ),
)


# Literal checks of exposed chunks, not claim-level semantic scoring.
CONTEXT_TERMS = {
    ("Q-033", "baseline"): ("words per minute", "WPM", "typing delays"),
    ("Q-033", "source-explicit-01"): ("words per minute", "WPM", "typing delays"),
    ("Q-082", "baseline"): ("43,800", "139 questions", "6,700 trials", "1,691"),
    ("Q-082", "source-explicit-01"): ("43,800", "139 questions", "6,700 trials", "6,000 trials"),
    ("Q-085", "baseline"): ("15.3× faster", "prompting iterations"),
    ("Q-087", "baseline"): ("4.78%", "2.85%", "21 messages"),
    ("Q-090", "baseline"): ("six dimensions", "five dimensions", "93.5%"),
    ("Q-090", "source-explicit-01"): ("six dimensions", "five dimensions", "93.5%"),
}


def selected_context_evidence(root):
    baseline = rows(read_pinned(root)["rag_collection_results.jsonl"])
    directory = archive_path(root / "review/phase4.7")
    require(
        digest((directory / "manifest.json").read_bytes()) == PHASE4_PINS["4.7"],
        "Source-explicit context archive changed",
    )
    source = rows(verify_snapshot(directory)["source_explicit_results.jsonl"])
    index = {(r["question_id"], "baseline"): r["generation"] for r in baseline} | {
        (r["question_id"], "source-explicit-01"): r for r in source if r["endpoint"] == "generation"
    }
    output = {}
    for key, terms in CONTEXT_TERMS.items():
        row = index[key]
        chunks = row["generation_contexts"]
        matches = {}
        for term in terms:
            matches[term] = []
            for rank, chunk in enumerate(chunks, 1):
                content = " ".join(chunk["text"].split())
                offset = content.casefold().find(term.casefold())
                if offset >= 0:
                    matches[term].append(
                        {
                            "rank": rank,
                            "source": chunk.get("source"),
                            "excerpt": content[max(0, offset - 90) : offset + len(term) + 90],
                        }
                    )
        output[key] = {
            "raw_response_record_reference": row["raw_response_record_reference"],
            "chunk_count": len(chunks),
            "literal_whitespace_normalized_matches": matches,
            "limitation": "No literal match does not prove semantic absence; both relevant and distracting matches may occur.",
        }
    return output


def failure_cases(questions, trials, functionality, context_evidence):
    qindex = unique_index(questions, lambda q: q["question_id"])
    variants = unique_index(
        [r for r in trials if r["endpoint"] == "generation" and r["experiment"] != "consistency"],
        lambda r: (r["question_id"], r["trial_id"]),
    )
    output = []
    for qid, title, labels, note, reference_anchor, anchors in CASE_SPECS:
        q = qindex[qid]
        if reference_anchor is not None:
            require(
                reference_anchor.casefold() in q["reference_answer"].casefold(),
                f"Reference anchor changed: {qid}",
            )
        observations = []
        for trial, anchor in anchors:
            row = q["endpoints"]["generation"] if trial == "baseline" else variants[qid, trial]
            answer = row["generated_answer"]
            require(anchor.casefold() in answer.casefold(), f"Answer anchor changed: {qid}/{trial}")
            checked_context = context_evidence.get((qid, trial))
            if checked_context is not None:
                require(
                    checked_context["raw_response_record_reference"]
                    == row["raw_response_record_reference"],
                    "Context evidence reference mismatch",
                )
            observations.append(
                {
                    "context_evidence": checked_context,
                    "trial": trial,
                    "query": q["question"] if trial == "baseline" else row["query"],
                    "answer": answer,
                    "verified_anchor": anchor,
                    "source_diagnostic": row["context"]
                    if trial == "baseline"
                    else row["source_diagnostic"],
                    "raw_artifact": row["raw_artifact"],
                    "normalized_artifact": row["normalized_artifact"],
                    "raw_response_record_reference": row["raw_response_record_reference"],
                }
            )
        output.append(
            {
                "case_id": qid,
                "unit": "question_case_study",
                "title": title,
                "labels": list(labels),
                "observation": note,
                "question": q["question"],
                "reference_answer": q["reference_answer"],
                "expected_behavior": q["expected_response_behavior"],
                "reference_anchor": reference_anchor,
                "dataset_artifact": q["dataset_artifact"],
                "baseline_scores": q["scores"],
                "observations": observations,
                "review_method": "AI-assisted selected qualitative reference comparison; not new grading",
            }
        )
    whitespace = [r for r in functionality if r["question"] and not r["question"].strip()]
    require(
        len(whitespace) == 6 and all(r["status_code"] == 502 for r in whitespace),
        "Whitespace failure evidence changed",
    )
    output.append(
        {
            "case_id": "F-whitespace",
            "unit": "functionality_case_group",
            "title": "Whitespace input returned server errors",
            "labels": ["input_validation"],
            "observation": "Spaces, tabs and newlines returned HTTP 502 on both routes; empty strings returned 400. An input-validation mapping problem is observable; its internal implementation is unknown.",
            "observations": whitespace,
            "review_method": "Archived endpoint status observations",
        }
    )
    ambiguous = next(
        r for r in functionality if r["case_id"] == "F-011" and r["endpoint"] == "generation"
    )
    require("Sony" in ambiguous["generated_answer"], "Ambiguous query example changed")
    output.append(
        {
            "case_id": "F-011",
            "unit": "functionality_case_group",
            "title": "Ambiguous query gains unsupported referent",
            "labels": ["query_ambiguity"],
            "observation": "The input does not identify a referent. The answer assumes Sony headphones before abstaining. A clarification request would avoid making a referent assumption.",
            "observations": [ambiguous],
            "review_method": "AI-assisted selected qualitative comparison",
        }
    )
    return output


def readiness(system, stats, cases):
    baseline = system["baseline"]["generation"]
    score_means = {
        role: {
            r["metric"]: r["mean"]
            for r in stats["phase5_metric_overall.jsonl"]
            if r["scope"] == "answerable" and r["judge_role"] == role
        }
        for role in ROLES
    }
    return {
        "verdict": "conditional_prototype_only_not_unrestricted_production",
        "scope": "Black-box evidence supports guarded UI prototyping, not a production-readiness guarantee.",
        "basis": {
            "baseline_application_successes": baseline["application_successes"],
            "generation_latency_seconds": baseline["latency_seconds"],
            "answerable_expected_source": baseline["source"],
            "factual_correctness_mean_by_judge": {
                role: score_means[role]["factual_correctness"] for role in ROLES
            },
            "numerical_field_diagnostic": system["frozen_supplementary_audit"][
                "numerical_question_classification_counts"
            ],
            "selected_case_ids": [case["case_id"] for case in cases],
        },
        "dimensions": [
            {
                "dimension": "API integration",
                "assessment": "promising_with_validation_gap",
                "evidence": "200/200 baseline endpoint responses successful; six nonempty whitespace cases returned HTTP 502.",
            },
            {
                "dimension": "Retrieval",
                "assessment": "material_improvement_needed",
                "evidence": "83/90 any and 71/90 all expected-source hits per baseline route; 37/40 papers observed across three targeted strategies.",
            },
            {
                "dimension": "Answer quality",
                "assessment": "material_improvement_needed",
                "evidence": "Both factual correctness means below 0.52; three of ten numerical questions match all requested fields in the frozen post-hoc diagnostic.",
            },
            {
                "dimension": "Reliability and robustness",
                "assessment": "material_improvement_needed",
                "evidence": "Ordinary-repeat lexical agreement is higher than paraphrase agreement; translated queries lose expected-source hits and may return English.",
            },
            {
                "dimension": "Responsiveness",
                "assessment": "encouraging_observed_latency_only",
                "evidence": "Baseline mean generation about 1.13 s and retrieval about 0.37 s; no controlled load, concurrency or production SLA evidence.",
            },
            {
                "dimension": "Trust and evaluator reliability",
                "assessment": "qualified",
                "evidence": "Judge disagreement, synthetic calibration limits and unverified citation attribution constrain conclusions.",
            },
        ],
        "recommendations": [
            {
                "priority": "P0",
                "action": "Trim and validate blank inputs; map validation to controlled client errors.",
                "evidence_ids": ["F-whitespace"],
                "future_check": "Spaces, tabs, newlines and empty inputs on both routes return documented 4xx responses without retries.",
            },
            {
                "priority": "P0",
                "action": "Improve claim completeness, numerical verification and answer/abstention handling before factual UI use.",
                "evidence_ids": ["Q-033", "Q-058", "Q-082", "Q-087", "Q-090"],
                "future_check": "Predeclare field-level checks and independently review exact numbers, units, completeness and unsupported claims on held-out questions.",
            },
            {
                "priority": "P1",
                "action": "Investigate document recall, chunk coverage, deduplication and retrieval/reranking; expose source-selection options.",
                "evidence_ids": ["Q-053", "Q-082", "Q-083", "Q-084"],
                "future_check": "Use matched source and claim-level relevance checks, including the three never-observed document targets, without assuming index absence.",
            },
            {
                "priority": "P1",
                "action": "Investigate multilingual query normalization and explicit response-language behavior; preserve original intent.",
                "evidence_ids": ["Q-020", "Q-053", "Q-058", "Q-084"],
                "future_check": "Predeclared matched multilingual questions with language compliance, source retrieval and reference-based semantic review.",
            },
            {
                "priority": "P1",
                "action": "Provide source links, uncertainty messaging, clarification and a clear no-answer state in the prototype.",
                "evidence_ids": ["F-011", "Q-033", "Q-083", "Q-093"],
                "future_check": "Verify source attribution and ambiguous/unsupported requests; assess UI separately before release.",
            },
            {
                "priority": "P2",
                "action": "Improve evaluation reliability through independent claim-level adjudication and expanded calibration.",
                "evidence_ids": ["Q-085", "Q-093"],
                "future_check": "Review high-disagreement cases with independent evidence; do not simply average judges or tune thresholds after observing results.",
            },
        ],
        "limitations": [
            "Recommendations are proposed future work, not implemented system fixes.",
            "No human-participant or UI study, internal access, index inspection, security audit or controlled load test.",
            "Fixed non-probability benchmark, small subgroups and overlapping paired cohorts.",
            "Observed source matches do not establish claim-level evidence; black-box associations do not identify internal causes.",
            "Judge scores are not ground-truth accuracy; selected qualitative cases are not a prevalence estimate.",
            "No numerical release threshold was imposed by the assignment; the verdict is a qualitative evidence-based assessment.",
        ],
    }


def chart_data(questions, scores, trials, stats, system):
    answerable = [q for q in questions if q["answerable"]]
    return {
        "metric_order": list(METRICS),
        "judge_roles": list(ROLES),
        "overall": [
            r
            for r in stats["phase5_metric_overall.jsonl"]
            if r["scope"] == "answerable" and r["metric"] in METRICS
        ],
        "score_distributions": {
            role: {
                metric: [q["scores"][f"{role}_{metric}"] for q in answerable] for metric in METRICS
            }
            for role in ROLES
        },
        "subgroups": [
            r
            for r in stats["phase5_metric_subgroups.jsonl"]
            if r["scope"] == "answerable"
            and r["metric"] in METRICS
            and r["grouping"] in {"question_type", "difficulty"}
        ],
        "judge_pairs": [
            {key: r[key] for key in ("metric", "question_id", "primary", "secondary")}
            for r in stats["phase5_judge_pairs.jsonl"]
            if r["scope"] == "answerable"
        ],
        "agreement": [
            {
                "metric": r["metric"],
                "absolute_difference": {"mean": r["absolute_difference"]["mean"]},
            }
            for r in stats["phase5_judge_agreement.jsonl"]
            if r["scope"] == "answerable"
        ],
        "latency": {
            route: {
                "baseline": [
                    q["endpoints"][route]["historical_latency_seconds"] for q in questions
                ],
                **{
                    experiment: [
                        r["latency_seconds"]
                        for r in trials
                        if r["experiment"] == experiment and r["endpoint"] == route
                    ]
                    for experiment in EXPERIMENTS
                },
            }
            for route in ROUTES
        },
        "retrievability": system["retrievability"],
        "robustness": system["robustness"],
        "functionality_status": system["functionality"]["status_counts"],
        "numerical_diagnostic": system["frozen_supplementary_audit"][
            "numerical_question_classification_counts"
        ],
        "bare_answerable_abstentions": system["frozen_supplementary_audit"][
            "answerable_response_groups"
        ]["bare_abstention_count"],
        "score_count": len(scores),
    }


def build_analysis(root=ROOT):
    questions, scores, tables, stats, statistical_summary, phase3 = load_inputs(root)
    trials = tables["robustness_trials.jsonl"]
    functionality = tables["functionality_cases.jsonl"]
    system = {
        "baseline": baseline_analysis(questions),
        "functionality": functionality_analysis(functionality),
        "retrievability": retrievability_analysis(tables["retrievability_probes.jsonl"]),
        "robustness": robustness_analysis(questions, trials, tables["robustness_pairs.jsonl"]),
        "associations": associations(questions),
        "frozen_supplementary_audit": phase3["supplementary_audit"],
        "supplementary_audit_source_sha256": FINAL_ANALYSIS_PIN,
        "language_inspection": {
            "finnish": {"matching_language": 13, "n": 20},
            "persian": {"matching_language": 14, "n": 20},
            "method": "Prior AI-assisted qualitative inspection, not language classifier",
            "source": "docs/phase4-multilingual-review.md",
        },
        "limitations": [
            "Latency is historical request timing, not server-only or a load test.",
            "Source identity matches do not establish evidence relevance or corpus index membership.",
            "Lexical agreement is not semantic agreement, especially across languages.",
            "Source-hit groups are observational and may differ in question difficulty and other factors.",
            "Numerical field audit is frozen post-hoc diagnostic, not replacement Ragas scores.",
            "Repeated and variant cohorts overlap; do not pool them into the 100 baseline questions.",
        ],
    }
    require(
        system["baseline"]["generation"]["source"]["any_hits"] == 83
        and system["baseline"]["retrieval"]["source"]["all_hits"] == 71
        and system["retrievability"]["combined"]["any_hits"] == 107
        and system["functionality"]["attempts"] == 25,
        "Known system denominators changed",
    )
    cases = failure_cases(questions, trials, functionality, selected_context_evidence(root))
    report = readiness(system, stats, cases)
    charts = chart_data(questions, scores, trials, stats, system)
    summary = {
        "phases": ["5.5", "5.6", "5.7", "5.8"],
        "status": "offline_final_analysis_complete",
        "schema_version": "1.0.0",
        "source_manifest_sha256": {"5.1": EVIDENCE_PIN, "5.2.4": STATISTICS_PIN},
        "source_statistics_artifact_sha256": {
            item["file"]: item["sha256"] for item in statistical_summary["artifacts"]
        },
        "case_count": len(cases),
        "case_label_counts_selected_only": dict(
            sorted(Counter(label for case in cases for label in case["labels"]).items())
        ),
        "target_attempts": 645,
        "network_requests": {"target": 0, "judge": 0, "embedding": 0},
        "figure_policy": "Archive deterministic chart data; generate PNG/PDF locally with separate hash manifest.",
    }
    return system, cases, report, charts, summary


def serialized_outputs(analysis):
    system, cases, report, charts, summary = analysis

    def encode(value):
        return (
            json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"
        ).encode("utf-8")

    outputs = {
        "phase5_system_analysis.json": encode(system),
        "phase5_failure_cases.jsonl": "".join(
            json.dumps(case, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
            for case in cases
        ).encode("utf-8"),
        "phase5_readiness.json": encode(report),
        "phase5_chart_data.json": encode(charts),
    }
    outputs["phase5_final_analysis_manifest.json"] = encode(
        {
            **summary,
            "artifacts": [
                {"file": name, "bytes": len(data), "sha256": digest(data)}
                for name, data in sorted(outputs.items())
            ],
        }
    )
    return outputs


def write_outputs(root, analysis):
    destination = root / OUTPUT
    require(
        not any(p.is_symlink() for p in (destination, *destination.parents)),
        "Unsafe analysis output ancestry",
    )
    artifacts = [
        VerifiedArtifact(name, data, digest(data), "offline Phases 5.5-5.8", "phase5.5.8", False)
        for name, data in serialized_outputs(analysis).items()
    ]
    for artifact in artifacts:
        restore_artifact(artifact, destination, verify_only=True)
    for artifact in artifacts:
        restore_artifact(artifact, destination)
    return destination


def verify_export(root, analysis):
    actual = verify_snapshot(root / ARCHIVE)
    expected = serialized_outputs(analysis)
    require(actual.keys() == expected.keys(), "Final analysis export scope mismatch")
    for name, data in expected.items():
        require(actual[name].data == data, f"Final analysis export differs: {name}")
    return len(actual)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-only", action="store_true")
    mode.add_argument("--verify-export", action="store_true")
    args = parser.parse_args()
    analysis = build_analysis()
    exported = verify_export(ROOT, analysis) if args.verify_export else None
    output = None if args.verify_only or args.verify_export else str(write_outputs(ROOT, analysis))
    print(
        json.dumps(
            {
                "status": analysis[-1]["status"],
                "case_count": analysis[-1]["case_count"],
                "target_attempts": 645,
                "new_requests": 0,
                "output": output,
                "verified_export_artifacts": exported,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
