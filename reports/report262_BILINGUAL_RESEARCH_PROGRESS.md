# 四人桌游波多黎各中的策略学习与评测

研究生 LLM 课程项目研究报告　｜　2026 年 11 月 23 日

## 研究问题与阶段结论

你有两桶玉米，对手有五桶货。选船长可以把自己的玉米运走换分，也可能正好给对手开船的机会。这一步的价值取决于船上还能装什么、谁先行动，以及推迟装船会怎样影响后续生产。在原版四人《波多黎各》中，一位玩家选择角色后，其他人也能依次执行相应行动。个人收益、相对名次和对手的回应由此交织在一起。即便把规则记得滚瓜烂熟，机器仍要学会判断一个合法动作在特定桌面上是否值得执行。

**研究目标。** 我们希望训练出能独立行动、在不同对手组合中保持实力，并最终能稳定挑战熟练人类玩家的策略。近期参照物是项目使用的强专家程序 E6。要证明学生超过专家，需让两者分别坐到相同座位，面对相同对手与配对局面，再检验这种收益能否延伸到未参与训练的组合。真人水平仍需通过专门的人机对局衡量。[A, B]

**问题建模。** 这是一个轮流行动、部分可观察的四人决策问题。对局引擎保存完整状态，策略接收当前玩家有权看到的观察，并从当下合法动作中选择一个。玩家知道自己的分数筹码，可以观察公共装船和得分事件，但不能查询对手持有的秘密筹码总数或未来牌序。四个人各自追求名次和得分，很难用一个始终与自己利益相反的“对手”概括另外三人的行动。

**阶段结论。** 项目已经具备完整对局、确定性回放、人机交互及多策略评测能力。历史实验显示，改变训练对手可以改善特定桌型的表现；换用更复杂的网络，或增加一次专家建议，均需独立检验。目前最有信息量的结果，是我们能够重现技能在哪些对手、座位和决策类型上改善，又在哪里消失。对熟练人类的稳定优势仍是开放问题。

## 技术调研如何改变项目设计

**策略优化从哪里起步。** PPO 从当前策略产生的轨迹中学习，通过限制新旧策略概率比对更新目标的影响，控制一次更新幅度。Rudolph 等对不完全信息游戏的重新评估显示，通用策略梯度方法在其测试环境中仍具有竞争力。这给了我们保留简单基线的理由：先测清一个较小网络在四人桌上能学到什么，再给结构改动相同的比较条件。论文中的可利用度与本项目的平均名次衡量不同问题。[1, 2]

**对手应该从哪里来。** PSRO 反复针对一组策略的混合分布学习响应，解释了为什么只打一个固定对手容易学出专门针对它的打法。本项目采用成本较低的做法，将随机玩家、规则型策略、冻结的旧模型和专家组合成不同的桌子；部分实验允许把自己的历史快照加入池中。训练后要回到旧对手上复测，看新能力是否以丢失已有能力为代价。完整求解 PSRO 元策略仍属调研范围。[3, B, D]

**每一步值得花多少算力。** Ataraxos 将自我对抗和决策时搜索结合，ReBeL 说明隐藏信息会改变搜索问题的定义，GenBR 则在规划中显式考虑对手模型和潜在世界状态。由此得到的设计取舍是，搜索必须服从玩家的信息边界，且要把额外思考时间计入成本。四人桌上的三位对手各有利益，ReBeL 在双人零和设定下的收敛结论无法直接给出本项目的实力保证。由于我们已有精确规则引擎，首轮候选推演可以直接调用规则，无需先训练世界模型。[4–6, B, H]

**从调研到假设。** 我们把下一代路线拆成可比较的环节：先固定规则与输入，再比较棋盘表示，随后检验公开历史、历史对手联赛和预算受限的搜索。有限专家示范可以穿插其中。每一环都要说明改了哪个变量、与谁比较，以及什么结果足以改变下一项技术决策。[B]

## 可复现的系统与可玩的产品

**同一套规则支撑三种用途。** 核心引擎在没有浏览器或神经网络的情况下独立运行。到达选择点时，引擎产生决策请求。网页把合法选择交给人类，策略程序读取当前玩家视图，训练适配器则把棋盘和动作编码为张量与离散编号。各入口最后都向引擎提交同一种语义动作，由引擎验证、推进并记录事件。这样才能检查训练环境和玩家实际玩到的是否是同一款游戏。[A]

