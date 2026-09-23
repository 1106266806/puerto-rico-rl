# F20 夜间执行规格：Sol Extra High 的机械步骤与 Astra 升级边界

状态：设计补充；尚未实现 F20、未运行 PPO。主计划为 `stage-f20-long-ppo-plan.md`。
用户选择夜间使用 Sol Extra High；本文固定任务分工，不修改应用模型设置，不自动启动其他模型。
主计划规定科学问题、样本量和门槛，本文消除执行歧义；未知冲突不得由执行者自行选一边。

## 1. 交接边界与当前事实

本轮可以提前决定的是算法、实现路径、结果判定和异常处置；不能提前宣称未来代码正确。
夜间 Sol 可以按本规格实现、执行测试并在通过后继续，不需要每过一个 G 再请求确认。
正式执行仍以用户明确发出的实施指令为开始；本设计补充不启动训练。

用户随后单独要求提前执行 G1；该前置工作在开发分支完成并另写 Report 47，
使用可丢弃的短 PPO/恢复 checkpoint。`preflight`、`g1` 和整局 `smoke` 入口已实现；
正式 `pilot/train/all/dev/holdout/summarize` 尚未实现，故夜间仍有 G2–G5 编码工作。
F18 的历史源指纹扫描整个 `src/puerto_rico`；F20 新模块因此位于 `scripts/stage_f20.py`。
这是实测全量回归后的兼容性修正，不修改任何历史脚本或规则引擎。

此次用户追加的独立 G1 前置任务不创建**正式** F20 manifest，其耗时单列。
夜间 G0 首次创建正式 manifest 才启动原定的连续 12 小时预算；G0 须重验 G1 的源码哈希、
模型身份、真实更新等价及跨进程恢复，不能仅凭白天报告直接宣告正式 READY。
这是在原计划“实现也计入 12 小时”之后，由用户明确分阶段执行而产生的计时边界修订。

已查明并在本规格解决的歧义：

| 编号 | 潜在错误 | 固定决定 |
|---|---|---|
| D01 | 把训练 A/B 当成历史对手 A/B | 训练 ID 为 F20_r0_A 等；游戏中的焦点标签始终 E |
| D02 | 从旧 F14 主入口继承旧门槛/步数上限 | 新 F20 入口；只复用明确列出的底层函数 |
| D03 | sample_hook 读取已推进的 decision | 用采样 row[4] mask；索引为 step*num_envs+env |
| D04 | 环境恢复了，但对手状态被重新初始化 | F20 补充保存每个活跃对手的状态；最后恢复全局 RNG |
| D05 | 留出预算误留 2.75 小时 | 最迟训练结束 8.25，停止留出派发 10.75；保守估计仅 2.50 小时 |
| D06 | 表现不好临时改学习率/增加步数 | 禁止；有限 KL、熵和梯度只记录 |
| D07 | 几个效果标签同时满足 | 使用第 6 节固定优先级，输出原始布尔判据 |
| D08 | 同一训练重复中断后挑另一个 checkpoint | 只恢复该运行最后一个已校验的完整 update |
| D09 | 当前目录存在旧未跟踪 Prompt | 忽略其 Git dirty 信号，不删除；逐文件暂存本轮产物 |

## 2. 文件与接口：不再临场选择架构

仅新增主计划所列五类文件：F20 模块、训练脚本、评测脚本、两份测试、F20 配置。
允许同步修改 README、执行计划与当轮归档；不改旧 trainer、PPO 基础类、规则引擎或 schema。

| 工作 | 已有实现 | F20 用法 |
|---|---|---|
| 基础配置/权重 | `ppo.py:PPOConfig/build_policy/load_checkpoint` | 精确加载 `configs/ppo_stage_c.json`；F20 元数据放外层 |
| PPO 更新 | `ppo.py:PPOUpdater.update` | F20 独立 updater 按其顺序实现，只加角色熵；A 同走此 updater |
| 课程 | `stage_f4.py:f4_compositions_from_config/F4PPORollout` | 原组合、常量、`episode_id_mod_4`；使用已有 sample_hook |
| 冻结身份 | `stage_f4.py:verify_frozen_opponents/build_f4_frozen_policies` | 校验实际 registry 和 checkpoint；禁止替换 |
| 对手模板 | `stage_f4_eval.py:F4_PROTOCOL_TEMPLATES` | 只取模板，不能调用旧 best/gate/全排列调度 |
| 整局评测 | `crossplay.py:play_assigned_game` | 作为终局结果参考；F20 包装循环增加只读记录并做一致性测试 |
| 收益事件 | F18/F19 的已验证统计与公开快照 | 仅读取/调用纯工具；不得调用历史入口写旧目录 |

