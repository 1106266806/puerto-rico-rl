# Puerto Rico — PPO Baseline Development Prompt

> 用途：在 Puerto Rico 4 人 Basic Game 环境完成 Round 3 独立验收、且无 P0/P1 的前提下，开发并验证第一阶段强化学习基线。
>
> 本阶段不是训练最终强 AI，也不是开始 serious self-play。
>
> 本阶段唯一核心目标：
>
> **证明当前 RL 环境可以稳定训练，并让一个 Shared PPO 策略在固定评测协议下明显强于 RandomBot。**

---

## 一、当前前提

最近一次独立 Acceptance Round 3：

```text
FINAL VERDICT: CONDITIONAL PASS
RL READINESS: READY AFTER MINOR FIXES
Score: 89 / 100
P0: 0
P1: 0
```

当前已验证：

- 标准 4 人 Basic Game core；
- deterministic replay；
- hidden-information boundary；
- action schema v3；
- observation schema v2；
- canonical seat rotation；
- fixed policy observation contract；
- Mayor / Captain storage bounded composite actions；
- legal action mask；
- headless env / vector wrapper；
- RandomBot / HeuristicBot；
- API / Vite proxy；
- 1000 局随机完整游戏；
- 跨进程 replay；
- 无已知 P0/P1。

允许：

```text
受控 PPO / MAPPO 原型
```

暂不建议：

```text
serious self-play
历史策略池
League
真人强度验收
```

本阶段只做 PPO baseline。

---

## 二、开始前必须读取

先阅读：

```text
AGENTS.md
README.md

reports/ 中最新：
- ACCEPTANCE_REPORT_ROUND3
- ROUND2_REMEDIATION_REPORT
- OPTIONALITY_AUDIT_REPORT

docs/product-spec.md
docs/architecture.md
docs/rl-interface.md
docs/action-model.md
docs/test-matrix.md
docs/decisions.md
```

如果文件已按 `AGENTS.md` 编号归档，使用最新语义匹配文件，不依赖根目录旧文件名。

然后执行：

```bash
git status
git branch --show-current
git rev-parse HEAD
git log -3 --oneline --decorate
```

记录：

- branch；
- commit；
- dirty tree；
- action schema；
- observation schema；
- Python / PyTorch；
- CPU / GPU；
- CUDA availability。

不要覆盖用户已有未提交修改。

---

## 三、分支

建议为本阶段创建：

```text
feature/ppo-baseline
```

不要直接在 `main` 上实验训练代码。

不要自动 merge main，除非用户明确要求。

---

## 四、本阶段范围

### 必须实现

```text
Shared PPO
MLP Actor-Critic
legal action masking
GAE
vectorized rollout
rollout buffer
checkpoint / resume
evaluation
fixed-seed tournament
metrics logging
reproducibility
RL throughput benchmark
```

### 暂时不要实现

```text
serious self-play
historical policy pool
league / Elo
MAPPO 多网络体系
Transformer
MCTS
MuZero
RNN / LSTM
population based training
复杂 curriculum
大规模 reward shaping
distributed Ray training
browser-driven training
HTTP-driven env stepping
```

如果现有架构已有相关接口，可以复用，但不要扩大本阶段范围。

---

## 五、训练形式：Shared PPO

第一版使用一个共享 Actor-Critic：

```text
4 个 seat
   ↓
同一套 policy/value 网络参数
```

原因：

- 玩家规则对称；
- policy observation 已 canonicalize 当前 agent 到相对 seat 0；
- 减少参数量；
- 提高样本效率；
- 更适合作为第一版正确性基线。

不要为 4 个 seat 建 4 个独立 PPO 网络。

---

## 六、训练对手

本阶段：

```text
1 × PPO
3 × RandomBot
```

PPO seat 必须均衡轮换：

```text
game 0 -> seat 0
game 1 -> seat 1
game 2 -> seat 2
game 3 -> seat 3
repeat
```

或使用统计上严格均衡的随机 seat 分配。

必须记录 seat-conditioned evaluation。

本阶段禁止把四个玩家全部替换成当前 PPO policy。

---

## 七、网络结构

第一版优先：

```text
PolicyObservation
        ↓
fixed feature encoder
        ↓
MLP trunk
      /     \
Policy      Value
Head        Head
```

