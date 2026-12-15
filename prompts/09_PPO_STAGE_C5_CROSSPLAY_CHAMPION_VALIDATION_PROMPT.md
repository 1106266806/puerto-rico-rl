# 09_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_PROMPT.md

## Mission

执行 PPO Stage C.5 Cross-Play Champion Validation。

本阶段不是新的 PPO 训练阶段。

当前已经完成 Strategic Holdout：

- `winner_only 1M`
  - 252 games
  - first place: 0.79%
  - average rank: 3.774
- `terminal_rank 500k`
  - 252 games
  - first place: 0.00%
  - average rank: 3.873

两者面对：

```text
3 × StrategicHeuristicBot
```

均未达到 general-strength / stronger-opponent readiness gate。

因此：

> 不开始 self-play、MAPPO 或 league。
>
> 本阶段需要先确定 StrategicHeuristicBot 本身有多强，
> 然后让 Stage C 的三个 PPO policy 真正同桌比赛，
> 判断谁只是擅长压制 RandomBot，
> 谁在面对其他 PPO 和 StrategicHeuristicBot 时仍然更强，
> 并检查是否存在非传递性。

---

# 1. Authoritative Inputs

开始前必须读取：

```text
AGENTS.md

reports/09_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md

reports/10_PPO_STAGE_C_STRATEGIC_HOLDOUT_REPORT.md

prompts/07_PPO_STAGE_C_BASELINE_STRENGTHENING_PROMPT.md

docs/rl-interface.md
docs/action-model.md
docs/architecture.md
```

如果文件实际路径或名称略有差异：

依据：

```text
AGENTS.md
prompts/
reports/
```

寻找正确的已归档版本。

不要创建重复历史文件。

---

# 2. Do Not Repeat Completed Strategic Holdout

以下正式实验已经完成：

```text
winner_only 1M
+
3 StrategicHeuristicBot
```

以及：

```text
terminal_rank 500k
+
3 StrategicHeuristicBot
```

协议：

```text
63 seeds × 4 PPO seats
= 252 games / candidate
```

结果已经归档在：

```text
reports/10_PPO_STAGE_C_STRATEGIC_HOLDOUT_REPORT.md
```

本任务：

> 不重复运行这两组完整 252-game holdout，
> 除非为了极小规模 deterministic / recovery verification。

正式结果直接作为已有证据引用。

---

# 3. Git Rules

建议为本阶段建立独立验证分支：

```text
validation/ppo-stage-c5-crossplay
```

开始前：

```bash
git status
git branch --show-current
git log -5 --oneline --decorate
```

如果当前仍在：

```text
feature/ppo-stage-c
```

且工作区满足安全创建分支条件：

```bash
git switch -c validation/ppo-stage-c5-crossplay
```

随后可以：

```bash
git push -u origin validation/ppo-stage-c5-crossplay
```

如果网络失败：

- 不 reset；
- 不重新建分支；
- 不丢弃 commit；
- 继续本地工作；
- 最终报告说明 push 状态。

禁止：

```text
merge main
merge to main
tag
force push
history rewrite
删除 Stage C branch
```

除非用户明确要求。

允许：

```text
正常 commit
正常 push 当前 validation branch
```

---

# 4. Archive Rules

当前 Prompt 最大编号为：

```text
08
```

因此本 Prompt 必须归档为：

```text
prompts/09_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_PROMPT.md
```

不得：

```text
09_..._FINAL
09_..._V2
重复创建 09 副本
覆盖旧 Prompt
```

当前 Report 已到：

```text
reports/10_PPO_STAGE_C_STRATEGIC_HOLDOUT_REPORT.md
```

因此默认新报告：

```text
reports/11_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_REPORT.md
```

但正式写入前：

检查 `reports/` 当前最大编号。

始终遵循：

```text
max report number + 1
```

Report 和 Prompt 编号互相独立。

---

# 5. Freeze Three Stage C Candidates

本任务必须冻结三个候选。

不允许继续训练。

## Candidate A

