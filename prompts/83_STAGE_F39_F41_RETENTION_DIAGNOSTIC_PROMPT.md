PLEASE IMPLEMENT THIS PLAN:
# F39–F41 夜间执行方案与 Prompt：局部退步诊断、加强 H 约束的配对实验

## 一、目标与固定边界

本方案采用已确认的范围：**诊断＋小规模配对实验，不安排本轮新冠军的独立确认。**

交付三个结果：

1. 为 H 和上轮三个 C 终点补齐真实动作回放与可见局面诊断，解释局部退步出现在哪里，以及现有证据不能解释什么。
2. 实现、测试并保存核心代码，比较同一 C 课程下两种全决策 H 教师约束：`0.10` 与 `0.20`。
3. 完成三个训练种子的配对实验和固定 DEV，回答加强约束是否改善局部保留能力，以及是否牺牲整体表现。

**绝对截止：北京时间 2026 年 10 月 17 日 08:00，允许提前结束，不允许延期。**

执行代理固定 **GPT‑6.1 Sol / xhigh**。每次接续先读取实际 `turn_context` 或只读线程配置核验；不匹配时不得启动新的实施或生产步骤。已经正常运行的独立驱动不因聊天模型变化而被重复启动。

下面正文可直接作为下一轮实施 Prompt。核心代码片段是实现规格，必须完成接入、测试和源码准入，不能直接把片段当作已经验证的生产程序。

---

## 二、实施 Prompt：身份、隔离与工程准备

请实施协议：

```text
stage_f39_f41_retention_diagnostic_v1
```

### 1. 分支和资产隔离

从已完成 F36–F38 的提交开始：

```text
d06321a7051e13e395d7f7df21e02de8242aa7b1
```

创建独立受管 worktree，开发分支：

```text
codex/stage-f39-f41-retention-diagnostic
```

将工具返回的真实工作目录记为 `NEW_ROOT`。不要猜测 worktree 路径。

固定只读输入根：

```text
历史资产：
D:\spark\编程练习\波多黎各

F36–F38 结果：
C:\Users\Lenovo\.codex\worktrees\f36-f38-h-continuation\波多黎各
```

新运行目录：

```text
NEW_ROOT/runs/ppo_baseline/stage_f39_f41_retention_diagnostic
NEW_ROOT/runs/engineering_validation/stage_f39_f41
```

要求：

- 首次实际实施记录本协议新 T0；修复、暂停和恢复不重置该 T0。
- 不改写任何已结束实验的窗口、预算、结果、母清单或源码。
- 原 checkout、原33个未跟踪文件、main、Tag、H1和既有用户服务保持原样。
- 旧17个心跳继续 PAUSED；新协议只建立一个独立心跳。
- 不自动合并、部署、修改默认 F21 或将研究模型加入游戏列表。
- 不消费真人记录，不改变机器睡眠设置。
- 历史测试需要原 checkout 内临时路径时，仅允许新增独立的 `runs/f27_f39_f41_*` 前缀，禁止复用或覆盖任何既存目录。其他新增产物全部进入 `NEW_ROOT`。

先核对 F36–F38 的终局、交付凭证和锁状态；按 PID＋原生创建 ticks 检查归属进程，不能把 PID 被复用误认为旧实验仍在运行。

### 2. 固定输入

H仍为 F32 正式 s0U：

```text
checkpoint SHA256:
4C3BC648F248D7411A5F7F6AD6C448CB6060466BD5C1AB9A9D00DC14FC38C7EA

identity:
A44365A9BE246AFE4F372B2F01F4B0C5D7B536238CBF70ADFDE3B3070A5DA529
```

起点：

```text
累计 learner 样本：3,135,008
累计 PPO 更新：1,537
Adam 实际优化器步：24,524
```

P继续使用上轮已绑定的 F21 r0A 身份。

诊断模型固定为：

```text
H
OLD_s0C
OLD_s1C
OLD_s2C
```

后三者来自 F36–F38 已完成的正式终点；从其已审计 `training_summary` 读取路径和 SHA，逐项核验，不重新挑选 checkpoint。