建议起点：

```text
2–4 hidden layers
256–512 hidden width
ReLU / GELU / SiLU
```

不要使用 Transformer。

目标优先级：

```text
稳定 > 易调试 > 吞吐 > 模型复杂度
```

---

## 八、Observation Encoder

必须使用正式 observation schema v2。

如果 policy observation 是固定 `dict[str, np.ndarray]`，可以按 `ObservationSpec` 固定顺序 flatten / concatenate 成 MLP 输入。

建议提供：

```python
encode_policy_observation(obs) -> np.ndarray
```

要求：

- 字段顺序显式；
- shape 固定；
- dtype 固定；
- 不依赖动态 dict key；
- 不包含 hidden deck；
- 不包含 opponent exact secret VP；
- 不包含 omniscient/debug 字段。

训练启动时必须验证：

```text
action_schema_version == expected
observation_schema_version == expected
ruleset_version == expected
```

版本不匹配：

```text
hard fail
```

不得 silent fallback。

---

## 九、Action Mask

Action mask 必须在 policy logits 层生效。

禁止：

```text
先采样非法 action
→ engine reject
→ 重采样
```

正确流程：

```text
policy logits
+
legal mask
↓
illegal logits = -inf / sufficiently negative
↓
masked categorical
↓
sample / argmax
```

训练采样、evaluation、log_prob、entropy、PPO ratio 必须使用同一 masked distribution 语义。

如果出现：

```text
all-false mask
```

必须 hard fail，并记录：

```text
seed
replay id
observation
decision
mask
```

不能自动 pass。

---

## 十、Mayor / Storage Micro Actions

action schema v3 已包含 bounded Mayor allocation / Captain storage composite action domain。

Trainer 必须把这些 micro actions 当作正常 RL step。

不要在 trainer 中重写 Mayor / Captain 规则。

Trainer 只处理：

```text
observation
mask
action
reward
terminal
```

Core 保持唯一规则事实源。

---

## 十一、Reward

第一阶段不要做复杂 shaping。

优先支持已有 terminal rewards：

```text
winner_only
terminal_rank
terminal_score_margin
```

建议至少可配置比较：

```text
terminal_rank
terminal_score_margin
```

`winner_only` 可作为第三对照。

默认可先使用：

```text
terminal_rank
```

或根据现有接口最自然的实现选择 `terminal_score_margin`。

不要修改 core。

禁止在 engine 加入：

```text
money +0.01
goods +0.01
building +0.05
```

未来 shaping 只能放 RL wrapper 且可关闭。

---

## 十二、PPO 算法

至少实现标准 PPO：

```text
rollout
GAE
advantages
returns
clipped policy objective
value loss
entropy bonus
gradient clipping
minibatch updates
multiple epochs
```

### GAE

至少支持：

```text
gamma
gae_lambda
```

terminal state：

```text
V(next) = 0
```

禁止跨 episode bootstrap。

---

## 十三、配置化

至少配置：

```text
learning_rate
gamma
gae_lambda
clip_coef
value_coef
entropy_coef
max_grad_norm
rollout_steps
num_envs
minibatch_size
update_epochs
seed
device
reward_type
network hidden dims
evaluation interval
checkpoint interval
```

不要散落 magic numbers。

建议：

```text
configs/
├── ppo_smoke.yaml
├── ppo_random_baseline.yaml
└── ppo_eval.yaml
```

如果不想新增 YAML 依赖，可用 TOML / JSON。

Resolved config 必须写入 run artifact。

---

## 十四、Vectorized Rollout

优先复用当前 vector env。

训练路径必须：

```text
headless
no HTTP
no FastAPI
no React
no JSON roundtrip per step
```

每个 env：

```text
1 PPO seat
3 RandomBot
```

当轮到 RandomBot：

```text
env/orchestration 自动推进
```

直到：

```text
PPO-controlled decision
or terminal
```

不要让 PPO 为 RandomBot 输出 action。

---

## 十五、Rollout Buffer

每个 PPO-controlled RL step 至少记录：

```text
observation
action
legal mask
log_prob
value
reward
done
episode id
ppo seat
```

micro action 同样是一条 RL step。

PPO update 必须使用采样时对应的 mask。

不要在 update 阶段重新用另一个状态的 mask。

---

## 十六、Checkpoint

