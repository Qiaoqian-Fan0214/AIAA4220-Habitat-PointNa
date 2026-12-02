#!/usr/bin/env python3
"""Generate publication-grade 4-panel stress-test and sensor-frontier figure for KPB v2.0."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
STRESS_JSON = ROOT / "results_v3" / "stress" / "stress_and_frontier_summary.json"
PRIMARY_JSON = ROOT / "results_v3" / "analysis_primary_150" / "summary.json"
OUT_PNG = ROOT / "results_v3" / "stress" / "stress_and_frontier_plot.png"
OUT_PDF = ROOT / "results_v3" / "stress" / "stress_and_frontier_plot.pdf"

COLORS = {
    "baseline": "#6B7280",       # slate gray
    "recovery": "#E07A5F",       # warm coral
    "kpb_v2": "#1D4ED8",         # royal blue (hero)
    "oracle": "#0F766E",         # deep teal
    "reactive_depth": "#B91C1C", # crimson
    "kpb_depth": "#7C3AED",      # violet
}


def load_data():
    stress_rows = json.loads(STRESS_JSON.read_text())
    stress = {(r["condition"], r["method"]): r for r in stress_rows}

    primary_summary = json.loads(PRIMARY_JSON.read_text())["summary"]
    primary = {
        r["method"]: r
        for r in primary_summary
        if r["group_type"] == "pooled"
    }
    return stress, primary


def style_axes(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", linestyle="--", linewidth=0.6, alpha=0.35, zorder=0)
    ax.set_axisbelow(True)


def main():
    stress, primary = load_data()

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.5,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.labelsize": 9.5,
        "legend.fontsize": 8.5,
        "figure.dpi": 220,
    })

    fig, axes = plt.subplots(2, 2, figsize=(13.2, 9.2), constrained_layout=False)
    fig.subplots_adjust(left=0.065, right=0.965, top=0.90, bottom=0.08, wspace=0.25, hspace=0.34)

    fig.suptitle(
        "Kinesthetic Pledge-Bug (KPB v2.0): Robustness Stress Tests & Sensor-Modality Frontier (Primary Test, n = 150)",
        fontsize=13,
        fontweight="bold",
        y=0.965,
    )

    # -------------------------------------------------------------------------
    # Panel A: Contact Physics — Sliding vs. Strict Non-Sliding
    # -------------------------------------------------------------------------
    ax = axes[0, 0]
    style_axes(ax)
    methods_a = ["baseline", "recovery", "kpb_v2", "oracle"]
    labels_a = ["Baseline", "Recovery\n(turn90_walk8)", "KPB v2.0\n(Ours)", "Oracle\n(NavMesh)"]
    std_keys = {"baseline": "baseline", "recovery": "recovery", "kpb_v2": "kpb", "oracle": "oracle"}

    spl_slide = [primary[std_keys[m]]["spl_mean"] for m in methods_a]
    succ_slide = [primary[std_keys[m]]["success_mean"] * 100 for m in methods_a]
    spl_noslide = [stress[("allow_sliding_false", m)]["spl_mean"] for m in methods_a]
    succ_noslide = [stress[("allow_sliding_false", m)]["success_mean"] * 100 for m in methods_a]

    x = np.arange(len(methods_a))
    w = 0.36
    b1 = ax.bar(
        x - w / 2, spl_slide, w,
        color=[COLORS[m] for m in methods_a], alpha=0.45, edgecolor="#1F2937", linewidth=0.8,
        label="Standard (allow_sliding=True)", zorder=3
    )
    b2 = ax.bar(
        x + w / 2, spl_noslide, w,
        color=[COLORS[m] for m in methods_a], alpha=0.95, edgecolor="#111827", linewidth=0.9,
        hatch="//", label="Strict Non-Sliding (allow_sliding=False)", zorder=3
    )

    for bar, s_val, pct in zip(b1, spl_slide, succ_slide):
        ax.text(bar.get_x() + bar.get_width() / 2, s_val + 0.015, f"{s_val:.2f}\n({pct:.0f}%)",
                ha="center", va="bottom", fontsize=7.6, color="#374151")
    for bar, s_val, pct in zip(b2, spl_noslide, succ_noslide):
        ax.text(bar.get_x() + bar.get_width() / 2, s_val + 0.015, f"{s_val:.2f}\n({pct:.0f}%)",
                ha="center", va="bottom", fontsize=7.6, fontweight="bold", color="#111827")

    # Highlight delta bracket on non-sliding (clean white space above Recovery hatched bar)
    ax.annotate(
        "+0.302 SPL\n(+21.3 pp vs Rec)",
        xy=(2 + w / 2, spl_noslide[2] - 0.01),
        xytext=(1.18, 0.67),
        ha="center", fontsize=8.0, fontweight="bold", color=COLORS["kpb_v2"],
        arrowprops=dict(arrowstyle="->", color=COLORS["kpb_v2"], lw=1.3, connectionstyle="arc3,rad=-0.12"),
        bbox=dict(boxstyle="round,pad=0.25", fc="#EFF6FF", ec=COLORS["kpb_v2"], lw=0.9),
        zorder=6,
    )

    ax.set_xticks(x)
    ax.set_xticklabels(labels_a)
    ax.set_ylim(0, 1.18)
    ax.set_ylabel("Mean SPL  (Success % in parentheses)")
    ax.set_title("A. Contact Physics: Sliding vs. Strict Non-Sliding")
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92)

    # -------------------------------------------------------------------------
    # Panel B: Zero-Retune Kinematics Transfer
    # -------------------------------------------------------------------------
    ax = axes[0, 1]
    style_axes(ax)
    kin_labels = ["Fine Step\n(0.15m, 15°)", "Standard\n(0.25m, 10°)", "Coarse Step\n(0.35m, 30°)"]
    xk = np.arange(len(kin_labels))

    def kin_series(m):
        return [
            stress[("kinematics_s15_t15", m)]["spl_mean"],
            primary[std_keys[m]]["spl_mean"],
            stress[("kinematics_s35_t30", m)]["spl_mean"],
        ]

    def kin_succ(m):
        return [
            stress[("kinematics_s15_t15", m)]["success_mean"] * 100,
            primary[std_keys[m]]["success_mean"] * 100,
            stress[("kinematics_s35_t30", m)]["success_mean"] * 100,
        ]

    def kin_col(m):
        return [
            stress[("kinematics_s15_t15", m)]["collisions_mean"],
            primary[std_keys[m]]["collisions_mean"],
            stress[("kinematics_s35_t30", m)]["collisions_mean"],
        ]

    wk = 0.25
    for idx, (m, lbl) in enumerate([("baseline", "Baseline"), ("recovery", "Recovery"), ("kpb_v2", "KPB v2.0 (Dimensionless)")]):
        vals = kin_series(m)
        succs = kin_succ(m)
        cols = kin_col(m)
        bars = ax.bar(
            xk + (idx - 1) * wk, vals, wk,
            color=COLORS[m], edgecolor="#111827", linewidth=0.8, label=lbl, zorder=3
        )
        for j, (bar, v, p, c) in enumerate(zip(bars, vals, succs, cols)):
            fw = "bold" if m == "kpb_v2" else "normal"
            col_txt = f"{v:.3f}\n{p:.0f}%" if m != "kpb_v2" else f"{v:.3f}\n{p:.1f}%\n({c:.1f}c)"
            ax.text(
                bar.get_x() + bar.get_width() / 2, v + 0.012, col_txt,
                ha="center", va="bottom", fontsize=7.3, fontweight=fw,
                color=COLORS["kpb_v2"] if m == "kpb_v2" else "#374151",
            )

    ax.set_xticks(xk)
    ax.set_xticklabels(kin_labels)
    ax.set_ylim(0.45, 1.13)
    ax.set_ylabel("Mean SPL  (Success %; KPB shows avg collisions)")
    ax.set_title("B. Zero-Retune Kinematics Transfer (No Parameter Tuning)")
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.92)

    # -------------------------------------------------------------------------
    # Panel C: GPS/Compass Noise Robustness (SPL + Collisions)
    # -------------------------------------------------------------------------
    ax = axes[1, 0]
    style_axes(ax)
    noise_labels = ["Clean\n(0, 0°)", "Low\n(1cm, 0.5°)", "Medium\n(2cm, 1.0°)", "High\n(5cm, 2.0°)"]
    xn = np.arange(len(noise_labels))
    noise_conds = [None, "noise_1cm_0.5deg", "noise_2cm_1.0deg", "noise_5cm_2.0deg"]

    def noise_metric(m, key):
        out = []
        for cond in noise_conds:
            if cond is None:
                out.append(primary[std_keys[m]][key])
            else:
                out.append(stress[(cond, m)][key])
        return out

    ax2 = ax.twinx()
    ax2.spines["top"].set_visible(False)

    for m, lbl, marker in [("baseline", "Baseline", "s"), ("recovery", "Recovery", "^"), ("kpb_v2", "KPB v2.0 (Ours)", "o")]:
        spl_v = noise_metric(m, "spl_mean")
        col_v = noise_metric(m, "collisions_mean")
        lw = 2.6 if m == "kpb_v2" else 1.8
        ax.plot(xn, spl_v, color=COLORS[m], marker=marker, linewidth=lw, markersize=6.5, label=f"{lbl} — SPL (solid)", zorder=4)
        ax2.plot(xn, col_v, color=COLORS[m], marker=marker, linestyle="--", linewidth=1.6, markersize=5.0, alpha=0.75, zorder=3)

    # Direct end-point annotations (placed in clear white space)
    ax.annotate("KPB: 0.700 SPL\n(84.7% succ)", xy=(3, 0.6998), xytext=(2.20, 0.845),
                fontsize=7.8, fontweight="bold", color=COLORS["kpb_v2"],
                arrowprops=dict(arrowstyle="->", color=COLORS["kpb_v2"], lw=1.1),
                bbox=dict(boxstyle="round,pad=0.2", fc="#EFF6FF", ec=COLORS["kpb_v2"], lw=0.8),
                zorder=6)
    ax2.annotate("Recovery: 124.8 col\n(stall trigger blinded!)", xy=(3, 124.79), xytext=(1.32, 146),
                 fontsize=7.6, fontweight="bold", color=COLORS["recovery"],
                 arrowprops=dict(arrowstyle="->", color=COLORS["recovery"], lw=1.1),
                 bbox=dict(boxstyle="round,pad=0.2", fc="#FFF7ED", ec=COLORS["recovery"], lw=0.8),
                 zorder=6)
    ax2.annotate("KPB: 11.9 col\n(-90.5% vs Rec)", xy=(3, 11.87), xytext=(1.62, 26),
                 fontsize=7.8, fontweight="bold", color=COLORS["kpb_v2"],
                 arrowprops=dict(arrowstyle="->", color=COLORS["kpb_v2"], lw=1.1),
                 bbox=dict(boxstyle="round,pad=0.2", fc="#EFF6FF", ec=COLORS["kpb_v2"], lw=0.8),
                 zorder=6)

    ax.set_xticks(xn)
    ax.set_xticklabels(noise_labels)
    ax.set_ylim(0.55, 0.99)
    ax2.set_ylim(0, 168)
    ax.set_ylabel("Mean SPL (Solid Lines)")
    ax2.set_ylabel("Mean Collisions / Ep (Dashed Lines)", color="#4B5563")
    ax.set_title("C. GPS/Compass Noise Robustness (Zero Noise-Tuning)")
    ax.legend(loc="center left", bbox_to_anchor=(0.01, 0.54), frameon=True, facecolor="white", framealpha=0.94, fontsize=7.8)

    # -------------------------------------------------------------------------
    # Panel D: Sensor-Modality Pareto Frontier ("Topology Beats Bandwidth")
    # -------------------------------------------------------------------------
    ax = axes[1, 1]
    style_axes(ax)

    points = [
        ("Baseline (2 floats)", primary["baseline"]["collisions_mean"], primary["baseline"]["spl_mean"],
         primary["baseline"]["success_mean"] * 100, COLORS["baseline"], "s", (66, 0.708)),
        ("ReactiveDepth (65,536 depth floats)", stress[("depth_frontier", "reactive_depth")]["collisions_mean"],
         stress[("depth_frontier", "reactive_depth")]["spl_mean"],
         stress[("depth_frontier", "reactive_depth")]["success_mean"] * 100, COLORS["reactive_depth"], "X", (8, 0.562)),
        ("Recovery (2 floats)", primary["recovery"]["collisions_mean"], primary["recovery"]["spl_mean"],
         primary["recovery"]["success_mean"] * 100, COLORS["recovery"], "^", (36, 0.790)),
        ("KPB-Depth (65,536 depth + KPB)", stress[("depth_frontier", "kpb_depth")]["collisions_mean"],
         stress[("depth_frontier", "kpb_depth")]["spl_mean"],
         stress[("depth_frontier", "kpb_depth")]["success_mean"] * 100, COLORS["kpb_depth"], "D", (46, 0.865)),
        ("KPB v2.0 (Ours — 2 floats ONLY)", primary["kpb"]["collisions_mean"], primary["kpb"]["spl_mean"],
         primary["kpb"]["success_mean"] * 100, COLORS["kpb_v2"], "o", (42, 0.942)),
        ("Oracle (Full 3D NavMesh)", primary["oracle"]["collisions_mean"], primary["oracle"]["spl_mean"],
         primary["oracle"]["success_mean"] * 100, COLORS["oracle"], "*", (26, 1.022)),
    ]

    # Plot Pareto frontier line (Oracle -> KPB v2.0)
    ax.plot(
        [primary["oracle"]["collisions_mean"], stress[("depth_frontier", "kpb_depth")]["collisions_mean"], primary["kpb"]["collisions_mean"]],
        [primary["oracle"]["spl_mean"], stress[("depth_frontier", "kpb_depth")]["spl_mean"], primary["kpb"]["spl_mean"]],
        linestyle=":", color="#94A3B8", linewidth=1.2, zorder=2
    )

    for label, col, spl, succ, color, marker, (tx, ty) in points:
        sz = 175 if "KPB v2" in label or "Oracle" in label else 110
        ax.scatter([col], [spl], s=sz, c=color, marker=marker, edgecolors="#111827", linewidths=0.9, zorder=5)
        fw = "bold" if "KPB v2" in label else "normal"
        ax.annotate(
            f"{label}\nSPL={spl:.3f} | {succ:.1f}% | {col:.1f} col",
            xy=(col, spl), xytext=(tx, ty),
            fontsize=7.6, fontweight=fw, color=color if "KPB" in label or "Reactive" in label else "#1F2937",
            arrowprops=dict(arrowstyle="->", color=color, lw=1.05, shrinkA=2, shrinkB=6),
            bbox=dict(boxstyle="round,pad=0.24", fc="white", ec=color, lw=0.85, alpha=0.95),
            zorder=6,
        )

    ax.set_xlim(-8, 150)
    ax.set_ylim(0.51, 1.095)
    ax.set_xlabel("Mean Collisions per Episode  (Lower is Better ←)")
    ax.set_ylabel("Mean SPL  (Higher is Better ↑)")
    ax.set_title("D. Sensor-Modality Frontier: Topology Beats Sensory Bandwidth")
    ax.grid(axis="x", linestyle="--", linewidth=0.6, alpha=0.35, zorder=0)

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PNG, dpi=220)
    fig.savefig(OUT_PDF)
    plt.close(fig)
    print(f"Saved: {OUT_PNG}")
    print(f"Saved: {OUT_PDF}")


if __name__ == "__main__":
    main()
