# Verification and Audit Log — KPB v2.0

**Repository:** https://github.com/Qiaoqian-Fan0214/AIAA4220-Habitat-PointNav (`main`, tag `v2.0-final`)  
**Frozen algorithm commit:** `ddbcc2e`  
**Pinned Habitat runtime:** Python `3.9.23`, `habitat-sim==0.3.3`, `habitat-lab==0.3.3` (`cdbb4880519505adf45fba0f0c0c3a3fd18a2a55`), Intel Xeon Platinum 8336C + NVIDIA A800-SXM4-80GB.

## 1. Verification Summary

| Check | Environment | Command | Observed Result | Record |
| :--- | :--- | :--- | :--- | :--- |
| Syntax & hygiene | macOS + Linux | `python3 scripts/verify_all.py` (Gates 1 & 3) | PASS — all `.py` files compile; 0 hardcoded paths | `results/audit/verify_all_linux.json` |
| Frozen provenance & AST isolation | macOS + Linux | `python3 scripts/verify_all.py` (Gate 2) | PASS — 4/4 frozen SHA-256 match; `kinesthetic_bug.py` imports stdlib + `.controllers` only | `results/audit/verify_all_linux.json` |
| Unit tests (stdlib-only) | macOS (Python 3.9) | `python3 scripts/verify_all.py` (Gate 4) | PASS — `41/41` OK (`test_analysis` skipped without pandas) | `tests/` |
| Unit tests (full) | macOS venv + Linux | `python3 -m unittest discover -s tests -v` | PASS — `52/52` OK, 0 failures, 0 skips | `results/audit/verify_all_linux.json` |
| Offline 2-float trace replay | macOS + Linux | `python3 scripts/audit_trace_isolation.py` | VERIFIED — `300` episodes, `18,538` steps, `0` action mismatches | `results/audit/trace_replay_audit_v2.json` |
| Results consistency | macOS + Linux | `python3 scripts/verify_all.py` (Gate 6) | PASS — 6 numerical CSV↔JSON checks (`atol=1e-9`) + `dev600` shape check + determinism check; 148 rescues / 0 Success regressions vs. baseline across 500 eps | `results/audit/verify_all_linux.json` |
| Live Primary 150 rerun | Linux + Habitat-Sim 0.3.3 | `bash scripts/reproduce.sh results/reproduction_full` | VERIFIED — `750/750` eps × 10 metrics (`0` mismatches, `atol=1e-8`); `150` KPB traces / `9,481` steps / `0` mismatches | `results/audit/reproduction_check_primary_750.json` |
| Live Follow-up 150 rerun | Linux + Habitat-Sim 0.3.3 | `evaluate.py` + `verify_reproduction.py` + `audit_trace_isolation.py` | VERIFIED — `150/150` eps × 10 metrics (`0` mismatches, `atol=1e-8`); `9,057` steps / `0` mismatches | `results/audit/reproduction_check_followup_150.json` |
| Live stress & frontier rerun | Linux + Habitat-Sim 0.3.3 | `scripts/eval_stress_and_frontier.py` (single-draw compass noise fix) | VERIFIED — non-sliding/kinematics/depth reproduce identically; corrected Gaussian noise sweeps saved in `results/stress/` | `results/stress/stress_and_frontier_summary.json` |
| Live Quick 50-ep check | Linux + Habitat-Sim 0.3.3 | `bash scripts/reproduce.sh results/reproduction_quick --quick` | VERIFIED — `50/50` eps × 10 metrics (`0` mismatches); `3,171` steps / `0` mismatches | `results/audit/reproduction_check_kpb_v2.json` |
| Report figure generation | macOS + Linux | `python3 scripts/make_report_figures.py` | PASS — regenerates `fig1_baseline.png`–`fig5_cases.png` and `report_figure_stats.json` (5,000-draw `cohort x scene` CI on `v1` `dev600`) | `results/report_figures/` |
| Manifest checksums | macOS + Linux | `shasum -a 256 -c MANIFEST.sha256` | PASS — every tracked artifact matches SHA-256 | `MANIFEST.sha256` |

## 2. Frozen Core SHA-256 Checksums (`commit ddbcc2e`)

| File | SHA-256 |
| :--- | :--- |
| `src/pointnav/kinesthetic_bug.py` | `bf7f0f1467b50f54dca4ef22ae5f64be49dba58e910c534156fafc995650dcab` |
| `src/pointnav/kpb_depth.py` | `4d4ec2333cd599097ae547381ba565d3f936fdd4b752e5f3a746bddc77bcedb6` |
| `configs/kpb_v2_selected.json` | `cd0a8a05509a37964b487529461197b3711d6773a3d0542652184416d716ecff` |
| `configs/episode_lists.json` | `8d181ccaa299adf7b6be40a5b311474d5953752c70df5d2123129e532727a63d` |

## 3. Re-Run Verification

```bash
shasum -a 256 -c MANIFEST.sha256
python3 scripts/verify_all.py --require-manifest
```

Expected exit status: `0` (`KPB v2.0 FULL VERIFICATION SUITE — PASSED (7/7)`).