F20 updater 的 `update(buffer, is_role, extra)` 输入要求：
`is_role.shape == (2048,)`、布尔类型；每轮重新分配，不能累加前一轮标签。
`extra` 由 rollout 开始前计数计算，所有 epoch 固定；与相同 `indices` 一起切片。
80% 的分界通常不整除 2,048，跨过该分界的整个 rollout 额外熵设为零，
从而最后至少 20% 的样本只有基础熵；不能让执行模型自行选择向上/向下对齐。

```python
def update_extra(arm, trained_samples, target, coefficient):
    block = 2048
    assert trained_samples % block == 0 and target % block == 0
    if (trained_samples + block) * 5 > target * 4:
        return 0.0
    return coefficient(arm, trained_samples, target)
```

`coefficient` 固定传主计划的 `extra_role_coef`；不增加可配置的探索函数。
保留原全 rollout advantage 标准化、torch.randperm、minibatch 顺序和梯度裁剪。
额外值为零时沿用原算式的运算顺序；等价测试要求 CPU float32 的 tensor 精确相等，
不能为了通过测试添加宽松误差、删除 Adam 状态比较或改测试期望。

加载 D0 时不能把 F20 额外字段放进 PPOConfig，否则严格配置比较会拒绝。
F20 配置应为外层实验协议，内嵌/引用原 PPO config；新 checkpoint 保留标准 PPO 字段，
另加 `stage_f20_state`。评测仍能用原配置严格加载模型。

课程白名单：从 F4 配置提取 `starting_champion`、`frozen_candidates`、`historical_pool`、
`strategic_pool`、`expert_pool`、`network_contract` 和 `curriculum`；不继承旧 training_authorization、
终点、promotion、behavior guards。`verify_frozen_opponents` 需要的只读身份字段可完整提供，
但不能因此执行旧 `validate_f4_config` 的整套训练/评测流程。
F4 collector 使用的实际 target_mix/floors/expected_episode_samples 必须与提取值逐项相等。
样本 floor 是课程约束，不是生产效果门槛；正式终点不满足 floor 则 INVALID，不补采或改配比。
中途只记录 floor，不能在初始有限样本阶段就按终点标准停机。

### 2.1 游戏标签与随机对手配对

固定 `candidate_id = F20_r{replicate}_{arm}`，例如 F20_r1_B。
`arm` 是元数据，不是 `crossplay` 模型池键。
每个评测任务将焦点模型挂在 `model_policies['E']`；历史 A/B/C/D0 保持原身份。
连 D0 基线任务的焦点也挂 E，其他三个座位仍来自模板。

```python
def focal_policy_map(frozen, candidate):
    assert "E" not in frozen
    result = dict(frozen)
    result["E"] = candidate
    return result

def eval_key(split, candidate_id, protocol, seed_index, seed, focal):
    return (split, candidate_id, protocol, seed_index, seed, focal)
```

`permutation_index = focal_seat`，固定 0..3；同一 case 的所有候选完全相同。
不能传全局任务序号、worker 序号或模型编号，否则 RandomBot 的 RNG 会随模型变化。
所有结果额外保存 labels、相对顺序、模型/对手/源码哈希；每四座位组成一个完整分片。
候选身份在结果外层，不修改 crossplay 的历史 `_group_for_label`。
单测必须覆盖 M4 中 E 与历史 A/B/C 同桌，防止错误替换。

## 3. 初始化、恢复、保存的固定顺序

首次初始化一个正式运行：

1. 设置 CPU、Torch 单线程，构造模型和 Adam，严格加载 D0。
2. 记录并继承 D0 的 global_env_steps/update_count；确认起点步数 1,300,000。
3. 在构造所需冻结模型后，使用该 replicate 的全新 F20 RNG seed；A/B 相同。
4. 新建 F20 collector/课程，episode_cursor=0；不继承 D0 活跃对局或旧课程计数。
5. 保存初始化状态，确认 A/B 权重与 Adam 完全一致；不得调用 act 试探而消费 RNG。

恢复一个 F20 运行：

1. 校验协议、源码/config/input/模型身份、运行 ID、N、计数和截止时间。
2. 构造对象并加载模型、Adam；恢复 F4 collector snapshot 中环境、活动 assignment 和课程。
3. 用 F20 扩展快照恢复各活跃对手；先校验 lane/seat/token/class 完全对应。
4. 最后恢复 Python/NumPy/Torch/环境 RNG，然后才能采样或 shuffle。

