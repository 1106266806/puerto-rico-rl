# 为四人桌游《波多黎各》训练 AI 玩家

研究生 LLM 课程 · 项目中期汇报 · 2026 年 11 月 23 日

## 一个决定如何改变四个人的局面

假设轮到你选角色。你手里有两桶玉米，选船长就有机会上船得分。但桌子另一边的玩家手里有五桶货，也在等你选船长。你还会选吗？

这就是我们选择《波多黎各》研究游戏 AI 的原因。在这款四人策略桌游里，每个玩家经营自己的岛屿，靠运货和建造等方式积累胜利分数。最有意思的一条规则是，一个人选角色，其他人也有机会执行对应的行动。所以，即使你的决定能让自己得分，也可能让对手领先得更多。

我们想做一个能稳定挑战熟练玩家的 AI。它和人遵守相同的信息规则：可以看见刚才谁往船上装了多少桶货，可以数自己的分数筹码，但不能直接读取对手藏起来的筹码，也不能偷看下一块会翻出的种植园。到中期，我们已经做出能让人和机器人打完整局的环境，也开始回答一个更具体的问题：当两个策略对同一个局面意见不同时，听谁的更好？

## 怎么让机器学会做选择

我们先写了一套能脱离网页独立运行的规则引擎。人玩的时候，网页向引擎询问桌面状态和合法动作；机器训练的时候，同一套引擎可以自动推进成百上千局。只要给出相同的随机种子和动作序列，就能重现同一盘棋。这样，怀疑某一步有问题时，我们就能回到做决定的那一刻。

我们尝试了两种方法。第一种是强化学习。我们用 PPO，也就是近端策略优化，让机器人反复打完整局，根据最终名次调整它在不同局面下选择各个合法动作的概率。第二种方法专门研究分歧。我们保留一个训练好的策略，让另一个专家策略提建议。从同一个局面出发，把两种选择分别走到终局，看哪种选择给这个玩家留下了更大的分数优势。这里的专家也是程序，它给出的建议同样需要检验。

## 一条先升后降的学习曲线

先看一个早期实验。桌上有一个按终局名次训练的 PPO 玩家，另外三位都随机选合法动作。我们保存了三个训练时刻的模型，用同样的 63 个随机种子测试，让模型轮流坐遍四个位置。每个时刻都打了 252 局。

| 训练步数 | 10 万 | 50 万 | 100 万 |
| --- | --- | --- | --- |
| 四人局第一名率 | 11.11% | 68.25% | 44.05% |

如果只展示中间一列，大家可能会觉得这个 AI 已经很强了。但训练步数翻倍后，第一名率反而降了约 24 个百分点。而且这张表只回答了它对三个随机玩家打得怎么样。要知道它能不能应付有长远计划的玩家，就得真的换对手、换局面再测。

## 一次专家建议值多少分

后来，我们把问题缩小到每局的第一次分歧。用刚才的例子来想，原策略想现在运货，专家建议等一轮。我们训练了一个小模型，根据行动前能看到的局面、原策略和两个候选动作，判断要不要听这一次建议。在 576 组配对场景里，每组比较三种打法：坚持原策略、第一次分歧时直接听专家、让小模型决定是否听专家。三种打法都走到终局，一共得到 1,728 个终局结果。

我们看的是自己的终局得分减去三位对手的平均分。让模型挑建议，比照原策略走平均改善了 0.52 分，但 97.5% 置信区间从 −0.14 到 +1.17，包含零。和直接听专家相比，平均也只多了 0.07 分。这些结果还不足以支持换掉现有策略。

下一步，我们想知道，同一个决定的优势，在几次不同的后续对局里还能保留下来吗？值得先把这种比较做得更精确，再到新的对手组合上检验。对这门 LLM 课来说，这也是一个可以接着做的实验：如果将来请语言模型当顾问，即使它能解释“为什么现在该选船长”，我们仍然可以把这一步走到终局，检验听它的建议究竟能不能多赢几分。

# Training an AI Player for Puerto Rico

Graduate LLM course · Midterm project report · 23 November 2026

## One decision changes the game for everyone

Imagine it is your turn. You have two barrels of corn. If you pick the Captain, you get a chance to ship them for points. Across the table, another player has five barrels waiting to go. Would you still pick the Captain?

That question is why we chose Puerto Rico. It is a four-player board game in which each player runs an island and scores points by shipping goods and constructing buildings. When one person picks a role, the others also get a chance to take the corresponding action. A move can help you and still leave you further behind.

Our long-term goal is to build an agent that can consistently challenge experienced players under the same information rules. It can see a shipment and count its own points. Its opponents’ point chips and the order of the plantation deck stay hidden. At this midpoint, people and bots can play full games under the same rules. We can also ask a narrower question. When two policies disagree about a move, can the agent tell whose advice to take?

## How the agent learns to choose

We built a rules engine that runs independently of the web interface. The interface asks the engine what a player can see and which moves are legal. The training program uses the same engine to play games. With the same random seed and sequence of moves, we can return to the exact decision we want to study.

We have tried two approaches. The first is reinforcement learning. We use Proximal Policy Optimization, or PPO, to play games repeatedly and adjust the probability of each legal move using feedback such as final rank. The second starts with a disagreement. We keep a trained policy fixed and ask an expert policy what it would do. From the same position, we play out both choices and compare the final scores. The expert is itself a program, so we can test when its advice helps.

## What happened when we doubled training

In an early experiment, we trained one PPO player using final rank as its reward. Its three opponents picked legal moves at random. At each checkpoint, we tested the agent on the same 63 seeds and rotated it through all four seats, for 252 games per checkpoint.

| Training steps | 100,000 | 500,000 | 1,000,000 |
| --- | --- | --- | --- |
| First-place rate | 11.11% | 68.25% | 44.05% |

At half a million steps, the agent took first place about two games out of three. When we doubled training, its first-place rate fell by about 24 percentage points. The middle number would make a good headline, but it leaves out both the later drop and the fact that all three opponents played randomly. Facing players who plan ahead is a separate test.

## What one piece of advice was worth

In a later experiment, we focused on the first disagreement in each game. Think back to the Captain. One policy wants to ship now, the other wants to wait. We trained a small model to decide whether to take the advice using information available before the move. We compared three ways to play each of 576 matched scenarios: keep the original move, take the expert’s first suggestion, or let the model choose. That gave us 1,728 completed games.

We measured our player’s final score minus the other three players’ average. Letting the model choose improved this margin by 0.52 points on average over keeping the original move. The 97.5% confidence interval ran from −0.14 to +1.17 points. The gain over always taking the first suggestion was just 0.07 points. We kept the original policy because the evidence for a consistent gain was too weak.

Next, we want to find out whether a move keeps its advantage when we play out several different endings from the same position, then test it against new opponent lineups. That gives us a concrete link to language models. If we later ask an LLM whether to pick the Captain, we can listen to its explanation and also play the game to the end. How many points was that advice actually worth?

## 项目资料与数据来源 · Project sources

- README.md — 游戏、网页、回放与训练接口 / Game, web interface, replay and training.
- reports/09_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md — 三个训练时刻的固定对手评测 / Fixed-opponent checkpoint evaluation.
- reports/report258_E6_PUBLIC_ADVICE_SELECTION_RESULT.md — 专家建议的配对实验 / Matched advice experiment.
- reports/report260_F_DRIVE_MIGRATION_AND_E6_SALVAGE.md — 后续重复对局的研究进度 / Follow-up on repeated continuations.
