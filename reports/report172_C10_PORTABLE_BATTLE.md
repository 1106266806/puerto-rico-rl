# C10 · 新版可视化对战与 Windows x64 离线包

[用户委托](../prompts/prompt136_C10_PORTABLE_BATTLE.md) · [朋友版使用说明](../docs/c10-friends.md) · [完整版使用说明](../docs/c10-complete.md) · [终局战报](report173_LOCAL_BATTLE_MATCH_REPORT.md) · [原始 C10 结果](https://github.com/1106266806/puerto-rico-rl/blob/644eafab7e751278931c7c4968468d25f1980329/reports/report317_PUBLIC_LAND_SCALE_RESULTS.md)

**朋友版只附自研 C10，直接解压即可开桌。** 使用修复农庄后的四人局新版规则与可视化界面。完整版另附可选的 Evolver 1.52，保留其原默认选择。社区移植的上游再分发许可尚未确认，给朋友优先用不含 Evolver 代码文件或策略资产的朋友版。两版都不需要训练环境。未改原目录、旧版界面、旧包、既有存档或训练分支。

## 交付

本机目录为 `F:\PuertoRicoReleases\C10-Report317`。`朋友版\启动对战平台.cmd` 是从下表朋友版完整解出的干净副本。另有 `SHA256SUMS.txt`。测试存档位于其他目录。

| 文件 | 默认端口 | 条目 | 字节 | SHA-256 |
|---|---:|---:|---:|---|
| 波多黎各-C10-朋友版-Windows-x64.zip | 8770 | 2,072 | 37,670,164 | `e5888576d1d6acd0c7aa649fb370a941d54f49e616cd252236b7b164d18d75f1` |
| 波多黎各-C10与Evolver-完整版-Windows-x64.zip | 8771 | 2,087 | 38,753,109 | `b13aa82d380a77c2e1cc05cad9737d11064a3566050eb66e322521a5f7b6421b` |

首次在新机器的本地可写 NTFS 短路径完整解压。双击启动，浏览器打开本机 /battle。两版的服务都只绑定 127.0.0.1，存档在 `runs\local_battle_ux`，战报在该目录下的“战报”子目录。程序启动后生成本机专属的推理沙盒，搬运时使用原 ZIP。自带 CPU 推理、Python 3.14、NumPy、Web 服务、前端与固定参数。仍需要 Windows x64、浏览器及 Windows 应用容器功能。

## 原模型和合法信息

- 对照 [Report171](report171_BATTLE_HACIENDA_V2.md) 的新版界面和修复版本 `fde3d0e`，从 `fba56b0` 独立分支，战报提交 `218f37c`，C10 与打包代码 `f574f77`。旧 8765 对战界面保持原样。
- Report317 的随机桌首位份额为 55.096%。本次选用当时原版 C10，研究身份仍保留。没有重训、改变奖励、更新模型，未启动第 1.5 阶段。以下只记录产品适配验证。
- `scripts/export_battle_c10.py` 核对 D、F 两份独立原件的 `PR_PUBLIC_LAND_SCALE_01/LAND_EXT_1218_1517_S/locked.json` 及三份完整状态，依次为 `e436a53f…`、`6dc8e52d…`、`e5b30b0e…`，每份都是 C、10,240 局。完整 SHA 固定在 [推理模块](../src/puerto_rico/server/battle_c10_worker.py)。安全只读加载后按每成员的参数键排序，导出纯小端 float32 数组 2,241,816 字节，SHA-256 `8fc8c9dde6c3af4f463c035cac08796c1d4068036826a576af7763362ea205a9`。未带入优化器、训练配置、种子、旧局或可执行模型序列化。
- 宿主用当前可见观察、生产和行动机会特征、合法候选、微动作前缀，以及公开开拓者事件重建总量和作物比例估计。裁判调整公开土地时按分支的已核实历史同步市场数量。C10 不接收真实暗堆、逐类弃牌数、对手秘密 VP、显示层 OPEN_VP、游戏标识、存档或种子。强制动作直接执行。其余动作包含合法跳过，按稳定 ID 对齐三成员输出，逐成员 float64 softmax 后等权平均，贪心取最大项，完全相同取最小 ID。行动提交仍由原引擎复验。
- 在独立 Windows LPAC 受限进程中运行四层宽 64 的 NumPy 推理，加载前验证运行时和参数摘要。实测三个包外文件及两个网络请求被拒绝，权重只读，独立临时目录可写。模型或身份失效时返回错误，不换成其他策略。

## 可复查的工程证据

1. `python -I -B scripts/check_training_rules.py <研究树>` 对照 18 个规则与 RL 文件，`basic-4p-v2 / 3 / 2`，归一化摘要 `cd8847e0cdf1b57295b4a7c371adc7ca8108bcbb2cdd2883cce01027e7a49af0`。
2. `scripts/verify_battle_c10.py <研究树> <原封存目录> runs/portable/c10.f32` 使用四份已封存的 DEV 0000…0003 动作序列。以原编码及 PyTorch 前向检查四席。合计 804 个已记录焦点动作全部一致，含 543 个非强制选择、261 个强制动作及两次洗牌。逐步土地输入和全体非强制候选的编码相等，三成员融合的动作概率最大绝对误差 8.46×10⁻⁷。该比对不保证在所有硬件和极接近的概率下逐位相同。
3. `pytest -q -p no:cacheprovider` 覆盖 `tests/unit/test_battle_c10.py` 及 `tests/integration/` 中的 test_battle_hacienda、test_battle_board_targets、test_battle_storage_form 和 test_battle_session。首轮 60 项通过。补上裁判公开土地调整后，C10 专项 8 项通过，同组回归除两项长局外其余 59 项通过，未重复计算两轮样本。终局结果与冷恢复另见 Report173。`ruff check`、`ruff format --check` 以及以研究脚本目录为 MYPYPATH 的 `mypy --follow-imports=silent` 针对相关 13 个 Python 文件通过。未做全仓回归。
4. 按 `VITE_PORTABLE_BATTLE=1` 在 web 构建，使用 `index-DiiCKj2v.js` 和 `index-GjyoM5pQ.css`。新版菜单含战报提示，无旧版链接。`scripts/package_c10_battle.py <Report171原包> <c10.f32> <目标.zip>` 默认生成朋友版，附 `--complete` 生成完整版。仅从核准哈希的原压缩包引入运行时和指定资产。逐件检查两包的清单、文件名、哈希、后端源码和前端内容，确认无存档、环境配置、训练权重或用户数据。
5. 在独立中文空格路径解开两份实际 ZIP，PATH 仅保留系统目录、Python 环境指向无效路径、禁用 pip 下载并设置不可用的外网代理。用真实 `启动对战平台.cmd --no-browser --port <临时端口>` 启动，访问 /battle、JS、CSS、模型目录及本机对局 API。朋友版仅列 C10，从 6 个候选中执行 ID 17。完整版 C10 从 7 个候选中执行 ID 0，Evolver 从 6 个候选中执行 ID 18。两版均验证两种真人席位模式、真实 AI 合法动作、手动导出无 seed、关闭后重新启动恢复 C10 身份与相同局面指纹。四次启动后进程和监听端口均已释放。
6. 此次测试在同一台 Windows x64 机器上完成。服务测试使用临时端口并禁止自动唤起浏览器。未在另一台实体电脑做人工玩家测试。压缩包、参数与运行数据只存本地，开发分支仅备份代码、测试、说明和摘要。