输入清单绑定：

- H、P、三个旧 C 的权重、配置、schema和身份。
- F36–F38完整 DEV、候选筛选、独立审计及交付凭证。
- 28桌的顺序、对手身份和座位轮转规则。
- 历史种子已使用及已预留空间。
- 所有执行依赖的源码身份。

### 3. 工程实现范围

新增协议适配层，复用已有规则引擎、C采集器、PPO更新顺序、事务保存、进程监督及统计基础。

核心模块职责必须分开：

- 协议与身份：固定规模、目标函数、种子、阶段截止、清单验证。
- 轨迹与诊断：记录实际动作、生成回放、同局面策略比较。
- 训练：统一 H 教师约束的更新器、六路屏障和完整恢复。
- DEV与统计：完整性验证、配对统计和描述性保护线诊断。
- 独立审计与交付：独立数值实现、历史保护、真实停机。

**不修改游戏规则引擎、observation/action schema、奖励函数或历史 F31/F36–F38 实现。**

现有 F31 更新器将系数及验证条件写死，不能仅修改配置、运行时改全局变量或把新系数伪报为旧值。新增更新器必须显式支持本协议两种系数，并将系数写入恢复身份、目标函数哈希和更新收据。

工程准备及完整 G1 合计最多六小时。仅当第一次完整 G1 正常失败、生产计数为零、全部归属进程真实退出且无锁时，允许一次不超过90分钟的修复及一次完整重验，均须留在原六小时内。身份、数值、源码或未知退出异常不适用普通重试。

---

## 三、F39：补齐动作证据，完成固定诊断

### 1. 固定诊断规模

诊断使用以下四桌，不按新结果更换：

| 桌 | 用途 |
|---|---|
| X01：三个 SLD_v3 对手 | 检查反复出现的局部退步 |
| X02：三个 QB_v3 对手 | 检查上轮接近保护线的损失 |
| M13_EXPERT_TRIPLE | 专家混合参照 |
| D01 | 模型池参照 |

固定：

```text
4模型 × 4桌 × 16个新种子 × 4座位
= 1,024局，256个四座位任务
```

诊断种子与历史、工程仪器、Pilot、CAL、正式训练及新 DEV 全部隔离。四个模型共享规定的种子、座位和对手安排。

新诊断生产阶段累计最多 **5,400秒**，包含采集、诊断回放核验和汇总。超时或原片不完整时保留已有产物，标记诊断不完整，不进入正式训练。

### 2. 必须记录的证据

每局保存：

- 全部实际 RL action ID，包括 micro-actions。
- 每次真正提交到引擎的 semantic action。
- 引擎、规则、schema、模型、对手及任务身份。
- 经既有可见性过滤的公开事件。
- 完整终局排名、首位标记、分数、终局状态摘要。
- 内部回放所需种子及初始化信息，保存在独立内部回放封套。

局中诊断只使用 focal 玩家原本可见的信息。不得将种子、隐藏牌堆或其他玩家秘密 VP 接入 policy observation。

为控制体积，每个 focal decision kind 固定保存**最先4个和最后4个局面**，去重后最多8个；选择规则不依赖输赢、KL大小或动作差异。其余动作仍完整保存，可由内部回放重建。

对这些固定局面，离线计算 H 与三个旧 C 的：

- 相同合法动作集上的策略分布。
- `KL(H || C)`。
- 贪心动作是否不同。
- 实际动作及其在各模型下的概率。

影子模型只读取同一份编码观察和 mask，不调用会推进 RNG 或策略内部状态的采样接口。

### 3. 轨迹采样核心代码

```python
from collections import defaultdict, deque

class FixedStateSampler:
    """每个 decision kind 固定保留首4个和末4个局面。"""

    def __init__(self):
        self.first = defaultdict(list)
        self.last = defaultdict(lambda: deque(maxlen=4))

    def add(self, kind, step_index, encoded_observation, legal_mask):
        item = {
            "step_index": int(step_index),
            "decision_kind": str(kind),
            "observation": encoded_observation.copy().tolist(),
            "legal_mask": [bool(x) for x in legal_mask],
        }
        if len(self.first[kind]) < 4:
            self.first[kind].append(item)
        self.last[kind].append(item)

    def finish(self):
        selected = {}
        for kind in self.first:
            for item in [*self.first[kind], *self.last[kind]]:
                selected[item["step_index"]] = item
        return [selected[k] for k in sorted(selected)]
```

