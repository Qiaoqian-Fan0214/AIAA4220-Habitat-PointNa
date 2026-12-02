#!/usr/bin/env bash
set -euo pipefail
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if test -x "$PROJECT_ROOT/.env/bin/python"; then
  export PATH="$PROJECT_ROOT/.env/bin:$PATH"
  PYTHON_BIN="$PROJECT_ROOT/.env/bin/python"
else
  PYTHON_BIN="${PYTHON_BIN:-python3}"
fi
export PYTHONPATH="$PROJECT_ROOT/src:${PYTHONPATH:-}"
export OMP_NUM_THREADS=4
export OPENBLAS_NUM_THREADS=1
export HABITAT_SIM_LOG=quiet
export MAGNUM_LOG=quiet
export PYTHONUNBUFFERED=1
export HABITAT_GPU_ID="${HABITAT_GPU_ID:-4}"
cd "$PROJECT_ROOT"
exec "$PYTHON_BIN" "$@"
