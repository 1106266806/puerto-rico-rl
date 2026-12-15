# 10_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_PROMPT.md

## Mission

执行 PPO Stage D — Opponent Curriculum Training。

当前已完成 Stage C.5 Champion Validation：

```text
Primary Champion:
A_terminal_rank_500k

Checkpoint:
runs/ppo_baseline/stage_c_20260826_terminal_rank/checkpoints/step_000500000.pt

SHA-256:
48D445D4F07E3A650372F2DB9976FCDD151F936C5F66A8F098E4828A472960CD
```

保留 frozen policy pool：

```text
A = terminal_rank 500k
B = winner_only 1M
C = terminal_score_margin 1M
```

Stage C.5 已证明：

- A 是两个 cross-play ecosystem 中最稳定的 PPO champion；
- B/C 排序随 opponent distribution 改变；
- StrategicHeuristicBot 是极强的手工 stress opponent；
- StrategicHeuristicBot vs 3 RandomBots first-place ≈ 99.9%；
- A/B/C 面对 StrategicHeuristicBot 仍明显过弱；
- 当前不满足 pure self-play readiness。

本阶段目标：

> 从冻结的 Stage C champion A 出发，通过逐级增加 opponent strength 与 diversity 的 curriculum，
> 训练出一个对 StrategicHeuristicBot 和 frozen PPO policy pool 更有竞争力，
> 同时不遗忘 RandomBot 基础能力的新 PPO policy。

本任务不开始 pure self-play、MAPPO、league、MCTS 或 Transformer。

---

# 1. Authoritative Inputs

开始前读取：

```text
AGENTS.md
reports/09_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md
reports/10_PPO_STAGE_C_STRATEGIC_HOLDOUT_REPORT.md
reports/11_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_REPORT.md
prompts/09_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_PROMPT.md
docs/rl-interface.md
docs/action-model.md
docs/architecture.md
```

不得改写历史 Prompt / Report。

---

# 2. Git Rules

建议新分支：

```text
feature/ppo-stage-d-curriculum
```

从当前包含 Stage C.5 完整结果的安全 commit 创建。

开始前：

```bash
git status
git branch --show-current
git log -5 --oneline --decorate
```

如果目标分支不存在：

```bash
git switch -c feature/ppo-stage-d-curriculum
git push -u origin feature/ppo-stage-d-curriculum
```

禁止：

```text
merge main
merge to main
tag
force push
history rewrite
```

允许正常 commit / push 当前 Stage D branch。

用户现有未跟踪 Prompt 文件不得误删。

---

# 3. Archive Naming

当前 prompts 最大编号为 09。

本 Prompt 必须归档为：

```text
prompts/10_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_PROMPT.md
```

当前 reports 最大编号为 11。

默认新报告：

```text
reports/12_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_REPORT.md
```

正式写 report 前检查实际最大编号，始终使用：

```text
max report number + 1
```

Prompt / Report 编号独立。

---

# 4. Starting Checkpoint Integrity

Stage D 起点必须是：

```text
A_terminal_rank_500k
```

检查：

```text
checkpoint SHA-256
global_step = 500000
reward_type = terminal_rank
action_schema_version = 3
observation_schema_version = 2
ruleset = basic-4p-v1
```

SHA-256 必须等于：

```text
48D445D4F07E3A650372F2DB9976FCDD151F936C5F66A8F098E4828A472960CD
```

如果不一致：

停止训练并调查 checkpoint identity。

---

# 5. Frozen Opponents

Stage D 固定可用 opponent：

```text
RandomBot
StrategicHeuristicBot
A_terminal_rank_500k
B_winner_only_1m
C_score_margin_1m
```

A/B/C 不得继续训练或覆盖。

StrategicHeuristicBot 在本阶段开始后视为 frozen。

不得通过削弱 StrategicHeuristicBot 来提高 PPO 成绩。

