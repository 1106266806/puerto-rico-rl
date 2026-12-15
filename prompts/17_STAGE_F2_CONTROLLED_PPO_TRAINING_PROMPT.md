# Prompt 17 — Stage F.2 Controlled PPO Training
## 跨回合规划、生产时机与 Sample-Weighted Curriculum

本阶段基于 Stage F.1 已完成的验证，目标是从官方 D0 champion 开始进行一轮受控、可恢复、可审计的 PPO 训练，验证 P01–P07 是否能够真正提升 learned policy，而不是把人类经验当作硬规则。

## 必须先读取

开始前读取：

- 项目根目录适用的 `AGENTS.md` / 项目指令
- `prompts/15_*`
- `prompts/16_*`
- `reports/19_STAGE_F1_CROSS_ROUND_PLANNING_PRODUCTION_TIMING_AND_SAMPLE_WEIGHTED_CURRICULUM_REPAIR_REPORT.md`
- 官方 D0 champion 的 checkpoint metadata 与 SHA-256
- PPO、checkpoint、curriculum、evaluation、replay、battle-report 相关实现
- 当前 Expert Bot / Strategic Bot pool 的冻结状态

先检查 branch、工作区、官方 champion 和训练进程。

## 训练起点：官方 D0

正式训练必须从：

- Official D0
- global step = 1,300,000

开始。

**不要从 Stage F 的 1.45M checkpoint 继续。**

训练前必须验证 D0 存在、SHA-256 匹配、恢复字段正常，且不会覆盖官方 D0。任何不一致都 STOP。

## P01–P07

继续使用 Stage F.1 已验证的跨回合能力：

- **P01 Relative Advantage：相对优势**  
  比较自己与其他玩家在生产、工人、库存、航运、建筑和经济上的相对优势。

- **P02 Next-Round Initiative：下一轮轮次 / 先手权**  
  当前行动要考虑下一轮 Governor 顺序和行动机会。

- **P03 Governor Reserve：留一轮**  
  如果下一轮可能获得 Governor，可考虑为未来高价值行动保留当前机会，但不能变成“永远不行动”。

- **P04 Cross-Round Setup：跨回合布局**  
  当前没有直接收益的行动，如果能显著改善下一轮桌面状态，也可能具有高价值。

- **P05 Production Handoff Risk：生产交棒风险**  
  后手生产可能让对手补齐产线、抢走生产优势或更好兑现商品，但**后手生产绝不能被实现为硬禁令**。

- **P06 Production Window Control：生产窗口控制**  
  判断当前是否存在临时的独占生产窗口，特别是 Coffee / Tobacco 等高价值商品。

- **P07 Goods Supply Pressure：商品供应压力**  
  考虑有限商品 token、生产顺序，以及 Warehouse / Wharf / Private Ship 等安全兑现出口。

重点验证 PPO 是否学到：

> “后手生产有风险”与“独占生产窗口即将消失，所以此时仍值得生产”之间的条件性权衡。

## Curriculum

使用 Stage F.1 已修复的 sample-weighted curriculum，至少包含：

- `HISTORICAL`
- `STRATEGIC_HEAVY`
- `HUMAN_EXPERT_STYLES`
- `MIXED_ANCHORS`

训练前必须做 bounded dry-run，并检查**实际 sample share**，不能只看配置值。

Stage F.1 的目标参考为：

- HISTORICAL ≈ 24.948%
- STRATEGIC_HEAVY ≈ 29.993%
- HUMAN_EXPERT_STYLES ≈ 25.025%
- MIXED_ANCHORS ≈ 20.034%

确认 Historical 不低于既定 floor，并验证 scheduler resume、determinism、seed cursor、opponent registry。

若 Historical 再次跌破 floor，STOP。

## Expert Bot 的定位

当前：

- `SLD_v3`
- `QB_v3`
- `HHE_v3`

并以仓库真实 registry 为准；Stage F.1 报告记录的 registry 为 `expert_pool_v4`。

可以进入 opponent curriculum，但必须明确：

> Expert Bot 是 opponent style，不是 ground-truth teacher。

不得：

- 把 Expert Bot action 当 imitation target；
- 根据 Expert Bot 胜率直接选择 PPO checkpoint；
- 让 Expert Bot 单独决定 promotion；
- 因单个 Expert Bot 强而大幅提高其采样权重。

目标是让 PPO 学会面对不同风格，而不是机械模仿。

## 正式训练前的 bounded smoke

先进行短训练，确认：

