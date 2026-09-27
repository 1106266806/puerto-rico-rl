# F23.1 冻结清单与恢复链工程修复报告

## 执行边界与故障原因

本轮仅修复和工程验收。旧 F23 v1 仍为 INVALID；本轮不启动正式 CALIBRATION、CONFIRM、完整固定重放或 PPO 训练，不创建未来实验 manifest。D0 不晋级。新身份为 `stage_f23_ecology_robustness_v2`；工程目录为 `runs/engineering_validation/stage_f23_v2/`。

原错误发生在再次预检：TABLES 的 tuple 被 JSON 保存为数组并读回为 list，旧 `write_once()` 直接比较 Python 容器，从而把语义相同的输入判为变化。旧实验没有运行正式评测，这个错误不提供模型效果证据。

## 修改与回归范围

- 严格 JSON 规范化：tuple/list 等价，数组顺序和数值类型仍严格；拒绝非有限值、非字符串键及隐式对象转换。已有相同文件不改写，差异显示首个字段。
- 工程 preflight 与正式 all 分离，准备凭证先于正式 manifest。INSTRUMENT 使用独立身份，正式阶段不能复用其任务。
- 恢复验证源码、输入、任务、预算、重放证据和完整验收命令，不仅检查 PASS 标记。单独执行模式同样检查运行身份和终止状态。
- 跨进程重放有父进程启动/执行期限和有界回收。旧 F23 预留但未使用种子明确进入未来排除记录。
- 四 worker、八个真实仪器分片：先完成第一波并安全暂停，释放锁后显式恢复缺失任务；另执行同进程参考，对动作、RNG、终局、收益和公开诊断逐字段比较。仪器采用旧 F22 CALIBRATION seed，不计入未来正式结果。

未修改 F20–F22 执行代码、规则引擎、模型、桌型或统计门槛。只修改 F23 入口、测试和执行说明。

## 验收记录

**工程验收 PASS。** `preflight` 正常退出，生成 PREPARATION_READY 和 handoff 后停止；正式 v2 manifest 不存在，未运行正式 all 入口。

定向测试阶段：33 passed，pytest 78.62 秒。一次更早的真实 worker 测试被同时进行的文件编辑触发了源码变化守卫；保留严格校验，停止编辑后重新执行通过。最终全量验收必须重新覆盖最终源码。

## 归档与版本边界

实际执行规格完整保存于 `prompts/53_STAGE_F23_MANIFEST_RECOVERY_REPAIR_PROMPT.md`。原 Prompt 52、Report 55 与旧 F23 运行产物不覆盖。本报告使用独立的 Report 56 编号。

分支：`codex/stage-f23-manifest-recovery-repair`，起点 `c5e5d21`。只暂存本轮文件；原有33个历史未跟踪 Prompt 保留。未修改 main、未创建或移动 Tag。

## 最终验收与实际数量

两次同进程来源审计及一次独立进程审计均通过，同一 input_manifest 的 SHA-256 与修改时间完全不变。源码冻结证据和终止状态拒绝、严格 JSON 类型、不可变写入等回归纳入全量测试。

真实仪器使用既有 F22 seed `260000000`，X01/D00/D03/H03 × D0/r0A，共8分片；先安全暂停于4分片，再恢复至8分片。四worker每个任务恰好提交一次，另作同进程参考，总计64局。动作、RNG、排名、终局、真实收益及公开诊断完全一致。

新增正式校准0分片／0局，新增正式确认0分片／0局，新增正式训练0样本／0更新。全仓库 pytest 包含已有 PPO 更新/恢复单元回归，其临时仪器产物不属于本轮训练实验；F23 入口没有调用训练或保存训练权重。

| 验证命令 | 结果 | 子进程实测秒数 |
|---|---|---:|
| `python -m pytest -q --basetemp runs/f23_1_pytest_tmp -o cache_dir=runs/f23_1_pytest_cache` | PASS | 802.899 |
| `python -m ruff check src tests scripts validation` | PASS | 0.200 |
| `python -m ruff format --check scripts/evaluate_stage_f23.py tests/training/test_stage_f23_evaluation.py` | PASS | 0.152 |
| `python -m mypy src --cache-dir runs/f23_1_mypy_cache` | PASS | 26.233 |
| `python -m mypy scripts/evaluate_stage_f23.py --follow-imports=silent --cache-dir runs/f23_1_mypy_cache` | PASS | 16.494 |
| `python -m compileall -q src scripts tests validation` | PASS | 0.191 |
| `python scripts/play_random_games.py --games 10 --seed 0` | PASS | 0.383 |
| `python scripts/validate_cross_process_replay.py --games 2 --seed 0` | PASS | 1.257 |

pytest：**450 passed，800.48秒**；表中802.899秒包含进程启动收尾。mypy src覆盖67个文件，F23入口单独类型检查1个文件，不宣称全仓库脚本 mypy 通过。随机整局10局／2,570决策；跨进程replay为2个seed、4个Governor配置／1,095决策。全量测试保留既有通用调度器的READY延迟、重复ACK、提交前/后退出及有界回收用例。没有排除失败项，没有重跑千局规则验收。

## 独立工程时间

