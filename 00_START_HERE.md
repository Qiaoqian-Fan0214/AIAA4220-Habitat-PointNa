# Quick Start — AIAA 4220 Track 5 (Habitat PointNav)

**Team:** Yifan Zhao (50012821), Leyi Wu, Jinjie Zhang (50013112)  
**Primary comparison:** Unmodified course reactive baseline vs. Dimensionless Kinesthetic Pledge-Bug (KPB v2.0), using only the 2-float `pointgoal_with_gps_compass` sensor `(r_t, theta_t)` with zero training and a 500-action budget.

## 1. Run Offline Verification & Figure Generation (Python 3.9+)

```bash
python3 scripts/verify_all.py --require-manifest
python3 scripts/make_report_figures.py
```

`verify_all.py` checks:
1. Python compilation across `src/`, `scripts/`, and `tests/`.
2. Bit-for-bit SHA-256 integrity of the 4 frozen core files (`commit ddbcc2e`) and AST 2-float isolation of `src/pointnav/kinesthetic_bug.py`.
3. Code hygiene (no hardcoded local paths).
4. Unit test suite (`52/52` tests with `pandas`/`numpy`; `41/41` stdlib-only).
5. Offline 2-float trace replay across all 300 official test episodes (`18,538/18,538` exact action matches).
6. Six numerical CSV-to-JSON consistency checks (`atol=1e-9`), `dev600` ablation shape check, determinism audit record check, and 0 binary Success regressions vs. baseline across 500 episodes (148 rescued; 68 baseline-solved episodes incur minor SPL overhead).
7. File-by-file `MANIFEST.sha256` checksum check.

## 2. Key Files

| File | Description |
| :--- | :--- |
| `deliverables/report.pdf` / `report.docx` | 6-page written report (+ References + 1-page Appendix A) |
| `deliverables/demo.mp4` | 48-second silent demo (Castle `#34`, `#71`, `#101`, unseen Apartment `#15`) |
| `src/pointnav/kinesthetic_bug.py` | Frozen KPB v2.0 controller (`navigate`, `cone_probe`, `boundary_follow`, `stopped`) |
| `configs/kpb_v2_selected.json` | Frozen dimensionless thresholds (`commit ddbcc2e`) |
| `scripts/make_report_figures.py` | Reproducible generator for `results/report_figures/fig1..fig5.png` |
| `results/primary_test_150.csv` | Raw Primary-150 rollouts (`test_a`, `test_b`, `test_c`) |
| `results/unseen_cases/` | Rendered unseen `apartment_1` failure maps and traces (`#15`, `#25`, `#69`, `#86`) |
| `docs/VERIFICATION_REPORT.md` | Full offline and Linux Habitat-Sim 0.3.3 audit record |

## 3. Linux Habitat-Sim Reproduction (Optional)

```bash
bash scripts/reproduce.sh results/reproduction_quick --quick
bash scripts/reproduce.sh results/reproduction_full
```