必须保存：

```text
model state
optimizer state
global env steps
global update count
config
training seed
action schema version
observation schema version
ruleset version
git commit
```

建议：

```text
runs/ppo_baseline/<run_id>/checkpoints/
```

例如：

```text
step_000100000.pt
step_000200000.pt
latest.pt
```

必须支持 resume。

Resume 时：

- optimizer 恢复；
- counters 恢复；
- config 校验；
- schema 校验；
- ruleset 校验；
- incompatible checkpoint hard fail。

---

## 十七、日志

CSV 必须提供。

TensorBoard 可选但推荐。

至少记录：

```text
global_env_steps
ppo_update
episodes_completed
mean_episode_return
mean_episode_length
policy_loss
value_loss
entropy
approx_kl
clip_fraction
learning_rate
grad_norm
samples_per_second
env_steps_per_second
```

如果 TensorBoard：

```text
loss/policy
loss/value
policy/entropy
policy/approx_kl
policy/clip_fraction
rollout/return
rollout/episode_length
throughput/env_steps_s
evaluation/first_place_rate
evaluation/average_rank
```

---

## 十八、Evaluation 与 Training 必须分离

实现独立评测入口，例如：

```text
scripts/evaluate_checkpoint.py
```

第一阶段：

```text
PPO checkpoint
vs
3 RandomBot
```

使用：

```text
固定 seed 集合
4 seat rotation
deterministic evaluation policy
```

推荐正式 baseline：

```text
400 games = 100 seeds × 4 PPO seats
```

如果开发阶段太慢，可先：

```text
80 games = 20 seeds × 4 seats
```

但报告必须标实际 game count。

---

## 十九、Evaluation 指标

必须记录：

```text
first_place_rate
joint_first_rate
average_rank
average_vp
average_score_margin
seat_0_first_place_rate
seat_1_first_place_rate
seat_2_first_place_rate
seat_3_first_place_rate
episode_length
```

exact tie 必须进入 `joint_first_rate`，不得人为挑 winner。

---

## 二十、未训练 baseline

任何训练开始前，先评测：

```text
randomly initialized PPO policy
```

然后训练后用完全相同的 evaluation protocol 再评测。

这样才能证明提升来自 learning。

可额外记录：

```text
RandomBot vs 3 RandomBot
```

作为环境自然参考值，但不要假设精确 25%。

---

## 二十一、第一阶段成功标准

### Pipeline Success

- PPO update 正常；
- 无 NaN / Inf；
- illegal action = 0；
- mask mismatch = 0；
- checkpoint/resume PASS；
- fixed-seed eval 可复现；
- schema binding 正确。

### Learning Success

在固定 RandomBot 评测中：

```text
trained PPO > untrained PPO
```

必须出现明确、稳定提升。

可把：

```text
> 40% first-place rate
```

作为“明显学到东西”的初始参考 gate，而不是硬编码的最终项目标准。

如果长期只有约随机水平：

先调试 pipeline / reward / hyperparameters，不进入 self-play。

---

## 二十二、训练阶段

### Stage A — Smoke

```text
10k–50k PPO-controlled env steps
```

目标：

```text
pipeline 不崩
checkpoint 可保存
loss finite
```

### Stage B — Learning Check

```text
100k–1M PPO-controlled env steps
```

目标：

```text
fixed RandomBot eval 有明显上升
```

### Stage C — Baseline Candidate

根据 learning curve 决定是否继续。

禁止一开始直接跑 100M+ steps。

如果前 1M 都没有学习信号，先调查原因。

---

## 二十三、可复现性

必须控制并记录：

```text
Python random seed
NumPy seed
PyTorch seed
env seed
training seed
evaluation seed list
```

如果 CUDA：

记录：

```text
GPU model
CUDA version
device
```

不强制所有 GPU kernel deterministic，但必须记录环境。

---

## 二十四、Run 目录

建议：

```text
runs/
  ppo_baseline/
    run_YYYYMMDD_HHMMSS/
      config.json
      metadata.json
      metrics.csv
      checkpoints/
      evaluation/
```

不要把大型 checkpoint 提交 Git。

`.gitignore` 至少加入：

```text
runs/
checkpoints/
*.pt
*.pth
```

但小型配置和最终报告可提交。

---

