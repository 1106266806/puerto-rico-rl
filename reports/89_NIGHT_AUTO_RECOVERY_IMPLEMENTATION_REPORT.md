# 夜间自动修复机制实现与验证

日期：2026-10-25（北京时间）。范围：后续夜间运行保障机制、协议和隔离预演。
本轮没有启动新训练、创建游戏、更新模型、启动或恢复监控；未改写历史科学运行。

## 已实现

- `scripts/night_recovery.py`：冻结计划、仓库级夜间身份、不可变事件链、独占锁，
  自动执行故障留证→修复→原标准重验→本地提交→完整恢复核验→继续。
- 默认最多两轮、累计90分钟。包括失败的修复/重验；阶段共用额度。冻结的整夜
  和阶段绝对截止、单命令上限以及 monotonic 时间共同限制执行，重启不重置。
- 修复限定在逐文件白名单。用户已有暂存/未提交源码不能被混入；无关未跟踪文件
  保留；已有测试、保护文件和监督安全实现不能自改。提交前保留 staged diff，
  对常见凭据特征拒绝提交。只提交经过验证的允许文件，不操作 main/Tag/历史。
- 未知退出、输入/检查点完整性问题、越范围改动停止依赖链。普通修复验证失败
  可在剩余额度内再次修复；测试已覆盖第二轮通过后自动继续，不询问用户。
- PREPRODUCTION/PRODUCTION/MAINTENANCE 有序推进；生产期间默认不编辑源码。
  若提前登记独立运行保障文件，还须由不变验证器证明修改在冻结计算依赖之外且
  科学状态不变，才能提交并恢复。科学源码本身不热改、不迁移旧实验身份。
- 已提交阶段不重复执行；已完成阶段的过期截止不阻断后续仍在窗口内的阶段。
  修改同一夜的目录/计划/截止会与仓库级绑定冲突。只读 status 校验事件链。
- `scripts/night_process.py`：复用原生 JobScope、创建ticks、不可变发布。
  独立父进程保护整个监督树，命令使用私有 Job；超时或所有者死亡会回收其子孙，
  不影响兄弟进程。运行不依赖聊天心跳，不弹出交互窗口，不给命令 stdin。
- `scripts/night_rehearsal.py` 与 worker：独立临时 Git 仓库、真实进程、保存计数/RNG、
  注入故障、改代码、回归、提交、精确恢复、退出核验；夹具不执行训练或游戏。

用户授权和后续接入规则已写入 AGENTS.md、docs/training-standard.md 第7节、
docs/training-runtime-safety.md、docs/night-auto-recovery.md 和 docs/test-matrix.md。
原 F33–F35 等已冻结入口/协议不修改，后续新计划明确采用新入口及适配器。

## 验证与证据

最终联合回归命令：

```powershell
python -m pytest tests/training/test_night_recovery.py tests/training/test_training_runtime_safety.py tests/training/test_training_window_safety.py -q --basetemp runs/night_recovery_tests_10
```

最终结果：**76 passed，171.54秒**，记录在 `runs/night_recovery_tests_10.log`。
覆盖自动修复成功、第二轮成功、暂时故障无源码恢复、未知/科学/输入故障拒绝、
完整状态损坏、用户文件保护、预算/截止、阶段额度共享、禁止倒退、只读状态、
父进程死亡、孙进程回收和兄弟进程隔离，并联合现有长路径发布/窗口身份回归。

实际运行的其他检查：

```powershell
python -m ruff check .
python -m ruff format --check scripts/night_process.py scripts/night_recovery.py scripts/night_rehearsal.py scripts/night_rehearsal_worker.py tests/training/test_night_recovery.py
python -m mypy src
python -m mypy scripts/night_recovery.py scripts/night_process.py scripts/night_rehearsal.py scripts/night_rehearsal_worker.py --follow-imports=silent
python -m compileall -q scripts/night_process.py scripts/night_recovery.py scripts/night_rehearsal.py scripts/night_rehearsal_worker.py tests/training/test_night_recovery.py
git diff --check
```

