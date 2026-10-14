PLEASE IMPLEMENT THIS PLAN:
# F36–F38 夜间计划：接入已确认模型 H、诊断局部退步、从 H 继续训练并独立确认

## 一、目标、授权与执行边界

本轮交付三个结果：

1. 在人机对战中新增可手动选择的 **F32 s0U（H）**，保留 F21 默认设置和既有对局。
2. 利用已有完整 DEV 结果，解释上轮六个新模型未通过保护线的原因。
3. 从 H 出发，执行**最多一轮、三个种子、两臂配对课程实验**，筛选并独立确认是否存在超过 H 的新候选 N。

**绝对截止：北京时间2026年10月17日08:00，允许提前完成，不允许延期。**

- 执行代理固定为 **GPT‑6.1 Sol / xhigh**；每次接续从实际 `turn_context` 或只读线程配置核验。当前规划回合实测为 **GPT‑6 Astra / high**，正式实施前必须切换并重新核验，不能用文字声明代替配置证据。
- 新协议：`stage_f36_f38_h_continuation_v1`。首次实际实施记录新协议 T0；暂停、恢复、修复均沿用该 T0。已关闭的 F33–F35 窗口、结果和预算保持原样，不能复用其启动许可。
- 使用开发分支 `codex/stage-f36-f38-h-continuation`。优先使用独立受管 worktree，保留原 checkout 和历史冻结源码。
- 历史模型与原始结果通过冻结的绝对 `asset_root` 只读访问；本轮输出写入独立运行目录，不能将历史 `runs` 整体映射为可写输出目录。
- 不修改 main、Tag、H1，不自动合并、部署或把 N 加入游戏列表；不消费真人数据，不改变睡眠设置，不启动旧心跳。
- H 的可选接入是本次明确授权的功能；它不等于修改默认冠军。研究候选保持 `promotion_status=NOT_AUTHORIZED`。

固定流程：

```text
配置、窗口、历史终局与H身份核验
→ F36：H可选接入＋已有DEV诊断
→ 完整G1、本地提交及源码准入
→ Pilot／CAL
→ 一次冻结正式预算
→ F37：六路配对训练
→ 完整DEV、方法筛选、唯一N选择
→ 有N才执行F38完整CONFIRM
→ 完整G5
→ 最终确认统计、独立审计
→ 报告、备份、交付、独立停机复核
→ 暂停本轮心跳
```

下述核心代码是实现要求，**不构成完整程序或工程验收通过**；生产计算必须等待完整接入、测试、提交及准入核验。

## 二、F36：H可选接入与已有数据诊断

### H 身份和人机接入

H 固定为 F32 正式 s0U：

- 检查点：`stage_f32_frozen_state_rehearsal/formal/s0U/milestone_000262144.pt`。
- 检查点 SHA256：`4C3BC648F248D7411A5F7F6AD6C448CB6060466BD5C1AB9A9D00DC14FC38C7EA`。
- 已确认身份：`A44365A9BE246AFE4F372B2F01F4B0C5D7B536238CBF70ADFDE3B3070A5DA529`。
- 配置、规则、observation/action/PPO schema 均从已审计清单和检查点交叉验证，不能仅验证模型文件。
- 实测 H 保存完整 Adam，累计样本数 `3,135,008`、更新数 `1,537`；工程准入时还须验证所有参数对应的 Adam 状态、计数及数值完整性。

扩展现有 `FrozenPolicyProvider` 和会话存储，不新建第二套游戏系统：

- 服务端仅允许 `F21_r0A`、`F32_s0U` 两个固定模型 ID；浏览器不能提交文件路径或任意检查点。
- `POST /api/human-games` 增加可选 `model_id`；省略、空对象或无请求体继续使用 F21。未知 ID 明确拒绝。
- 新增只读模型列表接口，返回展示名称、是否默认、是否可用；不暴露本地路径。
- 每局三个模型座位使用同一选定模型，开局后不能更换。
- 恢复必须按会话原有 `model_identity` 选择 provider，再核验完整身份；不能按当前页面选择或默认模型恢复。
- 旧 F21 会话、日志和回放格式继续可读，不批量改写历史文件。
- 前端增加“F21 r0A／F32 s0U（已独立确认）”选择，默认 F21；玩家名称、加载错误和对局横幅跟随实际模型。
- 模型缺失、哈希错误或 schema 不符时明确报错，不切换其他 Bot。
- 使用临时测试目录和独立本地端口验收；测试结束回收服务，不替换正在运行的用户服务。

