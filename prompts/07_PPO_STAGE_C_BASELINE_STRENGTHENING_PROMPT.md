# 07_PPO_STAGE_C_BASELINE_STRENGTHENING_PROMPT.md

## Purpose

本阶段目标：

在已经完成 PPO Stage B 的基础上，进一步提升 Puerto Rico AI 的策略强度。

当前已知状态：

-   PPO pipeline：PASS
-   Learning signal：PASS
-   PPO 已明显超过 RandomBot
-   Git milestone：`ppo-stage-b-v0.1`

本阶段目标：

> 将 PPO 从"证明可以学习"提升为"可靠 baseline"，为未来 self-play
> 做准备。

------------------------------------------------------------------------

# Git 工作规则

当前开发分支：

``` text
feature/ppo-stage-c
```

不要在以下分支继续开发：

``` text
main
fix/acceptance-p0
```

禁止自动：

-   merge
-   tag
-   删除历史版本
-   修改已有 Prompt / Report 编号

除非用户明确要求。

------------------------------------------------------------------------

# 开始前检查

执行：

``` bash
git status
git branch --show-current
git log -3 --oneline --decorate
```

确认：

-   当前 branch 为 `feature/ppo-stage-c`
-   工作区状态正常
-   基线版本为 `ppo-stage-b-v0.1`

------------------------------------------------------------------------

# 必须读取的文档

开始前读取：

``` text
AGENTS.md

reports/06_PPO_BASELINE_STAGE_B_REPORT.md

docs/rl-interface.md
docs/action-model.md
docs/architecture.md
```

确认：

-   action schema
-   observation schema
-   reward 定义
-   checkpoint 格式

不要重新设计已经稳定的 RL 接口。

------------------------------------------------------------------------

# Stage C 任务范围

## PPO 长训练实验

将训练规模从：

``` text
Stage B:
约 100k PPO steps
```

扩展到：

``` text
Stage C:
1M PPO environment steps
```

要求保存：

``` text
100k checkpoint
500k checkpoint
1M checkpoint
```

比较不同 checkpoint 的学习曲线。

------------------------------------------------------------------------

# Evaluation 强化

建立更加严格的固定评测协议。

至少：

``` text
250 games
```

要求：

-   seat rotation
-   fixed evaluation seeds
-   deterministic evaluation policy

记录：

-   first place rate
-   joint first rate
-   average rank
-   average VP
-   score margin
-   每个 seat 的表现

------------------------------------------------------------------------

# PPO vs HeuristicBot

训练阶段保持：

``` text
PPO vs RandomBot
```

不要改变训练分布。

新增评估：

``` text
PPO vs HeuristicBot
```

目的：

验证 PPO 是否学到了更接近真实玩家的策略。

------------------------------------------------------------------------

# Reward Ablation Experiment

保持：

-   网络结构
-   seed
-   training steps
-   evaluation protocol

只改变 reward。

比较：

``` text
terminal_rank

terminal_score_margin

winner_only
```

输出实验分析。

------------------------------------------------------------------------

# 禁止事项

本阶段禁止：

``` text
self-play
MAPPO
league training
historical policy pool
MCTS
Transformer
修改核心规则
暴露 hidden information
```

如果发现问题：

优先检查：

-   observation
-   reward
-   mask
-   optimizer
-   training configuration

不要修改游戏规则帮助 PPO。

------------------------------------------------------------------------

# Git 与文件规范

不要提交大型训练产物：

``` text
runs/
checkpoints/
*.pt
*.pth
```

只提交：

-   source code
-   configs
-   scripts
-   reports
-   小型 metadata

------------------------------------------------------------------------

# Report 归档

任务完成后生成：

``` text
reports/07_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md
```

规则：

-   如果 reports 中已有更高编号，使用最大编号 + 1；
-   不覆盖旧报告；
-   不重新编号历史文件。

------------------------------------------------------------------------

# Prompt 归档

本 Prompt 已实际执行后归档：

``` text
prompts/07_PPO_STAGE_C_BASELINE_STRENGTHENING_PROMPT.md
```

规则：

-   当前 prompts 最大编号为 06；
-   本阶段使用 07；
-   不重新编号旧 Prompt。

------------------------------------------------------------------------

# Definition of Done

## Pipeline

必须满足：

-   PPO 可稳定训练；
-   无 NaN；
-   checkpoint 可恢复；
-   evaluation 可复现。

## Learning

完成：

``` text
100k
500k
1M
```

三个阶段比较。

分析：

-   first place
-   average rank
-   VP
-   score margin

## Strength

完成：

-   PPO vs RandomBot
-   PPO vs HeuristicBot

## Analysis

完成：

-   reward ablation
-   learning curve
-   performance comparison

## Maintenance

完成：

-   tests pass
-   lint pass
-   type check pass
-   Prompt 归档
-   Report 归档

------------------------------------------------------------------------

# Final Report 输出格式

任务结束后输出：

``` text
Branch:

Commit:

Training steps:

Best checkpoint:

RandomBot evaluation:

HeuristicBot evaluation:

Reward experiment:

Tests:

Report:

Remaining risks:

Recommendation:
```

------------------------------------------------------------------------

# Final Goal

证明：

> PPO 不只是能够学习，而是在更严格评测环境下持续提升，并成为进入
> self-play 前可靠的 AI baseline。
