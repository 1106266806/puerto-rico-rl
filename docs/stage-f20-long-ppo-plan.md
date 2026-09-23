# F20：终局表现导向的长期 PPO 与角色探索对照

状态：**G1 前置代码已实现，正式实验尚未启动**。用户已选择 **12 小时总墙钟上限**。
本文件是后续执行的具体规格；完整 F20 pilot、训练和评测入口尚未实现。
G1 实测结果与新增代码见 Report 47；尚不可将 G1 的短更新当成正式训练样本。
本轮设计依据 Report 39、40、44 和现有 PPO/F4/F14 实现。

夜间执行须同时读取 [Sol 机械执行与升级处理规格](stage-f20-night-execution-contract.md)。
该补充固定实现映射、模型标签、恢复顺序、异常处理和判定优先级；不改变实验假设与效果门槛。
本文件的预算函数已按补充修正为 2.5 小时留出评测保守预算，修订依据见 Report 46。

## 0. 问题、假设与边界

回答两个不同问题：

1. 从 D0 继续进行显著更长的标准 PPO，是否比 D0 更好？
2. 在相同训练量下，只增加角色决策的早期探索，是否比标准继续训练更好？

第二项是待验证的新假设。F19 没有证明生产不足是失败根因，没有达到其独立复验候选门槛。
此方案不把 F19 改判为正结果，也不假定 Craftsman、Captain 或任何固定角色应该多选。

标准见 `docs/training-standard.md`。终局表现决定效果；产能、库存、生产和选角仅作解释。
“唯一有生产能力”也不作为奖励或成功标准，因其仍依赖当前库存、行动顺序、船位及机会成本。

正式执行本计划时才授权新的 PPO 更新及实验 checkpoint；本次编写计划不执行优化器。
D0 冠军不变，不自动晋级、合并 main 或建 Tag。

## 1. 两臂、三个训练种子、同一个 D0 起点

| 项目 | A：标准长期继续训练 | B：角色决策探索 |
|---|---|---|
| 起点 | D0 权重及 Adam 状态 | 完全相同 |
| 表示/网络 | formal V2，447 输入，MLP 128×128 | 完全相同 |
| 奖励 | 现有 terminal_rank；非终局为零 | 完全相同 |
| 课程与冻结对手 | F14 A_V2 使用的 F4 课程与对手身份 | 完全相同 |
| PPO 基础参数 | 现有基础参数 | 完全相同 |
| 额外角色熵系数 | 0 | 早期 +0.04，随后退火至 0 |
| 重复 | r0、r1、r2 | 分别与 A 的 r0、r1、r2 配对 |

不训练 C11/G1，不加表示特征、不改 reward/GAE/网络、不重置 Adam、不扩充对手池。
F14 V2/vanilla/G1 保持只读，不增加为本轮训练臂或必跑评测模型；D0 是共同冻结基线。

D0 路径：
`runs/ppo_baseline/stage_d_curriculum/phase3/resume_after_pause_1150000_to_1300000/checkpoints/step_001300000.pt`

SHA-256：`DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`。

固定 PPO 参数来自 `configs/ppo_stage_c.json`，不是 `PPOConfig` 默认值：

```python
PPO_FIXED = {
    "learning_rate": 3e-4, "gamma": 0.99, "gae_lambda": 0.95,
    "clip_coef": 0.2, "value_coef": 0.5, "entropy_coef": 0.01,
    "max_grad_norm": 0.5, "rollout_steps": 512, "num_envs": 4,
    "minibatch_size": 512, "update_epochs": 4,
    "hidden_dims": [128, 128], "reward_type": "terminal_rank",
    "device": "cpu", "torch_num_threads": 1,
}
```

每次完整 rollout 为 2,048 个 learner 样本。明确区分 learner 样本、引擎行动、完整对局；
不能用包含对手行动的总数冒充训练步数。

课程继续使用原 sample-weighted deficit scheduler：历史 25%、Strategic dual 20%、
混合专家 35%、专家控制 10%、conversion bucket 10%，身份和组合不变。
conversion bucket 的名字不意味着追加生产奖励。其 sample floors 继续有效。