```text
ID:
A_terminal_rank_500k

Reward:
terminal_rank

Checkpoint:
runs/ppo_baseline/stage_c_20260826_terminal_rank/checkpoints/step_000500000.pt
```

Stage C RandomBot result：

```text
first place:
68.25%

average rank:
1.460
```

## Candidate B

```text
ID:
B_winner_only_1m

Reward:
winner_only

Checkpoint:
runs/ppo_baseline/stage_c_20260826_winner_only/checkpoints/step_001000000.pt
```

Stage C RandomBot result：

```text
first place:
62.30%

average rank:
1.611
```

Strategic Holdout：

```text
first place:
0.79%

average rank:
3.774
```

当前相对优先 candidate。

## Candidate C

```text
ID:
C_score_margin_1m

Reward:
terminal_score_margin

Checkpoint:
runs/ppo_baseline/stage_c_20260826_score_margin/checkpoints/step_001000000.pt
```

Stage C RandomBot result：

```text
first place:
60.71%

average rank:
1.726

average VP:
40.607
```

虽然 RandomBot first-place 不如 A/B，

但它：

```text
reward objective 不同
平均 VP 最高
```

因此必须进入 cross-play。

不得提前淘汰。

---

# 6. Candidate Integrity

正式实验前，对 A/B/C 执行：

```text
strict checkpoint load
global step validation
reward type validation
action schema validation
observation schema validation
SHA-256
git provenance
```

报告：

```text
candidate
checkpoint path
SHA-256
global step
reward type
action schema
observation schema
source commit
```

预期：

```text
A = 500000
B = 1000000
C = 1000000
```

如果 checkpoint 不存在：

禁止重新训练一个替代 checkpoint。

必须明确报告缺失。

---

# 7. No Training Rule

本任务严禁：

```text
PPO training
fine-tuning
optimizer.step
gradient update
learning-rate tuning
reward tuning
network redesign
observation redesign
action redesign
```

不得：

```text
继续把模型训练到 2M / 5M / 10M
```

本阶段目标是：

```text
evaluation
cross-play
calibration
statistics
champion selection
```

而不是继续提高训练步数。

---

# 8. StrategicHeuristicBot Calibration

当前 Strategic Holdout 已经证明：

```text
StrategicHeuristicBot
```

远强于当前两个 PPO candidate。

但还没有量化：

> StrategicHeuristicBot 本身相对 RandomBot 到底有多强。

这是本阶段第一项正式实验。

---

# 9. Experiment A — StrategicHeuristicBot vs RandomBot

运行：

```text
StrategicHeuristicBot
+
RandomBot
+
RandomBot
+
RandomBot
```

要求完整 seat rotation。

建议：

```text
250 new seeds
×
4 StrategicHeuristicBot seat assignments
=
1000 games
```

这些 seeds：

不得与：

```text
Stage C formal evaluation
Strategic Holdout 1000..1062
后续 cross-play sets
```

重叠。

记录：

```text
first-place rate
joint-first rate
average rank
average VP
average score margin

seat0 metrics
seat1 metrics
seat2 metrics
seat3 metrics
```

---

# 10. StrategicHeuristicBot Strength Interpretation

四人对称随机基准约为：

```text
25% first place
```

必须报告：

```text
StrategicHeuristicBot first-place
95% CI
average rank
seat stability
```

优先使用：

```text
seed-level clustered bootstrap
```

计算 95% CI。

如果：

```text
StrategicHeuristicBot
```

只略高于 RandomBot：

则 PPO 在 Strategic Holdout 中接近 0% 的结果属于严重泛化失败。

如果：

```text
StrategicHeuristicBot
```

本身达到极高胜率：

则报告必须明确：

> Strategic Holdout 是一个非常强的手工 opponent stress test，
> 不能简单将 PPO 0.79% 等价于“完全不会玩”。

无论哪种结果：

不得夸大为人类水平校准。

---

# 11. StrategicHeuristicBot Information Boundary

确认并测试：

StrategicHeuristicBot 只能使用：

