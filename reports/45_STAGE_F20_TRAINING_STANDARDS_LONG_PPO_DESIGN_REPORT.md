# F20 训练标准与长期 PPO 计划设计报告

日期：2026-09-24（Asia/Shanghai）。状态：**设计完成，训练尚未实现或启动**。

## 1. 对生产优势解释的修正

接受用户提出的区分，并写入后续标准：生产条件、生产次数和某角色选择率不能替代完整对局结果。
即使仅焦点玩家有理论产能，仍要看对手现有库存、角色顺序、商品供应、船位、贸易限制、
终局时点及机会成本；不预设生产是正确动作，也不预设不生产是正确动作。

F19 的结论不改写：全部任务完成，但收益/接续证据为 INSUFFICIENT。
M3 的观察足以提示进一步研究角色行为，不足以证明 Craftsman 的单步因果价值。
新实验的角色探索是独立待测假设，不以“生产根因已经成立”为前提。

新标准：`docs/training-standard.md`。核心依据为完整终局名次、首位表现、逐组合保留能力和
跨训练种子稳定性。生产、装船、库存及角色分布仅作机制解释；不作为 reward、晋级或停止门槛。

## 2. 拟定实验

完整计划：`docs/stage-f20-long-ppo-plan.md`。

- 用户选择总墙钟上限 12 小时，从未来执行任务首次 manifest 开始，重启不重置。
- 从 D0 的权重及 Adam 状态出发；formal V2 447 输入、128×128 网络和原终局排名奖励。
- A 为标准长期 PPO；B 只增加角色决策的早期熵项。三个独立训练种子，每个种子成对运行 A/B。
- 所有角色同等对待，无生产条件筛选、无角色 logit 奖励、无强制动作、无教师标签。
- B 额外熵系数前 20% 为 0.04，再线性衰减，80% 后为零；基础熵系数始终 0.01。
- 不同时改 C11/G1、奖励、课程、对手池、学习率、GAE 或网络。
- 正式训练前，按实测吞吐从每运行额外 524,288 / 1,048,576 / 2,097,152 样本选择最大可行档。
  六个运行等预算；最小档也超过 F14 每臂 100,000 样本的五倍。不能读胜率选训练时长。
- 终点固定为 N，不选最好 milestone，也不挑最好训练种子。

12 小时是上限，不是通过空转实现的目标时长。F19 的 1 小时 43 分不能直接外推成 PPO 吞吐：
本轮有新对局采样、反向传播和独立完整对局评测。更快的电脑在校准后支持更大的预登记样本量。

## 3. 对旧实现的关键核对

1. `PPOConfig` 默认配置不是正式 F14 配置。计划明确从 `configs/ppo_stage_c.json` 读取
   512 rollout steps、4 envs、512 mini-batch 和 128×128 网络等值。
2. 现有 `PPOUpdater` 的 value loss 为 `0.5 * mean(square_error)`，代码片段保留该因子，
   不让“改熵”意外变成同时改变 critic 权重。
3. F4 的 sample_hook 在 step 和对手推进后执行。计划用真实采样 mask 和 codec 识别角色行，
   禁止读取那时已经变化的 pending_decision 来标记旧样本。
4. 旧 F4 配置包含 conversion、unused_goods、role-distribution 等行为门槛。F20 只白名单复用
   课程/对手/模型基础值，独立实现结果导向的 evaluator，不调用旧整套晋级函数。
5. 旧全排列评测 M1–M13 每种子共 252 局。新计划明确使用每种子四焦点座位、
   对手相对顺序跨种子轮换的 F20 协议，不把较小工作量冒称为旧全排列协议。
6. `score_margin` 现有定义是本人减全场最高分，赢者为零，不写成对最强对手的领先分差。

## 4. 评测和统计设计

固定全部 13 个现有对手组合；开发 12 个原始种子，独立留出 96 个，每种子四焦点座位。
混合对手六种相对顺序在种子维度完整轮换，三个对手身份、四座位均严格配对。

| 项目 | 计划对局数 |
|---|---:|
| 吞吐 pilot（另计） | 624 |
| 六个训练模型 × 三个开发时间点 | 11,232 |
| 开发集 D0 缓存一次 | 624 |
| 留出六个最终模型及 D0 | 34,944 |
| 正式开发与留出合计 | 46,800 |

