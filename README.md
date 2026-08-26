# Puerto Rico 4P Simulator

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