源码核对事实：F4 `state_snapshot()` 包含环境和全局 RNG，`_restore_stage_state()` 会重新构造对手。
因此不能把 F4 快照直接宣称为任意有状态对手的完整恢复。
F20 为冻结神经网络对手保存 token+checkpoint 哈希并重连冻结对象；
非神经网络对手保存本地可信 pickle 状态（包含 RandomBot RNG 和启发式缓存），在第 3 步恢复。
此设计限于本地自建、已验哈希的 checkpoint；不接受下载的未知 pickle。
未知对手类型/共享状态无法按该映射恢复时写升级包，不静默清空状态。

只在完整 rollout 加完整 PPO update 之后提交恢复状态；不保存“半更新成功”。
每 update 原子替换本运行 `latest.pt`，保留上一有效恢复文件；N/4、N/2、N 保存不可变版本。
先写临时文件、读回校验再 replace；外层进度落后于 checkpoint 时可以按校验后的 checkpoint
恢复计数并记录修复日志，进度领先不能当作已训练。未知/损坏身份不自动选更旧结果掩盖问题。

跨进程验收必须比较下一完整 update 的动作/奖励/参数/Adam/RNG/课程状态，不能只比最终分数。
恢复 fixture 要包含消耗过 RNG 的 RandomBot；它只属于仪器测试，不加入正式训练对手池。

## 4. 种子、调度和预算的确定规则

种子实际数值由 G0 的确定性清单生成器一次产生；这是预先固定算法，不是 Sol 自由抽样。
训练 seed 公式沿用 F4 的 base + 1,000,003*episode_id；A/B 同 replicate 同 base。
按固定顺序处理 TRAIN_r0/r1/r2、PILOT_TRAIN_r0/r1/r2、PILOT_EVAL、DEV、HOLDOUT、REPLAY。
候选 base 从 210,000,000 起逐整数扫描，取第一个通过完整相交检查的值；最多检查 10,000 个，
仍无解则升级。不得仅比较名义区间起点或依靠“大概足够大”。
global Python/NumPy/Torch seed 用该 base（当前范围小于 2**32）；游戏 seed 可为更大整数。
bootstrap 20020 是统计 RNG，不需要假装与游戏 seed 属于同一种观测样本。

历史排除集包括已运行种子清单，以及从实际 checkpoint/log 确认 episode 上界的公式展开。
缺失历史上界不能推断为零；若无法证明隔离，则 G0 停止并列出缺失来源。
F20 正式最大 episode id 使用最大样本档+4 个初始 lane 的保守上界；
运行中验证每个完成 episode 至少贡献一个 learner 样本，若不成立则 INVALID。
PILOT_EVAL/DEV/HOLDOUT 分别固定 6/12/96 个连续游戏 seed；REPLAY 固定 16 个，仅仪器使用。
每次接受一命名空间后加入占用集合；用算术级数相交检查或精确整数集合，禁止浮点近似。

六个正式训练运行每段 32 个 rollout（65,536 learner 样本），顺序为：
第一波 r0A/r0B/r1A/r1B；全结束后第二波 r2A/r2B；全结束后才进入下一段。
段边界恢复任一缺失运行，不能越过落后的运行继续给其他运行加样本。
每个 milestone 六个模型都到达后，完成该次开发评测再进入下一训练段。
开发集 D0 在第一次 milestone 评测一次并复用，禁止重复算成新样本。

pilot 每运行 16,384 样本，角色熵临时 target 固定用最小正式档 524,288；不从 pilot 学到的权重续训。
评测 pilot 两个模型固定取 r0A/r0B 终点，不按 pilot 分数挑选。
训练计时包含模型加载、每 update 保存及进程调度；预热另记，不从总 12 小时删除。
对开发和留出耗时，按各 protocol 的 pilot 对局平均耗时乘固定对局数、汇总除以四进程，
同时用 pilot 实际总墙钟按总对局数线性放大，取两种估计较大者，再在选档时乘 1.25。
不得用最快组合或排除长局后的均值估计预算。

