# F20 夜间执行规格补充审查报告

日期：2026-09-24（Asia/Shanghai）。状态：**设计补充完成，F20 尚未实现或启动**。

## 1. 本轮目的

将用户选定的 Sol Extra High 夜间任务压缩为固定实现、测试、执行与归档流程。
本轮不评价模型能力高低、不改变应用设置、不自动创建 Astra 任务，不执行 PPO。
主计划和训练标准继续有效；新补充是 `docs/stage-f20-night-execution-contract.md`。

## 2. 提前解决的具体决策

- 固定实现位置及复用函数，不允许为复用而重构旧 trainer/engine/schema。
- 新候选采用 F20_r0_A 等 ID，游戏焦点标签使用 E；历史 A/B/C/D0 不被实验臂覆盖。
- 配对评测的 permutation_index 固定为焦点座位，避免不同候选得到不同 RandomBot RNG。
- F4 恢复会重建对手；F20 扩展保存非神经网络对手的完整本地状态，并最后恢复全局 RNG。
  这是 F20 恢复契约的补充，不据此推翻历史 F19 完成的复现检查。
- PPOConfig 保持原配置，F20 实验元数据放外层；不能绕过严格 checkpoint 配置验证。
- 每 2,048 样本完成一个 update 后保存；每 65,536 样本按四运行/两运行两波公平轮转。
- 固定 seed 生成与排除规则、pilot 模型选择、吞吐估算，不按结果选种子/样本量。
- 校正留出预算为 2.50 小时，给第 10.75–11 小时活动任务收尾留空间。
- 跨越 80% 的 rollout 提前关闭额外熵，确保最后至少 20% 样本只使用基础熵。
- 固定 COMPLETE/INVALID/INCOMPLETE/预算不足优先级和五类证据标签，不由报告作者凭感觉判定。
- 固定故障矩阵：机械修复可继续；算法/恢复语义分歧、信息边界或 Git 历史冲突生成交接包。
- Git 网络失败只有限重试，备份失败与科学结果有效性分开报告。

未改变两臂、三个重复、终局奖励、冻结对手、最大 12 小时或效果/非劣门槛。

## 3. 留给实际执行和 Astra 的边界

夜间仍包含新增实现，不能宣称已经成为现成的一键作业。要接近纯机械运行，
须先完成 G1 并通过实际更新等价与跨进程恢复测试；当前只有设计代码片段校验。
若把实现也交给夜间 Sol，允许其按规格实现并在 G1 通过后自动继续，不额外设人工签字关卡。

以下信息不能在本轮设计中凭空确定：

1. 新代码能否通过完整更新等价和恢复验收；失败语义不明交 Astra。
2. 实际硬件支持哪个新增样本档；由 pilot 公式机械选取。
3. 执行当时输入/哈希/历史 seed 上界是否齐全；缺失时生成明确证据清单。
4. 未预见的规则、统计或版本冲突；不允许夜间自行修改协议。
5. 结果对应的下一项研究及晋级；本轮只输出预定义候选标签，D0 不自动替换。

`needs_astra.json` 固定记录检查点、原因、期望与实际、复现命令、证据路径、
已尝试修复、最后有效 checkpoint、源码提交及剩余墙钟，避免接手时重新全库探索。

## 4. 本轮验证与运行时间

| 检查 | 实际结果 | 实测时间 |
|---|---|---|
| 新规格 3 个 Python 块、交接 JSON、256 种判定组合 | PASS | 最终复核 0.119 秒 |
| 模型标签隔离、预算边界、三档全部 rollout 的退火边界、表格结构 | PASS，包含在上项 | 不重复计时 |
| 主计划原 9 个代码块完整逻辑校验 | PASS | 1.503 秒 |
| masked distribution 与 GAE 单测 | 5 passed | pytest 1.29 秒 |
| Ruff | PASS | 未单独计时 |
| mypy | PASS，67 文件 | 未单独计时 |
| compileall | PASS | 未单独计时 |
| 10 局随机完整 smoke | PASS，2570 决策 | 未单独计时 |

临时校验脚本首次运行因未添加 src 导入路径失败，已在被忽略的 runs 脚本中修正并复核。
本轮未执行完整 F20 G1，也未跑全量 pytest；不将纯逻辑校验冒充实际 PPO 更新/恢复验收。
PPO 更新数 0，新训练 checkpoint 数 0，正式训练墙钟 **0 秒**。
完整交互未独立计时，不用估计数冒充实测总时长。未来正式报告仍须记录全部阶段和总墙钟。

实际命令：

```text
python runs/f20_night_contract_validation.py
python runs/f20_design_validation.py
python -m pytest -q tests/training/test_masked_distribution.py tests/training/test_gae.py --basetemp runs/f20_night_pytest_tmp -o cache_dir=runs/f20_night_pytest_cache
python -m ruff check src tests scripts validation
python -m mypy src --cache-dir runs/f20_mypy_cache
python -m compileall -q src scripts tests validation
python scripts/play_random_games.py --games 10 --seed 0
git diff --check
```

临时校验脚本/结果和缓存留在被忽略的 runs 下，不进入提交。

## 5. 归档与版本管理

- 新 Prompt：`prompts/43_STAGE_F20_NIGHT_EXECUTION_CONTRACT_DESIGN_PROMPT.md`。
- 新 Report：本文件；不改写 Prompt 42 / Report 45。
- 分支：`codex/stage-f20-training-plan`；本轮起点 `e6442c6`。
- 本轮提交仅含两份已有设计文档修订、新执行规格及上述 Prompt/Report，共五个文件。
- 原有 33 个未跟踪历史文件保留；未修改 main、Tag、旧脚本或模型。
- 上轮推送因 connection reset 未成功；本轮将正常尝试远程备份，最终提交/推送状态见交付消息。
- 是否合并由用户决定；本轮没有可晋级的新模型。

## 6. 依据

源码：`ppo.py`、`stage_f4.py`、`stage_f4_eval.py`、`crossplay.py`、
`scripts/train_stage_f14.py`、`bots/random_bot.py`、`bots/strategic_heuristic_bot.py`。

使用 OpenAI Docs 技能核对提示词组织建议：
[官方 Best practices](https://learn.chatgpt.com/guides/best-practices) 建议明确目标、上下文、
约束和完成条件，并用测试核验；本项目故障矩阵、参数和角色分工是本轮设计，
不包装为官方保证 Sol 夜间执行必然成功的结论。