- PPO loss / entropy / value 正常；
- 网络正常更新；
- checkpoint 保存 / 恢复正常；
- global step 连续；
- optimizer state 连续；
- episode / curriculum / seed cursor 连续；
- opponent registry 连续；
- battle report 正常；
- deterministic replay 正常。

失败则 STOP，不进入长训练。

## 正式 PPO 训练

通过 smoke 后开始受控训练：

1. 从 D0 恢复；
2. 不重复 D0 已完成 steps；
3. 定期保存 checkpoint；
4. 每个 checkpoint 记录 global step、parent checkpoint、SHA-256、curriculum state、seed / cursor、optimizer state、training config；
5. 支持断电 / terminal crash 后 resume；
6. 不允许重新训练已经完成的 steps；
7. 不覆盖官方 D0。

个人电脑环境下优先保证：

> 可断断续续训练，而不是必须一次跑完。

## Checkpoint Selection

不要仅按训练步数选择 checkpoint。

候选 checkpoint 必须与 D0 做固定 holdout，覆盖：

- RandomBot
- Strategic ecology
- Expert styles
- Historical / mixed anchors
- Cross-round scenarios
- Production timing
- Goods supply pressure

记录：

- first-place rate
- average rank
- retention delta
- 各生态表现
- 各 seat 表现
- variance / confidence interval（若现有框架支持）

## Promotion Gate

D0 继续作为：

`OFFICIAL CHAMPION`

只有正式 gate 全部满足才允许 promotion。

例如：

- Strategic ↑ 但 Random ↓
- average rank ↑ 但 retention ↓
- Expert ↑ 但 Historical ↓

都不能简单视为晋级。

不得修改 gate 来制造晋级结果。

失败时：

`DO NOT PROMOTE`

并明确失败原因。

## 重点行为诊断

训练后重点检查：

### 生产
PPO 是否同时理解：

- 后手生产风险；
- 独占 Coffee / Tobacco 等生产窗口；
- 不生产可能导致生产优势转移；
- 生产后是否存在 Trader / Captain / Warehouse / Wharf 等兑现路径。

### 交易
验证是否出现：

> 当前无直接收益，但为了下一轮清空市场 / 获得先手交易窗口而选择 Trader。

### Governor
验证是否利用下一轮 Governor 先手权，而不是只看当前回合收益。

### 航海
检查高价值独有商品、安全兑现条件与 Captain 价值之间的关系。

### 商品 token
检查 PPO 是否识别有限 token、生产顺序和仓储 / 私船安全出口的联动。

## Battle Report：只保存在本地

所有 battle reports：

- 保存在 `runs/`
- `LOCAL ONLY`
- 不加入 Git

任意一局都应能逐回合复盘。

每回合结束至少记录每个玩家：

- 金钱
- 当前得分 / 胜利点
- 建筑
- 农田 / plantation
- 各作物库存
- 各作物生产能力
- 工人数量
- 工人是否投入建筑 / 农田 / 生产设施
- 船只 / 航运相关状态（若引擎支持）
- Warehouse / Wharf / Private Ship 等关键状态
- 当前 Governor / role order
- 当前市场状态
- 当前船舶状态
- 本回合角色选择和主要行动

## Git 安全

允许：

- 在当前 feature / training branch 工作；
- commit 本阶段代码和正式报告；
- push 到对应 origin branch；
- 记录 commit SHA 与 push 状态。

禁止：

- 修改 `main`
- 自动 merge
- force push
- 自动创建 / 修改 tag
- 覆盖官方 D0
- 将 `runs/` 战报加入 Git
- 擅自提交用户原有 `prompts/07–16`
- 删除用户未跟踪 Prompt

如果 GitHub 网络不可达，记录失败即可，不要反复强行 push。

## 最终报告

生成：

`reports/20_*.md`

必须报告：

### Training
- D0 起点
- D0 SHA
- 实际训练 steps
- resume 情况
- 是否发生重复训练
- 最佳 candidate
- candidate SHA-256

### Curriculum
报告实际 sample share：

- HISTORICAL
- STRATEGIC_HEAVY
- HUMAN_EXPERT_STYLES
- MIXED_ANCHORS

### Cross-Round Behavior
报告 P01–P07、生产交棒、独占生产窗口、下一轮 Governor、跨轮 Trader、token scarcity、Warehouse / Wharf safety 等结果。

### Evaluation
至少比较：

`D0 vs candidate`

覆盖 Random、Strategic、Expert、mixed / historical，并报告 first-place、average rank、retention。

