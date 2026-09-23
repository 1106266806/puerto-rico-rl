# Execution plan

本项目按开发提示中的里程碑推进。每个里程碑先写规则事实与测试，再进入下一阶段。

## Milestone A — Project skeleton + rule spec

状态：`completed`

- [x] 建立 Python / React 项目边界；
- [x] 建立产品、规则、架构、动作、RL、测试与决策文档；
- [x] 建立 49 栋建筑、7 个角色、5 种商品与 4 人 setup catalog；
- [x] 建立基础 GameState、PlayerState、Action、Decision、Event 类型；
- [x] 运行并验收 setup / catalog 测试。

## Milestone B — Headless engine vertical slice

状态：`completed`

已跑通 `new_game -> role choice -> role phase -> 下一位选 role -> round end`，并建立 semantic-action deterministic replay。

## Milestone C — Complete seven roles

状态：`completed`

Settler、Mayor、Builder、Craftsman、Trader、Captain、Prospector 均已接入整局；Mayor、Builder、Captain 和计分有规则回归测试，完整整局由随机 rollout 覆盖。

## Milestone D — Complete all 49 buildings

状态：`completed`

20 栋生产建筑、24 栋小型紫色建筑、5 栋大型紫色建筑及大型建筑终局计分均已进入 catalog 与 engine。

## Milestone E — Full-game correctness

状态：`completed`

已加入三类终局触发、计分、tie-break、隐藏信息过滤、随机 rollout 与 deterministic replay 回归。

## Milestone F — Bots

状态：`completed`

RandomBot、HeuristicBot、四人 headless 随机整局脚本及 server 侧 1 Human + 3 Bots 推进均已实现。

## Milestone G — Server + Web

状态：`in_progress`

FastAPI authoritative API 与 React/Vite 桌面首版已实现，生产构建已通过；仍需进行浏览器端完整打一局验收。

## Milestone H — RL adapter

状态：`completed`

已完成 versioned stable action codec、action mask、rules-visible observation、seat rotation、terminal reward 函数和 framework-free AEC-shaped 环境；PettingZoo/Gymnasium 适配作为可选后续层。

## Milestone I — Final verification

状态：`completed`

已运行 formatter、Ruff、mypy、全量测试、compileall、1000/3000 局 rollout、replay、server smoke、benchmark 与 web build，均通过。

## Stage F18 — Frozen plantation position/value diagnostic

Status: completed. Implemented archived Prompt 40, validated the diagnostic instruments,
and ran five-ecology collection, all distinct public-market permutations, and
paired crop continuations. Fixed inputs: D0 and F14 V2/vanilla/G1. No PPO update.

Execution order: instrument tests and preflight -> 24 seeds x 4 seats per ecology
(48 seeds only on shortage) -> 60 states/ecology + 12 sensitivity states/ecology
-> 16 paired continuation seeds per distinct legal crop -> seed-clustered
summary and coverage router -> full verification -> Report 43 and branch backup.

Outputs are checkpoint-free shards under runs/strategy_diagnostics/stage_f18.
Historical prompts/reports and all checkpoint files remain immutable.

Actual completion: 480 collection games / 120 original seeds, 300 main states,
60 sensitivity states, 4,761 eligible historical permutation states / 114,600
arrangements, and 15,744 continuation rows across all 360 requested units.
The full frozen run completed in 1.62 hours after preflight, within the budget.
No sample reduction or extension was required. Final integrity checks passed.

Decision: INSUFFICIENT_EVIDENCE. Position dependence is shared by all four models;
G1-vs-vanilla gains are supported only in M2. M3 lacks production/shipping phase
coverage, and each sensitivity comparison has only 10 comparable original seeds.
No next PPO experiment or promotion was started. See Report 43 for the evidence.

## Stage F19 — Natural chain and continuation sensitivity

Status: complete; G0–G4 passed and evidence archived in Report 44.
Follow archived Prompt 41 through gates G0–G5.
Freeze the existing F18 state population, policies, opponents and continuation seeds.
Comparison C: 251 states; trace T: 120 M2/M3 states. The deduplicated plan has
540 state/policy units: 180 references and 360 executions/replays, producing
15,808 new/replayed rows and 10,720 trace rows. No collection or permutation rerun.

Sequence: input/hash/count gates -> instrument tests -> 40-case pilot and cross-process
replay -> four-worker natural continuation and tracing -> paired seed-clustered
statistics -> full verification -> Report 44, archive and development-branch backup.
Dispatch ends three hours after manifest creation; total run budget is four hours.
Record phase times and total wall time. Preserve F16–F18 and all protected models.

Actual frozen execution: all 540 required units resolved (180 references plus
360 executions/replays), 23,392 unique trajectories including 15,808 formal
executions and 10,720 traces. Runtime from manifest creation through summary:
6,183.02 seconds (1 hour 43 minutes 3 seconds). No missing units or reduced sample.

Evidence status is INSUFFICIENT; training remains unauthorized. Expanded Strategic
comparisons cover 22–24 original seeds. M2's G1 crop rank gain is +0.2826 under D0
but +0.0072 under Strategic continuation. All 2,976 M3/D0 trace trajectories have
public production capacity/supply and a legal Craftsman opportunity, yet D0
never selects Craftsman; the three frozen D0 opponents do not select it either.
This is an observed natural role-selection pattern, not proof that forcing a
role improves value. The next diagnostic focus is role choice and cross-round
conversion, not a new PPO intervention. See Report 44 for intervals and coverage.

## Stage F20 — proposed long PPO and neutral role exploration

Status: design only; no F20 implementation, optimizer update or checkpoint yet.
User selected a 12-hour execution budget. See `stage-f20-long-ppo-plan.md` and
`training-standard.md` for the proposed protocol; design provenance is Prompt 42
and Report 45. Historical F19 evidence remains INSUFFICIENT.

Two V2 arms start from D0 with its Adam state, each with three paired independent
training seeds: standard long PPO versus early role-only entropy exploration.
Terminal-rank reward, curriculum, opponents, network and schemas stay fixed.
No role receives an action bonus or a production target. Old behavior-based
conversion/inventory/role-frequency gates are excluded from the new evaluator.

Pilot throughput selects one common additional budget from 524,288 / 1,048,576 /
2,097,152 learner samples per run before formal training. Fixed endpoints and
13-ecology, seat-balanced evaluation use 12 development and 96 held-out seeds.
Judge paired final rank, win retention and training-seed stability. Do not choose
the best run/checkpoint or use production counts as training-success criteria.
Any positive intervention result is only a replication candidate, not promotion.

Night execution addendum: `stage-f20-night-execution-contract.md` fixes the Sol
handoff, identity mapping, recovery order, classification and escalation matrix.
Prompt 43 / Report 46 record this design refinement. F20 is still not implemented
or running; unresolved G1 semantic failures require an evidence handoff, not a
night-time protocol change. Holdout budget calibration uses a conservative 2.5h.

The user separately authorized G1 preparation before the overnight run. Prompt 44
and Report 47 record the actual bounded PPO update, recovery and full-game smoke.
The formal 12-hour clock begins with the later formal manifest and includes the
remaining implementation; its G0 must revalidate G1 before pilot or training.
F20's new module lives in `scripts/` because F18 fingerprints every file under
`src/puerto_rico`, and placing it there broke two historical F19 checks.