```text
public / rules-visible state
current legal decisions
public resources
public board state
```

严禁：

```text
hidden plantation deck order
future RNG
opponent secret VP
hidden engine-only knowledge
future event information
```

必须有测试或结构性证据证明：

```text
StrategicHeuristicBot
```

不存在明显 hidden-state dependency。

---

# 12. Freeze StrategicHeuristicBot

Calibration 开始后：

不得根据：

```text
PPO vs StrategicHeuristicBot
```

结果继续调整 StrategicHeuristicBot。

顺序必须：

```text
Implementation
↓
Unit tests
↓
Calibration vs RandomBot
↓
FREEZE
↓
PPO cross-play
```

否则会污染正式测试。

---

# 13. Seed Sets

建立明确、可版本追踪的 seed manifests。

至少：

```text
SET_A:
StrategicHeuristicBot calibration

SET_B:
A+B+C+RandomBot cross-play

SET_C:
A+B+C+StrategicHeuristicBot cross-play

SET_D:
determinism / recovery subset
```

要求：

```text
SET_A ∩ SET_B = ∅
SET_A ∩ SET_C = ∅
SET_B ∩ SET_C = ∅
```

同时：

```text
all new sets
∩
Stage C evaluation seeds
=
∅
```

并：

```text
all new sets
∩
1000..1062 Strategic Holdout seeds
=
∅
```

把 seed manifests 保存为：

```text
JSON / TOML / YAML
```

等小型 tracked config。

---

# 14. Experiment B — PPO Direct Cross-Play with RandomBot

正式桌：

```text
A
+
B
+
C
+
RandomBot
```

即：

```text
terminal_rank 500k
winner_only 1M
score_margin 1M
RandomBot
```

目的：

> 判断 Stage C RandomBot benchmark 是否真正代表 PPO 之间的相对强度。

---

# 15. Full 4! Seat Permutations

禁止只跑：

```text
seat0=A
seat1=B
seat2=C
seat3=Random
```

必须执行：

```text
4! = 24
```

种玩家排列。

每个 seed：

```text
24 games
```

建议：

```text
100 new seeds
×
24 permutations
=
2400 games
```

这样：

```text
A
B
C
RandomBot
```

每个 agent：

在每个 seat 出现次数完全相同。

---

# 16. Random Cross-Play Metrics

分别对：

```text
A
B
C
RandomBot
```

统计：

```text
first-place rate
joint-first rate
average rank
average VP
average score margin
seat-conditioned metrics
```

必须正确保留：

```text
exact ties
```

严禁：

```text
seat-order tie breaker
```

---

# 17. Pairwise Outrank Matrix

在同桌游戏中额外统计：

```text
A vs B
A vs C
B vs C
```

对每一 pair：

```text
left rank better
exact tie
right rank better
```

生成：

| Pair | Left better | Tie | Right better |
|---|---:|---:|---:|
| A vs B | | | |
| A vs C | | | |
| B vs C | | | |

也报告：

```text
pairwise outrank %
95% CI
```

优先基于 seed cluster 处理。

---

# 18. Non-Transitivity Check

明确检查：

```text
A > B
B > C
C > A
```

以及其他循环。

例如：

```text
A consistently outranks B
B consistently outranks C
C consistently outranks A
```

则：

```text
NON_TRANSITIVITY:
FOUND
```

不得为了得到简单 Champion 而隐藏该结果。

---

# 19. Experiment C — PPO Cross-Play with StrategicHeuristicBot

在 StrategicHeuristicBot calibration 完成并 freeze 后：

运行：

```text
A
+
B
+
C
+
StrategicHeuristicBot
```

这是 Stage C.5 最重要的 strong-table test。

---

# 20. Strategic Cross-Play Seat Permutations

同样要求：

```text
4! = 24
```

完整 permutations。

使用独立：

```text
SET_C
```

建议：

```text
100 new seeds
×
24 permutations
=
2400 games
```

禁止和：

```text
Strategic Holdout 1000..1062
RandomBot cross-play seeds
calibration seeds
```

