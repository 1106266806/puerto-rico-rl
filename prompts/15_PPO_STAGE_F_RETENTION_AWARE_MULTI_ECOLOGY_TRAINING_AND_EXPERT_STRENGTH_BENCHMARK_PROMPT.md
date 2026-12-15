# 15_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_PROMPT.md

## Mission

执行下一阶段：

```text
Stage F — Retention-Aware Multi-Ecology PPO Training
+
Frozen Expert Bot Strength Benchmark
```

本阶段首次允许：

```text
SLD_v2
QB_v2
HHE_v2
```

作为**冻结 opponent**正式进入 PPO training opponent pool。

本阶段同时完成两个目标：

```text
Track A — Expert Strength Benchmark
正式测试三个已冻结 Expert Bot 的强度，不再只依赖 Prompt 14 的小样本 calibration。

Track B — Retention-Aware PPO Repair Training
从官方 champion D0 1.3M 出发，
在 Historical / Strategic-heavy / Human Expert / Mixed Anchor 多生态中进行受控 PPO repair training。
```

Track A 的强度结果必须写进本阶段最终报告。

Track B 必须使用 Prompt 14 已验证的 retention-aware guards，
防止再次出现：

```text
更会打 D0 / historical PPO
但面对 SSS 时
角色选择、生产→交易→航运转换、Mayor/colonist、终局 VP 转换崩坏
```

---

# 1. Authoritative Inputs

开始前必须读取：

```text
AGENTS.md
reports/13_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_FINAL_REPORT.md
reports/14_PPO_STAGE_E_LIMITED_SELF_PLAY_REPORT.md
reports/15_PPO_STAGE_E1_STRATEGIC_RETENTION_REPAIR_EXPERT_BOT_POOL_V1_REPORT.md
reports/16_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_REPORT.md
reports/17_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_REPORT.md
prompts/13_PPO_STAGE_E2_BEHAVIOR_DIAGNOSIS_EXPERT_BOT_POOL_V2_PROMPT.md
prompts/14_PPO_STAGE_E3_EXPERT_BOT_POOL_V3_AND_RETENTION_REPAIR_PROTOCOL_PROMPT.md
docs/architecture.md
docs/action-model.md
docs/rl-interface.md
```

不得覆盖、重编号或改写历史 Prompt / Report。

---

# 2. Preflight Git / Remote Backup

Prompt 14 分支：

```text
feature/ppo-stage-e3-expertbots-v3-repair-protocol
```

Prompt 14 报告记录：本地 commits 完整，但 GitHub 443 网络不可达，push 未确认。

开始前：

```bash
git status
git branch --show-current
git log -10 --oneline --decorate
git push -u origin feature/ppo-stage-e3-expertbots-v3-repair-protocol
```

如果 push 仍失败：
- 不阻塞本地任务；
- 不 force push；
- 不改写历史；
- 最终报告继续标记 remote backup NOT CONFIRMED。

然后从 Prompt 14 最新安全本地 commit 创建：

```text
training/ppo-stage-f-retention-multiecology
```

禁止修改 main、merge、tag、force push、reset/rebase published history。
用户已有未跟踪 Prompt 文件继续保留，不擅自提交。

---

# 3. Official Starting Checkpoint

正式训练起点只能是：