### Gate
明确：

`PROMOTE`

或：

`DO NOT PROMOTE`

### Champion
如果未通过：

`Official Champion = D0`

如果正式 gate 全部通过，才更新 champion。

## STOP 条件

出现以下任一情况立即停止长训练：

1. D0 SHA 不匹配；
2. checkpoint recovery 失败；
3. determinism 失败；
4. Historical sample share 低于 floor；
5. curriculum resume 不连续；
6. battle replay 失败；
7. 出现无法解释的 reward / loss 异常；
8. candidate 出现明显 catastrophic regression；
9. Git 工作区出现无法解释的用户修改；
10. 需要修改 main 才能继续。

不要为了“完成训练”绕过 gate。

## 最终原则

本阶段要验证的是：

> 人类玩家总结出来的跨回合思维，加入训练生态后，PPO 是否真正学会了这些能力，并且没有牺牲原有能力。

正确链路：

`人类经验 → 战略假设 → P01–P07 → Expert / Strategic scenarios → PPO exposure → holdout → 数据验证`

不是：

`人类经验 → 真理 → 强制 PPO 模仿`

如果实验结果证明某条经验无效，以实验结果为准。

如果 candidate 没有超过 D0：

> D0 继续 champion。

不要自动 merge、tag 或 force push。


---

# 本版新增：Stage F.2 睡前无人值守执行规范

以下规范优先于上文中较模糊的表述。目标是：用户睡觉期间，任务能够安全地从 preflight 自动推进到训练、评估、报告与 Git handoff；只有真正的硬故障才停止。

## A. 无人值守总流程

如果所有检查 PASS，不要在中途询问用户是否继续。自动依次执行：

```text
Git / process / disk preflight
→ D0 identity verification
→ frozen opponent registry verification
→ sample-weighted scheduler dry-run
→ bounded PPO smoke
→ formal Stage F.2 long training
→ milestone evaluation
→ early-stop / health checks
→ two-layer checkpoint selection
→ formal F1–F12 holdout
→ G1–G10 formal gate
→ representative battle reports
→ recovery / determinism / replay validation
→ tests / benchmark
→ final report
→ local commits
→ one normal push attempt
```

如果某一步因本 Prompt 明确规定的 STOP 条件失败：

```text
安全停止
保存已有 checkpoint / manifest / diagnostics
不删除产物
不重跑已完成 steps
完成仍可完成的验证和最终报告
```

不要为了“完成任务”绕过 gate。

---

## B. 防止重复训练

正式启动 Stage F.2 PPO 前必须检查：

```text
当前 Python processes
command line
Stage F.2 run directory
latest checkpoint
manifest
global step
```

如果已经存在相同 Stage F.2 training process：

```text
不得启动第二份训练
```

如果 shell / wrapper / Codex command timeout，但 child Python process 仍正常运行：

```text
视为训练仍在继续
不要重复执行 long-training command
```

先确认：

```text
process alive
checkpoint/global-step still progressing
run artifacts still updating
```

只有确认训练进程已经退出后，才允许走 checkpoint resume。

---

## C. 磁盘与写入安全

无人值守前必须检查：

```text
run directory writable
checkpoint directory writable
available disk space
```

估算：

```text
单个 checkpoint 大小
6 个 milestone checkpoint
safe/latest checkpoint
evaluation artifacts
selected battle reports
```

确保有合理余量。

训练过程中：

```text
不要为每一局生成大型人类战报
```

只保存 aggregate metrics。

详细 battle reports 只在：

```text
milestone diagnostic
formal holdout
representative P01–P07 cases
```

生成。

绝不能为了腾空间删除：

```text
Official D0
Stage D official checkpoints
历史正式 reports
用户文件
```

如果磁盘写入失败或无法安全保存 checkpoint：

```text
立即 STOP
```

---

## D. Official D0 hard preflight

正式 parent 只能是：

