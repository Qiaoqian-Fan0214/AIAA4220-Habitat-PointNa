# Habitat experiment implementation audit

## Material Passport

- Origin Skill: academic-research-suite experiment-agent
- Origin Mode: validate
- Origin Date: 2026-11-12
- Verification Status: ANALYZED
- Version Label: code_audit_v1
- Scope: local source inspection and isolated synthetic guard tests before experimental outcomes were available

This audit checks the implementation against Track 5 of `references/course_handbook.md`. It does not certify the yet-unobserved rollout results or assign a project grade. The evaluator, selection driver, and reproduction driver were reviewed by a separate native worker. That worker authored `scripts/analyze.py`, so the statistics-module review is self-review, supplemented by executable invariance tests. This is not independent model-family verification.

## Findings and dispositions

### Selected episode budget now fails closed

The first inspected `prepare()` implementation checked that the source test dataset contained at least 100 episodes, but did not verify the number retained after per-scene balancing. An isolated synthetic dataset with 149 episodes in scene A and one in scene B passed the source-size check and produced only 76 selected test episodes, split 26/25/25. This was a code-level diagnostic using synthetic objects, not a measured Habitat result.

The parent corrected `scripts/evaluate.py`: each test list must now contain exactly 50 episodes, and all 180 development/test keys must be distinct. Repeating the same diagnostic raises `ValueError: This frozen protocol requires exactly 50 episodes in each test set`. The fixed protocol is therefore enforced at preparation time. The actual prepared manifest still requires inspection after it is generated.

### Development selection now rejects partial and stale inputs

The initial selection code required development labels and identical unique keys across candidates, but could accept equally truncated candidate files. The parent added checks for all 30 manifest development keys, completed run metadata, declared run count, actual row count, CSV checksum, manifest checksum, recovery-method identity, and candidate/configuration agreement.

An isolated one-row development CSV with metadata claiming completion now raises `ValueError: Incomplete development run`. Candidate ranking remains mean development SPL, then Success, then fewer actions, then candidate name. No test-result file is read by this selector. This checks the code path; actual selection provenance and the timing relative to the first test run remain to be checked from saved artifacts.

### Dataset identity is now recorded

The initial episode manifest contained only scene/episode identifiers. The parent added original compressed train/test dataset checksums and selected episode start positions, rotations, and goal positions. `run()` now refuses a source dataset whose hash differs from the frozen manifest. This closes the identified gap where episode IDs could remain unchanged while the source geometry changed.

The source scene assets and their exact versions should remain bundled or recoverable from the pinned official downloader. The current static audit has not independently hashed the scene assets or loaded the installed simulator.

## Verified implementation properties

| Property | Source evidence and interpretation |
|---|---|
| Policy observation boundary | `run()` constructs a two-float PointGoal list and passes only that list to the baseline/recovery controller. Simulator pose, maps, geodesic distance, and official collision metrics are evaluator-side only. |
| Exact baseline | `ReactiveController` stops below 0.2 m, turns toward the goal only above 15 degrees absolute bearing, and otherwise moves forward. All four candidate configuration files preserve these thresholds. |
| One primary modification | Recovery infers planar movement from consecutive same-heading goal vectors after a forward action and adds bounded turn/forward recovery. The no-commitment variant is separately labeled `ablation`. |
| Episode memory reset | A fresh controller is constructed after each `env.reset()`. Recovery state does not leak between episodes. |
| Evaluation budget | All methods use the same 500-action horizon. `reproduce.sh` passes the same selected configuration and manifest defaults to baseline, recovery, oracle, and ablation. No training is performed. |
| Fixed ordering | Shuffle, cycling, and scene grouping are disabled. Each reset asserts the requested episode key. |
| Development/test separation | Development episodes come from the official train split. Their keys and exact start/rotation/goal tuples are checked against every source test episode, not only the selected 150. The supplied protocol uses the same scenes, so this is held-out-episode evaluation, not held-out-scene evaluation. |
| Oracle separation | Only the explicitly named oracle branch constructs `ShortestPathFollower` and accesses goal world coordinates for action choice. A follower error raises rather than silently removing an episode. |
| SPL integrity | The evaluator reconstructs SPL from success, initial geodesic distance, and actual 3D displacement, then checks it against Habitat's metric with absolute tolerance 1e-5. |
| Complete-episode metrics | Rows are written only after episode termination. Failures are retained. The saved termination field distinguishes STOP from time-limit termination under this navigation configuration. |
| Source/run provenance | Each run stores the command, policy/evaluator hashes, manifest hash, controller configuration, Python version, selected device, expected episode count, completion status, and output checksum. `provenance.py` additionally captures package versions, project/upstream commits, hardware, and configuration hashes. |
| Overwrite behavior | Rollout CSVs are protected unless `--overwrite` is supplied. The reproduction driver uses `set -euo pipefail` so failed commands stop the chain. |
| Pairing | Analysis rejects duplicate method/episode keys, cross-split episode overlap, and any method missing the baseline's exact `(scene_id, episode_id)` set. |
| Aggregation | Success, SPL, collision, and action means include failed episodes. Pooled estimates weight episodes equally. Three sets of 50 therefore also receive equal weights. |
| Bootstrap | Each draw uses common episode indices for every method and metric, sampled independently within each fixed set. Paired differences use those same draws. Default settings are 5,000 resamples and seed 20261112. |

