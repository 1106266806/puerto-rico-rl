# 30_STAGE_F9_RULES_INTEGRITY_AUDIT_PROMPT.md

# Stage F.9 — Rules Integrity Audit
## Official Puerto Rico Basic Game Rule Verification
## Hospice / University × Captain Shipping × Craftsman Production Timing
## NO PPO TRAINING / NO OPTIMIZER UPDATE / NO CHECKPOINT / NO PROMOTION

---

## 0. Mission

执行：

```text
Stage F.9 — C1_RULES_INTEGRITY_AUDIT
```

这是 F8.3 明确路由出的唯一下一实验。

当前正式状态：

```text
Official Champion = D0 @ global 1.3M
Formal PPO Observation Baseline = V2
Rejected V3 = research artifact only
Compact strong-positive frozen candidates:
- C11_GROUPWISE_COMPACT_FULL_RANK
- C9_R3_PCA_COMPACT
```

F8.3 已确认：

```text
COMPACT_FROZEN_STRONG_POSITIVE
```

但任何未来 PPO 仍被以下硬门禁阻断：

```text
RULES_INTEGRITY_AUDIT = PENDING
```

本阶段唯一目标：

> 确认当前模拟器对 Puerto Rico 官方基础版规则的实现，在三个高风险规则簇上完全正确；如果错误，精确评估错误影响范围，并在修复后重新定义哪些历史训练结果仍可使用。

---

## 1. Hard Scope Boundary

本阶段：

```text
PPO training = NO
PPO smoke = NO
optimizer update = NO
new checkpoint = NO
promotion = NO
reward change = NO
network change = NO
curriculum change = NO
observation redesign = NO
```

允许：

```text
rule code inspection
unit/integration tests
micro-scenario tests
replay validation
bug fix if rule mismatch is proven
documentation
impact analysis
```

若发现 bug：

```text
允许修复规则实现
但禁止随后自动开始 PPO
```

---

## 2. Authoritative Rule Source

最终裁决必须使用：

```text
Rio Grande Games
Puerto Rico
Official Basic Game Rules PDF
```

规则范围：

```text
official Rio Grande Basic Game
fixed 4-player environment
no expansions
no house rules
```

禁止以论坛、二手规则摘要或玩家习惯作为最终裁决。辅助来源可以看，但必须回到官方 PDF 原文。

---

# Part A — Hospice / University

## 3. Hospice

必须精确核验：

```text
Hospice must already be occupied/staffed before triggering.
```

当拥有者在 Settler 阶段放置正常的：

```text
plantation
or quarry
```

若 Hospice 已 staffed，则可以拿 1 colonist 直接放到刚获得的正常 tile 上。

必须确认：

```text
privilege optionality
plantation legality
quarry legality
colonist source/fallback
```

### Hacienda interaction

硬测试：

```text
Hacienda extra facedown plantation
must NOT receive a Hospice colonist.
```

即：

```text
normal chosen Settler tile → Hospice may apply
Hacienda extra facedown tile → Hospice must not apply
```

### Hospice micro-tests

至少：

```text
H1 staffed Hospice + normal plantation → privilege available
H2 unstaffed Hospice + normal plantation → unavailable
H3 staffed Hospice + quarry → privilege available
H4 staffed Hospice + Hacienda extra tile → NO colonist on extra tile
H5 colonist source fallback follows official rule
H6 no available colonist source → no colonist
```

---

## 4. University

必须精确核验：

```text
University must already be occupied/staffed before its effect can trigger.
```

当拥有者建造建筑后：

```text
may place exactly 1 colonist directly on the newly built building
```

必须验证：

```text
multi-circle production building still gets exactly 1 colonist
```

### Self-activation hard case

```text
player builds University while no staffed University existed before build
```

预期：

```text
newly built University cannot use its own effect to staff itself
```

### University micro-tests

至少：

```text
U1 staffed University + build building → 1 colonist available
U2 unstaffed University + build → no privilege
U3 staffed University + multi-circle building → exactly 1 colonist
U4 build University itself while previously unstaffed → cannot self-activate
U5 colonist source/fallback follows official rule
```

---

# Part B — Captain Multiple Empty Ships

## 5. Core Principle

必须直接对照官方 Captain shipping rule 原文。

审计目标不是证明旧实现“看起来合理”，而是确定完整 legal-action set。

需要验证的规则解释：