不得读取 hidden plantation deck order、future RNG、opponent secret VP 等隐藏信息。

---

# 6. Experimental Isolation

Stage D 主实验只改变：

```text
opponent distribution
```

保持：

```text
reward_type = terminal_rank
network = shared 128-128 MLP Actor-Critic
ReLU
action masking
persistent lanes
canonical seats
existing PPO hyperparameters
```

不要同时改变 reward、network architecture、observation 或 action schema。

---

# 7. Resume Semantics

优先从 A checkpoint 完整 resume：

```text
policy weights
value weights
optimizer state
global step
update count
schema/config metadata
```

不得默默只加载 policy weights 后重新初始化 optimizer。

如果现有代码无法完整 resume：

必须明确实现并测试。

若工程原因必须 reset optimizer：

报告必须明确说明，且该 run 不得被描述为严格 continuation。

---

# 8. Curriculum Rule

Stage D 使用 promotion gate，而不是按固定步数无条件升级。

每个 phase：

```text
TRAIN
↓
FIXED EVALUATION
↓
PROMOTION GATE
↓
PASS → next phase
FAIL → continue / diagnose / stop
```

不得因为达到预算就自动进入下一 phase。

---

# 9. Phase 1 — 2 Random + 1 Strategic

训练桌：

```text
D_current
+
RandomBot
+
RandomBot
+
StrategicHeuristicBot
```

建议 budget：

```text
250k additional PPO-controlled steps
```

保存至少：

```text
+50k
+100k
+150k
+200k
+250k
```

checkpoint。

learner seat 必须 balanced。

Strategic / Random opponent seat 不得固定。

---

# 10. Phase 1 Evaluation

至少固定评估：

```text
E1: D + R + R + R
E2: D + S + R + R
```

使用：

- fresh fixed eval seeds；
- 与 training seeds 完全分离；
- learner 4 seats；
- deterministic masked argmax；
- exact ties preserved。

记录：

```text
first place
joint first
average rank
average VP
score margin
seat metrics
```

---

# 11. Phase 1 Promotion Gate

至少要求：

1. `D + S + R + R` 相比 frozen A 有明确改善；
2. `D + R + R + R` 不发生 catastrophic forgetting；
3. seat stability 可接受；
4. NaN/Inf = 0；
5. illegal sampled actions = 0；
6. empty mask failures = 0；
7. deterministic evaluation PASS。

建议 catastrophic forgetting guard：

```text
3-RandomBot first-place
相对 frozen A 同协议 baseline
下降不超过 15 个绝对百分点
```

超过则：

```text
PHASE 1: DO NOT PROMOTE
```

---

# 12. Phase 2 — 1 Random + 2 Strategic

仅当 Phase 1 PASS 后进入。

训练桌：

```text
D_current
+
RandomBot
+
StrategicHeuristicBot
+
StrategicHeuristicBot
```

建议：

```text
250k additional PPO-controlled steps
```

保存主要 milestone checkpoints。

---

# 13. Phase 2 Evaluation

至少评估：

```text
D + R + R + R
D + S + R + R
D + S + S + R
D + S + S + S
```

重点观察：

> learner 是否真正离开“面对 StrategicBot 几乎零竞争力”的区域。

不得只看 RandomBot first-place。

---

# 14. Phase 2 Promotion Gate

进入 Phase 3 前至少要求：

- `D + S + S + R` 相比 frozen A 明确改善；
- `D + S + S + S` 的 average rank / first-place 有实质改善；
- `D + R + R + R` 无 catastrophic forgetting；
- seat variance 可接受；
- deterministic / recovery PASS。

如果 3 Strategic 下仍接近 0% first-place 且 average rank 无实质改善：

```text
STOP AND DIAGNOSE
```

不要自动进入 Phase 3。

---

# 15. Phase 3 — Strategic + Frozen PPO Diversity

仅当 Phase 2 PASS 后进入。

