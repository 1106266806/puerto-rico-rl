PLEASE IMPLEMENT THIS PLAN:
# F19：自然收益链追踪与接续敏感性补证据

## 一、目标与不可变约束

本轮解决 F18 留下的两个具体问题：

1. 将 G1-vs-vanilla 的 Strategic 接续比较，从每组只有 **10 个可比较原始种子**，补齐到现有数据允许的 **22–24 个原始种子**。
2. 解释 M3 为什么没有生产和装船：是缺少生产条件、没有角色选择机会，还是有公开可见的机会却选择了其他角色。

采用已经确认的方案：**自然接续诊断，运行上限 4 小时**。

### 必须遵守

- 不训练 PPO，不调用优化器更新，不生成训练 checkpoint，不晋级模型。
- D0 继续作为冠军；冻结 D0、F14 V2、C11 vanilla、C11 G1 和既有对手身份。
- 仅在起始种植园决策处强制选择作物；此后所有角色和行动均由冻结策略自然决定。
- 不强制 Craftsman、Trader、Captain，不替换对手，不给机器人增加探索噪声。
- 不重新采集对局，不重新做市场置换，不增加新的训练设计。
- 不修改规则引擎、正式 action/observation schema，以及 F16–F18 的历史代码、报告和产物。
- 不因结果不理想而更换样本、降低门槛或延长预算。
- 允许结果为“仍然证据不足”；执行完整与证据充分必须分开报告。

**本轮是对已观察过的 F18 数据进行补充诊断，不是新的独立确认实验。即使结果积极，也不能直接启动训练。**

---

## 二、固定数据、任务数量与复用方式

### 2.1 作物比较集合 C

读取 F18 已冻结的 `selected.json`，使用其中的 300 个主分析状态。

只根据起始状态和冻结策略动作判断是否可比较，**禁止读取续局收益来决定入选与否**：

```python
def crop_comparable(record: dict) -> bool:
    choices = record["choices"]
    return (
        len(choices) >= 2
        and record["models"]["VANILLA"]["label"] in choices
        and record["models"]["G1"]["label"] in choices
    )

comparison_records = [
    record for record in selected["rows"]
    if crop_comparable(record)
]
```

当前冻结数据必须得到：

| 对手组合 | 可比较状态 | 原始种子 | 两模型选择不同作物的状态 |
|---|---:|---:|---:|
| M2 | 51 | 23 | 30 |
| M3 | 50 | 24 | 40 |
| M9 | 50 | 24 | 34 |
| M10 | 50 | 24 | 34 |
| M11 | 50 | 22 | 32 |
| 合计 | 251 | 按组合分别统计 | 170 |

处理要求：

- 两模型选择同一作物的状态仍保留在主分析中，其配对效果应为零。
- “只看选择不同作物的状态”只能作为附加描述，不能替换主分析。
- 每个状态仍执行所有合法且不同的作物，每个作物使用 F18 原来的 16 个续局种子。
- 重复作物使用 F18 相同的首个合法市场位置，不能改变规范化规则。
- 两种焦点接续策略固定为 `D0` 和 `StrategicHeuristicBot`。
- D0/V2 的起始作物选择作为参考输出；不新增其他接续策略。

### 2.2 角色链追踪集合 T

使用 F18 主分析中的：

- M3 全部 60 个状态；
- M2 全部 60 个状态，作为自然收益链对照。

包括起始 vanilla 选择采石场的状态，因为这里分析的是强制作物后的自然角色链；**这些额外状态不得混入 G1-vs-vanilla 作物比较集合 C**。

每个状态追踪：

- 所有不同合法作物；
- 两种焦点接续策略；
- 原来的全部 16 个续局种子。

不只追踪“成功生产”或“产生差异”的轨迹。

### 2.3 复用与重放

建立唯一轨迹键：

```python
TrajectoryKey = (
    state_id,
    focal_policy,
    forced_crop,
    continuation_seed,
)
```

规则：

- 已有 F18 终局结果可以引用，引用时保存来源路径和 SHA-256。
- 需要新增角色链记录的旧轨迹必须重放；重放结果应与旧轨迹完全一致。
- 同一轨迹同时属于 C 和 T 时只执行一次。
- 不能将 pilot 的少量种子结果冒充完整分片。
- 不覆盖、搬动或重写 F18 文件。

