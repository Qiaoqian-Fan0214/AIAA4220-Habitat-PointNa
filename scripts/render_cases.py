"""Render the selected explanatory cases with exactly the frozen controllers."""
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
cases = json.loads((root / "results/test/analysis/selected_cases.json").read_text())["cases"]
out = root / "results/videos"
out.mkdir(parents=True, exist_ok=True)
for i, case in enumerate(cases):
    for method in ["baseline", "recovery"]:
        args = ["bash", "scripts/run_python.sh", "scripts/evaluate.py", "run", "--method", method,
                "--splits", case["split"], "--episode-key", case["key"], "--video",
                "--controller-config", "configs/selected_controller.json",
                "--output", str(out / f"case{i+1}_{method}.csv")]
        with (out / f"case{i+1}_{method}.log").open("w") as log:
            subprocess.run(args, cwd=root, stdout=log, stderr=subprocess.STDOUT, check=True)
        subprocess.run(["bash", "scripts/run_python.sh", "scripts/verify_reproduction.py", "--original",
                        f"results/test/{method}.csv", "--rerun", str(out / f"case{i+1}_{method}.csv"),
                        "--output", str(out / f"case{i+1}_{method}.verification.json")], cwd=root, check=True)
