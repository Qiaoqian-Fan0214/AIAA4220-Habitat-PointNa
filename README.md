# AIAA 4220 Track 5 (Habitat PointNav): Kinesthetic Pledge-Bug (KPB)

**Team:** Yifan Zhao (50012821), Leyi Wu (50013576), Jinjie Zhang (50013112)  
**Course:** AIAA 4220 Embodied AI, Fall 2026 — Final Simulation Project (Track 5: Habitat)  
**Repository:** https://github.com/Qiaoqian-Fan0214/AIAA4220-Habitat-PointNa

This repository compares the course reactive PointNav baseline against **Kinesthetic Pledge-Bug (KPB)** under Habitat's unmodified two-float `pointgoal_with_gps_compass` observation `(r_t, theta_t)` with zero policy training and a 500-action episode cap.

## Method Summary

Because `MOVE_FORWARD` keeps robot heading fixed while the goal is stationary in world space, differencing consecutive egocentric goal vectors `g_t = (r_t cos theta_t, r_t sin theta_t)` recovers the robot's planar step displacement:

```text
df_t = r_{t-1} cos(theta_{t-1}) - r_t cos(theta_t)
dl_t = r_{t-1} sin(theta_{t-1}) - r_t sin(theta_t)
```

Across all 4,426 Primary-150 KPB forward commands, inferred step length matches true horizontal simulator displacement within `< 0.01 mm` (`0.00033 cm`), and `97.7%` (`1,209/1,238`) of simulator contacts fall outside the free-step box (`df >= 0.92s`, `|dl| <= 0.04s`). On recovery entry, the wall-following side `h in {+1, -1}` reverses any prior hit within `2s`, otherwise uses `sign(dl)` when `|dl| > 0.004s`, falling back to the recent slide direction, goal bearing (`|theta| > 1 deg`), or left (`+1`).

The controller (`src/pointnav/kinesthetic_bug.py`) uses three active states (**navigate**, **probe**, **wall follow**) plus terminal stop. It builds no occupancy map and keeps only three short per-episode histories bounded by the 500-action cap. Linear thresholds scale with step size `s`, commanded turns quantize to integer multiples of the turn angle, and the adaptive wall-check stride obeys:

```text
k_eff(r) = 1                                                                      if r < 2.2 m or in loop zone
k_eff(r) = min(k_stride, 4, max(2, round(1.0 / s)), max(2, floor(r / (6 * s))))   otherwise
```

Thresholds and step-scaling rules were chosen on disjoint training-split development episodes (300- and 600-episode balanced sets) plus 36 synthetic 2-D mazes before final testing.

## Main Results

### Primary Official Test (`test_a`, `test_b`, `test_c`, n = 150)

5,000-draw stratified paired percentile bootstrap (seed `20261112`). Habitat `ShortestPathFollower` (NavMesh Oracle) is reported separately as a privileged upper-bound reference.

| Method / Split | SPL [95% CI] | Success [95% CI] | SoftSPL / Final Dist | Collisions / Actions |
| :--- | :---: | :---: | :---: | :---: |
| Reactive Baseline (Pooled, 150) | 0.727 [0.658, 0.795] | 74.0% [67.3, 80.7] | 0.737 / 1.98 m | 135.1 / 160.1 |
| **KPB (Pooled, 150)** | **0.918 [0.893, 0.941]** | **100.0% [100, 100]\*** | **0.887 / 0.10 m** | **8.3 / 63.2** |
| **Paired KPB − Baseline (150)** | **+0.191 [+0.131, +0.250]** | **+26.0 pp [+19.3, +32.7]** | **+0.150 / -1.88 m** | **-126.8 / -96.9** |
| `test_a` (50): Base / KPB | 0.751 / 0.930 (+0.179) | 76% / 100% | 0.756 / 0.899 | 127.1 / 7.6 col |
| `test_b` (50): Base / KPB | 0.741 / 0.923 (+0.182) | 76% / 100% | 0.760 / 0.894 | 126.6 / 7.5 col |
| `test_c` (50): Base / KPB | 0.689 / 0.901 (+0.213) | 70% / 100% | 0.694 / 0.867 | 151.5 / 9.6 col |
| NavMesh Oracle (privileged ref., 150) | 0.991 [0.976, 0.998] | 99.3% [98.0, 100.0] | 0.964 / 0.11 m | 0.01 / 42.4 |

