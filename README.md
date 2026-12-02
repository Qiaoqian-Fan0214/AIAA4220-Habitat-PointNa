# AIAA4220 Habitat PointNav — Dimensionless Kinesthetic Pledge-Bug (KPB v2.0)

[![Zero Training](https://img.shields.io/badge/Training-None%20(0%20GPU%20hrs)-0F766E)](#)
[![Observation](https://img.shields.io/badge/Observation-2--Float%20PointGoal%20Only-1D4ED8)](#)
[![Official 400](https://img.shields.io/badge/Official%20400%20Success-400%2F400%20(100.0%25)-15803D)](#)

> **Quick Start**: Read [`00_START_HERE.md`](00_START_HERE.md) for a 1-minute overview, [`docs/PROJECT_MASTER_DOSSIER.md`](docs/PROJECT_MASTER_DOSSIER.md) for the complete 10-chapter technical dossier, and [`docs/VERIFICATION_REPORT.md`](docs/VERIFICATION_REPORT.md) for the full local + Habitat-Sim verification sign-off.

---

## 1. Overview & Headline Results

This submission codebase implements **Dimensionless Kinesthetic Pledge-Bug (KPB v2.0)** for AIAA4220 Track 5 Habitat PointNav. KPB v2.0 is a **mapless, zero-training, $O(1)$-memory, zero-third-party-dependency** controller that receives **strictly two floats per step** (`pointgoal_with_gps_compass`: distance $r_t$ and relative bearing $\theta_t$).

By reconstructing the exact 2-D ego-frame displacement vector $(\Delta f_t, \Delta l_t) = \mathbf{g}_{t-1} - \mathbf{g}_t$ between successive forward actions, KPB extracts obstacle contact regime and surface-normal side sign ($\sigma = -\operatorname{sign}(\Delta l_t)$) without any bumper, LiDAR, or camera, and combines 7 synergistic mechanisms with dimensionless kinematics scaling (`step_size_m`, `turn_angle_deg`) and a Nyquist doorway stride bound.

### Summary Across All 500 Held-Out & Unseen-Building Episodes (Frozen `configs/kpb_v2_selected.json`)

| Evaluation Corpus | Baseline (Reactive) | Recovery (`turn90_walk8`) | **KPB v2.0 (Ours)** | Oracle (3D NavMesh) | KPB v2.0 vs. Recovery |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Primary Official Test** (`test_a/b/c`, n=150) | 74.00% / 0.7269 / 135.1 col | 96.67% / 0.8674 / 12.1 col | **100.00% / 0.9183 / 8.25 col** | 99.33% / 0.9906 | +3.33 pp, +0.0509 SPL, -31.5% col |
| **Follow-up Official Test** (`followup_a/b/c`, n=150) | 75.33% / 0.7430 / 124.6 col | 94.67% / 0.8696 / 14.1 col | **100.00% / 0.9411 / 7.11 col** | 100.00% / 0.9958 | +5.33 pp, +0.0715 SPL, -49.4% col |
| **All 300 Official Test** (pooled, n=300) | 74.67% / 0.7350 / 129.8 col | 95.67% / 0.8685 / 13.1 col | **100.00% / 0.9297 / 7.68 col** | 99.67% / 0.9932 | **+4.33 pp, +0.0612 SPL (Oracle Gap -49.1%), 0 regressions** |
| **Official `val`** (n=100) | 76.00% / 0.7507 / 122.7 col | 97.00% / 0.8905 / 12.8 col | **100.00% / 0.9410 / 7.18 col** | 100.00% / 0.9963 | +3.00 pp, +0.0505 SPL, 0 regressions |
| **Unseen 3rd Building `apartment_1`** (n=100) | 41.00% / 0.4056 / 284.0 col | 74.00% / 0.6009 / 59.1 col | **89.00% / 0.7022 / 30.51 col** | 100.00% / 0.9951 | **+15.00 pp, +0.1013 SPL, -48.4% col, 0 regressions** |

### Zero-Retune Stress Tests & Track 5 #2 Sensor-Modality Frontier (Primary 150)

| Condition | Baseline | Recovery (`turn90_walk8`) | **KPB v2.0 (Ours)** | Key Takeaway |
| :--- | :---: | :---: | :---: | :--- |
| **Strict Non-Sliding** (`allow_sliding=False`) | 22.00% / 0.2182 SPL | 70.67% / 0.4966 SPL | **92.00% / 0.7984 SPL / 19.0 col** | **+21.33 pp / +0.3018 SPL** over Recovery |
| **Fine Kinematics** (`step=0.15m, turn=15°`) | 70.00% / 0.6918 SPL | 91.33% / 0.8168 SPL | **99.33% / 0.9150 SPL / 13.2 col** | Zero retuning; -49.6% col vs. Recovery |
| **Coarse Kinematics** (`step=0.35m, turn=30°`) | 70.67% / 0.6900 SPL | 86.67% / 0.7819 SPL | **100.00% / 0.8830 SPL / 6.8 col** | Zero retuning; **-83.8% col** vs. Recovery |
| **Heavy GPS/Compass Noise** (`5cm, 2.0°`) | 63.33% / 0.6187 / 129.6 col | 66.00% / 0.6358 / 124.8 col | **84.67% / 0.6998 / 11.9 col** | Recovery stall trigger blinded; KPB cuts col **-90.5%** |
| **Track 5 #2 Depth Frontier** (256×256 Depth) | `ReactiveDepth`: 56.67% / 0.5596 SPL / 95.2 col | `KPB-Depth`: 99.33% / 0.9113 SPL / 7.31 col | **KPB v2.0 (2 floats): 100.00% / 0.9183 SPL** | **Topology beats raw sensory bandwidth (32,768× fewer floats)** |

---

## 2. Instant Offline Verification (No Habitat-Sim Required)

Any reviewer with standard Python 3.9+ can verify the entire codebase, sensor isolation, checksums, unit tests, 300-episode / 18,538-step 2-float trace replay, and raw CSV↔JSON numerical agreement in `< 3 seconds`:

```bash
python3 scripts/verify_all.py --require-manifest
```

Individual offline checks:

```bash
# 1. File-by-file SHA-256 verification (macOS / Linux)
shasum -a 256 -c MANIFEST.sha256     # macOS
sha256sum -c MANIFEST.sha256         # Linux

# 2. Zero-dependency controller & audit unit tests
PYTHONPATH=src python3 -m unittest \
  tests/test_controllers.py \
  tests/test_progress_recovery.py \
  tests/test_kinesthetic_bug.py \
  tests/test_kpb_depth_and_audit.py -v

# 3. Offline 300-episode / 18,538-step strict 2-float trace-replay isolation audit
python3 scripts/audit_trace_isolation.py
```

---

## 3. Habitat-Sim Installation & Full Simulation Reproduction (Linux)

### Environment Setup

Pinned versions: `habitat-sim==0.3.3` (headless Python 3.9 Conda build) and `habitat-lab==0.3.4` (`cdbb4880519505adf45fba0f0c0c3a3fd18a2a55`). Exact package locks are saved in `configs/conda-explicit.txt` and `configs/pip-freeze.txt`.

```bash
AIAA_CONDA=/path/to/conda bash scripts/setup.sh
```

### Full Unit Tests (All 5 Modules Including Bootstrap Analysis)

```bash
bash scripts/run_python.sh -m unittest discover -s tests -v
```

### Reproducing Simulation Rollouts & Determinism Checks

```bash
# Quick 50-episode (test_a) deterministic & trace-isolation reproduction (~3 seconds)
bash scripts/reproduce.sh results/reproduction_quick --quick

# Full 150-episode Primary Official Test (all 5 methods + 5,000x bootstrap + audits)
bash scripts/reproduce.sh results/reproduction_full

# Full 4 stress tests + Track 5 #2 GPU depth frontier (Primary 150)
HABITAT_GPU_ID=4 bash scripts/run_python.sh scripts/eval_stress_and_frontier.py \
  --output-dir results/reproduction_stress

# Regenerate statistical figures & 4-panel stress/frontier plot from saved results
bash scripts/run_python.sh scripts/analyze.py \
  --input results/all_official_test_300.csv \
  --output results/analysis_all_300
bash scripts/run_python.sh scripts/plot_stress_and_frontier.py
```

### Packaging a Verified Submission Archive

```bash
python3 scripts/package_submission.py
```

Writes `configs/final_artifact_manifest.json`, `MANIFEST.sha256`, and `dist/aiaa4220_habitat_kpb_v2_submission.zip` (+ `.sha256`) after verifying every archived member byte-for-byte.

---

## 4. Repository Layout

```text
.
├── 00_START_HERE.md                       # Bilingual 1-minute reviewer quick-start
├── README.md                              # Engineering overview & reproduction commands
├── pyproject.toml                         # Package metadata (aiaa4220-pointnav-kpb v2.0.0)
├── requirements-pip.txt                   # Pinned Python dependencies
├── MANIFEST.sha256                        # Full SHA-256 checksum manifest
├── docs/
│   ├── PROJECT_MASTER_DOSSIER.md          # Complete 10-chapter technical dossier & PPT/Q&A guide
│   └── VERIFICATION_REPORT.md             # Full local + Habitat-Sim + clean-unpack verification log
├── src/pointnav/
│   ├── __init__.py                        # Clean public API exports
│   ├── kinesthetic_bug.py                 # ★ Frozen KPB v2.0 controller (stdlib-only, 2-float contract)
│   ├── kpb_depth.py                       # ★ Track 5 #2 narrow-beam depth frontier comparators
│   ├── controllers.py                     # Baseline, turn90_walk8 recovery, no-commit ablation
│   └── progress_recovery.py               # 6-step net-progress recovery comparator
├── configs/
│   ├── kpb_v2_selected.json               # ★ Frozen KPB v2.0 dimensionless configuration
│   ├── kpb_selected.json                  # Historical KPB v1.0 configuration
│   ├── selected_controller.json           # Original turn90_walk8 configuration
│   ├── episode_lists.json                 # Frozen dev & Primary 150 splits
│   ├── followup_frozen.json               # Frozen Follow-up 150 splits
│   ├── dev_bench_300.json                 # Disjoint dev300 benchmark splits
│   ├── unseen_apartment1_100.json         # Zero-shot unseen 3rd building splits
│   ├── protocol.json                      # Anti-leakage experimental protocol
│   └── final_artifact_manifest.json       # Submission artifact provenance & SHA-256 table
├── scripts/
│   ├── verify_all.py                      # ★ 7-gate one-command offline codebase & results auditor
│   ├── audit_trace_isolation.py           # ★ Standalone 2-float offline trace-replay auditor
│   ├── evaluate.py                        # Core isolated Habitat evaluator
│   ├── eval_stress_and_frontier.py        # 4 stress tests + Track 5 #2 depth frontier runner
│   ├── analyze.py                         # 5,000x stratified paired bootstrap & figure generator
│   ├── plot_stress_and_frontier.py        # 4-panel stress & frontier figure generator
│   ├── verify_reproduction.py             # Deterministic rerun checker (atol=1e-8)
│   ├── reproduce.sh                       # End-to-end Habitat reproduction & verification script
│   ├── package_submission.py              # Submission ZIP + manifest builder & integrity checker
│   └── ...                                # Setup, provenance, trajectory & video helpers
├── tests/                                 # 51 automated tests across 5 modules
├── references/                            # Course handbook & historical audit logs
└── results/                               # Canonical verified CSVs, JSON summaries, plots, 300 traces & audits
```

---

## 5. Experimental Boundary & Integrity Guarantees

- **Strict 2-Float Contract**: `KinestheticPledgeBugController.act(obs)` consumes only `pointgoal_with_gps_compass`. Zero maps, zero RGB/depth (in primary method), zero absolute poses, zero NavMesh access, zero training.
- **No Test-Set Leakage**: All design decisions and 7-pillar ablations were conducted strictly on disjoint `train` subsets (`dev300`/`dev600`) and synthetic 2-D mazes before freezing `configs/kpb_v2_selected.json`.
- **All Failed Episodes Included**: Every mean Success, SPL, SoftSPL, collision, and action metric includes all failed episodes in the denominator.
- **Verified Cryptographically & Deterministically**: `kinesthetic_bug.py` (`bf7f0f14...`), `kpb_depth.py` (`4d4ec233...`), and `kpb_v2_selected.json` (`cd0a8a05...`) remain bit-for-bit identical to freeze commit `ddbcc2e`.
