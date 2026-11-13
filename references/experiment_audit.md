# Habitat experiment implementation audit

## Material Passport

- Origin Skill: academic-research-suite experiment-agent
- Origin Mode: validate
- Origin Date: 2026-11-13
- Verification Status: VERIFIED within the saved-result and deterministic-rerun comparison scope below
- Version Label: acceptance_audit_v2
- Scope: source inspection, isolated guard tests, actual manifest and results audit, trace reconstruction, saved deterministic rerun comparison, and figure inspection

This audit checks the implementation and saved experimental artifacts against Track 5 of `references/course_handbook.md`. All 600 formal test rollouts and 100 saved repeat rollouts were inspected. The evaluator, selection driver, reproduction driver, and raw output consistency were reviewed by a separate native worker. That worker authored `scripts/analyze.py`, so the statistics-module review is self-review, supplemented by executable invariance tests and a separately coded reconstruction of the primary paired bootstrap. This is not independent model-family verification and does not assign a project grade.

The machine-readable receipt is `results/acceptance_audit.json`. It records the exact scope, numerical tolerances, source hashes, outcomes, and presentation-only revision. The worker did not launch a new Habitat simulation for this audit; it independently compared the actual saved rerun files to their original rows.

## Findings and dispositions

### Selected episode budget now fails closed

The first inspected `prepare()` implementation checked that the source test dataset contained at least 100 episodes, but did not verify the number retained after per-scene balancing. An isolated synthetic dataset with 149 episodes in scene A and one in scene B passed the source-size check and produced only 76 selected test episodes, split 26/25/25. This was a code-level diagnostic using synthetic objects, not a measured Habitat result.

The parent corrected `scripts/evaluate.py`: each test list must now contain exactly 50 episodes, and all 180 development/test keys must be distinct. Repeating the same diagnostic raises `ValueError: This frozen protocol requires exactly 50 episodes in each test set`. The actual manifest contains 30 development episodes and three test sets of 50. All 180 keys and exact scene/start/rotation/goal fingerprints are distinct.

### Development selection now rejects partial and stale inputs

The initial selection code required development labels and identical unique keys across candidates, but could accept equally truncated candidate files. The parent added checks for all 30 manifest development keys, completed run metadata, declared run count, actual row count, CSV checksum, manifest checksum, recovery-method identity, and candidate/configuration agreement.

An isolated one-row development CSV with metadata claiming completion now raises `ValueError: Incomplete development run`. Candidate ranking remains mean development SPL, then Success, then fewer actions, then candidate name. No test-result file is read by this selector. Actual candidate statistics were recomputed and agree with the selection record. The pretest provenance receipt includes the selected configuration and selection-record hashes before the first formal test starts.

### Dataset identity is now recorded

The initial episode manifest contained only scene/episode identifiers. The parent added original compressed train/test dataset checksums and selected episode start positions, rotations, and goal positions. `run()` now refuses a source dataset whose hash differs from the frozen manifest. This closes the identified gap where episode IDs could remain unchanged while the source geometry changed.

Read-only SSH checks confirmed both compressed source dataset hashes and all six recorded scene GLB/navmesh hashes. The source files contain 10,000 train episodes and 300 test episodes. Every selected development episode belongs to the train source, every selected test episode belongs to the test source, and selected development geometry has zero overlap with all 300 source test episodes.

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

Coverage is 11/11 across design, code, and the available outcomes. No p-values or generic effect-size labels are generated.

