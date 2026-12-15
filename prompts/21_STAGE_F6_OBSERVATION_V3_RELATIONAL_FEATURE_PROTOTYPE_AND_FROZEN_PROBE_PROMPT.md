# 21_STAGE_F6_OBSERVATION_V3_RELATIONAL_FEATURE_PROTOTYPE_AND_FROZEN_PROBE_PROMPT.md

# Stage F.6 — Observation v3 Relational Feature Prototype + Frozen-Data Probe
## Public Relational Features × v2/v3 Ablation × Representation Sufficiency
## NO PPO TRAINING

---

# 0. Mission

执行：

```text
Stage F.6 — Observation v3 Relational Feature Prototype
```

本阶段明确：

```text
PPO training = NO
PPO update = NO
New PPO checkpoint = NO
Champion promotion = NO
Reward change = NO
Curriculum tuning = NO
Formal observation schema change = NO
```

Stage F.5 已正式给出：

```text
Observation:
BUILD OBSERVATION V3 PROTOTYPE

Model:
INSUFFICIENT EVIDENCE

Reward:
KEEP terminal_rank only

Curriculum:
STOP CURRICULUM TUNING FOR NOW
```

F5 的主要 mixed-table recurring attribution：

```text
D01 Role Beneficiary
D02 Threat Target
D09 Next-Round Control
D10 Economic Conversion
```

Observation v2 对多数高影响问题：

```text
OBS_SUFFICIENT_BUT_RELATIONAL
```

说明：

```text
公开信息大多已经存在，
但 128-128 MLP 需要自己完成大量跨玩家、跨角色、跨轮次关系推导。
```

其中：

```text
D10 Economic Conversion = OBS_MISSING_SIGNAL
```

所以 Stage F.6 只验证一个核心假设：

> **把当前公开状态加工成少量 deterministic、public-info-safe、seat-rotation-safe 的 relational features 后，是否能显著降低 representation burden？**

如果 frozen-data probes 没有可靠提升：

```text
NO-GO
不要正式升级 observation schema
```

如果有可靠提升：

```text
GO
下一 Prompt 才做 controlled v2-vs-v3 PPO ablation
```

---

# 1. Authoritative Inputs

开始前读取：

```text
AGENTS.md

reports/21_STAGE_F3_MIXED_TABLE_CROSS_ROUND_DIAGNOSIS_REPORT.md
reports/22_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_REPORT.md
reports/23_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_REPORT.md

prompts/19_STAGE_F4_TARGETED_MIXED_TABLE_PPO_REPAIR_PROMPT.md
prompts/20_STAGE_F5_MIXED_TABLE_DECISION_ATTRIBUTION_PROMPT.md
```

同时读取实际实现：

```text
Observation v2 encoder
Observation v2 schema
policy input builder
public visibility boundary
Stage F5 divergence artifacts
Stage F5 counterfactual artifacts
Stage F5 observation audit
```

优先复用：

```text
runs/strategy_diagnostics/stage_f5/
```

不要重新生成整套 F5，除非现有 artifact 缺失或不完整。

---

# 2. Protected Checkpoints

Official Champion：

```text
D0
step = 1,300,000

SHA-256:
DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90
```

StageF2_best：

```text
step = 1,500,000

SHA-256:
41A75BD94D5DDCEB59F6C2E88775F1F293DB052F2B4C40BA98520A407D240872
```

StageF4_1.325M：

```text
从 F5 manifest / run directory 读取真实 path + SHA
```

StageF4_1.400M：

```text
SHA-256:
7F4B21CF0EA712BE85704D3114F85C2EDCF476B9732D2F24BB1FD92739A5F166
```

全部：

```text
READ-ONLY
```

不得生成任何 PPO checkpoint。

---

# 3. Git

从 Stage F.5 最新安全 commit 创建：

```text
feature/stage-f6-observation-v3-relational-prototype
```

开始前：

```bash
git status
git branch --show-current
git log -10 --oneline --decorate
```

确认：

```text
main untouched
tracked workspace clean
无 PPO training process
用户原有 untracked prompts 保留
```

禁止：

```text
修改 main
merge
tag
force push
提交 runs/
提交 checkpoints
提交大型 probe dataset
删除用户未跟踪 Prompt
```