训练 opponent pool：

```text
S = StrategicHeuristicBot
R = RandomBot
A = terminal_rank 500k
B = winner_only 1M
C = score_margin 1M
```

learner 每局：

```text
D_current + 3 frozen opponents
```

应使用可复现的 composition schedule，至少覆盖：

```text
S + A + B
S + A + C
S + B + C
R + A + S
R + B + S
R + C + S
A + B + C
```

不得让某一种 composition 占据绝大多数训练。

建议 Phase 3：

```text
500k additional PPO-controlled steps
```

保存至少：

```text
+100k
+250k
+500k
```

checkpoint。

---

# 16. Opponent Distribution Logging

必须记录：

```text
composition
episode count
sample count
learner seat
opponent seats
percentage of training
```

最终报告必须能够回答：

> learner 实际训练时分别看到了多少 RandomBot、StrategicHeuristicBot、A、B、C？

不得只写“mixed opponents”。

---

# 17. Seed Isolation

建立：

```text
TRAIN_SEEDS
PHASE1_EVAL_SEEDS
PHASE2_EVAL_SEEDS
PHASE3_EVAL_SEEDS
FINAL_HOLDOUT_SEEDS
DETERMINISM_SEEDS
```

必须：

```text
eval seeds ∩ training seeds = ∅
```

Stage C / C.5 已使用：

```text
0–62
1000–1062
2000–2249
3000–3099
4000–4099
5000–5003
```

Stage D 正式 seed sets 不得与以上范围重叠。

保存 seed manifests 到 tracked config。

---

# 18. Checkpoint Selection

不得默认：

```text
latest checkpoint = strongest checkpoint
```

Stage C 已经证明更晚 checkpoint 可能更弱。

每个 phase 使用 validation seeds 选择 phase candidate。

最终 Stage D champion 必须只通过：

```text
FINAL_HOLDOUT_SEEDS
```

决定。

FINAL_HOLDOUT_SEEDS 在最终 checkpoint selection 前不得查看。

---

# 19. Stage D Final Evaluation Matrix

最终候选至少跑：

```text
E1: D + R + R + R
E2: D + S + R + R
E3: D + S + S + R
E4: D + S + S + S
E5: D + A + B + C
E6: D + S + A + B
E7: D + S + A + C
E8: D + S + B + C
```

所有协议：

- unseen final holdout seeds；
- balanced learner seat rotation；
- deterministic policy；
- exact ties preserved。

---

# 20. Same-Protocol Comparison Against A

Frozen A 必须在完全相同 Stage D final protocols / seeds 下重新评估。

不得直接拿：

```text
Stage D fresh-seed result
```

与：

```text
Stage C old-seed A result
```

做简单差值并宣布提升。

最终必须进行 same-protocol comparison：

```text
D vs frozen A
```

---

# 21. Pairwise / Policy Pool Analysis

在：

```text
D + A + B + C
```

以及 mixed pool tables 中统计：

```text
D vs A
D vs B
D vs C
```

pairwise outrank：

```text
left better
exact tie
right better
```

同时检查新的 non-transitivity。

例如：

```text
D > A
A > B
B > D
```

如果发现必须明确报告。

---

# 22. Multi-Metric Selection

Stage D model selection 至少综合：

```text
first-place
average rank
score margin
RandomBot retention
StrategicBot improvement
frozen PPO cross-play
seat stability
pairwise results
```

Average VP 仅做辅助指标。

不得只看单一 first-place 或 raw VP。

---

# 23. Catastrophic Forgetting

每个 phase 固定监控：

```text
D vs 3 RandomBots
```

如果 Strategic 指标明显提高，但 Random baseline 严重崩坏：

报告：

```text
CATASTROPHIC FORGETTING:
FOUND
```

并禁止直接宣告 Stage D PASS。

---

# 24. Opponent Overfitting

不得只用：

```text
3 StrategicHeuristicBot
```