| Check | Current evidence or limitation |
|---|---|
| Simpson's paradox | Identical paired lists ensure equal scene/set weights across methods. Success and SPL changes favor recovery in all three sets and both scenes, so no observed sign reversal occurs. Effect sizes differ materially between scenes: SPL changes are approximately +0.2702 in the castle and +0.0108 in the Van Gogh room. |
| Ecological fallacy | The estimand is mean episode performance on fixed scenes. No individual-robot or population-wide claim is warranted. |
| Berkson or selection bias | These are provided test scenes and generated navigation episodes, with deliberate equal scene weighting. Findings do not represent all indoor environments or real-world tasks. No filtering on observed method success occurs in the main analysis. |
| Collider bias | Main metrics do not condition on successful completion. Success-selected videos are illustrative cases only and must not replace the full-sample results. |
| Base rate neglect | Both Success and SPL are reported with denominators. No precision/recall or diagnostic-classification inference is made. |
| Regression to the mean | Four candidate configurations are selected on separate development episodes. Their development performance is selection-biased and must not be called the final test result. |
| Survivorship bias | All 150 expected episodes appear for each method, including every failure. Failed episodes contribute zero Success/SPL and their actual collision/action counts. No formal episode was excluded from the supplied results. |
| Look-elsewhere effect | SPL is designated primary before test evaluation. Many secondary intervals are nominal 95% intervals, not family-wise simultaneous intervals. Avoid selecting whichever secondary interval excludes zero as the main conclusion. |
| Garden of forking paths | Protocol and four candidates are saved. Candidate means and deterministic selection agree with the raw development files. The provenance receipt at 02:04:30 UTC records the selected artifacts before the first test at 02:04:33 UTC. The later plotting-only layout revision is disclosed below; summary bytes did not change. |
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

Two isolated evaluator/selection guard checks also passed after the parent fixes, as described above. The simulator itself was not executed by this audit worker. Actual saved-result validation and figure inspection are detailed below.

## Initial code review source identities

| File | SHA256 |
|---|---|
| `scripts/evaluate.py` | `a63de569222a9ebbbc1a2ebb9473157b8dbf7da0fc0298dc210f57fe29dd6595` |
| `scripts/select_config.py` | `edc24b9f9a074c440f42ad9d7b246044ae8290930ab27c355e123f7b39909a17` |
| `scripts/reproduce.sh` | `731d1e15a76835abdd3d92c855110b20de1ed0b708217fea824f31c7e9d90a21` |
| `scripts/analyze.py` | `372b56ee37b7fad6aaadf8658c80f379f2fa241dff55faf6011d8eb6e3a2b011` |
| `scripts/provenance.py` | `b21efbaaea4e23343ea94a8a3806ebae4d543681b5cd29de788c576d3487aee6` |
| `configs/protocol.json` | `129a1b30b963c85fcc07b46f97113a3577b7b4dc1deebb2c5922502c65d58df0` |
| `src/pointnav/controllers.py` | `bd87cb1c94618698abf28cc1dea1ca0f7bdcdbb57cf1d4e27844d347b95d98e9` |

These identities record the earlier code-review stage. The evaluated implementation changed after that stage to construct a fresh Habitat environment for each contiguous scene block, avoiding a native simulator reconfiguration failure. The final evaluator hash is recorded below and matches every development, test, and repeat-run metadata file. The policy code remained unchanged.

## Actual experiment acceptance

The saved files pass 56 numerical/provenance checks and visual inspection of the four analysis figures. The 150 paired test episodes contain 75 episodes from each of two scenes. Every test set contains 25 episodes from each scene. Development contains 15 episodes from each scene and shares no selected key or exact geometry with the test sets.

| Method | Episodes | Success | Mean SPL | Mean collisions | Mean actions |
|---|---:|---:|---:|---:|---:|
| Reactive baseline | 150 | 111/150 = 74.0% | 0.726894 | 135.066667 | 160.146667 |
| Collision recovery | 150 | 145/150 = 96.7% | 0.867398 | 12.053333 | 65.713333 |
| No-commitment ablation | 150 | 106/150 = 70.7% | 0.697618 | 34.540000 | 171.246667 |
| Privileged oracle | 150 | 149/150 = 99.3% | 0.990589 | 0.013333 | 42.380000 |

The primary recovery-minus-baseline differences are +22.67 percentage points in Success, with paired 95% bootstrap interval [15.33, 30.00] percentage points, and +0.140504 SPL, with interval [0.082542, 0.197625]. A separately coded paired resampling calculation reproduces these intervals. Recomputing every exported summary, paired comparison, scene row, and collision-bin row from the raw files differs by at most 1.34e-15, attributable to floating-point arithmetic across NumPy versions.