---

# 4. Prototype Architecture

本阶段禁止正式修改：

```text
observation schema 2
```

正确架构：

```text
Observation v2
↓
Observation-v3 Prototype Feature Builder
↓
Frozen Dataset
↓
Probe / Ablation
↓
GO / PARTIAL / NO-GO
```

建议新增：

```text
src/puerto_rico/rl/observation_v3_prototype.py
```

Prototype ID：

```text
observation-v3-prototype-1
```

不是正式：

```text
observation schema 3
```

必须保证：

```text
现有 PPO policy 输入完全不变
Observation v2 输出完全不变
```

---

# 5. F5 Evidence Carried Forward

F5 observation audit：

```text
D01 Role Beneficiary       RELATIONAL / HIGH
D02 Threat Target          RELATIONAL / HIGH
D03 Production Timing      RELATIONAL / MEDIUM
D04 Trade Timing           RELATIONAL / MEDIUM
D05 Captain Conversion     RELATIONAL / MEDIUM
D06 Mayor Activation       RELATIONAL / MEDIUM
D07 Endgame Acceleration   EXPLICIT / LOW
D08 Endgame Delay          RELATIONAL / MEDIUM
D09 Next-Round Control     RELATIONAL / HIGH
D10 Economic Conversion    MISSING SIGNAL / HIGH
D11 Overbuild/Understaff   RELATIONAL / MEDIUM
```

F5 counterfactual 中目前最稳定的局部 outcome signal：

```text
StageF2 candidate-action branch:
Trading income Δ = -1.128
95% CI [-2.058, -0.233]

StageF4_1.400 candidate-action branch:
Trading income Δ = -1.180
95% CI [-2.079, -0.393]
```

因此：

```text
trade position
production→trade conversion
role beneficiary
next-round role control
```

必须成为 Stage F.6 的重点。

---

# 6. Feature Group R1 — Relative Advantage

候选：

```text
RELATIVE_PRODUCTION_ADVANTAGE
RELATIVE_TRADE_ADVANTAGE
RELATIVE_SHIPPING_ADVANTAGE
```

建议至少输出：

```text
own vs strongest opponent
own vs table average
```

## Production

至少考虑：

```text
occupied plantations
occupied production buildings
actual production capacity by good
goods-token supply
temporary monopoly
public Factory/diversity context
```

## Trade

至少考虑：

```text
own goods
opponent goods
Trading House occupancy
good uniqueness
Office
Small Market
Large Market
current legal sale capability
```

## Shipping

至少考虑：

```text
goods inventory
cargo ship states
legal shipment potential
Wharf
Warehouse-related protection
goods uniqueness
```

---

# 7. Feature Group R2 — Next-Round Control

候选：

```text
NEXT_ROUND_POSITION
NEXT_ROUND_ROLE_CONTROL_RISK
```

NEXT_ROUND_POSITION：

```text
下一轮 learner 的 role-selection 顺位 1/2/3/4
```

ROLE_CONTROL_RISK：

```text
描述关键角色在 learner 选择前被占用的结构性风险
```

允许使用：

```text
next-round seat order
role availability
public role desirability proxy
```

禁止：

```text
预测某个 opponent 一定会选什么
future policy oracle
```

---

# 8. Feature Group R3 — Role Beneficiary

候选：

```text
ROLE_BENEFICIARY_GAP
```

对：

```text
Builder
Settler
Mayor
Craftsman
Trader
Captain
```

分别输出：

```text
own effective public value
-
strongest opponent effective public value
```

必须：

```text
per-role vector
```

不要只留 max summary。

不得使用：

```text
final outcome
opponent secret VP
future action
```

---

# 9. Feature Group R4 — Public Threat

候选：

```text
PUBLIC_THREAT_RANK
PUBLIC_THREAT_GAP
```

注意：

```text
Public Threat != winning probability
```

只是 deterministic public-state summary。

可使用：

```text
public VP chips
money
buildings
production capability
goods
shipping engine
large-building public potential
city-space/endgame pressure
colonists
next-round position
```

禁止：

```text
secret VP
hidden deck
future RNG
```

建议输出：

```text
learner threat rank
strongest opponent relative seat
gap to strongest opponent
gap to second opponent
```