当前数据对应的固定验收数量：

| 项目 | 预期数量 |
|---|---:|
| C 中需要比较的状态 | 251 |
| T 中需要追踪的状态 | 120 |
| C、T 合并后的状态 × 接续策略单元 | 540 |
| 可直接引用、不必重放的单元 | 180 |
| 需要执行或重放的单元 | 360 |
| 本轮正式执行的续局条数 | 15,808 |
| 其中带角色链追踪的续局条数 | 10,720 |
| 引用与执行合并后的唯一轨迹条数 | 23,392 |

这些数量由任务清单程序重新计算，并与表格核对。**不一致时停止预检，查明数据或筛选逻辑差异，不自动修改目标数量。**

---

## 三、实现设计：保持轨迹不变，只增加诊断记录

新增入口 `scripts/diagnose_stage_f19.py`，模式固定为：

```text
preflight
pilot
continuation
trace
summarize
all
```

默认入口：

```powershell
python scripts/diagnose_stage_f19.py --mode all --workers 4
```

产物统一放入 `runs/strategy_diagnostics/stage_f19/`。

不新增正式游戏 API。新增类型只属于诊断脚本。

### 3.1 复用边界

允许复用 F18 的：

- 状态重建和公开 observation 校验；
- 冻结模型及对手构造；
- 合法作物映射；
- 实际收益统计；
- 四个时间窗口的捕获逻辑；
- 文件哈希、模型参数摘要和原子写入工具。

不得直接复用不支持 F19 任务类型的 F18 调度入口，也不得调用 F18 主入口向旧目录写入结果。

F19 自己负责：

- 任务清单和引用关系；
- 带追踪的续局循环；
- 断点恢复、预算和异常状态；
- F19 汇总与报告。

不要为了复用而重构旧脚本或改变核心引擎。

### 3.2 续局循环的关键顺序

按照 F18 原来的初始化、随机流、策略构造和推进顺序实现。关键骨架如下，省略的是结果组装，不是允许修改的实验步骤：

```python
env = f18.env_for(record)
focal = int(record["actor"])
start_round = env.state.round_index

deck_before = tuple(env.state.plantation_deck)
env.state.rng = random.Random(cf_seed)
assert tuple(env.state.plantation_deck) == deck_before

policies = f18.policies_for(
    record["labels"],
    int(record["seed"]),
    focal,
    focal_policy,
)

# 与 F18 一致：先执行指定的规范化作物动作。
forced_action = f18.choices(env, focal)[crop]
step_with_trace(env, forced_action, focal, totals, phases, trace)

windows = {
    "immediate": f18.window(env, focal, totals, phases),
}

while True:
    check_deadline()
    f18.capture_boundaries(
        env, focal, start_round, totals, phases, windows
    )
    if env.done:
        break

    actor = env.agent_selection
    observation = env.observe(actor)
    mask = env.action_mask(actor)
    assert mask.any()

    # 每个决策只能调用实际行动策略一次。
    action = policies[actor].act(
        observation, env.state.pending_decision, mask
    )
    assert mask[action]

    step_with_trace(env, action, focal, totals, phases, trace)
```

`step_with_trace` 的顺序必须是：

1. 如当前为 `CHOOSE_ROLE`，记录推进前的公开条件和已经选出的动作。
2. 记录当前事件列表长度。
3. 调用一次 `f18.metrics_step(...)`。
4. 读取本步新增公开事件。
5. 必要时记录推进后的公开状态。

追踪器禁止：

- 调用策略的 `act()`；
- 调用 RNG；
- 调用第二次 `env.step()`；
- 修改 state、mask 或 observation；
- 将诊断特征传回策略。

### 3.3 角色选择记录

每次真实 `CHOOSE_ROLE` 至少记录：

- 轨迹键、决策序号、轮次、当前行动者、焦点玩家；
- 当前合法角色、各角色累积金币、实际选择的角色；
- 焦点玩家当前作物数量和占用数量；
- 对应生产建筑的存在情况、总容量和占用容量；
- 当前理论产能、公开商品供应、库存；
- 是否已有终局触发标记。

