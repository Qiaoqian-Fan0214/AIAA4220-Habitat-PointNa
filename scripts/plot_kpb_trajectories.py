#!/usr/bin/env python3
"""Plot publication-grade 2x2 Skokloster Castle floorplan paired trajectories for KPB v2.0.

Consumes the saved evaluation-only NavMesh maps (``results/videos/maps/*.npz``)
and paired traces (``results/videos/traces/<method>/*.json.gz``) for the 4 hard
Castle failure cases (#142, #34, #71, #101). World coordinates and maps are used
exclusively for post-hoc visualization.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
import numpy as np

ROOT = Path(__file__).resolve().parents[1]

PANELS = [
    ("142", "data/scene_datasets/habitat-test-scenes/skokloster-castle.glb::142",
     "A. Castle #142 (test_b) — Oblique Wall Slide"),
    ("34", "data/scene_datasets/habitat-test-scenes/skokloster-castle.glb::34",
     "B. Castle #34 (test_a) — Narrow Doorway 2m from Goal"),
    ("71", "data/scene_datasets/habitat-test-scenes/skokloster-castle.glb::71",
     "C. Castle #71 (test_a) — Deep Concave Stone U-Trap"),
    ("101", "data/scene_datasets/habitat-test-scenes/skokloster-castle.glb::101",
     "D. Castle #101 (test_c) — 10m Multi-Room Partition"),
]

STYLES = {
    "oracle":   {"color": "#0F766E", "lw": 1.8, "ls": "--", "alpha": 0.85, "z": 2, "label": "Oracle (NavMesh)"},
    "baseline": {"color": "#64748B", "lw": 1.6, "ls": ":",  "alpha": 0.85, "z": 3, "label": "Baseline (Reactive)"},
    "recovery": {"color": "#E07A5F", "lw": 2.0, "ls": "-",  "alpha": 0.90, "z": 4, "label": "Recovery (turn90_walk8)"},
    "kpb":      {"color": "#1D4ED8", "lw": 2.6, "ls": "-",  "alpha": 0.98, "z": 5, "label": "KPB v2.0 (Ours, 2 floats)"},
}


def token_of(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def load_xy(trace: dict):
    pts = [trace["steps"][0]["position_before"]] + [s["position"] for s in trace["steps"]]
    xs = np.array([p[0] for p in pts], dtype=float)
    zs = np.array([p[2] for p in pts], dtype=float)
    return xs, zs


def main() -> int:
    video_dir = ROOT / "results" / "videos"
    out_dir = ROOT / "results" / "analysis_primary_150"
    out_dir.mkdir(parents=True, exist_ok=True)

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9.0,
        "axes.titlesize": 10.5,
        "axes.titleweight": "bold",
        "figure.dpi": 220,
    })

    fig, axes = plt.subplots(2, 2, figsize=(12.4, 9.8))
    fig.subplots_adjust(left=0.055, right=0.975, top=0.835, bottom=0.065, wspace=0.16, hspace=0.26)
    fig.suptitle(
        "Paired Top-Down Trajectories on Four Hard Skokloster Castle Failures Rescued by KPB v2.0",
        fontsize=12.8, fontweight="bold", y=0.968,
    )

    cmap = ListedColormap(["#DCE1E7", "#FFFFFF", "#AEB6BF"])
    norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5], cmap.N)

    for ax, (ep, key, title) in zip(axes.flat, PANELS):
        tok = token_of(key)
        map_npz = video_dir / "maps" / f"{tok}.npz"
        with np.load(map_npz, allow_pickle=False) as m:
            grid = m["grid"]
            lower, upper = m["lower"], m["upper"]
        extent = (float(lower[0]), float(upper[0]), float(lower[2]), float(upper[2]))
        ax.imshow(grid, origin="lower", extent=extent, cmap=cmap, norm=norm, interpolation="nearest", zorder=0)

        all_x, all_z = [], []
        traces = {}
        for method in ("oracle", "baseline", "recovery", "kpb"):
            tr = json.loads(gzip.open(video_dir / "traces" / method / f"{tok}.json.gz", "rt").read())
            traces[method] = tr
            xs, zs = load_xy(tr)
            all_x.extend(xs.tolist())
            all_z.extend(zs.tolist())
            st = STYLES[method]
            ax.plot(xs, zs, color=st["color"], lw=st["lw"], ls=st["ls"], alpha=st["alpha"], zorder=st["z"], label=st["label"])

        start_pt = traces["kpb"]["steps"][0]["position_before"]
        goal_pt = traces["kpb"]["goal"]
        all_x.extend([start_pt[0], goal_pt[0]])
        all_z.extend([start_pt[2], goal_pt[2]])

        ax.scatter([start_pt[0]], [start_pt[2]], s=75, c="#111827", marker="o", edgecolors="white", lw=1.2, zorder=7)
        ax.scatter([goal_pt[0]], [goal_pt[2]], s=150, c="#F59E0B", marker="*", edgecolors="#111827", lw=0.9, zorder=8)

        # Smart zoom around trajectory bounding box with balanced aspect padding
        xmin, xmax = min(all_x), max(all_x)
        zmin, zmax = min(all_z), max(all_z)
        span_x = max(xmax - xmin, 1.0)
        span_z = max(zmax - zmin, 1.0)
        # Ensure skinny vertical corridors (e.g. Castle #71) still fill the panel nicely
        if span_z > 1.35 * span_x:
            target_x = span_z * 0.95
            extra = (target_x - span_x) / 2.0
            xmin -= extra
            xmax += extra
            span_x = xmax - xmin
        pad_x = max(1.4, 0.12 * span_x)
        pad_z = max(1.4, 0.12 * span_z)
        ax.set_xlim(xmin - pad_x, xmax + pad_x)
        ax.set_ylim(zmin - pad_z, zmax + pad_z)
        ax.set_aspect("equal", adjustable="box")
        ax.set_title(title, pad=8)
        ax.set_xlabel("World x (m)", fontsize=8.5)
        ax.set_ylabel("World z (m)", fontsize=8.5)
        ax.tick_params(labelsize=8)

        # Compact per-panel scorecard box (placed away from trajectories & goal star)
        b_r = traces["baseline"]["result"]
        r_r = traces["recovery"]["result"]
        k_r = traces["kpb"]["result"]
        def _fmt(res):
            return f"OK SPL={float(res['spl']):.3f} ({int(res['action_count'])}a, {int(res['collisions'])}c)" if float(res["success"]) > 0.5 else f"FAIL d={float(res['distance_to_goal']):.1f}m ({int(res['collisions'])}c)"
        box_txt = (
            f"Base: {_fmt(b_r)}\n"
            f"Rec : {_fmt(r_r)}\n"
            f"KPB : {_fmt(k_r)}"
        )
        if ep == "71":
            bx, by, ha, va = 0.97, 0.56, "right", "center"
        else:
            bx, by, ha, va = 0.02, 0.03, "left", "bottom"
        ax.text(
            bx, by, box_txt,
            transform=ax.transAxes,
            fontsize=7.3, family="DejaVu Sans Mono",
            va=va, ha=ha,
            bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#94A3B8", alpha=0.94, lw=0.8),
            zorder=9,
        )

    # Shared top legend (placed cleanly between suptitle and top panels)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    from matplotlib.lines import Line2D
    handles.extend([
        Line2D([0], [0], marker="o", color="w", markerfacecolor="#111827", markersize=7, label="Start"),
        Line2D([0], [0], marker="*", color="w", markerfacecolor="#F59E0B", markeredgecolor="#111827", markersize=11, label="Goal"),
    ])
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.922), ncol=6, frameon=True, facecolor="white", fontsize=8.8)

    out_png = out_dir / "paired_trajectories_kpb.png"
    out_pdf = out_dir / "paired_trajectories_kpb.pdf"
    fig.savefig(out_png, dpi=220)
    fig.savefig(out_pdf)
    plt.close(fig)
    print(f"Saved: {out_png}")
    print(f"Saved: {out_pdf}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