```text
D0
global step = 1,300,000

checkpoint:
runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt

SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

禁止从 Stage E failed 1.55M、Stage E.1 P2 1.35M 或 1.375M 开始训练。

---

# 4. Expert Bot Freeze Identity

正式训练前必须验证并记录：

```text
SLD_v2
QB_v2
HHE_v2
```

全部来自：

```text
Expert Bot Pool v3
status = READY
```

记录：
- strategy ID
- policy version
- source commit
- registry/config hash
- behavior manifest

训练期间三个 Expert Bot 完全冻结，不得在线更新 heuristic。

如果 Expert Bot 源码在本阶段被修改：
必须停止正式训练、重新 freeze/calibration，不能混用不同版本。

---

# TRACK A — FORMAL EXPERT BOT STRENGTH BENCHMARK

# 5. Purpose

Prompt 14 calibration 主要验证行为正确、freeze 和 determinism。
本阶段用更大样本正式回答：

```text
SLD_v2 / QB_v2 / HHE_v2 到底有多强？
三种策略之间谁更强？
面对 Random、Strategic、D0、Historical PPO 时分别如何？
是否存在明显 style matchup / non-transitivity？
```

---

# 6. Expert Benchmark Seeds

建立全新：

```text
EXPERT_STRENGTH_PRIMARY_SEEDS
EXPERT_STRENGTH_MIXED_SEEDS
EXPERT_STRENGTH_BOOTSTRAP_SEEDS
EXPERT_STRENGTH_REPLAY_SEEDS
```

建议从 `80000+` 开始，必须与所有历史正式 ranges disjoint。

---

# 7. Formal Strength Protocols

每个专家 Bot 至少执行：

## EB1 — vs RRR

```text
SLD_v2 + R + R + R
QB_v2  + R + R + R
HHE_v2 + R + R + R
```

每个 Bot：
- >= 384 games
- balanced seats
- same seed set

## EB2 — vs SSS

```text
SLD_v2 + S + S + S
QB_v2  + S + S + S
HHE_v2 + S + S + S
```

每个 Bot：
- >= 384 games
- balanced seats
- same seed set

Prompt 14 的 4-game SSS calibration 不得作为正式强度结论。

## EB3 — vs D0³

```text
SLD_v2 + D0 + D0 + D0
QB_v2  + D0 + D0 + D0
HHE_v2 + D0 + D0 + D0
```

每个 Bot >= 384 games。

## EB4 — vs ABC

```text
Expert + A + B + C
```

SLD/QB/HHE 各执行 >= 384 games，使用均衡 seat permutations。

---

# 8. Expert Mixed Tables

至少：

```text
EB5: SLD_v2 + QB_v2 + HHE_v2 + R
EB6: SLD_v2 + QB_v2 + HHE_v2 + S
EB7: SLD_v2 + QB_v2 + HHE_v2 + D0
```

每个 protocol >= 384 games，balanced permutations。

推荐补充：

```text
SLD + QB + S + D0
SLD + HHE + S + D0
QB + HHE + S + D0
```

---

# 9. Expert Strength Metrics

至少记录：

```text
first-place
joint-first
average competition rank
average VP
score margin
seat stability
pairwise outrank
game length
end-condition distribution
terminal unused money
terminal unused goods
shipping VP
trading income
unused building capacity
role frequencies
```

---

# 10. Pairwise Matrix / Confidence

生成 SLD_v2 / QB_v2 / HHE_v2 / Strategic / D0 的 pairwise outrank matrix。

必须区分：
- direct head-to-head evidence
- mixed-table pairwise outrank

核心指标计算 bootstrap CI：
- first-place
- average rank
- score margin

如果 CI 大量重叠，写：
`unresolved under this protocol`，不要强行排序。

---

# 11. Strength Classification

每个 Expert 给出：

```text
vs Random:
DOMINANT / STRONG / COMPETITIVE / WEAK

vs Strategic:
DOMINANT / STRONG / COMPETITIVE / WEAK

vs D0:
DOMINANT / STRONG / COMPETITIVE / WEAK

