#!/usr/bin/env python3
"""Run identical complete Habitat episodes with isolated policy observations.

Simulator pose, maps and geodesics are used by the evaluator only. The baseline
and recovery controllers receive exactly the two-value PointGoal sensor.
"""
from __future__ import annotations

import argparse
import copy
import csv
from contextlib import ExitStack
from dataclasses import asdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import time

import habitat
import numpy as np
from habitat.config import read_write
from habitat.config.default_structured_configs import CollisionsMeasurementConfig, SoftSPLMeasurementConfig
from habitat.tasks.nav.shortest_path_follower import ShortestPathFollower
from omegaconf import OmegaConf

from pointnav.progress_recovery import ProgressRecovery
from pointnav.controllers import ACTION_NAMES, ControllerConfig, make_controller, inferred_translation
from pointnav.kinesthetic_bug import KPBConfig, KPB_ABLATION_OVERRIDES, make_kpb_controller

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "benchmark/nav/pointnav/pointnav_habitat_test.yaml"


def config_for_run(render=False, source_split="test"):
    config = habitat.get_config(CONFIG)
    with read_write(config):
        config.habitat.seed = 20261112
        config.habitat.dataset.split = source_split
        config.habitat.environment.max_episode_steps = 500
        config.habitat.environment.iterator_options.shuffle = False
        config.habitat.environment.iterator_options.cycle = False
        config.habitat.environment.iterator_options.group_by_scene = False
        config.habitat.environment.iterator_options.max_scene_repeat_steps = -1
        config.habitat.environment.iterator_options.max_scene_repeat_episodes = -1
        config.habitat.simulator.habitat_sim_v0.gpu_device_id = int(os.environ.get("HABITAT_GPU_ID", "2"))
        config.habitat.task.measurements.success.success_distance = 0.2
        config.habitat.task.measurements.collisions = CollisionsMeasurementConfig()
        config.habitat.task.measurements.soft_spl = SoftSPLMeasurementConfig()
        if not render:
            config.habitat.simulator.agents.main_agent.sim_sensors = {}
        else:
            config.habitat.simulator.agents.main_agent.sim_sensors.pop("depth_sensor", None)
            config.habitat.simulator.agents.main_agent.sim_sensors.rgb_sensor.width = 512
            config.habitat.simulator.agents.main_agent.sim_sensors.rgb_sensor.height = 384
    return config


def dataset(config):
    return habitat.make_dataset(config.habitat.dataset.type, config=config.habitat.dataset)


