# AIAA 4220 Track 5 (Habitat PointNav): Kinesthetic Pledge-Bug (KPB v2.0)

**Team:** Yifan Zhao (50012821), Leyi Wu, Jinjie Zhang (50013112)  
**Course:** AIAA 4220 Embodied AI, Fall 2026 — Final Simulation Project (Track 5: Habitat)  
**Repository:** https://github.com/Qiaoqian-Fan0214/AIAA4220-Habitat-PointNav

This repository compares the course reactive PointNav baseline against **Dimensionless Kinesthetic Pledge-Bug (KPB v2.0)** under Habitat's unmodified two-float `pointgoal_with_gps_compass` observation `(r_t, theta_t)` and a zero-training, 500-action budget.

## Method Summary

Because `MOVE_FORWARD` keeps robot heading fixed while the goal is stationary in world space, differencing consecutive egocentric goal vectors `g_t = (r_t cos theta_t, r_t sin theta_t)` recovers the robot's planar step displacement:

```text
df_t = r_{t-1} cos(theta_{t-1}) - r_t cos(theta_t)
dl_t = r_{t-1} sin(theta_{t-1}) - r_t sin(theta_t)
```

Across all 4,426 Primary-150 KPB forward commands, inferred step length matches true horizontal simulator displacement within `< 0.01 mm` (`0.00033 cm`), and `97.7%` (`1,209/1,238`) of simulator-flagged contacts fall outside the free-step box (`df >= 0.92s` and `|dl| <= 0.04s`). Under oblique wall contact, lateral slip selects the probe direction (`hand = +1` left if `dl > 0`, `-1` right if `dl < 0`).

`KinestheticPledgeBugController` (`src/pointnav/kinesthetic_bug.py`, frozen config `configs/kpb_v2_selected.json`) uses three active states (`navigate`, `cone_probe`, `boundary_follow`) plus terminal `stopped`. It builds no occupancy map and keeps only lightweight within-episode lists (`_bf_trail`, `_hit_history`, `_fine_zones`) bounded by the 500-action episode cap. Linear thresholds scale with step size `s`, turn schedules snap to `turn_angle_deg`, and AIMD wall-check stride obeys:

```text
k_eff(r) = 1                                                             if r < 2.2 m or in fine-scan zone
k_eff(r) = min(hug_stride, 4, max(2, round(1.0 / s)), max(2, floor(r / (6 * s))))   otherwise
```

All parameter choices and ablations used disjoint Habitat `train`-split development episodes (`dev300`, `dev600`) and synthetic 2-D mazes before freezing `configs/kpb_v2_selected.json` at commit `ddbcc2e` prior to the reported v2.0 runs. An earlier fixed-meter prototype (`v1`, commit `5297263`) had previously been evaluated on the test splits; `v2.0` matches `v1` within `0.011` SPL across all corpora (`results/ablations/v1_vs_v2_comparison.json`).

## Main Results

### Primary Official Test (`test_a`, `test_b`, `test_c`, n = 150)

5,000-draw stratified paired percentile bootstrap (seed `20261112`). Habitat `ShortestPathFollower` (NavMesh Oracle) is reported separately as a privileged upper-bound reference.

| Method / Split | SPL [95% CI] | Success [95% CI] | Collisions / ep | Actions / ep |
| :--- | :---: | :---: | :---: | :---: |
| Reactive Baseline (Pooled, 150) | 0.727 [0.658, 0.795] | 74.0% [67.3, 80.7] | 135.1 (41 eps >=101) | 160.1 |
| **KPB v2.0 (Pooled, 150)** | **0.918 [0.893, 0.941]** | **100.0% [100, 100]\*** | **8.3 (0 eps >=101)** | **63.2** |
| **Paired KPB − Baseline (150)** | **+0.191 [+0.131, +0.250]** | **+26.0 pp [+19.3, +32.7]** | **-126.8 [-159.0, -94.3]** | **-96.9 [-123.5, -70.0]** |
| `test_a` (50): Base / KPB | 0.751 / 0.930 (+0.179) | 76% / 100% | 127.1 / 7.6 | 152.0 / 63.4 |
| `test_b` (50): Base / KPB | 0.741 / 0.923 (+0.182) | 76% / 100% | 126.6 / 7.5 | 153.6 / 59.3 |
| `test_c` (50): Base / KPB | 0.689 / 0.901 (+0.213) | 70% / 100% | 151.5 / 9.6 | 174.8 / 66.9 |
| NavMesh Oracle (privileged ref., 150) | 0.991 [0.976, 0.998] | 99.3% [98.0, 100.0] | 0.01 | 42.4 |

*\*Bootstrap ceiling collapse at 100% success does not imply zero failure risk.*

