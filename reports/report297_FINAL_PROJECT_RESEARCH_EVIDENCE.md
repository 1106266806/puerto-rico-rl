# Puerto Rico 课程报告材料｜从训练回报到未见阵容

**扩大示范与 PPO 预算**　[四层全决策模型扩量复验](report302_FULL_TRANSFORMER_SCALE.md)将示范从 52 局增至 132 局。同为 32 局 PPO 时，24 组新场景平均名次从 3.417 改善到 2.917，达到进一步复验门槛。继续至 128 局为 2.958，未验证额外收益。两次模仿更新次数和 PPO 采样流不同。旧对照的部分回放已作为本轮示范，比较只使用新场景。

**全决策 Transformer 的补充实验**　[四层全决策模仿与 PPO](report301_FULL_TRANSFORMER_BC_PPO.md)用 52 局示范训练、12 局验证、32 局 PPO，再用 24 组新场景做三方测试。原 N09_P、纯模仿、微调版平均名次分别为 3.625、3.542、3.500。两项主比较均未达到扩测标准。该实验与早期从头训练的全策略网络及局部选角对照分开报告。

**随机对手与模仿学习**　[随机策略池补测](report299_N09_RANDOM_EVOLVER_PILOT.md)的 64 局后来用于开发四层选角模型。[新 24 对整局评测](report300_N09_FOUR_LAYER_EVOLVER_CLONING.md)中模型改变了 66.76% 的选角，两臂平均名次均为 3.54。该结果可以与下方的候选角色排序实验并列讨论，区分模仿对手和提高名次这两个目标。

**选角数据量消融已完成**　[三档同预算训练、独立盲测与验收结果](report298_ROLE_DATA_SCALE_RESULT.md)提供对应图表和英文结果段。正文可将其放在选角整局实验之后，解释增加数据能否让更深的模型从中获益。

**建议标题**　Learning to Play Four-Player Puerto Rico Under Partial Observation

**研究问题**　模型在训练中学到的优势，哪些能在换对手后保留？在一个已会玩的策略上，哪些局部改动能改善整局名次？用这两个问题组织正文。前者连接 PPO、对手变化和封存测试，后者连接市长、选地、建造与选角。所有真人指标留空。

[任务](../prompts/prompt225_FINAL_PROJECT_SPARE_CAPACITY.md) · [原始提案目录](../runs/course_proposal/v3/) · [正式盲测与开发案例](report296_FINAL_PROJECT_NOON_RESULTS.md) · [文献库](evidence/report297_references.bib)

## 1　PPO 如何学会游戏

![按三种奖励各自量纲绘制的训练曲线](evidence/report297_returns.svg)

**Figure 1.** Training returns for three masked PPO agents trained separately against three random opponents. Thin curves show individual updates. Thick curves pool completed episodes over a trailing window of up to 20 updates. Each panel has its own reward scale. One training seed was used per condition.

[Stage C 实验](09_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md) 使用 Basic Game v1、共享两层 128 单元 MLP 主干、策略头和价值头。固定训练种子 17，每种终局奖励训练 100 万环境步，490 次 PPO 更新。学习率 0.0003，γ=0.99，GAE λ=0.95，裁剪 0.2。三个训练轨迹共享种子，不能据此估计不同初始化的波动。观察量为每次更新中完成对局的平均回报，平滑时用完成局数加权。横轴按真实环境步走，含中途断点。

| 终局奖励 | 定义 | 完成局数 | 首 20 次更新 | 末 20 次更新 |
|---|---|---:|---:|---:|
| Rank | 从第一名次组的 +1 线性降至末组的 −1，同组相等 | 4,521 | −0.055 | +0.867 |
| Winner | 包括并列首位在内的赢家得 1，其余 0 | 4,485 | 0.427 | 0.770 |
| VP gap | 本人分数减全桌最高分，最优为 0 | 3,850 | −5.846 | −0.658 |

![固定检查点实战强度及对手变化](evidence/report297_strength.svg)

**Figure 2.** Deterministic evaluation of archived policies. Each point covers 63 game seeds and four seats. A rank-trained policy peaked at 500k among the three evaluated checkpoints. Its weak performance against strategic opponents motivated a broader evaluation protocol.

| 目标 | 对手 | 10 万步 首位率 / 名次 | 50 万步 | 100 万步 |
|---|---|---:|---:|---:|
| Rank | 随机 | 11.11% / 2.996 | 68.25% / 1.460 | 44.05% / 1.992 |
| Winner | 随机 | — | 53.17% / 1.667 | 62.30% / 1.611 |
| VP gap | 随机 | — | 58.33% / 1.714 | 60.71% / 1.726 |
| Rank | Strategic | — | 0% / 3.873 | — |
| Winner | Strategic | — | — | 0.79% / 3.774 |

