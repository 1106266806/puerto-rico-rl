# F20 G1 前置实现与验收报告

日期：2026-09-24（Asia/Shanghai）。状态：**G1_PREPARATION_PASS；正式 F20 尚未启动**。

## 1. 范围与计时边界

用户在夜间 Sol 执行计划之后，单独要求先执行“这部分”。按紧邻上下文，本轮完成
G1 前置实现和验收。正式 pilot、六运行长期训练、开发与留出评测均未执行。
没有创建正式 F20 manifest，也没有开始夜间 12 小时的连续计时；G1 前置耗时单列。
夜间 G0 仍须重新核验 G1 与输入哈希，不能以本报告替代当时的正式 READY 检查。

Git 分支切换的可核验时间为 **01:07:38**，最终验证状态读取为 **01:27:34**；
这段工作窗口为 **19 分 56 秒**，包含阅读、实现、故障定位和测试，未包含之后的归档/Git。
具体命令的实测时间见第 4 节，不能将几个并行进程时间相加为总墙钟。

## 2. 已实现的 G1 基础

- F20 配置保持原 `ppo_stage_c.json` 严格加载，先验证 D0 SHA-256 和 F19 完整性。
- 独立 F20 updater 保留原 PPO 操作顺序、价值损失系数、Adam 状态及全 rollout 标准化；
  新增项仅为合法角色决策样本上的额外熵。A/extra=0 与原 PPO 精确相等。
- 角色标签用真实采样 mask 记录并核对 rollout 展平顺序；不读取推进后的 pending decision。
- 额外熵在跨越 80% 边界的整个 rollout 关闭；角色一视同仁，不读取生产条件。
- 四个焦点座位、相对对手顺序、实验 E 身份和历史 A/B/C 身份的映射已实现。
- F20 checkpoint 包含模型、Adam、F4 环境/课程/全局 RNG 和每个活动对手的状态；
  身份与源码哈希不符时，在加载权重之前拒绝恢复。
- 一个真实短 rollout 连续更新两次，中间保存/跨进程恢复；第二次更新的参数、Adam、
  对手/环境状态和指标与不中断运行相同。
- 新增一局 M4 对手组合的真实完整对局 smoke，终局排名与决策序列完整。
- `pilot/train/all/dev/holdout/summarize` 当前显式拒绝启动，避免把 G1 诊断误作正式实验。

G1 的可丢弃诊断 checkpoint 与日志位于被忽略的
`runs/ppo_baseline/stage_f20_role_exploration/g1/`；不会进入 Git 或替换 D0。
此次短 PPO 更新确实调用了优化器，但**正式训练样本数为 0**，没有正式 F20 checkpoint。

## 3. 历史兼容问题及解决

首次全量 pytest 有 2 项 F19 测试失败，原因不是策略结果：F18 `source_identity()` 将整个
`src/puerto_rico/**/*.py` 纳入历史指纹，新建 `src/puerto_rico/rl/stage_f20.py` 会使冻结
F18 manifest 与当前源码清单不同。

将仅新增的 F20 模块放到 `scripts/stage_f20.py` 后，F18 指纹与原 manifest 完全相等；
两项 F19 测试重跑通过，最终全量 pytest 全部通过。没有修改 F16–F19 脚本、报告、
运行产物或核心规则。主计划和夜间规格已记录新路径及原因。

## 4. 实际验证与耗时

| 检查 | 实际结果 | 实测耗时 |
|---|---|---:|
| D0 / 冻结对手 / F19 完整性预检 | PASS；D0 SHA-256 一致 | 最终 G1 命令内 0.050 秒 |
| 真实短 PPO + 跨进程恢复 | PASS；第二次更新完全一致 | 最终运行 4.471 秒 |
| M4 完整对局 smoke | PASS；25 轮、193 决策、焦点名次 1 | 1.554 秒 |
| F20 定向 pytest | 16 passed | 14.38 秒 |
| 全量 pytest | **346 passed** | 89.37 秒 |
| Ruff 全库 / 5 个新增 Python 文件 format check | PASS | 未单独计时 |
| mypy src / F20 三个新脚本 | PASS；67 + 3 个检查目标 | 未单独计时 |
| compileall | PASS | 未单独计时 |
| 随机完整对局 | 10 局 PASS，2570 决策 | 未单独计时 |
| 跨进程规则 replay | 2 局 PASS，1095 决策 | 未单独计时 |

最初尝试对新脚本执行不限制依赖的 mypy 时，发现旧 `train_stage_f11.py` 两条既有
`no-any-return` 错误；未改旧文件。最终对新脚本使用 `--follow-imports=silent`，并独立运行
`mypy src`；两者均 PASS。此差异作为验证范围保留，不写成“全仓库 mypy PASS”。

最终 G1 诊断 checkpoint：SHA-256
`FF238520F27799A238DFDAC44D0D1B346358A0DFA390F9373F1B234537E62C9F`。
D0 前后 SHA-256 均为
`DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90`。
诊断产物的身份绑定当前代码；代码变化后须重新跑 G1，不能恢复旧快照。

实际命令：

```text
python scripts/train_stage_f20.py --mode preflight
python scripts/train_stage_f20.py --mode g1
python scripts/evaluate_stage_f20.py --mode smoke
python -m pytest -q tests/training/test_stage_f20_training.py tests/training/test_stage_f20_evaluation.py --basetemp runs/f20_g1_target_pytest_tmp -o cache_dir=runs/f20_g1_target_pytest_cache
python -m pytest -q --basetemp runs/f20_g1_final_pytest_tmp -o cache_dir=runs/f20_g1_final_pytest_cache
python -m ruff check src tests scripts validation
python -m ruff format --check scripts/stage_f20.py scripts/train_stage_f20.py scripts/evaluate_stage_f20.py tests/training/test_stage_f20_training.py tests/training/test_stage_f20_evaluation.py
python -m mypy src --cache-dir runs/f20_g1_mypy_cache
python -m mypy scripts/stage_f20.py scripts/train_stage_f20.py scripts/evaluate_stage_f20.py --follow-imports=silent --cache-dir runs/f20_g1_mypy_cache
python -m compileall -q src scripts tests validation
python scripts/play_random_games.py --games 10 --seed 0
python scripts/validate_cross_process_replay.py --games 2 --seed 0
```

## 5. 剩余工作与状态

G1 完成的是夜间正式执行的技术前提，不是完整 F20 实验。G2–G5 还需实现
正式种子清单、吞吐 pilot、六个可恢复长期运行、46,800 局开发/留出评测、聚类统计及
最终归档。夜间 Sol 仍有代码工作；本轮没有可供晋级的新模型。

当前可复用文件：`configs/ppo_stage_f20_role_exploration.json`、
`scripts/stage_f20.py`、`scripts/train_stage_f20.py`、`scripts/evaluate_stage_f20.py`、
两份 `tests/training/test_stage_f20_*`。夜间从 G0 重验，而后按 G2–G5 继续；
不得把 `g1_recovery.pt` 当成正式训练起点。

## 6. 归档与 Git

- 实际 Prompt：`prompts/44_STAGE_F20_G1_PREPARATION_IMPLEMENTATION_PROMPT.md`。
- 本 Report：`reports/47_STAGE_F20_G1_PREPARATION_IMPLEMENTATION_REPORT.md`。
- 开发分支：`codex/stage-f20-long-ppo-role-exploration`。
- 只提交 F20 G1 代码/配置/测试、计划计时修订、README 和本轮归档。
- 原有 33 个未跟踪历史 Prompt 保留；临时日志和模型不提交。
- 最终 commit、push、工作区状态以交付消息为准；不合并 main、不建 Tag。
