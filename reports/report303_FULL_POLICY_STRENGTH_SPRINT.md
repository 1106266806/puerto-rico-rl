# 四层全策略实验 303 交付清单

`FULL_POLICY_20261215_2310` · 2026 年 12 月 15 日 · 上海时间 · 开发分支 `codex/next-generation-ai`

[整局对照和学习曲线](evidence/report303_dashboard.html) · [胜率与逐个动作打分](evidence/report303_probability.html) · [机器可读结果](evidence/report303_results.json) · [文件校验和](evidence/report303_sha256.txt) · [独立复算程序](../scripts/sprint_recheck.py)

本页只归档执行状态、文件和核验方式。交付不包含课程长文或真人实验。未改动模拟器、规则和默认策略。

## 运行清单

| 模块 | 完整对局 | 记录 |
| --- | ---: | --- |
| 新增四席示范、在线 PPO、概率独立测试 | 768 + 256 + 192 | 既有 260 局与新示范合计 1,028 局，445,070 个非强制示范选择。PPO 共 29,101 个选择、470 次梯度更新 |
| 开发组与主测试 | 576 + 1,024 | 九臂各 64 组开发场景，八个候选，B 只作参照。四臂各 256 组主测试场景 |
| 方法消融与选角互换 | 1,792 + 512 | 复用主测试开局，已跑过的臂只引用 |
| 历史对手迁移与直接同桌 | 768 + 192 | 四个阵容各 64 组三臂。直接同桌为 48 个种子各轮换四席 |
| 单次偏好干预与首次建造干预 | 1,536 + 512 | 768 对独立开局，每对两局。建造取前 256 个合格开局，各复用原局，另跑两局 |
| 随机教师替换与 PPO 复验 | 3,072 | 1,024 个新场景，其中 E、S、P256 各一局，两个比较共享 S |
| **合计** | **11,200** | 计入完整实验对局。共享开局的分支有相关性，不能当作 11,200 个独立样本。重放、固定夹具和复核不新增样本 |

[整局与配对数据](evidence/report303_games.csv) · [同桌座次与成绩](evidence/report303_arena.csv) · [偏好干预](evidence/report303_interventions.csv) · [建造三分支](evidence/report303_building.csv)

游戏种子为十进制字符串。用表格软件导入时请将 seed 列作为文本。排名越小越好，名次改善为参照名次减待测名次，并列冠军平分一份首位。各场景对手按相同随机域生成；不同场景仍可能抽到相同的策略行。概率模型按每次选角等权，整局成绩按每局等权。

## 策略与证据

- B 为上轮 132 局示范加 32 局 PPO，D 为 52 局示范加 32 局 PPO，N 为 N09_P。S 由开发组锁定为第 10 轮 Elite。网络为四层、宽 64、四头、186,562 参数的全决策 Transformer。规则允许时，跳过与其他候选共同评分。候选 softmax 和预测首位份额为不同输出。
- 主测试中 S 相对 B 的名次改善为 0.531，98⅓% 区间 [0.328, 0.734]。教师替换中 S 相对 E 改善 0.170，95% 区间 [0.087, 0.252]。P256 相对 S 的复验为 0.002，95% 区间 [−0.069, 0.074]。保留原候选，无自动晋级。
- [学习曲线](evidence/report303_learning.svg) · [消融](evidence/report303_ablation.svg) · [选角互换](evidence/report303_role_swap.svg) · [迁移](evidence/report303_transfer.svg) · [复验](evidence/report303_replication.svg) · [建造干预](evidence/report303_early_building.svg) · [校准](evidence/report303_calibration.svg)
- 计算控制记录在 JSON 的 `jobs`。多进程窗口重合，不能直接加总为墙钟时间。缓存构造与旧基准评测各有一次中断，保留原始状态码，随后用较少工作进程恢复，所有目标场景均已核验。后续证据导出与历史确定性复核单独记录。

## 复算和本机资产

解压 `publication/report303_portable.zip` 后用浏览器打开 `report303_dashboard.html`。压缩包内置两份离线看板、7 张英文 SVG、4 份 CSV、JSON 汇总、校验和、独立 Python 复算器。复算使用 Python 3.12 和 NumPy，运行时不需要模型或模拟器。

```powershell
python sprint_recheck.py
```

在仓库内使用 `python scripts/sprint_recheck.py`。快速核对中心估计用 `--quick`。脚本验证组别、座次、种子、分摊首位、选择顺序、配对差及相应区间。模型身份、动作合法性、隐私回归和终局重演分别由本机核对，不能只凭汇总 CSV 验证。