采集器必须接在现有 env adapter 的实际 `step()` 边界：

```python
# pre_observation 必须在实际动作执行前编码并复制。
# focal 以外的玩家不保存其私有观察。
if actor == focal:
    sampler.add(
        decision.kind.value,
        step_index,
        encode_policy_observation(observation),
        legal_mask,
    )

result = env.step(action_id)
info = result[4]

action_id_log.append(int(action_id))

# micro-action 尚未提交时不能重复记录上一个 semantic action。
if not info["micro_step"]:
    if env._last_action is None:
        raise RuntimeError("missing committed semantic action")
    semantic_log.append(action_to_dict(env._last_action))
```

上述读取 adapter 内部动作的接入点必须由测试固定；不绕过 `apply_action()`，不新增一套规则推进逻辑。录制开关必须保持实际动作序列、RNG和终局完全一致。

### 4. 诊断报告要求

分别回答：

- 哪些桌的退步在多个旧 C 重复中出现？
- 同局面动作差异集中在哪类决策、哪些游戏阶段？
- 公开资源、生产、贸易、装船和终局触发有哪些同现变化？
- 哪些差异只有单个重复出现？
- 哪些解释因缺少反事实证据而不能成立？

不得把“不选某角色”“少生产”“库存更多”直接标记为错误动作；不得根据自然轨迹推断单次选择的因果效果。

**诊断只用于解释。后续 0.10／0.20 实验已经预先固定，不根据诊断效果换系数、加臂或改课程。** 诊断数据不进入 PPO、蒸馏或奖励。

---

## 四、F40：唯一一次小规模配对训练

### 1. 固定实验

本轮使用 C/K 两臂；K表示加强全决策约束，避免与历史“仅角色加权”的 R 混淆。

| 项目 | C：继续训练对照 | K：加强保留约束 |
|---|---|---|
| 起点 | H完整权重＋完整Adam | 相同 |
| 课程 | 原U/C课程＋20%原冻结池 | 相同 |
| 教师 | 冻结H | 相同 |
| 全决策 KL 系数 | 0.10 | **0.20** |
| 学习率 | 0.000075 | 相同 |
| 奖励 | 原terminal_rank | 相同 |
| 网络、PPO、schema | 保持原配置 | 相同 |
| 温度／额外角色熵 | 1／0 | 相同 |

唯一实验因素为全决策 KL 系数。0.20是预先选择的探索值，不声称是最优值。

禁止：

- 使用上轮 s2C 或 Pilot作为正式起点。
- 只加强角色决策却声称加强全部决策。
- 更换原冻结对手池中的 P 为 H。
- 同时调整学习率、训练课程、奖励或网络。
- 插入诊断动作作为 on-policy 样本。

### 2. 固定规模与恢复

```text
训练种子：3个，C/K成对，共6路
worker：4个，每个1条Torch线程
固定两波：s0C/s0K/s1C/s1K，随后s2C/s2K

Pilot：
每路32,768样本／16 PPO更新
合计196,608样本／96更新

正式：
每路262,144样本／128 PPO更新
合计1,572,864样本／768更新

每路正式终点累计：
3,397,152样本／1,665 PPO更新

屏障：
每65,536样本全六路追齐，共4次屏障、24个里程碑
```

中间里程碑仅用于恢复与审计，不进入效果筛选。

两臂同起点和规定的随机种子起点配对；策略变化会造成后续轨迹分叉，不声称全程逐动作配对。

正式重新加载 H 和完整 Adam，并重新初始化本阶段 RNG、活动对局与课程状态。构建教师不得推进 learner RNG。

