#!/usr/bin/env python3
"""Analyze paired Habitat PointNav rollouts without dropping failed episodes.

The uncertainty unit is an episode within a fixed evaluation set. Each bootstrap
draw resamples the same episode keys for every method, separately within each
set. It therefore does not establish generalization to unseen scenes. No
training-seed interpretation or p-value is assigned to the three episode sets.

Example:
    python scripts/analyze.py --input results/test_episodes.csv \
        --output results/analysis
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

KEY_COLUMNS = ["scene_id", "episode_id"]
METRICS = [
    "success", "spl", "soft_spl", "distance_to_goal", "collisions",
    "action_count", "path_length", "shortest_path_length", "recovery_count",
    "longest_collision_streak", "wall_seconds",
]
REQUIRED_METRICS = ["success", "spl", "distance_to_goal", "collisions", "action_count"]
METHOD_ORDER = ["baseline", "recovery", "ablation", "kpb", "oracle"]
METHOD_LABELS = {
    "baseline": "Reactive baseline",
    "recovery": "Turn90-Walk8 recovery",
    "ablation": "Recovery ablation",
    "kpb": "Kinesthetic Pledge-Bug (KPB)",
    "oracle": "Oracle upper bound",
}
COLORS = {
    "baseline": "#52677B", "recovery": "#007F77", "ablation": "#B37A15",
    "kpb": "#D1495B", "oracle": "#8A61A5",
}
CAVEATS = [
    "All episodes, including failures, enter Success, SPL and secondary means.",
    "95% percentile intervals resample episodes within each fixed set. The same episode indices are used for all methods.",
    "The pooled estimate weights episodes equally; it does not weight unequal-size sets equally.",
    "The evaluation sets are disjoint episode lists, not neural-network initialization seeds.",
    "Intervals describe episode variability conditional on these scenes and sets. They do not establish unseen-scene generalization.",
    "Per-scene breakdowns are exploratory descriptions. Scene dependence is not removed by episode bootstrap.",
    "SPL measures traveled path length rather than elapsed actions. In-place turns and collisions without displacement need not increase path length.",
    "A bootstrap interval may collapse when every observed outcome is identical. This is not evidence of zero population uncertainty.",
    "The oracle uses privileged path information only as a separately reported upper bound.",
    "wall_seconds depends on shared hardware load and instrumentation and is descriptive only.",
]


def method_order(methods: Sequence[str]) -> List[str]:
    return sorted(set(methods), key=lambda m: (METHOD_ORDER.index(m) if m in METHOD_ORDER else 3, m))


def validate_data(frame: pd.DataFrame) -> pd.DataFrame:
    """Return canonical data or reject malformed, unpaired or leaked episodes."""
    required = ["method", "split", *KEY_COLUMNS, *REQUIRED_METRICS]
    missing = sorted(set(required) - set(frame.columns))
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))
    if frame.empty:
        raise ValueError("No evaluation episodes were supplied")
    frame = frame.copy()
    for name in ["method", "split", *KEY_COLUMNS]:
        if frame[name].isna().any():
            raise ValueError(f"Null identifiers in {name}")
        frame[name] = frame[name].astype(str)
        if frame[name].str.strip().eq("").any():
            raise ValueError(f"Empty identifiers in {name}")
    if frame.duplicated(["method", *KEY_COLUMNS]).any():
        duplicates = frame.loc[frame.duplicated(["method", *KEY_COLUMNS], keep=False), ["method", "split", *KEY_COLUMNS]]
        raise ValueError("Duplicate method/episode records: " + duplicates.head(5).to_json(orient="records"))
    if (frame.groupby(KEY_COLUMNS)["split"].nunique() > 1).any():
        raise ValueError("An episode appears in more than one split; evaluation sets must be disjoint")
    methods = method_order(frame["method"])
    if "baseline" not in methods or "recovery" not in methods:
        raise ValueError("Both baseline and recovery methods are required")
    reference = set(map(tuple, frame.loc[frame.method == "baseline", KEY_COLUMNS].to_numpy()))
    for method in methods:
        keys = set(map(tuple, frame.loc[frame.method == method, KEY_COLUMNS].to_numpy()))
        if keys != reference:
            raise ValueError(f"Unpaired episodes for {method}: {len(reference - keys)} missing and {len(keys - reference)} extra")
    for metric in METRICS:
        if metric not in frame:
            frame[metric] = np.nan
        frame[metric] = pd.to_numeric(frame[metric], errors="raise")
        values = frame[metric].to_numpy(dtype=float)
        if np.isinf(values).any():
            raise ValueError(f"Infinite values in {metric}")
        if metric in REQUIRED_METRICS and not np.isfinite(values).all():
            raise ValueError(f"Missing values in required metric {metric}")
        if np.any(values[np.isfinite(values)] < -1e-8):
            raise ValueError(f"Negative values in {metric}")
    if not frame.success.isin([0, 1]).all():
        raise ValueError("success must be binary 0/1")
    for metric in ["spl", "soft_spl"]:
        if (frame[metric].dropna() > 1 + 1e-6).any():
            raise ValueError(f"{metric} must be in [0, 1]")
    if (frame.spl > frame.success + 1e-6).any():
        raise ValueError("SPL cannot exceed the binary Success indicator")
    for metric in ["collisions", "action_count", "recovery_count", "longest_collision_streak"]:
        values = frame[metric].dropna().to_numpy()
        if not np.allclose(values, np.round(values), rtol=0, atol=1e-8):
            raise ValueError(f"{metric} must contain integer counts")
    if (frame.collisions > frame.action_count).any():
        raise ValueError("collisions cannot exceed action_count")
    if (frame.longest_collision_streak > frame.collisions).any():
        raise ValueError("longest_collision_streak cannot exceed collisions")
    return frame.sort_values(["split", *KEY_COLUMNS, "method"]).reset_index(drop=True)


def stratified_bootstrap(
    values: np.ndarray,
    strata: Sequence[str],
    n_bootstrap: int = 5000,
    seed: int = 20261112,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return means, paired bootstrap means, and per-column finite counts.

    Every row is one episode. Columns may contain different methods or metrics.
    All columns receive exactly the same stratified resampling weights.
    Optional missing values are omitted only in the affected metric's mean.
    """
    values = np.asarray(values, dtype=np.float64)
    if values.ndim == 1:
        values = values[:, None]
    strata = np.asarray(strata, dtype=str)
    if values.ndim != 2 or values.shape[0] != len(strata) or not len(strata):
        raise ValueError("values must have one nonempty row per stratum entry")
    if n_bootstrap < 1:
        raise ValueError("n_bootstrap must be positive")
    if np.isinf(values).any():
        raise ValueError("Bootstrap input contains infinity")
    valid = np.isfinite(values)
    clean = np.where(valid, values, 0.0)
    counts = valid.sum(axis=0)
    means = np.divide(clean.sum(axis=0), counts, out=np.full(values.shape[1], np.nan), where=counts > 0)
    numerators = np.zeros((n_bootstrap, values.shape[1]), dtype=float)
    denominators = np.zeros_like(numerators)
    rng = np.random.default_rng(seed)
    for stratum in sorted(set(strata)):
        indices = np.flatnonzero(strata == stratum)
        n = len(indices)
        # Small chunks bound memory for large episode corpora.
        for start in range(0, n_bootstrap, 128):
            stop = min(start + 128, n_bootstrap)
            picks = indices[rng.integers(0, n, size=(stop - start, n))]
            numerators[start:stop] += clean[picks].sum(axis=1)
            denominators[start:stop] += valid[picks].sum(axis=1)
    draws = np.divide(numerators, denominators, out=np.full_like(numerators, np.nan), where=denominators > 0)
    return means, draws, counts


