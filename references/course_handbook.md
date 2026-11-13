**AIAA 4220 · EMBODIED AI**

# **Final Simulation Project Handbook**

## *Five candidate tracks · baseline reproduction \+ one controlled improvement*

**Teams of 2–3 · 15-minute final presentation · 50% presentation \+ 50% written report**

**Fall 2026**

# **1\. Project at a glance**

| Purpose: Reproduce a small embodied-AI baseline, make one technically motivated modification, and use a controlled experiment to determine what changed and why. |
| :---- |

| Team size | 2–3 students. Each student must understand the full project, not only their assigned code. |
| :---- | :---- |
| **Choose one track** | MiniGrid, BabyAI, MuJoCo, ManiSkill, or Habitat. |
| **Presentation** | 10 minutes in the final lecture: plan for 8 minutes of presentation and 2 minutes of questions. |
| **Written report** | Maximum 6 pages for the main text, including figures and tables; references and the contribution/AI-use appendix do not count. |
| **Project grade** | 50% presentation \+ 50% written report. |
| **Submission** | Slides, report PDF/DOCX, code, environment file, README, result files, and at least one short demonstration video. |
| **Deadlines** | The final lecture schedule and electronic submission deadlines are published on Canvas. |

# **2\. Common requirements**

## **2.1 What every team must do**

1. Freeze the software versions and record the hardware, configuration, and code commit used.

2. Reproduce the unmodified baseline under the budget and metrics specified for your track.

3. Choose one primary modification and state one testable hypothesis: what should change, why, and on which metric.

4. Compare baseline and modification fairly using the same budget, seeds or episode lists, and evaluation code. Report all required runs with uncertainty.

5. Explain at least one success and one failure. A negative result is acceptable when the experiment is sound and the conclusion matches the evidence.

## **2.2 What to submit**

1. Presentation slides and the written report.

2. Code plus a short README with install, baseline, modified, evaluation, and figure-generation commands.

3. Pinned environment and configuration files for the reported runs.

4. Raw per-episode results (CSV or JSON), the summary table, and scripts used to make figures.

5. One 30–60 second demonstration video, a team contribution statement, and a generative-AI use disclosure.

| Grading principle: There is no leaderboard. Your modification does not have to outperform the baseline; grading focuses on correctness, fair comparison, analysis, and communication. |
| :---- |

# **3\. Candidate project tracks**

Choose one of the five tracks below. Each track fixes the starting environment, baseline, budget, metrics, and a menu of manageable improvements.

## **3.1 Track 1: MiniGrid — sparse-reward navigation**

| Research question: Can a bounded change improve learning or generalization in a partially observed key-and-door navigation task? |
| :---- |

| Platform | MiniGrid 3.1.x \+ Gymnasium \+ Stable-Baselines3 PPO |
| :---- | :---- |
| **Required environment** | MiniGrid-DoorKey-6x6-v0 |
| **Fixed budget** | 1,000,000 environment steps per seed; 3 seeds. Evaluate 100 episodes per seed on 6×6 and 100 episodes per seed on 8×8 zero-shot transfer. |

## **Required baseline reproduction**

1. Use the official MiniGrid Stable-Baselines3 training tutorial as the code starting point, including the custom MiniGrid feature extractor.

