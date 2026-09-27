# F24 冻结模型对手课程对照：工程验收通过，远程备份门槛停止

## 结论与状态

本轮完成 F24 局部课程、训练恢复、评测和控制器实现，并通过 G1 工程验收。源码冻结后生成本地提交 `a6f8ebee0922ded18eea456c140d8522b7acaf1d`。随后按协议两次正常推送到 GitHub，均因无法连接 `github.com:443` 失败。远程未核验收到 F24 提交，因此备份门槛未通过；**未启动六路 pilot、正式训练、校准或评测**，也未执行只在完整实验后适用的 G5。此停止与模型表现无关。

| 字段 | 实际值 |
|---|---|
| protocol | `stage_f24_frozen_pool_curriculum_v1` |
| execution_status | `NEEDS_HANDOFF` |
| engineering_status | `PASS` |
| backup_status | `PUSH_PENDING` |
| learning_evidence_status | `NOT_ASSESSED` |
| promotion_status | `NOT_AUTHORIZED` |
| pilot / formal training / calibration / evaluation started | 全部 `false` |

原 manifest 的 `started_at=1790532645.349`、`evaluation_finish_at=1790557200.0`、`deadline_at=1790560800.0` 未重置。终止记录在 `runs/ppo_baseline/stage_f24_frozen_pool_curriculum/final.json`；原 manifest 保留其创建时状态，不以展示字段覆盖历史。`runs/maintenance/github_backup_recovery/20260928_verified.json` 仅证明此前 F23 分支的备份，不证明 F24 已备份。

## 固定协议与实际数量

六运行 `s0A/s0B/s1A/s1B/s2A/s2B` 均应从同一 r0A 模型及 Adam 初始化；A 为原 F4 课程，B 为80%原课程加20%冻结模型池，两臂额外角色熵均为零。计划目标只能在完整 pilot 后从每运行131,072或262,144新增样本中冻结一次。本轮未进入该阶段，故每运行正式目标为 **null**，实际新增样本、update、完成对局、角色样本均为 **0**。没有训练终点，也没有课程分布或吞吐可报告。

| 阶段 | 固定目标 | 实际 | 缺失 |
|---|---:|---:|---:|
| pilot | 六运行各16,384样本、8 update；合计98,304样本、48 update | 0 | 全部 |
| 正式训练 | 六运行各选定 N，N∈{131,072,262,144} | 0 | 六运行；N 未冻结 |
| 评测校准 | 336个四座位分片、1,344局 | 0 | 336分片 |
| 完整探索评测 | 4,704个四座位分片、18,816局 | 0 | 4,704分片 |
| G5及统计 | 完整数据后的最终验收与固定统计 | 未执行 | 全部 |

因评测未开始，不计算 B−A、B−PARENT、A−PARENT 或任何效果标签。缺失清单见忽略目录中的 `missing.json`。D0 冠军身份不变。

## 工程实现与验证

本轮新增 `scripts/stage_f24.py`、`scripts/train_stage_f24.py`、`scripts/evaluate_stage_f24.py`，对应训练与评测测试、执行说明和 Prompt 56。实现了六分组课程适配、冻结 P0/P1/P2 对手、严格父模型身份、F24 恢复身份、以 `latest.json` 为唯一提交事实的逐 update checkpoint、receipt/里程碑/进度重建、四座位评测提交、固定预算与配对统计、控制器锁和自有进程监督。规则引擎、基础 PPO 和 F4/F20–F23 执行源码未修改。

`python scripts/train_stage_f24.py --mode preflight --workers 4` 完成 G1，验证记录为 `validation_g1.json`，`PREPARATION_READY.json` 为 PASS。实测命令及结果：

| 命令 | 结果 |
|---|---|
| 全量 `pytest -q`，使用 `runs/f24_g1_pytest_tmp` 与独立 cache | **469 passed**；955.31秒测试时间，命令956.57秒 |
| `ruff check src tests scripts validation` | PASS |
| `ruff format --check` 三个 F24 脚本与两个测试文件 | PASS |
| `mypy src` | 67个源文件无错误 |
| `mypy` 三个 F24 脚本 | 3个文件无错误 |
| `compileall -q src scripts tests validation` | PASS |
| 10局随机整局，seed 0 | PASS，2,570次决策 |
| 2个 seed 跨进程 replay | PASS，1,095次决策 |

定向测试包括原五组轨迹等价、标准 PPO 更新、A/B 跨进程两次更新恢复、事务边界、四worker调度、来源身份和64局同进程/跨进程评测回归。G1后再用实际文件复核准备凭证、父checkpoint及受保护输入身份，未发现差异。计算控制器与worker已退出，锁已释放；没有为本轮留下后台计算进程。

## 来源和哈希

