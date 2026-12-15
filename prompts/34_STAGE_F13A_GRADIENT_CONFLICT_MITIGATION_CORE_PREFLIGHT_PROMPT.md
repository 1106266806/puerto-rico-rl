# 34_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_PROMPT.md

# Stage F.13A — Gradient Conflict Mitigation Core Preflight
## ~1 Hour Bounded Diagnostic / Design Slice
## NO PPO TRAINING / NO OPTIMIZER STEP / NO NEW TRAINED CHECKPOINT

---

# 0. Purpose

这是原 Stage F13 的第一段，目标是控制在约 45–75 分钟墙钟时间内完成。

执行：

```text
Stage F13A — G1 CORE PREFLIGHT
```

本阶段只回答：

> G1_ASYMMETRIC_TRUNK_CONFLICT_PROJECTION 在数学、参数分区、frozen gradient、性能和 no-update contract 上是否成立，值得继续进入 F13B 完整设计？

本阶段不完成完整 F13 mitigation design，也不授权 PPO。

---

# 1. Hard Scope

允许：

```text
读取 F12/F11 artifacts
冻结 checkpoint inference
frozen backward
gradient decomposition
gradient projection
小规模性能 benchmark
unit tests
no-update proof
中间报告
```

禁止：

```text
PPO training
optimizer.step()
parameter update
new trained checkpoint
reward change
network change
curriculum change
opponent change
observation change
PCA refit
正式 holdout 设计扩展
大规模新 evaluation
```

---

# 2. Inputs

必须读取：

```text
AGENTS.md

reports/35_STAGE_F11_COMPACT_RELATIONAL_CONTROLLED_PPO_ABLATION_EXECUTION_REPORT.md
reports/36_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_REPORT.md

prompts/33_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_PROMPT.md
prompts/34_STAGE_F13_GRADIENT_CONFLICT_MITIGATION_DESIGN_PROMPT.md
```

复用：

```text
runs/ppo_baseline/stage_f11_compact_ablation/
runs/strategy_diagnostics/stage_f12/
```

不得重新跑 F11/F12 大型实验。

---

# 3. Formal Status

始终：

```text
Official Champion = D0
Formal Observation Baseline = V2
Primary research candidate = C11
C9 = diagnostic reference only
```

---

# 4. G1 Definition

唯一 mitigation：

```text
G1_ASYMMETRIC_TRUNK_CONFLICT_PROJECTION
```

对 shared trunk：

```text
g_c = CONTROL_RETENTION_SET gradient
g_m = MIXED_SET gradient
g_o = OTHER_SET gradient
```

若：

```text
dot(g_m, g_c) >= 0
```

则：

```text
g_m_projected = g_m
```

若：

```text
dot(g_m, g_c) < 0
```

则：

```text
g_m_projected
=
g_m
-
dot(g_m, g_c)
/
(||g_c||^2 + 1e-12)
*
g_c
```

最终 trunk gradient 必须保持 vanilla 样本权重：

```text
g_final =
(n_c*g_c + n_m*g_m_projected + n_o*g_o) / N
```

Policy head 与 value head：

```text
完全使用 vanilla PPO aggregate gradient
```

---

# 5. Time-Bounded Worklist

F13A 只执行以下 7 项。

## A1. Bucket Mapping Audit

从正式 F4/F10 curriculum contract 确认：

```text
CONTROL_RETENTION_SET
MIXED_SET
OTHER_SET
```

输出 mapping table。

禁止猜测。

若无法稳定映射：

```text
F13A_BLOCKED_BUCKET_MAPPING
```

立即停止，不继续做后续复杂设计。

---

## A2. Parameter Partition

自动列出并验证：

```text
shared trunk parameters
policy head parameters
value head parameters
```

要求：

```text
mutually exclusive
complete coverage
PCA constants excluded
optimizer buffers excluded
```

失败：

```text
F13A_BLOCKED_PARAMETER_PARTITION
```

---

## A3. Projection Unit Tests

至少验证：

```text
conflicting vectors -> projected dot approximately 0
aligned vectors -> unchanged
zero/near-zero control gradient -> finite safe behavior
sample weighting preserved
policy/value head gradients unchanged
```

tolerance 必须固定并报告。

---

## A4. Frozen Milestone Gradient Probe

仅 C11：

```text
1.325M
1.350M
1.375M
1.400M
```

复用 F12 frozen control/mixed diagnostic batches。

每个 milestone 报告：

```text
cosine before
dot before
cosine after
dot after
projection norm
distortion ratio
mixed retention ratio
```

不要重新生成大型 state bundles。

---

## A5. No-Conflict Identity

至少找到/构造一个：

```text
dot(g_m, g_c) >= 0
```

的 frozen/synthetic batch。

要求：

```text
G1 final trunk gradient == vanilla final trunk gradient
```

在 numerical tolerance 内。

---

## A6. Small Performance Benchmark

只做小基准，不做完整 profiling campaign。

比较：

```text
vanilla C11 backward/update-prep
vs
G1 decomposed backward + projection
```

建议：

```text
warmup >= 5
reps >= 5
actual or equivalent PPO batch size
```

Gate：

```text
median ratio <= 2.0x
```

若 >2.0x：

```text
F13A_PERF_BLOCKED
```

---

## A7. No-Update Proof

必须证明：

```text
optimizer.step calls = 0
parameter digest before == after
checkpoint count unchanged
no new trained .pt
```

