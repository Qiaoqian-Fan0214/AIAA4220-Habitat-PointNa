"""Compare a deterministic rerun to the corresponding original episodes."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--original", required=True)
p.add_argument("--rerun", required=True)
p.add_argument("--output", required=True)
a = p.parse_args()
original = list(csv.DictReader(Path(a.original).open()))
rerun = list(csv.DictReader(Path(a.rerun).open()))
key = lambda r: (r["method"], r["scene_id"], r["episode_id"])
lookup = {key(r): r for r in original}
metrics = ["success", "spl", "soft_spl", "distance_to_goal", "collisions", "action_count",
           "path_length", "shortest_path_length", "recovery_count", "longest_collision_streak"]
differences = []
for row in rerun:
    if key(row) not in lookup:
        raise ValueError(f"Unknown rerun episode {key(row)}")
    ref = lookup[key(row)]
    for metric in metrics:
        if not math.isclose(float(row[metric]), float(ref[metric]), abs_tol=1e-8, rel_tol=0):
            differences.append({"key": key(row), "metric": metric, "original": ref[metric], "rerun": row[metric]})
result = {"verification_status": "VERIFIED" if rerun and not differences else "MISMATCH",
          "scope": "Only the explicitly rerun episodes and listed deterministic metrics; wall time excluded",
          "episodes_verified": len(rerun), "metrics": metrics, "absolute_tolerance": 1e-8,
          "mismatches": differences,
          "original_sha256": hashlib.sha256(Path(a.original).read_bytes()).hexdigest(),
          "rerun_sha256": hashlib.sha256(Path(a.rerun).read_bytes()).hexdigest()}
Path(a.output).write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
if not rerun or differences:
    raise SystemExit(1)
