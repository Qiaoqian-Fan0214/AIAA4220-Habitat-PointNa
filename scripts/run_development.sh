#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p results/dev logs
bash scripts/run_python.sh scripts/evaluate.py run --method baseline --splits dev --output results/dev/baseline.csv > logs/dev_baseline.log 2>&1
for candidate in configs/candidates/*.json; do
  name="$(basename "$candidate" .json)"
  bash scripts/run_python.sh scripts/evaluate.py run --method recovery --splits dev --controller-config "$candidate" --output "results/dev/$name.csv" > "logs/dev_$name.log" 2>&1
done
bash scripts/run_python.sh scripts/select_config.py