**复用白名单**：模型加载、rollout、课程、对手构造、checkpoint 状态、规则终局指标。
**不得复用旧门槛入口**：F4/F14 的 conversion、unused_goods、role-distribution 等行为门槛，
以及旧的 best-checkpoint 选择和晋级函数。不能把旧配置整个合并后无意启用它们。
`M4_ABC` 等协议键取自当前 `F4_PROTOCOL_TEMPLATES`；旧文档的别名不可自行猜测映射。

## 2. 唯一干预：角色决策熵，不是生产偏好

只在训练更新的熵项中区别 A/B；环境与策略实际采样照常。不给具体角色加 logit、奖励或标签。
所有合法角色同等对待，生产就绪与否不参与熵系数计算。

```python
def extra_role_coef(arm: str, trained_samples: int, target: int) -> float:
    if arm == "A":
        return 0.0
    if arm != "B" or target <= 0:
        raise ValueError("invalid F20 arm or target")
    progress = trained_samples / target
    if progress <= 0.20:
        return 0.04
    if progress >= 0.80:
        return 0.0
    return 0.04 * (0.80 - progress) / 0.60
```

角色决策通过实际采样时的 mask 和正式 codec 识别，不读取推进后的 pending_decision。
现有 F4 `sample_hook` 在 step 和对手推进之后调用，直接读取 `lane.env.state.pending_decision`
会把下一次决策错标为刚采样的决策，这是必须单测的地方。

```python
from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.enums import Role
from puerto_rico.rl.action_codec import ActionCodec

ROLE_IDS = tuple(ActionCodec.encode(ChooseRole(role)) for role in Role)

def sampled_role_flag(mask) -> bool:
    legal = {i for i, allowed in enumerate(mask) if allowed}
    if not legal:
        raise ValueError("empty sampling mask")
    is_role = bool(legal.intersection(ROLE_IDS))
    if is_role and not legal.issubset(ROLE_IDS):
        raise ValueError("mixed action domains")
    return is_role

# 在 F20 自己的 sample_hook 中：row[4] 是本次真实采样的 mask。
# flat_idx = step_index * config.num_envs + env_index
# sidecar_is_role[flat_idx] = sampled_role_flag(row[4])
# 一个 rollout 结束后必须与 buffer.flattened() 逐行核对。
```

更新骨架（张量构造、mini-batch 切片和 shuffle 使用现有 PPO 实现）：

```python
def f20_loss(logits, masks, actions, old_logprob, advantages,
             values, returns, is_role, extra, config):
    import torch
    from puerto_rico.rl.ppo import masked_categorical

    distribution = masked_categorical(logits, masks)
    ratio = (distribution.log_prob(actions) - old_logprob).exp()
    clipped = ratio.clamp(1 - config.clip_coef, 1 + config.clip_coef)
    policy_loss = -torch.minimum(ratio * advantages, clipped * advantages).mean()
    value_loss = 0.5 * (returns - values).pow(2).mean()
    entropy = distribution.entropy()  # 使用与采样、log-prob 相同的 mask
    bonus = config.entropy_coef * entropy.mean()
    if extra != 0.0:
        bonus = bonus + extra * (entropy * is_role.to(entropy.dtype)).mean()
    return policy_loss + config.value_coef * value_loss - bonus
```

沿用当前 updater 的 `0.5 * mean(square_error)` value-loss、全 rollout advantage normalization、shuffle、
gradient clipping 和 Adam 顺序；上面骨架必须通过 A/extra=0 与现有 `PPOUpdater` 的
loss/梯度/参数更新等价测试。若执行时源码与此约定不一致，停止并核对版本，
不得让 A/B 同时悄悄换掉基础算法。共享网络更新仍可能改变其他决策的输出；
“只改角色熵项”不等于承诺其他决策的行为不变。

熵仍对整个 mini-batch 求均值，不能改成只对 role 行求均值；后者会随 role 稀疏度放大干预。
额外系数在一次 PPO update 的多个 epoch 内固定，取该 rollout 采样前的累计样本计数。
跨过 80% 分界的完整 rollout 提前关闭额外熵，按夜间规格的 `update_extra` 精确定义执行。
最后 20% 的正式样本量只有原基础熵项。评测用现有确定性 masked argmax，不使用探索包装器。