| 来源 | SHA-256 |
|---|---|
| 父 r0A checkpoint，历史 update 数1,153 | `580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349` |
| F21 endpoint index | `3ADB4154C031D1A377840C37793926D8EFF9DEB01810B607FE19E368E7C37D01` |
| F23 final | `D3F02DA0EED92D4E0E67AC168FDFE499B4CB5CABE081817BBD3830FB52316267` |
| F23 seed manifest | `E46620F7CC730006CC1A8C114A937BC58786BE2387C308D93F650C204DC2319C` |
| F4课程配置 | `9E4C1FF1AEBA5CE5AA6144DDE1ABA7D97E042E02465158072CFE426BD703DB7D` |
| 基础 PPO 配置 | `A5003F1A2C493C092EA424DFF423B423A3FCA77CB6280DEFB0391EA239984437` |
| 冻结对手 registry | `FC891AD7C6F70E09C2A4A46CCB6BC5E7820960900D48A3E339FC96A7E93E5470` |
| F24 source manifest | `71870B035C9F739D0124141CB5D7E86BBFB22C0F72AE27B31D4939824FAB0D55` |
| F24 input manifest | `020B0E66FC0AE30226A36FBD94A5114457BED515A02BBE73C9D90E66FD70A5EC` |
| F24 seed manifest | `783F9537DA989A355D754F66C17686E14A39D5454D0490D9A5D6CBFBB7D784D1` |
| G1验证记录 | `A06F18D2B79CDCDE1F266A1573C1E9115B1C31273BD1A42D102D992770380FC6` |
| 准备凭证 | `C8566951907CE00DE9EBFADAA287DBCF9F7CECC4616A15A0FAF590FE0CFB04DA` |

源码身份记录 Python 3.14.2、NumPy 2.4.1、Torch 2.9.1+cpu。以上为本轮冻结/核验身份；无新正式模型哈希。

## 实际时间

| 事件/阶段 | UTC | 北京时间 | 实测秒数 |
|---|---|---|---:|
| 已有实验 manifest 创建 | 2026-09-27 18:10:45.349 | 2026-09-28 02:10:45.349 | — |
| G1完整验收命令开始 | 2026-09-27 19:33:25.892 | 2026-09-28 03:33:25.892 | — |
| G1完整验收命令结束 | 2026-09-27 19:50:06.148 | 2026-09-28 03:50:06.148 | 998.004 |
| 本地工程提交 | 2026-09-27 19:52:18 | 2026-09-28 03:52:18 | — |
| 两次 GitHub 推送尝试 | G1后 | G1后 | 21.420 + 21.410 = 42.830 |
| 计算与协议执行停止记录 | 2026-09-27 19:56:04.448 | 2026-09-28 03:56:04.448 | 从 manifest 起6,319.099 |
| 原评测截止 | 2026-09-28 01:00:00 | 2026-09-28 09:00:00 | 未到即停止 |
| 原绝对安全停止截止 | 2026-09-28 02:00:00 | 2026-09-28 10:00:00 | 未到即停止 |

实现、来源审计、归档、worker累计活动各自缺少可信独立计时，记 **null**，不从总墙钟倒填。pilot、正式 rollout、PPO、checkpoint、校准、评测、G5 均未启动，相应实测工作量为零；账本中的未记录耗时保持 `null`。worker活动时间不能与墙钟混算。报告及本地归档发生在计算停止记录之后，不计作 pilot 或训练时间。

## Git、备份及交接

当前开发分支 `codex/stage-f24-frozen-pool-9h`；远程 `origin=https://github.com/1106266806/puerto-rico-rl.git`。工程实现提交 `a6f8ebee0922ded18eea456c140d8522b7acaf1d` 仅在本地。首次推送和协议允许的一次重试均使用单次 `http.version=HTTP/1.1` 选项，约21秒后报告无法连接 GitHub 443。未做 force push；F24远程分支及提交未核验，因此 `PUSH_PENDING`。本报告另以独立本地提交保存，远程备份同为待完成。此前远程 `1acc9ebd230250729a4f81dac2137b5d667a6e07` 是旧分支记录，不代表本轮备份。

开始时原有33个未跟踪历史 Prompt 原样保留，未批量暂存；只暂存F24实现、测试、执行说明、Prompt和本报告。未合并 `main`，未创建或移动 Tag。归档为 `prompts/56_STAGE_F24_FROZEN_POOL_CURRICULUM_PROMPT.md` 与本 `reports/60_STAGE_F24_FROZEN_POOL_CURRICULUM_REPORT.md`。

本轮已写终止状态，当前协议不得用 `--mode all` 绕过备份门槛继续；如需后续运行，先核验 GitHub 备份并另定有明确授权、时间和身份的执行安排。没有模型优劣结论，也没有自动晋级。
