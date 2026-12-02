# AIAA4220 Habitat PointNav — Kinesthetic Pledge-Bug (KPB v2.0)

> **★ Start Here (Master Project Dossier)**: For the complete technical documentation, methodology, mathematical derivations, full 500-episode held-out & unseen-building results (**400/400 = 100.00%** official success, **0.9297 SPL** on All 300), 7-pillar ablations, 4 robustness stress tests, Track 5 #2 depth frontier, audit hashes, reproduction commands, and PPT/Q&A defense playbook, read [`docs/PROJECT_MASTER_DOSSIER.md`](docs/PROJECT_MASTER_DOSSIER.md).

This isolated repository (`aiaa4220_habitat_v2`, branch `method-v2`) extends the course's Track 5 collision-recovery benchmark with **Dimensionless Kinesthetic Pledge-Bug (KPB v2.0)** — a zero-training, mapless, $O(1)$-memory 2-float PointGoal controller. All original files in `aiaa4220_habitat/` remain untouched.

---

## Original Course Baseline Overview

This project compares the course's fixed reactive PointGoal controller with one bounded modification: recovery after repeated inferred motion stalls. No policy training is used. All reported performance must come from the saved episode CSVs.

## Start here

The server project lives at `/Knowin_2/demo/leyi/aiaa4220_habitat` on `knowin_A800_1`. The project has its own `.env`, dependency cache and output folders. It does not modify the other projects in `/Knowin_2/demo/leyi`.

Read `deliverables/ACCEPTANCE_ZH.md` for the completed run's results and artifact inventory. Read the report for interpretation, and `configs/protocol.json` for the experimental design.

The `submission_bundle.zip` contains source, frozen configurations, all saved development/test/repeat rollouts and traces, analysis figures, logs, video cases and final documents. Installed dependencies and downloaded scene assets remain on the server and are excluded from the archive. After unpacking, run `sha256sum -c MANIFEST.sha256` from the project root on Linux to verify every included file. `configs/final_artifact_manifest.json` records the final source commit and file hashes without replacing the original pretest provenance.

## Install

Use Linux with a compatible NVIDIA graphics driver for video rendering. Numerical evaluation disables image sensors, while demonstration videos use a separate RGB-enabled evaluation run. No learned model is downloaded.

```bash
cd /Knowin_2/demo/leyi/aiaa4220_habitat
AIAA_CONDA=/root/miniconda3/bin/conda bash scripts/setup.sh
```

The documented Habitat-Lab `stable` ref currently resolves to tag v0.3.4 at `cdbb4880519505adf45fba0f0c0c3a3fd18a2a55`. Habitat-Sim 0.3.3 is the available stable headless Python 3.9 Conda build. Exact resolved packages are saved in `configs/conda-explicit.txt` and `configs/pip-freeze.txt`. Consult the course Canvas troubleshooting notice before substituting the course environment or metrics.

## Commands

Run the deterministic controller and statistical integrity tests:

```bash
bash scripts/run_python.sh -m unittest discover -s tests -v
```

Create frozen, disjoint development and test episode lists (do not recreate them when reproducing the submitted results):

```bash
bash scripts/run_python.sh scripts/evaluate.py prepare
```

Run the predefined development candidates and select the primary configuration using development SPL only, with the documented tie breaks:

```bash
bash scripts/run_development.sh
```

Run a fresh reproduction of the frozen test comparison and regenerate figures:

```bash
HABITAT_GPU_ID=4 bash scripts/reproduce.sh results/reproduction
```

Run either primary method alone:

```bash
bash scripts/run_python.sh scripts/evaluate.py run --method baseline --controller-config configs/selected_controller.json --output results/new_baseline.csv
bash scripts/run_python.sh scripts/evaluate.py run --method recovery --controller-config configs/selected_controller.json --output results/new_recovery.csv
```

Regenerate the statistical figures from the saved raw CSV:

```bash
bash scripts/run_python.sh scripts/analyze.py --input results/test/test_episodes.csv --output results/test/analysis
```

## Experimental boundary

The baseline stops below 0.2 m, turns toward the target when absolute bearing exceeds 15 degrees, and otherwise moves forward. It receives only `pointgoal_with_gps_compass`.

The recovery policy receives the same observation. After a forward action, the difference between successive ego-centric goal vectors estimates translation. Translation below 0.03 m on consecutive forward attempts triggers a finite turn-and-forward detour. The controller stores action/observation history, never absolute position or a map. The selected recovery turn and commitment length are recorded in `configs/selected_controller.json`.