第 8 小时停止新 collect/update 单元，活动单元至多 15 分钟且不超过 8.25 小时。
第 10.75 小时停止新评测分片，活动单元至多 15 分钟且不超过 11 小时。
单元内部在决策边界和 minibatch 边界检查期限；父进程硬终止只针对自己记录的 worker PID。
未完成 update/四座位分片不记完成；保存缺失清单，不能把半局补成零分。
时间截止只允许形成 INCOMPLETE，不视为策略失败；截止后不借恢复重新开始 12 小时。

## 5. 固定验收输出：由程序算，不让语言模型打分

执行清单必须给出机器可读 G0..G5 结果与 evidence_paths；每项为 PASS/FAIL/NOT_RUN。
夜间摘要保留计数/哈希/错误尾部，不反复读取完整轨迹。

| 核心新增测试名（拟定） | 不可放宽的断言 |
|---|---|
| test_f20_zero_extra_matches_ppo | 相同输入/RNG/Adam 下 A 与原 PPO 的 loss、梯度、参数、Adam 相等 |
| test_f20_role_sidecar_alignment | 采样前 role 真值与 post-step hook 标签一致，shuffle 后正确 |
| test_f20_cross_process_resume | 下一完整 update 的所有状态一致，含已消耗 RNG 的对手 |
| test_f20_model_namespace | E 是候选，历史 A/B/C/D0 身份不变 |
| test_f20_eval_pairing | 所有模型的 seed/seat/order/permutation_index 相同 |
| test_f20_classification_truth_table | 第 6 节每条分支、等号边界、异常/缺失优先级正确 |
| test_f20_deadline_restore | 不重置起点；8/8.25/10.75/11/12h 截止和活动单元限制正确 |
| test_f20_shard_identity | 少一行/重复键/改源码/改对手身份拒绝复用 |

主计划其他 G1 测试继续保留。失败不能删测试、改容差或跳过关键检查。
G1 验收后冻结实际源码哈希与依赖版本；G2/G3/G4 不能边跑边修改这些文件。
归档文档可追加，但不得覆盖 manifest 的原协议文本或身份。
在首次正式 update 前保存 `READY_FOR_FORMAL.json`：
包含 all_g1_pass、source_hashes、input_hashes、seed_manifest_hash、N、预算证明、
明确缺失项空列表及运行命令。文件存在不等于通过，程序必须逐字段核验。
此文件由已通过的检查生成，不额外要求 Astra 人工签字。

## 6. 统计及最终判定固定优先级

先检查完整性；每个训练重复单独报告，再报告主计划中的交叉配对 bootstrap。
内部全精度判定，展示时才四舍五入。下界恰为零不算正改善，下界等于非劣界算通过。
重复任务键报错；缺行报缺失，禁止丢弃不齐 seed 后按较小样本继续显著性检验。

```python
def evidence_label(execution_status, *, ba_primary, bd_primary,
                   b_consistency, b_retention, ad_primary, a_retention):
    if execution_status != "COMPLETE":
        return "NOT_ASSESSED"
    if ba_primary:
        if bd_primary and b_consistency and b_retention:
            return "ROLE_EXPLORATION_REPLICATION_CANDIDATE"
        return "TRADEOFF_OR_INSUFFICIENT"
    if ad_primary and a_retention:
        return "LONG_TRAINING_SIGNAL_ONLY"
    return "NO_SUPPORTED_IMPROVEMENT"
```

`ba_primary/bd_primary/ad_primary` 均指对应混合桌 rank_gain 均值 >=0.10 且 CI 下界 >0。
`b_consistency` 指至少 2/3 个 B-A 为正且没有一个低于 -0.10。
`b_retention` 是主计划第 5 节第 5、6 项的全部交集；不能只检查 B-D0 而漏 B-A。
`a_retention` 是 A-D0 的逐控制非劣、逐混合点估计保留和 13 组合宏平均保留。
不增加 A 的额外门槛；其逐训练重复结果照常公开，不能只报最好一次。

execution_status 优先级：已证实工程/协议破坏为 INVALID；否则有预算校准失败且未正式训练
为 BUDGET_INSUFFICIENT；否则任何必需任务/验证缺失为 INCOMPLETE；全部通过才 COMPLETE。
效果为负不是 INVALID；Git 推送网络故障不使科学结果 INVALID，另记 backup_status。
所有情况 `promotion_status = NOT_AUTHORIZED`。

## 7. 夜间故障矩阵与有限修复范围