**让组合决策可以学习。** 例如，市长阶段允许重新分配工人，一份完整安排可能同时改动多个地块和建筑。如果把所有安排预先枚举成一个列表，动作空间会随局面急剧膨胀。适配器将这类选择分解为有上界的微动作，最后仍由核心检查完整方案。策略在采样前屏蔽非法动作；回放记录有规则含义的选择，不依赖某个网页按钮的坐标。给定相同种子与动作，如果重放得不到相同终局，就能沿事件序列追查。[A]

**可展示的产品。** 项目另有通过验收的 Windows 离线对战版本。验收中从独立目录启动服务，浏览器默认配置为一位真人对三位 Evolver 1.52，实际创建了对局并核对了 AI 提交的动作。这项成果把“人能否坐下来玩”落到了产品上。安装包中的对手身份也很重要：观众看到的是可用的专家程序，学生网络的训练成绩要由单独的评测报告支持。[C]

**评测单位。** 我们分别报告第一名率、平均名次，以及焦点玩家终局分数减去其余三人平均分的分差。选择角色时的小优势最终可能只改变名次，不明显改变绝对得分。对照实验尽量固定对手、对应种子和座位轮换；在专家建议实验中把同一场景的不同处理一起重抽样，以保留它们之间的相关性。[D, I]

## 从强化学习基线到跨对手评测

早期基线使用两层各 128 单元的多层感知机（MLP）。策略头为合法动作分配概率，价值头估计从当前局面继续行动可获得的回报。在下表中，训练奖励来自终局名次。每个模型都对阵三位随机对手，用相同的 63 个种子轮换四个座位，每行 252 局。三个时刻出自同一训练过程，因此不能把它们当成三次独立训练。[D]

| 训练步数 | 第一名率 | 平均名次（越低越好） |
| --- | --- | --- |
| 10 万 | 11.11% | 2.996 |
| 50 万 | 68.25% | 1.460 |
| 100 万 | 44.05% | 1.992 |

**更换训练对手带来的实际进展。** 50 万步到 100 万步，第一名率回落 24.20 个百分点。后续课程训练从 50 万步模型出发，引入规则型对手和历史策略。在八种留出评测配置中，终点模型的第一名率和平均名次都优于早期基线。其中，面对三位战略启发式玩家，平均名次改善约 0.42 名，第一名率为 5.47%。这同时给出了进步的幅度和距离稳定获胜的差距。再往后的受限自我对抗中，对同类战略对手的第一名率较该阶段起点回落 10.94 个百分点。[D]

**更换网络能否带来额外收益。** 一项二乘二实验比较 MLP 与实体 Transformer，并分别使用固定对手池或加入自身快照的对手池。实体模型可用注意力表示船只、货物和玩家之间的关系。四个条件各用三个训练种子，共完成 8,096 局开发评测。在固定对手条件下，Transformer 相对 MLP 的平均名次差了 0.20 名，校正区间对应的名次改善为 [−0.398, −0.027]。两种网络参数量不同，预算固定，因此结论只适用于本次实现。四组均未达到进入保留测试的标准。[E]

## 从专家示范到单步干预

**专家能教会什么。** 一条路线是先模仿专家选择，再让学生凭自己的轨迹做 PPO 更新。项目使用战略启发式玩家的选角示范做过对照。相对直接 PPO，选角模仿组在指定五桌的主要评测模式下平均改善 0.231 名，但第三个训练种子退化了 0.181 名。这个结果促使我们把问题缩小：先弄清某条建议何时有益，再决定是否把它用于更大范围的训练。[F]

**三种打法从同一个分歧开始。** 在 E6 实验中，先冻结原策略，找到它与专家第一次提出不同动作的位置。分别执行两种动作并推演到终局，得到配对的收益标签。384 个采集局面形成 768 组配对标签，用于训练一个径向基函数回归器。它根据行动前公开信息、自身策略来源和两个候选动作预测采纳价值。确认阶段固定模型与采纳门槛；同一场景分别测试沿用原动作、直接采纳首条建议、由回归器决定是否采纳，之后不再寻找第二次机会。[I]

