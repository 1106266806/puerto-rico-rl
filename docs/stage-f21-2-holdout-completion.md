# F21.2 中断后留出补评测

旧 F21 v3 因合盖睡眠触发 `UNIT_TIMEOUT`，其最终状态保持 `INCOMPLETE`。本协议引用六个已完成训练终点、完整 DEV 与 4,395 个有效 HOLDOUT 分片，只计算并执行原清单中缺少的 4,341 个分片。详情见 [Prompt 50](../prompts/50_STAGE_F21_2_HOLDOUT_COMPLETION_PROMPT.md)。

实施入口：

```powershell
python scripts/complete_stage_f21_holdout.py --mode all --workers 4
```

首次运行读取新实验 manifest 的固定 28 小时时钟；重复运行不重置。`preflight` 核对来源，`replay` 做固定仪器重放，`evaluate` 仅执行缺失分片，`summarize` 只在完整性及最终验证 PASS 后输出效果。当前进度可用 `--mode status` 查看；运行产物在被忽略的 `runs/strategy_diagnostics/stage_f21_v3_holdout_completion/`。

携带电脑前在另一终端执行：

```powershell
python scripts/complete_stage_f21_holdout.py --mode pause
```

等到命令输出“已安全暂停，可以合盖。”再合盖。该命令停止新任务派发、等待现有四座位分片完成并确认锁释放。到地方重新运行 `--mode all --workers 4`；已完成分片只引用、不重算，暂停时间计入原 28 小时预算。

旧 v3 训练、来源和评测文件均不可修改。新分片写入独立目录，按原任务键与旧引用合并；完整 8,736 分片／34,944 局之后，使用旧固定统计门槛输出 B−A、A−D0、B−D0。新实验完成不把旧 v3 状态倒填为 COMPLETE，也不自动晋级模型。