重叠。

---

# 21. Strategic Cross-Play Metrics

统计：

```text
A
B
C
StrategicHeuristicBot
```

的：

```text
first place
joint first
average rank
average VP
score margin
seat metrics
95% CI
```

同时重新计算：

```text
A vs B
A vs C
B vs C
```

pairwise outrank。

这一步非常重要：

因为：

> 即使三个 PPO 都输给 StrategicHeuristicBot，
> PPO 彼此之间仍然可能存在稳定实力差异。

---

# 22. Compare Two Ecosystems

最终必须比较：

## Weak-anchor table

```text
A+B+C+RandomBot
```

和：

## Strong-anchor table

```text
A+B+C+StrategicHeuristicBot
```

重点回答：

```text
A/B/C 的排名是否变化？
```

例如：

```text
Random table:
A > B > C

Strategic table:
B > C > A
```

如果发生：

说明：

```text
candidate strength is opponent-distribution dependent
```

这对于下一阶段非常重要。

---

# 23. Statistical Treatment

正式结果不得只报告 point estimate。

至少：

```text
first-place
average rank
pairwise outrank
```

报告：

```text
95% confidence intervals
```

注意：

同一个 seed 的 24 permutations：

```text
不是 24 个完全独立样本
```

因此优先使用：

```text
seed-clustered bootstrap
```

流程：

```text
resample seeds
↓
include all permutations for selected seed
↓
recalculate metric
```

固定 bootstrap RNG seed。

确保重复运行结果一致。

---

# 24. Champion Selection

Champion 不应只看：

```text
RandomBot first-place
```

综合考虑：

```text
Stage C RandomBot benchmark

Strategic Holdout

StrategicHeuristicBot calibration context

A+B+C+Random cross-play

A+B+C+Strategic cross-play

pairwise outrank

average rank

seat stability

95% CI
```

---

# 25. Possible Outcome A — Clear Champion

如果某个 candidate：

```text
unseen tables 表现最好
pairwise 多数领先
average rank 最好
seat stability 良好
```

则输出：

```text
STAGE C CHAMPION:
<checkpoint>
```

同时记录：

```text
checkpoint path
SHA-256
reward
step
source commit
```

---

# 26. Possible Outcome B — Non-Transitive Policy Pool

如果出现：

```text
A > B
B > C
C > A
```

或不同环境：

```text
Random table
Strategic table
```

出现明显不同优势，

则不要强行只保留一个模型。

可以输出：

```text
PRIMARY CHAMPION:
<best general candidate>
```

同时：

```text
RECOMMENDED FUTURE POLICY POOL:
A
B
C
```

或者其中有价值的 subset。

注意：

这只是：

```text
future self-play initialization recommendation
```

本阶段仍然：

```text
DO NOT START SELF-PLAY
```

---

# 27. Possible Outcome C — All PPO Still Weak vs Strategic Opponent

如果：

```text
A
B
C
```

在 Strategic ecosystem 中仍然整体极弱，

则：

```text
SELF_PLAY READINESS:
NOT READY
```

并优先推荐：

```text
Opponent Curriculum
```

而不是直接 pure self-play。

---

# 28. Opponent Curriculum Recommendation

如果 Strategic strong-table 暴露明显弱点：

报告中评估是否推荐下一阶段：

```text
Stage D Opponent Curriculum
```

可能路线：

```text
Phase 1
PPO + 3 RandomBots

Phase 2
PPO + 2 RandomBots + 1 StrategicBot

Phase 3
PPO + 1 RandomBot + 2 StrategicBots

Phase 4
PPO + StrategicBot + frozen PPO policies
```

具体配比：

本阶段不实现。

只做 recommendation。

禁止在本任务中开始重新训练。

---

# 29. Determinism Validation

正式 cross-play pipeline 必须做 deterministic repeat。

至少选：

```text
small fixed subset
```

运行两次：

```text
Process A
↓
result JSON
↓
SHA-256

Process B
↓
result JSON
↓
SHA-256
```

要求：