```text
For a chosen good type, the player must select a legal ship that maximizes the actual number of goods shipped, leaving none behind if possible.
```

不要把它简化成：

```text
always choose the largest empty ship
```

除非官方原文明文如此要求。

---

## 6. Canonical Mandatory Case

必须建立精确测试：

```text
empty ships = 5 / 6 / 7
player has 6 corn
```

预期 legal-action set：

```text
ship 5 = illegal
ship 6 = legal
ship 7 = legal
```

原因：

```text
actual_shipped(5) = 5
actual_shipped(6) = 6
actual_shipped(7) = 6
max = 6
```

所以：

```text
legal = {6, 7}
```

必须测试“完整 legal set”，不是只测试某一个动作能否执行。

---

## 7. Additional Captain Cases

至少：

```text
C1: 6 goods + empty 5/7 → only 7 legal
C2: 4 goods + empty 5/7 → both 5 and 7 legal
C3: 8 goods + empty 5/7 → only 7 legal
C4: 6 goods + empty 6/7 → both 6 and 7 legal
```

并继续回归：

```text
mandatory shipping: if a legal shipment exists, PASS is illegal
```

同时审计：

```text
one good type per ship
same good type cannot occupy multiple ships if official rule forbids it
existing commodity ship handling
ship-capacity updates after shipment
```

---

# Part C — Craftsman Production Timing

## 8. Normal Production Sequence

必须对照官方原文确认整个 Craftsman sequence。

核心硬门禁：

```text
all players complete normal production first
THEN Craftsman privilege resolves
```

禁止实现成：

```text
Craftsman normal production
→ immediately receives bonus good
→ other players produce afterward
```

---

## 9. Supply Semantics

Craftsman 的额外 good 必须在 privilege resolution 时仍存在于 goods supply。

不得：

```text
reserve bonus before other players produce
create a barrel from nowhere
ignore later players exhausting supply
```

还必须核验：

```text
which bonus-good types are eligible
whether privilege is optional
whether the good must be a type Craftsman actually produced
```

最终以官方 PDF 为准，不以旧代码反推规则。

---

## 10. Craftsman Micro-Tests

至少：

```text
P1 Craftsman produced corn; later normal production exhausts corn supply → no bonus corn
P2 Craftsman produced indigo; indigo remains after all normal production → bonus indigo legal
P3 multiple produced types; only one remains in supply → only that remaining eligible type legal
P4 Craftsman's own normal production consumes last barrel → no bonus of that type
P5 later players change remaining supply → final bonus legal set reflects post-production supply
```

---

# Part D — Official Rule Evidence Ledger

## 11. Quote Ledger

对每个 audited rule 建立：

| Rule | Official PDF page | Short exact quote | Interpretation | Current behavior | Result |
|---|---:|---|---|---|---|

只引用短句，不大段复制。

如果官方 PDF 与当前假设冲突：

```text
official PDF wins
```

---

# Part E — Code Mapping

## 12. Locate Implementation

必须定位并记录：

```text
Hospice implementation
University implementation
Hacienda interaction
Captain legal ship selection
Craftsman production order
Craftsman privilege resolution
```

每项记录：

```text
file
class/function
line range
```

不能因为现有 tests PASS 就默认规则正确；现有 tests 也可能编码了同一个错误假设。

---

# Part F — Formal Rule Matrix

## 13. Matrix

至少生成：

| Rule case | Official expected | Current implementation | Existing test | New regression test | Result |
|---|---|---|---|---|---|

覆盖全部 H/U/C/P cases。

---

# Part G — Bug Classification

## 14. If No Bug

如果全部正确：

```text
RULES_INTEGRITY_PASS
NO_RULE_DEFECT_FOUND
```

不要修改生产代码。

---

## 15. If Bug Found

每个 bug 分类：

```text
R0 cosmetic/unreachable
R1 rare edge case
R2 meaningful strategic edge
R3 frequent strategic rule
R4 core transition corruption
```

必须评估：

```text
trigger frequency
affected phase/role
legal-action impact
state-transition impact
trajectory/reward impact
replay impact
historical PPO exposure
```

---

# Part H — Historical Training Impact

## 16. Do Not Declare Everything Invalid Automatically

若发现规则 bug，必须区分：

```text
Infrastructure validity
Policy/checkpoint validity
Historical evaluation validity
```

通常仍可保留的可能包括：