不强制随机动作、不强制角色、不重标旧 rollout 的 log-prob，不在训练分布外补采“好生产局面”。
熵增大可能损害已有好决策，因此必须有 A 对照；它不是已证实的修复措施。

## 3. 长期样本预算与 12 小时时间预算

正式每个运行的额外样本量从以下网格中选一次：

```python
TRAINING_TARGETS = (524_288, 1_048_576, 2_097_152)
REPLICATES = (0, 1, 2)
ARMS = ("A", "B")
```

最小档也约为 F14 每臂 100,000 样本的 5.24 倍；最大档约 20.97 倍。
六个运行总量为约 315 万、629 万或 1,258 万 learner 样本，不能把六臂总量当单模型训练量。
所有档位均为完整 rollout 倍数；中间点固定为 N/4、N/2、N。

`trained_samples = global_step - 1_300_000`，退火和里程碑都用 F20 新增样本量，
不能误用包含 D0 历史训练的 global_step，否则可能从第一步就关闭额外探索。
初始化正式运行时仅继承 D0 权重/Adam及历史全局计数，新建各 replicate 的 F20 对局、RNG、
课程计数和游标；恢复既有 F20 运行时才恢复完整 F20 环境/课程/RNG，不得再次重置。

**用实测吞吐选择可承受的最大档，不盲目按 F19 耗时线性外推。** F19 是冻结续局，
不能代表完整新对局采样、反向传播与独立评测的吞吐。

G0 创建**正式**执行 manifest 时开始计总墙钟，包含夜间剩余实现、预检、试跑、训练、
评测和归档；已被用户单独要求提前完成的 G1 前置实现另计，依据见 Report 47。
恢复不改 started_at。夜间须重新核验 G1，并在所有正式代码验收后冻结源码哈希；
正式训练后不得替换源码。

| 时间上限（从执行 manifest 起） | 工作 |
|---|---|
| 前 1.5 小时目标 | 最小实现、仪器测试、恢复测试与吞吐 pilot；超时按剩余预算重算可行性 |
| 第 8 小时 | 停止派发新 PPO update；当前 rollout/update 最迟第 8.25 小时结束 |
| 第 10.75 小时 | 停止派发新留出评测单元；活动单元最迟第 11 小时结束 |
| 第 11–12 小时 | 汇总、完整性、报告和 Git；12 小时硬停止 |

允许早于上述时点完成，不空转凑满 12 小时。时间不够时保持原目标并标记 INCOMPLETE，
不减训练种子、留出种子或门槛。不能把较短 checkpoint 重新定义为原终点。

pilot 固定做六个一次性克隆运行，每个 16,384 learner 样本，真实采样并更新；其中 A/B
各三次。与正式种子隔离，全部权重丢弃。四进程、一 Torch 线程；分两波运行，第一波
r0/r1 的 A/B，第二波 r2 的 A/B，测量这两波完成相同步数的总墙钟。
另用 6 个 pilot 种子×13 组合×4 座位×2 个 pilot 模型，共 624 个完整评测对局校准。

计算保守吞吐时剔除预热、使用多个 rollout block 的时间分布，按至少 1.25 的时长余量估算。
正式六个运行以每段 32 个完整 rollout（65,536 样本）轮转，并每段保存可恢复 checkpoint；
不得让一个臂跑完整预算而其余臂来不及开始。进程数与 wave 顺序写入 manifest。

```python
def choose_target(now, started_at, cycle_seconds, pilot_samples,
                  dev_seconds, holdout_seconds):
    # cycle_seconds 是六个运行各完成 pilot_samples 的两波总墙钟。
    if 1.25 * holdout_seconds > 2.50 * 3600:
        raise RuntimeError("BUDGET_INSUFFICIENT: fixed holdout will not fit")
    available = started_at + 8 * 3600 - now
    feasible = [n for n in TRAINING_TARGETS
                if 1.25 * (cycle_seconds * n / pilot_samples + dev_seconds)
                <= available]
    if not feasible:
        raise RuntimeError("BUDGET_INSUFFICIENT: cannot complete six long runs")
    return max(feasible)
```