| 576 组三种打法的配对确认 | 平均分差改善 | 97.5% 区间 |
| --- | --- | --- |
| 学习筛选相对沿用原动作 | +0.520 分 | [−0.139, +1.169] |
| 学习筛选相对直接采纳建议 | +0.067 分 | [−0.355, +0.482] |

**结果如何解释。** 三组共 1,728 个计入统计的终局。模型采纳了 366 次建议。两个区间都跨过零，第二个比较尤其重要：即便新增模型有时选对了，也尚未证明学习“何时听”比直接听首条建议更有价值。576 个场景中有 530 个在第一轮就出现分歧，因而对中后盘建议的判断也有限。项目保留了原策略。[I]

## 仍待验证的路线与下一步

**公开历史能否帮助跨轮规划。** 两个局面即使当前资源相近，也可能经历过很不一样的生产和出货过程。公开历史分支已实现最近两个完整轮次的选角、生产、售货与出货事件编码，并可接入 MLP。该分支通过了 46 项 CPU 测试，包括改变秘密字段后的观察检查和确定性回放。正式训练、开发评测和保留测试尚未执行。下一组有解释力的实验是保持架构、起点与训练预算一致，只改变是否提供有效的历史信息。[G]

**搜索是否来得及。** 项目在冻结模型上试过对候选动作逐一推演至终局。在 24 个预登记局面中，每步给 10 秒，仅 2 个局面完成至少两批候选比较，目标是 23 个。因此原定的 432 局留出强度对照没有启动。这首先定位了运行时间限制。若改进推演效率，应先复测同一覆盖指标，再比较有搜索和无搜索的完整对局成绩。[H]

**下一步的优先问题是标签精度。** 相同的开局决策，可能因另外三人的后续选择得到很不同的最终回报。后续精度实验已核验 86 对新增标签，原定目标为 2,304 对；172 条完整分支合计 51,517 个动作已成功回放。该实验停在数据收集阶段，新筛选器尚未拟合。更精确的比较能帮助决定是否值得继续学习建议；即便结果转正，也还要在新桌型上检验独立学生，并另行安排熟练玩家对局。[J]

**与 LLM 课程的连接。** 一个可检验的扩展是让语言模型充当限次顾问。把同一份玩家可见局面、角色规则与合法动作发给它，要求返回一个动作和简短理由。冻结提示词与推理预算，用同一批场景比较原策略、现有专家和 LLM 建议，并记录不合法推荐率、响应耗时和终局分差。这样可以找出“理由听起来合理，行动却损失分数”的具体局面。这是下一阶段可选课题，现有实验成绩来自规则程序、强化学习与监督学习模型。

# Learning and Evaluating Policies for Four Player Puerto Rico

Graduate LLM course research report　｜　23 November 2026

## Research question and findings to date

You have two barrels of corn. Another player has five barrels ready to ship. Picking the Captain gives you a chance to score, but it also lets that player load a ship. The value of your move depends on which ships are available, who acts next, and what happens to production if you wait. In the original four-player Puerto Rico, one player selects a role and the others can take the corresponding action in turn. Knowing every rule still leaves a hard question. Under what conditions does an action that helps you score also improve your position at the table?

**Objective.** We aim to train an independent policy that retains its strength across opponent lineups and can eventually challenge experienced people consistently. Our nearer benchmark is E6, a strong program used as an expert in the project. To establish that a student surpasses it, the two policies should occupy the same seat in matched scenarios against the same other players. The comparison should then extend to opponents withheld from training. Human playing strength remains a separate empirical question. [A, B]

**Problem formulation.** We model the game as a sequential, partially observable decision problem with four players. The engine maintains the full state. At a decision point the policy receives the active player’s observation and selects a legal action. A player knows their own point chips and can follow public scoring events. Opponents’ chip totals and the future plantation order are hidden. Each player pursues their own score and rank, so treating the other three as a single adversary would erase strategically important differences.

**Current findings.** The project can run and replay complete games, host human–bot play and evaluate policies against several opponent lineups. Changing the training opponents improved results in specific settings. Experiments with larger networks and expert advice show how readily an apparent advantage can disappear under a different comparison. We do not yet have a human benchmark that establishes consistent wins against experienced players.

## How prior research shaped the design

