## Material Passport

- Origin Skill: academic-research-suite experiment-agent
- Origin Mode: run
- Origin Date: 2026-11-13
- Verification Status: VERIFIED for stated simulation and replay scope
- Version Label: habitat_pointnav_final_v1

## Experiment Result

- ID: AIAA4220 Habitat PointNav collision recovery
- Type: simulation
- Status: completed
- Working Directory: /Knowin_2/demo/leyi/aiaa4220_habitat
- Main command: bash scripts/reproduce.sh results/test
- Exit Code: 0
- Frozen pretest source commit: 39cc5b0d5424f9c745b71894d51ee9f02124cc62
- Methods: baseline, recovery, ablation, oracle
- Completed formal runs: 150 per method, 600 total, 65,923 actions
- Development runs: baseline plus four candidate recovery configurations, 30 episodes each
- Replay: 50 episodes for each main method, all ten deterministic metrics matched at absolute tolerance 1e-8
- Video replay: eight selected method/episode runs matched the original test records

### Outputs

Raw per-episode CSVs and gzip action traces are in results/test. Summary tables, paired bootstrap intervals, scene breakdowns, navigability-map trajectories and case-selection records are in results/test/analysis. Reproducibility receipts are in results/recheck and results/videos. Complete environment, dataset checksums and selected configuration are in configs.

### Anomalies and corrections

Initial installation required pinning Pillow10.4.0 to satisfy Habitat-Sim. The first development run hit a native segmentation fault when a sensorless simulator switched scenes. The evaluator now creates a fresh environment for each contiguous scene block. The original partial attempt is retained separately and excluded from reported results. The policy and budget were not changed by this compatibility repair. Semantic descriptor warnings occur for official scenes without semantic annotations; no semantic sensors or metrics are used.

After testing, figure-label placement was revised without changing statistical output. The pretest code commit and actual evaluator/controller hashes remain recorded. See results/acceptance_audit.json and references/experiment_audit.md for scope and actual verification evidence.

### Scope

Results characterize two fixed Habitat test scenes with the specified episode sample and action settings. Paired episode bootstrap intervals do not estimate unseen-scene or real-world generalization. The oracle is a separate privileged reference. Human contribution claims and course submission have not been performed by this assistant.
