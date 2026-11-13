#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT_ROOT="$PWD"
AIAA_CONDA="${AIAA_CONDA:-conda}"
export CONDA_PKGS_DIRS="$PROJECT_ROOT/.conda_pkgs"
mkdir -p vendor logs
if ! test -x .env/bin/python; then
  "$AIAA_CONDA" create -y -p "$PROJECT_ROOT/.env" --override-channels -c conda-forge -c aihabitat python=3.9 habitat-sim=0.3.3 headless pip
fi
if ! test -d vendor/habitat-lab; then
  git clone --filter=blob:none --no-checkout --depth 1 --branch stable https://github.com/facebookresearch/habitat-lab.git vendor/habitat-lab
  git -C vendor/habitat-lab sparse-checkout init --cone
  git -C vendor/habitat-lab sparse-checkout set habitat-lab
fi
# Stable resolved on 2026-11-12. Pin instead of tracking a moving label.
git -C vendor/habitat-lab checkout cdbb4880519505adf45fba0f0c0c3a3fd18a2a55
bash scripts/run_python.sh -m pip install -r requirements-pip.txt
bash scripts/run_python.sh -m pip install -e vendor/habitat-lab/habitat-lab -e .
bash scripts/run_python.sh -m habitat_sim.utils.datasets_download --uids habitat_test_scenes habitat_test_pointnav_dataset --data-path data/
bash scripts/run_python.sh -m pip freeze > configs/pip-freeze.txt
"$AIAA_CONDA" list -p "$PROJECT_ROOT/.env" --explicit > configs/conda-explicit.txt
