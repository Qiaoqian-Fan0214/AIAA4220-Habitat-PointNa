#!/usr/bin/env bash
# Task-local bootstrap continuation. Optional PID is an already-running conda
# installer, not an arbitrary process to stop or modify.
set -euo pipefail
cd "$(dirname "$0")/.."
installer_pid="${1:-}"
if test -n "$installer_pid"; then
  while kill -0 "$installer_pid" 2>/dev/null; do sleep 5; done
fi
test -x .env/bin/python
bash scripts/run_python.sh -m pip install -r requirements-pip.txt
bash scripts/run_python.sh -m pip install -e vendor/habitat-lab/habitat-lab -e .
bash scripts/run_python.sh -m pip check
bash scripts/run_python.sh -m pip freeze > configs/pip-freeze.txt
/root/miniconda3/bin/conda list -p "$PWD/.env" --explicit > configs/conda-explicit.txt
bash scripts/run_python.sh -c 'import habitat, habitat_sim; print("Habitat imports succeeded")'
bash scripts/run_python.sh -m unittest discover -s tests -v
