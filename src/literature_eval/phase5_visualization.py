"""Phase 5.7: reproduce report-ready PNG/PDF figures from pinned analysis data."""

from __future__ import annotations

import argparse
import io
import json

import matplotlib
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from literature_eval.artifact_integrity import VerifiedArtifact, restore_artifact
from literature_eval.phase5_evidence import digest
from literature_eval.phase5_final_analysis import (
    EXPERIMENTS,
    METRICS,
    OUTPUT,
    STRATEGIES,
    build_analysis,
    serialized_outputs,
)
from literature_eval.system_analysis import ROOT, ROUTES, require

LABELS = {
    "context_precision_with_reference": "Context precision",
    "context_recall": "Context recall",
    "faithfulness": "Faithfulness",
    "answer_relevancy": "Answer relevancy",
    "factual_correctness": "Factual correctness",
}
ROLES = ("primary", "secondary")
COLORS = ("#245B91", "#168477")
TYPES = ("conceptual", "paper_specific", "comparative", "multi_hop", "numerical_technical")
DIFFICULTIES = ("easy", "medium", "hard")
FIGURES = (
    "01_overall_metrics",
    "02_metric_distributions",
    "03_subgroup_heatmaps",
    "04_recall_correctness",
    "05_metric_correlations",
    "06_judge_agreement",
    "07_observed_latency",
    "08_expected_source_robustness",
    "09_wording_consistency",
    "10_failure_diagnostics",
)


def figure(width=9, height=5):
    fig = Figure(figsize=(width, height), layout="constrained")
    FigureCanvasAgg(fig)
    return fig


def overall_metrics(data):
    fig = figure()
    ax = fig.subplots()
    positions = np.arange(len(METRICS))
    for role, color, offset in zip(ROLES, COLORS, (-0.19, 0.19), strict=True):
        lookup = {r["metric"]: r for r in data["overall"] if r["judge_role"] == role}
        means = [lookup[m]["mean"] for m in METRICS]
        low = [
            v - lookup[m]["bootstrap_mean_95"]["lower"] for m, v in zip(METRICS, means, strict=True)
        ]
        high = [
            lookup[m]["bootstrap_mean_95"]["upper"] - v for m, v in zip(METRICS, means, strict=True)
        ]
        bars = ax.bar(
            positions + offset,
            means,
            width=0.36,
            label=role.title(),
            color=color,
            yerr=[low, high],
            capsize=3,
        )
        ax.bar_label(bars, fmt="%.2f", padding=4, fontsize=8)
    ax.set_xticks(positions, [LABELS[m] for m in METRICS], rotation=15, ha="right")
    ax.set_ylim(min(0, ax.get_ylim()[0]), 1.08)
    ax.set_ylabel("Mean metric score")
    ax.set_title(
        "Ragas metrics — 90 answerable questions per judge\n"
        "Bars: mean; whiskers: exploratory conditional bootstrap interval"
    )
    ax.legend(loc="upper left", ncols=2)
    return fig


def distributions(data):
    fig = figure(10, 7)
    axes = fig.subplots(2, 1, sharex=True)
    for ax, role, color in zip(axes, ROLES, COLORS, strict=True):
        values = [data["score_distributions"][role][m] for m in METRICS]
        boxes = ax.boxplot(values, patch_artist=True, showmeans=True)
        for patch in boxes["boxes"]:
            patch.set_facecolor(color)
            patch.set_alpha(0.55)
        ax.set_ylabel(f"{role.title()} score")
        ax.set_xticks(
            range(1, len(METRICS) + 1), [LABELS[m] for m in METRICS], rotation=15, ha="right"
        )
        ax.axhline(0, color="0.7", linewidth=0.7)
    fig.suptitle("Score distributions — answerable baseline (n=90 per metric)")
    return fig