角色动作必须通过正式 codec 获得，不能硬编码某个整数就是 Craftsman：

```python
role_action = ActionCodec.encode(ChooseRole(Role.CRAFTSMAN))
craftsman_legal = bool(actor_mask[role_action])
```

必须区分：

- 焦点玩家自己的角色选择机会；
- 对手选择角色、焦点玩家跟随获益；
- 角色本轮已经被其他玩家选走。

不能把对手的决策机会计入“焦点玩家主动放弃的机会”。

### 3.4 公开产能特征

优先复用已有的公开观察函数：

```python
from puerto_rico.bots.cross_round_planning import (
    theoretical_production,
    public_goods_supply,
)

capacity = theoretical_production(focal_observation)
supply = public_goods_supply(focal_observation)

token_upper_bound = {
    good: min(capacity[good], supply[good])
    for good in capacity
}
```

必须保留以下语义区别：

- `capacity`：按当前占用状态计算的理论产能。
- `token_upper_bound`：当前公开供应允许的上界。
- `actual_production`：引擎公开生产事件中的真实产量。

`token_upper_bound` **不是实际产量预测**，因为其他玩家可能先拿走商品。

不得将现有启发式 `expected_actual` 代理直接标记为真实生产结果。

结构性生产条件使用现有 observation：

- `island[..., 0/1]`：数量／占用数量；
- `buildings[..., 0/1/2]`：存在数量／占用人数／总殖民者槽位；
- 商品和建筑对应关系来自 catalog；
- Corn 不要求生产建筑。

不得通过读取隐藏牌堆或对手秘密 VP 构造这些字段。

### 3.5 事件与时间窗口

在起始动作后、角色选择前，以及以下公开事件发生后记录必要快照：

- 获得种植园；
- 建造建筑；
- 殖民者配置提交；
- 生产；
- 交易；
- 装船；
- 终局触发。

收益继续使用真实事件和 F18 已验证的 Factory 统计逻辑，不另写第二套规则。

保留四个窗口：

1. 强制作物后立即；
2. 当前轮结束；
3. 再经过两个完整回合；
4. 终局。

提前终局的窗口必须为：

```python
{"available": False, "reason": "terminal_before_boundary"}
```

不能把累计收益当成窗口增量，也不能把终局状态填入“立即”窗口。

同类作物产生的商品没有独立来源标签，因此只分析**选择该作物后整条路径的变化**，不宣称某一桶货物一定来自新种植园。

---

## 四、统计口径、覆盖检查与结论约束

### 4.1 主比较

主比较固定为 **G1 选择的作物 vs vanilla 选择的作物**。

对同一状态、同一接续策略、同一续局种子先做配对差：

```python
rank_gain = vanilla_result["rank"] - g1_result["rank"]
margin_gain = (
    g1_result["score_margin"] - vanilla_result["score_margin"]
)
```

正数表示 G1 作物选择更好。

聚合顺序不得改变：

```text
同状态、同种子配对
→ 对 16 个续局种子取均值
→ 对同一个原始对局种子下的状态取均值
→ 原始对局种子等权汇总
→ 按原始对局种子聚类 bootstrap
```

固定 bootstrap 为 10,000 次，随机种子 `19019`，报告 2.5% 和 97.5% 分位点。

禁止：

- 把续局种子当作独立原始对局；
- 把同一原始种子的不同座位当作独立簇；
- 删除零差异状态；
- 先分别计算两个策略的区间，再相减来代替配对区间。

### 4.2 接续敏感性

在完全相同的 C 集合上计算：

```python
interaction = (
    gain_under_strategic_continuation
    - gain_under_d0_continuation
)
```

该差值也按原始对局种子聚类。

每组报告：

- D0 接续下的效果及区间；
- Strategic 接续下的效果及区间；
- 两种接续效果之差及区间；
- 状态数、原始种子数、相同作物状态数；
- 点估计是否变号；
- 区间是否足以支持接续依赖。

**点估计变号不等于已证明反转；区间包含零也不等于已证明两种接续等价。**

### 4.3 覆盖必须分别统计

至少提供三类覆盖，不能混成一个 `coverage_pass`：