def key(ep):
    return str(ep.scene_id) + "::" + str(ep.episode_id)


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare(args):
    cfg = config_for_run()
    ds = dataset(cfg)
    eps = sorted(ds.episodes, key=key)
    if len({key(e) for e in eps}) != len(eps):
        raise ValueError("Dataset contains duplicate scene/episode keys")
    if len(eps) < 100:
        raise ValueError(f"Need >=100 distinct test episodes, found {len(eps)}")
    rng = random.Random(20261112)
    # Sample each scene equally, then distribute its episodes across three sets.
    groups = {name: [] for name in ("dev", "test_a", "test_b", "test_c")}
    scene_ids = sorted({e.scene_id for e in eps})
    target_per_scene = min(150, len(eps)) // len(scene_ids)
    for scene in scene_ids:
        pool = [e for e in eps if e.scene_id == scene]
        rng.shuffle(pool)
        chosen = pool[:target_per_scene]
        for i, name in enumerate(("test_a", "test_b", "test_c")):
            groups[name].extend(chosen[i::3])
    # Develop on official train split; exclude all test keys and identical
    # start/rotation/goal tuples, even if the dataset reuses episode identifiers.
    train = dataset(config_for_run(source_split="train")).episodes
    fingerprint = lambda e: (e.scene_id, tuple(e.start_position), tuple(e.start_rotation), tuple(e.goals[0].position))
    test_keys, test_fingerprints = {key(e) for e in eps}, {fingerprint(e) for e in eps}
    for scene in scene_ids:
        pool = sorted([e for e in train if e.scene_id == scene and key(e) not in test_keys
                       and fingerprint(e) not in test_fingerprints], key=key)
        rng.shuffle(pool)
        groups["dev"].extend(pool[:30 // len(scene_ids)])
    if len(groups["dev"]) != 30:
        raise ValueError("Cannot obtain 30 nonoverlapping development episodes")
    if any(len(groups[name]) != 50 for name in ("test_a", "test_b", "test_c")):
        raise ValueError("This frozen protocol requires exactly 50 episodes in each test set")
    all_keys = [key(e) for values in groups.values() for e in values]
    if len(all_keys) != 180 or len(set(all_keys)) != 180:
        raise ValueError("The 180 development/test episode keys must be distinct")
    source_data = {}
    for source_split in ("train", "test"):
        source_path = cfg.habitat.dataset.data_path.format(split=source_split)
        source_data[source_split] = {"path": source_path, "sha256": sha(source_path)}
    output = {"seed": 20261112, "available_test_episodes": len(eps), "source_config": CONFIG,
              "source_data": source_data,
              "source_splits": {"dev": "train", "test_a": "test", "test_b": "test", "test_c": "test"},
              "sets": {name: [{"key": key(e), "episode_id": str(e.episode_id),
                                "scene_id": e.scene_id, "start_position": list(e.start_position),
                                "start_rotation": list(e.start_rotation), "goal_position": list(e.goals[0].position)}
                               for e in values] for name, values in groups.items()}}
    write_json(args.manifest, output)
    OmegaConf.save(cfg, ROOT / "configs" / "resolved_evaluation.yaml")
    print(json.dumps({k: len(v) for k, v in output["sets"].items()}), flush=True)


def run(args):
    manifest = json.loads(Path(args.manifest).read_text())
    source_splits = {manifest["source_splits"][s] for s in args.splits.split(",")}
    if len(source_splits) != 1:
        raise ValueError("Run development and held-out test splits in separate invocations")
    source_split = next(iter(source_splits))
    source_record = manifest["source_data"][source_split]
    if sha(source_record["path"]) != source_record["sha256"]:
        raise ValueError("Source episode dataset has changed since manifest was frozen")
    cfg = config_for_run(render=args.video, source_split=source_split)
    is_kpb = args.method in KPB_ABLATION_OVERRIDES
    config_values = json.loads(Path(args.controller_config).read_text()) if args.controller_config else {}
    config_values["turn_angle_deg"] = float(cfg.habitat.simulator.turn_angle)
    if is_kpb:
        config_values["step_size_m"] = float(cfg.habitat.simulator.forward_step_size)
        if "cone_schedule_deg" in config_values:
            config_values["cone_schedule_deg"] = tuple(config_values["cone_schedule_deg"])
        kpb_cfg = KPBConfig(**config_values)
        ctrl_cfg = ControllerConfig(turn_angle_deg=float(cfg.habitat.simulator.turn_angle))
    else:
        kpb_cfg = None
        ctrl_cfg = ControllerConfig(**config_values)
    ds = dataset(cfg)
    lookup = {key(e): e for e in ds.episodes}
    requested = []
    for split in args.splits.split(","):
        for row in manifest["sets"][split]:
            if args.episode_key and row["key"] != args.episode_key:
                continue
            requested.append((split, lookup[row["key"]]))
    if args.limit:
        requested = requested[:args.limit]
    if not requested:
        raise ValueError("No requested episodes")
    ds = copy.copy(ds)
    ds.episodes = [ep for _, ep in requested]
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not args.overwrite:
        raise FileExistsError(f"Refusing to overwrite {target}")
    fields = ["method", "split", "episode_id", "scene_id", "success", "spl", "soft_spl",
              "distance_to_goal", "collisions", "action_count", "path_length", "shortest_path_length",
              "recovery_count", "longest_collision_streak", "wall_seconds", "stop_called", "termination",
              "forward_count", "turn_count", "collision_forward_count", "blocked_forward_count"]
    trace_dir = target.parent / (target.stem + "_traces")
    trace_dir.mkdir(exist_ok=True)
    if is_kpb:
        effective = asdict(make_kpb_controller(args.method, kpb_cfg).config)
    else:
        effective = asdict(ctrl_cfg)
        if args.method == "ablation":
            effective["recovery_forward_steps"] = 0
    metadata = {"command": list(os.sys.argv), "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "method": args.method, "controller_config": effective, "dataset_split": cfg.habitat.dataset.split,
                "manifest_sha256": sha(args.manifest), "python": platform.python_version(),
                "policy_source_sha256": sha(ROOT / "src/pointnav/controllers.py"),
                "evaluator_source_sha256": sha(__file__), "n": len(requested),
                "gpu_device_id": int(os.environ.get("HABITAT_GPU_ID", "2"))}
    if args.method == "progress":
        metadata["extension_source_sha256"] = sha(ROOT / "src/pointnav/progress_recovery.py")
    if is_kpb:
        metadata["kpb_source_sha256"] = sha(ROOT / "src/pointnav/kinesthetic_bug.py")
    write_json(target.with_suffix(".metadata.json"), metadata)
    t0 = time.monotonic()
    with ExitStack() as env_stack, target.open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=fields)
        writer.writeheader()
        env, active_scene = None, None
        for index, (split, expected) in enumerate(requested):
            # Habitat-Sim 0.3.3 can segfault when reconfiguring a sensorless
            # simulator across scenes. A fresh Env per contiguous scene block
            # avoids that native reconfiguration path without changing episodes.
            if active_scene != expected.scene_id:
                env_stack.close()
                block = []
                for _, following in requested[index:]:
                    if following.scene_id != expected.scene_id:
                        break
                    block.append(following)
                block_dataset = copy.copy(ds)
                block_dataset.episodes = block
                env = env_stack.enter_context(habitat.Env(config=cfg, dataset=block_dataset))
                active_scene = expected.scene_id
            obs = env.reset()
            ep = env.current_episode
            if key(ep) != key(expected):
                raise AssertionError(f"Episode order mismatch {key(ep)} != {key(expected)}")
            if is_kpb:
                ctrl = make_kpb_controller(args.method, kpb_cfg)
            elif args.method == "progress":
                ctrl = ProgressRecovery(ctrl_cfg)
            elif args.method == "oracle":
                ctrl = None
            else:
                ctrl = make_controller("recovery_no_commit" if args.method == "ablation" else args.method, ctrl_cfg)
            oracle = ShortestPathFollower(env.sim, 0.2, False, stop_on_error=False) if args.method == "oracle" else None
            metrics = env.get_metrics()
            shortest = float(metrics["distance_to_goal"])
            position = np.array(env.sim.get_agent_state().position, dtype=float)
            if args.video:
                from habitat.utils.visualizations import maps
                floor_map = maps.get_topdown_map_from_sim(env.sim, map_resolution=1024)
                lower, upper = env.sim.pathfinder.get_bounds()
                map_name = hashlib.sha256(key(ep).encode()).hexdigest()[:16]
                map_dir = target.parent / "maps"
                map_dir.mkdir(exist_ok=True)
                np.savez_compressed(map_dir / f"{map_name}.npz", grid=floor_map,
                                    lower=np.asarray(lower), upper=np.asarray(upper), height=position[1])
            path_length = 0.0
            trace = {"key": key(ep), "split": split, "method": args.method,
                     "goal": list(ep.goals[0].position), "steps": []}
            start = time.monotonic()
            actions = turns = forwards = collisions = streak = longest = blocked_forwards = 0
            stop_called = False
            frames = []
            while not env.episode_over:
                # Strict observation boundary: no env/sim/map/metric object is
                # passed to either experimental policy.
                pointgoal = [float(v) for v in obs["pointgoal_with_gps_compass"]]
                if oracle is not None:
                    action = oracle.get_next_action(ep.goals[0].position)
                    if action is None:
                        raise RuntimeError(f"Oracle found no action for {key(ep)}")
                    action = int(action)
                    diagnostics = {"state": "oracle"}
                else:
                    action = ctrl.act(pointgoal)
                    diagnostics = ctrl.diagnostics
                if args.video:
                    from PIL import Image, ImageDraw
                    frame = Image.fromarray(obs["rgb"][:, :, :3])
                    draw = ImageDraw.Draw(frame)
                    draw.rectangle([0, 0, 512, 42], fill="black")
                    draw.text((8, 5), f"{args.method} | step {actions} | {diagnostics['state']}", fill="white")
                    draw.text((8, 22), f"goal {pointgoal[0]:.2f}m | collisions {collisions}", fill="white")
                    frames.append(np.asarray(frame))
                obs = env.step(action)
                if action == 1:
                    blocked_forwards += int(inferred_translation(
                        pointgoal, obs["pointgoal_with_gps_compass"]) < ctrl_cfg.blocked_displacement_m)
                next_position = np.array(env.sim.get_agent_state().position, dtype=float)
                path_length += float(np.linalg.norm(next_position - position))
                metrics = env.get_metrics()
                collided = bool(metrics["collisions"]["is_collision"])
                streak = streak + 1 if collided else 0
                longest = max(longest, streak)
                collisions += int(collided)
                actions += 1
                forwards += int(action == 1)
                turns += int(action in (2, 3))
                stop_called = stop_called or action == 0
                trace["steps"].append({"step": actions, "position_before": position.tolist(),
                                       "position": next_position.tolist(), "pointgoal": pointgoal,
                                       "action": action, "collided": collided, "diagnostics": diagnostics})
                position = next_position
            success = float(metrics["success"])
            spl_manual = success * shortest / max(shortest, path_length) if shortest > 0 else success
            if not np.isclose(float(metrics["spl"]), spl_manual, atol=1e-5):
                raise AssertionError(f"SPL reconstruction failed {metrics['spl']} vs {spl_manual}")
            row = {"method": args.method, "split": split, "episode_id": str(ep.episode_id),
                   "scene_id": ep.scene_id, "success": success, "spl": float(metrics["spl"]),
                   "soft_spl": float(metrics["soft_spl"]), "distance_to_goal": float(metrics["distance_to_goal"]),
                   "collisions": collisions, "action_count": actions, "path_length": path_length,
                   "shortest_path_length": shortest, "recovery_count": ctrl.recovery_count if ctrl else 0,
                   "longest_collision_streak": longest, "wall_seconds": time.monotonic() - start,
                   "stop_called": int(stop_called), "termination": "stop" if stop_called else "timeout",
                   "forward_count": forwards, "turn_count": turns,
                   "collision_forward_count": sum(s["collided"] and s["action"] == 1 for s in trace["steps"]),
                   "blocked_forward_count": blocked_forwards}
            trace["result"] = row
            writer.writerow(row)
            out.flush()
            name = hashlib.sha256(key(ep).encode()).hexdigest()[:16]
            with gzip.open(trace_dir / f"{name}.json.gz", "wt") as handle:
                json.dump(trace, handle, allow_nan=False)
            if args.video:
                import imageio.v2 as imageio
                imageio.mimwrite(target.parent / f"{args.method}_{name}.mp4", frames, fps=15,
                                codec="libx264", quality=8, macro_block_size=16)
            print(json.dumps({"index": index + 1, "total": len(requested), **row}), flush=True)
    metadata["wall_seconds"] = time.monotonic() - t0
    metadata["completed"] = True
    metadata["output_sha256"] = sha(target)
    write_json(target.with_suffix(".metadata.json"), metadata)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "run"])
    parser.add_argument("--manifest", default="configs/episode_lists.json")
    parser.add_argument(
        "--method",
        default="baseline",
        choices=["baseline", "recovery", "oracle", "ablation", "progress", *sorted(KPB_ABLATION_OVERRIDES.keys())],
    )
    parser.add_argument("--controller-config")
    parser.add_argument("--splits", default="test_a,test_b,test_c")
    parser.add_argument("--output", default="results/baseline.csv")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--episode-key")
    parser.add_argument("--video", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    os.chdir(ROOT)
    prepare(args) if args.command == "prepare" else run(args)


if __name__ == "__main__":
    main()