作为 Stage D success gate。

必须同时检查：

```text
RandomBot retention
A/B/C policy pool
mixed Strategic + PPO tables
```

如果只会 exploit StrategicHeuristicBot：

报告：

```text
OPPONENT OVERFITTING:
FOUND
```

---

# 25. Training Health

持续记录：

```text
policy loss
value loss
entropy
approx KL
clip fraction
samples/s
environment steps/s
completed games
reward distribution
```

必须：

```text
NaN = 0
Inf = 0
illegal actions = 0
empty masks = 0
```

否则正式 run 无效。

---

# 26. Determinism and Recovery

对最终候选执行：

```text
Process A:
load checkpoint
evaluate fixed subset

Process B:
new process
load same checkpoint
evaluate same subset
```

要求：

```text
evaluation hash A == evaluation hash B
```

记录：

```text
checkpoint SHA-256
evaluation JSON SHA-256
```

还必须验证：

```text
resume checkpoint
run fixed small number of PPO updates
save
reload
continue
```

检查：

```text
global-step continuity
optimizer-state continuity
schema continuity
reward continuity
```

---

# 27. Tests

至少新增 / 确认：

```text
curriculum config parsing
opponent composition sampling
composition reproducibility
balanced learner seats
frozen opponent registry
StrategicHeuristicBot frozen identity
checkpoint resume optimizer state
global-step continuity
training/eval seed disjointness
phase promotion calculation
catastrophic-forgetting guard
illegal-action protection
empty-mask protection
pairwise exact-tie handling
final evaluation determinism
checkpoint recovery
```

---

# 28. Full Validation

完成前执行：

```bash
python -m pytest -q
ruff check src tests scripts validation
python -m compileall -q src scripts tests validation
```

并执行当前项目对应 mypy 范围，包括新增 Stage D scripts。

继续：

```text
random game smoke
replay validation
```

任何 core regression 必须解决后才能采用 Stage D 正式结果。

---

# 29. Run Directory

建议：

```text
runs/ppo_baseline/stage_d_curriculum/
```

结构：

```text
phase1/
phase2/
phase3/
evaluations/
final_holdout/
determinism/
```

每个 run 保存：

```text
config
metrics
checkpoint metadata
git provenance
dirty-worktree flag
seed manifest
opponent distribution summary
```

---

# 30. Git Ignore

保持：

```text
runs/
checkpoints/
*.pt
*.pth
```

gitignored。

不得提交大型：

```text
weights
logs
replay artifacts
```

可以提交：

```text
source code
configs
small seed manifests
small summaries
tests
report
```

---

# 31. Stage D Champion Gate

最终 Stage D Champion 至少应满足：

1. mixed / strategic protocols 相比 frozen A 明确改善；
2. RandomBot baseline 无灾难性遗忘；
3. `D + A + B + C` 有实际竞争力；
4. Strategic tables 的 first-place / average rank 明显改善；
5. seat stability 可接受；
6. deterministic / recovery PASS；
7. no illegal actions；
8. no NaN/Inf。

如果只部分满足：

```text
STAGE D:
PARTIAL PASS
```

不要强行进入 self-play。

---

# 32. Self-Play Readiness Gate

只有最终 Stage D candidate：

- 对 StrategicHeuristicBot 不再处于近乎零竞争力；
- 在 frozen PPO pool 中至少与 A 有竞争力；
- Random baseline 未灾难性退化；
- 多个 unseen protocols 表现稳定；
- deterministic / recovery PASS；

才能输出：

```text
SELF-PLAY READINESS:
READY FOR LIMITED SELF-PLAY STAGE
```

否则：

```text
SELF-PLAY READINESS:
NOT READY
```

READY 只代表：

```text
可以开始 controlled limited self-play experiment
```

不代表 league-ready、human-level 或 production-ready。

---

# 33. Required Report Tables

最终 Report 至少包含：