```text
hash A == hash B
```

至少覆盖：

```text
A+B+C+RandomBot
```

和：

```text
A+B+C+StrategicHeuristicBot
```

---

# 30. Checkpoint Recovery

对最终推荐 Champion：

执行：

```text
load checkpoint
evaluate fixed subset
terminate process

restart
load same checkpoint
evaluate same subset
```

要求：

```text
identical deterministic output
```

并记录：

```text
CHECKPOINT RECOVERY:
PASS
```

---

# 31. Core Rule Protection

本阶段禁止修改：

```text
Puerto Rico rules
legality
Builder PASS
Captain shipment
Mayor rules
Governor rules
exact tie semantics
hidden information
ranking
scoring
```

如果发现真实规则 bug：

必须：

```text
保存 reproduction
新增 regression test
说明哪些 evaluation 被影响
```

不能：

```text
偷偷修复后继续引用旧结果
```

---

# 32. StrategicHeuristicBot Protection

不得为了让 StrategicBot：

```text
看起来更强
```

而读取隐藏信息。

也不得为了让 PPO：

```text
成绩更好
```

而故意削弱 StrategicBot。

所有改变必须：

```text
规则可解释
公开信息
确定性
测试覆盖
```

Calibration freeze 后不得继续改。

---

# 33. Tests

至少新增/确认测试覆盖：

```text
three-candidate registry
checkpoint metadata binding
checkpoint SHA-256 recording
seed-set disjointness
24 permutations complete
each agent equal seat frequency
exact tie preservation
pairwise outrank calculation
clustered bootstrap determinism
StrategicHeuristicBot legal actions
StrategicHeuristicBot public-information-only
StrategicHeuristicBot deterministic output
cross-play deterministic repeat
checkpoint recovery
```

---

# 34. Full Validation

任务完成前执行：

```bash
python -m pytest -q
```

并：

```bash
ruff check src tests scripts validation
```

以及 Stage C 当前 mypy 范围。

以及：

```bash
python -m compileall -q src scripts tests validation
```

并继续执行：

```text
random game smoke
replay validation
```

确保没有因为 evaluation infrastructure 破坏核心环境。

---

# 35. Evaluation Artifacts

大规模结果继续保存在 gitignored：

```text
runs/
```

建议：

```text
runs/ppo_baseline/stage_c5_crossplay/
```

包含：

```text
strategic_calibration/
crossplay_random/
crossplay_strategic/
determinism/
summary/
seed_manifests/
```

大型 JSON / run logs 可以继续 ignored。

小型 summary / seed manifests：

如果符合项目规范，可提交 Git。

---

# 36. Do Not Commit Model Weights

保持：

```text
runs/
checkpoints/
*.pt
*.pth
```

gitignored。

不得提交训练权重。

最终报告必须记录：

```text
candidate checkpoint path
SHA-256
provenance
```

---

# 37. Required Report Tables

最终报告至少包含：

## Candidate Registry

| Candidate | Reward | Step | SHA-256 |
|---|---|---:|---|

## StrategicHeuristicBot Calibration

| Metric | Value |
|---|---:|
| First place | |
| 95% CI | |
| Avg rank | |
| Avg VP | |
| Score margin | |

## Random Anchor Cross-Play

| Agent | First | 95% CI | Avg Rank | Avg VP | Margin |
|---|---:|---|---:|---:|---:|

## Random Cross-Play Pairwise

| Pair | Left Better | Tie | Right Better |
|---|---:|---:|---:|

## Strategic Anchor Cross-Play

| Agent | First | 95% CI | Avg Rank | Avg VP | Margin |
|---|---:|---|---:|---:|---:|

## Strategic Cross-Play Pairwise

| Pair | Left Better | Tie | Right Better |
|---|---:|---:|---:|

## Seat Analysis

A/B/C 分 seat 指标。

## Champion Decision

```text
Primary Champion:
Runner-up:
Non-transitivity:
Recommended policy pool:
Self-play readiness:
```

---

# 38. Final Verdicts