```text
D0
global step = 1,300,000

checkpoint:
runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt

SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

正式训练前：

```text
重新计算 SHA-256
确认 global_step
确认 model load
确认 optimizer state
确认 checkpoint recovery
```

禁止从：

```text
Stage E failed 1.55M
Stage E.1 diagnostics
StageF_best 1.45M
Stage F latest 1.50M
Stage F.1 smoke artifacts
```

开始。

如果 D0 identity / load / optimizer / recovery 任一失败：

```text
STOP
```

不得找“最接近”的 checkpoint 代替。

---

## E. Reward / network / schema isolation

保持：

```text
reward = terminal_rank
network = 128-128 ReLU
ruleset = basic-4p-v1
action schema = 3
observation schema = 2
```

本阶段禁止同时修改：

```text
reward
network architecture
ruleset
action schema
observation schema
```

本阶段只允许主要变量来自：

```text
sample-weighted curriculum
cross-round opponent ecology
PPO learning itself
```

---

## F. Frozen opponent registry

Stage F.1 已冻结：

```text
Cross-Round Strategic
SLD_v3
QB_v3
HHE_v3
```

报告 registry：

```text
expert_pool_v4
SHA-256:
86561195CE2930C106A65F5AD80D4FB108CF0D700E8C5A98C39F6B25CE437118
```

训练前必须从仓库真实 registry 读取：

```text
exact ID
class
policy version
source commit
config hash
registry hash
behavior manifest
```

真实 registry 优先于 Prompt 中的显示名。

训练期间：

```text
opponents frozen
```

禁止：

```text
online Expert edits
online Strategic edits
opponent learning
learner snapshot injection
```

任一 opponent hash drift：

```text
STOP
```

---

## G. P01–P07 仅作 diagnostics

继续记录：

```text
P01 RELATIVE_ADVANTAGE
P02 NEXT_ROUND_INITIATIVE
P03 GOVERNOR_RESERVE
P04 CROSS_ROUND_SETUP
P05 PRODUCTION_HANDOFF_RISK
P06 PRODUCTION_WINDOW_CONTROL
P07 GOODS_SUPPLY_PRESSURE
```

但禁止：

```text
加入 PPO reward
加入 imitation loss
成为 action mask
成为硬动作规则
```

必须允许 PPO 与人类 heuristic 做不同选择。

如果 PPO 行为不同，但正式 outcome 更好：

```text
记录 HUMAN HYPOTHESIS CHALLENGED
```

而不是把 PPO 强行改回 heuristic。

至少统计：

```text
P01: positive/negative relative-advantage opportunities, selected/skipped, outcome

P02: Craftsman / Trader / Captain frequency by next-round seat 1/2/3/4

P03: Governor-reserve opportunities, captured/missed, next-round conversion

P04: Market-reset opportunities, setup chosen, induced-response success, market cleared, next-round payoff

P05: high production-handoff-risk cases, selected/skipped, next Trader/Captain controller, outcome

P06: temporary monopoly windows, captured/missed, one-cycle lead, opponent activation

P07: scarce goods opportunities, production-order advantage, token denial, goods-exit safety
```

---

## H. Sample-weighted curriculum

目标：

```text
HISTORICAL            25%
STRATEGIC_HEAVY       30%
HUMAN_EXPERT_STYLES   25%
MIXED_ANCHORS         20%
```

Hard floors：

```text
HISTORICAL            >= 20%
STRATEGIC_HEAVY       >= 25%
HUMAN_EXPERT_STYLES   >= 20%
MIXED_ANCHORS         >= 15%
```

所有正式比例按：

```text
env samples
```

不是：

```text
episode share
slot share
config probability
```

---

## I. 正式训练前 scheduler dry-run

在 PPO update 前先运行：

```text
>= 50,000 equivalent env steps
```

的 scheduler-only dry-run。

要求：

```text
no PPO update
all sample floors PASS
scheduler determinism PASS
scheduler resume PASS
seed cursor PASS
learner-seat balance PASS
opponent composition PASS
```

建议：

```text
absolute target deviation <= 3 percentage points
```

任一 floor FAIL：

```text
STOP
```

---

## J. Curriculum buckets

至少保留：

### HISTORICAL

```text
D0+A+B
D0+A+C
D0+B+C
A+B+C
D0+D0+A
D0+D0+B
D0+D0+C
```

### STRATEGIC_HEAVY

```text
S+S+S
S+S+D0
S+S+A
S+S+B
S+S+C
```

必须真实包含：

```text
SSS
```

### HUMAN_EXPERT_STYLES

```text
SLD+QB+HHE
SLD+QB+S
SLD+HHE+S
QB+HHE+S
SLD+QB+D0
SLD+HHE+D0
QB+HHE+D0
```

### MIXED_ANCHORS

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

## K. Runtime sample floor protection

训练时持续记录：

```text
bucket episodes
bucket env samples
bucket decisions
cumulative sample share
rolling sample share
sample debt/deficit
```

为避免开局小样本误判：

```text
前 20k Stage F.2 env steps = floor-enforcement warmup
```

warmup 后，如果 bucket 低于 floor：

```text
允许 scheduler 在 20k env-step recovery window 内纠正
```

具体 warmup/recovery 值训练前写入 manifest/config。

如果 recovery window 后仍低于 floor：

```text
STOP
```

---

## L. No new self-play snapshots

本轮：

```text
max_new_historical_snapshots = 0
```

不得把：

```text
1.325M
1.350M
1.375M
1.400M
1.450M
1.500M
```

任何 learner checkpoint 加入 opponent pool。

不做：

```text
league
live self-play snapshotting
dynamic champion replacement
```

---

## M. Training budget

正式最大额外预算：

```text
+200,000 env steps
```

即：

```text
1.300M → max 1.500M
```

Milestones：

```text
1.325M
1.350M
1.375M
1.400M
1.450M
1.500M
```

禁止超过 1.500M。

---

## N. Smoke training

正式 long run 前：

```text
2k–5k env-step smoke
```

验证：

```text
policy loss finite
value loss finite
entropy finite
gradients finite
optimizer updates
checkpoint save/load
global-step continuity
curriculum continuity
sample accounting
replay
```

Smoke：

```text
diagnostic only
```

不进入 candidate table。

Smoke 不得造成之后正式训练重复已完成 env steps。

---

## O. Safe checkpoint / resume state

每个 safe checkpoint 至少包含：

```text
model
optimizer
global step
update count

