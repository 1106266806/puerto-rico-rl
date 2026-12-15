# 11_PPO_STAGE_E_LIMITED_SELF_PLAY_PROMPT.md

## Mission

执行 PPO Stage E — Limited Self-Play。

Stage D 已完成并 PASS。当前起点：

```text
Policy ID: D_stage_d_1300k
Checkpoint:
runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt
SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
Global step: 1,300,000
Reward: terminal_rank
Ruleset: basic-4p-v1
Action schema: 3
Observation schema: 2
```

Stage D 已证明：

- Phase 1/2/3 gate 全部 PASS；
- D 在 8 个 final holdout protocol 中均优于 frozen A；
- D 已显著击败 frozen A/B/C；
- D 对 StrategicHeuristicBot 的竞争力明显提高，但仍未证明普遍强于 StrategicHeuristicBot；
- deterministic evaluation、checkpoint recovery、暂停恢复连续性均 PASS。

Stage E 的目标：

> 在保持 RandomBot、StrategicHeuristicBot 和历史 PPO 能力的前提下，
> 引入有限、冻结历史策略驱动的 self-play，
> 验证 learner 是否能继续提升，而不是过拟合自身、遗忘旧对手或发生策略坍缩。

本阶段禁止：

```text
full league
MAPPO
population-based simultaneous training
unbounded self-play
MCTS
Transformer redesign
```

---

# 1. 开始前读取

必须读取：

```text
AGENTS.md
reports/11_PPO_STAGE_C5_CROSSPLAY_CHAMPION_VALIDATION_REPORT.md
reports/13_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_FINAL_REPORT.md
prompts/10_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_PROMPT.md
docs/rl-interface.md
docs/action-model.md
docs/architecture.md
```

不得覆盖、重编号或重写历史 Prompt / Report。

---

# 2. Git

新分支：

```text
feature/ppo-stage-e-limited-selfplay
```

开始前：

```bash
git status
git branch --show-current
git log -6 --oneline --decorate
```

如果分支不存在，从 Stage D 最新安全 commit 创建：

```bash
git switch -c feature/ppo-stage-e-limited-selfplay
git push -u origin feature/ppo-stage-e-limited-selfplay
```

禁止：

```text
merge main
merge to main
tag
force push
history rewrite
```

允许正常 commit / push 当前 Stage E branch。

用户已有未跟踪 Prompt 文件不得误删。

---

# 3. 归档编号

当前 prompts 最大编号：

```text
10
```

本 Prompt：

```text
prompts/11_PPO_STAGE_E_LIMITED_SELF_PLAY_PROMPT.md
```

当前 reports 最大编号：

```text
13
```

默认最终报告：

```text
reports/14_PPO_STAGE_E_LIMITED_SELF_PLAY_REPORT.md
```

正式写 report 前检查实际最大编号，如已有更高编号，则使用 `max + 1`。

Prompt / Report 编号互相独立。

---

# 4. 起点完整性

Stage E 必须从 D_stage_d_1300k 开始。

训练前验证：

```text
SHA-256 =
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90

global_step = 1300000
reward_type = terminal_rank
action_schema_version = 3
observation_schema_version = 2
ruleset = basic-4p-v1
optimizer state exists
```

任何 identity 不一致：

停止训练并调查。

---

# 5. Frozen Baseline / Opponent Pool

冻结：

```text
R = RandomBot
S = StrategicHeuristicBot

A = terminal_rank 500k
B = winner_only 1M
C = score_margin 1M

D0 = Stage D 1.3M champion
```

D0 永远保留为 Stage E starting baseline，不得覆盖。

---

# 6. Limited Self-Play 定义

Stage E 只训练一个：

```text
E_current
```

三个 opponent 必须是 frozen policies。

允许：

```text
E_current vs D0 / A / B / C / S / R
```

禁止：

```text
多个 live learner 同时更新
```

即：

> current learner vs frozen historical policies

而不是 simultaneous multi-agent learning。

---

# 7. Historical Snapshot

训练过程中可以生成：

```text
E1
E2
E3
```

但只有通过 promotion gate 的 checkpoint 才能进入 historical pool。

禁止：

```text
每个 checkpoint 自动加入 pool
latest.pt 自动加入 pool
```

每个 promoted snapshot 记录：

```text
snapshot ID
checkpoint path
SHA-256
global step
source commit
promotion metrics
```

Stage E 最多新增 2 个正式 historical snapshot；如果已经达到 pool 上限，不自动删除 A/B/C/D0。

---

# 8. Reward / Architecture Freeze

主实验保持：

```text
reward = terminal_rank
network = shared 128-128 MLP Actor-Critic
activation = ReLU
```

保持：

```text
action masking
persistent lanes
canonical seats
schema-bound checkpoint loading
```

本阶段不要同时修改：