恢复必须包含模型、Adam、Python/NumPy/Torch及环境/对手 RNG、活动局、课程、样本计数、预算、窗口、源码和目标函数身份。

### 3. 更新器核心代码

保留已经验证的 PPO 运算顺序，在梯度裁剪前加入统一约束：

```python
from scripts.stage_f30 import parent_policy_kl

BETA = {"C": 0.10, "K": 0.20}

def uniform_h_anchor_loss(
    learner_logits,
    frozen_h_log_probs,
    legal_mask,
    arm,
):
    if arm not in BETA:
        raise ValueError("unknown experimental arm")
    if frozen_h_log_probs.requires_grad:
        raise ValueError("teacher probabilities must be detached")

    # 沿用已经验证的合法动作mask和KL方向。
    kl = parent_policy_kl(
        learner_logits,
        frozen_h_log_probs,
        legal_mask,
    )
    return BETA[arm] * kl
```

接入实际 minibatch 更新：

```python
loss = (
    policy_loss
    + config.value_coef * value_loss
    - config.entropy_coef * entropy
)

anchor_loss = uniform_h_anchor_loss(
    learner_logits=logits,
    frozen_h_log_probs=cached_reference[indices],
    legal_mask=masks[indices],
    arm=arm,
)
loss = loss + anchor_loss

if not torch.isfinite(loss):
    raise FloatingPointError("nonfinite PPO loss")

optimizer.zero_grad(set_to_none=True)
loss.backward()
grad_norm = torch.nn.utils.clip_grad_norm_(
    model.parameters(), config.max_grad_norm
)
if not torch.isfinite(grad_norm):
    raise FloatingPointError("nonfinite gradient")
optimizer.step()
```

必须同步实现：

- 新目标函数、恢复身份和收据中的 `uniform_anchor_beta`。
- 全部2048个 learner 样本使用相同系数，不按角色占比归一化。
- 系数和为 `2048 × beta` 的验证。
- 教师无梯度、参数不变、未进入 learner optimizer 的验证。
- 每次更新记录 KL、anchor loss、PPO loss、梯度、裁剪比例及角色／其他决策样本数。
- C臂与旧0.10路径在相同输入、完整Adam和RNG下数值等价。

---

## 五、F41：固定 DEV、探索统计与核心代码

### 1. CAL和DEV

CAL只用于完整性、时间与资源校准，不读取效果：

```text
P、H、Pilot s0C、Pilot s0K
4模型 × 28桌 × 6新种子 × 4座位
= 2,688局，672个四座位任务
```

正式 DEV：

```text
P、H及6个正式终点
8模型 × 28桌 × 32新种子 × 4座位
= 28,672局，7,168个四座位任务
```

只在完整 DEV 的原片、唯一性、身份、收据和终局检查全部通过后解封效果。不得读取部分胜率决定继续、停止或换方案。

DEV在上述四张诊断桌的固定 `seed_index=0..7` 保存轨迹，共1,024局；它们是 DEV 的子集，不额外增加对局。CAL在对应四桌的 `seed_index=0..1` 启用同样录制，用于覆盖轨迹开销。

完整 DEV 后，对固定采样局面比较本轮 C/K 与 H；新诊断不反向修改本轮训练。

### 2. 统计口径

本轮不选择唯一 N，不启动 CONFIRM。即使某终点跨过旧点估计保护线，也只能报告探索结果。

固定主报告量：

1. **整体表现**：K−C平均名次增益，正值表示K更好。
2. **局部保留**：X9组K−C首位率差，正值表示K更好。

同时报告：

- 三个训练重复分别的上述结果。
- M13、X9、模型池6桌的名次及首位率差。
- 六个终点分别相对H、P的28桌结果。
- 原保护线的越线桌数、最差桌及三个重复中的出现次数。
- H教师KL变化与实际结果变化；KL下降不能单独作为成功标准。

原点估计保护线保持：

```text
整体名次增益 ≥ 0.05
每大类名次增益 ≥ -0.10
每桌名次增益 ≥ -0.25
每桌首位率差 ≥ -0.05
```