以上是计划数量，**尚未执行**。如果实测 12 小时不能支持最小训练档和完整评测，输出
BUDGET_INSUFFICIENT，不自动减种子、减对照或改门槛。

主比较 B−A，主指标为六个混合桌等权平均排名改善，同时与 D0 比较。
主指标要求点估计至少 +0.10 且配对区间下界大于零；还需跨训练种子一致性和控制组合非劣。
非劣使用区间下界，不把“没发现显著退化”当作通过。

区间对训练 replicate 和原始评测种子交叉重采样，先做相同座位/顺序的配对差。
三个训练种子仍是有限重复，不能只靠成千上万局评测夸大可信度。任何正结果只获得独立复验
候选资格，不自动晋级 D0；生产频率增长不能弥补结果门槛失败。

## 5. 本轮实际验证及耗时

本轮只有设计文档和说明文档变更，没有 F20 运行入口、PPO 更新或训练 checkpoint。
设计代码片段是在临时校验脚本中运行的纯逻辑/损失前向检查，不执行 optimizer.step。

| 检查 | 实际结果 | 实测耗时 |
|---|---|---|
| 9 个 Python 代码块语法及逻辑校验 | PASS | 首次 2.46 秒；复核 1.57 秒 |
| 固定 PPO 配置、value-loss/熵项、退火、codec 标记 | PASS，包含在上项 | 不重复计时 |
| 13 组合座位/相对顺序、对局数量、预算选档、零配对差 CI | PASS，包含在首项 | 不重复计时 |
| pytest：masked distribution 与 GAE | 5 passed | 1.25 秒 pytest 时间 |
| Ruff：src tests scripts validation | PASS | 未单独计时 |
| mypy：src | PASS，67 文件 | 未单独计时 |
| compileall：src scripts tests validation | PASS | 未单独计时 |
| 10 局随机完整对局，seed=0 | PASS，2570 决策 | 未单独计时 |

长期训练运行时间：**0；尚未启动**。本轮未做全量训练回归或声称未来 G1–G5 已通过。
未来报告须记录完整任务与正式训练的墙钟、各阶段耗时、并发配置和样本吞吐；不会用估计值
替代实测值，也不把进程时间累加成总墙钟。

实际命令：

```text
python runs/f20_design_validation.py
python -m pytest -q tests/training/test_masked_distribution.py tests/training/test_gae.py --basetemp runs/f20_design_pytest_tmp -o cache_dir=runs/f20_design_pytest_cache
python -m ruff check src tests scripts validation
python -m mypy src --cache-dir runs/f20_design_mypy_cache
python -m compileall -q src scripts tests validation
python scripts/play_random_games.py --games 10 --seed 0
```

## 6. 归档和 Git

- 本轮实际请求：`prompts/42_STAGE_F20_TRAINING_STANDARDS_LONG_PPO_DESIGN_PROMPT.md`。
- 本报告：`reports/45_STAGE_F20_TRAINING_STANDARDS_LONG_PPO_DESIGN_REPORT.md`。
- 可执行规格设计：`docs/stage-f20-long-ppo-plan.md`；标准：`docs/training-standard.md`。
- 从 F19 的 `d56f980` 创建 `codex/stage-f20-training-plan`；提交只包含本轮设计文档和索引。
- 远程备份目标：`origin/codex/stage-f20-training-plan`；最终提交哈希和推送状态见交付消息。
- 原有 33 个未跟踪历史 Prompt 文件保留。无训练产物进入 Git；未修改 main、Tag 或历史。
- 本轮没有可供部署的新模型；是否实施计划、以后是否合并或晋级，均是后续独立决定。

## 7. 来源

仓库依据：Report 39（F14）、Report 40（F15）、Report 44（F19）；
`ppo.py`、`stage_f4.py`、`stage_f4_eval.py`、`train_stage_f14.py`、`configs/ppo_stage_c.json`。

[PPO 原论文，第 5 节式 (9)](https://arxiv.org/pdf/1707.06347) 支持使用包含熵项的 PPO 目标。
角色专用熵与本轮退火/预算是本项目的预登记实验设计，不是论文已经验证有效的结论。