吞吐 pilot 不读取胜率来选档。把估计值、余量、选择依据、N 和所有种子冻结后才开始正式训练。
若实际加速，提前完成原 N；不在结果出现后偷偷增加训练。下一轮可以另立更大预算。

## 4. 种子、对手位置与评测规模

使用 `F4_PROTOCOL_TEMPLATES` 的 M1–M13 全部 13 种桌面身份，不增加/替换专家 Bot。
**F20 的位置安排是新的明示协议，不能冒充 F14 的全排列评测。**

每个原始种子跑四个焦点座位。混合对手相对顺序按种子索引在所有不同排列中轮转；
12 个开发种子和 96 个留出种子均可被 6 整除，因此完整覆盖混合对手六种相对顺序。
一次只评测一个焦点模型，其他三个身份冻结；A/B/D0 使用完全相同的 seed/seat/order。

```python
from itertools import permutations

def balanced_assignments(template, seed_index):
    opponents = tuple(x for x in template if x != "E")
    assert len(opponents) == 3 and template.count("E") == 1
    orders = tuple(sorted(set(permutations(opponents))))
    order = orders[seed_index % len(orders)]
    result = []
    for focal in range(4):
        labels = [None] * 4
        labels[focal] = "E"
        for offset, label in enumerate(order, start=1):
            labels[(focal + offset) % 4] = label
        result.append(tuple(labels))
    return tuple(result)
```

| 集合 | 种子/组合 | 座位 | 模型 | 固定对局数 |
|---|---:|---:|---:|---:|
| pilot | 6 | 4 | 2 | 624 |
| 开发：N/4、N/2、N 各一次 | 12 | 4 | 六个训练模型 | 11,232 |
| 开发：D0，三次共用一次原始结果 | 12 | 4 | 1 | 624 |
| 独立留出：最终 N | 96 | 4 | 六个最终模型 + D0 | 34,944 |

开发共 11,856 个唯一对局；正式开发+留出合计 46,800。pilot 的 624 局另计。
程序必须重算这些数量，不一致停预检。缓存 D0 需绑定完整模型/对手/源码/seed/seat/order 身份，
不能把相同 D0 对局复制三份当新增样本。

开发集仅观察固定曲线和预算/数值状态，不选最佳 milestone，不因短期输赢停止某个臂。
留出集无论开发结果正负都评测六个最终模型；仅工程 INVALID 或任务 INCOMPLETE 时不作正式比较。
独立留出不能使用 F14–F19 旧种子。汇总前只检查留出文件完整性，不查看效果挑 checkpoint。

新增命名空间：TRAIN_r0/r1/r2、PILOT_TRAIN、PILOT_EVAL、DEV、HOLDOUT、REPLAY、BOOTSTRAP。
执行时扫描既有排除集合、数字区间以及真实 `seed_base + stride * episode_id` 公式的可达种子，
不能只比较名义起点。A/B 同 replicate 使用相同种子协议；不同 replicate 的 RNG/对局种子独立。
课程由状态和样本缺口决定，策略分化后安排可能不同；记录真实 sample mix，不声称轨迹完全相同。
任何碰撞在正式训练前停止并修正命名空间，冻结后不能边运行边换种子。

## 5. 核心统计和验收：按终局结果，不按生产路线

主指标：M7–M12 六个混合桌的**等权平均排名改善**。不按对局长度或样本量加权。
主比较 B−A；同时报告 A−D0、B−D0，以区分训练时长收益和探索干预收益。
正数代表前者更好：`rank_gain = baseline_rank - candidate_rank`。

聚合顺序：每个 replicate/ecology/原始种子先对四座位求配对均值，再对原始种子等权，
再对预先声明的 ecology 等权，最后对三个训练 replicate 等权。
方法区间同时重采样训练 replicate 和评测种子；相同种子在不同 ecology/模型间保持配对。