## Starting Champion

| Field | Value |
|---|---|
| Candidate | A_terminal_rank_500k |
| Reward | terminal_rank |
| Step | 500000 |
| SHA-256 | ... |

## Curriculum Summary

| Phase | Opponent composition | Added steps | Promotion |
|---|---|---:|---|

## Training Health

| Phase | Samples/s | Env steps/s | NaN | Illegal | Empty mask |
|---|---:|---:|---:|---:|---:|

## Random Retention

| Checkpoint | First | Avg Rank | VP | Margin |
|---|---:|---:|---:|---:|

## Strategic Progress

| Checkpoint | Protocol | First | Avg Rank | VP | Margin |
|---|---|---:|---:|---:|---:|

## Final Holdout

至少包含：

```text
D+RRR
D+SRR
D+SSR
D+SSS
D+ABC
D+SAB
D+SAC
D+SBC
```

## Pairwise

```text
D vs A
D vs B
D vs C
```

## Final Decision

```text
Stage D Champion:
Random retention:
Strategic improvement:
Policy-pool result:
Non-transitivity:
Catastrophic forgetting:
Opponent overfitting:
Self-play readiness:
```

---

# 34. Report Archive

默认生成：

```text
reports/12_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_REPORT.md
```

如果实际 reports 最大编号变化：

使用：

```text
max + 1
```

禁止覆盖旧报告或重写 Stage C / C.5 历史结论。

---

# 35. Git Commit Strategy

建议至少：

```text
Commit 1:
Stage D curriculum / resume / opponent scheduling infrastructure

Commit 2:
Stage D tests / evaluation infrastructure

Commit 3:
Stage D formal results / report
```

完成后：

```bash
git status
git log -8 --oneline --decorate
git push
```

push 到：

```text
origin/feature/ppo-stage-d-curriculum
```

禁止：

```text
merge
tag
force push
main modification
```

---

# 36. Final Response Format

任务结束向用户输出：

```text
Branch:

Commits:

Push status:

Starting champion:
A_terminal_rank_500k

Starting checkpoint SHA-256:

Curriculum phases completed:

Phase 1:
Opponent composition:
Added steps:
Promotion:

Phase 2:
Opponent composition:
Added steps:
Promotion:

Phase 3:
Opponent composition:
Added steps:
Promotion:

Total Stage D added steps:

Selected Stage D checkpoint:

RandomBot retention:
Starting A:
Stage D:

Strategic performance:
Starting A:
Stage D:

Frozen PPO pool:
D vs A:
D vs B:
D vs C:

Final holdout:

Seat stability:

Catastrophic forgetting:
YES / NO

Opponent overfitting:
FOUND / NOT FOUND / INCONCLUSIVE

Non-transitivity:
FOUND / NOT FOUND / INCONCLUSIVE

Checkpoint recovery:

Deterministic validation:

Tests:

Prompt:
prompts/10_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_PROMPT.md

Report:
reports/<actual_next_number>_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_REPORT.md

Git status:

STAGE D:
PASS / PARTIAL PASS / FAIL

SELF-PLAY READINESS:
READY FOR LIMITED SELF-PLAY STAGE / NOT READY

NEXT RECOMMENDATION:
```

---

# Final Goal

Stage D 的核心问题不是：

> PPO 能不能继续更高效地利用 RandomBot？

而是：

> 一个从 Stage C champion A 出发的 PPO，
> 能不能在不遗忘基础能力的情况下，
> 逐步适应更强、更有策略、更多样化的 opponent distribution？

Stage D 成功意味着：

```text
RandomBot capability retained
+
StrategicHeuristicBot capability improved
+
Frozen PPO cross-play competitive
+
seat stability acceptable
+
determinism / recovery PASS
```

只有满足这些条件后，才进入：

```text
Limited Self-Play Stage
```

而不是直接跳到 pure self-play、MAPPO 或 league。
