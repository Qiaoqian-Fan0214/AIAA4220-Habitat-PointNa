"""Concatenate raw episode CSVs, refusing duplicated method/episode keys."""
import argparse
import csv
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("inputs", nargs="+")
p.add_argument("--output", required=True)
a = p.parse_args()
rows, keys, columns = [], set(), None
for item in a.inputs:
    reader = csv.DictReader(Path(item).open())
    if columns is not None and reader.fieldnames != columns:
        raise ValueError("CSV schemas differ")
    columns = reader.fieldnames
    for row in reader:
        key = row["method"], row["scene_id"], row["episode_id"]
        if key in keys:
            raise ValueError(f"Duplicate result: {key}")
        keys.add(key)
        rows.append(row)
target = Path(a.output)
target.parent.mkdir(parents=True, exist_ok=True)
with target.open("w", newline="") as out:
    writer = csv.DictWriter(out, fieldnames=columns)
    writer.writeheader()
    writer.writerows(rows)
print(f"Saved {len(rows)} episodes to {target}")