身份解析核心：

```python
def resolve_session_provider(manifest, registry):
    identity = manifest["model_identity"]
    model_id = identity["model_id"]
    if model_id not in registry:
        raise ValueError("unknown saved model")

    provider = registry[model_id]
    # identity() 重新核验检查点、配置及对应 schema。
    if provider.identity() != identity:
        raise ValueError("saved model identity mismatch")
    return provider
```

现有注入测试 provider 的方式保留；生产注册表不能接受客户端注入。

### 诊断范围与产物

诊断累计上限 **90分钟**，计入工程六小时窗口。

只读取 F34 已完成的 DEV 原片、已审计汇总和训练课程计数；不重复旧 bootstrap，不生成新诊断对局，不读取真人记录。先完成原片数量、唯一性及哈希核验，再分析效果。

固定输出：

- 六个终点分别相对 F21、H 的逐桌名次增益、首位率差、名次分布和终局分差。
- 按 M13、X9、模型池6桌汇总损失集中位置。
- 首位率损失超过5个百分点的桌，标明在同一臂三个种子中出现几次。
- 对照真实 learner 样本占比，检查覆盖变化与结果退步是否同时出现。
- 使用原片已有的角色计数、公开机会和行为统计解释关联；没有保存的动作轨迹标为不可获得，不编造回放或因果结论。

诊断只提供解释和后续研究线索。**本夜训练方案已经固定，不根据诊断临时改变奖励、教师、学习率、训练规模或课程权重。** 输入完整性失败则停止依赖该输入的阶段。

## 三、F37：从H开始的唯一配对课程实验

### 固定设计和规模

| 项目 | C：原课程 | B：均衡课程 |
|---|---|---|
| 起点 | H权重及完整Adam | 相同 |
| 冻结教师 | H | 相同 |
| 课程 | F31-U原课程＋20%原冻结模型池 | 原28桌真实learner样本等权 |
| 学习率 | 0.000075 | 相同 |
| 教师约束 | 全决策等权 `0.10 × KL(H‖learner)` | 相同 |
| 网络、schema、奖励、PPO | 保持原配置、`terminal_rank` | 相同 |
| 温度／额外角色熵 | 1／0 | 相同 |

原冻结对手池保持原身份，不能把池中的 F21 模型偷偷替换成 H。H 在本轮只作为共同起点、教师和评测基准。

- 三个独立训练种子，各配对 C/B，共六路。
- Pilot 每路32,768样本、16次更新，合计 **196,608样本／96次更新**。
- 正式每路524,288样本、256次更新，合计 **3,145,728样本／1,536次更新**。
- 正式重新加载 H，不能继承 Pilot 权重、Adam、RNG 或课程状态。
- 正式终点累计计数应为每路 **3,659,296样本／1,793次更新**；同时独立记录本轮新增计数。
- 八次全六路65,536样本屏障，保存48个里程碑；中间点只用于恢复和审计，不进入候选筛选。
- 四 worker、每个一条 Torch 线程，固定两波：`s0C/s0B/s1C/s1B`，随后 `s2C/s2B`。
- 两臂每个种子共享规定的随机种子起点，但课程不同导致后续轨迹不同，不声称逐动作随机轨迹完全配对。

复用已经验证的 U 更新数值路径：

```python
# 在验证H文件身份、配置和Adam完整性后：
payload = load_checkpoint(h_path, learner, optimizer, h_config)

assert payload["global_env_steps"] == 3_135_008
assert payload["update_count"] == 1_537
assert all(g["lr"] == 0.000075 for g in optimizer.param_groups)

# 新实验只重置RNG、活动对局、课程与新增计数。
seed_everything(new_training_seed)

teacher.eval()
teacher.requires_grad_(False)

updater = F31PPOUpdater(
    model=learner,
    config=config,
    optimizer=optimizer,
    reference=teacher,
    role_coefficient=0.10,
)
```