def subgroup_heatmaps(data):
    fig = figure(12, 8)
    axes = fig.subplots(2, 2)
    for row_index, role in enumerate(ROLES):
        for col_index, (group, field, labels) in enumerate(
            (
                ("question_type", "question_type", TYPES),
                ("difficulty", "difficulty", DIFFICULTIES),
            )
        ):
            ax = axes[row_index, col_index]
            lookup = {
                (r[field], r["metric"]): r
                for r in data["subgroups"]
                if r["judge_role"] == role and r["grouping"] == group
            }
            matrix = np.array(
                [[lookup[label, metric]["mean"] for metric in METRICS] for label in labels]
            )
            image = ax.imshow(
                matrix, vmin=min(0, float(matrix.min())), vmax=1, cmap="viridis", aspect="auto"
            )
            for i, label in enumerate(labels):
                for j, metric in enumerate(METRICS):
                    value = matrix[i, j]
                    n = lookup[label, metric]["observed_count"]
                    ax.text(
                        j,
                        i,
                        f"{value:.2f}\nn={n}",
                        ha="center",
                        va="center",
                        color="black" if value > 0.6 else "white",
                        fontsize=8,
                    )
            ax.set_xticks(
                range(len(METRICS)),
                [LABELS[m] for m in METRICS],
                rotation=30,
                ha="right",
                fontsize=8,
            )
            ax.set_yticks(range(len(labels)), [label.replace("_", " ") for label in labels])
            ax.set_title(f"{role.title()} — {group.replace('_', ' ')}")
            fig.colorbar(image, ax=ax, shrink=0.7, label="Mean score")
    fig.suptitle("Answerable subgroup means and sample sizes — descriptive only")
    return fig


def recall_correctness(data):
    fig = figure(10, 4.8)
    axes = fig.subplots(1, 2)
    for ax, role, color in zip(axes, ROLES, COLORS, strict=True):
        s = data["score_distributions"][role]
        ax.scatter(
            s["context_recall"],
            s["factual_correctness"],
            alpha=0.45,
            s=23,
            color=color,
            edgecolors="none",
        )
        ax.set(
            xlabel="Context recall",
            ylabel="Factual correctness",
            xlim=(-0.03, 1.03),
            ylim=(-0.03, 1.03),
        )
        ax.set_title(f"{role.title()} — n=90")
    fig.suptitle("Retrieved evidence and answer correctness — observational association")
    return fig


def correlations(data):
    fig = figure(11, 5.5)
    axes = fig.subplots(1, 2)
    for ax, role in zip(axes, ROLES, strict=True):
        s = data["score_distributions"][role]
        matrix = np.corrcoef([s[m] for m in METRICS])
        image = ax.imshow(matrix, vmin=-1, vmax=1, cmap="coolwarm")
        for i in range(len(METRICS)):
            for j in range(len(METRICS)):
                value = matrix[i, j]
                ax.text(
                    j,
                    i,
                    f"{value:.2f}" if np.isfinite(value) else "NA",
                    ha="center",
                    va="center",
                    fontsize=8,
                    color="white" if abs(value) > 0.7 else "black",
                )
        ax.set_xticks(
            range(len(METRICS)), [LABELS[m] for m in METRICS], rotation=35, ha="right", fontsize=8
        )
        ax.set_yticks(range(len(METRICS)), [LABELS[m] for m in METRICS], fontsize=8)
        ax.set_title(role.title())
        fig.colorbar(image, ax=ax, shrink=0.7)
    fig.suptitle("Within-judge Pearson correlations — 90 answerable questions")
    return fig


def judge_agreement(data):
    fig = figure(12, 7)
    axes = fig.subplots(2, 3).ravel()
    lookup = {r["metric"]: r for r in data["agreement"]}
    for ax, metric in zip(axes[:5], METRICS, strict=True):
        pairs = [r for r in data["judge_pairs"] if r["metric"] == metric]
        a = [r["primary"] for r in pairs]
        b = [r["secondary"] for r in pairs]
        lo = min(0, min(a), min(b)) - 0.03
        ax.plot([lo, 1.03], [lo, 1.03], linestyle="--", color="0.6", linewidth=1)
        ax.scatter(a, b, alpha=0.45, s=22, color=COLORS[0], edgecolors="none")
        ax.set(xlabel="Primary", ylabel="Secondary", xlim=(lo, 1.03), ylim=(lo, 1.03))
        ax.set_title(f"{LABELS[metric]}\nMAE={lookup[metric]['absolute_difference']['mean']:.3f}")
    axes[-1].axis("off")
    axes[-1].text(
        0.05,
        0.7,
        "Each panel: 90 matched questions.\n"
        "Diagonal: identical scores.\n"
        "Correlation is not agreement or validity.",
        transform=axes[-1].transAxes,
        va="top",
    )
    fig.suptitle("Matched judge scores — corrected Answer Relevancy")
    return fig


