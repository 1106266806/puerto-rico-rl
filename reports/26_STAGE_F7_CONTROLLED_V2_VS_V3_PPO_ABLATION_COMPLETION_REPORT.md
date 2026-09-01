# Stage F.7 Continuation Completion Report

日期：2026-09-01

本报告记录 `prompts/23_STAGE_F7_CONTINUATION_AFTER_PROCESS_GATE_PROMPT.md` 的执行结果。Prompt 22 的 F7 实验在 PPO 开始前通过了原始 preflight；本次安全解决了进程门禁，但轻量性能复验超过硬阈值，因此按协议在 PPO 前停止。

## Process Gate Resolution

- 原阻塞 PID：`34072`
- 可执行文件：`C:\Python\Python314\python.exe`
- 命令行：`"C:\Python\Python314\python.exe" -`
- 创建时间：`2026-08-31 10:48:35`
- Session：`3`
- 终止前 CPU time：约 `1.11:04:28`
- 终止前 WorkingSet：约 `235,618,304` bytes
- 终止前 PrivateMemory：约 `1,005,993,984` bytes
- 分类：`E. stale orphan process`
- 置信度：`HIGH`
- Parent PID：`25060`
- Parent classification：父进程已退出，无法再识别为 terminal/IDE/agent/training wrapper；该 Python 进程没有窗口、没有项目脚本参数，且是孤立的交互式 stdin 进程。
- Termination：`GRACEFUL`，执行 `Stop-Process -Id 34072`；未使用 force。

终止后全量扫描结果：`NO_PYTHON_PROCESSES`。没有其他未分类 PPO、training、evaluation 或重复 F7 trainer。

`PROCESS_GATE = PASS`。

## Git State Before Resume

- Branch：`training/stage-f7-controlled-v2-v3-ppo-ablation`
- HEAD：`36db7985bfcef5ad899da9fafd7260831ee9a132`
- `main` 未修改。
- 历史 `prompts/07` 至 `prompts/23` 为现有未跟踪归档文件，均保留，未加入本次提交。
- Prompt 22、Report 24、Report 25 已读取并复用；未覆盖 Report 25。

## Lightweight Preflight Recheck

命令：

```text
python scripts/validate_stage_f7_preflight.py --limit 500 --output runs/ppo_baseline/stage_f7_v2_v3_ablation/preflight/continuation_recheck.json
```

结果：

| Check | Result |
|---|---|
| D0 SHA | PASS — `DF5D62F21D4F8717733BF6A579FEBD7EC4EC44388B268B825F43062BE162BC90` |
| Current Git identity | PASS — HEAD `36db7985bfcef5ad899da9fafd7260831ee9a132` |
| Frozen parent/opponent integrity | PASS |
| Initial V2/V3 equivalence | PASS — 500 states; logits/value/probability delta `0`; argmax mismatch `0` |
| R2/R3/R4 semantic replay | PASS — 500 states, no failures |
| Public digest replay | PASS — no failures |
| Seat rotation | PASS — 64 states × 4 viewers |
| Scheduler/seed contract | PASS — namespaces pairwise disjoint |
| Performance sanity | **FAIL** — V3/V2 batch ratio `2.0987849974x` |

本次性能细项：V2 batch total `189.3 us`，V3 batch total `397.3 us`，V2/V3 batch size 为 4。Prompt 23 要求 ratio 不得超过 `2.0x`；因此：

```text
PROCESS_GATE = PASS
PERF_BLOCKED = TRUE
STOP BEFORE PPO = TRUE
```

此前 Report 25 的完整 6,763-state preflight 为 `1.9176x`；本次 500-state lightweight recheck 为 `2.0988x`，关键门禁值不一致，按 Prompt 23 的 stop 条款不启动训练，也不通过重复测量寻找通过结果。

## Smoke V2

`NOT RUN — PERF_BLOCKED`。没有收集 env steps、没有 optimizer update、没有 smoke checkpoint。

## Smoke V3

`NOT RUN — PERF_BLOCKED`。没有收集 env steps、没有 optimizer update、没有 smoke checkpoint。

## PPO Training

- V2：`NO`
- V3：`NO`
- Arm order：未开始
- Planned budget：每 arm `+100,000 env steps`，`1.300M → 1.400M`
- Final V2 step：`1,300,000`（仅 D0 parent）
- Final V3 step：无 V3 trained checkpoint
- 没有从 smoke checkpoint 建立正式 lineage。

## Training Fairness

静态 F7 contract 仍为 PASS：