```text
reward
network architecture
observation schema
action schema
```

---

# 9. Resume 与个人电脑断续训练

必须支持：

```text
train
save checkpoint
exit
later resume
```

完整恢复：

```text
policy weights
value weights
optimizer state
global step
update count
episode cursor
historical pool
curriculum state
```

建议每：

```text
25k–50k steps
```

保存 recovery checkpoint。

不得因为重启发生：

```text
optimizer reset
global step reset
pool reset
seed-sequence reset
```

维护本地：

```text
runs/ppo_baseline/stage_e_limited_selfplay/pause_state.json
```

记录：

```text
current phase
latest safe checkpoint
checkpoint SHA-256
global step
historical pool
next curriculum state
last completed evaluation
```

该文件：

```text
LOCAL ONLY
GITIGNORED
```

---

# 10. Phase E1 — D0 Anchored Self-Play

训练 composition 至少覆盖：

```text
D0 + S + R
D0 + A + S
D0 + B + S
D0 + C + S
D0 + A + B
D0 + A + C
D0 + B + C
A + B + C
```

建议 budget：

```text
250k additional steps
```

保存：

```text
+50k
+100k
+150k
+200k
+250k
```

learner seat 必须 balanced。

记录每个 composition：

```text
samples
episodes
percentage
learner seat distribution
opponent seat distribution
```

---

# 11. E1 Evaluation

至少评估：

```text
E + R + R + R
E + S + S + S
E + D0 + D0 + D0
E + A + B + C
E + S + D0 + A
E + S + D0 + B
E + S + D0 + C
```

要求：

- fixed unseen validation seeds；
- learner 四席轮换；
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

# 12. E1 Promotion Gate

E1 只有满足以下条件才可冻结进入历史池：

1. same-protocol 下对 D0 有明确提升；
2. 对 SSS 不比 D0 明显退化；
3. RRR 不发生 catastrophic forgetting；
4. ABC 保持历史 PPO 竞争力；
5. seat stability 可接受；
6. illegal action = 0；
7. NaN/Inf = 0；
8. deterministic evaluation PASS。

如果只是擅长 exploit D0，但对其他 opponent 退化：

```text
SELF-PLAY OVERFITTING: FOUND
PROMOTION: FAIL
```

---

# 13. Phase E2

只有 E1 PASS 后进入。

opponent pool：

```text
D0
E1
S
A
B
C
R
```

重点 composition：

```text
D0 + E1 + S
D0 + E1 + A
D0 + E1 + B
D0 + E1 + C
E1 + S + A
E1 + S + B
E1 + S + C
A + B + C
```

建议：

```text
250k additional steps
```

E2 gate 除 E1 条件外，还必须比较：

```text
E2 vs D0
E2 vs E1
```

并检查 non-transitivity。

---

# 14. Optional Phase E3

只有 E2 明显 PASS 且仍在稳定提升时才允许。

建议最多：

```text
250k additional steps
```

Stage E self-play 总新增训练建议上限：

```text
750k steps
```

禁止无限生成 E4/E5/E6。

如果出现 plateau / regression：

立即停止扩张。

---

# 15. Final Holdout

最终候选必须在完全独立、此前未查看的 FINAL_HOLDOUT_SEEDS 上评估。

至少：

```text
F1: E + R + R + R
F2: E + S + R + R
F3: E + S + S + R
F4: E + S + S + S
F5: E + A + B + C
F6: E + D0 + A + S
F7: E + D0 + B + S
F8: E + D0 + C + S
```

如果 E1/E2 存在，再加入：

```text
E + D0 + E1 + S
E + D0 + E1 + E2
```

必须重新让 D0 在相同 seeds / protocol 下跑 baseline。

禁止：

```text
Stage E fresh result
直接与 Stage D old-seed result 比较
```

---

# 16. 主要风险检查

必须主动检查：

```text
CATASTROPHIC FORGETTING
SELF-PLAY OVERFITTING
SELF-PLAY COLLAPSE
NON-TRANSITIVITY
SEAT DEPENDENCE
```

模型选择不能只看 first-place。

至少综合：

```text
first-place
average rank
score margin
pairwise outrank
seat stability
Random retention
Strategic retention
historical-policy performance
```

VP 只做辅助。

---

# 17. Pairwise / Historical Tournament

对实际存在的：

```text
D0
E1
E2
E3
```

做小型 historical tournament。

至少输出：

```text
left better
exact tie
right better
```

形成 dominance matrix。

如果发现：

```text
D0 > E1
E1 > E2
E2 > D0
```

则：

```text
NON_TRANSITIVITY: FOUND
```

不得默认最新 checkpoint 最强。

---

# 18. 本地战报 — 不进入 Git

从 Stage E 开始必须支持本地单局战报。

路径：

```text
runs/game_reports/stage_e/
```

要求：

