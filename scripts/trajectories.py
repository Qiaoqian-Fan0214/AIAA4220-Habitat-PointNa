#!/usr/bin/env python3
"""Select documented success/failure cases and plot paired recorded trajectories.

Consumes saved evaluator ``*.json.gz`` traces and optional navigability maps.
World coordinates and maps are used only for post-hoc visualization. Without
maps, line intersections cannot be interpreted as traversable routes. A map
shows navmesh occupancy at one height, not an exact physical-wall reconstruction.

Example:
    python scripts/trajectories.py \
        --baseline-traces results/baseline_traces \
        --recovery-traces results/recovery_traces \
        --oracle-traces results/oracle_traces \
        --maps-dir results/videos/maps

Selection is intentionally explanatory, not representative of the population:
two recovery successes prioritize rescued baseline failures and SPL gains; one
failure prioritizes a regression, and another a persistent hard failure. Full
aggregate results must accompany these figures. The rule and all chosen keys
are written to selected_cases.json. Missing outcome categories fail loudly by
default; --allow-missing records the shortfall rather than inventing examples.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
BASE_COLOR = "#2166ac"
RECOVERY_COLOR = "#d6604d"
ORACLE_COLOR = "#777777"
SELECTION_RULE = {
    "successes": "Select two recovery successes: baseline failures first, then descending paired SPL improvement, then lexicographic episode key.",
    "failures": "Select one regression (baseline succeeds, recovery fails) by descending lost SPL when available. Select one persistent failure (both fail), prioritizing oracle success when provided, then descending final geodesic distance. Fill shortages from remaining recovery failures using the same difficulty order; break all ties by key.",
    "interpretation": "Explanatory examples selected after evaluation; not a random or representative sample. Full-test aggregate metrics are the performance evidence.",
}


def read_traces(directory: Path, expected_method: str, splits: set) -> Dict[str, dict]:
    traces = {}
    for path in sorted(directory.glob("*.json.gz")):
        with gzip.open(path, "rt") as stream:
            trace = json.load(stream)
        if trace.get("split") not in splits:
            continue
        if trace.get("method") != expected_method:
            raise ValueError(f"{path}: expected method {expected_method}, got {trace.get('method')}")
        key = trace["key"]
        if key in traces:
            raise ValueError(f"Duplicate trace key {key}")
        result = trace["result"]
        for field in ("success", "spl", "action_count", "collisions", "distance_to_goal"):
            if not math.isfinite(float(result[field])):
                raise ValueError(f"{path}: nonfinite result {field}")
        if not trace["steps"]:
            raise ValueError(f"{path}: no recorded steps")
        if len(trace["steps"]) != int(result["action_count"]):
            raise ValueError(f"{path}: trace length does not match action count")
        for position in [trace["goal"], trace["steps"][0]["position_before"]] + [s["position"] for s in trace["steps"]]:
            if len(position) != 3 or not all(math.isfinite(float(x)) for x in position):
                raise ValueError(f"{path}: invalid XYZ coordinate")
        trace["_source"] = str(path)
        trace["_source_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        traces[key] = trace
    if not traces:
        raise ValueError(f"No {expected_method} traces from requested splits in {directory}")
    return traces


def successful(trace: dict) -> bool:
    return float(trace["result"]["success"]) > 0.5


def read_map(directory: Optional[Path], key: str) -> Optional[dict]:
    """Read an evaluation-only navmesh projection with explicit world bounds.

    Habitat map rows increase with world z and columns with world x. Therefore
    ``imshow(origin='lower', extent=(xmin,xmax,zmin,zmax))`` uses the same x-z
    axes as the trajectories. Files are keyed by the evaluator's episode hash.
    """
    if directory is None:
        return None
    import numpy as np
    path = directory / (hashlib.sha256(key.encode()).hexdigest()[:16] + ".npz")
    if not path.exists():
        return None
    with np.load(path, allow_pickle=False) as data:
        grid = np.array(data["grid"], copy=True)
        lower, upper = np.asarray(data["lower"], dtype=float), np.asarray(data["upper"], dtype=float)
        height = float(np.asarray(data["height"]).item())
    if grid.ndim != 2 or min(grid.shape) < 2 or not np.isin(grid, [0, 1, 2]).all():
        raise ValueError(f"{path}: map must be a 2-D grid containing only 0/1/2 occupancy values")
    if lower.shape != (3,) or upper.shape != (3,) or not np.isfinite(lower).all() or not np.isfinite(upper).all():
        raise ValueError(f"{path}: map bounds must be finite XYZ vectors")
    if upper[0] <= lower[0] or upper[2] <= lower[2] or not math.isfinite(height):
        raise ValueError(f"{path}: invalid x-z bounds or map height")
    return {"grid": grid, "extent": (lower[0], upper[0], lower[2], upper[2]),
            "metadata": {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                         "shape": list(grid.shape), "lower": lower.tolist(), "upper": upper.tolist(),
                         "height": height, "interpretation": "Evaluation-only navmesh occupancy at the recorded height; rows increase with world z and columns with world x. 0 non-navigable, 1 navigable, 2 boundary."}}


def plot_map(ax, map_data):
    if map_data is None:
        return
    from matplotlib.colors import BoundaryNorm, ListedColormap
    cmap = ListedColormap(["#e5e7e9", "#ffffff", "#b9bfc5"])
    ax.imshow(map_data["grid"], origin="lower", extent=map_data["extent"],
              cmap=cmap, norm=BoundaryNorm([-.5, .5, 1.5, 2.5], cmap.N),
              interpolation="nearest", zorder=0, rasterized=True)


def select_cases(baseline: Dict[str, dict], recovery: Dict[str, dict], oracle: Optional[Dict[str, dict]] = None) -> List[dict]:
    if set(baseline) != set(recovery):
        raise ValueError("Baseline and recovery trace keys differ; incomplete paired data must not be silently selected")
    if oracle is not None and set(oracle) != set(recovery):
        raise ValueError("Oracle and recovery trace keys differ")
    for key in sorted(recovery):
        b, r = baseline[key], recovery[key]
        if b["split"] != r["split"]:
            raise ValueError(f"Split mismatch for {key}")
        if any(abs(float(a) - float(c)) > 1e-5 for a, c in zip(b["goal"], r["goal"])):
            raise ValueError(f"Goal mismatch for {key}")
        if any(abs(float(a) - float(c)) > 1e-5 for a, c in zip(b["steps"][0]["position_before"], r["steps"][0]["position_before"])):
            raise ValueError(f"Start position mismatch for {key}")

    delta = lambda key: float(recovery[key]["result"]["spl"]) - float(baseline[key]["result"]["spl"])
    good = sorted((key for key in recovery if successful(recovery[key])),
                  key=lambda key: (int(successful(baseline[key])), -delta(key), key))
    bad = [key for key in recovery if not successful(recovery[key])]
    regressions = sorted((key for key in bad if successful(baseline[key])), key=lambda key: (delta(key), key))
    hard_order = lambda key: (
        -int(oracle is not None and successful(oracle[key])),
        -float(recovery[key]["result"]["distance_to_goal"]), key)
    persistent = sorted((key for key in bad if not successful(baseline[key])), key=hard_order)
    selected = []
    for key in good[:2]:
        selected.append({"key": key, "category": "success", "role": "rescued_failure" if not successful(baseline[key]) else "shared_success"})
    selected_bad = []
    if regressions:
        selected_bad.append(regressions[0])
    if persistent:
        selected_bad.append(persistent[0])
    for key in sorted(bad, key=hard_order):
        if len(selected_bad) >= 2:
            break
        if key not in selected_bad:
            selected_bad.append(key)
    for key in selected_bad:
        selected.append({"key": key, "category": "failure", "role": "regression" if successful(baseline[key]) else "persistent_failure"})
    return selected


def xy(trace: dict):
    positions = [trace["steps"][0]["position_before"]] + [step["position"] for step in trace["steps"]]
    return [float(p[0]) for p in positions], [float(p[2]) for p in positions]


def plot_trace(ax, trace, color, label, linestyle="-", show_recovery=False):
    x, z = xy(trace)
    ax.plot(x, z, color=color, linewidth=1.8, linestyle=linestyle, label=label, zorder=3)
    hits = [s["position"] for s in trace["steps"] if s["collided"]]
    if hits:
        ax.scatter([p[0] for p in hits], [p[2] for p in hits], color=color,
                   marker="x", s=22, alpha=.45, linewidths=.8, zorder=4)
    ax.scatter([x[-1]], [z[-1]], s=42, marker="s", facecolors="white", edgecolors=color, linewidths=1.5, zorder=5)
    if show_recovery:
        triggers = []
        previous = 0
        for step in trace["steps"]:
            count = int(step.get("diagnostics", {}).get("recovery_count", 0))
            if count > previous:
                triggers.append(step["position_before"])
            previous = count
        if triggers:
            ax.scatter([p[0] for p in triggers], [p[2] for p in triggers], marker="D", s=38,
                       facecolors="none", edgecolors="#7b3294", linewidths=1, zorder=6)


def bounds(traces):
    points = []
    for trace in traces:
        x, z = xy(trace)
        points.extend(zip(x, z))
        points.append((float(trace["goal"][0]), float(trace["goal"][2])))
    x, z = zip(*points)
    span = max(max(x) - min(x), max(z) - min(z), 1.0)
    margin = .10 * span + .15
    return (min(x) - margin, max(x) + margin), (min(z) - margin, max(z) + margin)


def style_axis(ax, reference, limits):
    start, goal = reference["steps"][0]["position_before"], reference["goal"]
    ax.scatter([start[0]], [start[2]], marker="o", color="#222222", s=44, zorder=8)
    ax.scatter([goal[0]], [goal[2]], marker="*", color="#16826a", s=150, edgecolors="white", linewidths=.7, zorder=8)
    ax.set_xlim(*limits[0])
    ax.set_ylim(*limits[1])
    ax.set_aspect("equal", adjustable="box")
    # Equal aspect deliberately preserves tall, narrow trajectories. A standard
    # locator can nevertheless pack several labels into their very narrow x
    # axis. Retain the geometry and show one compact, central coordinate tick.
    x_span = limits[0][1] - limits[0][0]
    z_span = limits[1][1] - limits[1][0]
    if x_span / z_span < .35:
        center = sum(limits[0]) / 2
        tick = round(center) if x_span >= 1 else round(center, 1)
        ax.set_xticks([tick], labels=[f"{tick:g}"])
    ax.set_xlabel("World x (m)")
    ax.set_ylabel("World z (m)")
    ax.grid(color="#e5e5e5", linewidth=.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=9)


def metrics_label(trace, name):
    r = trace["result"]
    return (f"{name}: {'success' if successful(trace) else 'failure'} | SPL {float(r['spl']):.3f}\n"
            f"{int(r['action_count'])} actions | {int(r['collisions'])} collision flags | final distance {float(r['distance_to_goal']):.2f} m")


def legend_handles(include_oracle=False, include_recovery=True):
    from matplotlib.lines import Line2D
    handles = [Line2D([0], [0], color=BASE_COLOR, lw=2, ls="--", label="Baseline"),
               Line2D([0], [0], color=RECOVERY_COLOR, lw=2, label="Recovery"),
               Line2D([0], [0], marker="o", color="none", markerfacecolor="#222222", label="Start"),
               Line2D([0], [0], marker="*", color="none", markerfacecolor="#16826a", markersize=11, label="Goal"),
               Line2D([0], [0], marker="s", color="none", markeredgecolor="#555555", label="Endpoint"),
               Line2D([0], [0], marker="x", color="#666666", ls="none", label="Collision flag")]
    if include_recovery:
        handles.append(Line2D([0], [0], marker="D", color="none", markeredgecolor="#7b3294", label="Recovery trigger"))
    if include_oracle:
        handles.append(Line2D([0], [0], color=ORACLE_COLOR, lw=1.2, ls=":", label="Oracle rollout"))
    return handles


def plot_cases(cases, baseline, recovery, oracle, output, map_data=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "pdf.fonttype": 42, "ps.fonttype": 42})
    output.mkdir(parents=True, exist_ok=True)
    role_names = {"rescued_failure": "Rescued baseline failure", "shared_success": "Shared success",
                  "regression": "Recovery regression", "persistent_failure": "Persistent failure"}
    map_data = map_data or {}
    for number, case in enumerate(cases, 1):
        key = case["key"]
        b, r = baseline[key], recovery[key]
        o = oracle[key] if oracle else None
        scene = Path(r["result"]["scene_id"]).stem
        caption = f"{role_names[case['role']]} | {scene} | episode {r['result']['episode_id']}"
        limits = bounds([b, r] + ([o] if o else []))
        fig, axes = plt.subplots(1, 2, figsize=(11, 6.6))
        for ax, trace, color, name in zip(axes, [b, r], [BASE_COLOR, RECOVERY_COLOR], ["Baseline", "Recovery"]):
            plot_map(ax, map_data.get(key))
            if o:
                ax.plot(*xy(o), color=ORACLE_COLOR, linewidth=1.1, linestyle=":", alpha=.7, zorder=2)
            plot_trace(ax, trace, color, name, linestyle="--" if name == "Baseline" else "-", show_recovery=name == "Recovery")
            style_axis(ax, trace, limits)
            ax.set_title(metrics_label(trace, name), fontsize=10.5, loc="left", pad=12)
        fig.suptitle(caption, fontsize=14, fontweight="bold", y=.99)
        fig.legend(handles=legend_handles(o is not None), loc="lower center", bbox_to_anchor=(.5, .055), ncol=4, frameon=False, fontsize=9)
        map_caption = ("Evaluation-only navigability map; grey is non-navigable, white is navigable at the recorded height."
                       if key in map_data else "Evaluation-only x-z projection; walls are not shown.")
        fig.text(.5, .015, map_caption, ha="center", fontsize=9, color="#555555")
        fig.subplots_adjust(left=.075, right=.975, top=.84, bottom=.22, wspace=.25)
        stem = f"trajectory_{number:02d}_{case['role']}"
        fig.savefig(output / f"{stem}.png", dpi=180, bbox_inches="tight")
        fig.savefig(output / f"{stem}.pdf", bbox_inches="tight")
        plt.close(fig)
        case["figure_png"] = f"{stem}.png"
        case["figure_pdf"] = f"{stem}.pdf"

    if not cases:
        return
    rows = math.ceil(len(cases) / 2)
    # The overview is authored at its intended report width, rather than using
    # a large canvas whose text becomes tiny when placed in a six-page report.
    fig, axes = plt.subplots(rows, 2, figsize=(6.7, 2.85 * rows), squeeze=False)
    for ax, case in zip(axes.flat, cases):
        b, r = baseline[case["key"]], recovery[case["key"]]
        plot_map(ax, map_data.get(case["key"]))
        plot_trace(ax, b, BASE_COLOR, "Baseline", linestyle="--")
        plot_trace(ax, r, RECOVERY_COLOR, "Recovery")
        style_axis(ax, r, bounds([b, r]))
        title = f"{role_names[case['role']]} | ep. {r['result']['episode_id']}"
        subtitle = (f"SPL {float(b['result']['spl']):.3f} → {float(r['result']['spl']):.3f}; "
                    f"actions {int(b['result']['action_count'])} → {int(r['result']['action_count'])}\n"
                    f"Collision flags {int(b['result']['collisions'])} → {int(r['result']['collisions'])}")
        ax.set_title(title + "\n" + subtitle, fontsize=8.2, loc="left", pad=7)
        ax.set_xlabel("x (m)", fontsize=8.5)
        ax.set_ylabel("z (m)", fontsize=8.5)
        ax.tick_params(labelsize=8)
    for ax in list(axes.flat)[len(cases):]:
        ax.set_visible(False)
    fig.suptitle("Paired navigation trajectories", y=.995, fontsize=12, fontweight="bold")
    fig.legend(handles=legend_handles(include_recovery=False), loc="lower center", bbox_to_anchor=(.5, .055), ncol=3, frameon=False, fontsize=8)
    map_caption = ("Evaluation-only navigability maps where available; grey is non-navigable."
                   if map_data else "World-coordinate projection; walls are not shown.")
    fig.text(.5, .013, map_caption + "\nExplanatory cases selected after evaluation; see full-test metrics.", ha="center", fontsize=8, color="#555555")
    fig.subplots_adjust(left=.10, right=.97, top=.85, bottom=.20, hspace=.65, wspace=.31)
    fig.savefig(output / "trajectories_overview.png", dpi=180, bbox_inches="tight")
    fig.savefig(output / "trajectories_overview.pdf", bbox_inches="tight")
    plt.close(fig)

    # Slide-wide pair of successes/failures keeps evidence legible without
    # shrinking a dense report figure to half a slide.
    for category in ("success", "failure"):
        subset = [case for case in cases if case["category"] == category]
        if not subset:
            continue
        fig, axes = plt.subplots(1, len(subset), figsize=(12, 4.8), squeeze=False)
        for ax, case in zip(axes.flat, subset):
            b, r = baseline[case["key"]], recovery[case["key"]]
            plot_map(ax, map_data.get(case["key"]))
            plot_trace(ax, b, BASE_COLOR, "Baseline", linestyle="--")
            plot_trace(ax, r, RECOVERY_COLOR, "Recovery")
            style_axis(ax, r, bounds([b, r]))
            title = f"{role_names[case['role']]} | episode {r['result']['episode_id']}"
            subtitle = (f"SPL {float(b['result']['spl']):.3f} → {float(r['result']['spl']):.3f} | "
                        f"actions {int(b['result']['action_count'])} → {int(r['result']['action_count'])}\n"
                        f"Collision flags {int(b['result']['collisions'])} → {int(r['result']['collisions'])}")
            ax.set_title(title + "\n" + subtitle, fontsize=12, loc="left", pad=9)
            ax.set_xlabel("World x (m)", fontsize=12)
            ax.set_ylabel("World z (m)", fontsize=12)
            ax.tick_params(labelsize=11)
        fig.legend(handles=legend_handles(include_recovery=False), loc="lower center", bbox_to_anchor=(.5, .055), ncol=6, frameon=False, fontsize=11)
        fig.text(.5, .015, map_caption + " Selected examples; aggregate metrics are reported separately.", ha="center", fontsize=10, color="#555555")
        fig.subplots_adjust(left=.075, right=.98, top=.77, bottom=.23, wspace=.30)
        fig.savefig(output / f"trajectories_{category}es.png" if category == "success" else output / "trajectories_failures.png", dpi=180, bbox_inches="tight")
        fig.savefig(output / f"trajectories_{category}es.pdf" if category == "success" else output / "trajectories_failures.pdf", bbox_inches="tight")
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--baseline-traces", type=Path, default=Path("results/baseline_traces"))
    parser.add_argument("--recovery-traces", type=Path, default=Path("results/recovery_traces"))
    parser.add_argument("--oracle-traces", type=Path)
    parser.add_argument("--maps-dir", type=Path, help="Optional evaluator-exported NPZ navigability maps; never used by a policy")
    parser.add_argument("--output", type=Path, default=Path("results/analysis"))
    parser.add_argument("--splits", default="test_a,test_b,test_c")
    parser.add_argument("--allow-missing", action="store_true", help="Record missing outcome categories instead of failing")
    args = parser.parse_args()
    splits = set(args.splits.split(","))
    baseline = read_traces(args.baseline_traces, "baseline", splits)
    recovery = read_traces(args.recovery_traces, "recovery", splits)
    oracle = read_traces(args.oracle_traces, "oracle", splits) if args.oracle_traces else None
    cases = select_cases(baseline, recovery, oracle)
    coverage = {"recovery_successes": sum(c["category"] == "success" for c in cases),
                "recovery_failures": sum(c["category"] == "failure" for c in cases)}
    coverage["required_categories_satisfied"] = coverage["recovery_successes"] >= 2 and coverage["recovery_failures"] >= 2
    if not coverage["required_categories_satisfied"] and not args.allow_missing:
        raise ValueError(f"Need two observed successes and two observed failures; selected {coverage}. Use --allow-missing to document absent categories.")
    map_data = {}
    for case in cases:
        k = case["key"]
        case["split"] = recovery[k]["split"]
        case["baseline"] = baseline[k]["result"]
        case["recovery"] = recovery[k]["result"]
        case["delta_spl"] = float(recovery[k]["result"]["spl"]) - float(baseline[k]["result"]["spl"])
        case["sources"] = {"baseline": {"path": baseline[k]["_source"], "sha256": baseline[k]["_source_sha256"]},
                           "recovery": {"path": recovery[k]["_source"], "sha256": recovery[k]["_source_sha256"]}}
        if oracle:
            case["oracle"] = oracle[k]["result"]
            case["sources"]["oracle"] = {"path": oracle[k]["_source"], "sha256": oracle[k]["_source_sha256"]}
        occupancy = read_map(args.maps_dir, k)
        if occupancy is not None:
            map_data[k] = occupancy
            case["map"] = occupancy["metadata"]
    plot_cases(cases, baseline, recovery, oracle, args.output, map_data)
    manifest = {"selection_rule": SELECTION_RULE, "paired_episode_count": len(recovery),
                "scope": "Evaluation-only coordinates; no map or geometry supplied to either policy", "coverage": coverage, "cases": cases}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "selected_cases.json").write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"output": str(args.output), "paired_episodes": len(recovery), "mapped_cases": len(map_data), **coverage}))


if __name__ == "__main__":
    main()
