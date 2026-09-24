# F21 v2 — 18-hour execution authorization

2026-09-25 用户指令原文：

> 我已切换好模型，可以开始后续18h训练了

执行依据：已归档的 F21 长期 PPO 实验规格（Prompt 46）、F21.1 工程修复规格（Prompt 47）及通过验收的 Report 50。运行冻结的 v2 协议；未来实验独立计时，不复用 v1 的 pilot 权重或分片。

本轮统一入口：

```powershell
python scripts/train_stage_f21.py --mode all --workers 4
```

保留固定六运行、每运行 1,048,576 learner 样本、终点 DEV 与完整 HOLDOUT。若预算、完整性或协议门槛不满足，按脚本状态记录真实结果；不缩减样本、不自动晋级 D0、不修改 main 或 Tag。完成后在独立 Report 51 记录阶段时间、效果、验收、缺失任务和 Git 状态。
