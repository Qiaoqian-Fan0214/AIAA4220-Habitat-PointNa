#!/usr/bin/env python3
"""Offline 2-float sensor-isolation trace-replay auditor for KPB v2.0.

Replays saved Habitat episode traces (``*.json.gz``) completely offline by
feeding ONLY the 2-float ``pointgoal_with_gps_compass`` vector ``(r, theta)``
into a fresh ``KinestheticPledgeBugController``. Any mismatch between replayed
actions and recorded actions causes a non-zero exit code.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from pointnav.kinesthetic_bug import KPBConfig, make_kpb_controller  # noqa: E402


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(path)


def audit_traces(
    config_path: Path,
    trace_dirs: list[Path],
    method: str = "kpb",
) -> dict:
    cfg_raw = json.loads(config_path.read_text())
    if "cone_schedule_deg" in cfg_raw:
        cfg_raw["cone_schedule_deg"] = tuple(cfg_raw["cone_schedule_deg"])
    cfg = KPBConfig(**cfg_raw)

    trace_files: list[Path] = []
    for d in trace_dirs:
        if not d.exists():
            raise FileNotFoundError(f"Trace directory not found: {d}")
        trace_files.extend(sorted(d.glob("*.json.gz")))
    if not trace_files:
        raise FileNotFoundError(f"No *.json.gz trace files found in: {trace_dirs}")

    episodes_replayed = 0
    steps_replayed = 0
    mismatches: list[dict] = []

    for tf in trace_files:
        data = json.loads(gzip.open(tf, "rt", encoding="utf-8").read())
        ctrl = make_kpb_controller(method, cfg)
        ctrl.reset()
        episodes_replayed += 1
        for step in data["steps"]:
            pg = step["pointgoal"]
            replayed_action = ctrl.act(pg)
            recorded_action = int(step["action"])
            steps_replayed += 1
            if replayed_action != recorded_action:
                mismatches.append({
                    "trace": str(tf.name),
                    "key": data.get("key"),
                    "step": step.get("step"),
                    "recorded_action": recorded_action,
                    "replayed_action": replayed_action,
                })
                if len(mismatches) >= 20:
                    break
        if len(mismatches) >= 20:
            break

    status = "VERIFIED" if episodes_replayed > 0 and not mismatches else "MISMATCH"
    return {
        "status": status,
        "method": method,
        "config_path": _display_path(config_path),
        "config_sha256": sha256_file(config_path),
        "controller_sha256": sha256_file(ROOT / "src" / "pointnav" / "kinesthetic_bug.py"),
        "trace_dirs": [_display_path(d) for d in trace_dirs],
        "episodes_replayed": episodes_replayed,
        "steps_replayed": steps_replayed,
        "action_mismatches": len(mismatches),
        "mismatch_samples": mismatches,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=ROOT / "configs" / "kpb_v2_selected.json",
        help="Path to frozen KPB JSON config.",
    )
    parser.add_argument(
        "--trace-dirs",
        type=Path,
        nargs="+",
        default=[
            ROOT / "results" / "traces" / "primary",
            ROOT / "results" / "traces" / "followup",
        ],
        help="One or more directories containing *.json.gz traces.",
    )
    parser.add_argument("--method", default="kpb")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON output path.")
    args = parser.parse_args()

    result = audit_traces(args.config, args.trace_dirs, method=args.method)
    payload = json.dumps(result, indent=2) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    print(payload, end="")
    return 0 if result["status"] == "VERIFIED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