```python
import numpy as np

def crossed_paired_ci(gain, bootstrap_seed=20020):
    # gain.shape = [3 training replicates, ecologies, 96 original seeds]
    # 四座位已先按相同 seed/seat/order 配对并求均值。
    assert gain.ndim == 3 and gain.shape[0] == 3 and gain.shape[2] == 96
    assert np.isfinite(gain).all()
    rng = np.random.default_rng(bootstrap_seed)
    boot = np.empty(10_000)
    for b in range(len(boot)):
        reps = rng.integers(0, gain.shape[0], gain.shape[0])
        seeds = rng.integers(0, gain.shape[2], gain.shape[2])
        # 同一 seeds 索引跨所有 ecology 共用，保持评测配对相关性。
        boot[b] = gain[reps][:, :, seeds].mean()
    return float(gain.mean()), np.quantile(boot, [0.025, 0.975]).tolist()
```

另逐个训练 replicate 报告按评测种子聚类的区间。三个训练种子仍是小样本，明确该局限，
不能把 34,944 个评测对局包装成数万个独立训练实验。

**探索干预成立（本轮候选证据，不是晋级）必须全部满足：**

1. 所有工程、完整性、样本预算和种子隔离检查通过。
2. B−A 的混合桌排名改善点估计 ≥0.10，配对 95% 区间下界 >0。
3. B−D0 的同一指标也满足点估计 ≥0.10、区间下界 >0。
4. 三个 B−A replicate 至少两个主指标点估计 >0，且没有一个 <−0.10。
5. B−A 和 B−D0 在 M1、M2、M3、M4、M13 各控制组合均通过结果非劣检验：
   排名改善的区间下界 ≥−0.10，首位率差区间下界 ≥−0.03。
6. M7–M12 每个混合组合中 B−D0 排名点估计 ≥−0.10，且 13 组合等权 B−D0
   排名改善区间下界 ≥0；不能靠少数组合掩盖实际明显退化。

这些是预先登记的交集门槛；不从大量次要指标中任选显著项作为成功。
分差/VP 和生产统计不能推翻核心失败。次要分层不宣称经过多重检验校正的确认结果。
非劣区间不够窄意味着证据不足，不能说“没有显著退化所以通过”。

若 A−D0 混合桌排名改善点估计 ≥0.10、区间下界 >0，且 A 相对 D0 满足上述控制非劣与
逐混合组合/整体保留要求，但 B−A 不通过：报告 `LONG_TRAINING_SIGNAL_ONLY`，不能称探索干预成功。
若 B−A 通过但 B−D0 或保留能力不通过：报告 `TRADEOFF_OR_INSUFFICIENT`。
若 B 全部门槛通过：`ROLE_EXPLORATION_REPLICATION_CANDIDATE`，仍须后续独立复验及用户晋级决定。
其他完整结果为 `NO_SUPPORTED_IMPROVEMENT`，不为追求正结果追加预算。

```python
EXECUTION_STATUSES = {"COMPLETE", "INCOMPLETE", "INVALID", "BUDGET_INSUFFICIENT"}
LEARNING_STATUSES = {
    "ROLE_EXPLORATION_REPLICATION_CANDIDATE", "LONG_TRAINING_SIGNAL_ONLY",
    "TRADEOFF_OR_INSUFFICIENT", "NO_SUPPORTED_IMPROVEMENT", "NOT_ASSESSED",
}
# 运行开始时的真实初始状态，不是完成声明：
initial_status = {
    "execution_status": "INCOMPLETE",
    "learning_evidence_status": "NOT_ASSESSED",
    "promotion_status": "NOT_AUTHORIZED",
}
```

## 6. 解释性诊断：不进入奖励与门槛

所有 13 组合记录七种角色选择分布与训练/评测角色熵；对以下公开条件做固定分层：
生产能力与占用、是否仅焦点有产能、双方既有库存、商品供应、剩余角色、Governor 和后续
选角顺序、船位/贸易限制、已触发终局标记。不能用对手秘密 VP 预测其偏好。

“仅焦点有产能”的比较必须明确当前公开理论产能，不能含隐藏牌堆或未来殖民者配置。
可报告条件覆盖及自然收益路径，不能把启发式“expected_actual”当真实生产。

