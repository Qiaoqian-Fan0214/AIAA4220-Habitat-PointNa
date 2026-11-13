"""Select a primary configuration using DEVELOPMENT episodes only."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--dev-dir", default="results/dev")
p.add_argument("--config-dir", default="configs/candidates")
p.add_argument("--output", default="configs/selected_controller.json")
a = p.parse_args()
manifest = json.loads(Path("configs/episode_lists.json").read_text())
expected_keys = {(r["scene_id"], str(r["episode_id"])) for r in manifest["sets"]["dev"]}
if len(expected_keys) != 30:
    raise ValueError("Frozen protocol requires 30 development episodes")
scores = []
reference_keys = None
for config in sorted(Path(a.config_dir).glob("*.json")):
    result = Path(a.dev_dir) / (config.stem + ".csv")
    rows = list(csv.DictReader(result.open()))
    metadata = json.loads(result.with_suffix(".metadata.json").read_text())
    candidate = json.loads(config.read_text())
    if not metadata.get("completed") or metadata.get("n") != 30 or len(rows) != 30:
        raise ValueError(f"Incomplete development run: {result}")
    if metadata.get("output_sha256") != hashlib.sha256(result.read_bytes()).hexdigest():
        raise ValueError(f"Development CSV hash mismatch: {result}")
    if metadata.get("manifest_sha256") != hashlib.sha256(Path("configs/episode_lists.json").read_bytes()).hexdigest():
        raise ValueError("Development run used a different episode manifest")
    if metadata.get("method") != "recovery" or any(metadata["controller_config"].get(k) != v for k, v in candidate.items()):
        raise ValueError(f"Candidate/configuration mismatch: {config}")
    if not rows or any(row["split"] != "dev" for row in rows):
        raise ValueError("Configuration selection must use nonempty development data only")
    keys = {(r["scene_id"], r["episode_id"]) for r in rows}
    if keys != expected_keys:
        raise ValueError("Development run does not match the frozen development list")
    if len(keys) != len(rows) or (reference_keys is not None and keys != reference_keys):
        raise ValueError("Candidate episode sets are not identical and unique")
    reference_keys = keys
    scores.append({"candidate": config.stem, "n": len(rows),
                   "spl": sum(float(r["spl"]) for r in rows) / len(rows),
                   "success": sum(float(r["success"]) for r in rows) / len(rows),
                   "actions": sum(float(r["action_count"]) for r in rows) / len(rows),
                   "result_sha256": hashlib.sha256(result.read_bytes()).hexdigest()})
scores.sort(key=lambda r: (-r["spl"], -r["success"], r["actions"], r["candidate"]))
chosen = scores[0]["candidate"]
Path(a.output).write_text((Path(a.config_dir) / (chosen + ".json")).read_text())
Path(a.output).with_suffix(".selection.json").write_text(json.dumps(
    {"selection_rule": "maximum dev SPL, then Success, then minimum actions, then candidate name",
     "selected": chosen, "candidates": scores, "test_data_used": False}, indent=2) + "\n")
print(json.dumps(scores, indent=2))