**Policy optimization.** PPO learns from trajectories sampled by the current policy. Its clipped objective limits the incentive for a single update to move action probabilities too far. Rudolph and colleagues found that generic policy-gradient methods remained competitive in the imperfect-information games they examined. This supports using a small PPO baseline and requiring architectural changes to earn their extra cost. Their exploitability measurements and our four-player average ranks answer different questions. [1, 2]

**Choosing the opponents.** Policy-Space Response Oracles (PSRO) train responses to a mixture of policies. A learner facing a single opponent has an incentive to exploit that opponent’s habits, even when the resulting behaviour transfers poorly. We borrow the population idea at a manageable scale. Our tables combine random players, scripted strategies, frozen checkpoints and experts. Some experiments also add snapshots of the learner itself. Retesting against older opponents reveals whether a new skill came at the expense of an earlier one. We have not implemented a full PSRO meta-strategy solver. [3, B, D]

**Spending computation at decision time.** Ataraxos combines self-play and test-time search. ReBeL formalizes why hidden information changes what search can legitimately use. GenBR explores planning with an opponent model and sampled world states. We draw two design requirements from this work. A search procedure must respect what the acting player can know, and its playing strength must be reported alongside the time it consumes. ReBeL’s convergence result concerns two-player zero-sum games. Our four-player setting requires empirical validation. Since an exact rules simulator already exists, early rollouts can use it directly without fitting a world model. [4–6, B, H]

**The resulting research program.** Freeze the rules and player inputs, compare board representations, then test the value of public memory, historical opponents and bounded search. Limited expert demonstrations can enter at several stages. Each experiment needs a named comparison and a result that would change the next design decision. [B]

## A reproducible simulator and a playable system

**One engine serves three clients.** The rules engine runs without a browser or neural network. At a choice point it returns a decision request. The web interface presents legal choices to a person, a bot reads a player-specific view, and the reinforcement-learning adapter encodes observations and actions for a policy. All three submit a semantic action to the engine, which validates it, advances the game and records events. This architecture lets us check that an agent is training on the same game a person actually plays. [A]

**Making large choices learnable.** During the Mayor phase, one worker allocation can change staffing across several plantations and buildings. Enumerating all complete allocations as separate actions would make the decision space grow rapidly. The adapter instead exposes a bounded sequence of smaller choices. The engine validates the completed allocation against the board-game rules. A mask excludes illegal actions before sampling. Replays store game actions, so they remain meaningful outside the interface that generated them. Replaying the same seed and actions should reproduce the same terminal state. [A]

**A concrete product milestone.** The project also tested a standalone Windows edition. In its acceptance run, the local service started from an independently extracted directory. The browser offered one human seat against three Evolver 1.52 agents by default. A game was created and an AI action was submitted and read back. This is a demonstrable interface for human–agent play. The bots in that build have a known identity, which matters when showing it alongside results for a separately trained student. [C]

**Evaluation units.** We report the first-place rate, average finishing rank and, where specified, the focal player’s final score minus the other three players’ mean score. An action can gain points and still lower the player’s rank. Comparisons therefore specify opponents, seeds and seat rotations. In the advice study, resampling keeps the different treatments for a scenario together, preserving their dependence. [D, I]

## From a PPO baseline to cross-opponent evaluation

The early baseline used a multilayer perceptron (MLP) with two hidden layers of 128 units each. Its policy head assigns probabilities to legal actions, and its value head estimates future return. In the experiment below, the reward was based on final rank. Each checkpoint played three random opponents using 63 seeds and all four seat rotations, for 252 games per row. The rows describe a single training trajectory. [D]

| Training steps | First-place rate | Mean rank (lower is better) |
| --- | --- | --- |
| 100,000 | 11.11% | 2.996 |
| 500,000 | 68.25% | 1.460 |
| 1,000,000 | 44.05% | 1.992 |

**What changed when opponents changed.** Doubling training from 500,000 steps reduced the first-place rate by 24.20 percentage points. A subsequent curriculum started from the 500,000-step policy and added scripted opponents and historical policies. Its final checkpoint improved both first-place rate and average rank over the earlier baseline in all eight holdout configurations. Against three strategic heuristic bots, average rank improved by about 0.42 places, yet the agent finished first in only 5.47% of games. A later limited self-play phase lost 10.94 percentage points against that type of lineup relative to its own starting policy. [D]