机制分层至少 50 个原始对局种子才报告其区间作为解释性证据；不足时描述且标未覆盖。
此门槛只限制机制解释，不影响完整终局主指标，也不会要求各层生产频率达到某个数值。
需要时复用 F19 的只读追踪方式，禁止追踪器调用 act/RNG/step 或把特征传回策略。

## 7. 实现位置与不可复用边界

拟新增：

- `scripts/stage_f20.py`：协议、sidecar、角色熵 updater、状态保存、时间预算。
- `scripts/train_stage_f20.py`：`preflight / pilot / train / all`。
- `scripts/evaluate_stage_f20.py`：`dev / holdout / summarize`。
- `tests/training/test_stage_f20_training.py`、`test_stage_f20_evaluation.py`。
- `configs/ppo_stage_f20_role_exploration.json`：白名单继承并显式列出全部固定值。

不要改 F14 的 1.4M 上限后直接运行其主入口；F20 自己维护新计数、协议和目录。
不重构 F16–F19，不修改核心引擎或正式 schema。允许复用 F4 collector 的现有 hooks；
F18 的历史 `source_identity()` 会扫描整个 `src/puerto_rico` 目录，故 F20 新模块置于
`scripts/`，避免仅新增文件就令 F18/F19 历史输入指纹失效；此处以 G1 实测修订原目录建议。
新增诊断字段放 F20 sidecar，不能塞入策略 observation。

拟运行产物：`runs/ppo_baseline/stage_f20_role_exploration/`，含 manifest、frozen_plan、
seed_manifest、checkpoint/run-r{0,1,2}-{A,B}、dev、holdout、timings、checkpoints、missing。
不同 pilot/formal 目录与身份，父模型只读。

## 8. 检查点：轻量模型必须依次执行

### G0：仓库、授权及冻结输入

读根目录 AGENTS；检查 Git branch/status/remote；从本设计提交建
`codex/stage-f20-long-ppo-role-exploration`，已有则检查一致后继续。
归档实际执行版 Prompt，重新取最大编号+1，不覆盖本设计 Prompt/Report。
创建一次性计时 manifest；核对 D0、旧模型、registry、规则与 schema 哈希。
检查报告 39/44 及 F19 integrity；F19 INSUFFICIENT 是背景，不伪装为训练前证据通过。
执行权限来自用户对本新计划的明确实施指令，而不是扫描历史报告的 PASS 文本。

### G1：最小实现与仪器验收

必须通过：

| 测试 | 固定要求 |
|---|---|
| A 等价 | 相同 rollout/RNG/Adam 状态时，与现有 PPO loss、梯度、更新参数一致 |
| 单因素 | extra=0 后 A/B 等价；B 只改变角色样本的熵梯度 |
| 角色中立 | 交换七个角色 logits/合法 mask 的语义映射，熵目标不变；不得特判 Craftsman |
| 不看生产 | 在同一角色 mask 下改变公开产能，不改变 extra 系数；无产能状态也允许探索 |
| 正确标签 | codec mask 标记与采样前 CHOOSE_ROLE 一致；验证 post-step hook 错位场景 |
| 掩码/数值 | 非法概率为零；单一合法动作熵为零；空 mask/NaN/Inf 必须失败 |
| 退火 | 0%、20%、50%、80%、100% 及恢复边界值正确；末段额外系数为零 |
| On-policy | stored old_logprob 与实际采样分布一致；不补入 F19/强制动作轨迹 |
| Sidecar | step/env flatten、mini-batch shuffle、恢复后索引全部一致 |
| 恢复 | 连续两个 update 与保存/跨进程恢复后第二个 update 参数、Adam、RNG、对局相同 |
| 对手/信息 | frozen hashes 不变；改变隐藏牌堆或对手秘密 VP 不改变当前公共输入 |
| 座位安排 | 每 seed 恰四焦点座位，12/96 seeds 覆盖全部不同相对对手排列 |
| 统计 | 相同策略差为零、增加同 seed 重复行不增独立簇；三训练种子维度不能丢失 |
| 预算 | 重启计时不变；截止后不派发；不完整六运行不能生成成功结论 |

小批真实 PPO 和完整对局 smoke 都要跑，不能用纯静态测试替代。源码与配置通过后冻结哈希。
工程错误立即中止，保存失败清单；不换 RandomBot、不吞异常、不改算法绕过恢复失败。