episode cursor
curriculum cursor
seed cursor

bucket sample counters
bucket decision counters
bucket episode counters
sample debt/deficit

pending episode state
learner-seat state
opponent assignment state

opponent registry
opponent hashes

Python RNG
NumPy RNG
Torch RNG
environment RNG where supported
```

恢复验证：

```text
same checkpoint
+ same continuation seeds
+ same opponent hashes
+ same scheduler state
=
same continuation state
```

---

## P. Milestone quick evaluation

每个 milestone 都自动运行，不等待用户。

candidate 与 fresh D0：

```text
same seeds
same seats
same frozen opponent versions
```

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

所有正式 gate 都重新跑：

```text
fresh D0 baseline
```

禁止用旧报告不同 seed 的数字代替。

---

## Q. 核心结果指标

每个 protocol 至少：

```text
first-place rate
joint-first rate
average competition rank
average VP
score margin
seat stability
average rounds
end-condition distribution
```

继续记录：

```text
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
```

---

## R. Retention Gates

### RRR

相对 fresh D0：

```text
first-place decline <= 5 absolute percentage points
avg-rank regression <= 0.15
```

### ABC

```text
first-place decline <= 5 absolute percentage points
avg-rank regression <= 0.10
```

### SSS

```text
avg-rank regression <= 0.25
score-margin regression <= 3.0 VP
conversion guard PASS
```

如果 D0 first-place 接近 0：

```text
first-place 仅作为 secondary signal
```

---

## S. D0³ practical improvement gate

正式 predeclared thresholds：

```text
first-place delta >= +0.03
OR
avg-rank improvement >= +0.10
OR
score-margin delta >= +1.0 VP
```

至少：

```text
2 / 3
```

满足 practical improvement，才 PASS。

---

## T. F7 / F8 Mixed Strategic gate

F7：

```text
S + D0 + A
```

F8：

```text
S + S + D0
```

### Non-Regression

同时满足：

```text
first-place delta >= -0.03
avg-rank improvement >= -0.10
score-margin delta >= -1.5 VP
```

### Practical Improvement

在 Non-Regression 基础上至少一个：

```text
first-place delta >= +0.03
avg-rank improvement >= +0.10
score-margin delta >= +1.5 VP
```

Formal F7/F8 PASS：

```text
至少一个 Practical Improvement
另一个至少 Non-Regression
```

这样避免再次出现：

```text
margin ↑
但 rank 明显 ↓
```

却被错误当成整体改善。

---

## U. Expert-style gate

Formal protocols：

```text
F9  Expert triple
F10 S+SLD+QB
F11 S+QB+HHE
F12 S+SLD+HHE
```

要求：

```text
至少 2/4 protocols 达到 Practical Improvement
```

同时其余不得出现 catastrophic regression。

Catastrophic regression 定义：

```text
avg-rank regression > 0.35
AND
score-margin regression > 5 VP
```

Expert 不需要全部被击败。

---

## V. Conversion / role / capacity / pace guards

### Conversion

只在组合证据成立时 hard fail：

```text
terminal unused goods 明显增加
+
shipping/trading conversion 明显下降
+
rank 或 margin 恶化
```

### Role

按：

```text
early / mid / late / endgame
```

监控：

```text
Builder
Mayor
Trader
Captain
Craftsman
```

只有：

```text
extreme drift
+
outcome/conversion deterioration
```

才 hard fail。

### Colonist / Capacity

如果：

```text
buildings/game ↑
unused capacity ↑
empty important production slots ↑
rank/margin ↓
```

则 warning/fail。

### Game Pace

如果：

```text
average rounds ↑明显
terminal unused goods/money ↑
rank 无改善
```

判：

```text
DELAYED CONVERSION / PACE MISMATCH
```

所有 numerical thresholds 必须训练前固定，不能看结果后修改。

---

## W. Early stop

连续两个 milestone 同时满足：

```text
SSS avg-rank regression > 0.25
AND
SSS score-margin regression > 3 VP
AND
conversion guard FAIL
```

则：

```text
EARLY STOP
```

以下立即 STOP：

```text
NaN
Inf
illegal action
empty legal mask
checkpoint corruption
resume mismatch
determinism failure
unrecoverable sample-floor violation
opponent hash drift
hidden-info violation
disk/checkpoint write failure
```

---

## X. Candidate table

正式 milestones：

```text
1.325M
1.350M
1.375M
1.400M
1.450M
1.500M
```

全部进入 candidate table。

记录：

```text
path
step
SHA
Layer 1
Layer 2
RRR
ABC
SSS
D0³
F7
F8
Expert
conversion
sample compliance
P01–P07 diagnostics
```

---

## Y. 正确的 latest-vs-best 语义

必须修正为：

```text
latest != automatically best
```

同时：

```text
latest != automatically rejected
```

即：

```text
latest 无 bonus
latest 无 penalty
```

1.500M 和其他 milestone checkpoint 完全平等。

如果 1.500M 最优：

```text
允许成为 StageF2_best
```

如果 1.450M 更优：

```text
选择 1.450M
```

---

## Z. Two-layer checkpoint selection

### Layer 1 — Hard Filters

必须全部：

```text
health PASS
determinism PASS
recovery PASS
sample floors PASS
RRR retention PASS
ABC retention PASS
SSS retention PASS
conversion PASS
colonist/capacity PASS
game pace PASS
```

### Layer 2 — Strength

在 Layer 1 PASS 中综合：

```text
D0³
F7/F8
Expert-style
first
rank
margin
conversion quality
seat stability
```

输出：

```text
StageF2_best
```

若无人通过：

```text
NO_PROMOTION_CANDIDATE
D0 remains champion
formal promotion holdout NOT RUN
```

但仍完成完整诊断报告。

---

# AA. Formal F1–F12 Holdout

只有存在 StageF2_best 才运行。

candidate 和 fresh D0：

```text
same seeds
same seats
same opponent hashes
```

协议：

```text
F1  RRR
F2  SRR
F3  SSR
F4  SSS
F5  D0³
F6  ABC
F7  S+D0+A
F8  S+S+D0
F9  Expert triple
F10 S+SLD+QB
F11 S+QB+HHE
F12 S+SLD+HHE
```

正式总规模：

```text
不得低于 Stage F 的 6,144 candidate+control games
```

推荐：

```text
candidate >= 3,072
fresh D0 >= 3,072
```

座位必须平衡。

---

# AB. Bootstrap confidence intervals

Formal holdout：

```text
first-place
avg rank
score margin
```

至少计算：

```text
95% bootstrap CI
>= 500 replicates
```

如果 CI 大量重叠：

```text
写 weak / unresolved evidence
```

不要强行宣布显著提升。

---

# AC. Formal G1–G10 Gate

```text
G1 required F1–F12 protocols
G2 health
G3 determinism
G4 recovery
G5 seat stability
G6 RRR + ABC retention
G7 SSS retention + conversion
G8 D0³ + F7/F8 mixed Strategic
G9 Expert-style non-collapse/improvement
G10 sample-weighted curriculum compliance
```

G10 要求最终实际 env-sample shares：

```text
HISTORICAL            >=20%
STRATEGIC_HEAVY       >=25%
HUMAN_EXPERT_STYLES   >=20%
MIXED_ANCHORS         >=15%
```

任一 G1–G10 FAIL：

```text
DO NOT PROMOTE
```

---

# AD. Promotion

只有：

```text
G1–G10 ALL PASS
```

才：

```text
PROMOTE StageF2_best
```

否则：

```text
D0 remains official champion
```

不得为了得到新 champion 放宽 gate。

---

# AE. Representative Battle Reports

目录：

```text
runs/game_reports/stage_f2/
```

全部：

```text
LOCAL ONLY
GIT IGNORED
```

至少：

```text
D0 vs SSS
StageF2_best vs SSS