---

# 10. Feature Group R5 — Production Timing

候选：

```text
PRODUCTION_HANDOFF_RISK
PRODUCTION_WINDOW_URGENCY
```

HANDOFF_RISK：

```text
当前 Craftsman 对 learner vs opponents 的相对生产收益
+
下一轮 structural conversion control
```

不能编码：

```text
后手 = 坏
```

WINDOW_URGENCY：

```text
当前不生产是否可能错过一个有价值生产周期
```

可考虑：

```text
temporary monopoly
opponent activation threat
production role scarcity
goods supply pressure
```

---

# 11. Feature Group R6 — Goods Exit Safety

候选：

```text
GOODS_EXIT_SAFETY
```

基于：

```text
Trading House
cargo ships
Warehouse
Wharf
goods uniqueness
next-round structural position
```

规则必须正确：

```text
Warehouse 不能拒绝 mandatory Captain shipment
Wharf 不是“保存商品”
```

建议：

```text
per-good 或 luxury/general 分层
```

---

# 12. Feature Group R7 — Endgame Relational

候选：

```text
ENDGAME_LEADER_GAP
ENDGAME_TRIGGER_CONTROL
```

只用 public info。

TRIGGER_CONTROL 至少表达：

```text
12th city space pressure
colonist refill shortage pressure
VP chip depletion pressure
```

以及 learner 通过：

```text
Builder
Mayor
Captain
```

是否具有结构性影响结束时机的能力。

禁止预测未来 action。

---

# 13. Feature Group R8 — Economic Conversion

F5：

```text
D10 = OBS_MISSING_SIGNAL
```

因此必须专门设计。

禁止只造：

```text
ECONOMIC_SCORE
```

至少拆成：

```text
PRODUCTION_TO_TRADE_CONVERSION
PRODUCTION_TO_SHIP_CONVERSION
MONEY_TO_BUILDING_CONVERSION
```

可再考虑：

```text
STAFFED_CAPACITY_TO_GOODS_CONVERSION
```

这些 feature 描述：

```text
当前已有资产
→ 当前/近期合法兑现路径
```

不能使用未来 outcome。

---

# 14. Feature Admission Rules

任何 feature 必须：

```text
1. public-info safe
2. deterministic
3. replay-stable
4. seat-rotation safe
5. ruleset-consistent
6. bounded / normalized
7. no future-policy oracle
8. linked to F5 evidence
```

若违反任一：

```text
REJECTED
```

如果只是已有 raw field 的 alias，
且没有明显降低 relational inference burden：

```text
REJECTED
```

---

# 15. Feature Registry

建立：

```text
feature ID
name
group
dimension
normalization
source fields
public-info proof
rule assumptions
status
```

status：

```text
PROPOSED
ADMITTED
STRONG
WEAK
REJECTED
```

新增 scalar dimensions：

```text
hard recommendation <=64
preferred 16–40
```

超出必须 justify。

---

# 16. Frozen Dataset

优先复用 F5：

```text
6,763 unique divergence states
```

至少覆盖：

```text
5,890 mixed-table states
873 control states
```

以及：

```text
D0
StageF2
StageF4_1.325
StageF4_1.400
```

不需要重新运行整个 F5。

---

# 17. Dataset Split

必须按：

```text
game / seed cluster
```

切分。

禁止：

```text
decision-row random split
```

建议：

```text
train 60%
validation 20%
test 20%
```

必须保证：

```text
same game 不跨 split
same replay-prefix family 不跨 split
```

---

# 18. Leakage Rules

feature input 禁止：

```text
final rank
final VP
future role controller
future action
future RNG
hidden plantation order
opponent secret VP
```

未来结果只允许：

```text
label / evaluation target
```

---

# 19. Probe P1 — Relation Recovery

比较：

```text
V2 raw
vs
V2 + relational groups
```

预测：

```text
public strongest threat
role-beneficiary winner
next-round position
next-round role-control-risk class
```

至少使用：

```text
linear/logistic probe
small MLP probe
```

同一 probe family 中：

```text
v2 和 v3 capacity 尽量一致
```

---

# 20. Probe P2 — D0 Action Agreement

在 divergence states 上预测：

