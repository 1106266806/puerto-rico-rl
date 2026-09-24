# F21 v3：28 小时 PPO 实验执行记录

本轮继续 F21.1 已验收的事务式 checkpoint、worker 生命周期和恢复协议。研究比较是从同一 D0 权重及 Adam 出发的标准 PPO（A）与早期角色熵干预（B），三组配对重复。奖励和 PPO 基础配置不变，D0 保持冠军。

执行入口：

```powershell
python scripts/train_stage_f21.py --mode preflight --workers 4
python scripts/train_stage_f21.py --mode all --workers 4
```

`preflight` 仅写入 `runs/engineering_validation/stage_f21_v3/`，通过后产生 `PREPARATION_READY.json`，不启动 pilot 或实验计时。`all` 首次创建 `runs/ppo_baseline/stage_f21_role_exploration_v3/manifest.json` 时开启连续 28 小时计时；重启必须沿用原 manifest 和截止时间，不能重新 pilot、换种子、减少 1,048,576 样本目标或缩减 DEV/HOLDOUT。

正式规模为六运行各 512 次 update、每次 2,048 learner 样本；终点 DEV 4,368 局，HOLDOUT 34,944 局。新 pilot 用六个独立 D0 克隆各 16,384 样本及 624 局评测校准预算。历史 v1/v2 的已提交训练游标和实际评测分片用于种子排除；旧运行目录只读保留。运行中以 `latest.json` 作为唯一训练提交标记，分片与任务身份逐项校验。

预算不足输出 `BUDGET_INSUFFICIENT`；纯时间不足输出 `INCOMPLETE`；协议、数值、身份或已提交产物损坏输出 `INVALID`。只有训练、评测、工程验证全部完成，才解释正式学习效果。始终 `promotion_status=NOT_AUTHORIZED`，不自动将任何新模型晋级。

协议全文见 [归档 Prompt](../prompts/49_STAGE_F21_V3_28H_PPO_EXPERIMENT_PROMPT.md)。运行事实和实测时间以本轮 Report 与 `runs/` 下的 manifest、receipt、timing ledger 为准。