加载后必须核对 learner 与 H 的模型、完整 Adam 摘要一致，以及 teacher 与 H 权重一致；构建 teacher 不得推进 learner RNG。不能直接沿用旧入口硬编码的 F21 步数、配置检查或教师路径。

B 复用实际样本计数调度：buffer 写入后即时计数，再处理结束和新开局；按累计样本最少、活动局数最少、固定桌序选择。每桌独立座位与对手顺序轮转。正式终点每桌占比必须满足 **1/28±0.005**，不补样本凑比例。

### CAL、DEV与唯一N

所有新增种子通过现有分配器生成，并排除历史使用和预留空间，包括 F33–F35、工程仪器及本轮其他阶段。种子清单一次冻结。

- **CAL**：P=F21、H、Pilot C0/B0，最多4模型×37桌×6种子×4座位＝**3,552局**；只读完整性和耗时。
- **DEV**：P、H及六个正式终点，8模型×28桌×32新种子×4座位＝**28,672局**。相较上轮增加种子数，降低小样本逐桌筛选的波动；规模从一开始固定，不能事后追加。
- 完整 DEV 提交前不读取部分效果。
- B−C 方法筛选：整体名次增益≥0.03、至少2/3重复为正、每个重复≥−0.10。交叉 bootstrap 10,000次、RNG `37037`，报告95%描述区间；区间包含零时不能宣布课程方法已获确证。
- C始终可选；B仅在方法筛选通过后可选。
- 每个候选须分别相对 H、P 通过原点估计保护线：整体≥0.05、每大类≥−0.10、每桌名次≥−0.25、每桌首位率差≥−0.05。
- 合格者按“相对H整体增益降序、相对H最差大类增益降序、固定模型ID升序”选唯一 N；无人合格则 N 缺席，不再训练或换标准。

选择核心复用既有、经验证的点估计内核：

```python
def select_n(model_ids, scores_vs_h, scores_vs_p, method_pass):
    if set(model_ids) != set(scores_vs_h) or set(model_ids) != set(scores_vs_p):
        raise ValueError("candidate set mismatch")

    eligible = []
    for model_id in model_ids:
        h = scores_vs_h[model_id]
        p = scores_vs_p[model_id]
        if h.identity != p.identity:
            raise ValueError("candidate identity mismatch")
        if model_id.endswith("B") and not method_pass:
            continue
        if h.eligible and p.eligible:
            eligible.append(h)

    return choose_candidate(eligible)
```

接入层验证完整六模型ID、两侧摘要身份、28桌顺序和13/9/6大类分区；不能用缺失模型或身份异常冒充“不合格”。

## 四、F38：一次独立确认与最终选择

有 N 时，一次冻结 P/H/N 的检查点、配置、schema 和角色映射；只确认这个 N。没有 N 则跳过确认游戏，继续 G5、审计和交付。

CONFIRM 固定为3模型×37桌×96全新种子×4座位＝**42,624局**。37桌沿用上轮清单；其中九张组合已被上轮研究观察过，本轮只能称为**新种子独立确认**，不能称为全新未知组合。

- 名次方向：`baseline_rank - candidate_rank`。
- 首位率方向：`candidate_first - baseline_first`。
- 先对四座位配对平均，再仅重采样 seed-index；所有桌和比较共享同一 draw。
- Bootstrap 10,000次，RNG `38038`。
- 固定 H−P、N−P、N−H 三个比较位置，使用 **98⅓%双侧区间**，不回收比较额度。
- N−H、N−P **都必须**满足：原28桌整体增益≥0.05且区间下界>0；M13、X9、模型池6桌、九组合桌四组区间下界≥−0.10；37逐桌名次点≥−0.25、首位率差点≥−0.05。
- 专家“守住保护线”指上述预先允许的−0.10界限，不等于数学上的零退步保证。
- 全部通过才推荐 N；否则继续推荐已确认 H。H−P用于同期参考，不重新改写上轮确认结论。
- 逐桌为点估计保护，不宣称逐桌非劣统计证明或全部指标同时覆盖。