**What changed when the network changed.** A two-by-two experiment crossed MLP versus entity Transformer with fixed opponents versus a pool that included the learner’s snapshots. An entity model can use attention to represent relationships among ships, goods and players. Each condition used three training seeds. Across 8,096 development games, the Transformer with fixed opponents placed 0.20 ranks worse on average than the corresponding MLP. The adjusted interval for rank improvement was [−0.398, −0.027]. Parameter counts differed and the training budget was fixed. This result applies to the tested implementations. None of the four conditions qualified for the reserved test. [E]

## From expert demonstrations to a one-move intervention

**What can a teacher transfer?** One approach imitates an expert for a short period and then uses the student’s own trajectories for PPO. In a comparison using role choices demonstrated by a strategic heuristic bot, role imitation improved mean rank by 0.231 places over direct PPO under the primary five-table evaluation. The third training seed nevertheless lost 0.181 places. This motivated a more focused question. Can we identify a particular suggestion that helps before attempting to transfer a whole policy? [F]

**Three continuations from the same disagreement.** We froze the original policy and located the first position where its preferred move differed from E6’s. Playing out both actions produced a paired label for their difference in final score margin. We collected 768 paired labels from 384 positions and fitted a radial-basis-function regressor. Its inputs included public information before the move, the student policy’s identity and the two candidate actions. We then froze the regressor and acceptance threshold. Each confirmation scenario had three arms: keep the original action, accept the first expert suggestion, or let the regressor decide. There was no second intervention. [I]

| Paired comparison over 576 scenarios | Mean margin gain | 97.5% interval |
| --- | --- | --- |
| Learned selection versus original action | +0.520 points | [−0.139, +1.169] |
| Learned selection versus taking the advice | +0.067 points | [−0.355, +0.482] |

**Interpretation.** The three arms yielded 1,728 terminal outcomes in the analysis. The selector accepted 366 suggestions. Both intervals include zero. The second contrast is particularly informative because it asks whether learning when to listen adds value over the simpler rule of taking the first suggestion. The experiment did not establish that increment. Moreover, 530 of the 576 first disagreements occurred in round one, limiting what we can infer about later play. The project retained the original policy. [I]

## Open questions and next experiments

**Can public history improve planning across rounds?** Two boards with similar stocks can have quite different histories of production and shipping. A separate branch encodes role selection, production, trading and shipping from the last two completed rounds and feeds the result into an MLP. It passed 46 CPU tests, including checks that changes to hidden fields do not leak into observations and that terminal replays are deterministic. Formal training and development or reserved strength tests were still pending. The informative comparison holds architecture, initialization and training budget fixed while varying access to meaningful history. [G]

**Can search finish in time to help?** A frozen-policy pilot compared candidate actions by simulating continuations to the end of the game. With ten seconds per decision, only two of 24 preregistered positions completed at least two comparison batches. The requirement was 23. The planned 432-game holdout strength comparison therefore did not run. This identifies a throughput bottleneck. An improved implementation should first repeat the same coverage test and then measure full-game outcomes with and without search. [H]

**How precisely can we value a single move?** The score difference between two early moves may vary considerably with subsequent play. A follow-up retained 86 verified additional label pairs out of 2,304 planned. Across 172 complete branches, 51,517 saved actions replayed successfully. Work stopped during collection, before fitting the proposed selector. Reducing uncertainty in these labels would inform whether another selection model is worth testing. A positive result would still leave independent student play against new lineups and a dedicated human study to be evaluated. [J]

**A testable extension for an LLM course.** A language model could serve as a limited-use adviser. Give it the player-visible position, role rules and legal moves, and request one action and a brief rationale. Freeze the prompt and inference budget. Compare the original policy, the existing expert and LLM advice on matched scenarios, recording illegal suggestions, latency and terminal score margin. Replays could then identify positions where a plausible explanation leads to a costly action. This is a proposed experiment. The results above come from programmed opponents, reinforcement learning and supervised learning.

## 实验图与文献　｜　Figure and research references

![训练架构与对手池对平均名次的影响 / Effects on average rank](assets/generalist_factorial_01/rank_gain.png)

图 1　左图比较改变网络或对手池的效果，右图比较四组与各自配对的历史策略。M 与 T 分别指 MLP 和 Transformer，F 与 S 指固定对手池和加入自身快照。点是平均名次改善，横线是校正区间，实线零点代表无变化。虚线是预设的 +0.10 名改善门槛。[E]

