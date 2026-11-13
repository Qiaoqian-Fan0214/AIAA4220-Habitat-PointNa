"""Record actual software/hardware/source provenance without dumping environment secrets."""
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def command(args, cwd=ROOT):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    return {"returncode": result.returncode, "stdout": result.stdout.strip(), "stderr": result.stderr.strip()}


def version(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


data = {
    "recorded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "python": platform.python_version(), "platform": platform.platform(),
    "packages": {name: version(name) for name in ["habitat-sim", "habitat-lab", "numpy", "gym", "hydra-core", "omegaconf", "scipy", "pandas", "matplotlib", "imageio", "imageio-ffmpeg", "pillow"]},
    "hardware": command(["nvidia-smi", "--query-gpu=index,name,driver_version,memory.total", "--format=csv"]),
    "cpu": command(["lscpu"]),
    "project_commit": command(["git", "rev-parse", "HEAD"]),
    "project_status": command(["git", "status", "--porcelain"]),
    "habitat_lab_commit": command(["git", "rev-parse", "HEAD"], ROOT / "vendor/habitat-lab"),
    "pip_check": command([str(ROOT / ".env/bin/python"), "-m", "pip", "check"]),
    "source_sha256": {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                      for folder in ["src", "scripts", "configs"] for path in sorted((ROOT / folder).rglob("*"))
                      if path.is_file() and path.suffix in [".py", ".sh", ".json", ".yaml"]
                      and path.name != "environment_manifest.json"},
    "scene_sha256": {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                     for path in sorted((ROOT / "data/scene_datasets/habitat-test-scenes").glob("*"))
                     if path.suffix in [".glb", ".navmesh"]},
}
target = ROOT / "configs/environment_manifest.json"
target.write_text(json.dumps(data, indent=2) + "\n")
print(target)