确认核心：

```python
import numpy as np

def confirmation_checks(base_rank, cand_rank, base_first, cand_first,
                        groups, draws):
    arrays = [
        np.asarray(x, dtype=np.float64)
        for x in (base_rank, cand_rank, base_first, cand_first)
    ]
    if any(x.shape != (37, 96, 4) or not np.isfinite(x).all()
           for x in arrays):
        raise ValueError("incomplete or nonfinite confirmation")

    br, cr, bf, cf = arrays
    if any(np.any((x < 1) | (x > 4)) for x in (br, cr)):
        raise ValueError("invalid rank")
    if any(np.any((x != 0) & (x != 1)) for x in (bf, cf)):
        raise ValueError("invalid first-place indicator")

    rank_gain = (br - cr).mean(axis=2)
    first_gain = (cf - bf).mean(axis=2)

    def interval(indices):
        values = rank_gain[indices].mean(axis=0)
        boot = values[draws].mean(axis=1)
        lo, hi = np.quantile(
            boot, [1 / 120, 119 / 120], method="linear"
        )
        return float(values.mean()), float(lo), float(hi)

    overall = interval(list(range(28)))
    protected = [interval(g) for g in groups]
    checks = {
        "overall_point": overall[0] >= 0.05,
        "overall_ci": overall[1] > 0.0,
        "groups": all(x[1] >= -0.10 for x in protected),
        "table_rank": bool(np.all(rank_gain.mean(1) >= -0.25)),
        "table_first": bool(np.all(first_gain.mean(1) >= -0.05)),
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "overall": overall,
        "protected": protected,
    }

draws = np.random.default_rng(38038).integers(
    0, 96, size=(10_000, 96)
)
```

调用前必须验证冻结表顺序、模型角色、四组索引完整分区，以及 draw 形状、整数类型和范围。统计输出同时保存逐桌值和失败原因；正式结论只在完整 G5 通过后生成。独立审计用另一种实现核对，不调用上述函数冒充独立验证。

## 五、工程准入、一次预算、硬截止与交付

### 实现和验收

新增独立协议入口，至少提供：

```text
status / preflight / all / pause / deliver
```

`status`只读；`all`独占启动，按已提交凭证推进；暂停和恢复保存完整状态，不重复已提交任务。来源、窗口、输入、种子、模型、阶段截止和前序凭证SHA必须进入 request、lease、receipt。选择与预算凭证只发布一次。

保留历史实验模块；新增适配层复用采集器、更新器、事务保存和监督组件。新交付组件必须正式修复上轮两个缺口：完整历史核验的阶段安排，以及 postcheck 通过原生句柄进行真实自我截止回收。

工程准备、诊断和完整 G1 合计最多 **6小时**。生产前正常工程失败只允许一次≤90分钟修复及一次完整重验，仍在原六小时内；身份、数值或未知退出异常不套普通重试。时间不足交付工程检查点，不进入生产。

G1/G5均包含：

- 全量 pytest、静态、格式、类型、编译、前端测试及构建。
- F21/H各至少一局真实模型API整局、跨进程恢复和语义回放；前端验证选择H、展示身份及恢复旧F21会话。
- 模型只读、旧会话兼容、未知ID/损坏文件/错误schema拒绝、正常视图不泄露隐藏信息。
- 六路真实更新仪器；C采集与原U一致，更新与同H教师的既有U数值路径一致；B即时计数、跨update活动局、长短局和同时结束覆盖。
- 同/跨进程恢复后下一批样本、动作、课程、模型及完整Adam一致；六路公平屏障。
- 原片缺失、重复、错误模型/seed/窗口/receipt链拒绝；N缺席、B方法失败、同分、最终通过与失败分支。
- 原生PID创建身份、驱动崩溃回收、真实超时退出、私有Job关停、报告失败、备份超时及锁释放测试。
- 随机整局和跨进程 replay沿用现有完整命令；仪器游戏、真实API验收局与生产局分开计数。

