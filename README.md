# Puerto Rico 4P Simulator

## Research after the course project

The [follow-up studies](docs/post-course-experiments.md) trace the move from a single policy to ensembles, public plantation information and economic decisions. Each study links to its report and, where available, the analysis code and data. The [CSV register](reports/evidence/postcourse_experiment_index.csv) identifies the exact revision of each report.

| Research question | Result |
| --- | --- |
| [Does combining policies help?](docs/post-course-experiments.md#ensembles-and-random-opponents) | The ensemble earned 46.79% of first places against 43.67% for its strongest member across 6,144 matched scenarios. |
| [How well does the quarry policy play?](docs/post-course-experiments.md#economic-decisions-and-replication) | Q earned 59.73% against three sampled Evolver opponents. In a separate tournament with two other trained policies and a varying fourth player, D0 led the field. |
| [Can an investment pay off in time?](docs/post-course-experiments.md#targeted-training-and-economic-payoff) | Of 562 Factories bought by Q, 317 paid for themselves by game end and 256 did so before the final building phase. |

## Four-player strategy learning

The [English course report](reports/report304_PUERTO_RICO_FINAL_PROJECT.md) follows the project from masked PPO through search and public-history experiments to a Transformer that scores legal actions throughout the game. In 1,024 new matched scenarios, replacing one randomly drawn Evolver policy with the frozen candidate improved mean rank by 0.170 places (95% paired interval 0.087 to 0.252). The comparison covers automated players.

| Research materials | Contents |
| --- | --- |
| [Experiment archive](reports/evidence/report304_experiment_index.md) and [CSV register](reports/evidence/report304_experiment_index.csv) | Historical protocols, development studies, held-out comparisons and supporting evidence across research branches |
| [Short search, public history and expert advice](reports/evidence/report304_midterm_and_protocols.md) | Midterm designs and the original three statistical summaries |
| [Full-policy study](reports/report303_FULL_POLICY_STRENGTH_SPRINT.md) and [game-level results](reports/evidence/report303_games.csv) | Selection, main evaluation, ablations, interventions and independent replication |
| [Interactive results](reports/evidence/report303_dashboard.html) and [outcome forecasts](reports/evidence/report303_probability.html) | Open the downloaded HTML files locally to explore the figures |

To verify the final comparisons from the repository root with Python 3.12 and NumPy, run `python scripts/sprint_recheck.py`. The compact evidence supports statistical verification without model weights.

## Current validation contract

The Round 2 remediation branch uses action schema 3, observation schema 2,
and replay schema 2. RL policy observations are fixed-shape NumPy arrays in
viewer-relative seat order. Mayor allocation and Captain storage are exposed
through bounded micro-actions, while the core still validates the final typed
semantic action. Exact terminal ties are represented by `ranking_groups`.

这是一个面向 Web、Bot 与强化学习适配器的《Puerto Rico》原版 Basic Game 四人规则引擎。

当前状态是 **核心引擎已完成全角色整局运行，Server/Web/RL 正在做最终验收**。核心规则引擎保持纯 Python，不依赖 FastAPI、React、PyTorch 或任何 RL 框架。

## 本地开发

```powershell
python -m pytest
```

运行完整随机整局与 deterministic replay：

```powershell
python scripts/play_random_games.py --games 1000 --seed 0
python scripts/validate_replays.py
python scripts/benchmark_env.py --games 20
```

Headless PPO baseline development uses the optional PyTorch dependency and
does not start FastAPI, Vite, or a browser:

```powershell
python -m pip install -e ".[rl]"
$env:PYTHONPATH = "src"
python scripts/train_ppo.py --config configs/ppo_smoke.json --run-dir runs/ppo_baseline/smoke
python scripts/evaluate_checkpoint.py --checkpoint runs/ppo_baseline/smoke/checkpoints/latest.pt --config configs/ppo_smoke.json
python scripts/benchmark_rl_env.py --games 20
```

The fixed checkpoint evaluator accepts `--opponent random`, `--opponent
heuristic`, or `--opponent strategic`. The reproducible Stage C candidate
holdout is available through `scripts/evaluate_stage_c_holdout.py`.

The PPO baseline uses action schema 3, observation schema 2, a shared MLP
Actor-Critic, legal-action masking, terminal-only rewards, and four-seat
evaluation rotation. Training artifacts under `runs/` and model weights are
ignored by Git; see `reports/05_PPO_BASELINE_REPORT.md` for the current smoke
run and continuation checklist.

如果需要以源码方式运行 Python 模块：

```powershell
$env:PYTHONPATH = "src"
python -c "from puerto_rico.core.engine import new_game; print(new_game(seed=42).round_index)"
```

authoritative API 位于 `src/puerto_rico/server/`。安装可选服务依赖后可运行：

```powershell
python -m pip install -e ".[server]"
python -m uvicorn puerto_rico.server.app:app --app-dir src --reload
```

前端位于 `web/`，会从 API 获取 snapshot、decision 与 legal actions。安装 Node.js 依赖后可运行：

```powershell
cd web
npm.cmd install
npm.cmd run dev
npm.cmd test
```

Vite proxies `/api` to the authoritative FastAPI server at
`http://127.0.0.1:8000`, so the development UI should be opened at the Vite
address (`http://127.0.0.1:5173`) after starting both processes.

## 目录

- `src/puerto_rico/core/`：规则领域模型、catalog、动作、事件与状态机边界；
- `src/puerto_rico/bots/`：策略接口与 bot 实现；
- `src/puerto_rico/rl/`：稳定 action / observation 接口；
- `src/puerto_rico/server/`：authoritative FastAPI API 与 1 Human + 3 Bots 编排；
- `web/`：React + Vite 客户端首版；
- `docs/`：产品、规则、架构、动作模型、RL 与测试事实源；
- `tests/`：规则与不变量测试。

## 规则来源

规则资料以 Rio Grande Games 发布的原版英文规则为主要依据：

<https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf>

仓库只保存结构化事实、页码和自己的总结，不复制规则书全文。

当前已验证：Python formatter、Ruff、mypy、pytest、compileall、server smoke、随机 rollout、replay、benchmark，以及 `npm.cmd run build` 均通过。首次安装依赖时若 registry 不可用，可使用项目锁文件和本地 npm 缓存重试。

## Frozen F18 diagnostics

F18 measures plantation market-position dependence and downstream value using
frozen D0/F14 V2/C11 vanilla/G1 policies. It never trains PPO or promotes a model.
With the protected local checkpoints and F17 artifacts present, run:

```powershell
python scripts/diagnose_stage_f18.py --mode all --workers 4
```

The modes `preflight`, `collect`, `permutation`, `continuation`, and `summarize`
can also be run separately. Run the targeted F18 tests before a new experiment.
Atomic shards under `runs/strategy_diagnostics/stage_f18/` are reused only when
their inputs match. The manifest freezes code, checkpoint hashes, opponents,
seeds and sample targets; a changed source/input identity is rejected rather
than silently mixed with old output. No new work is dispatched after ten hours
from manifest creation. Each active unit has a 15-minute safety bound, and the
final two hours are reserved for reporting/validation. An incomplete run must
remain explicitly incomplete; restarting does not reset its time budget.

The archived execution request is Prompt 40 and the result is Report 43.
D0 remains the official champion; V2 remains the formal observation baseline.

After the run, `python scripts/summarize_stage_f18_evidence.py` writes the
supplementary paired position contrasts, detailed building/plantation staffing
strata, and positive-yield coverage. This only reads frozen shards and does not
change the sample, policies, primary summary, or router decision.

The completed F18 run contains 480 collection games, 114,600 market arrangements
and 15,744 paired continuation rows. Its decision is **INSUFFICIENT_EVIDENCE**:
position dependence is shared across models, stable G1 gains appear only in M2,
and M3/sensitivity coverage is insufficient. See
[`Report 43`](reports/43_STAGE_F18_PLANTATION_POSITION_VALUE_DIAGNOSTIC_REPORT.md)
for the measurements and next diagnostic priorities. No training was started.

## Frozen F19 diagnostics

F19 reuses the immutable F18 sample to complete Strategic continuation sensitivity
and trace natural M2/M3 production and role choices. The approved specification is
Prompt 41. With the protected local inputs available:

```powershell
python scripts/diagnose_stage_f19.py --mode all --workers 4
```

Modes: `preflight`, `pilot`, `trace`, `continuation`, `summarize`, `all`.
The runner checks 15 instrument tests and a 40-case pilot before formal dispatch.
Its manifest fixes all inputs, sources, 16 paired seeds and 540 required units;
180 units are referenced and 360 executed/replayed. Existing trace shards are
reused only after identity and completeness checks. Dispatch stops after three
hours; the total budget is four hours and restarting never resets the clock.

Outputs, phase timings and G0–G5 handoff records are under
`runs/strategy_diagnostics/stage_f19/`. Historical output directories are rejected.
An invalid/incomplete run must remain explicit; source/input changes cannot be
mixed into an existing run. F19 never trains, promotes a model, forces a later
role choice, recollects games or repeats the market-permutation experiment.

The completed F19 run resolved all 540 units / 23,392 unique trajectories in
1 hour 43 minutes 3 seconds. Execution is COMPLETE; evidence is INSUFFICIENT
and training remains unauthorized. Expanded Strategic comparisons cover
22–24 original seeds. M3/D0 natural continuations had public Craftsman
opportunities but never selected it; this does not establish the value of a
forced role choice. See [Report 44](reports/44_STAGE_F19_NATURAL_CHAIN_SENSITIVITY_DIAGNOSTIC_REPORT.md)
for paired intervals, role-chain coverage, runtimes and final checks.

### Proposed F20 training standard and long-run plan

For future experiment preparation, use the
[experiment operations standard](docs/experiment-operations.md) and its readiness checklist:
verified inputs and recoverable asset backups, explicit execution windows, bounded recovery,
and qualification of the actual production entry point. These requirements do not authorize
a new run or change historical experiment outcomes; implementation and rehearsal evidence
must be recorded separately.

[Training standard](docs/training-standard.md) and
[F20 12-hour design](docs/stage-f20-long-ppo-plan.md) define outcome-based acceptance
and a three-seed, two-arm long PPO comparison from D0. Production and role-choice
statistics are explanatory only. The plan includes core loss/label/statistics
code, throughput-based sample budgets and G0–G5 gates for later implementation.
This is a design document; no F20 training has been launched. See Report 45 for
the design review and verification record.

The F20 G1 preparation is now implemented on its experiment branch: a bounded
PPO update, exact role-mask sidecar, cross-process recovery and one complete
M4 game smoke. Formal pilot, training and holdout commands still reject launch.
See [the G1 preparation report](reports/47_STAGE_F20_G1_PREPARATION_IMPLEMENTATION_REPORT.md)
and [the night execution contract](docs/stage-f20-night-execution-contract.md).