输出：

```text
NO_UPDATE_PROOF = PASS
```

---

# 6. Explicitly Deferred to F13B

F13A 不做：

```text
完整 optimizer integration design
完整 gradient clipping integration contract
future F14 seed namespace design
future formal H1–H13 design
V2 reuse-vs-rerun final decision
完整 mitigation success gate
完整 rejected-alternatives matrix
大规模 performance benchmark
新 PPO smoke
任何 PPO training
```

这些只有 F13A PASS 后才进入 F13B。

---

# 7. F13A Decision Gate

最终只允许：

```text
F13A_CORE_PREFLIGHT_PASS
F13A_CORE_PREFLIGHT_BLOCKED
```

PASS 要求：

```text
bucket mapping PASS
parameter partition PASS
projection math PASS
conflict orthogonalization PASS
no-conflict identity PASS
finite gradients PASS
median performance <=2.0x
NO_UPDATE_PROOF PASS
```

---

# 8. If PASS

下一阶段：

```text
F13B_MITIGATION_EXECUTION_CONTRACT_DESIGN
```

F13B 才补：

```text
optimizer integration
clipping order
full future arms
paired seed plan
control/mixed evaluation gates
formal holdout
future F14 execution authorization design
```

---

# 9. If BLOCKED

只报告 blocker。

不要：

```text
自动修改方法
改成 symmetric PCGrad
改 curriculum
改 network
直接训练
```

---

# 10. Validation

至少：

```bash
python -m pytest -q tests/training/test_stage_f13a_core_preflight.py
ruff check <F13A changed files>
python -m compileall -q <F13A changed files or relevant modules>
python -m mypy <F13A relevant source files>
```

若时间允许再跑：

```text
full pytest
```

但 F13A 的 1h 时间预算优先保证：

```text
核心 preflight 正确完成
```

如果 full pytest 超时：

```text
记录为 DEFERRED_TO_F13B
```

不得把未执行写成 PASS。

---

# 11. Artifacts

建议：

```text
runs/strategy_diagnostics/stage_f13a/
├── mapping/
├── partition/
├── projection/
├── milestone_gradients/
├── performance/
└── no_update_proof/
```

全部 ignored/local。

---

# 12. Report

创建：

```text
reports/<max+1>_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_REPORT.md
```

预计：

```text
reports/37_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_REPORT.md
```

必须实际扫描 max+1。

---

# 13. Required Report Structure

```text
Executive Decision
F12 Carry-Forward
Bucket Mapping
Parameter Partition
Projection Math
Milestone Frozen Gradient Results
No-Conflict Identity
Gradient Distortion
Mixed-Signal Retention
Performance Mini-Benchmark
No-Update Proof
Deferred Items
Validation
Next Experiment
Git Handoff
```

---

# 14. Git

建议 branch：

```text
design/stage-f13a-gradient-conflict-core-preflight
```

建议 commits：

```text
1. feat: add F13A gradient projection core preflight
2. test: validate F13A projection invariants
3. docs: record F13A core preflight report
```

普通 push 一次。

失败则：

```text
记录
保留 commits
不 force push
不无限重试
```

---

# 15. Final Response Format

```text
Branch:
Commits:
Push status:

STAGE F13A

Mode:
CORE PREFLIGHT ONLY

PPO training:
NO

Optimizer step:
NO

New trained checkpoint:
NO

Champion:
D0

Formal Observation Baseline:
V2


BUCKET MAPPING

CONTROL:
...

MIXED:
...

OTHER:
...

Gate:
PASS / FAIL


PARAMETER PARTITION

Shared trunk:
PASS / FAIL

Policy head:
PASS / FAIL

Value head:
PASS / FAIL

Coverage:
PASS / FAIL


PROJECTION

1.325M:
cos before:
cos after:
distortion:
mixed retention:

1.350M:
...

1.375M:
...

1.400M:
...


NO-CONFLICT IDENTITY

PASS / FAIL


PERFORMANCE

Vanilla median:

G1 median:

Ratio:

Gate:
PASS / FAIL


NO_UPDATE_PROOF

PASS / FAIL


DEFERRED TO F13B

Optimizer integration:
YES

Clipping-order contract:
YES

Future F14 arms:
YES

Formal holdout design:
YES

V2 reuse/rerun decision:
YES


FINAL DECISION

F13A_CORE_PREFLIGHT_PASS
/
F13A_CORE_PREFLIGHT_BLOCKED


NEXT EXPERIMENT

If PASS:
F13B_MITIGATION_EXECUTION_CONTRACT_DESIGN

If BLOCKED:
REPORT BLOCKER ONLY


Prompt:
prompts/34_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_PROMPT.md

Report:
reports/<actual_next_number>_STAGE_F13A_GRADIENT_CONFLICT_MITIGATION_CORE_PREFLIGHT_REPORT.md
```

---

# Final Principle

F13A 是一个严格控制时长的核心切片。

目标不是完成整个 F13，而是先确认：

```text
这个 projection 方法
数学上对不对
参数作用范围对不对
在真实 C11 frozen gradients 上有没有按预期工作
性能是否可接受
有没有偷偷更新参数
```

如果这些最基础的东西都 PASS，再花后续时间做 F13B 完整 execution contract。

如果任何核心项 FAIL，就尽早停止，避免今天继续消耗时间。

本阶段始终：

```text
Official Champion = D0
Formal Observation Baseline = V2
```
