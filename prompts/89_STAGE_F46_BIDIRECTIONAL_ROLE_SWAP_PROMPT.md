PLEASE IMPLEMENT THIS PLAN:
# F46：冻结H/C的双向角色选择替换实验

## 1．目标、执行模型与固定窗口

本轮检验：**F45中C相对H的X01退化，是否可以通过替换“选择角色”决策模块得到缓解，并在反向替换中复现损害。**

不训练新权重，不重新挑选checkpoint，不比较K，不选冠军，不运行CONFIRM，不自动晋级。H继续推荐，F21继续默认。四张诊断桌的结果不能扩展为28桌整体实力结论。

**绝对截止：北京时间2026年10月20日中午12:00，全部本轮归属进程实际退出。**

规划起点采用首次已核验时间：**2026年10月19日20:22:12，北京时间**；若能恢复更早的本次请求时间，采用更早时间。规划、开发、测试、计算及收尾均计入窗口，不在实施或评测启动时重新计时。

**推荐执行模型：GPT-6.1 Sol／xhigh，Standard速度。** 本轮新增逻辑集中在策略路由、身份绑定及配对统计，适合在明确规格和核心代码基础上实施。官方将Sol6.1定位于较低成本的复杂工作，并支持xhigh；这一推荐不保证其耗时或正确性。[官方模型说明](https://developers.openai.com/api/docs/models/gpt-6.1-sol)

进入实施和每次接续时读取实际模型配置；不匹配时只允许只读监督、证据保全及安全收尾，不自动切换模型。

额度采用实际查询：

- 本次规划读数：周额度已用32%，剩余约68%，Pro；该读数不能替代实施时查询。
- 开始、源码冻结、正式准入和收尾查询真实额度；开发期间额外查询最多每小时一次。
- 以保留至少50%周额度为目标；达到40%停止可选开发，达到45%仅必要监督与安全交付。
- 不购买额度、不使用免费重置，不把API价格或本地运行时长换算为订阅额度百分比。
- 已准入的本地驱动按冻结协议完成或安全停止。

## 2．固定科学设计与解释规则

### 策略条件

使用原H和F45三个C正式终点，形成以下10种条件：

| 条件 | 选择角色 | 所有其他决策 | 数量 |
|---|---|---|---:|
| H | H | H | 1 |
| Cₛ | Cₛ | Cₛ | 3 |
| HCₛ | H | Cₛ | 3 |
| CHₛ | Cₛ | H | 3 |

`s=0、1、2`。只有4份实际模型权重，组合策略不产生新权重。

替换仅发生在`DecisionKind.CHOOSE_ROLE`。生产、建造、运输、殖民者分配等阶段内决策均属于“其他决策”，不能因为处于某个角色阶段而一起替换。

仅焦点玩家使用组合策略。三位对手、桌模板、轮转、信息边界及确定性合法动作选择全部沿用原评测。每次决策只调用被选择的模型，不增加温度、随机采样或额外影子推理。

### 桌、种子和规模

固定四桌：`X01`、`X02`、`M13_EXPERT_TRIPLE`、`D01`。其中单桌`M13_EXPERT_TRIPLE`不能代表整个M13组。

| 阶段 | 固定规模 | 局数 |
|---|---|---:|
| CAL | 10条件×4桌×4种子×4座位 | 640 |
| 正式X01 | 10条件×64种子×4座位 | 2,560 |
| 正式其他三桌 | 10条件×3桌×32种子×4座位 | 3,840 |
| 正式合计 | 1,600个四座位任务 | **6,400** |
| 科学训练 | 无 | **0更新** |

工程、CAL、正式种子空间分别隔离。扫描历史已用及预留种子，包括失败窗口；未知格式或解析失败拒绝准入。

正式分配64个新评测种子，X01使用全部64个，其他桌使用固定前32个。每桌所有条件共享种子和四座位轮转，每局重新初始化环境及对手。CAL另用4个独立种子，不并入正式结果。

### 统计

两个主指标固定为X01首位率差：

```text
救回效应 R = mean_s[首位率(HC_s) − 首位率(C_s)]
损害效应 D = mean_s[首位率(H) − 首位率(CH_s)]
```

正值分别表示换回H角色选择有帮助、换入C角色选择有损害。

同时报告：

- 每个C终点的R、D及对应名次增益。
- 新评测种子上的H−C差距。
- 交互项`R−D`。
- 三张对照桌的同类结果。
- 名次分布、首位、并列末位、原生第四名。
- 角色频率、生产、运输等行为计数，仅作辅助解释。

四座位先平均。主要区间固定三个已有C终点，仅重采样评测种子；10,000次，RNG46046，linear 95%描述区间。各条件共享同一抽样矩阵，H只存一份。另报告交叉重采样三个训练重复的探索性敏感性分析，不能将共享H视作三个独立模型。

名次和布尔指标从原始整数提取；点估计、零值和符号在除法前判断。独立审计采用Python整数／Fraction及独立次数权重实现，不调用主统计函数自证。

正式数据完整且G5通过后才解封效果；不读取部分效果决定停跑、补种子或换桌。

### 结果解释

以下是预先固定的研究决策标准，不是统计功效保证：

| 完整结果 | 结论及后续方向 |
|---|---|
| R、D均≥5个百分点，两个主要区间下限均>0，三个重复方向均为正 | 优先设计角色状态保留训练 |
| 仅R明显为正 | H角色选择可帮助C，但模块交互仍需考虑 |
| 仅D明显为正 | C角色选择会损害H，尚未证明换回H即可修复C |
| 两者弱、区间宽或方向不一致 | 机制证据不足，不直接进入角色专属训练 |
| 新种子上的H−C退化未复现 | 明确报告未复现，不更换种子寻找预期结果 |

干预结果只证明对应组合策略的对局效应，不证明某个单独动作错误，不宣称角色选择是唯一原因。下一实验仅提出建议，不自动启动。

## 3．工程接入、核心代码与验收

### 新协议和历史保护

```text
protocol = stage_f46_bidirectional_role_swap_v1
scope = FROZEN_POLICY_MECHANISM_EVALUATION
branch = codex/stage-f46-bidirectional-role-swap
base_commit = 277ca5775a817233ce6c1dcdfe6cd0ba5cbb0c2a
```

实施时从上述已核验提交创建独立受管worktree，使用工具实际返回目录。输出仅进入新worktree：

```text
runs/ppo_baseline/stage_f46_bidirectional_role_swap
runs/engineering_validation/stage_f46_bidirectional_role_swap
```

F45及更早checkout、源码、运行资产、窗口、预算和失败凭证保持只读。继承原历史SHA，再补入F45冻结源码、结果和收尾资产；不得重新生成旧基线掩盖变化。

历史物理测试如需临时目录，仅允许预先登记：

```text
runs/f27_f46_g1_attempt01_pytest_tmp
runs/f27_f46_g5_attempt01_pytest_tmp
```

H权重绑定：

```text
4C3BC648F248D7411A5F7F6AD6C448CB6060466BD5C1AB9A9D00DC14FC38C7EA
```

三个C必须来自F45正式终点收据，各新增262,144样本、128更新；逐项核对checkpoint、配置、schema、模型身份及事务链，不通过文件时间或表现选择模型。

每个组合条件绑定：

```text
role_checkpoint_sha
other_checkpoint_sha
routing_rule_version
```

新上下文显式传递workspace、输入／输出根、窗口、截止、种子及源码身份。公共游戏规则和服务API不变。禁止修改运行时全局变量、冒用F45身份或调用旧生产入口绕过范围限制。

新manifest只记录静态规格，并明确动态状态来源；window、lease、状态及交付凭证做一致性检查，不能继承旧截止或过期`NOT_RUN`。F45原件不改写。

### 给Sol6.1／xhigh的核心代码

以下为路由核心草案，须接入新上下文并通过G1，不能当作完整驱动或已验证实现。

```python
from collections import Counter
from dataclasses import dataclass
from typing import Any

from puerto_rico.core.decisions import ActionMask, DecisionRequest
from puerto_rico.core.enums import DecisionKind
from puerto_rico.rl.crossplay import PPOModelPolicy


@dataclass(frozen=True)
class FrozenSource:
    model_id: str
    checkpoint_sha256: str
    policy: PPOModelPolicy


class RoleSplitPolicy:
    """Route CHOOSE_ROLE separately; invoke exactly one frozen policy."""

    def __init__(
        self,
        role_source: FrozenSource,
        other_source: FrozenSource,
    ) -> None:
        self.role_source = role_source
        self.other_source = other_source
        self.calls: Counter[str] = Counter()
        self.route_calls: Counter[str] = Counter()

        for source in (role_source, other_source):
            digest = source.checkpoint_sha256
            if (
                len(digest) != 64
                or any(c not in "0123456789abcdefABCDEF" for c in digest)
            ):
                raise ValueError("invalid checkpoint SHA")
            if source.policy.device != "cpu":
                raise ValueError("resource configuration differs")
            if source.policy.model.training:
                raise ValueError("model must be in eval mode")
            if any(p.requires_grad for p in source.policy.model.parameters()):
                raise ValueError("parameters must be frozen")

    def act(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_action_mask: ActionMask,
    ) -> int:
        if not isinstance(decision.kind, DecisionKind):
            raise ValueError("unknown decision kind")
        if not any(legal_action_mask):
            raise ValueError("empty legal mask")

        is_role = decision.kind is DecisionKind.CHOOSE_ROLE
        source = self.role_source if is_role else self.other_source

        action = source.policy.act(
            observation, decision, legal_action_mask
        )
        self.calls[source.model_id] += 1
        self.route_calls["role" if is_role else "other"] += 1

        if (
            type(action) is not int
            or not 0 <= action < len(legal_action_mask)
            or not legal_action_mask[action]
        ):
            raise ValueError("illegal action")
        return action


def make_conditions(
    sources: dict[str, FrozenSource],
) -> dict[str, RoleSplitPolicy]:
    if set(sources) != {"H", "s0C", "s1C", "s2C"}:
        raise ValueError("source set differs")

    h = sources["H"]
    result = {"H": RoleSplitPolicy(h, h)}
    for s in range(3):
        c = sources[f"s{s}C"]
        result[f"C{s}"] = RoleSplitPolicy(c, c)
        result[f"HC{s}"] = RoleSplitPolicy(h, c)
        result[f"CH{s}"] = RoleSplitPolicy(c, h)
    return result
```

装载器必须先核验实际文件SHA及配置，严格加载，再执行`eval()`和`requires_grad_(False)`。代码中的SHA格式检查不能替代内容核验。

每个worker可共享只读网络，但条件计数器独立。任务工厂必须拒绝未知标签，不能落入旧策略工厂的RandomBot默认分支。

### G1/G5与重点场景

G1、G5各执行一次完整12命令：

1. 历史物理测试源及新协议全量pytest。
2. Ruff。
3. 格式检查。
4. src mypy。
5. 执行脚本mypy。
6. compile。
7. 随机整局。
8. 跨进程回放。
9. 真实运行／恢复／等价／安全仪器。
10. 独立仪器postcheck。
11. 前端测试。
12. 前端构建。

保留历史必要断言；历史训练仪器产生的更新只计入工程，不计作科学训练。新增必验：

- H/H与原H、C/C与原C逐动作、终局和RNG等价。
- HC、CH只按决策类型路由，每次只调用一个来源。
- 未选中模型不推理、不消耗随机数；模型权重前后不变。
- 全部决策类型、合法mask、错误模型／SHA／种子／座位／轮转、缺片及重复拒绝。
- 中断恢复后的四座位任务与未中断执行等价。
- 原始整数统计、负零、精确抵消、顺序置换、共享H及独立抽样权重。
- driver崩溃、PID复用、UNKNOWN、Job退出及observer自身退出。
- 审计错误包含完整字段路径、期望值、实际值及误差。

开发期定向失败可修复并保留证据；完整G1或G5失败不循环重跑，转失败交付。G1通过后冻结所有执行源码，本地提交及逐Git blob核验通过才准入。

### 原片、回放和审计

正式每桌`seed_index 0..7`、全部10条件和4座位保存完整轨迹，共1,280局，属于正式子集；CAL对应`0..1`，320局。轨迹内所有角色选择完整记录，不能只保留首4／末4。

全部6,400局保存任务身份、终局整数、来源调用计数、事务收据及原片SHA。独立审计核验全量原片、统计和事务链，并重新验证固定1,280局的动作／语义双路径回放。

数值审计与历史SHA分别发布凭证。数值失败但身份可信、时间足够时仍完成历史核验；身份或源码异常停止相关计算。

## 4．预算、调度与安全截止

资源固定CPU最多4worker，每worker一条Torch线程。CAL最多900秒，只读取完整性、耗时和资源。

CAL完成后只冻结一次正式预算：

```text
T_eval = max(
    6000,
    CAL完整墙钟 × 10,
    Σ[各桌各条件正式任务数 × 对应CAL最慢四座位任务耗时] / 4
      + 900
)

T_g5 = max(9000, 1.25 × 完整G1墙钟)

required = 1.25 × T_eval
           + T_g5
           + 1800  # 统计
           + 5400  # 独立审计、回放及历史SHA
           + 900   # 报告交付
           + 900   # 在途收尾
```

X01每条件正式任务数为64，其余各桌为32。必须使用本轮同资源CAL计时；资源不可比、计时缺失或异常拒绝准入。

已知下限为25,500秒，即7小时05分，不是本轮实测预测。

准入条件：

```text
now + required ≤ 2026-10-20 11:00:00+08:00
```

CAL启动前另预留900秒及完整后续预算。预算不足不缩规模、不删验收、不重新估算凑准入、不改跑其他实验。

| 北京时间 | 最晚要求 |
|---|---|
| 19日22:30 | 开发及定向测试结束，进入唯一完整G1 |
| 20日00:45 | G1通过、源码提交冻结及本地门槛通过 |
| 20日01:15 | CAL结束 |
| 20日01:30 | 正式预算分支确定 |
| 20日11:00 | 正式评测、G5、统计、审计及报告主体完成 |
| 20日11:45 | 禁止启动新网络操作 |
| 20日11:55 | 交付及内容postcheck完成 |
| 20日11:59 | 最终回收完成 |
| **20日12:00** | **全部本轮归属进程实际退出** |

阶段使用冻结lease，提前完成立即推进；更早的预算或lease截止优先，不等待表中时刻。

唯一驱动顺序：

```text
prepare → G1 → source_gate → CAL → 一次预算准入
→ 正式评测 → G5 → analyze → independent_audit
→ deliver → postcheck → 外部退出核验
```

唯一driver、独立observer、guardian、worker watchdog及私有kill-on-close Job负责实际停机。初始化≤300秒，完整四座位任务≤900秒，并受剩余lease限制；正式阶段完成期限前900秒停止新派发。

恢复只接受同窗口、冻结源码、完整事务及身份匹配的检查点。UNKNOWN、身份、源码和数值异常不能当普通重试。writer不能自证退出；observer验证writer及其Job退出，observer自身退出由聊天侧外部原生快照证明。

## 5．监督、归档与完成判定

实施时复用暂停的`f39-f41`心跳，更新为F46每30分钟只读监督；旧17个保持暂停。只在阶段变化、失败、完成或需操作时通知。读取失败必须明确报告，不能称为无变化；心跳不承担停机。

额度准入请求由驱动发布，聊天侧提供新API观测，绑定实际时间和原始证据，独占新建，不覆盖。等待最多35分钟且不得越过阶段截止；模型不匹配、额度未知或未及时收到观测均不能放行。

本窗口普通push最多两次，各30秒，分别用于源码和终局报告；失败记录`PUSH_PENDING`。本地提交和源码身份通过即可满足代码备份门槛，远程成功不是计算前提。禁止强推，不修改main、Tag、H1、原33个受保护文件或用户服务。

模型、原片和轨迹保存在本地ignored资产中，提供SHA索引，不称为GitHub模型备份。

按实际最大编号加一归档，目前预计Prompt89、Report103起。交付记录：

- 10条件的模型来源、完整性和全部预定统计。
- 工程、CAL、正式局数、实际推理调用及额外推理计数。
- 阶段耗时、预算、异常及解释规则对应结论。
- 本地提交、远程状态、未提交文件、历史保护和外部退出证据。
- 未启动、预算拒绝、执行不完整与完整负结果分别标记。

只有完整6,400局、全部必要验收、独立审计、交付核验和外部退出证明全部通过，才标记F46 `COMPLETE`。完整无效或负向干预结果可以是已完成的科学实验，不能因此改写为执行失败，也不能因安全回收成功将执行失败改为PASS。

成功或失败分支完成证据交付和全部安全核验后，暂停本心跳；不自动开启下一实验。
