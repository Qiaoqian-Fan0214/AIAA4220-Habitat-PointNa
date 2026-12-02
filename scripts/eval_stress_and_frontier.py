#!/usr/bin/env python3
"""Reproducible stress-test & sensor-modality frontier evaluator for KPB v2.0.

Runs strictly frozen controllers on the official primary test set (test_a/b/c,
150 episodes) across:
  1. Strict non-sliding physics (allow_sliding=False)
  2. Zero-retuning kinematics transfer:
     - small step / coarse turn: forward_step_size=0.15m, turn_angle=15 deg
     - large step / wide turn:   forward_step_size=0.35m, turn_angle=30 deg
  3. PointGoal Gaussian sensor-noise robustness:
     - (sigma_r, sigma_theta_deg) in {(0.01m, 0.5 deg), (0.02m, 1.0 deg), (0.05m, 2.0 deg)}
  4. Track 5 #2 Sensor-Modality Frontier (256x256 depth):
     - reactive_depth (standalone 3-bin depth avoidance)
     - kpb_depth (narrow-beam 3-bin depth + KPB v2.0 topology)
"""

from __future__ import annotations

import copy
import json
import math
import os
import random
import time
from contextlib import ExitStack
from pathlib import Path

import habitat
import numpy as np
import pandas as pd
from habitat.config import read_write
from habitat.config.default_structured_configs import CollisionsMeasurementConfig, SoftSPLMeasurementConfig
from habitat.tasks.nav.shortest_path_follower import ShortestPathFollower