Figure 1. The left panel compares mechanisms. The right panel compares each condition with its historical reference. M/T denote MLP/Transformer and F/S denote fixed/snapshot-inclusive opponents. Points show mean rank gain. Horizontal lines are adjusted intervals. The solid line marks zero and the dashed line the prespecified +0.10 threshold. [E]

[1] [Schulman et al. (2017). Proximal Policy Optimization Algorithms.](https://arxiv.org/abs/1707.06347)

[2] [Rudolph et al. (2026). Reevaluating Policy Gradient Methods for Imperfect-Information Games. ICLR.](https://arxiv.org/abs/2502.08938)

[3] [Lanctot et al. (2017). A Unified Game-Theoretic Approach to Multiagent Reinforcement Learning. NeurIPS.](https://arxiv.org/abs/1711.00832)

[4] [Sokota et al. (2026 revision). Scalable Decision Making for Games of Imperfect Information. Ataraxos.](https://arxiv.org/abs/2511.07312)

[5] [Brown et al. (2020). Combining Deep Reinforcement Learning and Search for Imperfect-Information Games. ReBeL.](https://arxiv.org/abs/2007.13544)

[6] [Li et al. (2025). Combining Deep Reinforcement Learning and Search with Generative Models for Game-Theoretic Opponent Modeling. IJCAI.](https://ijcai.org/proceedings/2025/19)

## 项目证据索引　｜　Project evidence

[A] [规则引擎与训练接口 / Simulator and interfaces](https://github.com/1106266806/puerto-rico-rl/blob/1c2c8dc/README.md)

[B] [下一代技术路线 / Next-generation research plan](https://github.com/1106266806/puerto-rico-rl/blob/1c2c8dc/docs/next-generation-expert-pool-local-plan.md)

[B] [设计与验收原则 / Research and evaluation criteria](https://github.com/1106266806/puerto-rico-rl/blob/1c2c8dc/docs/frontier-framework-alignment.md)

[C] [离线版产品验收 / Offline product acceptance](https://github.com/1106266806/puerto-rico-rl/blob/0cbc8be/reports/170_OFFLINE_LOCAL_BATTLE_RELEASE_REPORT.md)

[D] [固定对手训练基线 / Fixed-opponent baseline](https://github.com/1106266806/puerto-rico-rl/blob/1c2c8dc/reports/09_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md)

[D] [对手课程与留出结果 / Opponent curriculum and holdout](https://github.com/1106266806/puerto-rico-rl/blob/1c2c8dc/reports/13_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_FINAL_REPORT.md)

[D] [受限自我对抗 / Limited self-play](https://github.com/1106266806/puerto-rico-rl/blob/1c2c8dc/reports/14_PPO_STAGE_E_LIMITED_SELF_PLAY_REPORT.md)

[E] [网络和对手池的二乘二实验 / Network and opponent-pool factorial](https://github.com/1106266806/puerto-rico-rl/blob/1c2c8dc/reports/report230_GENERALIST_FACTORIAL_FINAL_DELIVERY.md)

[F] [选角模仿对照 / Role imitation comparison](https://github.com/1106266806/puerto-rico-rl/blob/1c2c8dc/reports/report227_ROLE_ECONOMY_LEARNING_FINAL_DELIVERY.md)

[G] [公开历史工程验证 / Public-history implementation](https://github.com/1106266806/puerto-rico-rl/blob/eb1f86c/reports/report253_P3_PUBLIC_HISTORY_PARALLEL_DEVELOPMENT.md)

[H] [固定模型限时搜索 / Search with a frozen policy](https://github.com/1106266806/puerto-rico-rl/blob/1c2c8dc/reports/168_F21_FINITE_SEARCH_VALIDATION_REPORT.md)

[I] [配对专家建议实验 / Paired expert-advice experiment](https://github.com/1106266806/puerto-rico-rl/blob/1c2c8dc/reports/report258_E6_PUBLIC_ADVICE_SELECTION_RESULT.md)

[J] [标签核验与实验进度 / Verified labels and follow-up status](https://github.com/1106266806/puerto-rico-rl/blob/1c2c8dc/reports/report260_F_DRIVE_MIGRATION_AND_E6_SALVAGE.md)