## 二十五、Checkpoint Evaluation Schedule

训练中按固定 interval 自动评测，例如：

```text
every 50k / 100k PPO env steps
```

使用相同 evaluation seed set 保持可比。

可额外维护：

```text
holdout evaluation seeds
```

训练时不要把固定 eval seeds 当 curriculum 使用。

记录：

```text
train seed range
eval seed list
```

---

## 二十六、Debug 工具

提供一个单局检查工具，例如：

```text
scripts/inspect_policy_episode.py
```

支持：

```text
--checkpoint
--seed
--ppo-seat
```

输出至少：

```text
PPO semantic actions
mask summary
rewards
final score/rank
replay path/id
```

用于调试异常策略。

---

## 二十七、Replay 联动

Evaluation game 应支持保存 replay。

至少保留：

```text
best game
worst game
random sample
```

训练 rollout 不要默认保存每局完整 replay，避免 I/O 拖慢。

---

## 二十八、RL 性能 Benchmark

新增：

```text
scripts/benchmark_rl_env.py
```

至少报告：

```text
RL env steps/s
episodes/s
mean RL steps/game
observation encoding time
mask generation time
```

如果方便再报告：

```text
policy inference time
rollout collection time
PPO update time
```

明确区分：

```text
Core decisions/s
RL env steps/s
```

不要混用。

---

## 二十九、训练不能依赖 Web

必须验证训练在以下条件下可完整运行：

```text
FastAPI off
Vite off
browser unavailable
```

训练不能走 HTTP。

---

## 三十、训练失败时禁止改规则迎合 PPO

如果 PPO 学不会，优先检查：

```text
reward
learning rate
advantage normalization
network size
rollout size
GAE
masking
observation encoding
value target
```

禁止为了学习曲线变好而：

```text
简化 Captain
自动 Mayor allocation
删除合法动作
暴露 hidden info
修改终局规则
```

如果训练发现 Core bug：

- 单独记录；
- 单独修复；
- 重新走对应验收。

---

## 三十一、测试要求

至少新增：

```text
tests/training/test_masked_distribution.py
tests/training/test_gae.py
tests/training/test_rollout_buffer.py
tests/training/test_checkpoint.py
tests/training/test_resume.py
tests/training/test_observation_encoder.py
tests/training/test_evaluation.py
```

覆盖：

```text
illegal logits 无法采样
all-false mask hard fail
GAE terminal handling
PPO ratio finite
checkpoint roundtrip
optimizer resume
schema mismatch rejected
evaluation seat rotation
joint tie metrics
```

---

## 三十二、Smoke Training Test

提供 CI-friendly 命令，例如：

```bash
python scripts/train_ppo.py --config configs/ppo_smoke.yaml
```

只跑极少 steps。

目标：

```text
exit code 0
no NaN
checkpoint created
evaluation artifact created
```

Smoke 不负责证明模型强度。

---

## 三十三、依赖

优先：

```text
PyTorch
NumPy
```

可选：

```text
TensorBoard
psutil
```

本阶段不优先引入大型 RL framework。

优先实现小而透明的 PPO baseline，便于审查：

```text
action mask
GAE
seat handling
checkpoint
```

如果选择第三方 PPO：

必须证明它能正确处理当前 masked action / multi-agent/AEC contract。

---

## 三十四、HeuristicBot 的位置

本阶段训练 gate 不依赖 HeuristicBot。

允许最终做一个小样本：

```text
trained PPO vs HeuristicBot
```

但不要因为 HeuristicBot 当前较慢而阻塞 PPO vs Random baseline。

---

## 三十五、PPO Baseline Report

正式 baseline run 完成后生成：

```text
PPO_BASELINE_REPORT.md
```

按 `AGENTS.md` 归档到：

```text
reports/
```

Report 独立编号，使用现有最大序号 + 1。

---

## 三十六、报告格式