```text
D0 chosen role / action
```

比较：

```text
V2
V2+R1
V2+R2
...
V2+R8
V2+ALL
```

注意：

```text
D0 action != optimal ground truth
```

这里只用于：

```text
representation-readability proxy
```

---

# 21. Probe P3 — Better Branch

使用 F5 counterfactual states。

只有 paired continuation 差异达到预注册阈值时才建立：

```text
D0_BRANCH_BETTER
CANDIDATE_BRANCH_BETTER
```

否则：

```text
UNRESOLVED
```

UNRESOLVED：

```text
不进入 hard accuracy
```

阈值必须训练前写进 manifest，
禁止看结果后调整。

---

# 22. Probe P4 — Error Prediction

预测高频类别：

```text
D01
D02
D08
D09
D10
D11
```

比较：

```text
V2
vs
V2 + relational
```

目的：

```text
验证 relational features 是否真的编码 F5 taxonomy 所需关系
```

---

# 23. Probe Metrics

分类：

```text
accuracy
balanced accuracy
macro F1
AUROC where appropriate
```

回归：

```text
MAE
R²
```

必须报告：

```text
validation
held-out test
```

不能只报告 train。

---

# 24. Required Ablations

至少：

```text
V2
V2 + R1
V2 + R2
V2 + R3
V2 + R4
V2 + R5
V2 + R6
V2 + R7
V2 + R8
V2 + ALL
```

---

# 25. Group Admission Threshold

一个 group 至少在一个直接相关 held-out probe 达到：

```text
balanced accuracy + >=0.05
OR
macro F1 + >=0.05
OR
regression error relative reduction >=10%
```

且：

```text
public-info PASS
determinism PASS
replay PASS
```

才：

```text
ADMITTED
```

如果 >=2 个相关 probes 都有稳定 practical improvement：

```text
STRONG
```

提升不足：

```text
WEAK
```

泛化无改善或更差：

```text
REJECTED
```

---

# 26. D10 Economic Conversion Deep Dive

必须单独跑：

```text
V2 + trade conversion only
V2 + shipping conversion only
V2 + build conversion only
V2 + staffed-capacity conversion only（若实现）
V2 + all conversion features
```

回答：

> D10 的 missing signal 主要缺的是哪一类兑现关系？

---

# 27. Trade-Specific Priority

由于 F5 trading-income counterfactual 是少数 CI 明确排除 0 的信号，
特别检查：

```text
RELATIVE_TRADE_ADVANTAGE
PRODUCTION_TO_TRADE_CONVERSION
Trader ROLE_BENEFICIARY_GAP
Craftsman ROLE_BENEFICIARY_GAP
NEXT_ROUND_ROLE_CONTROL_RISK
```

在 trade-related probe 上是否有 practical improvement。

---

# 28. Redundancy Audit

对 admitted features 检查：

```text
correlation
near duplicate
constant / low variance
high collinearity
```

目标：

```text
最小有效 relational feature set
```

不是把所有 feature 全塞进去。

---

# 29. Seat Rotation Audit

必须验证：

```text
canonical seat rotation
→ feature semantics preserved
```

特别检查：

```text
strongest opponent relative index
next-round position
role beneficiary vector
threat rank/gap
```

不得绑定绝对 seat 0/1/2/3。

---

# 30. Public-Info Manifest

每个 feature 输出：

```text
source fields
visibility class
derivation
normalization
rule assumptions
```

local artifact：

```text
runs/strategy_diagnostics/stage_f6/public_info_manifest.json
```

---

# 31. Rules Audit

重点验证：

```text
Warehouse
Wharf
Office
Factory
Hacienda
Hospice
Governor
goods supply
Captain mandatory shipment
```

不得把旧规则误解重新编码成 relational feature。

---

# 32. Optional Representation Probe

如果无需大改代码，可读取 frozen hidden activations：

```text
D0
StageF2
StageF4
```

测试：

```text
threat rank
next-round position
role beneficiary
```

是否可线性读出。

如果代价高：

```text
跳过，不阻塞 F6
```

---

# 33. Model Capacity Decision

当前 policy：

```text
128-128 ReLU
```

F6 不改网络。

最终只能：