七个随机评测点、两个 [Strategic 留出点](10_PPO_STAGE_C_STRATEGIC_HOLDOUT_REPORT.md) 共 2,268 局。每个点核对 63 种子 × 4 席，按逐局行复算首位率、名次和 VP。横杠表示没有该次评测。随机桌使用种子 0–62，Strategic 用 1000–1062，跨桌变化包括种子和对手两个因素。历史 first_place 按原始标记计算，不能与 v2 并列首位分摊混算。历史 VP gap 奖励与期末相对三对手均分的 VP 差定义不同。

**可直接使用的结果段落。** The three PPO runs improved their respective training returns, yet the final checkpoint did not consistently maximize playing strength. Under the rank objective, first-place frequency against random opponents fell from 68.25% at 500k steps to 44.05% at 1M. The 1M winner-reward agent finished first in 62.30% of random-opponent games and 0.79% of games against strategic bots on a separate seed set. We therefore compared later policies under matched lineups and reserved two lineups for the final evaluation.

[逐更新 CSV](evidence/report297_updates.csv) · [评测 CSV](evidence/report297_checkpoints.csv) · [原文件 SHA-256](evidence/report297_sources.json) · [复算及绘图](../scripts/course_ppo_evidence.py)。在仓库根目录用项目 Python 执行 `scripts/course_ppo_evidence.py`。只读旧日志，不运行游戏或训练。早期实现版本 `d58344d`。这些曲线是历史训练证据，不能标成最终市长集成的训练曲线。

## 2　把实验编号翻译成方法

下图表示研究决策与实验分支。只有注明继承权重的连线代表续训。正文先用方法名，内部编号仅用于第一次出现及附录。

```mermaid
flowchart TD
 A["Masked PPO • three terminal rewards"] -->|500k rank checkpoint| B["Opponent curriculum"]
 B --> C["Limited self-play • retention failure"]
 C -. "research question" .-> D["Generalist study • MLP vs entity Transformer × opponent pool"]
 D -. "development screening" .-> E["F21 frozen-policy comparison"]
 E --> F["Selected single policy • s0M"]
 F --> G["Mayor ensemble • N08_Y"]
 G --> H["Independent four-lineup test"]
 G --> I["Settler matching rule • development"]
 G --> J["Builder scoring • negative result"]
 G --> K["Role scorer • MLP vs Transformer"]
 K --> L["Depth, width and data ablations"]
```

| 论文中的名称 | 归档身份与问题 | 证据和下一步 |
|---|---|---|
| Reward baselines | Stage C，奖励如何改变学习 | 上述三组各 100 万步。用跨对手评测检查是否学到可迁移策略。 |
| Opponent curriculum | [Stage D](13_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_FINAL_REPORT.md)，从 Rank 500k 续训到 1.3M | 八个留出协议均改善。三 Strategic 桌平均名次改善 0.418，终点仍仅第 3.379。 |
| Limited self-play | [Stage E](14_PPO_STAGE_E_LIMITED_SELF_PLAY_REPORT.md)，针对旧策略训练 | 对三 Strategic 首位率下降 10.94 个百分点，触发保留条件。引入更广对手测试。 |
| Generalist factorial | [Report230](report230_GENERALIST_FACTORIAL_FINAL_DELIVERY.md)，MF/MS/TF/TS | M/T 为 MLP 或实体注意力网络，F/S 为固定池或加入自身快照。每组 3 个从头训练的种子，每个 96 次更新。下节详述。 |
| Objective and critic controls | [目标与折扣](report234_OBJECTIVE_REFINEMENT_FINAL_DELIVERY.md)、[价值网络分离](report237_CRITIC_SEPARATION_FINAL_DELIVERY.md)、[GAE](report272_FINAL_PROJECT_ROADMAP_AND_NIGHT_AUDIT.md) | 7,040 局目标对照未晋级。独立 critic 比共享改善 0.122 名，95% CI [−0.011, +0.243]。λ=1 比 0.95 改善 −0.111 [−0.319, +0.111]。不能宣布这些改动有效。 |
| Frozen-policy selection | [F21 的 r0A 与 s0M 等](report272_FINAL_PROJECT_ROADMAP_AND_NIGHT_AUDIT.md) | 多个历史终点重返 v2 同桌筛选。新开发种子复验 s0M 相对 r0A 在熟悉两桌改善 0.328 [0.104, 0.563]，混合桌留存未全过。[复验](report274_FINAL_PROJECT_REPLICATION_AND_STRENGTH_AUDIT.md) |
| Mayor ensemble | s0M + s1M + s2M，仅工人分配平均合法动作概率，其余由 s0M 决定 | [正式四桌](report296_FINAL_PROJECT_NOON_RESULTS.md) 1,536 局，改善 0.126 名。预留两桌首位份额仍为 1.04%。 |
| Settler capacity rule | N09 P，在 Y 上用公开产能修正选地 | 开发混合桌改善 0.323 名。固定三位 Evolver 桌的分摊首位率为 66.41%，[随机策略池补测](report299_N09_RANDOM_EVOLVER_PILOT.md)仅 1/64。两次对手适配和种子不同，不能分离选地改动的影响。 |
| Builder scoring | [固定头及候选打分头](report285_N08_Y_BUILDER_SCORING_RESULT.md)，包括合法跳过 | 6,144 局，熟悉桌 Y / 固定头 / 候选头平均第 1.650 / 1.924 / 2.281。[回放](report286_N08_Y_BUILDER_REPLAY_DIAGNOSTICS.md) 显示差距主要出现在双方购买不同建筑的对局。 |
| Role reranking | [MLP 与两层注意力模块](report290_N08_Y_ROLE_CONFIRMATION_RESULT.md) | 6,144 局，熟悉桌 Y / MLP / Transformer 平均第 1.661 / 1.666 / 1.663。[首次分歧分析](report291_N08_Y_ROLE_REPLAY_DIAGNOSTICS.md) 分离漏掉机会与改选损益。 |