from pointnav.controllers import ControllerConfig, make_controller
from pointnav.kinesthetic_bug import KPBConfig, make_kpb_controller
from pointnav.kpb_depth import (
    KPBDepthConfig,
    KPBDepthController,
    ReactiveDepthController,
    extract_narrow_3bin_depth,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "benchmark/nav/pointnav/pointnav_habitat_test.yaml"


def load_primary_episodes(manifest_path: Path, splits=("test_a", "test_b", "test_c")):
    manifest = json.loads(manifest_path.read_text())
    cfg = make_sim_config(use_depth=False)
    ds = habitat.make_dataset(cfg.habitat.dataset.type, config=cfg.habitat.dataset)
    lookup = {f"{e.scene_id}::{e.episode_id}": e for e in ds.episodes}
    requested = []
    for sp in splits:
        for row in manifest["sets"][sp]:
            requested.append((sp, lookup[row["key"]]))
    return requested


def make_sim_config(
    use_depth: bool = False,
    allow_sliding: bool = True,
    step_size: float = 0.25,
    turn_angle: int = 10,
):
    cfg = habitat.get_config(CONFIG)
    with read_write(cfg):
        cfg.habitat.seed = 20261112
        cfg.habitat.dataset.split = "test"
        cfg.habitat.environment.max_episode_steps = 500
        cfg.habitat.environment.iterator_options.shuffle = False
        cfg.habitat.environment.iterator_options.cycle = False
        cfg.habitat.environment.iterator_options.group_by_scene = False
        cfg.habitat.environment.iterator_options.max_scene_repeat_steps = -1
        cfg.habitat.environment.iterator_options.max_scene_repeat_episodes = -1
        cfg.habitat.simulator.habitat_sim_v0.gpu_device_id = int(os.environ.get("HABITAT_GPU_ID", "2"))
        cfg.habitat.simulator.habitat_sim_v0.allow_sliding = allow_sliding
        cfg.habitat.simulator.forward_step_size = float(step_size)
        cfg.habitat.simulator.turn_angle = int(turn_angle)
        cfg.habitat.task.measurements.success.success_distance = 0.2
        cfg.habitat.task.measurements.collisions = CollisionsMeasurementConfig()
        cfg.habitat.task.measurements.soft_spl = SoftSPLMeasurementConfig()
        if use_depth:
            cfg.habitat.simulator.agents.main_agent.sim_sensors.pop("rgb_sensor", None)
        else:
            cfg.habitat.simulator.agents.main_agent.sim_sensors = {}
    return cfg


def eval_condition(
    condition: str,
    cfg,
    requested,
    method_specs,
    noise_r: float = 0.0,
    noise_deg: float = 0.0,
    use_depth: bool = False,
):
    rows = []
    # Group contiguous episodes by scene for safe Habitat-Sim execution
    scenes = []
    for _, ep in requested:
        if ep.scene_id not in scenes:
            scenes.append(ep.scene_id)

    for mname, fn in method_specs:
        t0 = time.monotonic()
        rng = random.Random(20261202)
        for sc in scenes:
            sc_items = [(sp, ep) for sp, ep in requested if ep.scene_id == sc]
            ds_sub = habitat.Dataset()
            ds_sub.episodes = [ep for _, ep in sc_items]
            with habitat.Env(config=cfg, dataset=ds_sub) as env:
                oracle = ShortestPathFollower(env.sim, 0.2, False, stop_on_error=False) if mname == "oracle" else None
                for sp, ep in sc_items:
                    obs = env.reset()
                    ctrl = fn() if fn is not None else None
                    steps = col = longest = streak = 0
                    while not env.episode_over:
                        pg = [float(v) for v in obs["pointgoal_with_gps_compass"]]
                        if noise_r > 0.0 or noise_deg > 0.0:
                            nr = max(0.0, pg[0] + rng.gauss(0.0, noise_r))
                            na = math.atan2(
                                math.sin(pg[1] + math.radians(rng.gauss(0.0, noise_deg))),
                                math.cos(pg[1] + math.radians(rng.gauss(0.0, noise_deg))),
                            )
                            pg_obs = [nr, na]
                        else:
                            pg_obs = pg
                        if oracle is not None:
                            try:
                                a = oracle.get_next_action(ep.goals[0].position)
                                if a is None:
                                    a = 0
                            except Exception:
                                a = 0
                        elif use_depth:
                            d3 = extract_narrow_3bin_depth(obs["depth"])
                            a = ctrl.act_with_depth(pg_obs, d3)
                        else:
                            a = ctrl.act(pg_obs)
                        obs = env.step(int(a))
                        m = env.get_metrics()
                        c = bool(m["collisions"]["is_collision"])
                        streak = streak + 1 if c else 0
                        longest = max(longest, streak)
                        col += int(c)
                        steps += 1
                    m = env.get_metrics()
                    rows.append({
                        "condition": condition,
                        "method": mname,
                        "split": sp,
                        "episode_id": str(ep.episode_id),
                        "scene_id": ep.scene_id,
                        "success": float(m["success"]),
                        "spl": float(m["spl"]),
                        "soft_spl": float(m["soft_spl"]),
                        "distance_to_goal": float(m["distance_to_goal"]),
                        "collisions": col,
                        "action_count": steps,
                        "recovery_count": getattr(ctrl, "recovery_count", 0) if ctrl is not None else 0,
                        "longest_collision_streak": longest,
                    })
        df_m = pd.DataFrame([r for r in rows if r["method"] == mname])
        dt = time.monotonic() - t0
        print(
            f"[{condition:22s} | {mname:15s}] n={len(df_m)} ({dt:4.1f}s) | "
            f"Succ={df_m.success.mean()*100:6.2f}% ({int(df_m.success.sum()):3d}/{len(df_m)}) | "
            f"SPL={df_m.spl.mean():.4f} | SoftSPL={df_m.soft_spl.mean():.4f} | "
            f"Col={df_m.collisions.mean():6.2f} | Act={df_m.action_count.mean():6.2f} | d={df_m.distance_to_goal.mean():.3f}",
            flush=True,
        )
    return rows


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "results" / "stress",
        help="Directory to write stress_and_frontier_primary_150.csv and summary JSON.",
    )
    args = parser.parse_args()
    os.chdir(ROOT)
    out_dir = args.output_dir if args.output_dir.is_absolute() else (ROOT / args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    requested = load_primary_episodes(ROOT / "configs" / "episode_lists.json")

    rec_d = json.loads((ROOT / "configs" / "selected_controller.json").read_text())
    kpb_d = json.loads((ROOT / "configs" / "kpb_v2_selected.json").read_text())
    kpb_d["cone_schedule_deg"] = tuple(kpb_d["cone_schedule_deg"])

    def mk_rec(turn_deg=10.0):
        d = dict(rec_d, turn_angle_deg=float(turn_deg))
        return ControllerConfig(**d)

    def mk_kpb(step_m=0.25, turn_deg=10.0):
        d = dict(kpb_d, step_size_m=float(step_m), turn_angle_deg=float(turn_deg))
        return KPBConfig(**d)

    all_rows = []

    # 1. Strict Non-Sliding Physics (allow_sliding=False)
    print("\n=== STRESS 1: STRICT NON-SLIDING PHYSICS (allow_sliding=False, Primary 150) ===", flush=True)
    cfg_ns = make_sim_config(allow_sliding=False)
    all_rows.extend(eval_condition("allow_sliding_false", cfg_ns, requested, [
        ("baseline", lambda: make_controller("baseline", mk_rec(10.0))),
        ("recovery", lambda: make_controller("recovery", mk_rec(10.0))),
        ("kpb_v2", lambda: make_kpb_controller("kpb", mk_kpb(0.25, 10.0))),
        ("oracle", None),
    ]))

    # 2. Kinematics Transfer (zero retuning!)
    print("\n=== STRESS 2A: KINEMATICS TRANSFER (step=0.15m, turn=15 deg, Primary 150) ===", flush=True)
    cfg_k1 = make_sim_config(step_size=0.15, turn_angle=15)
    all_rows.extend(eval_condition("kinematics_s15_t15", cfg_k1, requested, [
        ("baseline", lambda: make_controller("baseline", mk_rec(15.0))),
        ("recovery", lambda: make_controller("recovery", mk_rec(15.0))),
        ("kpb_v2", lambda: make_kpb_controller("kpb", mk_kpb(0.15, 15.0))),
    ]))

    print("\n=== STRESS 2B: KINEMATICS TRANSFER (step=0.35m, turn=30 deg, Primary 150) ===", flush=True)
    cfg_k2 = make_sim_config(step_size=0.35, turn_angle=30)
    all_rows.extend(eval_condition("kinematics_s35_t30", cfg_k2, requested, [
        ("baseline", lambda: make_controller("baseline", mk_rec(30.0))),
        ("recovery", lambda: make_controller("recovery", mk_rec(30.0))),
        ("kpb_v2", lambda: make_kpb_controller("kpb", mk_kpb(0.35, 30.0))),
    ]))

    # 3. GPS/Compass Sensor Noise Sweep
    print("\n=== STRESS 3: POINTGOAL GAUSSIAN NOISE SWEEP (Primary 150) ===", flush=True)
    cfg_std = make_sim_config()
    for tag, sr, sd in [
        ("noise_1cm_0.5deg", 0.01, 0.5),
        ("noise_2cm_1.0deg", 0.02, 1.0),
        ("noise_5cm_2.0deg", 0.05, 2.0),
    ]:
        all_rows.extend(eval_condition(tag, cfg_std, requested, [
            ("baseline", lambda: make_controller("baseline", mk_rec(10.0))),
            ("recovery", lambda: make_controller("recovery", mk_rec(10.0))),
            ("kpb_v2", lambda: make_kpb_controller("kpb", mk_kpb(0.25, 10.0))),
        ], noise_r=sr, noise_deg=sd))

    # 4. Track 5 #2 Sensor-Modality Frontier (256x256 depth)
    print("\n=== STRESS 4: TRACK 5 #2 DEPTH SENSOR FRONTIER (Primary 150) ===", flush=True)
    cfg_dp = make_sim_config(use_depth=True)
    all_rows.extend(eval_condition("depth_frontier", cfg_dp, requested, [
        ("reactive_depth", lambda: ReactiveDepthController(clear_m=0.45)),
        ("kpb_depth", lambda: KPBDepthController(mk_kpb(0.25, 10.0), KPBDepthConfig(nav_clear_m=0.40, probe_clear_m=0.38, bf_hug_clear_m=0.36))),
    ], use_depth=True))

    df_all = pd.DataFrame(all_rows)
    df_all.to_csv(out_dir / "stress_and_frontier_primary_150.csv", index=False)

    summary = []
    for (cond, meth), g in df_all.groupby(["condition", "method"], sort=False):
        summary.append({
            "condition": cond, "method": meth, "n": int(len(g)),
            "success_mean": float(g.success.mean()), "spl_mean": float(g.spl.mean()),
            "soft_spl_mean": float(g.soft_spl.mean()), "collisions_mean": float(g.collisions.mean()),
            "action_count_mean": float(g.action_count.mean()), "distance_to_goal_mean": float(g.distance_to_goal.mean()),
        })
    (out_dir / "stress_and_frontier_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nSaved stress & frontier results to {out_dir}", flush=True)


if __name__ == "__main__":
    main()