The upstream source pinned to commit `cdbb4880519505adf45fba0f0c0c3a3fd18a2a55` confirms the two-dimensional polar PointGoal convention and the supported `ShortestPathFollower(..., stop_on_error=False)` signature. The code review did not infer API behavior from a different release. Sources: [navigation implementation](https://github.com/facebookresearch/habitat-lab/blob/cdbb4880519505adf45fba0f0c0c3a3fd18a2a55/habitat-lab/habitat/tasks/nav/nav.py) and [shortest path follower](https://github.com/facebookresearch/habitat-lab/blob/cdbb4880519505adf45fba0f0c0c3a3fd18a2a55/habitat-lab/habitat/tasks/nav/shortest_path_follower.py).

## Statistical limitations and eleven-type scan

Coverage is 11/11 at the design/code level. Outcome-dependent conclusions are explicitly pending. No p-values or generic effect-size labels are generated.

| Check | Current evidence or limitation |
|---|---|
| Simpson's paradox | Identical paired episode lists ensure equal scene/set weights across methods. Per-set and per-scene tables are exported. Direction heterogeneity must be assessed once outcomes exist. |
| Ecological fallacy | The estimand is mean episode performance on fixed scenes. No individual-robot or population-wide claim is warranted. |
| Berkson or selection bias | These are provided test scenes and generated navigation episodes, with deliberate equal scene weighting. Findings do not represent all indoor environments or real-world tasks. No filtering on observed method success occurs in the main analysis. |
| Collider bias | Main metrics do not condition on successful completion. Success-selected videos are illustrative cases only and must not replace the full-sample results. |
| Base rate neglect | Both Success and SPL are reported with denominators. No precision/recall or diagnostic-classification inference is made. |
| Regression to the mean | Four candidate configurations are selected on separate development episodes. Their development performance is selection-biased and must not be called the final test result. |
| Survivorship bias | Failed episodes contribute zero Success/SPL and their actual collision/action counts. Final manifest-to-CSV completeness remains an outcome-stage check. |
| Look-elsewhere effect | SPL is designated primary before test evaluation. Many secondary intervals are nominal 95% intervals, not family-wise simultaneous intervals. Avoid selecting whichever secondary interval excludes zero as the main conclusion. |
| Garden of forking paths | Protocol and candidates are saved, and the selector has a deterministic rule. Actual timestamps/hashes must establish freezing before formal tests. Any later change or rerun must remain disclosed. |
| Correlation versus causation | The controlled paired simulation comparison can isolate the effect of this code change under the fixed setup. Collision/SPL associations alone do not establish a general causal mechanism, and simulator results do not establish real-robot effects. |
| Reverse causality | The controller configuration is set before each rollout. This removes ordinary outcome-to-treatment reversal for the main comparison. Mechanism claims based only on correlations between post-rollout metrics still need restraint. |

Additional uncertainty limits:

- Episode bootstrap is conditional on the chosen scenes and set construction. It does not provide a scene-generalization confidence interval. Resampling episodes does not remove within-scene dependence.
- Bootstrap intervals can collapse for an all-zero or all-one observed sample. This does not prove zero uncertainty outside the observed episodes.
- The three sets are episode partitions, not independently trained random seeds.
- SPL uses path length. Rotations and collisions without displacement need not increase path length. Action counts and collision counts supply complementary evidence.
- The observed oracle is a privileged comparison method, not a proof that its achieved score is a mathematical optimum.
- Wall-clock values include logging and depend on shared-machine load. They are descriptive, not a controlled speed benchmark.

## Executed checks

`tests/test_analysis.py` passed all 11 tests using the bundled Python runtime. The tests cover identical-method zero paired differences, preserved stratum sizes, episode-weighted pooling, failed-episode denominators, duplicate rejection, missing-pair rejection, split-leakage rejection, Success/SPL consistency, null optional metrics, deterministic resampling, and row-order invariance. These are synthetic integrity tests and are not experimental evidence of navigation improvement.

Two isolated evaluator/selection guard checks also passed after the parent fixes, as described above. The simulator itself was not executed by this audit worker. Full result validation and figure inspection remain pending.

## Source identities at audit close

| File | SHA256 |
|---|---|
| `scripts/evaluate.py` | `a63de569222a9ebbbc1a2ebb9473157b8dbf7da0fc0298dc210f57fe29dd6595` |
| `scripts/select_config.py` | `edc24b9f9a074c440f42ad9d7b246044ae8290930ab27c355e123f7b39909a17` |
| `scripts/reproduce.sh` | `731d1e15a76835abdd3d92c855110b20de1ed0b708217fea824f31c7e9d90a21` |
| `scripts/analyze.py` | `372b56ee37b7fad6aaadf8658c80f379f2fa241dff55faf6011d8eb6e3a2b011` |
| `scripts/provenance.py` | `b21efbaaea4e23343ea94a8a3806ebae4d543681b5cd29de788c576d3487aee6` |
| `configs/protocol.json` | `129a1b30b963c85fcc07b46f97113a3577b7b4dc1deebb2c5922502c65d58df0` |
| `src/pointnav/controllers.py` | `bd87cb1c94618698abf28cc1dea1ca0f7bdcdbb57cf1d4e27844d347b95d98e9` |

Changes to these bytes require an updated scope statement rather than treating this report as validation of the new version.
