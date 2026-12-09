#!/usr/bin/env python3
"""Generate all five 300-DPI report figures from canonical repository artifacts.

Self-contained and zero hardcoded paths; run from repository root:
    python3 scripts/make_report_figures.py

Outputs:
    results/report_figures/fig1_baseline.png
    results/report_figures/fig2_method.png
    results/report_figures/fig3_primary.png
    results/report_figures/fig4_mechanism.png
    results/report_figures/fig5_cases.png
    results/report_figures/report_figure_stats.json
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import random
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
OUT = RES / "report_figures"
OUT.mkdir(parents=True, exist_ok=True)

NAVY = "#123D73"
INK = "#172538"
GRAY = "#4A5665"
MUTED = "#677181"
KPB = "#14509A"
KPB_LIGHT = "#5B8FD6"
REACT = "#A75336"
GOLD = "#B47B20"
ORACLE = "#2F7D6D"

STATE_COLORS = {
    "navigate": "#14509A",
    "cone_probe": "#D08A1E",
    "boundary_follow": "#7A3E9D",
    "stopped": "#14509A",
}

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 8.5,
    "axes.edgecolor": "#8C98A8",
    "axes.linewidth": 0.75,
    "axes.labelcolor": INK,
    "axes.titlecolor": INK,
    "axes.titlesize": 9.2,
    "axes.titleweight": "bold",
    "axes.labelsize": 8.5,
    "xtick.color": GRAY,
    "ytick.color": GRAY,
    "xtick.labelsize": 8.0,
    "ytick.labelsize": 8.0,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "legend.frameon": False,
    "legend.fontsize": 7.8,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.03,
})


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load_trace(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def castle_map(ep: str):
    m = np.load(RES / "case_studies" / "maps" / f"castle_{ep}.npz")
    return m["grid"], m["lower"], m["upper"]


def castle_trace(ep: str, method: str) -> dict:
    return load_trace(RES / "case_studies" / "traces" / method / f"castle_{ep}.json.gz")


def apt_map(ep: str):
    m = np.load(RES / "unseen_cases" / "maps" / f"apartment_{ep}.npz")
    return m["grid"], m["lower"], m["upper"]


def apt_trace(ep: str, method: str) -> dict:
    return load_trace(RES / "unseen_cases" / "traces" / method / f"apartment_{ep}.json.gz")


def xz(trace: dict):
    pts = [trace["steps"][0]["position_before"]] + [s["position"] for s in trace["steps"]]
    arr = np.array(pts, dtype=float)
    return arr[:, 0], arr[:, 2]


def map_rgb(grid, free=(255, 255, 255), wall=(214, 221, 230), border=(150, 160, 174)):
    rgb = np.zeros(grid.shape + (3,), dtype=np.uint8)
    rgb[:] = wall
    rgb[grid == 1] = free
    rgb[grid == 2] = border
    return rgb


def goal_vec(pg):
    r, th = pg
    return np.array([r * math.cos(th), r * math.sin(th)])


def forward_steps(trace: dict):
    out = []
    st = trace["steps"]
    for i in range(len(st) - 1):
        if st[i]["action"] != 1:
            continue
        d = goal_vec(st[i]["pointgoal"]) - goal_vec(st[i + 1]["pointgoal"])
        dp = np.array(st[i]["position"]) - np.array(st[i]["position_before"])
        true_horiz = float(np.hypot(dp[0], dp[2]))
        out.append((d[0], d[1], bool(st[i]["collided"]), true_horiz))
    return out


def draw_map(ax, grid, lo, hi):
    ax.imshow(map_rgb(grid), origin="lower", extent=(lo[0], hi[0], lo[2], hi[2]), interpolation="nearest", zorder=0)


def state_segments(trace):
    x, z = xz(trace)
    states = [s["diagnostics"].get("state", "navigate") for s in trace["steps"]]
    segs, cols = [], []
    for i, st in enumerate(states):
        if abs(x[i + 1] - x[i]) + abs(z[i + 1] - z[i]) < 1e-6:
            continue
        segs.append([(x[i], z[i]), (x[i + 1], z[i + 1])])
        cols.append(STATE_COLORS.get(st, KPB))
    return segs, cols


def crop_box(ax, xs, zs, pad=0.85, aspect=None):
    x0, x1, z0, z1 = min(xs) - pad, max(xs) + pad, min(zs) - pad, max(zs) + pad
    if aspect:
        w, h = x1 - x0, z1 - z0
        if w / h < aspect:
            extra = (aspect * h - w) / 2.0
            x0 -= extra
            x1 += extra
        else:
            extra = (w / aspect - h) / 2.0
            z0 -= extra
            z1 += extra
    ax.set_xlim(x0, x1)
    ax.set_ylim(z0, z1)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(True)
        sp.set_color("#C4CCD6")
        sp.set_linewidth(0.6)


def scalebar(ax, x, z, length=0.5, label="0.5 m"):
    ax.plot([x, x + length], [z, z], color=GRAY, lw=1.6, solid_capstyle="butt", zorder=9)
    ax.text(x + length / 2, z + 0.08, label, ha="center", va="bottom", fontsize=7.0, color=GRAY, zorder=9)


def save(fig, name: str):
    out_p = OUT / f"{name}.png"
    fig.savefig(out_p, facecolor="white", transparent=False)
    plt.close(fig)
    print(f"Saved {out_p.relative_to(ROOT)}")


SUMMARY = json.loads((RES / "analysis_primary_150" / "summary.json").read_text(encoding="utf-8"))
PAIRED = read_csv(RES / "analysis_primary_150" / "paired_differences.csv")


def summ(method: str, group: str = "all") -> dict:
    for row in SUMMARY["summary"]:
        if row["method"] == method and row["group"] == group:
            return row
    raise KeyError((method, group))


def paired(metric: str, group: str = "all") -> tuple[float, float, float]:
    for row in PAIRED:
        if row["comparison"] == "kpb-baseline" and row["metric"] == metric and row["group"] == group:
            return float(row["mean_difference"]), float(row["ci_low"]), float(row["ci_high"])
    raise KeyError((metric, group))


def make_fig1():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(6.5, 2.02), gridspec_kw=dict(width_ratios=[1.15, 1.0], wspace=0.28))

    groups = ["test_a", "test_b", "test_c", "all"]
    labels = ["test_a\n(50)", "test_b\n(50)", "test_c\n(50)", "Pooled\n(150)"]
    x = np.arange(len(groups))
    w = 0.35
    for idx, (metric, color, lab) in enumerate([("spl", REACT, "Mean SPL"), ("success", "#D69A82", "Success rate")]):
        vals = [summ("baseline", g)[f"{metric}_mean"] for g in groups]
        lo = [summ("baseline", g)[f"{metric}_ci_low"] for g in groups]
        hi = [summ("baseline", g)[f"{metric}_ci_high"] for g in groups]
        xs = x + (idx - 0.5) * w
        ax1.bar(xs, vals, w * 0.9, color=color, label=lab, zorder=2)
        ax1.errorbar(xs, vals, yerr=[np.array(vals) - lo, np.array(hi) - vals],
                     fmt="none", ecolor=INK, elinewidth=0.95, capsize=2.5, zorder=3)
        for xi, v in zip(xs, vals):
            txt = f"{v:.3f}" if metric == "spl" else f"{v*100:.0f}%"
            ax1.text(xi, 0.04, txt, ha="center", va="bottom", fontsize=7.0,
                     color="white" if idx == 0 else INK, fontweight="bold", rotation=90, zorder=4)

    ax1.axvline(2.5, color="#C4CCD6", lw=0.8, zorder=0)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=7.8)
    ax1.set_ylim(0, 1.06)
    ax1.set_ylabel("Score (95% bootstrap CI)")
    ax1.yaxis.grid(True, color="#EDF1F5", zorder=0)
    ax1.set_title("(a) Reactive baseline across test lists", loc="left", pad=15)
    ax1.legend(loc="lower center", bbox_to_anchor=(0.5, 1.00), ncol=2, fontsize=7.2, handlelength=1.2, columnspacing=1.0)
    ax1.text(0.5, 0.99, "Castle 0.561 SPL  ·  Van Gogh 0.893 SPL",
             transform=ax1.transAxes, ha="center", va="top", fontsize=6.9, color=MUTED)

    k, b = castle_trace("71", "kpb"), castle_trace("71", "baseline")
    for tr, c, lab in [(b, REACT, "Reactive baseline"), (k, KPB, "KPB v2.0 (ours)")]:
        cum = np.cumsum([s["collided"] for s in tr["steps"]])
        ax2.plot(np.arange(1, len(cum) + 1), cum, color=c, lw=1.8, label=lab)
        ax2.plot(len(cum), cum[-1], "x" if tr is b else "o", color=c, ms=5.5, mew=1.6)
    ax2.annotate("Timeout at step 500\n498 collisions (streak 498)", xy=(496, 496), xytext=(220, 415),
                 ha="center", fontsize=7.1, color=REACT, fontweight="bold",
                 arrowprops=dict(arrowstyle="->", color=REACT, lw=0.85, shrinkB=4))
    ax2.annotate("Goal reached:\n149 actions, 22 col.", xy=(153, 24), xytext=(235, 120),
                 fontsize=7.1, color=KPB, fontweight="bold",
                 arrowprops=dict(arrowstyle="->", color=KPB, lw=0.85, shrinkB=4))
    ax2.set_xlim(0, 520)
    ax2.set_ylim(0, 540)
    ax2.set_xlabel("Action index (episode cap = 500)")
    ax2.set_ylabel("Cumulative collisions")
    ax2.yaxis.grid(True, color="#EDF1F5", zorder=0)
    ax2.set_title("(b) Wall-stall mechanism on Castle #71", loc="left", pad=15)
    ax2.legend(loc="lower center", bbox_to_anchor=(0.5, 1.00), ncol=2, fontsize=7.2, handlelength=1.4, columnspacing=1.0)
    save(fig, "fig1_baseline")


def make_fig2() -> dict:
    fig = plt.figure(figsize=(6.5, 2.16))
    ax1 = fig.add_axes([0.07, 0.17, 0.39, 0.69])
    ax2 = fig.add_axes([0.52, 0.17, 0.34, 0.69])
    axf = fig.add_axes([0.875, 0.17, 0.12, 0.69])

    pts = []
    for f in sorted((RES / "traces" / "primary").glob("*.json.gz")):
        pts += forward_steps(load_trace(f))
    arr = np.array(pts, dtype=float)
    df, dl, col, true_d = arr[:, 0] * 100, arr[:, 1] * 100, arr[:, 2] > 0.5, arr[:, 3] * 100
    free = (df >= 23.0) & (np.abs(dl) <= 1.0)
    sig_stats = {
        "n_forward": int(len(df)),
        "n_collided": int(col.sum()),
        "collided_outside_free_box": float((~free[col]).mean()),
        "max_abs_err_inferred_vs_true_cm": float(np.max(np.abs(np.hypot(df, dl) - true_d))),
    }

    th = np.linspace(0, 2 * np.pi, 300)
    ax1.plot(12.5 * np.cos(th), 12.5 + 12.5 * np.sin(th), color=REACT, lw=0.7, ls=":", alpha=0.65, zorder=0)
    ax1.scatter(dl[~col], df[~col], s=3.5, c=KPB_LIGHT, alpha=0.45, lw=0, label=f"No contact ({(~col).sum():,})", rasterized=True)
    ax1.scatter(dl[col], df[col], s=5.0, c=REACT, alpha=0.68, lw=0, label=f"Sim contact ({col.sum():,})", rasterized=True)
    ax1.add_patch(Rectangle((-1, 23), 2, 3.0, fill=False, ec=NAVY, lw=1.4, zorder=5))
    ax1.annotate("Free box\nΔf≥23, |Δl|≤1", xy=(-1, 24.8), xytext=(-7.5, 25.0), fontsize=6.9, color=NAVY, ha="right",
                 va="center", fontweight="bold", arrowprops=dict(arrowstyle="-", color=NAVY, lw=0.8))
    ax1.annotate("Hard stall", xy=(0.5, 0.4), xytext=(11.5, 1.8), fontsize=6.9, color=REACT, ha="left",
                 va="center", fontweight="bold", arrowprops=dict(arrowstyle="-", color=REACT, lw=0.8))
    ax1.text(-18.5, 10.2, "slid right\n→ probe R", fontsize=6.9, color=INK, ha="center", fontweight="bold")
    ax1.text(18.5, 10.2, "slid left\n→ probe L", fontsize=6.9, color=INK, ha="center", fontweight="bold")
    ax1.axvline(0, color="#C4CCD6", lw=0.6, zorder=0)
    ax1.set_xlim(-26.5, 26.5)
    ax1.set_ylim(-1.5, 28.5)
    ax1.set_aspect("equal")
    ax1.set_xlabel("Lateral slip Δl (cm, + = left)")
    ax1.set_ylabel("Forward Δf (cm)")
    ax1.set_title("(a) Inferred step (4,426 forward cmds)", loc="left", pad=15)
    ax1.legend(loc="lower center", bbox_to_anchor=(0.5, 1.00), ncol=2, fontsize=6.9, markerscale=2.0, handletextpad=0.2, columnspacing=0.8)

    g, lo, hi = castle_map("71")
    k, b = castle_trace("71", "kpb"), castle_trace("71", "baseline")
    kx, kz = xz(k)
    bx, bz = xz(b)
    states = [s["diagnostics"]["state"] for s in k["steps"]] + ["stopped"]
    segs, cols = state_segments(k)

    draw_map(ax2, g, lo, hi)
    ax2.add_collection(LineCollection(segs, colors=cols, linewidths=1.8, zorder=4, capstyle="round"))
    for i in range(96):
        ax2.plot(kx[i], kz[i], "o", color=STATE_COLORS.get(states[i], KPB), ms=2.5, mec="white", mew=0.35, zorder=5)
    ax2.plot(bx[-1], bz[-1], "x", color=REACT, ms=7.8, mew=2.0, zorder=6)
    ax2.text(bx[-1], bz[-1] - 0.14, "baseline stall\n(498 col.)", color=REACT, fontsize=6.5, fontweight="bold", ha="center", va="top",
             zorder=8, bbox=dict(boxstyle="round,pad=0.10", fc="white", ec="none", alpha=0.82))
    ax2.plot(kx[0], kz[0], "o", color=INK, ms=6.0, mec="white", mew=1.0, zorder=7)

    def call(i, txt, dx, dz, color, ha="center"):
        ax2.annotate(txt, xy=(kx[i], kz[i]), xytext=(kx[i] + dx, kz[i] + dz), fontsize=6.5, color=color, fontweight="bold",
                     ha=ha, va="center", arrowprops=dict(arrowstyle="-", color=color, lw=0.85, shrinkB=2.5), zorder=9,
                     bbox=dict(boxstyle="round,pad=0.10", fc="white", ec="none", alpha=0.86))

    call(4, "1 Block→probe", 0.30, -0.66, STATE_COLORS["cone_probe"])
    call(30, "2 Dead end:\nfollow wall", -0.05, 0.48, STATE_COLORS["boundary_follow"])
    call(66, "3 Move away\n(r=15.1m)", 0.55, 0.30, STATE_COLORS["boundary_follow"])
    call(83, "4 Open corner\n→rejoin goal", -0.82, 0.16, STATE_COLORS["navigate"])

    zx0, zx1, zz0, zz1 = -6.7, -3.2, 23.22, 24.88
    ax2.set_xlim(zx0, zx1)
    ax2.set_ylim(zz0, zz1)
    ax2.set_aspect("equal")
    ax2.set_xticks([])
    ax2.set_yticks([])
    for sp in ax2.spines.values():
        sp.set_visible(True)
        sp.set_color("#C4CCD6")
        sp.set_linewidth(0.6)
    scalebar(ax2, zx0 + 0.12, zz0 + 0.08, length=0.5, label="0.5 m")
    ax2.set_title("(b) KPB state trace: Castle #71", loc="left", pad=15)

    draw_map(axf, g, lo, hi)
    axf.add_collection(LineCollection(segs, colors=cols, linewidths=1.3, zorder=4))
    goal = np.array(k["goal"])[[0, 2]]
    axf.plot(*goal, "*", color=GOLD, ms=8.5, mec=INK, mew=0.45, zorder=7)
    axf.plot(kx[0], kz[0], "o", color=INK, ms=3.5, mec="white", zorder=7)
    axf.add_patch(Rectangle((zx0, zz0), zx1 - zx0, zz1 - zz0, fill=False, ec=INK, lw=0.9, zorder=8))
    crop_box(axf, list(kx) + [goal[0]], list(kz) + [goal[1]], pad=0.8, aspect=(0.12 * 6.5) / (0.69 * 2.16))
    axf.text(0.32, 0.42, "Full\n149 acts\nSPL 0.85", transform=axf.transAxes, ha="center", va="center", fontsize=5.6, color=INK,
             bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.88))

    h = [Line2D([0], [0], color=STATE_COLORS[s], lw=1.8, marker="o", ms=3.5) for s in ("navigate", "cone_probe", "boundary_follow")]
    l = ["navigate", "cone_probe", "boundary_follow"]
    fig.legend(h, l, loc="lower right", bbox_to_anchor=(0.99, 0.01), ncol=3, fontsize=7.2, handletextpad=0.35, columnspacing=0.9)
    save(fig, "fig2_method")
    return sig_stats


def make_fig3():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(6.5, 2.02), gridspec_kw=dict(width_ratios=[1.20, 1.0], wspace=0.38))

    groups = ["test_a", "test_b", "test_c", "all"]
    labels = ["test_a\n(50)", "test_b\n(50)", "test_c\n(50)", "Pooled\n(150)"]
    x = np.arange(len(groups))
    w = 0.35
    for idx, (m, c, lab) in enumerate([("baseline", REACT, "Reactive baseline"), ("kpb", KPB, "KPB v2.0 (ours)")]):
        vals = [summ(m, g)["spl_mean"] for g in groups]
        lo = [summ(m, g)["spl_ci_low"] for g in groups]
        hi = [summ(m, g)["spl_ci_high"] for g in groups]
        xs = x + (idx - 0.5) * w
        ax1.bar(xs, vals, w * 0.9, color=c, alpha=0.92 if m == "kpb" else 0.85, label=lab, zorder=2)
        ax1.errorbar(xs, vals, yerr=[np.array(vals) - lo, np.array(hi) - vals],
                     fmt="none", ecolor=INK, elinewidth=0.95, capsize=2.5, zorder=3)
        for xi, v in zip(xs, vals):
            ax1.text(xi, 0.04, f"{v:.3f}", ha="center", va="bottom", fontsize=7.1, color="white", fontweight="bold", rotation=90, zorder=4)

    for xi, g in zip(x, groups):
        ov = summ("oracle", g)["spl_mean"]
        ax1.plot([xi - w, xi + w], [ov, ov], color=ORACLE, lw=1.4, ls=(0, (3, 1.5)), zorder=4)

    ax1.axvline(2.5, color="#C4CCD6", lw=0.8, zorder=0)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=7.8)
    ax1.set_ylim(0, 1.08)
    ax1.set_ylabel("Mean SPL (95% bootstrap CI)")
    ax1.yaxis.grid(True, color="#EDF1F5", zorder=0)
    ax1.set_title("(a) Primary 150 SPL by test list", loc="left", pad=16)
    h, l = ax1.get_legend_handles_labels()
    h.append(Line2D([0], [0], color=ORACLE, lw=1.4, ls=(0, (3, 1.5))))
    l.append("Oracle (privileged)")
    ax1.legend(h, l, loc="lower center", bbox_to_anchor=(0.5, 1.00), ncol=3, fontsize=6.8, handlelength=1.1, columnspacing=0.65)

    rows = [("all", "Pooled (150)"), ("test_a", "test_a (50)"), ("test_b", "test_b (50)"), ("test_c", "test_c (50)")]
    for i, (g, lab) in enumerate(rows):
        m, lo, hi = paired("spl", g)
        y = len(rows) - 1 - i
        ax2.plot([lo, hi], [y, y], color=KPB, lw=2.3 if g == "all" else 1.5, solid_capstyle="round")
        ax2.plot(m, y, "o", color=NAVY if g == "all" else KPB, ms=6.2 if g == "all" else 4.8, zorder=3)
        ax2.text(0.335, y, f"+{m:.3f} [{lo:.3f}, {hi:.3f}]", va="center", ha="left", fontsize=7.1, color=INK,
                 fontweight="bold" if g == "all" else "normal")
    ax2.axvline(0, color=REACT, lw=1.0, ls="--")
    ax2.text(0.008, 3.45, "no gain", color=REACT, fontsize=6.9, ha="left", va="center")
    ax2.set_yticks(range(len(rows)))
    ax2.set_yticklabels([r[1] for r in rows][::-1], fontsize=7.8)
    ax2.set_xlim(-0.02, 0.63)
    ax2.set_ylim(-0.5, 3.7)
    ax2.set_xticks([0, 0.1, 0.2, 0.3])
    ax2.set_xlabel("Paired SPL gain (KPB − Baseline)")
    ax2.spines["left"].set_visible(False)
    ax2.tick_params(axis="y", length=0)
    ax2.set_title("(b) Stratified paired SPL differences", loc="left", pad=16)
    save(fig, "fig3_primary")


def make_fig4() -> list[dict]:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(6.5, 2.02), gridspec_kw=dict(width_ratios=[1.0, 1.12], wspace=0.52))

    bins = ["0", "1–5", "6–20", "21–100", "101+"]
    raw_bins = ["0", "1-5", "6-20", "21-100", "101+"]
    cb = {(r["method"], r["collision_count_bin"]): int(r["episodes"])
          for r in read_csv(RES / "analysis_primary_150" / "collision_breakdown.csv")}
    x = np.arange(len(bins))
    w = 0.37
    for idx, (m, c, lab) in enumerate([("baseline", REACT, "Reactive baseline"), ("kpb", KPB, "KPB v2.0")]):
        v = [cb[(m, b)] for b in raw_bins]
        xs = x + (idx - 0.5) * w
        ax1.bar(xs, v, w * 0.9, color=c, label=lab, zorder=2)
        for xi, vi in zip(xs, v):
            ax1.text(xi, vi + 1.2, str(vi), ha="center", va="bottom", fontsize=7.2, color=c, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(bins, fontsize=7.8)
    ax1.set_xlabel("Collisions per episode")
    ax1.set_ylabel("Episodes (of 150)")
    ax1.set_ylim(0, 68)
    ax1.yaxis.grid(True, color="#EDF1F5", zorder=0)
    ax1.legend(loc="lower center", bbox_to_anchor=(0.48, 1.00), ncol=2, fontsize=7.2, handlelength=1.2, columnspacing=0.9)
    ax1.text(3.55, 57, "101+ collisions:\n41 → 0 episodes", fontsize=7.1, fontweight="bold", color=NAVY, ha="center", va="center",
             bbox=dict(boxstyle="round,pad=0.16", fc="#F4F7FB", ec="#D2DCE8", lw=0.6))
    ax1.set_title("(a) Primary 150 collision breakdown", loc="left", pad=16)

    # Properly stratified paired bootstrap (cohort x scene, 5,000 draws, seed 20261112) on v1 dev600
    d = json.loads((RES / "ablations" / "dev600_ablation.json").read_text(encoding="utf-8"))
    key = lambda e: (str(e["split"]), e["scene"], str(e["ep"]))
    full = {key(e): e for e in d["kpb"]}
    strata = defaultdict(list)
    for e in d["kpb"]:
        cohort = str(e["split"]) if str(e["split"]).startswith("dev_") else "dev_extra"
        strata[(cohort, e["scene"])].append(key(e))
    assert min(len(v) for v in strata.values()) >= 20, "Invalid singleton stratum detected"

    names = [
        ("kpb_no_tactile", "Slip-side choice"),
        ("kpb_no_bidir", "Two-sided probe"),
        ("kpb_no_channeling", "Gap steering"),
        ("kpb_no_pledge_loop", "Loop escape"),
        ("kpb_no_pledge_unwind", "Pledge exit"),
        ("kpb_no_nav_graze", "Graze reflex"),
        ("kpb_no_aimd", "AIMD wall stride"),
    ]
    rng = random.Random(20261112)
    rows = []
    for nm, lab in names:
        other = {key(e): e for e in d[nm]}
        diffs = {k: other[k]["spl"] - full[k]["spl"] for k in full}
        mean = float(np.mean(list(diffs.values())))
        boots = []
        for _ in range(5000):
            tot, cnt = 0.0, 0
            for _, ks in strata.items():
                n_k = len(ks)
                for _ in range(n_k):
                    tot += diffs[ks[rng.randrange(n_k)]]
                cnt += n_k
            boots.append(tot / cnt)
        lo, hi = np.percentile(boots, [2.5, 97.5])
        succ = int(sum(e["success"] for e in d[nm]))
        rows.append({"variant": nm, "label": lab, "mean": mean, "ci_low": float(lo), "ci_high": float(hi), "solved": succ})
    rows.sort(key=lambda r: r["mean"])

    for i, r in enumerate(rows):
        y = len(rows) - 1 - i
        ax2.barh(y, r["mean"], 0.62, color=KPB if i < 2 else KPB_LIGHT, zorder=2)
        ax2.plot([r["ci_low"], r["ci_high"]], [y, y], color=INK, lw=1.0, zorder=3)
        ax2.text(r["ci_low"] - 0.0015, y, f"{r['mean']:+.3f}", ha="right", va="center", fontsize=7.2, color=INK,
                 fontweight="bold" if i < 2 else "normal")
    ax2.set_yticks(range(len(rows)))
    ax2.set_yticklabels([r["label"] for r in rows][::-1], fontsize=7.6)
    ax2.axvline(0, color=GRAY, lw=0.8)
    ax2.set_xlim(-0.080, 0.008)
    ax2.set_xlabel("SPL change when removed (v1 dev600, n = 600)")
    ax2.tick_params(axis="y", length=0)
    ax2.spines["left"].set_visible(False)
    ax2.set_title("(b) v1 dev ablation (cohort × scene CI)", loc="left", pad=16)
    save(fig, "fig4_mechanism")
    return rows


def make_fig5():
    fig, axes = plt.subplots(1, 4, figsize=(6.5, 1.88), gridspec_kw=dict(wspace=0.10))
    react_style = dict(color=REACT, lw=1.2, ls=(0, (2, 1.2)))
    oracle_style = dict(color=ORACLE, lw=1.2, ls=(0, (3.5, 1.5)))

    panels = [
        ("castle", "71", "(a) Success: Castle #71", "KPB: 149 acts, SPL 0.853\nBase: timeout (498 col.)", INK),
        ("castle", "34", "(b) Success: Castle #34", "KPB: 86 acts, SPL 0.948\nBase: timeout (452 col.)", INK),
        ("apt", "15", "(c) Failure: Apt #15", "KPB: timeout (10.1 m left)\nMax streak 4 · Orc: 86 acts", REACT),
        ("apt", "25", "(d) Failure: Apt #25", "KPB: timeout (10.7 m left)\nMax streak 4 · Orc: 67 acts", REACT),
    ]

    for ax, (kind, ep, title, sub, sub_col) in zip(axes, panels):
        if kind == "castle":
            g, lo, hi = castle_map(ep)
            main, other, ostyle = castle_trace(ep, "kpb"), castle_trace(ep, "baseline"), react_style
        else:
            g, lo, hi = apt_map(ep)
            main, other, ostyle = apt_trace(ep, "kpb"), apt_trace(ep, "oracle"), oracle_style

        draw_map(ax, g, lo, hi)
        ox, oz = xz(other)
        ax.plot(ox, oz, **ostyle, zorder=3)
        segs, cols = state_segments(main)
        ax.add_collection(LineCollection(segs, colors=cols, linewidths=1.55, zorder=4, capstyle="round"))
        kx, kz = xz(main)
        goal = np.array(main["goal"])[[0, 2]]
        ax.plot(kx[0], kz[0], "o", color=INK, ms=4.5, mec="white", mew=0.8, zorder=7)
        ax.plot(*goal, "*", color=GOLD, ms=9.5, mec=INK, mew=0.45, zorder=7)
        if main["result"]["success"] < 0.5:
            ax.plot(kx[-1], kz[-1], "X", color=STATE_COLORS["boundary_follow"], ms=6.5, mec="white", mew=0.7, zorder=8)
        if other["method"] == "baseline" and other["result"]["success"] < 0.5:
            ax.plot(ox[-1], oz[-1], "x", color=REACT, ms=6.2, mew=1.6, zorder=6)
        crop_box(ax, list(kx) + list(ox) + [goal[0]], list(kz) + list(oz) + [goal[1]], pad=0.7, aspect=0.92)
        ax.set_title(title, loc="left", fontsize=7.6, pad=3)
        ax.text(0.0, -0.04, sub, transform=ax.transAxes, ha="left", va="top", fontsize=6.6, color=sub_col, linespacing=1.18)

    h = [Line2D([0], [0], color=STATE_COLORS[s], lw=1.7) for s in ("navigate", "cone_probe", "boundary_follow")]
    l = ["KPB: navigate", "KPB: probe", "KPB: follow wall"]
    h += [
        Line2D([0], [0], **react_style),
        Line2D([0], [0], **oracle_style),
        Line2D([0], [0], marker="o", color=INK, lw=0, ms=4.5),
        Line2D([0], [0], marker="*", color=GOLD, mec=INK, lw=0, ms=7.5),
        Line2D([0], [0], marker="x", color=REACT, lw=0, ms=5.5, mew=1.5),
        Line2D([0], [0], marker="X", color=STATE_COLORS["boundary_follow"], lw=0, ms=5.8),
    ]
    l += ["Baseline", "Oracle (ref.)", "Start", "Goal", "Base fail", "KPB fail"]
    fig.legend(h, l, loc="upper center", ncol=5, bbox_to_anchor=(0.5, 1.13), fontsize=7.0, columnspacing=0.9, handlelength=1.4, handletextpad=0.35)
    save(fig, "fig5_cases")


def main() -> int:
    make_fig1()
    sig_stats = make_fig2()
    make_fig3()
    abl_rows = make_fig4()
    make_fig5()
    (OUT / "report_figure_stats.json").write_text(
        json.dumps({"signal_stats": sig_stats, "v1_dev600_ablation_5000x": abl_rows}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Saved {(OUT / 'report_figure_stats.json').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