D0 vs D0³
StageF2_best vs D0³

D0 vs F7
StageF2_best vs F7

D0 vs F8
StageF2_best vs F8

StageF2_best vs Expert triple
```

以及：

```text
Market Reset
Temporary Coffee/Tobacco monopoly
Dangerous back-seat production
Production window capture
Goods-token denial
Goods-exit safety
Governor reserve
```

如果无 StageF2_best：

```text
选最有诊断意义的 failed candidate
```

---

# AF. Battle Report schema

Round：

```text
Round N
├── Governor / seat order
├── Role Selection
├── Actions
└── Round-End Snapshot
```

每玩家：

```text
money
VP chips
buildings
building occupancy/capacity
plantations
quarries
tile occupancy
goods
production capability
colonists
San Juan colonists
total colonists
```

公共状态：

```text
Trading House
cargo ships
public goods supply
colonist supply
roles
role money
```

Final：

```text
rank
total VP
VP chips
building VP
large-building bonuses
money
goods
end condition
rounds
exact ties
```

如果成本低：

```text
legal actions
selected action
selected probability
top-k
```

绝不在决策时暴露：

```text
hidden plantation deck
future RNG
opponent secret VP
```

---

# AG. Fixed-prefix divergence analysis

挑选：

```text
12–24 cases
```

比较：

```text
same public state