```text
KEEP 128-128 FOR FIRST V3 PPO ABLATION
TEST LARGER MLP LATER
TEST RELATIONAL ARCHITECTURE LATER
INSUFFICIENT EVIDENCE
```

如果简单 probe + relational features 已明显改善：

```text
优先保持 128-128
```

避免 observation + architecture 同时改。

---

# 34. Reward Decision

Stage F.6：

```text
KEEP terminal_rank only
```

禁止：

```text
reward production
reward trade
reward shipping
dense reward
auxiliary PPO loss
```

F5 证据还不足以把 reward 作为首要变量。

---

# 35. Curriculum Decision

继续：

```text
STOP CURRICULUM TUNING FOR NOW
```

不要在 F6 同时改 opponent share。

---

# 36. No PPO Yet

即使 probe 很好：

```text
F6 也不得启动 PPO
```

只输出：

```text
OBSERVATION_V3_READY_FOR_PPO_ABLATION
```

等待下一 Prompt。

---

# 37. GO / PARTIAL / NO-GO

最终必须：

```text
GO
PARTIAL
NO-GO
```

GO 建议至少：

```text
>=3 groups ADMITTED
>=1 group STRONG
held-out P1 明显优于 V2
P2 或 P3 至少一项 practical improvement
public-info PASS
seat rotation PASS
determinism PASS
replay PASS
```

PARTIAL：

```text
relation probes 明显改善
但 action / better-branch probes 没改善
```

NO-GO：

```text
没有 held-out improvement
或只 train split 有效
或 feature 存在 visibility / rule issue
```

---

# 38. Performance Overhead

测量：

```text
V2 encoding throughput
vs
V2 + relational prototype
```

报告：

```text
µs / decision
relative slowdown
```

建议未来 formal v3：

```text
overhead <=15%
```

超过：

```text
优化或删减 feature
```

---

# 39. Future PPO Ablation — Recommendation Only

如果 F6 = GO，
下一阶段建议：

```text
D0
├── V2-control PPO
└── V3 PPO
```

严格保持相同：

```text
starting checkpoint
reward
network
optimizer
training seeds
curriculum
steps
evaluation seeds
```

唯一变量：

```text
observation representation
```

F6 不执行。

---

# 40. Local Artifacts

建议：

```text
runs/strategy_diagnostics/stage_f6/
├── feature_registry.json
├── public_info_manifest.json
├── frozen_dataset/
├── splits/
├── probes/
├── ablations/
├── redundancy/
├── seat_rotation/
└── report_inputs/
```

全部 Git ignored。

---

# 41. Required Tests

至少：

```text
prototype builder does not modify Observation v2

R1–R8 feature calculations
feature registry
normalization bounds
NaN/Inf
determinism
replay stability
public-info dependency audit
seat-rotation invariance
rules semantics

clustered train/validation/test split
no game leakage
no replay-prefix leakage
no label leakage

probe runner
group ablation
held-out metrics
repeated split/bootstrap

D10 sub-ablation
trade-specific probe
feature redundancy

GO/PARTIAL/NO-GO logic

hidden-info audit
Git ignore
```

---

# 42. Full Validation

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
prototype feature replay consistency
seat-rotation consistency
dataset split validation
feature-computation benchmark
```

本阶段：

```text
NO NEW PPO CHECKPOINT
```

---

# 43. Final Report

默认：

```text
reports/24_STAGE_F6_OBSERVATION_V3_RELATIONAL_FEATURE_PROTOTYPE_REPORT.md
```

创建前：

```text
检查 reports max + 1
```

不得覆盖历史 report。

---

# 44. Required Report Structure

至少：

```text
Executive Decision

F5 Evidence Carried Forward

Feature Registry R1–R8

Public-Info Audit

Frozen Dataset / Splits

Probe P1 Relation Recovery

Probe P2 D0 Action Agreement

Probe P3 Better Branch

Probe P4 Error Prediction

D10 Economic Conversion Deep Dive

Trade-Specific Findings

Feature Group Ranking

Redundancy / Dimension Budget

Seat Rotation

Determinism / Replay

Performance Overhead

Observation v3 GO/PARTIAL/NO-GO

Model Recommendation

Reward Recommendation

Curriculum Recommendation

Next Experiment