它们本轮仅作诊断，不授予模型晋级资格。

统计先平均四座位，再交叉重采样训练重复与评测 seed-index：

```text
Bootstrap次数：10,000
RNG：41041
区间：95%描述区间
所有桌和指标共享同一组重复／种子抽样
```

只报告探索性证据。两个主报告量没有多重检验校正，不能包装为正式方法确证；区间包含零不等于等价或无效。

### 3. 配对统计核心代码

```python
import numpy as np

def exploratory_method_summary(
    c_rank, k_rank, c_first, k_first, table_order
):
    arrays = [
        np.asarray(x, dtype=np.float64)
        for x in (c_rank, k_rank, c_first, k_first)
    ]
    if any(
        x.shape != (3, 28, 32, 4) or not np.isfinite(x).all()
        for x in arrays
    ):
        raise ValueError("incomplete paired DEV tensors")

    cr, kr, cf, kf = arrays
    if any(np.any((x < 1) | (x > 4)) for x in (cr, kr)):
        raise ValueError("invalid rank")
    if any(np.any((x != 0) & (x != 1)) for x in (cf, kf)):
        raise ValueError("invalid first-place indicator")

    x_indices = [
        i for i, name in enumerate(table_order)
        if name.startswith("X")
    ]
    if len(table_order) != 28 or len(x_indices) != 9:
        raise ValueError("table identity mismatch")

    rank_gain = (cr - kr).mean(axis=3)
    first_gain = (kf - cf).mean(axis=3)

    rng = np.random.default_rng(41041)
    rep_draws = rng.integers(0, 3, size=(10_000, 3))
    seed_draws = rng.integers(0, 32, size=(10_000, 32))

    def summarize(values, indices):
        paired = values[:, indices, :].mean(axis=1)
        boot = paired[
            rep_draws[:, :, None],
            seed_draws[:, None, :],
        ].mean(axis=(1, 2))
        return {
            "overall": float(paired.mean()),
            "per_repeat": paired.mean(axis=1).tolist(),
            "descriptive_95_ci": np.quantile(
                boot, [0.025, 0.975], method="linear"
            ).tolist(),
        }

    return {
        "overall_rank_K_minus_C":
            summarize(rank_gain, list(range(28))),
        "X9_first_K_minus_C":
            summarize(first_gain, x_indices),
        "scope": "EXPLORATORY_PAIRED_METHOD_COMPARISON",
        "confirmation_status": "NOT_PLANNED",
        "promotion_status": "NOT_AUTHORIZED",
    }
```

调用前必须核对完整模型集合、固定表顺序、种子及座位身份，不能只依赖数组形状。

独立审计使用重采样次数权重等另一种实现核对结果，不能调用上面的函数冒充独立验证。统计数值绝对误差要求不超过 `1e-12`；输入缺失、重复或身份错误必须拒绝。

固定最终字段：

```text
recommendation_role = H
candidate_status = NOT_SELECTED_BY_DESIGN
confirmation_status = NOT_PLANNED
promotion_status = NOT_AUTHORIZED
```

完整且审计通过时：

```text
learning_evidence_status = EXPLORATORY_COMPLETE
```

报告可以描述积极、混合或负向信号，但不把工程PASS等同于新模型更强。

---

## 六、一次预算、硬截止与提前收尾

### 1. 阶段顺序

```text
模型配置、旧终局、输入及历史保护核验
→ 核心代码实现与完整G1
→ 本地提交、逐Git blob源码准入
→ F39完整轨迹诊断
→ 历史保守预算检查
→ 六路Pilot
→ 完整CAL
→ 一次冻结正式预算
→ 六路正式训练
→ 完整DEV
→ 完整G5
→ 探索统计及轨迹汇总
→ 独立审计、历史重型核验
→ 报告、备份、交付
→ 独立停机复核及其自身退出验证
→ 暂停本轮心跳
```

G1后已冻结的科学源码不再修改。

### 2. 正式预算

保留上轮已冻结估计作为保守下限，不把它们伪称为本轮实测：

