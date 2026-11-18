"""Freeze the remaining half of the official test split before further rollouts."""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import random


def freeze():
    original = json.loads(Path("configs/episode_lists.json").read_text())
    used = [r for rows in original["sets"].values() for r in rows]
    def geometry(row):
        return (row["scene_id"], tuple(row["start_position"]), tuple(row["start_rotation"]), tuple(row["goal_position"]))
    used_keys = {r["key"] for r in used}
    used_geometry = {geometry(r) for r in used}
    source = original["source_data"]["test"]
    path = Path(source["path"])
    assert hashlib.sha256(path.read_bytes()).hexdigest() == source["sha256"]
    by_scene = defaultdict(list)
    for ep in json.loads(gzip.decompress(path.read_bytes()))["episodes"]:
        row = {k:ep[k] for k in ("scene_id","episode_id","start_position","start_rotation")}
        row.update(key=ep["scene_id"]+"::"+str(ep["episode_id"]), goal_position=ep["goals"][0]["position"])
        if row["key"] not in used_keys and geometry(row) not in used_geometry:
            by_scene[row["scene_id"]].append(row)
    sets = {"followup_a":[],"followup_b":[],"followup_c":[]}
    rng = random.Random(20261118)
    for scene in sorted(by_scene):
        rows = sorted(by_scene[scene],key=lambda r:r["key"])
        assert len(rows)==75
        rng.shuffle(rows)
        for i, name in enumerate(sets):
            sets[name].extend(rows[i::3])
    flat = [r for rows in sets.values() for r in rows]
    assert len({r["key"] for r in flat})==len({geometry(r) for r in flat})==150
    return dict(source_data=original["source_data"], source_splits={s:"test" for s in sets}, sets=sets,
                seed=20261118, primary_comparison="progress minus original recovery on follow-up episodes",
                selection="One fixed rule, development checked before follow-up. Report all outcomes.",
                rule="Three forward displacements <=1 mm, or six individually slow forwards (<3 cm) with net displacement <3 cm.",
                uncertainty="Paired bootstrap by fixed set, 5000 draws, seed 20261118. Same two scenes.")

if __name__ == "__main__":
    with Path("configs/followup_frozen.json").open("x") as out:
        json.dump(freeze(), out, indent=2)