| 覆盖类型 | 回答的问题 |
|---|---|
| 终局比较覆盖 | 两个作物分支是否完整、可配对地结束？ |
| 阶段覆盖 | 对应角色阶段是否自然发生？ |
| 正收益覆盖 | 是否真正获得产量、收入或装船 VP？ |

每项生产、贸易或装船的正式结论仍要求至少：

- 50 个原始状态；
- 12 个原始对局种子。

同时报告两个作物分支分别覆盖多少状态，以及同一配对种子下双方均覆盖的状态数。不能用“任意一个分支经过该阶段”掩盖另一个分支的缺口。

终局排名结果可以单独报告；收益链覆盖不足时，不能由排名改善进一步推出生产机制已经得到验证。

### 4.4 M3 角色链报告

对 M3、M2，以及两种接续策略分别回答：

1. 是否拥有对应作物和生产建筑？
2. 是否有足够的占用产能？
3. 是否存在公开商品供应？
4. 焦点玩家是否遇到该角色合法可选的决策？
5. 有公开机会时实际选择了什么？
6. 角色是否由其他玩家自然触发？
7. 生产后是否进入交易／装船阶段？
8. 是否在兑现收益前终局？

输出上述条件的计数、比例、原始种子数及适用的聚类区间。

这些条件可以在同一轨迹上同时出现，**不要强行给每条轨迹贴一个唯一“失败根因”标签**。

“有产能却没选 Craftsman”只能写成观察到的行为，不能写成“选择 Craftsman 一定更优”。

### 4.5 最终判定

必须分别输出：

```python
execution_status: COMPLETE | INCOMPLETE | INVALID
evidence_status: INSUFFICIENT | FOLLOWUP_REPLICATION_CANDIDATE
training_authorized: False
```

只有至少两个组合同时满足以下条件，才允许标为 `FOLLOWUP_REPLICATION_CANDIDATE`：

- D0 和 Strategic 接续下的主比较均有足够原始状态／种子；
- 两种接续下排名改善的 95% 区间下界均大于零；
- 支撑收益链解释的指标满足覆盖门槛；
- 无工具、复现或信息边界问题。

该标签仅表示值得另做独立确认实验，不能转成训练许可。所有分层和多组合检验均按探索性结果报告，不包装成新的确认性证据。

---

## 五、执行检查点、预算、归档与 Git

### G0：仓库与输入预检

实施开始时：

- 检查根目录指令、Git 状态、分支和远程。
- 从已完成 F18 的开发历史创建 `codex/stage-f19-natural-chain-diagnostic`；已有同名任务分支则继续使用。
- 保留现有未跟踪历史文件，不执行清理或批量暂存。
- 检查 F18 manifest、summary 和完整性结果均为通过。
- 核对四个模型、对手注册表、F18 源代码和所引用产物的哈希。
- 固定 F19 manifest：源码、输入哈希、模型、对手、种子、集合 C/T、任务清单、统计参数及预算。

**停止条件：**文件缺失、哈希不符、样本数量不符。不得换 checkpoint、下载替代模型或重新抽样来绕过。

### G1：新增仪器测试

新增 `tests/training/test_stage_f19_diagnostics.py`，至少覆盖：

| 测试 | 必须验证 |
|---|---|
| 集合选择 | 采石场参考动作被排除；同作物比较保留；不使用结果字段筛选 |
| 任务合并 | C/T 重叠不重复执行；旧结果只按匹配身份引用 |
| 追踪无副作用 | 开关追踪后动作序列、终局摘要、收益和 RNG 状态一致 |
| 策略调用次数 | 每个真实决策只调用一次 `act()` |
| 产能语义 | Corn、未占用建筑、占用改变、供应耗尽均正确 |
| 机会归属 | 对手选择角色不记成焦点玩家主动选择 |
| 收益链边界 | 有阶段无产量、有货但无装船、提前终局分别记录 |
| 配对统计 | 同动作效果为零；复制同一种子的状态不增加独立簇 |
| 接续交互 | 用已知数值验证差值方向与配对方式 |
| 分片恢复 | 缺行不能标完成；输入或源码变化拒绝复用 |
| 信息边界 | 改变隐藏牌堆／对手秘密 VP，不改变当前诊断公开特征 |
| 预算 | 到派发截止点不发新任务；部分完成保持 INCOMPLETE |