| 阶段 | 开始UTC／北京时间 | 结束UTC／北京时间 | 墙钟秒数 |
|---|---|---|---:|
| 记录起点至工程预检（实现、定向检查合计） | 2026-09-27T03:19:35.595+00:00 / 2026-09-27T11:19:35.595+08:00 | 2026-09-27T03:32:17.261+00:00 / 2026-09-27T11:32:17.261+08:00 | 761.666 |
| 重复来源审计／跨进程重入 | 2026-09-27T03:32:17.261+00:00 / 2026-09-27T11:32:17.261+08:00 | 2026-09-27T03:34:25.538+00:00 / 2026-09-27T11:34:25.538+08:00 | 128.277 |
| 真实仪器／暂停恢复／参考比较 | 2026-09-27T03:34:25.538+00:00 / 2026-09-27T11:34:25.538+08:00 | 2026-09-27T03:37:15.258+00:00 / 2026-09-27T11:37:15.258+08:00 | 169.720 |
| 全量验证及结束完整性核对 | 2026-09-27T03:37:15.258+00:00 / 2026-09-27T11:37:15.258+08:00 | 2026-09-27T03:51:47.788+00:00 / 2026-09-27T11:51:47.788+08:00 | 872.530 |

工程记录起点至验收通过：**1932.194秒（约32分12秒）**。该起点来自独立 engineering_manifest；更早的初始只读检查未独立计时。实现、故障定位与定向检查的独立拆分为 null，不把合计伪称纯编码时间。报告和远程备份耗时在交付记录另列。

8个仪器worker生命周期活动累计（SPAWN→RETIRED，包含初始化及等待）为 **187.172秒**；其中8分片任务receipt累计 **100.656秒**。二者均不是总墙钟，也不与墙钟相加。全仓库测试的全部内部worker活动未统一记录，保留 null。

## 哈希与历史保护

旧 F23运行目录15个已存在文件前后SHA-256变化为0；旧源代码在c5e5d21的Git内容验证，兼容Git LF与原Windows CRLF的实际字节哈希。F20–F22来源、完整F22库存、训练终点身份和模型通过真实来源审计复核。

| 项目 | SHA-256 |
|---|---|
| D0 | `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |
| r0A | `580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349` |
| r1A | `7ECFE1DA45EA68A6714558E4C4515EC120407DA1B7A86D1A00B64699D1D4333C` |
| r2A | `2E45F07409F103C01673B9EA197F68E354448BD42D18322F8EE81EAE8D2B7742` |
| 工程 input_manifest.json | `31C66523E9E4329519DEB2023DAE8254C553463FB5CB30EF15D16D5E86F00469` |
| 工程 PREPARATION_READY.json | `13F86F21C1479A28DBFD35BA4DDE24A054653E5C7C6E77E233AC71BBB1CB472A` |
| 工程 instrument_evidence.json | `C782F28ECC0FE357BA623D225DEE6B5A75C72146271617AB92701A5F24CB9ED8` |
| 工程 validation_g1.json | `A25755D6638261E92AB1828D0C2DF8B45DD447EF46B5BA1752FE6BAE73AB5294` |

准备凭证绑定代码、测试、说明、依赖/运行时、输入及验证证据；未来启动时重新核验。旧v1 CALIBRATION与CONFIRM命名空间分别以“预留、未使用”排除，未将它们称为已执行。

## 停止交接

`engineering_status=PASS`；`learning_evidence_status=NOT_ASSESSED`；`promotion_status=NOT_AUTHORIZED`；`training_started=false`；`formal_calibration_started=false`；`formal_confirmation_started=false`；`experiment_manifest_created=false`；`remaining_blockers=[]`。

未来由用户切换 Sol xhigh 并明确启动后，才执行 `python scripts/evaluate_stage_f23.py --mode all --workers 4`。本轮未执行该命令，未启用heartbeat或后台实验控制器。新实验届时才开始12小时时钟。

## Git 与交付记录

- 工程修复、测试、说明、完整Prompt与报告已保存为本地提交 `58afa60`。
- 当前分支：`codex/stage-f23-manifest-recovery-repair`。
- 目标远程：`origin/codex/stage-f23-manifest-recovery-repair`；origin 为既有 GitHub 仓库。
- 正常 push 共尝试2次，均在约21秒后因无法连接 github.com:443 失败；没有自动重写代理配置、没有强推，`backup_status=PUSH_PENDING`，upstream未设置成功。
- 本交付状态补记单独保存为后续报告提交；除本轮5个文件外未暂存其他内容。原有33个未跟踪历史文件保持不变，不能称整个工作区clean。
- 已跟踪内容在交付提交后应无未提交差异。不合并main、不创建Tag；本轮不需要用户决定合并，工程验收不等于发布。

交付记录时间：**2026-09-27T03:56:23.250+00:00 UTC／2026-09-27T11:56:23.250+08:00 北京时间**。从独立工程记录起点至本交付记录为 **2207.655秒**；工程PASS之后的报告完善、暂存审查、提交与两次备份尝试区间为 **275.461秒**。这一区间为交付墙钟，并不冒充纯文档编辑耗时。

工程已经结束并停止，准备凭证有效；剩余交付问题仅为远程备份。网络恢复后先正常 push 此分支，再由用户决定何时切换 Sol xhigh 启动评测。
