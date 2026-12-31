# Puerto Rico AI · 波多黎各

**Four-player board game simulator and reinforcement learning agent.** In Puerto Rico, choosing a role can help all four players. Can an agent learn when a move will help its rivals more than itself?

[中文概览](#中文概览) · [Research code](https://github.com/1106266806/puerto-rico-rl/tree/cb81a2d7154ea368448beeba679e5ba50f0a52ba/research/economy) · [Play interface](https://github.com/1106266806/puerto-rico-rl/blob/af172c36c7fee6332fe3fa970008b40c110ccea4/docs/local-battle-ux.md) · [Course report](https://github.com/1106266806/puerto-rico-rl/blob/7c2051895b9c30423e84a1f7b94d15c59de2c999/reports/report304_PUERTO_RICO_FINAL_PROJECT.md) · [Experiment index](https://github.com/1106266806/puerto-rico-rl/blob/7c2051895b9c30423e84a1f7b94d15c59de2c999/docs/post-course-experiments.md) · [Verify results](#check-the-numbers)

Our agent **Q earned a 59.73% share of first place** across 8,192 four-player games. Each game paired Q with three opponents sampled from 2,000 Evolver strategies. On the same openings, Q outperformed our previous agent C10 by **5.35 percentage points**. [Full comparison](https://github.com/1106266806/puerto-rico-rl/blob/cb81a2d7154ea368448beeba679e5ba50f0a52ba/reports/report323_C10_ECONOMY_RESULTS.md)

## Project status

| Component | What you can explore |
| --- | --- |
| [Simulator](https://github.com/1106266806/puerto-rico-rl/tree/cb81a2d7154ea368448beeba679e5ba50f0a52ba/src/puerto_rico/core) | All seven roles in the four-player Basic Game, scoring, deterministic replay and a shared [RL interface](https://github.com/1106266806/puerto-rico-rl/blob/cb81a2d7154ea368448beeba679e5ba50f0a52ba/docs/rl-interface.md). |
| [Agent](https://github.com/1106266806/puerto-rico-rl/blob/cb81a2d7154ea368448beeba679e5ba50f0a52ba/research/economy/network.py) | A four-layer Transformer scores every legal action, including optional passes. Q averages the action probabilities of three trained models. |
| [Human play](https://github.com/1106266806/puerto-rico-rl/tree/af172c36c7fee6332fe3fa970008b40c110ccea4/web/src) | A browser interface for one human and three bots, with worker placement on the board and [end-of-game reports](https://github.com/1106266806/puerto-rico-rl/blob/af172c36c7fee6332fe3fa970008b40c110ccea4/reports/report173_LOCAL_BATTLE_MATCH_REPORT.md). |
| [Evaluation](https://github.com/1106266806/puerto-rico-rl/blob/7c2051895b9c30423e84a1f7b94d15c59de2c999/docs/post-course-experiments.md) | Matched games, held-out opponents, independent retraining and targeted challengers. [Download the study index](https://github.com/1106266806/puerto-rico-rl/blob/7c2051895b9c30423e84a1f7b94d15c59de2c999/reports/evidence/postcourse_experiment_index.csv). |

> **Where to start** · `main` preserves the [early simulator and its known issues](VALIDATION_REPORT.md). The links above open later revisions. You can verify the headline numbers with Python alone. Playing against trained agents requires separate assets, including weights that are outside this repository.

## How strong is Q?

Quarries make buildings cheaper, but they take up space that could grow crops. **Q** builds on the previous agent **C10** with [features for quarry discounts, worker availability and the cost of giving up a crop](https://github.com/1106266806/puerto-rico-rl/blob/cb81a2d7154ea368448beeba679e5ba50f0a52ba/research/economy/columns.md). **Z** continued training from C10 for the same number of games as Q, with the new inputs set to zero. Each policy faced the same three opponents from the same seat in each opening.

| Opponents (games per policy) | Q | C10 | Z |
| --- | ---: | ---: | ---: |
| Full Evolver pool (8,192) | **59.73%** | 54.38% | 54.03% |
| Held-out pool (4,096) | **59.29%** | 54.57% | 54.09% |
| Fixed E6 (1,024) | **55.57%** | 49.37% | 49.37% |
| Mixed (1,024) | **42.87%** | 36.62% | 39.84% |

The held-out pool contains 400 strategies excluded from training and model selection in this experiment. E6 uses three copies of one Evolver policy. Mixed tables include the earlier B10 agent, one held-out Evolver bot and a player choosing uniformly from legal actions.

Players still tied after the official tie-break split first place equally. The confidence interval for Q’s gain over C10 in the full pool was **+3.84 to +6.89 percentage points** after adjustment for the two primary comparisons. Performance against experienced human players remains an open question.

[Evaluation design](https://github.com/1106266806/puerto-rico-rl/blob/cb81a2d7154ea368448beeba679e5ba50f0a52ba/reports/report322_C10_ECONOMY_DESIGN.md) · [Results and intervals](https://github.com/1106266806/puerto-rico-rl/blob/cb81a2d7154ea368448beeba679e5ba50f0a52ba/reports/report323_C10_ECONOMY_RESULTS.md) · [Machine-readable results](https://github.com/1106266806/puerto-rico-rl/blob/cb81a2d7154ea368448beeba679e5ba50f0a52ba/reports/evidence/economy323/results.json)

## What the experiments taught us

- **Decisions beyond role selection matter.** Our [course project](https://github.com/1106266806/puerto-rico-rl/blob/7c2051895b9c30423e84a1f7b94d15c59de2c999/reports/report304_PUERTO_RICO_FINAL_PROJECT.md) compared masked PPO, public history, limited search and Transformer policies. Across 256 held-out scenarios, the selected policy improved mean finishing position from 2.875 to 2.344. Most of the gain came from decisions after a role was chosen.
- **The lineup changes the outcome.** In [3,072 games with Q, D0 and F0 seated together](https://github.com/1106266806/puerto-rico-rl/blob/08ac073d5b2de6ffa27c22b333cce7b3e3c0b1ff/reports/report323_QDF_TABLE.md), D0 led with 33.37% to Q’s 27.25% and F0’s 26.92%. [Independent retraining](https://github.com/1106266806/puerto-rico-rl/blob/16fedfecdd09ee1a11a8d82afaf44211008f0c73/reports/report324_DF_REPLICATION_RESULTS.md) did not reliably reproduce the advantage of the D and F methods.
- **Getting paid in time matters.** In the [replay study](https://github.com/1106266806/puerto-rico-rl/blob/3e642f07aaa3f92e4d918e2f5528cad7b2688ea5/reports/report327_ECONOMY_REALIZATION.md), Q bought a Factory in 562 games. In 317 games the Factory paid for itself by game end. In only 256 did it pay for itself before the final building phase. Whether buying earlier would help remains open.

[Early experiments](https://github.com/1106266806/puerto-rico-rl/blob/7c2051895b9c30423e84a1f7b94d15c59de2c999/reports/evidence/report304_experiment_index.md) · [Ensemble ablation](https://github.com/1106266806/puerto-rico-rl/blob/048b6be58a4ba0b9f5e2e3c75de537c7011a0532/reports/report312_R40_MEMBERS_RESULTS.md) · [Plantation memory](https://github.com/1106266806/puerto-rico-rl/blob/d0b704125dae0f2312c6d8fa8e43961549a598a7/reports/report317_PUBLIC_LAND_SCALE_RESULTS.md) · [Best-response pilot](https://github.com/1106266806/puerto-rico-rl/blob/b07ed904605ea9bbf4535caebafc5090f6941905/reports/report326_BR_PILOT_RESULTS.md) · [Economic payoff analysis](https://github.com/1106266806/puerto-rico-rl/blob/3e642f07aaa3f92e4d918e2f5528cad7b2688ea5/reports/report327_ECONOMY_REALIZATION.md)

## 中文概览

我们从四人版《波多黎各》的规则模拟器起步，让智能体学会完成整局对战，再逐步加入公开土地记牌和经济决策。**仓库已公开研究代码、实验数据摘要和本地人机对战界面源码。** 训练权重和独立安装包未随仓库发布。最新研究请从[实验目录](https://github.com/1106266806/puerto-rico-rl/blob/7c2051895b9c30423e84a1f7b94d15c59de2c999/docs/post-course-experiments.md)进入，默认分支保留早期验收版本。

采石场能省下建造费，却也会占用种植作物的土地。我们把这笔取舍交给模型学习。每局从 2,000 个 Evolver 策略中随机抽取三名对手，加入采石场信息的 Q 在 8,192 个配对开局中取得 **59.73% 的首位份额**，比原版 C10 高 5.35 个百分点。同等预算续训但不加入新信息的对照组为 54.03%。并列第一按人数平分。

换到 Q、D0、F0 同桌的 3,072 局比赛，D0 以 33.37% 领先，Q 为 27.25%。**对手组合会改变排名，真人对战水平仍待验证。** 目前我们在研究工厂等经济建筑能否及时回本，让赚到的钱赶上最后一次建造。

### 早期融合版能稳定超过 40% 吗？

下图比较课程版 Elite 与早期融合版 N。每批用 512 个新开局，让两版坐在同一位置，分别迎战相同对手。绿色是 N，灰色是 Elite。N 在四批中都超过了预先设定的 40% 目标。

[![四批独立复验中，N 的首位份额为 47.17%、44.63%、47.95%、48.93%，均高于 Elite 和 40% 目标](https://raw.githubusercontent.com/1106266806/puerto-rico-rl/7c2051895b9c30423e84a1f7b94d15c59de2c999/reports/evidence/report309_batches.svg)](https://github.com/1106266806/puerto-rico-rl/blob/048b6be58a4ba0b9f5e2e3c75de537c7011a0532/reports/report309_NIGHT_N_REPLICATION.md)

[独立复验报告](https://github.com/1106266806/puerto-rico-rl/blob/048b6be58a4ba0b9f5e2e3c75de537c7011a0532/reports/report309_NIGHT_N_REPLICATION.md) · [融合与单个成员的比较](https://github.com/1106266806/puerto-rico-rl/blob/048b6be58a4ba0b9f5e2e3c75de537c7011a0532/reports/report312_R40_MEMBERS_RESULTS.md)

## Check the numbers

You can verify the headline figure with Python 3.12 and the published summaries. The calculation uses only the standard library.

```sh
git clone --depth 1 --branch codex/c10-economy-1225 https://github.com/1106266806/puerto-rico-rl.git puerto-rico-study
cd puerto-rico-study
```

Run the following in Python from that directory. Each of the four batches contains 2,048 openings. The first metric in each row is the share of first place.

```python
import json
from pathlib import Path
from statistics import mean

data = Path("reports/evidence/economy323/recount.json")
pool = json.loads(data.read_text(encoding="utf-8"))["tables"]["RANDOM"]
for i, name in enumerate(pool["names"]):
    share = mean(batch["mean"][i][0] for batch in pool["batches"].values())
    print(name, f"{share:.2%}")
```

The output lists P (frozen C10), Z (continued training) and Q (quarry features).

```text
P 54.38%
Z 54.03%
Q 59.73%
```

<details>
<summary>Run the headless simulator or check the course results</summary>

From the same research checkout, the following command plays a random game and verifies that replaying its actions gives the same final state hash.

```sh
python scripts/play_random_games.py --games 1 --seed 42
```

To check the separate [course results](https://github.com/1106266806/puerto-rico-rl/blob/7c2051895b9c30423e84a1f7b94d15c59de2c999/reports/report303_FULL_POLICY_STRENGTH_SPRINT.md) from the archived game tables, run these commands in a Python environment with NumPy. Omit `--quick` to recompute the bootstrap intervals.

```sh
python -m pip install numpy
python scripts/sprint_recheck.py --quick
```

</details>

<details>
<summary>Develop the original simulator on main</summary>

Use a separate checkout of `main` for the original baseline. The [validation report](VALIDATION_REPORT.md) records known rule, observation and web integration issues. For the updated interface, see the [local play guide](https://github.com/1106266806/puerto-rico-rl/blob/af172c36c7fee6332fe3fa970008b40c110ccea4/docs/local-battle-ux.md).

```sh
python -m pip install -e ".[dev,server]"
python -m pytest
python scripts/benchmark_env.py --games 20
python -m uvicorn puerto_rico.server.app:app --app-dir src --reload
```

The [web client](web/) uses React and Vite. To inspect it separately, use a second terminal. The original Vite configuration lacks an API proxy. In Windows PowerShell, use `npm.cmd` if script execution is restricted.

```sh
cd web
npm ci
npm run dev
```

[Engine](src/puerto_rico/core/) · [Bots](src/puerto_rico/bots/) · [RL adapter](src/puerto_rico/rl/) · [API](src/puerto_rico/server/) · [Tests](tests/) · [Rule notes](docs/rules-reference.md)

</details>

## Credits

This project began as a four-person graduate course project. The [course report](https://github.com/1106266806/puerto-rico-rl/blob/7c2051895b9c30423e84a1f7b94d15c59de2c999/reports/report304_PUERTO_RICO_FINAL_PROJECT.md) describes the contributions and research background. The simulator follows the original four-player Basic Game as documented in the [Rio Grande Games rulebook](https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf).