| 项目 | 固定标识或位置 |
| --- | --- |
| 实验目录 | `FULL_POLICY_20261215_2310` |
| D 主目录 | `D:\PuertoRicoArtifacts` |
| F 备份入口 | `F:\PuertoRicoArtifactBackup`，实际指向 `F:\puertorico\PuertoRicoArtifactBackup` |
| 推理权重 | 实验目录下 `candidate/inference.pt`，765,475 字节 |
| 权重 SHA-256 | `28ced970248ab2b39c8e0572d3ff34bb0a023fed05791b7be707eb1b18656f8c` |
| 便携包 SHA-256 | `948dc72a241f5e67ac80595d30181d12caf5e3da87022672bd431530d2ed0024` |
| 新版对战适配器 | `0cbc8bea4fed3f3e4079b60f8176a1c1c2741886` |
| 本地复算 | 两份存档的 12,120 对独立文件共 705,002,988 字节每份，逐文件 SHA-256 一致，排除只存在于 F 的 23 个进程控制锁 |
| 目录摘要 | `e4ae1d30d441b5d4d77aed5953d888396fb2cbd23ce5aff5b78b231c490074f2`，对相对路径按字典序排列，每行“摘要、两个空格、正斜线路径、LF”，UTF-8 后计算 SHA-256 |

已从 F 盘独立读取压缩包，在临时目录以隔离解释器运行完整复算并通过。源码与紧凑证据归档到开发分支，权重、逐步轨迹和训练缓存只保留在 D 与 F。

### 推理入口

在仓库根目录用既有 PyTorch 环境，`env` 为已开始的 `PuertoRicoEnv`。接口只返回合法动作编号，不推进状态。预测胜率只接受选角前的状态。

```python
import sys
from pathlib import Path

sys.path[:0] = ["src", "scripts"]
from sprint_inference import SprintPolicy

model = SprintPolicy(
    Path("F:/PuertoRicoArtifactBackup/FULL_POLICY_20261215_2310/candidate/inference.pt"),
    "28ced970248ab2b39c8e0572d3ff34bb0a023fed05791b7be707eb1b18656f8c",
)
action_id = model.act_env(env)
```

[推理类](../scripts/sprint_inference.py) · [导出回归](../scripts/sprint_robust.py) · [选角前概率头](../scripts/sprint_calibrate.py) · [历史重演](../scripts/sprint_repeat_nine.py)

- 256 组主测试的四层模型均复核了非强制选择与终局。导出模型复现全部 48,196 步焦点动作，扰动对手秘密 VP、未来牌序和随机源后，30,401 个非强制选择的输入保持相同。这是样本内检查。
- N09_P 原始记录仅可直接核验语义动作。追加重新加载策略进行 256 局确定性对照，73,390 个语义动作、对手编号、得分、排名组与终局哈希全部一致，详见 `determinism_nine/done.json.gz`。不对其缺失的微动作 ID 作额外声明。
- 两场固定样例覆盖 104 个选角与建造决定、762 个合法候选，含 39 个允许跳过的选择。两份离线看板通过桌面和手机宽度检查，英文图通过文本边界检查。
- 本轮针对性 pytest 共 209 项通过，涵盖规则、动作编解码、RL 接口、重演、特征、汇总与错误输入。Ruff 对本轮 37 个 Python 文件检查和格式检查通过。

## 本轮执行协议

[231 主协议](../prompts/prompt231_FULL_POLICY_STRENGTH_SPRINT.md) · [232 训练](../prompts/prompt232_FULL_POLICY_LEARNING_ARMS.md) · [233 跨阵容](../prompts/prompt233_CROSS_TABLE_TRANSFER.md) · [234 同桌](../prompts/prompt234_DIRECT_ARENA.md)

[235 偏好](../prompts/prompt235_MATCHED_PREFERENCE.md) · [236 开局观察](../prompts/prompt236_TEACHER_PROBE.md) · [237 胜率](../prompts/prompt237_WIN_PROBABILITY.md) · [238 蒸馏](../prompts/prompt238_POLICY_DISTILLATION.md)

[239 消融](../prompts/prompt239_LOCKED_METHOD_ABLATIONS.md) · [240 导出](../prompts/prompt240_CANDIDATE_EXPORT_AND_EVIDENCE.md) · [241 选角互换](../prompts/prompt241_ROLE_SWAP.md) · [242 教师替换](../prompts/prompt242_RANDOM_TEACHER_REPLACEMENT.md)

[243 预测迁移](../prompts/prompt243_PROBABILITY_TRANSFER_CHECK.md) · [244 首次建造](../prompts/prompt244_MATCHED_EARLY_MILL.md) · [245 PPO 复验](../prompts/prompt245_INDEPENDENT_PPO_REPLICATION.md) · [246 确定性复核](../prompts/prompt246_HISTORICAL_DETERMINISM.md)