2. Use the partial 7×7 image observation with \`ImgObsWrapper\`; PPO uses the same architecture and hyperparameters for every seed.

3. Train on \`MiniGrid-DoorKey-6x6-v0\` for the fixed budget. Save checkpoints and evaluate every 50,000 environment steps.

4. Evaluate the final policy on the training task and without further training on \`MiniGrid-DoorKey-8x8-v0\`.

**Illustrative course command**

python train\_minigrid.py \--env-id MiniGrid-DoorKey-6x6-v0 \--algo ppo \--total-steps 1000000 \--seed 0

## **Choose one primary improvement**

1. Curriculum: train on 5×5 before 6×6, while keeping the total environment-step budget fixed.

2. Memory: add frame stacking or a recurrent policy and test whether partial observability is reduced.

3. Exploration: add a position/count bonus or another intrinsic reward; evaluate final behavior using the original environment reward.

4. Representation: compare the tutorial CNN encoding with a one-hot object/color/state encoding of the same partial observation.

5. Generalization: randomize room size or object placement during training and evaluate fixed 6×6 and 8×8 test sets.

*An equivalent modification is allowed only with written instructor approval. If you test several variants, designate one primary comparison and treat the rest as ablations.*

## **Required metrics and evidence**

| Measure | Required reporting |
| :---- | :---- |
| Primary metric | Episode Success rate on 6×6; also report zero-shot Success on 8×8. |
| Secondary metrics | Mean return; median steps among successful episodes; training AUC; steps to first 80% Success; wall-clock time. |
| Required evidence | Three-seed learning curves; final 6×6 and 8×8 comparison with uncertainty; two success and two failure trajectories. |

## **Official starting points**

**DoorKey environment:** [https\://minigrid.farama.org/main/environments/minigrid/DoorKeyEnv/](https://minigrid.farama.org/main/environments/minigrid/DoorKeyEnv/)

**Official PPO training tutorial:** [https\://minigrid.farama.org/content/training/](https://minigrid.farama.org/content/training/)

**MiniGrid repository:** [https\://github.com/Farama-Foundation/Minigrid](https://github.com/Farama-Foundation/Minigrid)

## **3.2 Track 2: BabyAI — grounded language imitation**

| Research question: Can a language-conditioned imitation policy execute unseen instructions more reliably or with fewer demonstrations? |
| :---- |

| Platform | MiniGrid/BabyAI environments \+ PyTorch behavior cloning |
| :---- | :---- |
| **Required environment** | BabyAI-GoToLocalS6N3-v0 |
| **Fixed budget** | Generate up to 5,000 successful expert episodes. Train for at most 30 epochs with early stopping; 3 neural-network initialization seeds. Evaluate 300 unseen environment seeds per model. |

## **Required baseline reproduction**

1. Generate successful expert trajectories with \`minigrid.utils.baby\_ai\_bot.BabyAIBot\`. Split by environment seed so no trajectory from a test seed appears in training.

2. Encode the 7×7 image with a small CNN or MLP, the mission with a fixed vocabulary and average 32-dimensional word embeddings, and direction with a one-hot vector.

3. Concatenate the features, use one 128-unit hidden layer, and predict the seven discrete actions with cross-entropy loss.

4. Select the checkpoint using validation action accuracy only. Evaluate closed-loop task Success on unseen seeds; action accuracy alone is not the task metric.

**Illustrative course command**

python train\_babyai\_bc.py \--env-id BabyAI-GoToLocalS6N3-v0 \--demo-episodes 5000 \--epochs 30 \--seed 0

## **Choose one primary improvement**

1. Language encoder: replace average word embeddings with a GRU encoder or a small Transformer.

2. Cross-modal fusion: use FiLM or attention to condition visual features on the mission.

3. DAgger-lite: collect one additional round of states from the learned policy and label them with the BabyAI bot, within the same demonstration budget.

4. Curriculum: train first on \`BabyAI-GoToLocalS5N2-v0\`, then on S6N3, with a fixed total number of expert transitions.

5. Data efficiency: modify regularization or sampling and compare success using 20%, 50%, and 100% of the demonstration set.

*An equivalent modification is allowed only with written instructor approval. If you test several variants, designate one primary comparison and treat the rest as ablations.*

## **Required metrics and evidence**

| Measure | Required reporting |
| :---- | :---- |
| Primary metric | Closed-loop episode Success rate on unseen \`BabyAI-GoToLocalS6N3-v0\` seeds. |
| Secondary metrics | Mean return; median successful episode length; held-out action accuracy; Success on \`BabyAI-GoToLocalS7N4-v0\`; data efficiency. |
| Required evidence | Training/validation loss; three-seed Success comparison; mission-type breakdown; at least three language-grounding failure cases. |

## **Official starting points**

**GoToLocal environment:** [https\://minigrid.farama.org/environments/babyai/GoToLocal/](https://minigrid.farama.org/environments/babyai/GoToLocal/)

**BabyAI bot reference test:** [https\://github.com/Farama-Foundation/Minigrid/blob/main/tests/test\_baby\_ai\_bot.py](https://github.com/Farama-Foundation/Minigrid/blob/main/tests/test_baby_ai_bot.py)

**MiniGrid repository:** [https\://github.com/Farama-Foundation/Minigrid](https://github.com/Farama-Foundation/Minigrid)

## **3.3 Track 3: MuJoCo — robust continuous control**

| Research question: Can a bounded change improve sample efficiency or robustness of continuous locomotion without hiding control cost? |
| :---- |

| Platform | Gymnasium MuJoCo \+ Stable-Baselines3 SAC |
| :---- | :---- |
| **Required environment** | HalfCheetah-v5 |
| **Fixed budget** | 500,000 environment steps per seed; 3 seeds. Evaluate 30 deterministic episodes per seed every 50,000 steps and at the final checkpoint. |

## **Required baseline reproduction**

1. Create \`HalfCheetah-v5\` with the default reward and \`reset\_noise\_scale=0.1\`; record the exact Gymnasium and MuJoCo versions.

2. Train Stable-Baselines3 SAC with \`MlpPolicy\` and a fixed configuration for 500,000 steps. Use identical evaluation episodes and logging for all runs.

3. Evaluate the final policy under the default environment and a robustness condition with \`reset\_noise\_scale=0.2\`.

4. Log total return and the reward components from \`info\`, including forward reward and control cost.

**Illustrative course command**

python train\_mujoco.py \--env-id HalfCheetah-v5 \--algo sac \--total-steps 500000 \--seed 0

## **Choose one primary improvement**

1. Observation normalization with statistics learned from training data only.

2. Robust training with randomized reset noise in \[0.1, 0.3\], evaluated at fixed noise levels.

3. Action smoothness regularization; report the trade-off between return, control cost, and action change.

4. Exploration change: compare standard Gaussian exploration with generalized state-dependent exploration or a justified entropy setting.

5. Observation-noise augmentation during training, evaluated under clean and noisy observations.

*An equivalent modification is allowed only with written instructor approval. If you test several variants, designate one primary comparison and treat the rest as ablations.*

## **Required metrics and evidence**

| Measure | Required reporting |
| :---- | :---- |
| Primary metric | Mean episodic return over 30 deterministic evaluation episodes per seed. |
| Secondary metrics | Forward reward; control cost; mean x-velocity; training AUC; return at \`reset\_noise\_scale=0.2\`; wall-clock time. |
| Required evidence | Three-seed learning curves; return-component table; default-versus-robustness comparison; representative rollout and failure video. |

## **Official starting points**

**HalfCheetah-v5 environment:** [https\://gymnasium.farama.org/main/environments/mujoco/half\_cheetah/](https://gymnasium.farama.org/main/environments/mujoco/half_cheetah/)

**Gymnasium MuJoCo guide:** [https\://gymnasium.farama.org/environments/mujoco/](https://gymnasium.farama.org/environments/mujoco/)

**Stable-Baselines3:** [https\://stable-baselines3.readthedocs.io/](https://stable-baselines3.readthedocs.io/)

## **3.4 Track 4: ManiSkill — tabletop manipulation**

| Research question: Can a bounded policy, reward, or randomization change make simulated pushing more reliable? |
| :---- |

| Platform | ManiSkill 3.0.x \+ official PPO baseline |
| :---- | :---- |
| **Required environment** | PushCube-v1 (state observation mode) |
| **Fixed budget** | 1,000,000 total environment steps per seed; 3 seeds. Use up to 256 parallel environments, reducing this number if hardware requires it while preserving total steps. |

## **Required baseline reproduction**

1. Clone the official ManiSkill repository and use \`examples/baselines/ppo/ppo.py\` as the starting implementation.

2. Train PPO on \`PushCube-v1\` with state observations and the official dense reward. Record the exact commit and every changed command-line argument.

3. Use the official evaluation setup: reconfigure on reset, avoid partial resets during evaluation, and record complete-episode metrics.

4. Evaluate at least 100 complete episodes per seed. Generate videos from a separate small evaluation run rather than slowing training with rendering.

**Illustrative course command**

python ppo.py \--env\_id="PushCube-v1" \--num\_envs=256 \--total\_timesteps=1000000 \--num\_steps=20 \--seed=0

## **Choose one primary improvement**

1. Curriculum on the initial cube-to-goal distance, while keeping total simulation steps fixed.

2. Domain randomization of cube mass, friction, or goal placement; evaluate both nominal and randomized test conditions.

3. Observation/action normalization or short action-history features.

4. Reward shaping change with a clear decomposition; always evaluate using the standard environment Success and reward metrics.

5. Network or PPO update change supported by one hypothesis, such as hidden size, entropy coefficient, or number of update epochs.

*An equivalent modification is allowed only with written instructor approval. If you test several variants, designate one primary comparison and treat the rest as ablations.*

## **Required metrics and evidence**

| Measure | Required reporting |
| :---- | :---- |
| Primary metric | Episode Success rate (\`success\_once\` or the course evaluation script's equivalent complete-episode Success). |
| Secondary metrics | Success at episode end; normalized dense return; steps to first success; training AUC; nominal and randomized-condition Success; throughput. |
| Required evidence | Three-seed learning curves; standard evaluation table; one controlled ablation; videos showing a typical success and failure. |

## **Official starting points**

**ManiSkill PPO baselines:** [https\://maniskill.readthedocs.io/en/latest/user\_guide/reinforcement\_learning/baselines.html](https://maniskill.readthedocs.io/en/latest/user_guide/reinforcement_learning/baselines.html)

**Official evaluation setup:** [https\://maniskill.readthedocs.io/en/latest/user\_guide/reinforcement\_learning/setup.html](https://maniskill.readthedocs.io/en/latest/user_guide/reinforcement_learning/setup.html)

**Official PPO examples:** [https\://github.com/mani-skill/ManiSkill/blob/main/examples/baselines/ppo/examples.sh](https://github.com/mani-skill/ManiSkill/blob/main/examples/baselines/ppo/examples.sh)

## **3.5 Track 5: Habitat — collision-aware PointNav**

| Research question: Can a simple embodied controller use limited sensor feedback to reach PointNav goals more efficiently and with fewer collisions? |
| :---- |

| Platform | Habitat-Lab stable branch \+ Habitat test scenes and PointNav dataset |
| :---- | :---- |
| **Required environment** | benchmark/nav/pointnav/pointnav\_habitat\_test.yaml |
| **Fixed budget** | No policy training is required. Use three fixed disjoint episode lists totaling at least 100 PointNav episodes. The same lists must be used for baseline and modification. |

## **Required baseline reproduction**

1. Install Habitat-Lab from the stable branch and download \`habitat\_test\_scenes\` plus \`habitat\_test\_pointnav\_dataset\` using the official data downloader.

2. Implement a reactive PointGoal controller using only \`pointgoal\_with\_gps\_compass\`: stop when distance \< 0.2 m; turn left/right when \|angle\| \> 15°; otherwise move forward.

3. The controller may remember its previous action but may not use world-coordinate goals, a top-down map, geodesic shortest-path actions, or \`ShortestPathFollower\` for decisions.

4. Use \`ShortestPathFollower\` only as an optional oracle upper bound. It is not the project baseline and is not eligible as the modification.

**Illustrative course command**

python evaluate\_pointnav.py \--config benchmark/nav/pointnav/pointnav\_habitat\_test.yaml \--controller reactive \--episode-list test\_episodes.json

## **Choose one primary improvement**

1. Collision recovery: detect repeated blocked forward actions and execute a short turn/back-off state machine.

2. Depth-based obstacle avoidance using a small central depth region and a left/right clearance rule.

3. Adaptive turning thresholds based on distance to goal or recent heading oscillation.

4. Finite-state controller that separates goal alignment, forward motion, collision recovery, and stopping.

5. A small learned action selector trained only on development episodes, with the same test observations and no oracle information.

*An equivalent modification is allowed only with written instructor approval. If you test several variants, designate one primary comparison and treat the rest as ablations.*

## **Required metrics and evidence**

| Measure | Required reporting |
| :---- | :---- |
| Primary metric | SPL (Success weighted by Path Length); report Success separately so a method cannot hide failures behind efficiency. |
| Secondary metrics | Final distance to goal; collisions per episode; action count; SoftSPL when available; oracle gap to \`ShortestPathFollower\`. |
| Required evidence | Per-seed-set metrics; Success/SPL confidence intervals by bootstrap; collision breakdown; trajectory visualizations for at least two successes and two failures. |

## **Official starting points**

**Habitat-Lab quickstart:** [https\://aihabitat.org/docs/habitat-lab/quickstart.html](https://aihabitat.org/docs/habitat-lab/quickstart.html)

**Habitat-Lab repository and test data:** [https\://github.com/facebookresearch/habitat-lab](https://github.com/facebookresearch/habitat-lab)

**ShortestPathFollower example:** [https\://github.com/facebookresearch/habitat-lab/blob/main/examples/shortest\_path\_follower\_example.py](https://github.com/facebookresearch/habitat-lab/blob/main/examples/shortest_path_follower_example.py)

# **4\. Presentation requirements**

| Time limit: 15 minutes total. Plan a 12-minute talk and 3 minutes for questions. The instructor may stop presentations that exceed the limit. |
| :---- |

1. Use the provided PowerPoint template or preserve the same content order in an equivalent design.

2. Show the task, hypothesis, exact baseline, reproduction evidence, modification, controlled protocol, quantitative results, and failure analysis.

3. Include uncertainty across seeds or episode sets. Do not show only a best run or a single video.

4. Every member must speak and must be prepared to answer technical questions about the complete project.

5. Videos should be short and pre-recorded. Live demos are optional and do not extend the time limit.

**Presentation scoring is defined in \`AIAA4220\_Presentation\_Grading\_Rubric.docx\`.**

# **5\. Written report requirements**

1. Maximum 6 pages of main text, including figures and tables. References and a one-page contribution/AI-use appendix are excluded from the limit.

2. Use the provided report template and retain its section order unless a different order is clearly more readable.

3. Report exact software versions, hardware, training/evaluation budgets, seeds, and any deviations from this handbook.

4. Include a compact baseline-versus-modification table, uncertainty, learning curves when applicable, and failure analysis.

5. Cite code, papers, documentation, pretrained artifacts, and datasets. Do not present generated or copied material as your own.

**Written-report scoring is defined in \`AIAA4220\_Written\_Report\_Grading\_Rubric.docx\`.**

# **6\. Submission checklist**

1. Slides in PPTX and PDF formats.

2. Written report in DOCX and PDF formats.

3. Code repository archive or accessible course repository URL.

4. Pinned environment specification and complete README commands.

5. Raw result files, processed summary table, plot-generation script, and configuration files.

6. At least one 30–60 second demonstration video.

7. Team contribution statement and generative-AI use disclosure.

# **7\. Academic integrity, AI use, and team contribution**

Generative AI tools may be used for learning, code assistance, and debugging if the tool and purpose are disclosed, material assistance is summarized, all generated content is verified, and every team member can explain the submitted work. Undisclosed generated work, fabricated results, or unverifiable experiments may be treated as academic misconduct.

The default is a shared team grade. The instructor may adjust individual marks when presentation performance, repository history, contribution records, or a short individual check indicates a substantial contribution imbalance.

# **8\. Version and troubleshooting policy**

The environment IDs and official links in this handbook were verified against the current official documentation in August 2026\. Simulation libraries change. If an official update breaks the course command, record the error and consult the Canvas troubleshooting post before changing versions or substituting an environment. The Canvas post takes precedence over setup details in this handbook, but the project scope, metrics, and grading rules remain unchanged unless the instructor announces otherwise.