```text
LOCAL ONLY
DO NOT COMMIT
DO NOT PUSH
```

确认 `.gitignore` 覆盖：

```text
runs/game_reports/
```

禁止：

```text
git add runs/game_reports/
```

具体战报不得复制到 tracked `reports/`。

---

# 19. 战报文件格式

至少支持：

```text
<game_id>.json
<game_id>.md
```

JSON：

```text
机器可读 replay / trace
```

Markdown：

```text
人类可读逐回合战报
```

必须可以通过：

```text
game id
seed
replay path
```

定位并导出某一局。

推荐脚本：

```text
scripts/export_game_report.py
```

---

# 20. 战报行动记录

Markdown 至少按：

```text
Round
→ Role Selection
→ Phase Actions
→ Round-End Snapshot
```

记录。

每个 action 至少包含：

```text
seat
policy identity
role choice
semantic action
PASS
building choice
plantation/quarry choice
trade
shipment
Mayor allocation
storage
Craftsman bonus good
```

不得只展示 action ID。

---

# 21. PPO 决策信息

如果现有 API 能低成本获得：

为 PPO decision 保存：

```text
legal actions
selected action
selected action probability
top-k legal action probabilities
```

如果不方便安全获得 probability：

至少记录：

```text
legal actions
selected action
```

不得为了记录战报改变 policy 行为。

---

# 22. 每回合结束状态快照 — 必须

每个 Round 结束后，对四个玩家全部记录：

```text
Player / Seat
Policy identity

Money / Doubloons
VP chips

Buildings:
- building name
- occupied YES/NO
- occupied colonists / capacity

Plantations / Quarries:
- tile type
- colonist occupied YES/NO

Goods:
- corn
- indigo
- sugar
- tobacco
- coffee

Colonists:
- on buildings
- on plantations/quarries
- in San Juan
- total controlled colonists
```

示例：

```text
END OF ROUND 6

Seat 0 — E_current

Money: 6
VP chips: 9

Buildings:
- Small Market [occupied: YES, 1/1]
- Small Indigo Plant [occupied: YES, 1/1]
- Construction Hut [occupied: NO, 0/1]

Plantations / Quarries:
- Corn [occupied: YES]
- Indigo [occupied: YES]
- Quarry [occupied: NO]

Goods:
Corn 2
Indigo 1
Sugar 0
Tobacco 0
Coffee 0

Colonists:
Buildings: 2
Plantations/Quarries: 2
San Juan: 1
Total controlled: 5
```

四个玩家均必须输出。

---

# 23. 最终战报摘要

每份战报末尾至少：

```text
Final rank
Final total VP
VP chips
Building VP
Large-building bonus breakdown if applicable
Remaining doubloons
Final goods
Game end condition
Total rounds
Winner / joint winners
Exact ties
```

不得用 seat 顺序打破 exact tie。

---

# 24. 战报采样

为了个人电脑磁盘和 I/O：

不要求每局都生成 Markdown。

推荐：

```text
Replay / JSON:
按现有需要保存

Markdown:
按需导出或抽样生成
```

至少能够快速导出：

```text
win vs Strategic-heavy table
worst loss
close game vs D0
unexpected upset
longest game
highest-margin win
lowest-margin loss
```

---

# 25. Seed Isolation

至少建立：

```text
TRAIN_SEEDS
E1_VALIDATION_SEEDS
E2_VALIDATION_SEEDS
E3_VALIDATION_SEEDS
FINAL_HOLDOUT_SEEDS
DETERMINISM_SEEDS
REPORT_SAMPLE_SEEDS
```

Stage D final holdout 已使用：

```text
14000–14063
```

Stage E 正式评估不得重用该范围，也不得重用此前 Stage C/C.5 正式 holdout seeds。

---

# 26. Determinism / Recovery

最终候选：

```text
same checkpoint
same seeds
same opponents
same seats
```

双进程重跑，canonical result hash 必须一致。

同一 replay 两次导出 Markdown：

核心战报内容必须一致。

训练暂停恢复必须验证：

```text
optimizer state
global step
episode cursor
historical pool
curriculum state
```

---

# 27. Tests

至少新增 / 确认：

