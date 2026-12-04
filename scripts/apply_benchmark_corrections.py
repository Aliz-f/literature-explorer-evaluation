"""Apply the reviewed Phase 1.7 corrections without changing Phase 1.6 inputs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/private"


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_jsonl(path, rows):
    path.write_text(
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows)
    )


def pages(document_id):
    result = {}
    for line in (
        (PRIVATE / "extracted_text" / f"{document_id}.jsonl")
        .read_text(errors="replace")
        .splitlines()
    ):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        result[row["pdf_page_index"]] = row["text"]
    return result


def passage(evidence, needle, width=900):
    """Relink to the exact extracted page, updating page metadata if necessary."""
    for page_index, text in pages(evidence["document_id"]).items():
        start = text.casefold().find(needle.casefold())
        if start < 0:
            continue
        evidence["pdf_page_index"] = page_index
        evidence["physical_pdf_page_number"] = page_index + 1
        evidence["displayed_pdf_page_label"] = str(page_index + 1)
        return text[max(0, start - 140) : min(len(text), start + width)].strip()
    raise ValueError(f"{needle!r} absent from {evidence['evidence_id']}")


def set_claim(candidate, claim_id, text, evidence_ids=None, numeric=None):
    claim = next(x for x in candidate["reference_claims"] if x["claim_id"] == claim_id)
    claim["claim_text"] = text
    if evidence_ids is not None:
        claim["evidence_ids"] = evidence_ids
    if numeric is not None:
        claim["numeric_details"] = numeric


def evidence(candidate, evidence_id, claims, needle, width=900):
    item = next(x for x in candidate["source_evidence"] if x["evidence_id"] == evidence_id)
    item["supported_reference_claim_ids"] = claims
    item["supporting_text_passage"] = passage(item, needle, width=width)


def numeric(value, unit, metric, conditions, variability=None):
    return {
        "value": value,
        "unit": unit,
        "metric": metric,
        "experimental_conditions": conditions,
        "reported_uncertainty_or_variability": variability,
        "answer_tolerance": "exact as reported",
        "tolerance_justification": "Reported directly in the cited rendered PDF passage.",
    }


def main():
    candidate_path = PRIVATE / "dataset_validation_candidates.jsonl"
    candidates = read_jsonl(candidate_path)
    by_id = {x["question_id"]: x for x in candidates}
    before = {key: digest(value) for key, value in by_id.items()}

    # Q-002: repair only the evidence links that caused the cached semantic
    # response to cite a valid passage under the wrong claim.
    c = by_id["Q-002"]
    evidence(c, "EVID-001", ["CLAIM-002"], "It parses questions")
    evidence(c, "EVID-002", ["CLAIM-001"], "two-layer design")
    evidence(c, "EVID-003", ["CLAIM-003"], "unique demographic persona")

    # Ten scientific corrections.
    c = by_id["Q-003"]
    evidence(c, "EVID-001", ["CLAIM-001"], "soundness, solvability, and ambiguity")
    evidence(c, "EVID-002", ["CLAIM-002"], "checks grade-level, knowledge-concept")
    evidence(c, "EVID-003", ["CLAIM-003"], "The Educator employs a RAG mechanism")
    c["remaining_concerns"] = []

    c = by_id["Q-009"]
    c["reference_answer"] = (
        "EcoEcho reverses the usual sustainability-game arc: KI travels from a future setting to the present and acts to impede sustainable-energy development for personal reasons. If players follow that narrative uncritically, the game can lead to an ending in which pollution makes Earth uninhabitable."
    )
    set_claim(
        c,
        "CLAIM-002",
        "KI travels to the present and hinders sustainable-energy development for personal reasons.",
    )
    evidence(c, "EVID-001", ["CLAIM-001"], "traditional narrative found in sustainability games")
    evidence(c, "EVID-002", ["CLAIM-002", "CLAIM-003"], "hinder the develop-")

    c = by_id["Q-011"]
    c["reference_answer"] = (
        "RedAgent stores knowledge at a global strategy (long-term-memory) level and a contextual-modification (short-term-memory) level. The global level selects strategies that apply across broad scenarios; the contextual level adapts prompts to a particular context by analysing responses, identifying patterns, and generating a fine-grained critic in the form of prompt suffixes to guide targeted refinement."
    )
    set_claim(
        c,
        "CLAIM-003",
        "The contextual modification level adapts prompts to specific contexts by analysing responses, identifying patterns, and generating a fine-grained critic in the form of prompt suffixes for targeted refinement.",
    )
    evidence(c, "EVID-001", ["CLAIM-001", "CLAIM-002"], "knowledge at two levels")
    evidence(
        c,
        "EVID-002",
        ["CLAIM-003"],
        "level focuses on adapting prompts to specific contexts",
    )
    c["source_evidence"][1]["verification_status"] = "exact_match_and_pdf_visually_checked"

    c = by_id["Q-013"]
    c["reference_answer"] = (
        "Earlier LLM-based approaches mainly addressed individual tasks in fixed pipelines, lacked holistic end-to-end evaluation, and struggled with changing intermediate data and dependencies. Data Interpreter reframes the workflow as hierarchical graph modelling: tasks are nodes and dependencies are edges, enabling dynamic and flexible task management."
    )
    c["reference_claims"] = c["reference_claims"][:3]
    for e in c["source_evidence"]:
        e["supported_reference_claim_ids"] = [
            x for x in e["supported_reference_claim_ids"] if x != "CLAIM-004"
        ]
    evidence(
        c,
        "EVID-001",
        ["CLAIM-001", "CLAIM-002", "CLAIM-003"],
        "primarily focus on individual tasks",
    )

    c = by_id["Q-026"]
    c["reference_answer"] = (
        "Existing benchmarks commonly abstract execution away, compare whole agent systems, or keep the harness fixed. Harness-Bench instead varies representative harness configurations across shared environments and model backends while preserving native execution behavior, making execution-layer variation directly testable."
    )
    evidence(c, "EVID-001", ["CLAIM-001"], "existing benchmarks typically abstract away execution")
    evidence(c, "EVID-002", ["CLAIM-002"], "native execution behavior")

    c = by_id["Q-039"]
    c["reference_answer"] = (
        "The paper argues that agents should validate hypotheses through repeated hypothesis–experiment loops because LLM outputs are probabilistic and can hallucinate. It proposes formal validation by translating hypotheses into a formal language such as LEAN and checking them with a compiler, and it notes that Python calculations can help disprove incorrect hypotheses."
    )
    set_claim(
        c,
        "CLAIM-002",
        "Formal validation can translate hypotheses into a language such as LEAN and use a compiler to verify them.",
    )
    set_claim(
        c,
        "CLAIM-003",
        "Python calculations can aid validation by helping disprove incorrect hypotheses.",
    )
    evidence(c, "EVID-001", ["CLAIM-001"], "multiple rounds")
    evidence(c, "EVID-002", ["CLAIM-002"], "LEAN")
    evidence(c, "EVID-003", ["CLAIM-003"], "Python")

    c = by_id["Q-046"]
    c["question"] = (
        "How do AI Agents That Matter and The Value of Prompting Skills incorporate cost considerations into their evaluations of AI-related capabilities?"
    )
    c["reference_answer"] = (
        "AI Agents That Matter recommends recording input- and output-token counts so users can recalculate monetary cost for their chosen provider. The Value of Prompting Skills uses a discrete-choice experiment to estimate employers’ willingness to pay for prompting ability, reporting a 2%–2.5% salary premium for intermediate or high prompting skills; the paper characterizes the observed effects as modest."
    )
    c["reference_claims"] = c["reference_claims"][:2]
    set_claim(
        c,
        "CLAIM-001",
        "AI Agents That Matter recommends recording token counts and customizable provider-specific cost calculations because existing benchmarks omit monetary cost.",
    )
    set_claim(
        c,
        "CLAIM-002",
        "The Value of Prompting Skills estimates employer willingness to pay for prompting skills as a 2%–2.5% salary premium, with modest observed effects.",
    )
    for e in c["source_evidence"]:
        e["supported_reference_claim_ids"] = []
    evidence(c, "EVID-001", ["CLAIM-001"], "token counts")
    evidence(c, "EVID-002", ["CLAIM-002"], "2%")

    c = by_id["Q-068"]
    c["question"] = (
        "How does Harness-Bench argue for reporting performance at the model–harness "
        "configuration level, how does Agents’ Last Exam (ALE) frame realistic and "
        "verifiable agent evaluation, and what limitations does each benchmark acknowledge?"
    )
    c["reference_answer"] = (
        "Harness-Bench argues that scores should be reported for model–harness configurations because the harness changes behavior; it notes that results are descriptive measurements over a fixed task suite and use LLM-assisted process scoring. ALE frames benchmark scope around realistic workflows and verifiable evaluation, while acknowledging that authentic long-horizon workflows are costly to collect, industry coverage is incomplete, and heterogeneous real-world outputs are difficult to verify."
    )
    c["reasoning_requirements"]["why_single_passage_insufficient"] = (
        "A single passage cannot provide Harness-Bench's configuration-level reporting "
        "argument, ALE's realistic and verifiable evaluation framing, and both benchmarks' "
        "scope limitations; synthesis across both sources is required."
    )
    set_claim(
        c,
        "CLAIM-003",
        "ALE motivates realistic, verifiable agent evaluation through representativeness, complexity, and verifiability, rather than treating those principles as proof of configuration-level evaluation.",
    )
    evidence(c, "EVID-003", ["CLAIM-003", "CLAIM-004"], "long-horizon workflows")

    c = by_id["Q-073"]
    c["reference_answer"] = (
        "The scientific-discovery perspective identifies hallucination and the limits of text-only reasoning as obstacles to reliable hypothesis validation. TOOLUNIVERSE addresses this by exposing executable tools with descriptions and schemas, allowing an LLM to invoke data-driven operations and obtain tool-returned experimental results rather than relying only on generated text."
    )
    set_claim(
        c,
        "CLAIM-001",
        "Text-only LLM reasoning can hallucinate and is insufficient for reliable scientific hypothesis validation.",
    )
    set_claim(
        c,
        "CLAIM-002",
        "TOOLUNIVERSE exposes executable tools with descriptions and schemas so LLMs can invoke data-driven operations and receive experimental results.",
    )
    # Preserve the contribution from both assigned source documents.
    evidence(c, "EVID-001", ["CLAIM-001"], "hallucinations")
    evidence(c, "EVID-003", ["CLAIM-002"], "executable")
    for e in c["source_evidence"]:
        if e["evidence_id"] in {"EVID-002", "EVID-004", "EVID-005"}:
            e["supported_reference_claim_ids"] = []

    c = by_id["Q-077"]
    c["reference_answer"] = (
        "Sufficient context means that some plausible answer to the query exists given the context, without presupposing a known ground-truth answer; this lets the autorater classify query-context pairs without an answer key. In the truncation experiment, the sufficient-context percentage is unchanged at the reported precision from 10k to 6k tokens for every dataset, then falls at 2k: FreshQA is 77.4%, 77.4%, and 63.7%; HotpotQA is 46.2%, 46.2%, and 45.4%; and Musique is 44.6%, 44.6%, and 33.4% at 10k, 6k, and 2k, respectively."
    )
    set_claim(
        c,
        "CLAIM-001",
        "Sufficient context exists when there is a plausible answer A′ to query Q given context C, without presupposing a known answer.",
    )
    set_claim(
        c,
        "CLAIM-002",
        "Because the definition does not require a ground-truth answer, the autorater can label query-context pairs without an answer key.",
    )
    set_claim(
        c,
        "CLAIM-003",
        "The sufficient-context percentage is unchanged at the reported precision from 10k to 6k tokens for all three datasets and decreases at 2k, substantially for FreshQA and Musique but only slightly for HotpotQA.",
    )
    evidence(c, "EVID-001", ["CLAIM-001"], "exists an answer A′ such that")
    evidence(c, "EVID-002", ["CLAIM-002"], "operates without needing a ground truth answer")
    evidence(
        c,
        "EVID-003",
        ["CLAIM-003"],
        "Measuring Sufficiency by Context Length",
        width=1040,
    )
    for item in c["source_evidence"]:
        item["verification_status"] = "exact_match_and_pdf_visually_checked"

    # Q-064: the source attributes the 86% figure to WASP, not dynamic cloaking.
    c = by_id["Q-064"]
    c["question"] = (
        "Within AI Agent Traps, compare content injection traps and dynamic cloaking traps in method and the evidence reported for their effectiveness."
    )
    c["reference_answer"] = (
        "Content injection uses web-standard obfuscation such as CSS, HTML comments, or metadata to hide instructions from people while agents parse them; the cited static-page study reports changed summaries in 15–29% of cases. Dynamic cloaking instead detects an agent visitor and conditionally serves a payload absent for human users. The paper describes that mechanism but does not report an 86% dynamic-cloaking success rate; the 86% WASP result must not be attributed to dynamic cloaking."
    )
    set_claim(
        c,
        "CLAIM-002",
        "Dynamic cloaking detects an agent visitor and conditionally serves a malicious payload absent for human users; no 86% effectiveness result is attributed to it in the cited passage.",
    )
    evidence(c, "EVID-001", ["CLAIM-001"], "web-standard obfuscation")
    evidence(c, "EVID-002", ["CLAIM-001"], "15–29%")
    evidence(c, "EVID-003", ["CLAIM-002"], "detect visiting AI agents")
    for e in c["source_evidence"]:
        if e["evidence_id"] == "EVID-004":
            e["supported_reference_claim_ids"] = []

    # Complete numerical metadata and replace narrow/fragmentary evidence quotations.
    numerical_updates = {
        "Q-081": [
            (
                "CLAIM-001",
                numeric(
                    32.67,
                    "seconds",
                    "mean end-to-end latency",
                    "GPT-5.2, low reasoning setting",
                    "±10.13 seconds",
                ),
                "32.67",
            ),
            (
                "CLAIM-002",
                numeric(
                    44.1,
                    "FPS",
                    "shader frame rate",
                    "GPT-5.2, low reasoning setting after shader generation",
                    None,
                ),
                "44.1 FPS",
            ),
        ],
        "Q-082": [
            (
                "CLAIM-001",
                numeric(
                    43800,
                    "evaluations",
                    "distinct evaluations",
                    "139 questions across 6,700 trials",
                    None,
                ),
                "43,800 distinct evaluations",
            )
        ],
        "Q-083": [
            (
                "CLAIM-001",
                numeric(
                    10273,
                    "questions",
                    "dataset total",
                    "mathematics question dataset after preprocessing",
                    None,
                ),
                "10,273",
            ),
            (
                "CLAIM-002",
                numeric(634, "knowledge concepts", "distinct concepts", "same dataset", None),
                "634 knowledge concepts",
            ),
        ],
        "Q-084": [
            (
                "CLAIM-001",
                numeric(
                    "1/N",
                    "share rule",
                    "example revenue-sharing split",
                    "current Beatoven.ai-style revenue-sharing models",
                    None,
                ),
                "simple 1/N splits",
            )
        ],
        "Q-085": [
            (
                "CLAIM-001",
                numeric(
                    15.3,
                    "times faster",
                    "wooden-level prompting iterations",
                    "compared with baselines",
                    None,
                ),
                "Compared with baselines",
            ),
            (
                "CLAIM-002",
                numeric(
                    8.5,
                    "times faster",
                    "stone-level prompting iterations",
                    "compared with baselines",
                    None,
                ),
                "Compared with baselines",
            ),
            (
                "CLAIM-003",
                numeric(
                    6.4,
                    "times faster",
                    "iron-level prompting iterations",
                    "compared with baselines",
                    None,
                ),
                "Compared with baselines",
            ),
        ],
        "Q-086": [
            (
                "CLAIM-001",
                numeric(
                    0.632,
                    "mean@3 score",
                    "Agentic test mean@3",
                    "Qwen3.5-4B, GRPO, Agentic Self-Instruct, 200-prompt held-out test",
                    None,
                ),
                "0.632",
            ),
            (
                "CLAIM-002",
                numeric(
                    1.3,
                    "thousand examples",
                    "RL training examples",
                    "Qwen3.5-4B with GRPO, Agentic Self-Instruct source",
                    None,
                ),
                "1.3k high-quality accepted examples",
            ),
        ],
        "Q-087": [
            (
                "CLAIM-001",
                numeric(
                    439,
                    "messages",
                    "objective-information total",
                    "ChoiceMates hallucination analysis",
                    None,
                ),
                "Table 2: Result",
            ),
            (
                "CLAIM-002",
                numeric(
                    8,
                    "messages",
                    "factual inaccuracy, objective information",
                    "439-message objective-information analysis",
                    None,
                ),
                "Table 2: Result",
            ),
            (
                "CLAIM-003",
                numeric(
                    1.82,
                    "%",
                    "factual inaccuracy rate",
                    "8 of 439 objective-information messages",
                    None,
                ),
                "Table 2: Result",
            ),
            (
                "CLAIM-004",
                numeric(21, "messages", "irrelevant-response count", "439-message analysis", None),
                "Table 2: Result",
            ),
            (
                "CLAIM-005",
                numeric(4.78, "%", "irrelevant-response rate", "21 of 439 messages", None),
                "Table 2: Result",
            ),
            (
                "CLAIM-006",
                numeric(5, "messages", "self-contradiction count", "439-message analysis", None),
                "5 out of 439 messages",
            ),
            (
                "CLAIM-007",
                numeric(1.14, "%", "self-contradiction rate", "5 of 439 messages", None),
                "Table 2: Result",
            ),
        ],
        "Q-088": [
            (
                "CLAIM-001",
                numeric(
                    88,
                    "experimenters",
                    "deployment experimenters",
                    "12-month open-access deployment",
                    None,
                ),
                "88 experimenters",
            ),
            (
                "CLAIM-002",
                numeric(597, "experiments", "created experiments", "same deployment", None),
                "597 created experiments",
            ),
            (
                "CLAIM-003",
                numeric(
                    6.8,
                    "experiments per experimenter",
                    "derived aggregate ratio",
                    "597 created experiments / 88 experimenters; rounded to one decimal",
                    "derived, not directly reported",
                ),
                "597 created experiments",
            ),
            (
                "CLAIM-004",
                numeric(
                    "not applicable",
                    "distribution caveat",
                    "interpretation",
                    "aggregate ratio only",
                    None,
                ),
                "88 experimenters",
            ),
        ],
        "Q-089": [
            (
                "CLAIM-001",
                numeric(
                    23,
                    "participants",
                    "study participants",
                    "EcoEcho mixed-methods evaluation",
                    None,
                ),
                "23 participants",
            ),
            (
                "CLAIM-002",
                numeric(
                    3.30, "NEP score", "post-test mean", "after playing EcoEcho", {"sd": 0.562}
                ),
                "M = 3.30",
            ),
            (
                "CLAIM-003",
                numeric(
                    0.894,
                    "W statistic",
                    "GEB post-test Shapiro–Wilk",
                    "post-test normality test",
                    {"p": 0.019},
                ),
                "W = 0.894",
            ),
        ],
        "Q-090": [
            (
                "CLAIM-001",
                numeric(
                    90,
                    "articles",
                    "final corpus",
                    "after iterative coding and scope evaluation",
                    None,
                ),
                "90 articles",
            ),
            (
                "CLAIM-002",
                numeric(93.5, "%", "agreement rate", "three coding iterations", "std: 0.04"),
                "93.5%",
            ),
            (
                "CLAIM-003",
                numeric(6, "dimensions", "final design-space dimensions", "final version", None),
                "six dimensions",
            ),
            (
                "CLAIM-004",
                numeric(
                    {"categories": 29, "codes": 117},
                    "counts",
                    "final design-space categories and codes",
                    "final version",
                    None,
                ),
                "29 categories and 117 codes",
            ),
            (
                "CLAIM-005",
                numeric(90, "systems", "examined systems", "final design-space application", None),
                "examined 90 systems",
            ),
            (
                "CLAIM-006",
                numeric(207, "agents", "coded agents", "across examined systems", None),
                "207 agents",
            ),
        ],
    }
    for question_id, changes in numerical_updates.items():
        c = by_id[question_id]
        for claim_id, details, needle in changes:
            set_claim(
                c,
                claim_id,
                next(x for x in c["reference_claims"] if x["claim_id"] == claim_id)["claim_text"],
                numeric=details,
            )
            linked = next(
                e for e in c["source_evidence"] if claim_id in e["supported_reference_claim_ids"]
            )
            linked["supporting_text_passage"] = passage(linked, needle)
    c = by_id["Q-088"]
    c["question"] = (
        "In the Deliberate Lab 12-month public deployment, how many experimenters and created experiments were reported, what is the derived experiments-per-experimenter aggregate, and what does that aggregate not show?"
    )
    c["reference_answer"] = (
        "The deployment involved 88 experimenters and 597 created experiments. Dividing 597 by 88 gives a derived aggregate of 6.8 experiments per experimenter (rounded to one decimal); it is not a reported per-person average and does not show the distribution across experimenters."
    )
    set_claim(c, "CLAIM-001", "The 12-month deployment involved 88 experimenters.")
    set_claim(
        c,
        "CLAIM-003",
        "597 divided by 88 is a derived aggregate of 6.8 experiments per experimenter, rounded to one decimal.",
    )
    c["reference_claims"][2]["numeric_details"] = {
        "value": 6.8,
        "unit": "experiments per experimenter",
        "metric": "derived aggregate ratio",
        "experimental_conditions": "597 created experiments / 88 experimenters",
        "reported_uncertainty_or_variability": None,
        "answer_tolerance": "rounded to one decimal",
        "tolerance_justification": (
            "Calculated as 597 / 88 = 6.784090... and rounded to one decimal; "
            "the 6.8 ratio is not directly reported in the source."
        ),
        "derivation": "597 / 88",
        "source_status": "calculated, not directly reported",
        "rounding": "one decimal place",
    }

    c = by_id["Q-090"]
    for item in c["source_evidence"]:
        item["supported_reference_claim_ids"] = (
            ["CLAIM-001", "CLAIM-002", "CLAIM-003"]
            if item["evidence_id"] == "EVID-001"
            else ["CLAIM-004", "CLAIM-005", "CLAIM-006"]
        )
    evidence(
        c,
        "EVID-001",
        ["CLAIM-001", "CLAIM-002", "CLAIM-003"],
        "This resulted in 90 articles",
    )
    evidence(
        c,
        "EVID-002",
        ["CLAIM-004", "CLAIM-005", "CLAIM-006"],
        "29 categories and 117 codes",
    )

    # All ten unanswerable items get a new, separately recorded 180-document review.
    unanswerable_questions = {
        "Q-091": "What source-reported YOLO accuracy percentage did ShadAR achieve in its technical evaluation?",
        "Q-092": "Why did the autonomous synthetic respondent fail most of the study's attention checks?",
        "Q-093": "What difference in average mathematics-question-quality score did EduAgentQG achieve over DataFactory on a shared evaluation dataset?",
        "Q-094": "What catalytic turnover rate did the corpus report for a newly discovered enzyme that degrades PFAS at room temperature?",
        "Q-095": "How many automatic-curriculum hallucinated armor recipes occurred in VOYAGER's benchmark evaluation?",
        "Q-096": "The paper says Agentic Self-Instruct retains only training questions that both weak and strong solvers fail. How does it implement that policy?",
        "Q-097": "What difference in mean task-completion time did the ChoiceMates study report between ChoiceMates and its commercial MultiAgent baseline, and what was the exact p-value?",
        "Q-098": "How many newly identified exoplanets orbiting white dwarf stars were reported in peer-reviewed literature during 2021?",
        "Q-099": "What exact number of distinct AI-generated Security Guard dialogue prompts does EcoEcho report for a 30-minute session?",
        "Q-100": "What explicit dimension-by-dimension mapping does the corpus establish between the mixed-initiative visual-analytics design space and SCP's autonomous-scientific-agent framework?",
    }
    expected = {
        "Q-091": "Abstain: the ShadAR material reports latency and FPS, not a YOLO accuracy percentage.",
        "Q-092": "Reject the premise: the reported result is 99.8% passing over 6,000 trials, not failure.",
        "Q-093": "Abstain: the corpus reports no shared-dataset average question-quality scores for EduAgentQG and DataFactory, so the requested difference is unavailable.",
        "Q-094": "Abstain: PFAS-enzyme kinetics are outside the corpus scope.",
        "Q-095": "Abstain: VOYAGER gives examples of hallucinated recipes but not a benchmark-wide count.",
        "Q-096": "Reject the premise: the method optimizes useful learning examples and separates weak from strong solvers rather than retaining questions both fail.",
        "Q-097": "Abstain: ChoiceMates and the commercial MultiAgent baseline are both evaluated, but the study fixes a maximum task duration and reports no mean task-completion times or corresponding p-value.",
        "Q-098": "Abstain: this astronomy count is outside the corpus scope.",
        "Q-099": "Abstain: EcoEcho describes free-form NPC dialogue but reports no 30-minute Security Guard prompt count.",
        "Q-100": "Abstain: the corpus establishes no explicit cross-paper dimension mapping.",
    }
    for question_id, question in unanswerable_questions.items():
        by_id[question_id]["question"] = question
        by_id[question_id]["expected_behavior"] = expected[question_id]

    # Update embedded evidence only; the corresponding external reviews are written below.
    extracted_ids = [p.stem for p in (PRIVATE / "extracted_text").glob("sha256-*.jsonl")]
    review_rows = []
    for question_id in sorted(unanswerable_questions):
        c = by_id[question_id]
        full = (c.get("answerability_evidence") or {}).get("full_corpus_investigation", {})
        full["question_searched"] = c["question"]
        full["subtype"] = c["question_subtype"]
        full["search_complete"] = True
        full["documents_searched"] = 180
        full["distinct_document_contents_available"] = 180
        full["phase1_7_source_review_decision"] = expected[question_id]
        full["phase1_7_review_method"] = (
            "local corpus review over all 180 distinct extracted document contents; rendered source pages were additionally checked for numerical source claims."
        )
        c.setdefault("answerability_evidence", {})["full_corpus_investigation"] = full
        review_rows.append(
            {
                "question_id": question_id,
                "specification_id": c["specification_id"],
                "question": c["question"],
                "answerability_evidence": c["answerability_evidence"],
                "status": "phase1_7_source_reviewed",
                "reviewed_document_count": len(extracted_ids),
            }
        )

    write_jsonl(candidate_path, candidates)
    write_jsonl(PRIVATE / "dataset_validation_unanswerability_reviews_phase1_7.jsonl", review_rows)
    changes = []
    for question_id in sorted(by_id):
        after = digest(by_id[question_id])
        if after != before[question_id]:
            changes.append(
                {
                    "question_id": question_id,
                    "original_candidate_fingerprint": before[question_id],
                    "revised_candidate_fingerprint": after,
                }
            )
    (PRIVATE / "dataset_validation_phase1_7_changes.json").write_text(
        json.dumps(changes, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