vs ABC:
DOMINANT / STRONG / COMPETITIVE / WEAK
```

分类阈值必须预先写进脚本/config，不能看结果后改。

另外输出 style matchup / non-transitivity 结论。

---

# 12. Strength Battle Reports

每个 Expert 自动挑：
- 1 个强势胜局
- 1 个典型败局

另外：
- Expert triple vs Strategic
- Expert triple vs D0

保存：

```text
runs/game_reports/expert_strength_stage_f/
```

全部 LOCAL ONLY / GIT IGNORED。

---

# 13. Strength Results Must Enter Final Report

最终报告必须有独立章节：

```text
FORMAL EXPERT BOT STRENGTH BENCHMARK
```

不得只引用 Prompt 14 calibration。

---

# TRACK B — STAGE F PPO TRAINING

# 14. Training Principle

这是 frozen-opponent multi-ecology PPO：

```text
learner = 当前 PPO
opponents = frozen policies/bots
```

Frozen opponent pool：

```text
R
S
D0
A
B
C
SLD_v2
QB_v2
HHE_v2
```

训练期间不更新 opponents。

---

# 15. Reward / Architecture

保持 D0 正式配置：

```text
reward = terminal_rank
network = 128-128 ReLU
action schema = unchanged
observation schema = unchanged
```

本阶段禁止同时修改 reward / architecture / observation / action schema。

---

# 16. Resume From D0

恢复：
- model
- optimizer state
- global step = 1,300,000
- update count
- 可恢复的 RNG / seed cursor

如果 Stage F curriculum state 是新引入的，就按明确新 namespace 初始化并记录，不得伪造 continuity。

---

# 17. Training Budget

最大：

```text
+200,000 env steps
```

最多到 1.500M。

Milestones：

```text
+25k
+50k
+75k
+100k
+150k
+200k
```

允许 hard early-stop，禁止超过 200k。

---

# 18. Curriculum Buckets

建议：

```text
HISTORICAL          25%
STRATEGIC_HEAVY     30%
HUMAN_EXPERT_STYLES 25%
MIXED_ANCHORS       20%
```

硬 floor：

```text
HISTORICAL          >=20%
STRATEGIC_HEAVY     >=25%
HUMAN_EXPERT_STYLES >=20%
MIXED_ANCHORS       >=15%
```

实际采样比例写入报告。

---

# 19. Bucket Compositions

## HISTORICAL

```text
D0+A+B
D0+A+C
D0+B+C
A+B+C
D0+D0+A
D0+D0+B
D0+D0+C
```

## STRATEGIC_HEAVY

```text
S+S+S
S+S+D0
S+S+A
S+S+B
S+S+C
```

必须真正包含 SSS。

## HUMAN_EXPERT_STYLES

```text
SLD+QB+HHE
SLD+QB+S
SLD+HHE+S
QB+HHE+S
SLD+QB+D0
SLD+HHE+D0
QB+HHE+D0
```

## MIXED_ANCHORS

```text
S+D0+SLD
S+D0+QB
S+D0+HHE
R+S+SLD
R+S+QB
R+S+HHE
D0+A+SLD
D0+B+QB
D0+C+HHE
```

---

# 20. No New Historical Snapshots

本 Stage F：

```text
max_new_snapshots = 0
```

不把 Stage F 中间 checkpoint 加回训练池。

---

# 21. Milestone Quick Evaluation

每个 milestone 使用固定、disjoint quick-eval seeds。
candidate 与 fresh D0 baseline 使用同一 seeds / seats。

至少：

```text
Q1  learner + RRR
Q2  learner + SSS
Q3  learner + D0³
Q4  learner + ABC
Q5  learner + S + D0 + A
Q6  learner + S + S + D0
Q7  learner + SLD + QB + HHE
Q8  learner + S + SLD + QB
Q9  learner + S + QB + HHE
Q10 learner + S + SLD + HHE
```

---

# 22. Behavior Metrics

同步提取：

```text
role frequencies by phase
goods produced
goods sold
goods shipped
shipping VP
trading income
terminal unused goods
terminal unused money
Mayor selections
colonists gained
unused building capacity
empty important production slots
average rounds
end-condition distribution
```

---

# 23. SSS Hard Retention Guard

相对 fresh D0 same-seed baseline：

```text
average-rank regression <= 0.25
score-margin regression <= 3.0 VP
conversion guard PASS
```

D0 first-place 如果接近 0，不得只靠 first-place drop 判定。

---

# 24. Conversion Guard

在 SSS / mixed Strategic 检查：

```text
shipping VP
trading income
terminal unused goods
terminal unused money
goods produced → sold/shipped conversion
```

建议 Hard FAIL 需要同时满足：

```text
terminal unused goods 明显增加
+
shipping/trading conversion 明显下降
+
rank 或 margin 恶化
```

阈值必须在 run 前写入 manifest/config。

---

# 25. Role / Colonist / Pace Guards

Role：
监控 Builder / Mayor / Trader / Captain / Craftsman 的 early/mid/late/endgame 频率。

不得强制模仿 D0；只有极端漂移 + outcome/conversion 恶化才 fail。

Colonist/capacity：
如果 buildings/game 上升，但 unused building capacity 上升且 rank/margin 下降，flag。

Game pace：
如果 rounds 上升 + terminal unused goods/money 上升 + rank 无改善，标记 DELAYED CONVERSION / PACE MISMATCH。

---

# 26. Random / Historical Retention

RRR：

```text
first-place decline <= 5 absolute percentage points
average-rank regression <= 0.15
```

ABC：

```text
first-place decline <= 5 absolute percentage points
average-rank regression <= 0.10
```

全部相对 fresh same-seed D0 baseline。

---

# 27. Expert-Style Guard

至少对：

```text
SLD+QB+HHE
S+SLD+QB
S+QB+HHE
S+SLD+HHE
```

检查。

Promotion candidate：
- 不能在所有 Expert protocols 同时显著恶化；
- 至少 2 个核心 Expert/mixed protocol 的 rank 或 margin 相对 D0 改善。

---

# 28. D0³ / Mixed Strategic Goal

D0³：
first / rank / margin 至少 2/3 改善。

Mixed Strategic：

```text
S+D0+A
S+S+D0
```

至少一项明显改善，另一项 non-regression。

---

# 29. Early Stop

连续两个 milestone 同时满足：

```text
SSS avg-rank regression > 0.25
AND
SSS score-margin regression > 3 VP
AND
conversion guard FAIL
```

立即 early-stop。

NaN / Inf / illegal action / empty mask / recovery corruption 立即停。

---

# 30. Checkpoint Selection

不得 latest=best。

Layer 1 hard filters：

```text
health
determinism
recovery
SSS retention
RRR retention
ABC retention
conversion guard
colonist/capacity guard
game-pace guard
```

Layer 2 strength：

```text
D0³ improvement
mixed Strategic
Expert tables
first
rank
margin
conversion quality
seat stability
```

输出：

```text
StageF_best
```

若无人通过：

```text
NO_PROMOTION_CANDIDATE
D0 remains champion
```

---

# 31. Formal Promotion Matrix

仅有 StageF_best 才运行：

```text
F1  StageF + RRR
F2  StageF + SRR
F3  StageF + SSR
F4  StageF + SSS
F5  StageF + D0³
F6  StageF + ABC
F7  StageF + S + D0 + A
F8  StageF + S + S + D0
F9  StageF + SLD + QB + HHE
F10 StageF + S + SLD + QB
F11 StageF + S + QB + HHE
F12 StageF + S + SLD + HHE
```

同时 fresh D0 baseline same seeds。

---

# 32. Formal Promotion Criteria

必须：
- health PASS
- determinism PASS
- recovery PASS
- seat stability PASS
- Random retention PASS
- Historical retention PASS
- SSS non-collapse + conversion PASS
- D0³ 2/3 improvement
- F7/F8 至少一项改善、另一项 non-regression
- F9–F12 整体不 collapse，且至少两个核心 Expert protocols 的 rank/margin 比 D0 改善

不要求全面击败所有 Strategic/Expert。

---

# 33. Champion Decision

只有 formal promotion PASS：

```text
StageF_best → new official champion
```

否则 D0 继续。

global step 更高不代表自动晋级。

---

# 34. Local Stage F Battle Reports

保存：

```text
runs/game_reports/stage_f/
```

LOCAL ONLY / GIT IGNORED。

至少：
- D0 vs SSS representative
- StageF_best vs SSS
- D0 vs D0³
- StageF_best vs D0³
- StageF_best vs SLD+QB+HHE
- StageF_best vs S+two Experts

若无 StageF_best，导出最有诊断意义 failed candidate。

---

# 35. Recovery / Determinism

safe checkpoint/pause state 至少保存：

```text
model
optimizer
global step
update count
episode cursor
curriculum cursor
seed cursor
opponent registry
bucket sampler state
```

验证 same continuation 的 counters/stage state。

Determinism：
same checkpoint + seeds + seats + frozen opponent versions → same result digest。

---

# 36. Seed Plan

优先使用 Prompt 14 预留：

```text
TRAIN_SEEDS             70000–70255
MILESTONE_EVAL_SEEDS    71000–71031
STRATEGIC_GUARD_SEEDS   72000–72031
EXPERT_GUARD_SEEDS      73000–73031
FINAL_HOLDOUT_SEEDS     74000–74063
DETERMINISM_SEEDS       75000–75007
RECOVERY_SEEDS          76000–76007
```

若已占用，自动换新 disjoint ranges。

Track A strength benchmark 使用单独 `80000+` namespace。

---

# 37. Run Paths

```text
runs/expert_bot_strength/stage_f/
runs/ppo_baseline/stage_f_retention_multiecology/
runs/game_reports/expert_strength_stage_f/
runs/game_reports/stage_f/
```

全部 Git ignored。

---

# 38. Tests / Validation

至少覆盖：
- Expert strength balanced seats / deterministic / CI / classification
- exact frozen Expert registry/hash
- Stage F bucket sampling/floors
- D0-only start
- failed checkpoint start rejection
- SSS/conversion/role/colonist/pace guards
- RRR/ABC/expert/mixed guards
- two-layer checkpoint selection
- latest != best
- no-candidate path
- recovery
- determinism
- battle-report gitignore

完成前：

```bash
python -m pytest -q
ruff check src tests scripts validation
python -m compileall -q src scripts tests validation
```

targeted mypy PASS。

继续：
- 1000 RandomBot rollout
- cross-process replay
- battle-report replay validation
- benchmark

---

# 39. Required Final Report

默认：

```text
reports/18_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_REPORT.md
```

正式写入前检查 report max+1。

必须包含：

## FORMAL EXPERT BOT STRENGTH BENCHMARK

```text
SLD_v2 vs RRR / SSS / D0³ / ABC
QB_v2 vs RRR / SSS / D0³ / ABC
HHE_v2 vs RRR / SSS / D0³ / ABC
Expert mixed tables
Pairwise matrix
Confidence intervals
Style matchup findings
```

明确这是 strength benchmark，不是 calibration。

## STAGE F PPO TRAINING

```text
D0 identity
Expert freeze identity
actual curriculum frequencies
milestone table
behavior guard table
early-stop
candidate table
selected best
formal holdout
promotion decision
recovery
determinism
tests
benchmark
Git handoff
```

---

# 40. Git

建议 commits：

```text
1. formal frozen Expert strength benchmark
2. Stage F multi-ecology training
3. retention-aware gates
4. recovery/determinism/tests
5. final report
```

禁止提交：
- runs/
- .pt
- battle reports
- replay logs
- large eval artifacts

普通 push 当前 branch。
网络失败则保留本地 commits 并报告 NOT CONFIRMED，不 force push。

---

# 41. Final Response Format

任务结束输出：

```text
Branch:
Commits:
Push status:

TRACK A — FORMAL EXPERT STRENGTH

SLD_v2:
vs RRR:
vs SSS:
vs D0³:
vs ABC:
Overall strength:
Style notes:

QB_v2:
vs RRR:
vs SSS:
vs D0³:
vs ABC:
Overall strength:
Style notes:

HHE_v2:
vs RRR:
vs SSS:
vs D0³:
vs ABC:
Overall strength:
Style notes:

Expert mixed-table results:
Pairwise matrix summary:
Strongest Expert under this protocol:
Confidence / caveat:

TRACK B — STAGE F PPO

Starting checkpoint:
D0 1.3M

Training steps completed:
Early stop:
Actual curriculum distribution:
Milestones:
Retention guards:

Best checkpoint:
path / step / SHA
or NO_PROMOTION_CANDIDATE

Formal holdout:
PASS / FAIL / NOT RUN

Promotion:
YES / NO

Official champion after Stage F:

SSS retention:
D0³ improvement:
Mixed Strategic:
Expert-style performance:
Conversion behavior:
Recovery:
Determinism:

Long PPO training performed:
YES

Expert Bots used in formal PPO training:
YES — frozen opponents only

Expert Bots updated during training:
NO

Battle reports:
LOCAL ONLY / GIT IGNORED

Tests:
Benchmark:

Prompt:
prompts/15_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_PROMPT.md

Report:
reports/<actual_next_number>_PPO_STAGE_F_RETENTION_AWARE_MULTI_ECOLOGY_TRAINING_AND_EXPERT_STRENGTH_BENCHMARK_REPORT.md

Git status:
NEXT READINESS:
NEXT RECOMMENDATION:
```

---

# Final Goal

第一次把：

```text
Random
Strategic
Historical PPO
D0
SLD_v2
QB_v2
HHE_v2
```

放进同一套受控、多生态、冻结 opponent curriculum。

训练目标不是只学会打更多 opponent，而是：

```text
学习新风格
+
保持 Strategic-heavy retention
+
保持经济→VP 转换
+
避免角色/工人/建筑节奏再次崩坏
```

同时用正式大样本 benchmark 回答：

```text
三个完善后的 Human Expert Bots 到底有多强，
各自擅长和害怕什么生态。
```

只有通过完整 retention / behavior / strength gates 的 checkpoint，
才允许替换 D0。