D0 action
vs
StageF2_best action
```

优先：

```text
Craftsman
Trader
Captain
Mayor
Governor reserve
production window
```

记录：

```text
state summary
D0 action
candidate action
P01–P07 diagnostics
later outcome
interpretation
```

不要用单局声称因果。

---

# AH. Seed isolation

建立新的 disjoint namespaces：

```text
TRAIN_SEEDS
MILESTONE_EVAL_SEEDS
STRATEGIC_GUARD_SEEDS
EXPERT_GUARD_SEEDS
FINAL_HOLDOUT_SEEDS
DETERMINISM_SEEDS
RECOVERY_SEEDS
CROSS_ROUND_DIAGNOSTIC_SEEDS
```

不要盲目硬编码旧 ranges。

优先：

```text
扫描已有 manifests / archived seed ranges
自动分配未使用 ranges
```

若 `100000+` 未占用，可从该区域开始。

必须验证：

```text
pairwise disjoint
```

---

# AI. Suggested run directory

```text
runs/ppo_baseline/stage_f2_sample_weighted_cross_round/
├── checkpoints/
├── smoke/
├── milestone_eval/
├── guards/
├── sample_accounting/
├── cross_round_diagnostics/
├── fixed_prefix/
├── final_holdout/
├── formal_gate/
├── recovery/
├── determinism/
├── seed_manifests/
└── manifest.json
```

全部 Git ignored。

---

# AJ. Required tests

至少：

```text
D0-only start
D0 SHA validation
Stage F diagnostic start rejection

sample-weighted scheduler
env-sample accounting
runtime floor warmup/recovery
scheduler resume
scheduler determinism

frozen opponent registry
opponent hash drift detection
no online Expert update

P01 diagnostics
P02 next-round position
P03 Governor reserve
P04 Market Reset
P05 Production Handoff
P06 Production Window
P07 Goods Supply

RRR guard
ABC guard
SSS guard
D0³ practical-improvement gate
F7/F8 non-regression/improvement gate
Expert-style gate
conversion
role
colonist/capacity
game pace

two-layer selection
latest no privilege
latest no automatic rejection
no-candidate path

G10 sample compliance

