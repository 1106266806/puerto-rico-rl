# 新版对战模拟器 · 农庄规则修复与训练基线

[用户委托](../prompts/prompt135_BATTLE_HACIENDA_AND_PUBLIC_LAND_DESIGN.md) · [规则依据](../docs/rules-reference.md) · [离线包说明](../docs/portable-battle-release.md) · [记牌对照方案](https://github.com/1106266806/puerto-rico-rl/blob/0f4efbdd137a30e6e1b7ac390e7b4c62de3ad159/reports/report312_PUBLIC_LAND_MEMORY_DESIGN.md)

**此修复包的新对局使用修正后的规则。成员对照可以继续。** 用户先前使用的改版对战界面来自 `codex/local-battle-ux` 的 `0cbc8be`。本次从该界面独立分支，复用已有规则修复 `fa94e39`，以 `fde3d0eecc20c1d98e612405f4fc99f9c6f442e3` 固定可玩版及后续训练的规则基线。旧界面 8765、原改版目录、旧包与旧局均未写入，也没有改动研究分支或当前控制器。

## 使用方式

| 项目 | 本地相对路径或值 |
|---|---|
| 本工作树 | `F:\CodexWorktrees\battle-ux-hacienda-v2\puertorico` |
| 已解压入口 | `runs\新版模拟器\启动对战平台.cmd` |
| 重新部署 | `波多黎各可视对战平台离线版.zip`，解压到新的空目录 |
| 压缩包 | 2,078 个文件，36,651,982 字节，SHA-256 `2f55af67c229912717b13533603dd2a2cae3290fcf13a3e0f53855a2a6602c1b` |
| 默认对手 | Evolver 1.52，可用 1 真人或 3 真人模式。未装入 N 或记牌模型 |
| 新局规则 | `basic-4p-v2`，动作 3，观察 2。服务启动后可读 `/api/v2/models` 的顶层 `ruleset_version` |
| 旧局 | 原位置原程序继续。不要覆盖旧目录或搬入旧 `runs`。API 版本、存档协议、模型的训练出处与本局规则各自标识 |

## 为什么不用停另一窗口

当前评测 `PR_EVOLVER_R40_MEMBERS_01` 的[对局入口](https://github.com/1106266806/puerto-rico-rl/blob/397659d21f2273c0f0fb35cd8d1186df0fab1f84/scripts/members_game.py#L218-L230)要求三版本为 `basic-4p-v2 / 3 / 2`。[准备阶段](https://github.com/1106266806/puerto-rico-rl/blob/397659d21f2273c0f0fb35cd8d1186df0fab1f84/scripts/members_ops.py#L81-L145)还会核对训练源码和对手资产。它使用已修正的无界面规则核心。旧可视化目录仍提供对手文件，故此次修复及重新配置的专用沙盒均在新目录进行。

只读核对研究工作树、修复版工作树及解压版，18 个规则与 RL 文件逐件一致。统一换行后的清单摘要为 `cd8847e0cdf1b57295b4a7c371adc7ca8108bcbb2cdd2883cce01027e7a49af0`。未修复的改版界面作反例时，检查器准确检出 `engine.py` 和 `model.py`。本版两个 Evolver 适配文件还与 R40 归档逐字节相同。此处证明农庄规则一致，未审签另一窗口的科学结果。

## 已验证的行为

- 依据 [Rio Grande Games 原版第 3 页](https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf#page=3)和[第 9 页](https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf#page=9)，已配工农庄先额外抽一块种植园并放置，不能把暗抽换成矿。正常步骤保留明牌、跳过和有资格时的一块采石场。岛屿容量、矿库存和建筑配工仍有效，救济院不作用于额外暗抽。
- 从模拟器 API 取出真实农田面板的合法目标并提交。开拓者本人、有工人的建筑舍、两项同时具备均能正常拿一块矿。未配工及无资格者不能强交。验证取地后岛屿和库存、动作掩码、下家、保存及冷载后下一步一致。
- 老规则存档在应用动作或加载对手前被拒绝，原文件不变。旧权重的训练出处未改写。游戏展示用的 OPEN_VP 不得用于策略输入。

## 工程复核

在独立工作树中用单线程、低优先级和隔离的测试存档运行。测试集按最终完整运行去重，合计 **234 项通过**。

| 复核 | 结果 |
|---|---|
| Python 3.12 的 `python -B -m pytest -q -p no:cacheprovider tests/rules tests/integration/test_rl_interface.py tests/integration/test_random_rollout.py tests/unit/test_engine.py tests/unit/test_action_codec.py` | 149 通过，含随机动作掩码与整局回放哈希 |
| Python 3.14 的 `python -B -m pytest -q -p no:cacheprovider tests/integration/test_battle_board_targets.py tests/integration/test_battle_hacienda.py tests/integration/test_battle_session.py tests/integration/test_battle_storage_form.py tests/integration/test_battle_evolver.py tests/unit/test_battle_evolver_assets.py tests/unit/test_battle_evolver_policy.py tests/unit/test_catalog.py tests/unit/test_replay.py tests/unit/test_visibility.py tests/integration/test_end_condition_replays.py` | 84 通过，含两种席位模式的真实隔离对手、冷恢复、重试、拒绝及秘密信息扰动。设置 BATTLE_EVOLVER_LPAC_PACKAGE 为独立包，使用独立 --basetemp |
| `python -B -m pytest -q tests/unit/test_check_training_rules.py` | 1 通过，覆盖换行、同名版本漂移、额外规则模块及双侧同时偏移 |
| `python -I -B scripts/check_training_rules.py <目标目录>` | 研究工作树、解压版均通过，旧界面按预期拒绝。仅检查静态文件 |
| `python -B -m mypy` 与 `python -B -m ruff check` | 14 个涉及的 Python 文件通过。格式检查覆盖 13 个整文件及引擎的三段改动，整份引擎仍有两处旧换行风格差异，保留与已验证核心的源码一致性 |
| `scripts/provision_battle_evolver_lpac.py`、`scripts/package_portable_battle.py` 和随包 `scripts/start_portable_battle.py --no-browser` | 重建沙盒，检查 3 次文件拒绝、2 次网络拒绝、只读资产和可写临时目录。逐项核验压缩包，独立解压后使用临时本机端口。网页、JS、CSS 和模型状态核验通过，Evolver READY，未在交付目录创建对局，测试服务已退出 |

排查过程中，系统共享 pytest 临时目录不可读，改用独立目录。首次配置沙盒时 F 盘继承权限无法对临时目录设置低完整性，改为先创建私有临时目录再授权给专属隔离进程，失败副本留在独立工作树的忽略目录。首次完整界面回归有 5 个存档用例失败，同样测试换短目录后全部通过。现在临时文件仅用 UUID，保留同目录、落盘、读回、硬链接发布及冲突拒绝。以原长度重跑后全部通过，另加长路径用例。未声称支持任意长路径。

没有启动土地记牌训练、科学对局、选模或实验控制器。本次没有进行人工玩家测试或浏览器人工点击验收。源码与文档适合开发分支备份，压缩包、隔离运行时、存档和大权重不进入 Git。