| 情况 | Sol 的机械处理 | 是否交 Astra |
|---|---|---|
| G1 导入路径、拼写、类型、格式、按既定映射修正索引 | 仅改 F20 文件，重跑该失败测试及受影响检查 | 同一问题两次修复仍失败则交接 |
| G1 与原 PPO 更新不等价、恢复偏差原因不明 | 保存最小复现和首次不同的张量/状态路径 | 是；不得改算法或容差 |
| 预算不够最低档 | 输出 BUDGET_INSUFFICIENT，完成报告 | 不需夜间问答；下次改预算才需决策 |
| 有限的低胜率、负效果、角色频率异常 | 按冻结 N 继续，按函数分类 | 否 |
| 正式训练后 NaN/非法动作/信息泄露/身份变化 | 停止派发，保存已验证状态，INVALID/NOT_ASSESSED | 是；不可现场修代码续同一实验 |
| 明确的进程中断/系统重启，无语义异常 | 哈希与完整恢复检查通过且期限未到时，同一单元自动恢复一次 | 第二次或原因不明则交接 |
| 正式分片少行、截断或重复键 | 不标完成；记录完整性问题，不自动改结果 | 是；未提交的临时分片因正常中断可按原清单重跑 |
| 数据或源码与规格矛盾、未知对手类型、种子隔离无法证明 | 保留原状，输出冲突双方证据 | 是 |
| Git 原有未跟踪文件 | 保留、逐项暂存本轮文件 | 否 |
| Git merge/rebase/non-fast-forward 冲突 | 不合并、不 force、不挑一边，保留本地提交 | 是 |
| Git 网络错误 | 正常 push 一次，连接失败再重试一次；仍失败记录 PUSH_PENDING | 否，不改 remote/证书/代理 |

G1 的常规机械修复累计最多 30 分钟，仍计入总预算；超过后提交失败证据。
此限制约束调试，不降低任何实验样本或测试门槛。没有覆盖的情形一律先保留证据并交接，
不能因为“应该没影响”自行扩展白名单。不自动调用 Astra、不创建额外任务、不夜间不断提问。

交接产物为 `runs/ppo_baseline/stage_f20_role_exploration/needs_astra.json`：

```json
{
  "checkpoint": "G1",
  "reason_code": "RESUME_DIVERGENCE",
  "status": "INCOMPLETE",
  "expected": "next update exactly matches uninterrupted run",
  "actual": "fill with observed first differing field",
  "reproduce_command": "fill with exact failing test command",
  "evidence_paths": [],
  "attempted_fixes": [],
  "last_valid_checkpoint": null,
  "source_commit": "fill with actual commit",
  "remaining_wall_seconds": null,
  "decision_required": "identify semantic cause; no protocol change authorized"
}
```

遇阻不只说“有问题”：填写具体路径、hash、失败输出和差异；保留可做的汇总/归档/Git。
需要 Astra 的默认结果是保存并停止依赖工作，不把等待时间当作可无限延长的预算。

## 8. 尚不能在计划阶段证明的项目

1. **实现是否等价及能否完整恢复**：必须执行 G1 才知道；计划不能替代这项证据。
2. **硬件实际支持哪个 N**：由固定 pilot 公式决定，Sol 不需要推断“机器应该够快”。
3. **历史种子和所有身份是否仍可核实**：G0 读取实际文件后机械验证；缺失不臆造。
4. **未来的语义冲突或异常结果**：按第 7 节生成交接包，由 Astra 排查；不提前声称零风险。
5. **是否值得复验、是否晋级**：程序只输出候选标签，后续解释和晋级另行决定。

## 9. 可复制的夜间实施指令

> 实施 docs/stage-f20-long-ppo-plan.md，并同时遵守
> docs/stage-f20-night-execution-contract.md 和 docs/training-standard.md。
> 按 G0→G5 执行，12 小时总墙钟，四进程、每进程一 Torch 线程。
> 已通过检查后自动继续，不在每个检查点重新问我。
> 算法、样本量选择规则、模型/对手身份、种子、门槛均按规格，不自行优化实验设计。
> 常规修复限于 F20 文件和故障矩阵许可范围；未覆盖冲突写 needs_astra.json，
> 保存状态及可完成的报告后停止依赖工作，不伪造完成，也不自动调用其他模型。
> 不晋级 D0、不合并 main、不建 Tag；保存 Prompt/Report、实际运行时间并正常提交推送。

该段只有在用户实际发送实施指令时才作为执行请求；本次编写它不启动作业。
这里的任务组织参考 [OpenAI Docs：Best practices](https://learn.chatgpt.com/guides/best-practices)
中明确目标、上下文、约束和完成条件的建议；具体故障矩阵与实验参数是本项目设计。
