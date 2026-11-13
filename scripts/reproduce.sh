#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
RESULT_DIR="${1:-results/reproduction}"
mkdir -p "$RESULT_DIR"
for method in baseline recovery oracle ablation; do
  bash scripts/run_python.sh scripts/evaluate.py run --method "$method" --controller-config configs/selected_controller.json --output "$RESULT_DIR/$method.csv" > "$RESULT_DIR/$method.log" 2>&1
done
bash scripts/run_python.sh scripts/combine_results.py "$RESULT_DIR/baseline.csv" "$RESULT_DIR/recovery.csv" "$RESULT_DIR/oracle.csv" "$RESULT_DIR/ablation.csv" --output "$RESULT_DIR/test_episodes.csv"
bash scripts/run_python.sh scripts/analyze.py --input "$RESULT_DIR/test_episodes.csv" --output "$RESULT_DIR/analysis"