```text
historical policy registry
snapshot SHA binding
promotion-only pool insertion
pool size limit
composition reproducibility
balanced seats
resume historical-pool state
seed-set disjointness
catastrophic-forgetting guard
self-play-overfitting guard
pairwise exact ties
non-transitivity analysis
battle report JSON export
battle report Markdown export
round-end snapshot completeness
money snapshot
building occupancy
plantation/quarry occupancy
San Juan colonists
goods snapshot
VP snapshot
battle-report deterministic export
battle-report gitignore protection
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

并执行 Stage E 新模块 targeted mypy。

继续：

```text
random rollout smoke
replay validation
benchmark
```

如果完整 mypy 仍只有 Stage D 已知的工具层历史问题：

可在报告中披露；

Stage E 新增模块必须 targeted mypy PASS。

---

# 29. Run Directory

建议：

```text
runs/ppo_baseline/stage_e_limited_selfplay/
├── phase_e1/
├── phase_e2/
├── phase_e3/
├── historical_pool/
├── evaluations/
├── final_holdout/
├── determinism/
└── pause_state.json
```

战报：

```text
runs/game_reports/stage_e/
```

全部 Git ignored。

---

# 30. Stage E Final Gate

Stage E PASS 至少要求：

1. E_final 在 same-protocol holdout 综合优于 D0；
2. Random capability retained；
3. Strategic capability retained / improved；
4. historical PPO robustness PASS；
5. 没有严重 self-play collapse；
6. 没有严重 catastrophic forgetting；
7. seat stability 可接受；
8. non-transitivity 已分析；
9. deterministic / recovery PASS；
10. 本地 battle report 功能 PASS。

只部分满足：

```text
STAGE E: PARTIAL PASS
```

---

# 31. 下一阶段 Readiness

只有 Stage E PASS 才可以输出：

```text
NEXT READINESS:
READY FOR CONTROLLED HISTORICAL POLICY POOL / LEAGUE DESIGN
```

否则：

```text
NEXT READINESS:
NOT READY
```

即便 READY：

本任务也不自动启动 league。

---

# 32. Final Report

默认：

```text
reports/14_PPO_STAGE_E_LIMITED_SELF_PLAY_REPORT.md
```

至少记录：

```text
Starting D0
Historical pool
E1/E2/E3 phase results
Promoted snapshots
Training health
Final holdout
E_final vs D0
Random retention
Strategic retention
Historical tournament
Non-transitivity
Seat stability
Determinism
Recovery
Battle report feature
```

战报部分只记录：

```text
Local path:
runs/game_reports/stage_e/

Git tracked:
NO

Round-end snapshot:
PASS / FAIL

Export CLI:
PASS / FAIL
```

不得把具体 battle reports 提交 Git。

---

# 33. Git Commit Strategy

建议：

```text
Commit 1:
Stage E limited self-play / historical pool infrastructure

Commit 2:
Stage E evaluation / local battle-report tooling / tests

Commit 3:
Stage E results / final report
```

禁止提交：

```text
.pt
runs/
game reports
large replay logs
```

完成后：

```bash
git status
git log -8 --oneline --decorate
git push
```

到：

```text
origin/feature/ppo-stage-e-limited-selfplay
```

禁止 merge / tag / force push / main modification。

---

# 34. Final Response Format

任务结束向用户输出：

```text
Branch:

Commits:

Push status:

Starting policy:
D0_stage_d_1300k

Starting SHA-256:

Stage E phases completed:

E1:
Added steps:
Promotion:
Snapshot SHA:

E2:
Added steps:
Promotion:
Snapshot SHA:

E3:
Added steps:
Promotion:
Snapshot SHA:

Total Stage E added steps:

Historical pool:

Selected E_final checkpoint:

E_final SHA-256:

Final holdout:
E_final vs D0:

Random retention:

Strategic retention:

Historical policy performance:

Pairwise / dominance matrix:

Non-transitivity:
FOUND / NOT FOUND / INCONCLUSIVE

Catastrophic forgetting:
FOUND / NOT FOUND

Self-play overfitting:
FOUND / NOT FOUND / INCONCLUSIVE

Seat stability:

Checkpoint recovery:

Deterministic validation:

Battle reports:
Local path:
runs/game_reports/stage_e/

Battle reports committed to Git:
NO

Round-end snapshot:
PASS / FAIL

Tests:

Prompt:
prompts/11_PPO_STAGE_E_LIMITED_SELF_PLAY_PROMPT.md

Report:
reports/<actual_next_number>_PPO_STAGE_E_LIMITED_SELF_PLAY_REPORT.md

Git status:

STAGE E:
PASS / PARTIAL PASS / FAIL

NEXT READINESS:
READY FOR CONTROLLED HISTORICAL POLICY POOL / LEAGUE DESIGN
or
NOT READY

NEXT RECOMMENDATION:
```

---

# Final Goal

Stage E 的目标不是无限 self-play。

而是验证：

> 一个从 Stage D champion 出发的 learner，
> 能否在冻结历史策略和固定压力对手的约束下继续提升，
> 同时保持跨 opponent 泛化能力，并能够通过本地战报人工检查具体策略行为。

成功意味着：

```text
E_final > D0
+
Random capability retained
+
Strategic capability retained/improved
+
historical PPO robustness
+
no severe self-play collapse
+
determinism/recovery PASS
+
local battle reports available
```

满足这些条件后，才考虑下一阶段：

```text
Historical Policy Pool / League Design
```