```text
PPO framework
checkpoint/recovery system
replay framework
evaluation tooling
diagnostic tooling
observation research methodology
Git/history
```

真正可能受损的是：

```text
checkpoint strength claims
battle results
promotion decisions
learned policy preferences
self-play ecology conclusions
```

---

## 17. Training Impact Tier

输出：

```text
TRAINING_IMPACT_NONE
TRAINING_IMPACT_LOW
TRAINING_IMPACT_MEDIUM
TRAINING_IMPACT_HIGH
TRAINING_IMPACT_CRITICAL
```

---

## 18. Historical Trigger Scan

如果 bug 存在，尽可能扫描已有：

```text
replays
battle reports
F5/F6/F7 diagnostic states
rollout traces
```

统计：

```text
bug opportunity count
actual trigger count
games affected
decisions affected
role/phase distribution
ecologies affected
```

NO TRAINING。

---

## 19. Counterfactual Rule Impact Sample

如果可重放，选择：

```text
>=50 bug-relevant historical states
```

比较：

```text
old legal set / transition
correct legal set / transition
immediate state difference
downstream deterministic divergence if feasible
```

---

# Part I — Fix Policy

## 20. Fix Only Proven Rule Defects

若发现 bug，只修：

```text
proven rule mismatch
```

禁止顺手：

```text
refactor unrelated code
change bots
change RL
change observations
change reward
```

---

## 21. Rule Versioning

如果规则修复发生，必须考虑：

```text
simulator/rule version bump or explicit compatibility note
```

不能静默改变 environment dynamics。

---

## 22. Replay Compatibility

明确判断：

```text
old replay still loads?
old replay reproduces under corrected engine?
old replay intentionally incompatible?
```

若有 breaking change，必须报告。

---

# Part J — Tests

## 23. Required Rule Tests

至少新增/确认：

```text
Hospice >= 6 focused cases
University >= 5 focused cases
Captain >= 8 focused cases
Craftsman >= 5 focused cases
```

Captain 必须包含：

```text
5/6/7 empty + 6 corn → exact legal ships {6,7}
```

---

## 24. Full Regression Validation

至少：

```bash
python -m pytest -q
ruff check src tests scripts validation
python -m compileall -q src scripts tests validation
```

Targeted mypy：

```text
PASS
```

再跑：

```text
RandomBot 1000 games
cross-process replay
deterministic replay
replay schema validation
rule-specific micro-scenarios
```

---

# Part K — Final Rule Gate

## 25. Final Decision

只能三选一：

```text
RULES_INTEGRITY_PASS
RULES_INTEGRITY_FAIL_FIXED
RULES_INTEGRITY_FAIL_UNRESOLVED
```

### PASS

三簇原本全部正确。

### FAIL_FIXED

发现错误并已修复，所有 rule-specific + full validation PASS。

### FAIL_UNRESOLVED

存在未安全解决或官方规则仍不确定的问题。

---

# Part L — Future PPO Eligibility

## 26. If PASS

```text
PPO_RULE_GATE = CLEARED
```

下一步可以设计：

```text
Compact Relational Controlled PPO Ablation
```

但本 Prompt 不执行 PPO。

---

## 27. If FAIL_FIXED

即使修复成功：

```text
DO NOT START PPO
```

必须先根据 impact tier 决定：

```text
re-evaluate D0?
re-certify V2?
retrain baseline?
restart from earlier checkpoint?
```

---

## 28. High/Critical Impact Rule

若：

```text
TRAINING_IMPACT_HIGH
or
TRAINING_IMPACT_CRITICAL
```

下一实验必须：

```text
RULE_FIX_IMPACT_AND_BASELINE_RECERTIFICATION
```

禁止直接 compact PPO。

---

# Part M — Git

## 29. Branch

从 F8.3 最新安全 commit 创建：

```text
audit/stage-f9-rules-integrity
```

禁止：

```text
merge
tag
force push
reset/rebase
删除历史 Prompt
```

---

## 30. Commit Strategy

若无代码修复：

```text
1. test: add rules integrity regression coverage
2. docs: record Stage F9 rules integrity audit
```

若有规则修复：

```text
1. test: reproduce official-rule mismatches
2. fix: correct Puerto Rico rule implementation
3. test: validate corrected rule transitions and replays
4. docs: record Stage F9 rules integrity audit
```

普通 push：

```text
origin/audit/stage-f9-rules-integrity
```

失败：

```text
记录一次
保留本地 commits
不要 force push
不要无限重试
```