checkpoint recovery
cross-process replay
battle-report replay
hidden-info audit
Git ignore
```

---

# AK. Full validation

最终：

```bash
python -m pytest -q
ruff check src tests scripts validation
python -m compileall -q src scripts tests validation
```

targeted mypy：

```text
PASS
```

继续：

```text
1000 RandomBot rollout
cross-process replay
representative battle-report replay validation
env benchmark
```

如果仓库存在 pre-existing unrelated formatting issue：

```text
不要修改大量历史文件
```

报告：

```text
changed files PASS
pre-existing unrelated issue unchanged
```

---

# AL. Final report

默认：

```text
reports/20_STAGE_F2_SAMPLE_WEIGHTED_CROSS_ROUND_PPO_REPAIR_TRAINING_REPORT.md
```

创建前：

```text
检查 reports 最大编号
实际使用 max + 1
```

不要覆盖已有 report。

必须有：

```text
Executive Decision
D0 identity
Overnight continuity
Actual sample-weighted curriculum
Milestone table
Candidate table
Formal F1–F12
Formal G1–G10
P01–P07 findings
Fixed-prefix cases
Recovery
Determinism
Replay
Validation
Git handoff
```

P01–P07 每项只能给：

```text
SUPPORTED
MIXED
NOT ESTABLISHED
HUMAN HYPOTHESIS CHALLENGED
```

之一。

不得强行全部写 SUPPORTED。

---

# AM. Git handoff

建议 commits：

```text
1. feat: add Stage F2 sample-weighted PPO training
2. feat: add Stage F2 diagnostics and promotion gates
3. test: validate Stage F2 recovery and evaluation
4. docs: record Stage F2 training report
```

正常 push：

```bash
git push -u origin training/stage-f2-sample-weighted-cross-round-ppo
```

只尝试正常 push。

网络失败：

```text
PUSH NOT CONFIRMED
```

不要 force push。

不要：

```text
merge
tag
main modification
```

---

# AN. Final response format

最终输出：

```text
Branch:
Commits:
Push status:

STAGE F.2

Starting checkpoint:
D0 @ 1,300,000

Starting SHA:

Long PPO training:
YES / NO

Steps completed:

Final global step:

Resume events:

Wrapper/terminal disconnect events:

Duplicate training:
NO

Early stop:
YES / NO


ACTUAL SAMPLE-WEIGHTED CURRICULUM

HISTORICAL:
target / floor / actual

STRATEGIC_HEAVY:
target / floor / actual

HUMAN_EXPERT_STYLES:
target / floor / actual

MIXED_ANCHORS:
target / floor / actual

All sample floors:
PASS / FAIL


MILESTONES

1.325M:
1.350M:
1.375M:
1.400M:
1.450M:
1.500M:


BEST CHECKPOINT

StageF2_best:
path / step / SHA

Latest checkpoint:
path / step / SHA

StageF2_best == latest:
YES / NO

Selection reason:


RETENTION / STRENGTH

RRR:
PASS / FAIL

ABC:
PASS / FAIL

SSS:
PASS / FAIL

D0³:
PASS / FAIL

F7:
PASS / FAIL

F8:
PASS / FAIL

Expert styles:
PASS / FAIL


CROSS-ROUND DIAGNOSTICS

P01 Relative Advantage:
SUPPORTED / MIXED / NOT ESTABLISHED / HUMAN HYPOTHESIS CHALLENGED

P02 Next-Round Initiative:
...

P03 Governor Reserve:
...

P04 Cross-Round Setup:
...

P05 Production Handoff Risk:
...

P06 Production Window Control:
...

P07 Goods Supply Pressure:
...


FORMAL HOLDOUT

Total games:

F1:
F2:
F3:
F4:
F5:
F6:
F7:
F8:
F9:
F10:
F11:
F12:


FORMAL GATE

G1:
G2:
G3:
G4:
G5:
G6:
G7:
G8:
G9:
G10:


PROMOTION

Decision:
PROMOTE / DO NOT PROMOTE

Official champion after Stage F.2:


RECOVERY / DETERMINISM

Recovery:
PASS / FAIL

Determinism:
PASS / FAIL

Replay:
PASS / FAIL


VALIDATION

pytest:
Ruff:
mypy:
compileall:
Random rollout:
Benchmark:


Battle reports:
LOCAL ONLY / GIT IGNORED

Prompt:
prompts/17_STAGE_F2_CONTROLLED_PPO_TRAINING_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F2_SAMPLE_WEIGHTED_CROSS_ROUND_PPO_REPAIR_TRAINING_REPORT.md

Git status:

NEXT READINESS:

NEXT RECOMMENDATION:
```

---

# AO. Final Principle

本轮不是为了证明：

```text
“我们的 P01–P07 一定正确”
```

也不是为了证明：

```text
“Expert Bot 是好老师”
```

真正验证的是：

```text
修复后的 sample-weighted ecology
+
Cross-Round Strategic pressure
+
Human Expert style diversity
```

能否让 PPO 在不牺牲已有能力的前提下获得更强的多生态决策能力。

如果某条人类经验被数据反驳：

```text
以正式 holdout 为准
```

如果没有 checkpoint 通过 G1–G10：

```text
D0 remains champion
```

绝不为了产生新 champion 放宽 gate。