全部 PASS；mypy 分别71个src文件及4个新增入口文件。格式检查5文件。
本次没有规则、引擎 RNG 或 replay 修改，因此没有新增随机游戏 rollout/科学 replay
计算；真实进程预演是本次端到端 smoke，不能冒充任何实验的完整 G1/G5。

独立预演：

```powershell
python scripts/night_rehearsal.py --output runs/night_rehearsal/delivery_20261025_verified
```

PASS。从计数4/RNG保存点恢复到8，结果与连续执行一致；自动修复阶段实测
7.406740800011903秒。隔离仓库的修复提交为
`674797c27c7806c757c5c1952acf6bc21b772a51`，不是项目代码提交。
结果：`runs/night_rehearsal/delivery_20261025_verified/rehearsal_result.json`。
修复日志、Git diff/提交、恢复凭证、原生启动和退出证据均在其 repo/runs/night 内。

最终进程复核使用 `python -m runs.night_recovery_postcheck_20261025`，读取最终回归
和独立预演的全部原生启动记录，核验创建ticks对应进程已退出以及 Job 关闭凭证。
结果保存在 `runs/night_recovery_postcheck_20261025.json`。
PASS：独立核验1,138个原生身份，无匹配存活进程。故意杀死owner的测试不会执行
finally，因此没有伪造其closed.json；该唯一预期缺失单独列出，并真实核验其已退出。
其余登记命令关闭凭证齐全。复核进程自身正常返回退出码0。

早期失败日志 `_01` 至 `_09` 均保留：修正了中文路径输出解码、测试文件CRLF、
Windows字节锁读取顺序和测试脚本编码。沙箱禁止现有硬链接/原生操作的检查使用
授权的真实系统验证，未降低原子发布或进程保护约束。中间70/73/74项PASS只作为
历史调试记录，最终以本报告的最终回归为准，不拼接历史结果冒充全量通过。

## 实际能力与接入边界

该入口会自动调用并核验提前登记的非交互 repair/validate/restore 命令。
本轮交付可运行的确定性修复预演和通用适配协议；没有偷偷配置联网LLM修复服务，
也不宣称能自动理解任意未知错误。后续生成具体实验计划时必须提供其真实修复适配器、
完整科学依赖、原验证命令和完整状态恢复证明，先做该实验自身的 instrument。
冻结验证器输出的 checks 必须来自实际检查，不能无条件填 true。

测试的RNG/计数恢复是隔离工程夹具，不是 PPO/Adam/实际对局完整恢复的证明。
未来训练必须继续通过原有完整恢复、科学规模、公平屏障、留出和晋级标准。
修复中途进程死亡或提交/凭证不确定时保留现场；没有足够证据不能盲目续跑。
监督器的范围检查是受信任适配器的防误改门槛，不是恶意代码安全沙箱。
当前真实执行后端是 Windows；其他系统不冒充提供同等原生退出保障。

## Git 与归档

分支：`codex/night-auto-recovery`，开发起点 `0005eeb`。
代码、测试、协议、Prompt、Report 作为本任务的逻辑提交；实际提交ID和正常推送
结果见最终答复及忽略目录中的交付凭证，不为嵌入本提交ID而改写历史。
远程：`https://github.com/1106266806/puerto-rico-rl.git`。
仅暂存本轮文件；原33个未跟踪历史文件原样保留。main/Tag 不变，不合并，
是否合并由用户决定。运行证据和预演临时仓库位于忽略的runs/，未声称远程备份。

归档：

- Prompt：`prompts/82_NIGHT_AUTO_RECOVERY_IMPLEMENTATION_PROMPT.md`。
- Report：`reports/89_NIGHT_AUTO_RECOVERY_IMPLEMENTATION_REPORT.md`。
- 后续协议：`docs/night-auto-recovery.md`。

没有覆盖历史编号，根目录没有新建重复 Prompt/Report。