```text
训练下限：
19,131.42906188965 × 0.5 秒

DEV下限：
25,445.180819200352 秒
```

正式训练估计取：

```text
max(本轮完整六路Pilot墙钟 × 8, 上述训练下限)
```

DEV估计取以下最大值：

- 本轮 CAL 全阶段墙钟按 `7168/672` 外推。
- 沿用上轮逐桌最慢四座位任务外推：每桌取各模型及校准种子的最慢任务耗时，按32种子、8模型、4worker推算，再加1200秒启动余量。
- 上述已冻结 DEV 下限。

资源配置无法与历史比较时，不能直接通过历史准入；本轮校准必须提供可信依据。

核心预算代码：

```python
import math
from datetime import datetime

D = datetime.fromisoformat(
    "2026-10-17T08:00:00+08:00"
).timestamp()
COMPUTE_FINISH = D - 9_000  # 17日05:30

def formal_budget(now, pilot_wall, dev_estimates, g1_seconds):
    values = [now, pilot_wall, g1_seconds, *dev_estimates]
    if (
        len(dev_estimates) != 3
        or any(
            isinstance(x, bool)
            or not isinstance(x, (int, float))
            or not math.isfinite(x)
            or x <= 0
            for x in values
        )
    ):
        raise ValueError("invalid timing evidence")

    train = max(
        8.0 * pilot_wall,
        0.5 * 19_131.42906188965,
    )
    dev = max(dev_estimates)
    g5 = max(9_000.0, 1.25 * g1_seconds)

    required = (
        1.25 * (train + dev)
        + 2 * 900       # 训练、DEV在途收尾
        + g5
        + 3_600         # 统计、固定轨迹分析
        + 5_400         # 独立审计、历史重型核验
        + 900           # 报告与交付
    )
    return {
        "train_seconds": train,
        "dev_seconds": dev,
        "g5_seconds": g5,
        "required_seconds": required,
        "fits": now + required <= COMPUTE_FINISH,
    }
```

预算在独占锁内只发布一次，绑定所有时间输入、阶段结果、源码、输入、种子和窗口SHA。

正式预算连同审计及交付余量仍要求装入05:30，保留额外安全缓冲。按已知下限，正式准入后的保守需求约18小时；实际以本轮测量为准。

Pilot/CAL前还须做历史保守预检查，分别预留最多3600秒、5400秒；明知完整链装不下时，不为凑流程继续消耗时间。

### 3. 固定退出分支

- G1或身份准入失败：交付工程检查点并回收。
- F39不完整：交付已有诊断证据，正式训练不启动。
- F39完整但后续预算不足：交付诊断、核心代码和实际完成的验证。
- Pilot/CAL后冻结预算不足：保留实际Pilot/CAL，正式训练不启动。
- 正式训练或DEV超过冻结lease：停止派发，按限时收尾，报告不完整。
- 完整实验无积极信号：正常交付负结果。
- 提前完成：立即进入审计和交付，不等到截止、不加训练。

不允许临时缩减三个种子、训练样本、DEV桌数或种子数，也不重新估算预算寻找能开跑的数值。

### 4. 截止与原生停机

北京时间2026年10月17日：

| 时间 | 要求 |
|---|---|
| 05:30 | 生产、完整G5、最终统计结束 |
| 07:00 | 独立审计及历史逐文件重型核验结束 |
| 07:45 | 禁止启动新网络操作 |
| 07:55 | 报告、交付凭证和独立postcheck完成 |
| 07:59 | 最终回收完成 |
| 08:00 | 全部本轮归属进程实际退出 |

阶段lease按冻结预算从实际准入时刻向前安排，不故意铺满剩余窗口。训练、DEV在完成截止前900秒停止新派发。

沿用并验证：

- 独立全窗口guardian。
- controller／worker watchdog。
- 命令私有kill-on-close Job。
- PID＋原生创建ticks身份。
- 初始化≤300秒，单完整update／四座位任务≤900秒。
- postcheck自身持有原生句柄，≤900秒且不晚于07:55真实自截止。
- postcheck writer自身退出由外部再次核验。