def observed_latency(data):
    fig = figure(11, 7)
    axes = fig.subplots(2, 1, sharex=True)
    order = ("baseline", *EXPERIMENTS)
    for ax, route, color in zip(axes, ROUTES, COLORS, strict=True):
        values = [data["latency"][route][name] for name in order]
        boxes = ax.boxplot(values, patch_artist=True, showmeans=True)
        for patch in boxes["boxes"]:
            patch.set_facecolor(color)
            patch.set_alpha(0.55)
        ax.set_ylabel(f"{route.title()} (seconds)")
        ax.set_xticks(
            range(1, len(order) + 1),
            [
                f"{name.replace('_', ' ')}\nn={len(v)}"
                for name, v in zip(order, values, strict=True)
            ],
        )
    fig.suptitle("Observed endpoint latency — historical timings, not a load benchmark")
    return fig


def source_robustness(data):
    fig = figure(11, 7)
    axes = fig.subplots(2, 1)
    experiments = (
        ("paraphrase", "paraphrase-01", "Paraphrase"),
        ("multilingual", "finnish-01", "Finnish"),
        ("multilingual", "persian-01", "Persian"),
        ("source_explicit", "source-explicit-01", "Source named"),
    )
    for ax, route in zip(axes, ROUTES, strict=True):
        labels, before, after = [], [], []
        for experiment, trial, label in experiments:
            r = data["robustness"][experiment]["routes"][route]["trials"][trial]
            baseline, variant = r["baseline_source"], r["variant_source"]
            labels.append(f"{label}\nn={baseline['eligible']}")
            before.append(baseline["any_hit_rate"])
            after.append(variant["any_hit_rate"])
        x = np.arange(len(labels))
        a = ax.bar(x - 0.19, before, 0.36, color=COLORS[0], label="Matched baseline")
        b = ax.bar(x + 0.19, after, 0.36, color=COLORS[1], label="Variant")
        ax.bar_label(a, fmt="%.2f", fontsize=8)
        ax.bar_label(b, fmt="%.2f", fontsize=8)
        ax.set_xticks(x, labels)
        ax.set_ylim(0, 1.16)
        ax.set_ylabel("Any expected-source hit rate")
        ax.set_title(route.title())
        ax.legend(ncols=2, loc="upper left")
    fig.suptitle("Robustness — matched answerable cohorts, source identifiers only")
    return fig


def wording_consistency(data):
    fig = figure(8.5, 5)
    ax = fig.subplots()
    labels = ["Answer token Jaccard", "Context text Jaccard", "Source ID Jaccard"]
    metrics = ["answer_token_jaccard", "context_text_jaccard", "source_identifier_jaccard"]
    x = np.arange(len(metrics))
    for experiment, offset, color in zip(
        ("consistency", "paraphrase"), (-0.19, 0.19), COLORS, strict=True
    ):
        pooled = data["robustness"][experiment]["routes"]["generation"]["pooled_pair_descriptive"]
        bars = ax.bar(
            x + offset,
            [pooled[m]["mean"] for m in metrics],
            width=0.36,
            label=f"{experiment.title()} ({pooled[metrics[0]]['comparable']} pairs)",
            color=color,
        )
        ax.bar_label(bars, fmt="%.2f", padding=3)
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 1.18)
    ax.set_ylabel("Mean lexical/set similarity")
    ax.legend(loc="upper left", ncols=2)
    ax.set_title(
        "Same-wording repeats vs paraphrases\n"
        "Generation endpoint; repeated pairs are not independent samples"
    )
    return fig


def failure_diagnostics(data):
    fig = figure(11, 7)
    axes = fig.subplots(2, 2)
    ax = axes[0, 0]
    statuses = data["functionality_status"]
    bars = ax.bar(list(statuses), list(statuses.values()), color=COLORS[0])
    ax.bar_label(bars, padding=3)
    ax.set(title="Functionality: 24 endpoint cases", xlabel="HTTP status", ylabel="Cases")
    ax.set_ylim(0, max(statuses.values()) * 1.2)
    ax = axes[0, 1]
    numeric = data["numerical_diagnostic"]
    labels = ("all_fields_matched", "some_fields_matched", "no_fields_matched")
    bars = ax.bar(["All", "Some", "None"], [numeric[k] for k in labels], color=COLORS[1])
    ax.bar_label(bars, padding=3)
    ax.set(title="Numerical field diagnostic (n=10)", ylabel="Questions", ylim=(0, 5))
    ax = axes[1, 0]
    bare = data["bare_answerable_abstentions"]
    bars = ax.bar(["Bare abstention", "Other response"], [bare, 90 - bare], color=COLORS)
    ax.bar_label(bars, padding=3)
    ax.set(title="Answerable baseline (n=90)", ylabel="Questions", ylim=(0, 90))
    ax = axes[1, 1]
    values = [data["retrievability"]["strategies"][s]["any_hits"] for s in STRATEGIES]
    bars = ax.bar(["Filename/title", "Metadata", "Topic"], values, color=COLORS[0])
    ax.bar_label(bars, padding=3)
    ax.set(title="Expected-paper retrieval probes", ylabel="Hits of 40", ylim=(0, 45))
    fig.suptitle("Separate observed diagnostic denominators — no pooled failure rate")
    return fig