各行的对手、规则、筛选方式和终点不同。不能连成一条不断上升的战力曲线，也不能相加为一个总提升。

## 3　提案兑现情况及需要保留的限制

**两次 Transformer 研究有不同的估计目标。**

| 项目 | 全策略实体模型 | 选角局部模型 |
|---|---|---|
| 问题 | 改变通用策略表示和对手池，能否从头训练出较强策略？ | 固定会玩的 Y，额外的候选打分能否改进选角？ |
| 训练 | 多阶段策略 PPO，2×2 对照。总计 1,152 次更新、2,359,296 个 learner 微步 | 每根四组相容世界的终局名次差作为监督标签，Huber 损失，非选角不改 |
| 输入与输出 | 实体表示参与通用策略决策。网络参数量不同，不能作为等参数或逐特征完全相同的比较 | 15 行 × 159 维，4 玩家、1 公共、7 角色、3 船。商品和建筑信息汇入特征，不逐栋独立建 token。只打分合法角色，选角无跳过 |
| 证据 | 8,096 局开发评测含 5,984 主评、1,920 敏感性与 192 交叉诊断。固定池 Transformer 相对 MLP 的改善为 −0.2023，校正 98⅓% CI [−0.3976, −0.0273]。无组进入保留测试 | 旧 [384 根深宽对照](report293_N08_Y_ROLE_DEPTH_WIDTH_RESULT.md) 中 4×64 相对 2×64 排序 −0.0156，校正区间跨零。2×88 用于近似匹配参数量。[三档数据消融](report298_ROLE_DATA_SCALE_RESULT.md)中四层额外增益 +0.0085 名，区间跨零，未触发整局确认 |

[全策略实验训练奖励](assets/generalist_factorial_01/training_reward.png) · [策略熵](assets/generalist_factorial_01/training_entropy.png) · [选角编码](../scripts/n08y_role_models.py)。注意全策略实验中的 H_role 指选角时采样、其余取最大概率的推理方式，不能据此将该实验误写成只训练选角。