- Same reward：PASS — `terminal_rank`
- Same network：PASS — `128-128 ReLU`
- Same optimizer：PASS — Adam；V3 设计为 D0 参数复制加 17 个零初始化输入列
- Same hyperparameters：PASS
- Same curriculum：PASS — `25/20/35/10/10`，floors `20/15/30/5/5`
- Same assignment schedule：PASS — paired F4 sample-weighted scheduler
- Same env-step budget：PASS — 每 arm `+100,000`

运行时公平性指标未产生，因为训练在 smoke 前被性能门禁阻止。

## Milestones

| Milestone | V2 | V3 | V3–V2 |
|---|---|---|---|
| 1.325M | NOT RUN | NOT RUN | NOT AVAILABLE |
| 1.350M | NOT RUN | NOT RUN | NOT AVAILABLE |
| 1.375M | NOT RUN | NOT RUN | NOT AVAILABLE |
| 1.400M | NOT RUN | NOT RUN | NOT AVAILABLE |

## M1–M13

M1–M13 全部 `NOT RUN — PERF_BLOCKED`。因此没有 RRR、SSS、D0³、ABC、Strategic/Expert mixed-table 或 Expert triple 的 paired evaluation 数据。

## V3 vs V2 / V2 vs D0 / V3 vs D0

- V3 vs V2：`NOT ESTABLISHED`；没有 PPO checkpoint。
- V2 vs D0：`NOT RUN`；没有 V2 milestone checkpoint。
- V3 vs D0：`NOT RUN`；没有 V3 milestone checkpoint。

## V3 Feature Usage

R2、R3、R4 均为已准备且通过 frozen-probe/语义复验的输入组；没有 PPO 梯度、输入权重 norm 或训练后方差可供诊断。状态：`NOT MEASURED`，不能标记为 ACTIVE、UNUSED 或 DEGENERATE。

## Candidate Selection

- V3 best step：`NONE`
- V3 path/SHA：`NONE`
- Matched V2 step/path/SHA：`NONE`
- `NO_V3_CANDIDATE`（没有训练后的 candidate）；不执行 H1–H13。

## Formal H1–H13

H1–H13 以及 500-replicate clustered bootstrap：`NOT RUN — no V3 candidate`。

## Representation Gate

M7–M12、Strategic NEW 以及控制组均没有 measured cells。

```text
Practical improvements: 0/6 measured
NEW practical: 0/3 measured
Representation Gate: NOT ESTABLISHED
```

## Absolute Strength Gate

`NOT RUN`。Representation Gate 未通过，且不存在 V3 candidate，故不比较 fresh D0。

## Promotion / Outcome

- Representation decision：`NOT ESTABLISHED`
- Promotion：`DO NOT PROMOTE`
- Outcome：`NOT ASSIGNED`（在 PPO 前被性能门禁阻止，不属于 A/B/C/D 的实验结果）
- Official Champion after F7：`D0 @ 1,300,000`

## Validation

本次 continuation 的阻断点之前验证：

- `validate_stage_f7_preflight.py --limit 500`：除性能硬门禁外，其余检查 PASS；输出：`runs/ppo_baseline/stage_f7_v2_v3_ablation/preflight/continuation_recheck.json`
- Full F7 preflight inherited from Report 25：PASS on 6,763 states
- Initial equivalence inherited/full check：PASS on 1,000 states；本次复验 PASS on 500 states
- RandomBot rollout：inherited PASS — 1,000 games / 269,603 decisions
- Cross-process replay：inherited PASS — 10 configurations / 2,703 decisions
- Feature replay：inherited PASS
- Seat rotation：inherited PASS
- Battle replay：NOT RUN in continuation — no trained checkpoint
- Benchmark：inherited PASS — 122.46 games/s and 33,016.43 decisions/s
- `pytest`、Ruff、targeted mypy、compileall：inherited PASS from Report 25

由于 Prompt 23 要求在性能 gate FAIL 时立即 STOP，本次未重复运行 PPO 后置验证，也未修改代码、reward、network、curriculum 或 opponent registry。

## Git Handoff

- New report：`reports/26_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_COMPLETION_REPORT.md`
- Prompt：`prompts/23_STAGE_F7_CONTINUATION_AFTER_PROCESS_GATE_PROMPT.md`
- No code changes.
- No training checkpoint or battle report created.
- No merge, rebase, reset, tag or force push.
- Previous normal push failure remains recorded in commit `36db798`；本次因 `PERF_BLOCKED` 未重复 push。

下一步：先在不改变 F7 单变量实验设计的前提下调查并修复/稳定 R2/R3/R4 batch 性能，使 lightweight preflight 明确恢复到 `<=2.0x`；重新通过 preflight 后，才可按原协议运行两 arm 各 `+100,000` env steps。