```markdown
# Puerto Rico PPO Baseline Report

## Verdict

**PPO PIPELINE:** PASS / FAIL
**LEARNING SIGNAL:** PASS / FAIL
**READY FOR NEXT RL STAGE:** YES / NO

## Environment
- git commit
- branch
- ruleset version
- action schema
- observation schema
- Python
- PyTorch
- device
- CPU/GPU

## PPO Config
- network
- learning rate
- gamma
- lambda
- clip
- entropy
- rollout size
- num envs
- minibatch
- epochs
- reward

## Throughput
- core decisions/s
- RL env steps/s
- samples/s
- PPO update throughput

## Training
- total env steps
- episodes
- duration
- NaN/Inf count
- illegal actions
- mask errors

## Evaluation Protocol
- opponents
- seeds
- seat rotation
- deterministic/stochastic policy

## Untrained Baseline
- first-place rate
- joint-first rate
- average rank
- average VP
- score margin
- per-seat

## Trained PPO
- same metrics

## Learning Curve
- checkpoint table

## Reproducibility
- fixed checkpoint eval rerun
- seed reproducibility
- checkpoint resume

## Findings
...

## Recommendation
- Proceed to PPO vs HeuristicBot? YES / NO
- Proceed to Stage-1 self-play? YES / NO
```

---

## 三十七、本阶段归档

本 Prompt 实际执行完成后，按 `AGENTS.md` 放入：

```text
prompts/
```

使用 Prompt 目录现有最大序号 + 1，例如：

```text
prompts/05_PPO_BASELINE_DEVELOPMENT_PROMPT.md
```

实际编号以仓库现状为准。

不要覆盖历史 Prompt。

Report 使用 `reports/` 独立编号。

---

## 三十八、最终汇报

任务完成后至少汇报：

```text
Branch
Commit
Push status

Action schema
Observation schema
Ruleset

PyTorch/device

Tests
Smoke training
Throughput

Untrained evaluation
Trained evaluation

Best checkpoint
Run directory

PPO pipeline PASS/FAIL
Learning signal PASS/FAIL

Remaining issues
Recommendation for next stage

Prompt archive path
Report archive path
```

---

## 三十九、禁止自动进入下一阶段

本任务结束后不要自动：

```text
start serious self-play
build historical policy pool
build league
merge main
tag release
train Transformer/MCTS
```

除非用户明确要求。

必须先给出 PPO baseline report，由用户决定下一阶段。

---

# Definition of Done

## Infrastructure

- [ ] Shared PPO Actor-Critic 可运行；
- [ ] masked categorical 正确；
- [ ] GAE 正确；
- [ ] vector rollout 可用；
- [ ] fixed observation encoder；
- [ ] schema / ruleset 强校验；
- [ ] checkpoint 保存可用；
- [ ] checkpoint resume 可用；
- [ ] CSV metrics 可用；
- [ ] evaluation script 可用；
- [ ] RL throughput benchmark 可用。

## Correctness

- [ ] illegal action sample = 0；
- [ ] all-false mask hard fail；
- [ ] NaN / Inf = 0；
- [ ] PPO update finite；
- [ ] exact tie metrics 正确；
- [ ] seat rotation evaluation 正确；
- [ ] hidden information 无泄漏；
- [ ] training 不依赖 Web/API。

## Reproducibility

- [ ] fixed-seed smoke training 可复现；
- [ ] checkpoint evaluation 可复现；
- [ ] checkpoint metadata 含 schema / commit / config；
- [ ] schema mismatch checkpoint 被拒绝。

## Learning

- [ ] untrained baseline 已测；
- [ ] trained checkpoint 已测；
- [ ] trained PPO 相较 untrained 有明确改善；
- [ ] evaluation 按 4 seat 轮换；
- [ ] learning curve 已记录。

## Project maintenance

- [ ] tests PASS；
- [ ] Ruff PASS；
- [ ] mypy PASS；
- [ ] compileall PASS；
- [ ] Prompt 已归档；
- [ ] PPO baseline report 已归档；
- [ ] Git diff/status 已检查。

---

# 最终目标

本阶段不是证明机器人已经很强。

本阶段要回答：

> **在当前已通过独立验收的 Puerto Rico RL 环境上，一个简单、透明、可复现的 Shared PPO，能不能稳定学会比 RandomBot 更好的策略？**

如果答案是 YES：

项目才进入真正的策略改进阶段。

如果答案是 NO：

先调试 PPO pipeline、reward、observation、mask 和超参数，而不是立刻升级复杂算法。

现在开始：先读取最新 Round 3 Acceptance Report 和 `docs/rl-interface.md`，确认 action schema v3 / observation schema v2，再实施 Shared PPO baseline。