### 一次冻结预算

Pilot前先用 F33–F35同资源实测作保守准入；资源口径无法匹配则不能直接使用历史外推。新Pilot/CAL只用于一次正式预算，不据其效果挑方案。

```python
def required_seconds(pilot_wall, historical_train,
                     dev_estimates, confirm_estimates, g1_seconds):
    train = max(16 * pilot_wall, historical_train)
    dev = max(dev_estimates)
    confirm = max(confirm_estimates)
    g5 = max(9000.0, 1.25 * g1_seconds)
    return (
        1.25 * (train + dev + confirm)
        + 3 * 900          # 训练、DEV、CONFIRM在途收尾
        + g5
        + 1800            # 统计
        + 5400            # 独立审计、历史重型核验
        + 900             # 最终报告与交付余量
    )
```

DEV/CONFIRM估计分别取：新CAL整体外推、最慢桌外推、F35核验过的同资源历史外推之最大值。所有输入须为有限正数，按四座位任务统一单位；不得把并行进程秒数当墙钟。

只有上述完整保守预算能在 **17日05:30前**装入，才准入正式训练；这额外保留后续截止缓冲，不承诺用满窗口。

固定分支：

- 完整链可容纳：执行唯一正式训练、DEV；有N才确认。
- 准入预算不足：交付H接入、诊断和已实际完成的Pilot/CAL证据，**不重确认H、不缩规模、不重新估算凑时间**。
- DEV无N：不启动CONFIRM，完成验证审计后提前交付。
- 身份、源码、数值或未知退出异常：停止依赖阶段、回收并保留证据；不伪装成预算分支。
- 正式阶段超出冻结lease：停止新派发并按截止回收，报告不完整；不补跑、更换窗口或延长截止。

### 截止和停机

北京时间2026年10月17日：

| 截止 | 要求 |
|---|---|
| 05:30 | 生产、完整G5和最终统计结束 |
| 07:00 | 独立审计、历史完整性重型核验结束 |
| 07:45 | 禁止新网络操作 |
| 07:55 | 报告、交付凭证及独立停机复核完成 |
| 07:59 | 最终回收完成 |
| 08:00 | 全部本轮归属进程实际退出 |

- 各生产阶段停止派发至少早于其完成截止900秒；初始化≤300秒，单完整update／四座位任务≤900秒。
- 原生 watchdog 和全窗口 guardian 独立保护进程；心跳只负责接续和通知，不承担截止安全。
- 重型历史逐文件核验在07:00前完成，绑定不可变清单；后续报告、备份进程不允许写入这些历史目录。
- 最后postcheck复核重型凭证绑定、文件集合和元数据、关键资产SHA、锁及全部原生进程身份；若发生变化且已无时间重核验，明确失败，不宣称安全完成。
- postcheck自身≤900秒且不得晚于07:55，使用已测试的自身原生句柄截止路径；其实际退出还须由外部复核。
- 全部核验完成后暂停本轮新心跳，原16个心跳继续PAUSED；才宣布可以合盖。

### 保存与最终交付

- 执行源码、测试、配置和实际协议先本地提交，逐文件验证冻结内容与Git blob一致，再允许生产。
- 普通push最多两次、每次30秒；失败记录`PUSH_PENDING`，不阻断其余条件满足的计算。模型和原始数据继续本地忽略保存，不声称远程备份。
- Prompt／Report分别按实施时最大编号+1归档，预计Prompt82、Report89起，不预占或覆盖编号。
- 分开记录 `integration_status`、`execution_status`、`learning_evidence_status`、`promotion_status`；研究没有提升不抹去已通过的H接入成果。
- 最终报告直接回答：H是否可选且旧会话兼容；上轮退步集中在哪里；从H继续训练时B相对C是否收益；N是谁及是否超过H；建议继续H还是人工复核N；各阶段实际耗时、样本、游戏数和是否安全停机。
- 同时报告开发分支、提交、远程状态、实际测试结果、保留的未提交文件和归档路径。完成即交付，不开启下一轮实验。