| 提案工作 | 实际覆盖与报告边界 |
|---|---|
| 四人环境、合法动作、网页和确定性回放 | 已有 v2 可玩包和脚本验收。真人席由脚本操作的记录只作系统证据。 |
| 历史对手入池 | 同架构内 MS−MF 为 +0.0373 [−0.0781, +0.1875]，TS−TF 为 +0.1359 [−0.1157, +0.5078]。未证实稳定优势。 |
| 公开事件历史 | [P3 工程分支](https://github.com/1106266806/puerto-rico-rl/blob/eb1f86c/reports/report253_P3_PUBLIC_HISTORY_PARALLEL_DEVELOPMENT.md) 实现近两个完整轮次事件编码。[阶段记录](report262_BILINGUAL_RESEARCH_PROGRESS.md) 有 46 项 CPU 测试，未取得同预算历史开关的完整强度结论。 |
| 专家建议 | [E6 首次分歧](report258_E6_PUBLIC_ADVICE_SELECTION_RESULT.md) 在 576 个确认场景接受 366 次。学习选择器相对保留原动作的分差改善 +0.520，97.5% CI [−0.139, +1.169]，未通过。 |
| 预算搜索 | [F21 限时终局推演](168_F21_FINITE_SEARCH_VALIDATION_REPORT.md) 10 秒仅 2/24 局面达到两批比较，要求 23/24。432 局开关对照未派发。该验证不覆盖提案所设的全套短视野价值网络搜索。 |
| 配对局、席位、对手与新种子 | 正式赛程已用于 s0M 对 Y。轮座是配对重复，按整种子重采样。未见的是组合，个别成员可能已见。名次提升不能推断每桌夺冠率都提高。 |
| 真人与模仿 | 等待真人实测。本轮无真人录像训练，不把机器人轨迹写成人类示范。日后用于独立测试的对局须与训练隔离。 |

**Scope paragraph.** We evaluated both an entity-based generalist trained with PPO and a supervised role-selection module attached to a frozen policy. The former changed the policy representation across decision types. The latter predicted rank differences for legal roles and retained the original controller for all subsequent decisions outside role selection. They differ in inputs, training objectives and deployment scope. Our evidence for public history concerns implementation and replay checks. Budgeted rollout search failed the coverage criterion for a full policy comparison. Neither feature contributed to the final sealed comparison.

## 4　Related Work

**Game-specific agents.** In Puerto Rico, selecting a role gives other players a chance to act. A player who chooses Captain can score immediately and still lose ground if a rival ships more goods. [Dreżewski and Klęczar (2018)](https://home.agh.edu.pl/~drezew/papers/drezewski2018artificial.pdf) compared scripted and adaptive agents in this game and evaluated them against experienced players. We focus on a complementary question. When the initial board, opponents and focal seat are matched, does replacing one decision rule change the final ranking? Our simulator separates game transitions from what the acting player observes, a distinction also central to frameworks for imperfect-information games such as [OpenSpiel](https://arxiv.org/abs/1908.09453).

**Learning under constrained actions.** [Proximal Policy Optimization](https://arxiv.org/abs/1707.06347) reuses sampled experience across minibatch updates through a surrogate objective. [Generalized advantage estimation](https://arxiv.org/abs/1506.02438) controls the bias–variance trade-off in assigning credit to earlier decisions. This matters when staffing a production building may only generate points several rounds later. We varied the advantage estimator while holding the starting policy and optimizer state fixed. We also mask unavailable actions before selection, following the motivation studied by [Huang and Ontañón (2020)](https://arxiv.org/abs/2006.14171). The simulator checks legality again. A legal action can still be strategically poor, as illustrated by our Builder comparisons.

**Opponent diversity and search.** [Lanctot et al. (2017)](https://arxiv.org/abs/1711.00832) study how policies trained together can become dependent on one another and describe a game-theoretic framework for learning responses to populations. Our fixed and snapshot-inclusive pools provide a narrower empirical test of opponent diversity. We make no equilibrium claim. [AlphaZero](https://arxiv.org/abs/1712.01815) combined learned evaluation, self-play and tree search in two-player board games. In four-player Puerto Rico, role selection can benefit multiple rivals and the future plantation order is hidden. We used paired continuations from compatible worlds for offline labels and measured search coverage separately. The final ensemble acts without online search.

**Representation and evaluation.** [Vaswani et al. (2017)](https://arxiv.org/abs/1706.03762) introduced the Transformer, and [Zambaldi et al. (2018)](https://arxiv.org/abs/1806.01830) used attention to reason about relations between entities in reinforcement learning. A shipping decision illustrates the motivation here. The value of corn depends on available ship space, opponents’ stocks and who acts next. We tested a generalist architecture and a separate role scorer. The scorer can rank alternatives well in states selected by simulation yet change the baseline at the wrong time. We therefore distinguish conditional ranking, thresholded decisions and complete games. Following the emphasis on uncertainty in [Agarwal et al. (2021)](https://arxiv.org/abs/2108.13264), we report paired intervals and specify which variation they capture. Resampling evaluation seeds does not measure the variability of retraining a complete system.

引文按所链版本记录，[BibTeX](evidence/report297_references.bib) 中预印本年份采用首次上线年。游戏论文另附 [Springer DOI](https://doi.org/10.1007/978-3-319-59394-4_8)。文献给出研究动机和方法出处，项目数值由本地实验产生。

## 5　真人测试留位

- 比较已验证的 v2 [s0M](../runs/final_project_20261214/playable-v2-s0M/Start-Puerto-Rico-s0M.cmd) 与 [N08_Y](../runs/final_project_20261214/playable-v2-N08-Y/Start-Puerto-Rico-N08-Y.cmd)。只在实际支持的界面和阵容下记录。已验证的单人界面为一名真人与三个同版本 AI，同时替换三个席位会改变整桌策略分布，不能解释为单一焦点 AI 的因果效果。
- 每局保存匿名参与者、模型版本、规则版本、真人席、总督、对局顺序、双方阵容、终局分数、官方并列组和可复验回放。[空白记录表](evidence/report297_human.csv)。同一批人尽量交替版本和轮换座位，避免所有新模型都在后半场。重复种子可能暴露未来抽牌，请单独记录是否重玩。
- 样本少时逐局列出名次和分差，明确中断和缺失。多位 AI 共处一局不能充作独立比赛。将用于测试的录像隔离保存。正式评价完成后再决定后续研究如何使用真人示范。