def finite_number(value: Any) -> Optional[float]:
    return float(value) if np.isfinite(value) else None


def interval(draws: np.ndarray) -> Tuple[Optional[float], Optional[float]]:
    draws = np.asarray(draws)
    finite = draws[np.isfinite(draws)]
    if not len(finite):
        return None, None
    lo, hi = np.quantile(finite, [0.025, 0.975])
    return float(lo), float(hi)


def analyze_group(
    frame: pd.DataFrame, group_type: str, group: str, n_bootstrap: int, seed: int,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    methods = method_order(frame.method)
    base = frame.loc[frame.method == "baseline"].sort_values(KEY_COLUMNS).set_index(KEY_COLUMNS)
    matrices = [frame.loc[frame.method == m].set_index(KEY_COLUMNS).loc[base.index, METRICS].to_numpy(dtype=float) for m in methods]
    values = np.concatenate(matrices, axis=1)
    means, draws, counts = stratified_bootstrap(values, base.split, n_bootstrap, seed)
    summary = []
    for mi, method in enumerate(methods):
        row: Dict[str, Any] = {"group_type": group_type, "group": group, "method": method, "n": len(base)}
        for j, metric in enumerate(METRICS):
            col = mi * len(METRICS) + j
            lo, hi = interval(draws[:, col])
            row.update({f"{metric}_mean": finite_number(means[col]), f"{metric}_ci_low": lo, f"{metric}_ci_high": hi, f"{metric}_n": int(counts[col])})
        summary.append(row)
    differences = []
    baseline_index = methods.index("baseline")
    pairs = [(m, "baseline") for m in methods if m != "baseline"]
    if "kpb" in methods and "recovery" in methods:
        pairs.append(("kpb", "recovery"))
    if "kpb" in methods and "oracle" in methods:
        pairs.append(("kpb", "oracle"))
    for method, ref_method in pairs:
        mi = methods.index(method)
        ri = methods.index(ref_method)
        for j, metric in enumerate(METRICS):
            c1, c0 = mi * len(METRICS) + j, ri * len(METRICS) + j
            # For optional metrics, differences are means of paired complete cases.
            valid_pair = np.isfinite(values[:, c1]) & np.isfinite(values[:, c0])
            if np.all(valid_pair):
                delta_mean = means[c1] - means[c0]
                delta_draws = draws[:, c1] - draws[:, c0]
            elif valid_pair.any():
                delta_values = np.where(valid_pair, values[:, c1] - values[:, c0], np.nan)
                dm, dd, _ = stratified_bootstrap(delta_values, base.split, n_bootstrap, seed)
                delta_mean, delta_draws = dm[0], dd[:, 0]
            else:
                delta_mean, delta_draws = np.nan, np.array([np.nan])
            lo, hi = interval(delta_draws)
            differences.append({
                "group_type": group_type, "group": group, "comparison": f"{method}-{ref_method}",
                "metric": metric, "n_pairs": int(valid_pair.sum()), "mean_difference": finite_number(delta_mean),
                "ci_low": lo, "ci_high": hi,
            })
    return summary, differences


def compute_analysis(frame: pd.DataFrame, n_bootstrap: int = 5000, seed: int = 20261112) -> Dict[str, Any]:
    frame = validate_data(frame)
    summary, differences = analyze_group(frame, "pooled", "all", n_bootstrap, seed)
    for split, part in frame.groupby("split", sort=True):
        rows, deltas = analyze_group(part, "split", str(split), n_bootstrap, seed)
        summary.extend(rows)
        differences.extend(deltas)
    scenes = []
    for (scene, method), part in frame.groupby(["scene_id", "method"], sort=True):
        row = {"scene_id": scene, "method": method, "n": len(part)}
        row.update({f"{m}_mean": finite_number(part[m].mean()) for m in METRICS})
        scenes.append(row)
    breakdown = []
    for method, part in frame.groupby("method", sort=True):
        categories = pd.cut(part.collisions, [-0.5, 0.5, 5.5, 20.5, 100.5, np.inf], labels=["0", "1-5", "6-20", "21-100", "101+"])
        for label, count in categories.value_counts(sort=False).items():
            breakdown.append({"method": method, "collision_count_bin": str(label), "episodes": int(count), "fraction": float(count / len(part))})
    return {
        "analysis": {
            "bootstrap_replicates": n_bootstrap, "bootstrap_seed": seed,
            "confidence_level": 0.95, "bootstrap_method": "paired stratified percentile bootstrap",
            "stratification_column": "split", "pair_key": KEY_COLUMNS,
            "pool_weighting": "equal weight per episode", "methods": method_order(frame.method),
            "n_episodes_per_method": int((frame.method == "baseline").sum()),
            "n_scenes": int(frame.scene_id.nunique()),
            "splits": {str(k): int(v) for k, v in frame.loc[frame.method == "baseline"].groupby("split").size().items()},
            "caveats": list(CAVEATS),
        },
        "summary": summary, "paired_comparisons": differences,
        "by_scene": scenes, "collision_breakdown": breakdown,
    }


def plot_results(frame: pd.DataFrame, result: Dict[str, Any], output: Path) -> None:
    """Create reproducible, publication-sized figures from measured rollouts."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "axes.titlesize": 12,
        "axes.labelsize": 10, "axes.spines.top": False, "axes.spines.right": False,
        "figure.dpi": 120, "savefig.dpi": 220, "pdf.fonttype": 42, "ps.fonttype": 42,
        "axes.titlepad": 10,
    })
    summary = pd.DataFrame(result["summary"])
    pooled = summary.loc[summary.group_type == "pooled"].set_index("method")
    methods = result["analysis"]["methods"]
    colors = [COLORS.get(m, "#6B7280") for m in methods]
    labels = [METHOD_LABELS.get(m, m.replace("_", " ")) for m in methods]
    n = result["analysis"]["n_episodes_per_method"]

    def save(fig: Any, stem: str) -> None:
        for suffix in ["png", "pdf"]:
            fig.savefig(output / f"{stem}.{suffix}", bbox_inches="tight", facecolor="white")
        plt.close(fig)

    def errors(rows: pd.DataFrame, metric: str, scale: float = 1.0) -> np.ndarray:
        avg = rows[f"{metric}_mean"].to_numpy(dtype=float)
        lo = rows[f"{metric}_ci_low"].to_numpy(dtype=float)
        hi = rows[f"{metric}_ci_high"].to_numpy(dtype=float)
        return np.maximum(0, np.vstack([avg - lo, hi - avg])) * scale

    fig, axes = plt.subplots(2, 2, figsize=(10.8, 7.1))
    ordered = pooled.loc[methods]
    for ax, metric, title, ylabel, scale in zip(
        axes.flat, ["success", "spl", "collisions", "action_count"],
        ["Navigation success", "Path efficiency with success", "Collisions per episode", "Actions per episode"],
        ["Success (%)", "SPL", "Mean collisions", "Mean actions"], [100.0, 1.0, 1.0, 1.0],
    ):
        avg = ordered[f"{metric}_mean"].to_numpy(dtype=float) * scale
        bars = ax.bar(np.arange(len(methods)), avg, color=colors, width=0.63,
                      yerr=errors(ordered, metric, scale), capsize=4, error_kw={"elinewidth": 1.1})
        ax.set_xticks(np.arange(len(methods)), [label.replace(" ", "\n", 1) for label in labels])
        ax.set_title(title, loc="left", weight="bold")
        ax.set_ylabel(ylabel)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#E3E7EA", linewidth=0.7)
        ax.set_ylim(bottom=0)
        top = max(ordered[f"{metric}_ci_high"].max() * scale, 0.1)
        ax.set_ylim(0, scale * 1.12 if metric in ["success", "spl"] else top * 1.25)
        if metric in ["success", "spl"]:
            ax.set_yticks(np.linspace(0, scale, 6))
        for bar, value, hi in zip(bars, avg, ordered[f"{metric}_ci_high"].to_numpy(dtype=float) * scale):
            ax.text(bar.get_x() + bar.get_width() / 2, hi + ax.get_ylim()[1] * 0.025,
                    f"{value:.3f}" if metric == "spl" else f"{value:.1f}", ha="center", va="bottom", fontsize=10)
    fig.suptitle(f"PointNav evaluation on {n} fixed episodes per method", x=0.08, ha="left", fontsize=16, weight="bold")
    fig.text(0.08, 0.012, "All episodes included. Error bars: 95% bootstrap intervals, stratified by episode set.", fontsize=9, color="#435261")
    fig.tight_layout(rect=[0, 0.035, 1, 0.95], h_pad=2.3)
    save(fig, "main_results")

    baseline = frame.loc[frame.method == "baseline"].set_index(KEY_COLUMNS).sort_index()
    primary_method = "kpb" if "kpb" in methods else "recovery"
    primary_label = METHOD_LABELS.get(primary_method, primary_method)
    primary = frame.loc[frame.method == primary_method].set_index(KEY_COLUMNS).loc[baseline.index]
    fig, ax = plt.subplots(figsize=(8.6, 6.7))
    split_colors = ["#007F77", "#A66910", "#6773B5", "#993F5B"]
    for i, split in enumerate(sorted(baseline.split.unique())):
        mask = baseline.split == split
        ax.scatter(baseline.loc[mask, "spl"], primary.loc[mask, "spl"], s=34,
                   color=split_colors[i % len(split_colors)], alpha=0.58, edgecolors="white", linewidths=0.4, label=split)
    ax.plot([0, 1], [0, 1], "--", color="#84929B", linewidth=1, zorder=0)
    ax.set(xlim=(-0.035, 1.035), ylim=(-0.035, 1.035), xlabel="Baseline SPL", ylabel=f"{primary_label} SPL")
    ax.set_aspect("equal", adjustable="box")
    ax.set_title("Paired episode outcomes", loc="left", fontsize=16, weight="bold")
    # Keep explanatory text outside the data region, including the important
    # rescued episodes at x=0 and regression cases near (1, 0).
    ax.legend(loc="upper left", bbox_to_anchor=(1.02, 0.55), frameon=False)
    improved = int((primary.spl.to_numpy() > baseline.spl.to_numpy() + 1e-8).sum())
    worse = int((primary.spl.to_numpy() < baseline.spl.to_numpy() - 1e-8).sum())
    tied = n - improved - worse
    joint_failures = int(((baseline.success.to_numpy() == 0) & (primary.success.to_numpy() == 0)).sum())
    ax.text(1.03, 0.97, f"Higher SPL: {improved}\nLower SPL: {worse}\nTied: {tied}\nBoth fail: {joint_failures}", transform=ax.transAxes, va="top", fontsize=10)
    fig.text(0.11, 0.025, f"One point per episode; coincident points overlap. Above the diagonal favors {primary_label}.", fontsize=9, color="#435261")
    fig.subplots_adjust(left=0.11, right=0.73, bottom=0.14, top=0.90)
    save(fig, "paired_spl")

    if "kpb" in methods and "recovery" in methods:
        rec = frame.loc[frame.method == "recovery"].set_index(KEY_COLUMNS).loc[baseline.index]
        kpb = frame.loc[frame.method == "kpb"].set_index(KEY_COLUMNS).loc[baseline.index]
        fig, ax = plt.subplots(figsize=(8.6, 6.7))
        for i, split in enumerate(sorted(baseline.split.unique())):
            mask = baseline.split == split
            ax.scatter(rec.loc[mask, "spl"], kpb.loc[mask, "spl"], s=34,
                       color=split_colors[i % len(split_colors)], alpha=0.58, edgecolors="white", linewidths=0.4, label=split)
        ax.plot([0, 1], [0, 1], "--", color="#84929B", linewidth=1, zorder=0)
        ax.set(xlim=(-0.035, 1.035), ylim=(-0.035, 1.035), xlabel="Turn90-Walk8 recovery SPL", ylabel="Kinesthetic Pledge-Bug (KPB) SPL")
        ax.set_aspect("equal", adjustable="box")
        ax.set_title("Paired outcomes: KPB vs Turn90-Walk8", loc="left", fontsize=16, weight="bold")
        ax.legend(loc="upper left", bbox_to_anchor=(1.02, 0.55), frameon=False)
        imp = int((kpb.spl.to_numpy() > rec.spl.to_numpy() + 1e-8).sum())
        wrs = int((kpb.spl.to_numpy() < rec.spl.to_numpy() - 1e-8).sum())
        td = n - imp - wrs
        jf = int(((rec.success.to_numpy() == 0) & (kpb.success.to_numpy() == 0)).sum())
        ax.text(1.03, 0.97, f"Higher SPL: {imp}\nLower SPL: {wrs}\nTied: {td}\nBoth fail: {jf}", transform=ax.transAxes, va="top", fontsize=10)
        fig.text(0.11, 0.025, "One point per episode; above the diagonal favors Kinesthetic Pledge-Bug (KPB).", fontsize=9, color="#435261")
        fig.subplots_adjust(left=0.11, right=0.73, bottom=0.14, top=0.90)
        save(fig, "paired_spl_vs_recovery")

    include_streak = frame.longest_collision_streak.notna().any()
    metrics = ["collisions", "longest_collision_streak"] if include_streak else ["collisions"]
    fig, axes = plt.subplots(1, len(metrics), figsize=(10.8 if include_streak else 6.8, 4.5), squeeze=False)
    for ax, metric in zip(axes.flat, metrics):
        for method in methods:
            values = np.sort(frame.loc[frame.method == method, metric].dropna().to_numpy())
            if len(values):
                ax.step(np.r_[0, values], np.r_[0, np.arange(1, len(values) + 1) / len(values)], where="post",
                        label=METHOD_LABELS.get(method, method), color=COLORS.get(method, "#6B7280"), linewidth=1.8)
        ax.set(xlabel="Collisions per episode" if metric == "collisions" else "Longest consecutive collision streak",
               ylabel="Fraction of episodes at or below count", ylim=(0, 1.03), xlim=(0, None))
        ax.set_title("Collision count distribution" if metric == "collisions" else "Repeated collision distribution", loc="left", weight="bold")
        ax.grid(color="#E3E7EA", linewidth=0.7)
    axes.flat[0].legend(loc="lower right", frameon=False, fontsize=9)
    fig.text(0.07, 0.01, "Empirical cumulative distributions over all episodes. More mass near zero means fewer collisions.", fontsize=9, color="#435261")
    fig.tight_layout(rect=[0, 0.045, 1, 1], w_pad=2)
    save(fig, "collision_distribution")

    splits = sorted(frame.split.unique())
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.7))
    width = 0.8 / len(methods)
    for ax, metric, scale, ylabel in zip(axes, ["success", "spl"], [100, 1], ["Success (%)", "SPL"]):
        for j, method in enumerate(methods):
            rows = summary.loc[(summary.group_type == "split") & (summary.method == method)].set_index("group").loc[splits]
            xs = np.arange(len(splits)) + (j - (len(methods) - 1) / 2) * width
            ax.bar(xs, rows[f"{metric}_mean"] * scale, width=width * 0.91,
                   color=COLORS.get(method, "#6B7280"), label=METHOD_LABELS.get(method, method),
                   yerr=errors(rows, metric, scale), capsize=2.5, error_kw={"elinewidth": 1})
        ax.set_xticks(np.arange(len(splits)), [f"{s}\n(n={result['analysis']['splits'][s]})" for s in splits])
        ax.set(ylabel=ylabel, ylim=(0, scale * 1.08))
        ax.set_title("Success by episode set" if metric == "success" else "SPL by episode set", loc="left", weight="bold")
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#E3E7EA", linewidth=0.7)
    handles, legend_labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, legend_labels, loc="lower center", ncol=min(len(methods), 4), frameon=False, bbox_to_anchor=(0.5, 0.015))
    fig.tight_layout(rect=[0, 0.1, 1, 1], w_pad=2)
    save(fig, "by_set")


def export_analysis(result: Dict[str, Any], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / "summary.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for key, name in [
        ("summary", "summary.csv"), ("paired_comparisons", "paired_differences.csv"),
        ("by_scene", "by_scene.csv"), ("collision_breakdown", "collision_breakdown.csv"),
    ]:
        pd.DataFrame(result[key]).to_csv(output / name, index=False)
    notes = "Analysis interpretation\n=======================\n\n" + "\n".join(f"- {line}" for line in result["analysis"]["caveats"])
    notes += f"\n\nBootstrap resamples: {result['analysis']['bootstrap_replicates']}\nBootstrap seed: {result['analysis']['bootstrap_seed']}\n"
    (output / "analysis_notes.txt").write_text(notes, encoding="utf-8")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bootstrap", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=20261112)
    parser.add_argument("--splits", nargs="+", help="Explicit splits to include; otherwise all rows in the input are analyzed")
    parser.add_argument("--no-plots", action="store_true", help="Export statistics only, without requiring matplotlib")
    args = parser.parse_args(argv)
    raw = pd.read_csv(args.input, dtype={"method": str, "split": str, "episode_id": str, "scene_id": str})
    if args.splits:
        raw = raw.loc[raw.split.isin(args.splits)].copy()
    frame = validate_data(raw)
    result = compute_analysis(frame, args.bootstrap, args.seed)
    result["analysis"]["input_file"] = str(args.input)
    if any(str(s).lower().startswith("dev") for s in frame.split.unique()):
        result["analysis"]["caveats"].append("Development episodes are included in this input. These results must not be described as held-out test performance.")
    export_analysis(result, args.output)
    if not args.no_plots:
        plot_results(frame, result, args.output)
    columns = ["method", "n", "success_mean", "success_ci_low", "success_ci_high", "spl_mean", "spl_ci_low", "spl_ci_high", "collisions_mean", "action_count_mean"]
    table = pd.DataFrame(result["summary"])
    print(table.loc[table.group_type == "pooled", columns].to_string(index=False))
    print(f"\nSaved paired analysis to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