*\*At 100% success the bootstrap interval collapses to [100, 100], which does not imply zero failure risk on unseen scenes.*

![Primary 150 SPL and Paired Gains](results/report_figures/fig3_primary.png)

### Held-Out Generalization and Stress Tests

Same fixed controller parameters without retuning:

| Evaluation Set / Condition (n) | Baseline (Succ / SPL / Col) | KPB (Succ / SPL / Col) | SPL Gain |
| :--- | :---: | :---: | :---: |
| Follow-up test lists (150) | 75.3% / 0.743 / 124.6 | 100.0% / 0.941 / 7.1 | +0.198 |
| Official validation split (100) | 76.0% / 0.751 / 122.7 | 100.0% / 0.941 / 7.2 | +0.190 |
| Unseen building `apartment_1` (100) | 41.0% / 0.406 / 284.0 | 89.0% / 0.702 / 30.5 | +0.297 |
| Non-sliding physics (Primary 150) | 22.0% / 0.218 / 380.4 | 92.0% / 0.798 / 19.0 | +0.580 |
| Fine kinematics `0.15 m / 15 deg` (Primary 150) | 70.0% / 0.692 / 150.1 | 99.3% / 0.915 / 13.2 | +0.223 |
| Coarse kinematics `0.35 m / 30 deg` (Primary 150) | 70.7% / 0.690 / 129.4 | 100.0% / 0.883 / 6.8 | +0.193 |
| GPS/compass noise `1 cm / 0.5 deg` (Primary 150) | 71.3% / 0.701 / 132.5 | 96.0% / 0.875 / 7.9 | +0.174 |
| GPS/compass noise `2 cm / 1.0 deg` (Primary 150) | 70.7% / 0.694 / 130.5 | 92.7% / 0.806 / 11.0 | +0.112 |
| GPS/compass noise `5 cm / 2.0 deg` (Primary 150) | 63.3% / 0.621 / 136.1 | 86.0% / 0.727 / 11.5 | +0.106 |
| 3-bin depth comparison (Primary 150): reactive / KPB | 56.7% / 0.560 / 95.2 | 99.3% / 0.911 / 7.3 | +0.352 |

Across all 500 held-out and unseen episodes, KPB completes every episode solved by the baseline (solving 148 baseline failures; 68 baseline-solved episodes incur minor SPL overhead from brief probing).

![Representative Success and Failure Trajectories](results/report_figures/fig5_cases.png)

## Offline Verification & Figure Reproduction (No Habitat-Sim Required)

On any Python 3.9+ environment:

```bash
python3 scripts/verify_all.py
python3 scripts/make_report_figures.py
```

`scripts/make_report_figures.py` regenerates `results/report_figures/fig1_baseline.png` through `fig5_cases.png` directly from repository files.

## Linux Habitat-Sim Reproduction

Tested environment: Python 3.9.23, Habitat-Sim 0.3.3, Habitat-Lab 0.3.3, Intel Xeon Platinum 8336C + NVIDIA A800.

```bash
AIAA_CONDA=/path/to/conda bash scripts/setup.sh
bash scripts/run_python.sh -m unittest discover -s tests -v
bash scripts/reproduce.sh results/reproduction_quick --quick   # test_a (50 eps)
bash scripts/reproduce.sh                                      # Primary 150 + bootstrap + checks
HABITAT_GPU_ID=0 bash scripts/run_python.sh scripts/eval_stress_and_frontier.py --output-dir results/repro_stress
```

## Repository Layout

- `src/pointnav/` — Reactive baseline (`controllers.py`), KPB (`kinesthetic_bug.py`), and depth comparators (`kpb_depth.py`)
- `scripts/` — Evaluation, bootstrap analysis, verification (`verify_all.py`), reproduction (`reproduce.sh`), and report figure generation (`make_report_figures.py`)
- `configs/` — Controller configs, episode lists, and environment lock files
- `results/` — Per-episode CSVs, bootstrap summaries, ablations, stress logs, trajectories, case-study maps, and report figures (`results/report_figures/`)
- `deliverables/` — 6-page written report (`report.docx`, `report.pdf`) and 48 s silent demo video (`demo.mp4`)
