"""Summarize the primary pair and independently frozen follow-up pairs."""
import csv
import hashlib
import json
from pathlib import Path
from collections import Counter
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "results/followup"
M = ("success","spl","action_count","collisions","recovery_count","distance_to_goal","soft_spl")


def read(path,manifest,method,groups):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    expected = {(r["scene_id"],str(r["episode_id"]),s) for s in groups for r in manifest["sets"][s]}
    d = {(r["scene_id"],r["episode_id"],r["split"]):r for r in rows}
    meta=json.loads(path.with_suffix(".metadata.json").read_text())
    assert set(d)==expected and len(rows)==len(d)==meta["n"]
    assert all(row["method"]==method and int(row["action_count"])<=500 for row in rows)
    assert meta["completed"] and meta["output_sha256"]==hashlib.sha256(path.read_bytes()).hexdigest()
    return d


def stats(rows):
    return {m:float(np.mean([float(r[m]) for r in rows])) for m in M}


def compare(left,right):
    keys=sorted(left)
    assert set(left)==set(right)
    d=np.array([[float(right[k][m])-float(left[k][m]) for m in M] for k in keys])
    rng=np.random.default_rng(20261118)
    indices=[]
    for s in sorted({k[2] for k in keys}):
        ix=[i for i,k in enumerate(keys) if k[2]==s]
        indices.append(rng.choice(ix,(5000,len(ix))))
    draws=d[np.concatenate(indices,axis=1)].mean(axis=1)
    flags={k:(int(float(left[k]["success"])),int(float(right[k]["success"]))) for k in keys}
    groups={}
    for a,b in [(0,1),(1,0),(1,1),(0,0)]:
        group=[k for k in keys if flags[k]==(a,b)]
        groups[f"{a}_to_{b}"]={"n":len(group)}
        if group:
            groups[f"{a}_to_{b}"].update(left=stats([left[k] for k in group]),right=stats([right[k] for k in group]))
    return {"paired":{m:dict(delta=float(d[:,i].mean()),ci95=np.quantile(draws[:,i],[.025,.975]).tolist()) for i,m in enumerate(M)},
            "groups":groups}

if __name__=="__main__":
    primary=json.loads((ROOT/"configs/episode_lists.json").read_text())
    fresh=json.loads((ROOT/"configs/followup_frozen.json").read_text())
    groups=list(fresh["sets"])
    runs={m:read(F/(m+".csv"),fresh,m,groups) for m in ["baseline","recovery","progress"]}
    dev={m:read(p,primary,m,["dev"]) for m,p in [("recovery",ROOT/"results/dev/turn90_walk8.csv"),("progress",F/"dev_progress.csv")]}
    first={m:read(ROOT/("results/test/"+m+".csv"),primary,m,["test_a","test_b","test_c"]) for m in ["baseline","recovery"]}
    record={"original_outcomes":compare(first["baseline"],first["recovery"])["groups"],
            "followup_means":{m:stats(list(d.values())) for m,d in runs.items()},
            "development_means":{m:stats(list(d.values())) for m,d in dev.items()},
            "followup_progress_minus_original":compare(runs["recovery"],runs["progress"])}
    (F/"summary.json").write_text(json.dumps(record,indent=2)+"\n")
    print(record["development_means"],record["followup_means"],record["followup_progress_minus_original"]["paired"])
    print({k:v["n"] for k,v in record["followup_progress_minus_original"]["groups"].items()})