Validation

Git Handoff
```

---

# 45. Required Final Decisions

## Observation

```text
GO
PARTIAL
NO-GO
```

## Model

```text
KEEP 128-128 FOR FIRST V3 PPO ABLATION
TEST LARGER MLP LATER
TEST RELATIONAL ARCHITECTURE LATER
INSUFFICIENT EVIDENCE
```

## Reward

```text
KEEP terminal_rank only
```

## Curriculum

```text
STOP CURRICULUM TUNING FOR NOW
```

---

# 46. Git Commit Strategy

建议：

```text
1. feat: add Observation v3 relational prototype
2. feat: add frozen-data probes and group ablation
3. test: validate Stage F6 public relational features
4. docs: record Stage F6 observation prototype report
```

普通 push：

```text
origin/feature/stage-f6-observation-v3-relational-prototype
```

禁止：

```text
merge
tag
force push
```

---

# 47. Final Response Format

```text
Branch:

Commits:

Push status:


STAGE F.6

PPO training:
NO

New checkpoint:
NO

Official Champion:
D0


FROZEN DATASET

Unique states:

Games:

Mixed states:

Control states:

Train:

Validation:

Test:

Leakage:
PASS / FAIL


FEATURE GROUPS

R1 Relative Advantage:
STRONG / ADMITTED / WEAK / REJECTED

R2 Next-Round Control:
...

R3 Role Beneficiary:
...

R4 Public Threat:
...

R5 Production Timing:
...

R6 Goods Exit Safety:
...

R7 Endgame Relational:
...

R8 Economic Conversion:
...


PROBE P1 — RELATION RECOVERY

V2:

V2 + ALL:

Improvement:


PROBE P2 — D0 ACTION AGREEMENT

V2:

V2 + ALL:

Improvement:


PROBE P3 — BETTER BRANCH

Eligible states:

V2:

V2 + ALL:

Improvement:


PROBE P4 — ERROR PREDICTION

D01:

D02:

D08:

D09:

D10:

D11:


D10 ECONOMIC CONVERSION

Trade:

Shipping:

Build:

Staffed capacity:

Combined:


TRADE-SPECIFIC FINDING:

...


FINAL V3 FEATURE SET

Dimensions added:

Features:


PUBLIC INFO AUDIT:
PASS / FAIL

SEAT ROTATION:
PASS / FAIL

DETERMINISM:
PASS / FAIL

REPLAY:
PASS / FAIL


PERFORMANCE

V2 encoding:

V2 + relational:

Overhead:


OBSERVATION V3 DECISION

GO / PARTIAL / NO-GO


MODEL RECOMMENDATION

KEEP 128-128 FOR FIRST V3 PPO ABLATION
/
TEST LARGER MLP LATER
/
TEST RELATIONAL ARCHITECTURE LATER
/
INSUFFICIENT EVIDENCE


REWARD RECOMMENDATION

KEEP terminal_rank only


CURRICULUM RECOMMENDATION

STOP CURRICULUM TUNING FOR NOW


NEXT EXPERIMENT RECOMMENDATION:


VALIDATION

pytest:

Ruff:

mypy:

compileall:

Random rollout:

Replay:

Feature replay:

Seat rotation:

Split validation:

Benchmark:


Prompt:
prompts/21_STAGE_F6_OBSERVATION_V3_RELATIONAL_FEATURE_PROTOTYPE_AND_FROZEN_PROBE_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F6_OBSERVATION_V3_RELATIONAL_FEATURE_PROTOTYPE_REPORT.md

Official Champion:
D0
```

---

# 48. Final Principle

Stage F.6 不验证：

```text
“更多 feature 会不会更强”
```

而是验证：

> **Observation v2 的公开信息大部分已经存在，但 mixed-table 需要的关系推理是否太难，导致 PPO 无法稳定读出。**

只有 frozen-data held-out probes 证明：

```text
relational features 真正降低 representation burden
```

才进入下一阶段 PPO。

如果 GO：

```text
下一阶段从 D0 同起点
terminal_rank 不变
128-128 不变
curriculum 不变
training seeds 不变
只比较 V2 vs V3
```

这样才能真正判断：

```text
Observation v3 本身有没有价值。
```
