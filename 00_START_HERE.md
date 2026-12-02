# 00_START_HERE — AIAA4220 Habitat PointNav (KPB v2.0 最终提交版代码库)

> **Dimensionless Kinesthetic Pledge-Bug (KPB v2.0)**：零地图、零深度相机、零训练、$O(1)$ 内存，仅依靠每步 **2 个浮点数**（`pointgoal_with_gps_compass`），在 **全部 400 集官方评测（Primary 150 + Follow-up 150 + Val 100）实现 400/400 = 100.00% 成功率**（All 300 Official Test **SPL 0.9297**, **7.68 碰撞**, **0 回退**），在未见第 3 栋建筑 `apartment_1` 达到 **89.0% / 0.7022 SPL**（+15.0 pp 超过原方案），并在无滑移物理、跨步长/转角迁移、强定位噪声和 256×256 深度传感前沿对比中全面领先。

---

## 1. 无需安装 Habitat：3 秒全量离线验真（推荐审阅第一步）

在任意装有标准 **Python 3.9+** 的 macOS / Linux / Windows 电脑上，直接运行：

```bash
python3 scripts/verify_all.py --require-manifest
```

该脚本将在 **2–3 秒内** 自动执行 7 项刚性审计：
1. **全库 Python 语法编译检查**（`src/`, `scripts/`, `tests/`）；
2. **冻结核 SHA-256 溯源 + AST 传感隔离静态审计**（证明 `kinesthetic_bug.py` 仅导入 Python 标准库、零 Habitat/NavMesh/深度/位姿引用）；
3. **代码洁净度检查**（零硬编码个人路径或服务器私有路径）；
4. **全量自动化单元测试**（零依赖环境运行 40 项单测；含 `pandas/numpy` 环境运行全部 51 项单测）；
5. **离线 300 集 / 18,538 步纯 2-float 轨迹回放隔离审计**（仅喂入 `results/traces/` 中的 2 个浮点数，证明与 Habitat 实测动作 **0 次偏差**）；
6. **全量原始 CSV 与汇总 JSON 逐项数值一致性核对 + 500 集零回退复验**；
7. **`MANIFEST.sha256` 全文件逐一哈希校验**（也可独立执行 `shasum -a 256 -c MANIFEST.sha256` 或 Linux `sha256sum -c MANIFEST.sha256`）。

---

## 2. 推荐阅读顺序

| 优先级 | 文件路径 | 内容说明 |
| :---: | :--- | :--- |
| **1** | `docs/PROJECT_MASTER_DOSSIER.md` | **完整 10 章项目技术总档案**（方法论、公式、Mermaid 状态机、500 集全量表格、7 维消融、4 大压力测试、深度前沿、经典案例与 PPT/Q&A 防守指南） |
| **2** | `docs/VERIFICATION_REPORT.md` | **全量验证签收报告**（本地离线 7 门审计 + Linux Habitat-Sim 实时重跑复现 + 干净压缩包解压复验全记录） |
| **3** | `README.md` | 工程环境安装、完整复现命令与接口说明 |
| **4** | `src/pointnav/kinesthetic_bug.py` | **核心原创算法 KPB v2.0 源码**（纯 Python 标准库、零第三方依赖、冻结配置在 `configs/kpb_v2_selected.json`） |
| **5** | `results/analysis_all_300/main_results.png` & `results/stress/stress_and_frontier_plot.png` | 核心结果柱状图与四大压力测试/深度传感前沿出版级四联图 |

---

## 3. Linux Habitat-Sim 实机一键复现（可选）

如果需要在配备 Habitat-Sim 0.3.3 的 Linux 机器上重新跑仿真并核对确定性：

```bash
# 快速 50 集 (test_a) 实机复现 + 确定性校验 (atol=1e-8) + 轨迹隔离审计（约 3 秒）
bash scripts/reproduce.sh results/reproduction_quick --quick

# 完整 Primary 150 (5 种方法共 750 条轨迹) 实机复现 + 统计出图 + 双审计
bash scripts/reproduce.sh results/reproduction_full

# 完整四大极限压力测试 + Track 5 #2 深度前沿（需 GPU）
HABITAT_GPU_ID=4 bash scripts/run_python.sh scripts/eval_stress_and_frontier.py --output-dir results/reproduction_stress
```
