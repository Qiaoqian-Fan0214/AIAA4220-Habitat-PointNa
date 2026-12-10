# AIAA 4220 Track 5 (Habitat PointNav): Kinesthetic Pledge-Bug (KPB v2.0)

**Team:** Yifan Zhao (50012821), Leyi Wu, Jinjie Zhang (50013112)  
**Course:** AIAA 4220 Embodied AI, Fall 2026 — Final Simulation Project (Track 5: Habitat)  
**Repository:** https://github.com/Qiaoqian-Fan0214/AIAA4220-Habitat-PointNa

This repository compares the course reactive PointNav baseline against **Dimensionless Kinesthetic Pledge-Bug (KPB v2.0)** under Habitat's unmodified two-float `pointgoal_with_gps_compass` observation `(r_t, theta_t)` with zero policy training and a 500-action episode budget.

## Method Summary

Because `MOVE_FORWARD` keeps robot heading fixed while the goal is stationary in world space, differencing consecutive egocentric goal vectors `g_t = (r_t cos theta_t, r_t sin theta_t)` recovers the robot's planar step displacement:

```text
df_t = r_{t-1} cos(theta_{t-1}) - r_t cos(theta_t)
dl_t = r_{t-1} sin(theta_{t-1}) - r_t sin(theta_t)
```

Across all 4,426 Primary-150 KPB forward commands, inferred step length matches true horizontal simulator displacement within `< 0.01 mm` (`0.00033 cm`), and `97.7%` (`1,209/1,238`) of simulator-flagged contacts fall outside the free-step box (`df >= 0.92s` and `|dl| <= 0.04s`). On recovery entry (`_choose_primary_hand`), handedness `h in {+1, -1}` reverses the prior hand if revisiting within `2s` of an earlier hit, otherwise uses `sign(dl)` when `|dl| > 0.004s`, falling back to the recent slide sign, goal bearing sign (`|theta| > 1 deg`), or `+1` (left).

`KinestheticPledgeBugController` (`src/pointnav/kinesthetic_bug.py`, frozen config `configs/kpb_v2_selected.json`) uses three active states (`navigate`, `cone_probe`, `boundary_follow`) plus terminal `stopped`. It builds no occupancy map and keeps only lightweight within-episode lists (`_bf_trail`, `_hit_history`, `_fine_zones`) bounded by the 500-action cap. Linear thresholds scale with step size `s`, commanded turns quantize to integer multiples of `turn_angle_deg`, and AIMD wall-check stride obeys (`fine_scan` latches at recovery entry inside a `2.5 m` loop zone or upon loop detection, and resets at the next recovery entry outside):

```text
k_eff(r) = 1                                                                      if r < 2.2 m or fine_scan
k_eff(r) = min(hug_stride, 4, max(2, round(1.0 / s)), max(2, floor(r / (6 * s)))) otherwise
```

Parameter selection and scaling checks used disjoint Habitat `train`-split development episodes (`dev300`, `dev600`) and synthetic 2-D mazes before freezing `configs/kpb_v2_selected.json` at commit `ddbcc2e` prior to the reported v2.0 runs. Earlier fixed-meter prototype `v1` (`5297263`) and seven `v1` single-component diagnostic runs (`results/ablations/primary_ablations_150.csv`) had been evaluated on the test lists without guiding parameter selection; `v2.0` matches `v1` within `0.011` SPL across all corpora (`results/ablations/v1_vs_v2_comparison.json`).

## Main Results

### Primary Official Test (`test_a`, `test_b`, `test_c`, n = 150)

5,000-draw stratified paired percentile bootstrap (seed `20261112`). Habitat `ShortestPathFollower` (NavMesh Oracle) is reported separately as a privileged upper-bound reference.

| Method / Split | SPL [95% CI] | Success [95% CI] | SoftSPL / Final Dist | Collisions / Actions |
| :--- | :---: | :---: | :---: | :---: |
| Reactive Baseline (Pooled, 150) | 0.727 [0.658, 0.795] | 74.0% [67.3, 80.7] | 0.737 / 1.98 m | 135.1 / 160.1 |
| **KPB v2.0 (Pooled, 150)** | **0.918 [0.893, 0.941]** | **100.0% [100, 100]\*** | **0.887 / 0.10 m** | **8.3 / 63.2** |
| **Paired KPB − Baseline (150)** | **+0.191 [+0.131, +0.250]** | **+26.0 pp [+19.3, +32.7]** | **+0.150 / -1.88 m** | **-126.8 / -96.9** |
| `test_a` (50): Base / KPB | 0.751 / 0.930 (+0.179) | 76% / 100% | 0.756 / 0.899 | 127.1 / 7.6 col |
| `test_b` (50): Base / KPB | 0.741 / 0.923 (+0.182) | 76% / 100% | 0.760 / 0.894 | 126.6 / 7.5 col |
| `test_c` (50): Base / KPB | 0.689 / 0.901 (+0.213) | 70% / 100% | 0.694 / 0.867 | 151.5 / 9.6 col |
| NavMesh Oracle (privileged ref., 150) | 0.991 [0.976, 0.998] | 99.3% [98.0, 100.0] | 0.964 / 0.11 m | 0.01 / 42.4 |

*\*Bootstrap ceiling collapse at 100% success does not imply zero failure risk.*

![Primary 150 SPL and Paired Gains](results/report_figures/fig3_primary.png)

### Held-Out Generalization and Zero-Retune Stress Tests