关键仪器测试不允许以“模型文件不存在”为理由跳过后继续正式运行。

### G2：小批试跑

固定选择 C 中每个组合一个两模型选择不同作物的状态，按状态 ID 排序取第一个：

- 两种接续策略；
- vanilla/G1 两个不同作物；
- 前两个续局种子。

共 40 条 F19 pilot 轨迹，单独存放，不计入正式任务数量。

必须验证：

- 与 F18 原函数生成的对应轨迹一致；
- 已存在旧记录的，终局摘要、指标、窗口和 `terminal_digest` 均一致；
- 至少两个案例完成跨进程重放；
- 非法动作、空 mask、NaN/Inf、模型变化均为零。

记录吞吐和耗时估计。预计超出预算时仍保持原样本清单，依预算完成多少保存多少；不得自行缩减方案。

### G3：正式执行

- 四个工作进程；
- 每进程一个 Torch 线程；
- 按状态 × 接续策略作为工作单元；
- 每个单元完成所有合法不同作物 × 16 个种子后，原子写入完整分片；
- 已有结果需要追踪时，在同一次重放中补齐追踪，不另跑第二遍。

F19 manifest 首次创建后开始计时：

- 第 3 小时停止派发新单元；
- 活跃单元最长 15 分钟，并受总截止时间约束；
- 最后 1 小时用于汇总、检查、归档；
- 总上限 4 小时；
- 重启不重置预算。

遇到异常：保存已有结果和失败清单，停止解释策略效果。禁止异常后静默换 RandomBot、吞掉错误或将缺失结果填零。

### G4：汇总和最终验证

执行：

```powershell
python -m pytest -q --basetemp runs/f19_pytest_tmp -o cache_dir=runs/f19_pytest_cache
python -m ruff check src tests scripts validation
python -m ruff format --check scripts/diagnose_stage_f19.py tests/training/test_stage_f19_diagnostics.py
python -m mypy src --cache-dir runs/f19_mypy_cache
python -m compileall -q src scripts tests validation
python scripts/play_random_games.py --games 10 --seed 0
python scripts/validate_cross_process_replay.py --games 2 --seed 0
```

另做：

- F19 同进程与跨进程重放；
- 任务清单与分片逐项核对；
- 模型和 F18 历史产物哈希前后核对；
- 检查没有新增训练 checkpoint；
- 检查所有不完整窗口和缺失任务均显式记录。

规则引擎不变，不重跑千局规则验收。

### G5：交付、归档与版本管理

实施时将本计划原样归档。当前预计：

- Prompt 41：`STAGE_F19_NATURAL_CHAIN_SENSITIVITY_DIAGNOSTIC_PROMPT`
- Report 44：`STAGE_F19_NATURAL_CHAIN_SENSITIVITY_DIAGNOSTIC_REPORT`

实际写入前重新检查编号，不覆盖历史文件。报告至少包含：

1. 执行完成情况和固定数量核对；
2. 各组主分析、敏感性和交互区间；
3. M3/M2 的自然角色链与覆盖缺口；
4. 明确的证据判断和下一步建议；
5. 所有验证命令、结果和 Git 状态。

仅提交本轮代码、测试、必要文档和归档文件；运行产物与模型继续留在被忽略的目录中。检查暂存区后 commit，正常 push 当前开发分支，不 merge main、不建 Tag、不改历史。

### 给轻量模型的执行纪律

- 按 G0→G5 顺序执行，前一检查点失败不得跳过。
- 每个检查点保存简短状态记录：完成项、证据文件、缺失项、下一条命令。
- 长运行只读取进度摘要和少量日志尾部，不反复加载完整 JSON。
- 恢复任务时先读 manifest、检查点记录和 missing list，避免重新分析或重复运行。
- 不能自行增加模型、对手、实验臂、阈值、训练参数或“顺手重构”。
- 报告必须依据实际结果填写；不得把本计划中的预期数量当作已经完成的事实。


---

## 执行期间补充要求（原话）

最后报告里面请包含运行时间

