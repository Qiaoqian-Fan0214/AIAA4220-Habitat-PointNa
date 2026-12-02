#!/usr/bin/env bash
# Reproduce KPB v2.0 and all baseline comparators on Habitat-Sim, then run full
# deterministic & sensor-isolation audits.
#
# Usage:
#   bash scripts/reproduce.sh [RESULT_DIR] [--quick]
#
# Default runs all 150 Primary Official Test episodes (test_a, test_b, test_c)
# for baseline, recovery, ablation, kpb (v2.0), and oracle, followed by
# statistical analysis, determinism verification against results/primary/kpb.csv,
# and 2-float trace-replay isolation verification.
# Pass --quick to reproduce test_a (50 episodes) for KPB v2.0 only (~2s).
set -euo pipefail
cd "$(dirname "$0")/.."

RESULT_DIR="${1:-results/reproduction}"
MODE="${2:-full}"
mkdir -p "$RESULT_DIR"

if [ "$MODE" = "--quick" ]; then
  echo "[1/3] Running KPB v2.0 quick reproduction on test_a (50 episodes)..."
  bash scripts/run_python.sh scripts/evaluate.py run \
    --manifest configs/episode_lists.json \
    --splits test_a \
    --method kpb \
    --controller-config configs/kpb_v2_selected.json \
    --output "$RESULT_DIR/kpb_test_a.csv" \
    --overwrite > "$RESULT_DIR/kpb_test_a.log" 2>&1

  echo "[2/3] Verifying determinism against frozen results/primary/kpb.csv (atol=1e-8)..."
  bash scripts/run_python.sh scripts/verify_reproduction.py \
    --original results/primary/kpb.csv \
    --rerun "$RESULT_DIR/kpb_test_a.csv" \
    --output "$RESULT_DIR/reproduction_check.json"

  echo "[3/3] Verifying 2-float sensor-isolation trace replay..."
  bash scripts/run_python.sh scripts/audit_trace_isolation.py \
    --config configs/kpb_v2_selected.json \
    --trace-dirs "$RESULT_DIR/kpb_test_a_traces" \
    --output "$RESULT_DIR/trace_replay_audit.json"
  exit 0
fi

echo "[1/5] Running baseline, recovery, ablation, oracle (Primary 150)..."
for method in baseline recovery ablation oracle; do
  bash scripts/run_python.sh scripts/evaluate.py run \
    --manifest configs/episode_lists.json \
    --splits test_a,test_b,test_c \
    --method "$method" \
    --controller-config configs/selected_controller.json \
    --output "$RESULT_DIR/$method.csv" \
    --overwrite > "$RESULT_DIR/$method.log" 2>&1
done

echo "[2/5] Running KPB v2.0 (Primary 150)..."
bash scripts/run_python.sh scripts/evaluate.py run \
  --manifest configs/episode_lists.json \
  --splits test_a,test_b,test_c \
  --method kpb \
  --controller-config configs/kpb_v2_selected.json \
  --output "$RESULT_DIR/kpb.csv" \
  --overwrite > "$RESULT_DIR/kpb.log" 2>&1

echo "[3/5] Combining CSVs and running 5,000x stratified bootstrap analysis..."
bash scripts/run_python.sh scripts/combine_results.py \
  "$RESULT_DIR/baseline.csv" \
  "$RESULT_DIR/recovery.csv" \
  "$RESULT_DIR/ablation.csv" \
  "$RESULT_DIR/kpb.csv" \
  "$RESULT_DIR/oracle.csv" \
  --output "$RESULT_DIR/primary_test_150.csv"

bash scripts/run_python.sh scripts/analyze.py \
  --input "$RESULT_DIR/primary_test_150.csv" \
  --output "$RESULT_DIR/analysis"

echo "[4/5] Verifying determinism against frozen results/primary_test_150.csv (atol=1e-8)..."
bash scripts/run_python.sh scripts/verify_reproduction.py \
  --original results/primary_test_150.csv \
  --rerun "$RESULT_DIR/primary_test_150.csv" \
  --output "$RESULT_DIR/reproduction_check.json"

echo "[5/5] Verifying 2-float sensor-isolation trace replay on reproduced KPB traces..."
bash scripts/run_python.sh scripts/audit_trace_isolation.py \
  --config configs/kpb_v2_selected.json \
  --trace-dirs "$RESULT_DIR/kpb_traces" \
  --output "$RESULT_DIR/trace_replay_audit.json"

echo "Full reproduction & verification PASSED: $RESULT_DIR"