心跳不承担停机安全。驱动存活时只能只读检查，不能重复运行 preflight、all、报告或备份。

---

## 七、测试、独立审计与最终交付

### 1. G1/G5验收

两次均运行完整回归，不能用新增定向测试代替：

- 历史全量pytest、新协议测试、F36 H接入测试。
- Ruff、格式检查、mypy、compile。
- 前端测试及构建。
- 真实F21/H API整局、旧会话恢复和跨进程回放。
- 随机整局及已有跨进程replay命令。
- 本轮六路真实更新、事务恢复、原生停机仪器及独立postcheck。

沿用已修复的历史测试物理源和逐测试cwd兼容方式；历史断言不替换。新协议和新更新器必须执行本分支真实代码，测试来源清单必须绑定实际输入。

本轮新增重点验收：

1. C的0.10路径与原更新器在同一批数据、Adam和RNG下模型及Adam数值等价。
2. 固定非零KL输入下，K的anchor项及对应梯度为C的两倍；不能在KL恰为零时假装验证成功。
3. 六路各至少两个真实更新；同／跨进程恢复后的下一批、动作、模型、Adam和计数一致。
4. 录制开关不改变动作序列、RNG、终局；micro-action与semantic action边界正确。
5. 内部回放可复现，正常观察不泄露种子、牌堆或对手秘密VP。
6. 首4／末4采样去重正确，影子推理不改变执行策略状态。
7. 错误系数、错教师、缺Adam、错源码、错seed、缺座位和重复原片均明确拒绝。
8. 新统计与独立审计一致，正、负、零差异和损坏输入均有测试。
9. 全局deadline、在途任务、驱动崩溃、报告失败、网络超时、锁释放和postcheck自身退出均经过真实进程测试。

工程仪器、诊断、Pilot、CAL、正式训练和DEV分别计数。

### 2. 独立审计

核对：

- H起点、Adam及教师身份。
- 6路正式样本、768次正式PPO更新、24个里程碑。
- 两臂课程一致、唯一差异为0.10／0.20。
- 完整DEV的7,168个任务和28,672局。
- 诊断与DEV录制子集的实际回放及终局摘要。
- 独立统计数值、方向、座位平均与共享抽样。
- 历史资产集合、元数据与SHA。
- 所有收据的窗口、种子、源码、输入、目标函数和前序SHA。

科学失败、工程失败、预算不足与纯远程备份失败分别记录。

### 3. Git、归档与心跳

生产前：

- 执行代码、测试、配置和实际Prompt先提交开发分支。
- 验证本地提交对象与全部冻结执行依赖逐Git blob一致。
- 本地备份和其他准入通过即可计算；不要求GitHub可用。

本轮普通push总计最多两次、每次30秒；优先源码提交一次、终局报告一次。失败记录 `PUSH_PENDING`，不强推、不反复重试、不阻断已授权计算。远程核验同样设置有限超时。

Prompt、Report分别按实施时最大编号＋1归档，当前预计：

```text
Prompt83：F39–F41轨迹诊断与保留能力实验
Report91起：本轮工程或最终报告
```

不预占、覆盖或重编号旧文件。模型、原片和回放保存在本地ignored目录，提供索引和SHA，不能称为GitHub模型备份。

新心跳只在阶段变化、失败、完成或需要操作时通知。终局交付及安全链核验通过、所有归属进程包括最后writer真实退出后暂停；旧17个心跳保持PAUSED，不开启下一实验。

最终报告必须直接回答：

- 新增核心代码是否完成、如何验证。
- 上轮局部退步有哪些可复现行为关联，哪些因果仍未知。
- 加强H约束是否降低策略偏移，是否改善X9及逐桌保留表现。
- 是否牺牲整体名次，三个训练重复是否一致。
- 为什么本轮结果仍属于探索证据。
- 每阶段真实耗时、样本、局数、预算分支和停机状态。
- 分支、提交、远程状态、未提交文件及最终归档位置。

**本轮始终保留H推荐、F21默认，不自动部署新模型。完成上述交付后结束。**