The `ablation` method removes forward commitment from the selected recovery configuration. It is a controlled ablation, not a second primary contribution. The `oracle` is Habitat's `ShortestPathFollower`, reported separately as a privileged upper bound. Neither experimental controller uses its actions.

The evaluator accesses pose and geodesic distance only for logging and metric verification. It independently reconstructs SPL and checks agreement with Habitat on every episode. Raw gzipped traces contain actions, sensor values, observed positions and collision events for auditing.

## Interpretation

Report Success and SPL together. A lower collision count does not itself imply reaching the goal. SPL measures translated path length, so turns and zero-motion collisions can consume actions without directly increasing path length. Failed episodes remain in every aggregate denominator.

Bootstrap confidence intervals resample paired episodes within each of three fixed sets. They describe uncertainty conditional on this small set of scenes, not transfer to unseen buildings or real robots. The three sets are not neural-network random seeds.

## Course handoff

The provided handbook has conflicting presentation limits (8+2 minutes in Section 1, 12+3 minutes in Section 4). The deck includes a concise core narrative and supporting material. Verify the current Canvas limit before presenting.

The actual course PPT/report templates and separate grading rubrics were not provided. The artifacts follow the handbook's required content order and remain editable. Team names and personal contribution records cannot be inferred by an AI assistant; the team must complete these accurately before submission. The AI-use appendix explicitly records substantial assistance with implementation, experiments, analysis and writing.

This repository is an experimental deliverable, not a claim that any team member has already performed or understood the work. Every presenter should review the code and reproduce a small evaluation before submission.

## Deployment notes

Habitat-Sim requires Pillow 10.4.0; this exact version is pinned. Sensorless cross-scene reconfiguration triggered a native crash in the first development attempt. The evaluator now recreates the environment for each contiguous scene block, preserving episode identities and budgets. The partial attempt is retained under results/attempt_scene_switch and excluded from all reported results. Official test scenes do not contain semantic annotations; the simulator logs a semantic-descriptor warning, while this experiment uses no semantic sensors or metrics.

Regenerate trajectory figures from saved traces and optional post-hoc maps:

```bash
bash scripts/run_python.sh scripts/trajectories.py --baseline-traces results/test/baseline_traces --recovery-traces results/test/recovery_traces --oracle-traces results/test/oracle_traces --maps-dir results/videos/maps --output results/test/analysis
```

The frozen pretest code commit is `39cc5b0d5424f9c745b71894d51ee9f02124cc62`. Later revisions only adjust figure layout, add video packaging and complete documentation. Detailed verification receipts are in `results/acceptance_audit.json`.

The editable report and slide builders under `artifacts/` were run using the Codex bundled document/presentation runtimes on macOS. Those authoring runtimes are not required for Habitat evaluation. The final DOCX/PPTX files can be edited in Word/PowerPoint, and PDF versions are included for immediate review.

## November 18 follow-up

The primary experiment and its original audit remain in `results/test/` and `results/acceptance_audit.json`. After inspecting the original errors, we froze a six-step slow-motion check and a disjoint set of 150 remaining official test episodes at commit `19939f0f82db5b5eef305dc51436be97fe58e83c`. The 30 development checks and 450 follow-up runs are in `results/followup/`. Five further diagnostic replays revisit the known original failures and are excluded from the fresh-set comparison. The original recovery is the recommended primary controller. For its historical evaluator see git commit `39cc5b0d5424f9c745b71894d51ee9f02124cc62`.

From the project root, reproduce each fresh condition under a new output path:

```bash
for method in baseline recovery progress; do
  bash scripts/run_python.sh scripts/evaluate.py run --method "$method" --manifest configs/followup_frozen.json --splits followup_a,followup_b,followup_c --controller-config configs/selected_controller.json --output "results/fresh_rerun/$method.csv"
done
bash scripts/run_python.sh scripts/summarize_followup.py
```

The summary script reads the archived original and follow-up CSV files. The revised 56-second demo uses original method videos and freezes at the first recovery action recorded in each trace. Select the Chinese subtitle track in the player. Render from archived sources on the Linux server with:

```bash
bash scripts/run_python.sh scripts/make_demo.py --cases results/test/analysis/selected_cases.json --output results/videos/revised_silent.mp4
ffmpeg -i results/videos/revised_silent.mp4 -i deliverables/demo.zh.srt -map 0:v -map 1:0 -c:v copy -c:s mov_text -metadata:s:s:0 language=zho -disposition:s:0 0 -movflags +faststart results/videos/revised_with_subtitles.mp4
```