### Held-Out Generalization and Zero-Retune Stress Tests

Same frozen `configs/kpb_v2_selected.json` with zero retuning:

| Evaluation Set / Condition (n) | Baseline (Succ / SPL / Col) | KPB v2.0 (Succ / SPL / Col) | SPL Gain |
| :--- | :---: | :---: | :---: |
| Follow-up Official Test (`followup_a/b/c`, 150) | 75.3% / 0.743 / 124.6 | 100.0% / 0.941 / 7.1 | +0.198 |
| Official `val` (100) | 76.0% / 0.751 / 122.7 | 100.0% / 0.941 / 7.2 | +0.190 |
| Unseen 3rd building `apartment_1.glb` (100) | 41.0% / 0.406 / 284.0 | 89.0% / 0.702 / 30.5 | +0.297 |
| Non-sliding `allow_sliding=False` (Primary 150) | 22.0% / 0.218 / 380.4 | 92.0% / 0.798 / 19.0 | +0.580 |
| Fine kinematics `0.15 m / 15 deg` (Primary 150) | 70.0% / 0.692 / 150.1 | 99.3% / 0.915 / 13.2 | +0.223 |
| Coarse kinematics `0.35 m / 30 deg` (Primary 150) | 70.7% / 0.690 / 129.4 | 100.0% / 0.883 / 6.8 | +0.193 |
| GPS/compass noise `2 cm / 1.0 deg` (Primary 150) | 69.3% / 0.681 / 130.3 | 92.0% / 0.810 / 11.0 | +0.129 |
| GPS/compass noise `5 cm / 2.0 deg` (Primary 150) | 63.3% / 0.619 / 129.6 | 84.7% / 0.700 / 11.9 | +0.081 |
| Depth reference `256x256` (Primary 150) | ReactiveDepth: 56.7% / 0.560 / 95.2 | KPB-Depth: 99.3% / 0.911 / 7.3 | +0.352 |

*Note:* Archived raw CSVs and unit tests also retain legacy comparator columns (such as `recovery` / `CollisionRecoveryController`) for backwards compatibility with `scripts/verify_all.py` and `scripts/reproduce.sh`.

## Offline Verification (No Habitat-Sim Required)

On any Python 3.9+ environment:

```bash
python3 scripts/verify_all.py --require-manifest
shasum -a 256 -c MANIFEST.sha256     # Linux: sha256sum -c MANIFEST.sha256
```

This checks Python syntax, SHA-256 checksums of the four frozen core files, AST 2-float sensor isolation, unit tests (`52/52` with `pandas`/`numpy`, `41/41` stdlib-only), offline replay of all 300 official test traces (`18,538/18,538` exact action matches), CSV-to-JSON consistency (`atol=1e-9`), and `MANIFEST.sha256`.

## Linux Habitat-Sim Reproduction

Pinned environment (`configs/environment_manifest.json`, `configs/conda-explicit.txt`, `configs/pip-freeze.txt`): `Python 3.9.23`, `habitat-sim==0.3.3`, `habitat-lab==0.3.3` (`cdbb4880519505adf45fba0f0c0c3a3fd18a2a55`), Intel Xeon Platinum 8336C + NVIDIA A800-SXM4-80GB.

```bash
AIAA_CONDA=/path/to/conda bash scripts/setup.sh
bash scripts/run_python.sh -m unittest discover -s tests -v
bash scripts/reproduce.sh results/reproduction_quick --quick   # test_a (50 eps)
bash scripts/reproduce.sh results/reproduction_full            # Primary 150 + bootstrap + audits
```

## Repository Layout

- `src/pointnav/kinesthetic_bug.py` — Frozen KPB v2.0 controller (stdlib + `.controllers` only)
- `src/pointnav/controllers.py` — Course reactive baseline (`ReactiveController`)
- `src/pointnav/kpb_depth.py` — Depth-frontier comparators (`ReactiveDepth`, `KPB-Depth`)
- `configs/` — Frozen KPB config (`kpb_v2_selected.json`), episode lists, environment locks
- `results/` — Raw CSVs, bootstrap analyses, `dev600` ablations, stress tests, 300 replay traces, unseen `apartment_1` failure cases (`results/unseen_cases/`), report figures (`results/report_figures/`), and audit records (`results/audit/`)
- `deliverables/report.docx`, `deliverables/report.pdf` — 6-page written report (+ uncounted References and 1-page Appendix A)
- `deliverables/demo.mp4` — 48-second silent demonstration video (Castle `#34`, `#71`, `#101` + unseen Apartment `#15`)
- `docs/VERIFICATION_REPORT.md` — Offline and live Linux verification log