最终报告必须明确：

```text
STRATEGIC BOT CALIBRATION:
PASS / INCONCLUSIVE
```

```text
RANDOM CROSS-PLAY:
PASS / FAIL
```

```text
STRATEGIC CROSS-PLAY:
PASS / FAIL
```

```text
NON_TRANSITIVITY:
FOUND / NOT FOUND / INCONCLUSIVE
```

```text
CHAMPION SELECTION:
PASS / INCONCLUSIVE
```

```text
SELF-PLAY READINESS:
READY / NOT READY
```

如果所有 PPO 仍然无法应对 Strategic environment：

优先：

```text
SELF-PLAY READINESS:
NOT READY
```

和：

```text
NEXT RECOMMENDATION:
OPPONENT CURRICULUM
```

---

# 39. Definition of Done

必须完成：

## Calibration

```text
StrategicHeuristicBot vs 3 RandomBots
full seat rotation
new seeds
95% CI
```

## Candidate Freeze

```text
A strict load
B strict load
C strict load
SHA-256 recorded
no training
```

## Random Cross-Play

```text
A+B+C+RandomBot
24 permutations
new seeds
pairwise matrix
```

## Strategic Cross-Play

```text
A+B+C+StrategicHeuristicBot
24 permutations
new seeds
pairwise matrix
```

## Analysis

```text
seat stability
95% CI
non-transitivity
opponent-distribution comparison
```

## Reproducibility

```text
deterministic repeat PASS
checkpoint recovery PASS
```

## Engineering

```text
pytest PASS
Ruff PASS
mypy PASS
compileall PASS
random smoke PASS
replay validation PASS
```

## Archive

```text
Prompt:
prompts/09_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_PROMPT.md
```

```text
Report:
reports/11_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_REPORT.md
```

如果 reports 最大编号发生变化：

```text
use actual max + 1
```

---

# 40. Git Commit Strategy

建议：

```text
Commit 1:
Cross-play / calibration / statistics infrastructure

Commit 2:
Formal Stage C.5 results and report
```

完成后：

```bash
git status
git log -5 --oneline --decorate
```

正常 push：

```bash
git push
```

到：

```text
origin/validation/ppo-stage-c5-crossplay
```

禁止：

```text
merge
tag
force push
main changes
```

---

# 41. Final Response Format

任务结束向用户报告：

```text
Branch:

Commits:

Push status:

Candidate A:
Candidate B:
Candidate C:

Checkpoint hashes:

StrategicHeuristicBot calibration:
First place:
95% CI:
Average rank:

A+B+C+RandomBot:
A:
B:
C:
RandomBot:

Random pairwise:
A vs B:
A vs C:
B vs C:

A+B+C+StrategicHeuristicBot:
A:
B:
C:
Strategic:

Strategic pairwise:
A vs B:
A vs C:
B vs C:

Seat analysis:

Non-transitivity:

Champion Selection:
PASS / INCONCLUSIVE

Stage C Champion:

Recommended Future Policy Pool:

Checkpoint Recovery:

Deterministic Validation:

Tests:

Prompt:

Report:

Git status:

SELF-PLAY READINESS:
READY / NOT READY

NEXT RECOMMENDATION:
```

---

# Final Goal

Stage C.5 的目标不是训练一个新 PPO。

而是回答：

> Stage C 产生的三个策略，
> 哪一个真正更具有泛化能力？

以及：

> 当三个 PPO 同桌竞争时，
> 它们之间的实力顺序是否仍与 RandomBot benchmark 相同？

以及：

> 加入一个有基本策略能力的 StrategicHeuristicBot 后，
> 哪个 PPO 最能保持竞争力？

以及：

> 是否存在 A > B > C > A 这样的非传递关系？

最终：

- 如果有明确 Champion，则冻结 Champion；
- 如果存在明显策略互补，则保留 policy pool；
- 如果所有 PPO 面对 Strategic environment 仍然明显过弱，
  不开始纯 self-play，
  下一阶段优先设计 Opponent Curriculum。