The selected candidate is `turn90_walk8`, with development mean SPL 0.885739 over 30 episodes. Every candidate score and raw-file checksum agrees with `configs/selected_controller.selection.json`. The last development run finishes at approximately 02:04:21.031 UTC, the provenance receipt is recorded at 02:04:30 UTC, and the first formal test starts at 02:04:33 UTC. These are saved software receipts, not independently attested timestamps.

All 600 test traces were reconstructed, totaling 65,923 recorded actions. Checks covered episode identity, exact starting coordinates, goal identity, position-chain continuity, action/turn/forward counts, collision totals and longest streaks, timeout budgets, success/STOP consistency, saved-result correspondence, and replay of every non-oracle controller action using only its recorded PointGoal observations. Maximum path-length reconstruction error is below 5.7e-14 m. Maximum SPL reconstruction error is 7.4e-8, below the evaluator's declared tolerance of 1e-5. An initial audit-only tolerance of 1e-8 was stricter than the evaluator and exposed these finite-precision residuals; the actual residual and tolerance adjustment are retained in the machine-readable receipt.

The repeat files contain 50 baseline and 50 recovery episodes from `test_a`. All ten checked deterministic metrics agree exactly with the corresponding original rows, including Success, SPL, SoftSPL, distance, collision/action counts, path/shortest-path lengths, recovery count, and longest collision streak. This establishes repeatability for those 100 rerun rows. It does not assert that every one of the 600 formal rollouts was simulated twice.

The substantive conclusion is restricted to these fixed scenes and episode lists. Recovery improves aggregate Success and SPL, but 11 paired episodes have lower SPL and five recovery episodes still fail. Three episodes fail under both primary methods. The data support an improvement with documented exceptions, rather than universal dominance.

## Figure verification and final identities

All four PNG figures were opened and inspected. The original paired-SPL plot placed its annotation over rescued-episode points at x=0 and its legend over regression points near (1,0). Both were moved outside the data axes and the regenerated figure was inspected again. Success/SPL ticks in the main figure now stop at 100%/1.0 with additional space above for labels. No clipping or annotation/data overlap remains in the inspected figures. The paired plot still intentionally shows coincident observations without jitter and states that points can overlap.

The layout-only edit changed `scripts/analyze.py` but did not change statistical computation, raw data, or any reported estimate. The regenerated `summary.json` is byte-identical to its pre-revision version.

| Artifact | SHA256 |
|---|---|
| Evaluator used by all saved runs | `2f1801bff9088dd02512ed10a1b06906c3825bac1d83321141069e6781d6492e` |
| Unchanged policy source | `bd87cb1c94618698abf28cc1dea1ca0f7bdcdbb57cf1d4e27844d347b95d98e9` |
| Frozen episode manifest | `8d181ccaa299adf7b6be40a5b311474d5953752c70df5d2123129e532727a63d` |
| Selected controller configuration | `0aeee2a364ac7c559d219485098d8fb6bac424d4bccb55b3bcc6162cae3f2688` |
| Analysis source before plot-only revision | `372b56ee37b7fad6aaadf8658c80f379f2fa241dff55faf6011d8eb6e3a2b011` |
| Analysis source after plot-only revision | `d49300fe76f563820922d998db18efb5d67d7853808bd3d2f8b42449f5f653db` |
| Unchanged summary JSON | `4d8afbd36631c2199571aa0c0d00cfae980163b54ec0b6f6255c8f50136222f3` |

The pretest provenance records project commit `39cc5b0d5424f9c745b71894d51ee9f02124cc62`, upstream Habitat-Lab commit `cdbb4880519505adf45fba0f0c0c3a3fd18a2a55`, Python 3.9.23, Habitat-Sim 0.3.3, and Habitat-Lab package version 0.3.3. The evaluator code and package version strings, rather than a moving release label, identify the tested configuration.
