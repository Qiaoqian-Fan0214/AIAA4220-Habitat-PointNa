# Habitat 项目验收说明

项目服务器：`ssh knowin_A800_1`  
项目目录：`/Knowin_2/demo/leyi/aiaa4220_habitat`

已完成 AIAA4220 Track 5 的实现与实际仿真实验。实验不需要训练神经网络。完整提交前，团队仍需填写真实姓名与个人贡献，并确认 Canvas 公布的模板和展示时长；未代为提交到课程系统。

## 实际结果

在官方 test split 固定抽取的 150 个任务上，四种方法各运行一次，共 600 条正式结果。每个任务最多 500 个动作，三组各 50 个，两个场景在每组各 25 个。

| 方法 | 成功任务 | 成功率 | 平均 SPL | 平均碰撞数 | 平均动作数 |
|---|---:|---:|---:|---:|---:|
| 原始 baseline | 111/150 | 74.0% | 0.7269 | 135.07 | 160.15 |
| 碰撞恢复 | 145/150 | 96.7% | 0.8674 | 12.05 | 65.71 |
| 去掉连续前进的消融 | 106/150 | 70.7% | 0.6976 | 34.54 | 171.25 |
| 最短路径 oracle 参考 | 149/150 | 99.3% | 0.9906 | 0.01 | 42.38 |

主对比成功率提升 22.7 个百分点，95% 配对 bootstrap 区间为 [15.3,30.0] 个百分点。SPL 提升 0.1405，区间为 [0.0825,0.1976]。区间仅描述这些固定场景中的 episode 差异，不证明跨场景或真实机器人泛化。

参数仅在官方 train split 的 30 个独立开发任务上选择。最终配置：连续 3 次前进的估计位移低于 0.03m 后触发，转向 90°，尝试连续前进 8 步；正常导航阈值保持距离0.2m、角度15°。

## 先看哪些文件

- `report.docx` / `report.pdf`：英文报告，包含统计、消融、失败分析和 AI 使用披露。
- `slides.pptx` / `slides.pdf`：英文展示，PPTX 含中文讲解备注。
- `demo.mp4`：48 秒真实仿真并排视频，展示两次成功和两次失败；双方完整轨迹分别压缩到相同片段长度，画面已注明。
- `DEFENSE_ZH.md`：中文讲解与答辩要点。
- `submission_bundle.zip`：代码、配置、真实原始数据、图表、日志、逐案例视频及最终文档的完整交付包；不包含可重新安装的环境与场景资产。解压后在项目根目录运行 `sha256sum -c MANIFEST.sha256` 可验证所有文件。
- 项目根目录 `README.md`：安装、运行、评估和画图命令。
- `results/test/test_episodes.csv`：600 条逐任务记录。
- `results/test/analysis/`：统计表、置信区间、四个案例、轨迹图和碰撞分析。
- `configs/`：固定 episode 列表、有效配置、版本锁和源码/数据哈希。
- `results/recheck/`：两种主方法各 50 个任务的独立复跑记录。

## 验收命令

```bash
ssh knowin_A800_1
cd /Knowin_2/demo/leyi/aiaa4220_habitat
bash scripts/run_python.sh -m unittest discover -s tests -v
bash scripts/run_python.sh scripts/evaluate.py run --method recovery --splits test_a --limit 5 --controller-config configs/selected_controller.json --output results/acceptance_recovery.csv
```

最后一条命令拒绝覆盖已有结果；需要重跑时换一个输出文件名。完整复现全部正式对比可运行：

```bash
HABITAT_GPU_ID=4 bash scripts/reproduce.sh results/reproduction
```

GPU编号可按空闲情况调整。数值评估关闭图像传感器；视频另行渲染。两种主方法各50个任务的10项确定性指标复跑匹配，8个视频对应任务也匹配。墙钟时间受共享机器负载影响，不要求相同。

## 需要理解的限制

方法只接收 PointGoal 距离与方向，并记住过去动作和有限状态。真实坐标、地图、碰撞测量和最短路径只用于评估或可视化；oracle 单独运行。

SPL按移动路径长度计量，原地转圈或撞墙不移动不会直接增加路径长度，因此同时报告碰撞数与动作数。恢复机制在慢速滑动时可能误触发：castle142中 baseline 52步成功，恢复方法却20次恢复后耗尽500步。另一个局限是局部脱困不能保证找到复杂障碍的全局绕行路径。

部署中修复了 Pillow 版本冲突和无图像传感器下跨场景重配置崩溃；采取按场景块重建环境，未改变任务、策略或预算。初次失败的开发尝试保留在 `results/attempt_scene_switch/`，没有纳入正式统计。

手册第1节写8分钟讲解加2分钟问答，第4节写12加3；以Canvas最终通知为准。课程的正式模板和独立rubric没有提供，本项目按手册要求组织内容。成绩由教师评定，结果提升不是成绩保证。
