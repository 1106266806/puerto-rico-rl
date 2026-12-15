# 随机抽取三位 Evolver 后，N09_P 的优势还在吗？

2026-12-15 · [预登记](../prompts/prompt226_N09_RANDOM_EVOLVER_PILOT.md) · [历史固定对手](report296_FINAL_PROJECT_NOON_RESULTS.md) · [逐局数据和统计](evidence/report299_random_evolver.json) · [课程报告材料](report297_FINAL_PROJECT_RESEARCH_EVIDENCE.md)

**在这批随机阵容中没有保留优势。** N09_P 在 64 局中独占第一 1 次，第二 3 次，第三 23 次，第四 37 次。没有并列首位。60 局排在后两名。即使没有一次抽到 E6，N09_P 仍然经常落后。原先的 66.41% 只能描述特定三名固定对手同桌的结果。

## 一、实验口径

冻结 N09_P。s0M 负责基础决策，市长采用 N08_Y 三模型集成，普通选地使用 N09 的公开产能修正。本次选地修正实际改变 95 次决策。没有训练、搜索、调参或玩家输入。

在项目 Basic Game 四人 v2 引擎里直接调用新版棋盘 UI 的 Evolver 1.52 对手模块。每局焦点一席对三位 Evolver。64 个独立游戏种子和 64 个独立策略命名空间由固定域、标签及局号的 SHA-256 派生，每席恰好 16 局。对手沿用 UI 按命名空间和绝对席位生成 24 位种子、逐席独立执行 VB 随机抽取的方式。每席使用相应工作表的第 6 至 2005 行，允许重复。实际 192 个对手席位包含 181 个不同的行号、189 个不同的席位与行号组合。第 6、1973、1996、1910 行本次均未抽到。不同索引未必意味着不同打法。

## 二、结果

| 指标 | 点估计 | 95% 分层 bootstrap 区间 |
|---|---:|---:|
| 分摊首位率 | 1.56% | 0.00% 至 4.69% |
| 平均名次 | 3.500 | 3.344 至 3.641 |
| 平均终局 VP | 33.83 | 32.33 至 35.34 |
| 相对三位对手均分的 VP 差 | −9.98 | −11.57 至 −8.39 |

每局仅计一个焦点结果。按焦点席分层，每层有放回抽 16 局，合并后计算均值。随机种子 20261215，10,000 次，双侧线性百分位。名次按一加严格领先人数计算，并列第一按 1/k 分摊。首位仅观测到一次，经验自助区间对稀有事件的覆盖可能不足，不能把 4.69% 解读为真实胜率上限。名次与分差提供了额外证据。

| 焦点席（从 0 起） | 首位次数 / 局数 | 平均名次 | 平均 VP | 相对分差 |
|---|---:|---:|---:|---:|
| 0 | 0 / 16 | 3.5625 | 32.81 | −11.63 |
| 1 | 1 / 16 | 3.2500 | 36.88 | −5.69 |
| 2 | 0 / 16 | 3.4375 | 33.13 | −9.44 |
| 3 | 0 / 16 | 3.7500 | 32.50 | −13.17 |

唯一胜局为索引 17，焦点坐席 1，得 46 VP。席 0、2、3 分别抽到第 1922、834、1846 行。每席仅 16 局，不据此判断座位强弱。

## 三、如何与已有结果一起读

| 对手 | 每组局数 | N09_P 分摊首位率 | 平均名次 |
|---|---:|---:|---:|
| 固定 E1973、E1996、E1910 | 192 | 66.41% | 1.458 |
| 固定三位 E6 | 192 | 1.56% | 3.719 |
| 新版 UI 的随机策略池 | 64 | 1.56% | 3.500 |

**解释范围。** 固定三位 E6 的 3/192 与本轮 1/64 恰好相等。不能据此推断随机对手都和 E6 一样强。历史两桌来自 N09 开发集，使用研究用固定行适配器。本次使用 UI 对手适配器。对局种子、随机流初始化、运输和仓储的兼容处理均有差别。没有在相同适配器和种子下随机分派固定桌与随机桌，也没有在随机桌配对测 N08_Y。现有证据支持 N09_P 在本次随机桌表现弱，无法把落差全部归因于策略行、训练过拟合或 N09 的选地改动。

**与实际启动包的关系。** UI 分支 0cbc8be 的独立启动包使用 basic-4p-v1。本次沿用课程评测 v2。两版在使用 Hacienda 后普通选地是否仍可拿采石场上有差别。事后逐步核对回放，6 局出现该 v2 选项，1 局实际选择。其余 58 局仍只有 1 次第一，3 次第二，18 次第三，36 次第四。主结果保留全部 64 局。这是对新版 UI 对手的无界面评测，未向任何模拟器安装 N09_P。

## 四、英文正文建议

In an exploratory evaluation, we drew three Evolver 1.52 opponents independently for each of 64 four-player games, balancing the focal agent across seats. N09_P finished first once (1.56%), placed third or fourth in 60 games, and trailed the opponents' mean score by 9.98 VP. Its 66.41% first-place share against a fixed trio in development therefore did not carry over to this sample. None of the 192 opponent draws selected row 6. The evaluation used the battle interface's opponent adapter under the project’s v2 rules. Different adapters and game seeds preclude attributing the entire performance gap to opponent sampling.

## 五、执行记录

- [运行脚本](../scripts/n09_random_evolver.py)提交 bed992c，N09 源码基线 4895c03，UI 对手提交 0cbc8be。运行前核验开发分支、历史模型和新版对手资产。首次启动因设置的整段时限超过工程单元上限，在载入工作器时停止，未生成样本。改为初始化上限 900 秒、独立单局上限 240 秒后，通过历史 T_E 第一个种子第 0 席 P 的动作、终局哈希、分数、名次和模型身份复现，未将其计入样本。
- 正式运行保留 Windows Idle 优先级和 Job Object 全机 CPU 1% 硬上限。数值库单线程，CPU FP32，无 GPU。含初始化和历史复现在内约 1,186 秒。按登记顺序全部完成，未替换种子。每局自然结束并重放。原始数据在 D:/PuertoRicoArtifacts 与 F:/puertorico/PuertoRicoArtifactBackup 各自的 N09_RANDOM_EVOLVER_20261215_01 下。两份文件独立且字节一致。
- [复核脚本](../scripts/n09_random_evolver_audit.py)从两份记录核对每局，独立重算 192 次 VB 策略行抽样，再由语义动作重建终局，检查状态哈希、名次和得分。项目根目录运行 `.venv/gpu/Scripts/python.exe -X utf8 -B scripts/n09_random_evolver_audit.py` 可复算摘要，无需重开对局。