Same frozen `configs/kpb_v2_selected.json` with zero retuning (noise stress uses single-draw Gaussian perturbations on `r` and `theta`):

| Evaluation Set / Condition (n) | Baseline (Succ / SPL / Col) | KPB v2.0 (Succ / SPL / Col) | SPL Gain |
| :--- | :---: | :---: | :---: |
| Follow-up Official Test (`followup_a/b/c`, 150) | 75.3% / 0.743 / 124.6 | 100.0% / 0.941 / 7.1 | +0.198 |
| Official `val` (100) | 76.0% / 0.751 / 122.7 | 100.0% / 0.941 / 7.2 | +0.190 |
| Unseen 3rd building `apartment_1.glb` (100) | 41.0% / 0.406 / 284.0 | 89.0% / 0.702 / 30.5 | +0.297 |
| Non-sliding `allow_sliding=False` (Primary 150) | 22.0% / 0.218 / 380.4 | 92.0% / 0.798 / 19.0 | +0.580 |
| Fine kinematics `0.15 m / 15 deg` (Primary 150) | 70.0% / 0.692 / 150.1 | 99.3% / 0.915 / 13.2 | +0.223 |
| Coarse kinematics `0.35 m / 30 deg` (Primary 150) | 70.7% / 0.690 / 129.4 | 100.0% / 0.883 / 6.8 | +0.193 |
| GPS/compass noise `1 cm / 0.5 deg` (Primary 150) | 71.3% / 0.701 / 132.5 | 96.0% / 0.875 / 7.9 | +0.174 |
| GPS/compass noise `2 cm / 1.0 deg` (Primary 150) | 70.7% / 0.694 / 130.5 | 92.7% / 0.806 / 11.0 | +0.112 |
| GPS/compass noise `5 cm / 2.0 deg` (Primary 150) | 63.3% / 0.621 / 136.1 | 86.0% / 0.727 / 11.5 | +0.106 |
| Depth ref. (3-bin of 256×256, Primary 150) | ReactiveDepth: 56.7% / 0.560 / 95.2 | KPB-Depth: 99.3% / 0.911 / 7.3 | +0.352 |

Across all 500 held-out and unseen episodes, KPB v2.0 has **0 binary Success regressions** vs. baseline (148 baseline failures rescued; 68 baseline-solved episodes incur minor SPL overhead from probing/detours).

![Representative Success and Failure Trajectories](results/report_figures/fig5_cases.png)

*Note:* Archived raw CSVs and unit tests also retain legacy comparator columns (`recovery` / `CollisionRecoveryController`) for backwards compatibility with `scripts/verify_all.py` and `scripts/reproduce.sh`.

## Offline Verification & Figure Reproduction (No Habitat-Sim Required)

On any Python 3.9+ environment (standard library for gates 1–3, 5–7 and 41 tests; `numpy`/`pandas`/`matplotlib` for all 52 tests and figures):

```bash
python3 scripts/verify_all.py --require-manifest
shasum -a 256 -c MANIFEST.sha256     # Linux: sha256sum -c MANIFEST.sha256
python3 scripts/make_report_figures.py
```

`scripts/make_report_figures.py` regenerates `results/report_figures/fig1_baseline.png` through `fig5_cases.png` and `report_figure_stats.json` (including the 5,000-draw `cohort x scene` stratified bootstrap on `v1` `dev600_ablation.json`) directly from repository files.

## Linux Habitat-Sim Reproduction

Pinned runtime (`configs/environment_manifest.json`, `configs/conda-explicit.txt`, `configs/pip-freeze.txt`): `Python 3.9.23`, `habitat-sim==0.3.3`, `habitat-lab==0.3.3` (`cdbb4880519505adf45fba0f0c0c3a3fd18a2a55`), Intel Xeon Platinum 8336C + NVIDIA A800-SXM4-80GB.

```bash
AIAA_CONDA=/path/to/conda bash scripts/setup.sh
bash scripts/run_python.sh -m unittest discover -s tests -v
bash scripts/reproduce.sh results/reproduction_quick --quick   # test_a (50 eps)
bash scripts/reproduce.sh results/reproduction_full            # Primary 150 + bootstrap + audits
HABITAT_GPU_ID=0 bash scripts/run_python.sh scripts/eval_stress_and_frontier.py --output-dir results/repro_stress
```

## Repository Layout

- `src/pointnav/kinesthetic_bug.py` — Frozen KPB v2.0 controller (stdlib + `.controllers` only)
- `src/pointnav/controllers.py` — Course reactive baseline (`ReactiveController`)
- `src/pointnav/kpb_depth.py` — Depth-frontier comparators (`ReactiveDepth`, `KPB-Depth`)
- `scripts/make_report_figures.py` — Reproducible generator for all 5 report figures and stats
- `configs/` — Frozen KPB config (`kpb_v2_selected.json`), episode lists, environment locks
- `results/` — Raw CSVs, bootstrap summaries, `v1` `dev600` ablations, stress tests, 300 replay traces, Castle `#34/#71` case studies (`results/case_studies/`), unseen `apartment_1` failure renders (`results/unseen_cases/`), report figures (`results/report_figures/`), and audit records (`results/audit/`)
- `deliverables/report.docx`, `deliverables/report.pdf` — 6-page written report (+ uncounted References and 1-page Appendix A)
- `deliverables/demo.mp4` — 48-second silent demonstration video (Castle `#34`, `#71`, `#101` + unseen Apartment `#15`)
- `docs/VERIFICATION_REPORT.md` — Offline and live Linux verification log