RENDERERS = (
    overall_metrics,
    distributions,
    subgroup_heatmaps,
    recall_correctness,
    correlations,
    judge_agreement,
    observed_latency,
    source_robustness,
    wording_consistency,
    failure_diagnostics,
)


def verify_figures(directory, chart_pin):
    path = directory / "figure_manifest.json"
    require(path.is_file() and not path.is_symlink(), "Missing or unsafe figure manifest")
    manifest = json.loads(path.read_bytes())
    require(manifest["chart_data_sha256"] == chart_pin, "Figure chart data changed")
    expected = {f"{name}.{suffix}" for name in FIGURES for suffix in ("png", "pdf")}
    entries = manifest["artifacts"]
    require(
        len(entries) == len(expected) and {a["file"] for a in entries} == expected,
        "Figure manifest scope mismatch",
    )
    for item in entries:
        target = directory / item["file"]
        require(target.is_file() and not target.is_symlink(), f"Missing figure: {target.name}")
        data = target.read_bytes()
        require(
            len(data) == item["bytes"] and digest(data) == item["sha256"],
            f"Figure changed: {target.name}",
        )
        signature = b"%PDF-" if target.suffix == ".pdf" else b"\x89PNG\r\n\x1a\n"
        require(data.startswith(signature), f"Invalid figure file: {target.name}")
    return manifest


def render_figures(root, charts, chart_pin):
    directory = root / OUTPUT / "figures"
    require(
        not any(p.is_symlink() for p in (directory, *directory.parents)),
        "Unsafe figure output ancestry",
    )
    if (directory / "figure_manifest.json").exists():
        return verify_figures(directory, chart_pin)
    output = {}
    with matplotlib.rc_context(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.dpi": 120,
            "savefig.facecolor": "white",
        }
    ):
        for name, renderer in zip(FIGURES, RENDERERS, strict=True):
            fig = renderer(charts)
            for suffix in ("png", "pdf"):
                stream = io.BytesIO()
                metadata = (
                    {
                        "Creator": "LiteratureExplorer evaluation",
                        "CreationDate": None,
                        "ModDate": None,
                    }
                    if suffix == "pdf"
                    else {"Software": "LiteratureExplorer evaluation"}
                )
                fig.savefig(stream, format=suffix, dpi=220, metadata=metadata)
                output[f"{name}.{suffix}"] = stream.getvalue()
            fig.clear()
    manifest = {
        "chart_data_sha256": chart_pin,
        "matplotlib_version": matplotlib.__version__,
        "numpy_version": np.__version__,
        "rendering_note": "Binary figures are environment-dependent; hashes attest this local rendering.",
        "artifacts": [
            {"file": name, "bytes": len(data), "sha256": digest(data)}
            for name, data in sorted(output.items())
        ],
    }
    output["figure_manifest.json"] = (
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    artifacts = [
        VerifiedArtifact(name, data, digest(data), "Phase 5.7 rendering", "phase5.7", False)
        for name, data in output.items()
    ]
    for artifact in artifacts:
        restore_artifact(artifact, directory, verify_only=True)
    for artifact in artifacts:
        restore_artifact(artifact, directory)
    return verify_figures(directory, chart_pin)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    analysis = build_analysis()
    charts = analysis[3]
    chart_pin = digest(serialized_outputs(analysis)["phase5_chart_data.json"])
    directory = ROOT / OUTPUT / "figures"
    manifest = (
        verify_figures(directory, chart_pin)
        if args.verify_only
        else render_figures(ROOT, charts, chart_pin)
    )
    print(
        json.dumps(
            {
                "status": "phase5_figures_verified",
                "figure_files": len(manifest["artifacts"]),
                "chart_data_sha256": chart_pin,
                "output": str(directory),
                "new_requests": 0,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