### G2：吞吐 pilot 与样本量锁定

按第 3、4 节固定 pilot 数量与进程配置执行，记录每阶段墙钟和样本/秒。
计算最大可行 N，冻结预算证明及 dev/holdout 完整清单；若最小档不够，输出
BUDGET_INSUFFICIENT，不自动减少三个训练种子或独立留出规模。
pilot 后重新加载 D0 权重和 Adam，为六个正式运行初始化独立但成对的 RNG；不带入 pilot 权重。

### G3：六个正式长期训练与开发曲线

每个运行按相同 N/4、N/2、N 记录。生产/角色频率不作停止条件；训练 reward 曲线不作晋级证据。
只在工程异常、信息边界失败或时间截止时停止。监控 PPO approximate KL/clip fraction、
梯度 norm、熵与参数有限性；数值有限但表现较差也照预定 N 完成，不临时降学习率救某一臂。
本轮 approximate KL、clip fraction 和梯度 norm 的有限值仅记录，不另设临时停止阈值；
不得由执行模型自行把“大”“异常”解释成新门槛。非有限值、非法动作、空 mask、
信息泄露、身份/恢复失败立即按工程 INVALID 停止；纯时间不足按 INCOMPLETE 停止。
所有 checkpoint/恢复快照原子写入，路径含 replicate/arm/样本量；不覆盖 D0 或历史 checkpoint。

### G4：独立留出与规范化判定

六个正式模型均到 N 且工程通过后，固定其哈希才解封 HOLDOUT。
运行 34,944 个唯一对局（含 D0 一份）；记录完整 seed/seat/order/模型键，分片恢复只补缺失。
按第 5 节统计，全部臂/重复/组合都报告；不得挑某个训练种子或中途 checkpoint。
任何核心数量不足输出 INCOMPLETE/NOT_ASSESSED；诊断覆盖不足与终局完整性分别报告。

### G5：验证、计时、归档与 Git

执行新增测试、全量 pytest、Ruff、mypy、compileall、10 局随机 smoke、两个跨进程回放；
规则引擎不变，不重跑千局规则验收。pytest 的临时与 cache 目录置于 runs/f20_*。
另核对同进程/跨进程训练恢复、父模型/历史产物哈希、目标样本量、更新次数、缺失清单。

```text
python -m pytest -q --basetemp runs/f20_pytest_tmp -o cache_dir=runs/f20_pytest_cache
python -m ruff check src tests scripts validation
python -m mypy src --cache-dir runs/f20_mypy_cache
python -m compileall -q src scripts tests validation
python scripts/play_random_games.py --games 10 --seed 0
python scripts/validate_cross_process_replay.py --games 2 --seed 0
```

对本轮新增/改动 Python 文件运行 `ruff format --check`；不顺手重排旧文件。

最终报告必须包含：六个运行训练曲线/实际 N/更新数；全部主比较与保留门槛；独立留出覆盖；
所有失败/缺失/预算停止；硬件、进程/线程数、吞吐；各阶段实际开始结束和秒数；
正式运行总墙钟与全任务墙钟；模型/输入哈希；三类独立状态；Git 提交、推送和工作区状态。

每个 G 检查点保存完成项、证据路径、缺失项和下一条命令。长运行只看紧凑进度与日志尾部。
恢复先读 manifest/frozen_plan/checkpoints/missing，禁止重复试跑、重新选 N 或重复解封留出。
Prompt/Report 按实际最大编号递增；只提交相关代码/测试/文档，保留已有未跟踪历史文件。

## 9. 方法来源与证据限制

PPO 的策略目标、价值损失和熵奖励可组合；见 [PPO 原论文，第 5 节式 (9)](https://arxiv.org/pdf/1707.06347)。
本方案的“仅角色样本增加熵及固定退火”是新的项目实验选择，不是该论文证明有效的配方。
0.04 额外系数是预登记试验参数，不是从 F19 优势或生产收益拟合出来的最优值。
本轮不搜索系数，也不同时试奖励、表示、梯度投影或课程干预。