---

# Part N — Report

## 31. Final Report

创建：

```text
reports/<max+1>_STAGE_F9_RULES_INTEGRITY_AUDIT_REPORT.md
```

预计：

```text
reports/33_STAGE_F9_RULES_INTEGRITY_AUDIT_REPORT.md
```

但必须实际扫描 reports max+1。

报告至少包含：

```text
Executive Decision
Official Rule Sources
Hospice Audit
University Audit
Hacienda/Hospice Interaction
Captain Shipping Rule
Captain 5/6/7 + 6 Corn Case
Captain Legal-Action Matrix
Craftsman Production Timing
Craftsman Privilege Supply Semantics
Rule-to-Code Mapping
Existing-Test Audit
New Regression Tests
Bug Findings
Bug Severity
Historical Trigger Frequency
Historical Training Impact
Replay Compatibility
Fixes Applied
Validation
PPO Rule Gate
Next Experiment
Git Handoff
```

---

# Final Response Format

```text
Branch:
Commits:
Push status:

STAGE F.9 — RULES INTEGRITY

PPO training:
NO

Optimizer update:
NO

New checkpoint:
NO

Official Champion:
D0

Formal PPO Observation Baseline:
V2


HOSPICE

Occupied requirement:
PASS / FAIL

Plantation:
PASS / FAIL

Quarry:
PASS / FAIL

Hacienda extra tile:
PASS / FAIL

Colonist source/fallback:
PASS / FAIL


UNIVERSITY

Occupied requirement:
PASS / FAIL

Exactly one colonist:
PASS / FAIL

Multi-circle building:
PASS / FAIL

Self-activation:
PASS / FAIL

Colonist source/fallback:
PASS / FAIL


CAPTAIN

5/6/7 + 6 corn:
Expected legal = {6,7}
Actual legal =
Result:
PASS / FAIL

6 goods + 5/7:
PASS / FAIL

4 goods + 5/7:
PASS / FAIL

8 goods + 5/7:
PASS / FAIL

Existing-good ship constraint:
PASS / FAIL

Mandatory shipping:
PASS / FAIL


CRAFTSMAN

All normal production first:
PASS / FAIL

Privilege resolved last:
PASS / FAIL

Supply exhaustion respected:
PASS / FAIL

Bonus type legality:
PASS / FAIL

Optionality:
PASS / FAIL


RULE BUGS

Count:

Bug 1:
Severity:
Trigger:
Impact:


HISTORICAL IMPACT

Affected games:
Affected decisions:
Affected roles/phases:

TRAINING IMPACT:
NONE / LOW / MEDIUM / HIGH / CRITICAL


FIX

Code changed:
YES / NO

Rule version changed:
YES / NO

Replay compatibility:
PASS / MIGRATION / BREAKING


RULES INTEGRITY GATE

RULES_INTEGRITY_PASS
/
RULES_INTEGRITY_FAIL_FIXED
/
RULES_INTEGRITY_FAIL_UNRESOLVED


PPO RULE GATE

CLEARED
/
BLOCKED


NEXT EXPERIMENT

If PASS:
COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_DESIGN

If FAIL_FIXED + LOW/MEDIUM:
RULE_FIX_RECERTIFICATION

If FAIL_FIXED + HIGH/CRITICAL:
BASELINE_RETRAIN_OR_RECERTIFICATION

If unresolved:
RULE_CLARIFICATION_ONLY


VALIDATION

pytest:
Ruff:
mypy:
compileall:
Random rollout:
Cross-process replay:
Deterministic replay:
Rule micro-tests:


Prompt:
prompts/30_STAGE_F9_RULES_INTEGRITY_AUDIT_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F9_RULES_INTEGRITY_AUDIT_REPORT.md
```

---

# Final Principle

F8.3 已经给出：

```text
COMPACT_FROZEN_STRONG_POSITIVE
```

但这只意味着：

```text
compact relational representation
值得未来做 controlled PPO ablation
```

它不意味着现在就该训练。

当前最高优先级：

> 确认训练环境本身严格符合官方 Puerto Rico 基础版规则。

如果规则正确：

```text
继续 compact PPO 设计
```

如果规则错误：

```text
先修规则
再评估历史 checkpoint 是否仍可作为 parent
```

绝不能因为担心“之前训练白做了”而跳过规则审计。

基础规则正确性优先于任何模型进展。
