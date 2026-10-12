PLEASE IMPLEMENT THIS PLAN:
# F32：GPT-6.1 Sol / xhigh 夜间执行计划（含核心代码）

## 1. 执行约定与启动条件

**执行代理固定为 GPT-6.1 Sol / xhigh**，负责启动、夜间巡检、故障处理、审计和交付。实际训练由本地 Python/PyTorch 进程执行。

沿用已确认的时间安排：**执行授权后立即开始，连续覆盖夜间，最多 72 小时**。本轮只完善计划，不启动、不预约。

- 首次开始预检记录唯一 `T0`，截止 `D=T0+72h`，明确记录北京时间与 Unix 时间。
- 预检、修复、数据采集、pilot、训练、评测及交付均计入窗口；中断或重启不重置截止。
- 开始前确认执行任务的模型为 `gpt-6.1-sol`、推理强度为 `xhigh`；夜间心跳沿用该配置，不自动切换模型。无法确认配置时报告缺口，不能把提示词中的声明当成配置证据。
- 使用已有分支 `codex/stage-f32-frozen-state-rehearsal`，源码提交 `fa0c5511494ab7cc1f9129e7d2377ff0e0b56371`，当前 HEAD `f94e897e868236a581e2025fe7b401b23049c097`。
- 新运行目录为 `D:\spark\编程练习\波多黎各\runs\ppo_baseline\stage_f32_frozen_state_rehearsal`。
- 复用全部五个 F31-U 终点和完整 Adam；F31 已结束的窗口、controller、lease 和失败记录保持历史状态。

实现阶段已通过完整 G1：877 项测试、十条命令，耗时约 1.96 小时。这是启动准备证据，正式窗口仍重新执行本轮 G1。

启动前检查源码逐文件 Git blob、五个起点及父模型 SHA、完整 Adam、配置、旧 receipt 链、历史文件、磁盘容量和 native 进程状态。保留 33 个历史未跟踪文件。本地提交一致是计算门槛；普通 push 最多两次、每次 30 秒，失败记 `PUSH_PENDING`，不阻断其余条件通过的计算。

## 2. 固定科学设计及核心代码

五个起点累计均为 **2,872,864 样本／1,409 update**，学习率 `0.000075`。每个起点创建 U/K/T 三条路线，继承模型与 Adam，重新初始化本实验 RNG、活动对局、对手和课程计数；本实验内部恢复则恢复完整状态。

| 臂 | 辅助约束 |
|---|---|
| U | `0.10 × KL_on` |
| K | `0.20 × KL_on` |
| T | `0.10 × KL_on + 0.10 × KL_bank` |

KL 方向统一为 `parent || learner`，温度 1，全部决策类型系数一致。奖励、网络、schema、PPO 参数、20% 原冻结对手池及课程保持不变，额外角色熵为零。

以下为当前实现的核心函数；执行时复用，不重新编写第二套算法。来源：[f32_rehearsal.py](D:/spark/编程练习/波多黎各/scripts/f32_rehearsal.py)。

### 严格分叉旧模型与只读加载

```python
def fork_f31_u(
    path: Path, expected_sha: str, config: PPOConfig, fresh_seed: int
) -> tuple[Any, Any, dict[str, Any]]:
    if file_sha256(path).upper() != expected_sha.upper():
        raise ProtocolViolation("F31 start checkpoint changed")

    torch = require_torch()
    model = build_policy(config).to(config.device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    payload = load_checkpoint(path, model, optimizer, config)

    if (
        payload["global_env_steps"] != 2_872_864
        or payload["update_count"] != 1409
        or any(group["lr"] != 7.5e-5 for group in optimizer.param_groups)
        or not optimizer.state
    ):
        raise ProtocolViolation("unexpected F31-U starting identity")

    seed_everything(fresh_seed)
    return model, optimizer, payload


def load_readonly(path: Path, expected_sha: str, config: PPOConfig) -> Any:
    if file_sha256(path).upper() != expected_sha.upper():
        raise ProtocolViolation("readonly checkpoint changed")

    torch = require_torch()
    with torch.random.fork_rng(devices=[]):
        model = build_policy(config).to(config.device)
        optimizer = torch.optim.Adam(
            model.parameters(), lr=config.learning_rate
        )
        load_checkpoint(path, model, optimizer, config)

    model.eval().requires_grad_(False)
    return model
```

调用前还必须核验 endpoint 清单、来源 receipt 和配置身份。教师使用其原始 checkpoint 配置，不能强行套用 learner 配置。只读加载使用临时 Adam，禁止向现有恢复器传入 `optimizer=None`。

### 三臂辅助损失

```python
def auxiliary_loss(
    arm: str,
    on_logits: Any,
    on_parent_logp: Any,
    on_mask: Any,
    bank_logits: Any | None = None,
    bank_parent_logp: Any | None = None,
    bank_mask: Any | None = None,
) -> Any:
    on = parent_policy_kl(on_logits, on_parent_logp, on_mask)

    if arm == "U":
        return 0.10 * on
    if arm == "K":
        return 0.20 * on
    if arm != "T" or any(
        x is None for x in (bank_logits, bank_parent_logp, bank_mask)
    ):
        raise ValueError("unknown arm or missing rehearsal batch")

    return 0.10 * on + 0.10 * parent_policy_kl(
        bank_logits, bank_parent_logp, bank_mask
    )
```

实际 updater 保留原 U 路径浮点运算顺序。以下为其关键更新片段，外围保留现有 PPO minibatch、截止和完整性检查：

```python
anchor_kl = parent_policy_kl(
    logits, cached_reference[indices], masks[indices]
)
bank_kl = torch.zeros((), device=device)

if bank_batch is not None:
    bank_logits, _ = self.model(bank_batch["observations"][indices])
    bank_kl = parent_policy_kl(
        bank_logits,
        bank_batch["parent_logp"][indices],
        bank_batch["masks"][indices],
    )

anchor_loss = self.other_coefficient * anchor_kl
if self.arm == "T":
    anchor_loss = anchor_loss + 0.10 * bank_kl

loss = loss + anchor_loss
if not torch.isfinite(loss):
    raise FloatingPointError("F32 PPO loss became NaN or Inf")

self.optimizer.zero_grad(set_to_none=True)
loss.backward()
grad_norm = torch.nn.utils.clip_grad_norm_(
    self.model.parameters(), self.config.max_grad_norm
)
if not torch.isfinite(grad_norm):
    raise FloatingPointError("F32 PPO gradient became NaN or Inf")
self.optimizer.step()
```

每个 minibatch 只有一次合并 backward、梯度裁剪和 Adam step，不增加独立蒸馏更新。复习数据不进入 PPO advantage、return、行为概率或环境样本计数。共享网络可能间接影响 value，不宣称 value 完全不受影响。

### 独立、可恢复的复习抽样

```python
def rehearsal_indices(
    bank: Sequence[Sequence[np.ndarray[Any, Any]]],
    sampler_seed: int,
    update_index: int,
) -> np.ndarray[Any, Any]:
    if (
        len(bank) != 22
        or type(update_index) is not int
        or update_index < 0
        or type(sampler_seed) is not int
        or sampler_seed < 0
        or any(
            not games or any(not len(rows) for rows in games)
            for games in bank
        )
    ):
        raise ValueError("invalid rehearsal hierarchy")

    rng = np.random.default_rng(
        np.random.SeedSequence([sampler_seed, update_index])
    )
    result = np.empty(2048, dtype=np.int64)
    for j in range(2048):
        games = bank[int(rng.integers(22))]
        rows = games[int(rng.integers(len(games)))]
        result[j] = rows[int(rng.integers(len(rows)))]
    return result
```

每个完整 update 抽取一次 2,048 行，四轮 epoch 重用，同一 PPO permutation 将它划分为 minibatch。抽样不消耗训练 RNG；bank SHA、采样种子、update 索引和 NumPy 版本进入恢复身份。回滚后重试得到相同复习索引。

数据仅保存父策略实际可见的编码 observation、合法 mask、父分布和来源。每个重复覆盖原 22 个保留桌：

- 正式复习：22×8×4＝704 局。
- Pilot 复习：22×2×4＝176 局。
- 独立探针：22×2×4＝176 局。

五重复合计 4,400 局复习数据、880 局探针。全部新种子与历史使用、预留、工程、训练及评测种子隔离。

## 3. 夜间启动、阶段推进与截止

准备经过审查的有界启动、观察、交接和交付程序，保存在独立维护目录。所有后台进程隐藏窗口运行，记录 PID 与 native creation ticks；不依赖聊天持续在线。

首次通过正式入口启动 G1：

```powershell
& 'C:\Python\Python314\python.exe' scripts/train_stage_f32.py `
  --mode preflight --workers 4 --preflight-attempt 1 `
  --stop-at '<即时生成并保存的北京时间截止，带 +08:00>'
```

只允许正式入口创建 attempt claim。完整结果及引用文件全部落盘、哈希一致，预检 controller／子进程／watchdog 实际退出、正常退出凭证有效且无锁后，核验本地源码门槛，再启动一次：

```powershell
& 'C:\Python\Python314\python.exe' scripts/train_stage_f32.py `
  --mode all --workers 4
```

第二条命令复用原窗口，不生成新截止。已有启动意图不可覆盖；交接程序存活时，心跳不得重复启动 `all`。

固定阶段规模：

| 阶段 | 工作量 |
|---|---:|
| Pilot | 15 路×32,768＝491,520 样本／240 update |
| 校准 | 840 四座位分片／3,360 局 |
| 正式新增训练 | 15 路×262,144＝3,932,160 样本／1,920 update |
| 正式终点累计 | 每路 3,135,008 样本／1,537 update |
| 公平屏障 | 每新增 65,536 同步，共四次／60 个里程碑 |
| 正式评测 | 21×28×48＝28,224 分片／112,896 局 |

固定四 worker，各一条 Torch 线程，四波 4/4/4/3。正式训练重新从五个旧 U 起点初始化，不继承 pilot。

校准后只冻结一次预算：

```text
训练估计 = max(新四波pilot墙钟 × 8,
               28101.530239105225 × 15/10 × 1/2)

评测估计 = max(新校准外推,
               逐桌最慢模型推广,
               52683.15531320358 × 21/11)

G5预留 = max(9000秒, 本窗口成功G1完整命令总秒 × 1.25)
```

训练、评测估计分别乘 1.25 安全系数。历史评测下限含安全系数约 34.9 小时；真实准入还要扣除已经消耗的预检、采集、pilot 和校准时间。

| 时刻 | 强制要求 |
|---|---|
| `T0+6h` | 工程准入结束 |
| `D−90min` | G5、机制、生产统计全部结束 |
| `D−60min` | 独立审计及全部计算结束 |
| `D−15min` | 禁止新网络操作 |
| `D−5min` | 交付 receipt/postcheck 完成 |
| `D−1min` | 回收完成 |
| `D` | 全部进程退出 |

评测结束＝`D−90min−G5预留−3600秒`，派发提前 900 秒。训练结束＝评测停止派发时刻减保守评测预算，训练派发再提前 900 秒。

若完整规模放不进剩余窗口，`PAUSED` 交付，不缩规模、补时间或重新估计凑准入。初始化上限 300 秒，完整 update／四座位分片上限 900 秒；request、lease、receipt 共用阶段截止。

## 4. 验收、统计及夜间故障规则

**G1/G5 均完整执行**：全量 pytest、Ruff、format 检查、mypy、compile、随机对局、跨进程 replay，以及十五路各两个完整 update 的真实微型链路。覆盖五个起点完整 Adam、U 数值等价、三臂梯度、合法 mask、教师不变性、采样 RNG 隔离、恢复、屏障、分片完整性、native 回收、报告 writer 和独立 postcheck。

仅第一次 G1 正常失败、生产为零且身份未冻结时，允许一次最多 90 分钟工程修复，仍受原六小时限制。须保留失败、记录真实修复时间、确认全部进程退出、新提交及定向验证通过，再经 attempt02 正式准入完整重验。没有第三次；未知退出或身份异常不得套用普通修复流程。

执行时创建一个 **Sol 6.1 / xhigh 的 30 分钟心跳**，仅在阶段变化、失败、完成或需操作时通知。旧十四个监控继续 `PAUSED`。独立 watchdog 和工程截止守护不依赖心跳；心跳延迟不得导致重复启动或延长实验。

正式分片未齐全前只读数量、完整性、耗时及运行身份。完整数组为 `(21,28,48,4)`；四座位先配对平均，表组合等权，五重复×48 种子交叉 bootstrap 10,000 次，统计 RNG 30032。

成功必须同时满足：

- T−U 的22桌均值≥`+0.10`，T−K≥`+0.05`；各自97.5%双侧区间下界>0，至少4/5重复为正且全部≥`−0.10`。
- T−对应旧起点的22桌改善≥`+0.05`，边际95%区间下界>0。
- T 相对 U、旧起点的六桌 pool 汇总名次改善下界均≥`−0.10`。
- T−父模型的 pool 改善≥`+0.10`且下界>0。
- 六保护桌上，T 相对父模型及旧起点的名次改善下界≥`−0.10`，首位率差下界≥`−0.03`。
- T−父模型全部28桌名次点估计≥`−0.10`，宏平均区间下界≥0。

完整报告九组比较及固定模型绝对区间，后者只重采样评测种子。全部通过仅为后续复核候选；`promotion=NOT_AUTHORIZED`。

机制分析只在完整评测后使用独立探针，检查新增 `0/65536/131072/262144` 四时点。主流程已包含独立原片审计，成功后核验现有凭证，避免重复计算；按实际 F32 结构核验点值与 CI，容差 `1e-12`。

生产开始后不修改冻结执行源码。后处理失败保留已完成阶段，只允许在原截止内，经核验处理既有产物；不重跑训练或游戏，不伪造整轮完成。

## 5. 交付与安全退出

各阶段分别发布不可变凭证，最终完成凭证最后发布。正常完成或受限停止后：

1. 确认生产 controller、worker、验证及 watchdog 实际退出，closure 有效且无锁。
2. 有界运行 `verify` 和 `report`，记录全部尝试、失败、数量、九组比较、五重复、机制四时点、2,160 个 pilot＋正式 update 的曲线索引及哈希、预算和缺口。
3. 仅暂存实际新报告，正常提交并有界 push；失败记录 `PUSH_PENDING`。
4. `deliver` 绑定报告 SHA／Git blob／完整 commit／远程状态／native 退出证据。
5. 等待维护 wrapper、writer、watchdog 全部退出，再直接执行独立 `postcheck`，随后确认 postcheck 自身退出。
6. 仅在 postcheck PASS 且 `safe_to_sleep=true` 后报告可安全合盖，并暂停 F32 心跳。

实际执行 Prompt 和最终 Report 各按目录最大编号＋1归档，当前预计 Prompt80／Report84，执行时重新确认。现有核心实现及验收证据见 [Report83](D:/spark/编程练习/波多黎各/reports/83_STAGE_F32_ENGINEERING_IMPLEMENTATION_REPORT.md)。

模型、复习数据、checkpoint 和评测原片在本地忽略目录保存并校验，不声称由 Git 远程备份。最终分别报告执行状态、学习证据、备份状态、Git 状态和归档路径。

不自动合并 main、修改 Tag/H1、晋级模型或开始下一实验；固定 72 小时授权不会自动延长。


---

实际执行说明：本次 PLEASE IMPLEMENT THIS PLAN 是立即执行授权，覆盖计划中的“本轮只完善计划”模板句；授权固定72小时、G1后自动推进及30分钟静默心跳，不授权延长或下一实验。

## 实际启动维护程序快照

以下程序只执行已授权的启动、工程守护与一次交接。科学执行文件未改。完整G1失败保留并由Sol6.1/xhigh依有界规则诊断，程序不自行修复或重试。

### f32_prepare.py

```python
"""Read-only admission checks and exact authorized prompt archival, no production."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(REPO), str(REPO / "src")]
from scripts import train_stage_f32 as r  # noqa: E402
from scripts.stage_f32 import sha256_json  # noqa: E402

BASE = Path(__file__).parent
THREAD = "01a0ca53-2085-7e81-bd29-e66d7ddf97f6"
codex = Path("C:/Users/Lenovo/.codex")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO, timeout=30, text=True).strip()


def main():
    assert not (r.RUN_ROOT / "manifest.json").exists()
    assert git("branch", "--show-current") == "codex/stage-f32-frozen-state-rehearsal"
    assert git("remote", "get-url", "origin") == "https://github.com/1106266806/puerto-rico-rl.git"
    assert not git("diff", "--name-only") and not git("diff", "--cached", "--name-only")
    untracked = git("ls-files", "--others", "--exclude-standard").splitlines()
    assert len(untracked) == 33 and all(n.startswith("prompts/") for n in untracked)
    connection = sqlite3.connect((codex / "state_5.sqlite").as_uri() + "?mode=ro", uri=True)
    row = connection.execute(
        "select rollout_path,model,reasoning_effort from threads where id=?", (THREAD,)
    ).fetchone()
    assert row and row[1:] == ("gpt-6.1-sol", "xhigh")
    last_context = None
    prompt = None
    with open(row[0], encoding="utf-8") as stream:
        for line in stream:
            value = json.loads(line)
            if value.get("type") == "turn_context":
                last_context = value["payload"]
            if value.get("type") == "response_item":
                item = value["payload"]
                if item.get("role") == "user":
                    content = "\n".join(
                        x.get("text", "") for x in item.get("content", []) if isinstance(x, dict)
                    )
                    if content.startswith(
                        "PLEASE IMPLEMENT THIS PLAN:\n# F32：GPT-6.1 Sol / xhigh"
                    ):
                        prompt = content
    assert (
        last_context
        and last_context["model"] == "gpt-6.1-sol"
        and last_context["effort"] == "xhigh"
    )
    assert prompt and "rehearsal_indices" in prompt and "72" in prompt
    model = {
        "status": "VERIFIED",
        "thread_id": THREAD,
        "model": row[1],
        "reasoning_effort": row[2],
        "actual_turn_id": last_context["turn_id"],
        "actual_turn_model": last_context["model"],
        "actual_turn_effort": last_context["effort"],
        "at": time.time(),
    }
    r.write_once(BASE / "model_verified.json", model)
    old = REPO / "runs/engineering_validation/stage_f32/g1_full_02"
    source = r.verify_source(old)
    assert source == "884297B74B3A12A4DCC46597773CD2EBD47A876900F93945EF8CEC4786BD81A2"
    local = r.verify_local_commit(old)
    history = r.verify_history_inventory(old)
    inputs, config, updates = r.verify_inputs()
    for folder in (REPO / "runs/engineering_validation/stage_f32").iterdir():
        if folder.is_dir() and (folder / "windows/0001/closure.json").exists():
            from scripts.f32_delivery import stopped

            proof = stopped(folder)
            assert not proof["active_maintenance"] and not proof["survivors"]
    monitors = {}
    for path in (codex / "automations").glob("*/automation.toml"):
        value = tomllib.loads(path.read_text(encoding="utf-8"))
        assert value["status"] == "PAUSED"
        monitors[path.parent.name] = value["status"]
    assert len(monitors) == 14
    free = shutil.disk_usage(REPO).free
    assert free >= 50 * 1024**3
    number = max(int(p.name.split("_", 1)[0]) for p in (REPO / "prompts").glob("[0-9]*_*.md")) + 1
    path = REPO / "prompts" / f"{number:02d}_STAGE_F32_72H_NIGHT_EXECUTION_PROMPT.md"
    with path.open("x", encoding="utf-8") as output:
        output.write(
            prompt + "\n\n---\n\n实际执行说明：本次 PLEASE IMPLEMENT THIS PLAN 是立即执行授权，"
            "覆盖计划中的“本轮只完善计划”模板句；授权固定72小时、G1后自动推进及30分钟静默心跳，"
            "不授权延长或下一实验。\n"
        )
    result = {
        "status": "READY_FOR_FIRST_PREFLIGHT",
        "source_sha256": source,
        "source_commit": local["local_commit"],
        "starting_head": git("rev-parse", "HEAD"),
        "execution_files": local["execution_file_count"],
        "input_verification": inputs,
        "input_verification_sha256": sha256_json(inputs),
        "history_verification": history,
        "initial_updates": updates,
        "old_monitors": monitors,
        "historical_untracked": untracked,
        "disk_free_bytes": free,
        "model_verification_sha256": r.file_sha256(BASE / "model_verified.json"),
        "prompt_path": str(path),
        "prompt_sha256": r.file_sha256(path),
        "at": time.time(),
        "production_samples": 0,
        "production_games": 0,
        "writer_pid": os.getpid(),
    }
    r.write_once(BASE / "admission_before_g1.json", result)
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "status",
                    "source_sha256",
                    "execution_files",
                    "prompt_path",
                    "disk_free_bytes",
                )
            }
        )
    )


if __name__ == "__main__":
    main()

```

### f32_night.py

```python
"""One F32 preflight launch, native engineering guardian, and one production handoff.

This ignored maintenance program never edits frozen execution source or retries G1.
Each scientific controller uses the original formal claims and independent watchdog.
"""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(REPO), str(REPO / "src")]
from scripts import train_stage_f32 as r  # noqa: E402
from scripts.training_runtime_safety import ProcessIdentity  # noqa: E402

BASE = Path(__file__).parent
ROOT = r.RUN_ROOT
SELF = Path(__file__).resolve()
BRANCH = "codex/stage-f32-frozen-state-rehearsal"
REMOTE = "https://github.com/1106266806/puerto-rico-rl.git"
THREAD = "01a0ca53-2085-7e81-bd29-e66d7ddf97f6"
BJT = timezone(timedelta(hours=8))
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def claim(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())


def model_current():
    db = Path("C:/Users/Lenovo/.codex/state_5.sqlite")
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as connection:
        row = connection.execute(
            "select model,reasoning_effort from threads where id=?", (THREAD,)
        ).fetchone()
    if row != ("gpt-6.1-sol", "xhigh"):
        raise RuntimeError("F32 execution thread no longer uses GPT-6.1 Sol / xhigh")
    return {"model": row[0], "reasoning_effort": row[1]}


def git(*args):
    return subprocess.check_output(
        ["git", *args], cwd=REPO, text=True, timeout=30, creationflags=FLAGS
    ).strip()


def own():
    value = r.native.identity(os.getpid())
    if value is None:
        raise RuntimeError("maintenance native identity unavailable")
    return {
        "pid": value.pid,
        "created_ticks": value.created_ticks,
        "created_at": r.native.unix_time(value),
    }


def spawn(command, name):
    logfile = BASE / f"{name}.log"
    with logfile.open("xb") as stream:
        child = subprocess.Popen(
            command,
            cwd=REPO,
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(REPO / "src")},
            creationflags=FLAGS,
        )
    ticks = r.native._ticks(r.native._kernel(), child._handle)
    if ticks is None:
        child.kill()
        child.wait(timeout=5)
        raise RuntimeError("direct child native handle unavailable")
    record = {
        "pid": child.pid,
        "created_ticks": ticks,
        "created_at": r.native.unix_time(ProcessIdentity(child.pid, ticks)),
        "command": command,
        "log_path": str(logfile),
        "started_at": time.time(),
        "parent": own(),
    }
    r.write_once(BASE / f"{name}_launch.json", record)
    return child, record


def alive(record):
    return r.native.identity(record["pid"]) == ProcessIdentity(
        record["pid"], record["created_ticks"]
    )


def scientific_alive(root):
    window = r.active_window(root)
    folder = root / "windows" / window["window_id"]
    result = []
    for kind in ("processes", "launches", "watchdogs"):
        for path in (folder / kind).glob("*.json"):
            row = r.read_json(path)
            if row.get("created_ticks") and alive(row):
                result.append({"path": str(path), **row})
    return result


def wait_cleanup(root, finish):
    launch = r.read_json(root / "controller_launch.json")
    if alive(launch):
        raise RuntimeError("previous controller remains alive")
    cleanup = (
        root
        / "windows"
        / launch["window_id"]
        / "cleanups"
        / f"{launch['pid']}_{int(launch['created_at'] * 1000000)}.json"
    )
    while time.time() < finish:
        if cleanup.exists():
            evidence = r.read_json(cleanup)
            if not evidence.get("verified_normal_exit") or evidence.get("survivors"):
                raise RuntimeError("previous controller exit is not a verified normal exit")
            if not scientific_alive(root) and not (root / "controller.lock").exists():
                return {
                    "cleanup_path": str(cleanup),
                    "cleanup_sha256": r.file_sha256(cleanup),
                    "controller": launch,
                    "all_native_exited": True,
                }
        time.sleep(0.2)
    raise TimeoutError("previous watchdog/native cleanup did not finish")


def preflight_entry():
    model_current()
    deadline = time.time() + 72 * 3600
    stop = datetime.fromtimestamp(deadline, BJT).isoformat(timespec="microseconds")
    r.write_once(
        BASE / "first_invocation.json",
        {
            "prepared_at": time.time(),
            "stop_at": deadline,
            "stop_at_bjt": stop,
            "model": model_current(),
            "entry_native": own(),
        },
    )
    sys.argv = [
        str(REPO / "scripts/train_stage_f32.py"),
        "--mode",
        "preflight",
        "--workers",
        "4",
        "--preflight-attempt",
        "1",
        "--stop-at",
        stop,
    ]
    return r.main()


def guardian():
    record = r.read_json(BASE / "preflight_launch.json")
    r.write_once(BASE / "engineering_guardian_native.json", own())
    initial = time.time() + 120
    while not (ROOT / "manifest.json").exists():
        if not alive(record) or time.time() >= initial:
            r.write_once(
                BASE / "engineering_guardian_result.json",
                {"status": "ENTRY_EXITED_BEFORE_WINDOW", "at": time.time()},
            )
            return 0
        time.sleep(0.2)
    window = r.active_window(ROOT)
    cutoff = float(r.read_json(ROOT / "engineering_started.json")["started_at"]) + 21600
    r.write_once(
        BASE / "engineering_guardian_bound.json",
        {
            "engineering_finish_at": cutoff,
            "window_sha256": r.window_hash(ROOT),
            "window_id": window["window_id"],
            "controller": record,
        },
    )
    while alive(record) and time.time() < cutoff:
        time.sleep(0.5)
    hard = alive(record)
    if hard:
        r.write_once(
            BASE / "engineering_deadline_reached.json",
            {"at": time.time(), "cutoff": cutoff, "controller": record},
        )
        r.reap_registered(ROOT, min(time.time() + 20, window["stop_at"]), record["pid"])
        r.native.terminate(
            ProcessIdentity(record["pid"], record["created_ticks"]),
            min(time.time() + 10, window["stop_at"]),
        )
    r.write_once(
        BASE / "engineering_guardian_result.json",
        {
            "status": "ENGINEERING_HARD_STOP" if hard else "CONTROLLER_EXITED",
            "at": time.time(),
            "controller_exited": not alive(record),
            "cutoff": cutoff,
        },
    )
    return 124 if hard else 0


def source_gate():
    model_current()
    preparation = r.verify_preflight(ROOT)
    local = r.verify_local_commit(ROOT)
    r.verify_history_inventory(ROOT)
    if git("branch", "--show-current") != BRANCH or git("remote", "get-url", "origin") != REMOTE:
        raise RuntimeError("unexpected backup branch/remote")
    if git("diff", "--cached", "--name-only"):
        raise RuntimeError("preexisting staged work")
    attempts = []
    for index in range(2):
        began = time.time()
        try:
            result = subprocess.run(
                ["git", "push", "-u", "origin", BRANCH],
                cwd=REPO,
                capture_output=True,
                text=True,
                timeout=30,
                creationflags=FLAGS,
            )
            attempts.append(
                {
                    "attempt": index + 1,
                    "started_at": began,
                    "seconds": time.time() - began,
                    "exit_code": result.returncode,
                    "output": result.stdout + result.stderr,
                }
            )
            if result.returncode == 0:
                break
        except subprocess.TimeoutExpired:
            attempts.append(
                {
                    "attempt": index + 1,
                    "started_at": began,
                    "seconds": time.time() - began,
                    "exit_code": None,
                    "error": "TIMEOUT_30_SECONDS",
                }
            )
    value = {
        "status": "READY_FOR_ALL",
        "local_commit": local["local_commit"],
        "execution_files": local["execution_file_count"],
        "source_sha256": preparation["source_hash"],
        "preparation_sha256": r.file_sha256(ROOT / "PREPARATION_READY.json"),
        "branch": BRANCH,
        "remote": REMOTE,
        "backup_status": "SYNCED" if attempts[-1]["exit_code"] == 0 else "PUSH_PENDING",
        "attempts": attempts,
        "at": time.time(),
    }
    r.write_once(ROOT / "source_remote_backup.json", value)
    r.write_once(BASE / "source_gate_result.json", value)
    return 0


def supervise():
    model_current()
    admission = r.read_json(BASE / "admission_before_g1.json")
    local = r.read_json(BASE / "prompt_local_commit.json")
    release = r.read_json(BASE / "maintenance_release.json")
    if r.file_sha256(Path(admission["prompt_path"])) != release["prompt_sha256"]:
        raise RuntimeError("authorized prompt archive changed")
    for name, expected in release["helper_sha256"].items():
        if r.file_sha256(BASE / name) != expected:
            raise RuntimeError("reviewed maintenance helper changed before launch")
    if (
        git("rev-parse", "HEAD") != local["commit"]
        or git("diff", "--name-only")
        or git("diff", "--cached", "--name-only")
    ):
        raise RuntimeError("start commit/worktree differs")
    if (ROOT / "manifest.json").exists():
        raise RuntimeError("first launch refuses an existing window")
    claim(
        BASE / "preflight_background_launch_intent.json",
        {
            "at": time.time(),
            "owner": own(),
            "admission_sha256": r.file_sha256(BASE / "admission_before_g1.json"),
            "prompt_sha256": release["prompt_sha256"],
            "commit": local["commit"],
            "model": model_current(),
        },
    )
    r.write_once(BASE / "supervisor_native.json", own())
    child, launch = spawn([sys.executable, str(SELF), "preflight_entry"], "preflight")
    guard, guard_launch = spawn([sys.executable, str(SELF), "guardian"], "engineering_guardian")
    code = child.wait(timeout=21600 + 180)
    guard.wait(timeout=20)
    if alive(guard_launch):
        raise RuntimeError("engineering guardian remains alive")
    cleanup = wait_cleanup(ROOT, min(time.time() + 60, r.active_window(ROOT)["compute_finish_at"]))
    r.write_once(
        BASE / "preflight_observed_exit.json",
        {
            "exit_code": code,
            "log_sha256": r.file_sha256(Path(launch["log_path"])),
            "cleanup": cleanup,
            "at": time.time(),
        },
    )
    if code != 0:
        r.write_once(
            BASE / "continuation_result.json",
            {
                "status": "FIRST_G1_FAILED",
                "exit_code": code,
                "at": time.time(),
                "production_started": False,
                "repair_automatically_attempted": False,
            },
        )
        return code
    # Check the complete referenced evidence after both controller and WD exit.
    r.verify_preflight(ROOT)
    command = [
        sys.executable,
        str(REPO / "scripts/f32_maintenance.py"),
        "--root",
        str(ROOT),
        "--purpose",
        "unit",
        "--seconds",
        "900",
        "--",
        sys.executable,
        str(SELF),
        "source_gate",
    ]
    gate, gate_launch = spawn(command, "source_gate_wrapper")
    gate_code = gate.wait(timeout=910)
    if gate_code != 0 or alive(gate_launch):
        raise RuntimeError("bounded source gate failed")
    if scientific_alive(ROOT) or (ROOT / "controller.lock").exists():
        raise RuntimeError("source gate participants remain alive")
    gate_result = r.read_json(BASE / "source_gate_result.json")
    if gate_result["status"] != "READY_FOR_ALL":
        raise RuntimeError("source gate missing readiness")
    if time.time() >= r.read_json(ROOT / "engineering_started.json")["started_at"] + 21600:
        raise TimeoutError("original six-hour admission period ended")
    model_current()
    claim(
        ROOT / "windows/0001/all_background_launch_intent.json",
        {
            "at": time.time(),
            "owner": own(),
            "window_sha256": r.window_hash(ROOT),
            "source_gate_sha256": r.file_sha256(BASE / "source_gate_result.json"),
        },
    )
    all_child, all_launch = spawn(
        [
            sys.executable,
            str(REPO / "scripts/train_stage_f32.py"),
            "--mode",
            "all",
            "--workers",
            "4",
        ],
        "all",
    )
    r.write_once(ROOT / "windows/0001/all_background_launch.json", all_launch)
    r.write_once(
        BASE / "continuation_result.json",
        {
            "status": "ALL_LAUNCHED",
            "at": time.time(),
            "all_launch": all_launch,
            "source_gate_sha256": r.file_sha256(BASE / "source_gate_result.json"),
            "model": model_current(),
        },
    )
    return 0


def selfcheck():
    import tempfile

    model_current()
    with tempfile.TemporaryDirectory(dir=BASE) as folder:
        path = Path(folder) / "intent.json"
        claim(path, {"one": 1})
        try:
            claim(path, {"one": 2})
        except FileExistsError:
            pass
        else:
            raise AssertionError("claim allowed overwrite")
        assert r.read_json(path) == {"one": 1}
    identity = own()
    assert alive(identity)
    assert not alive({"pid": identity["pid"], "created_ticks": identity["created_ticks"] + 1})
    r.write_once(
        BASE / f"maintenance_selfcheck_{time.time_ns()}.json",
        {
            "status": "PASS",
            "checks": [
                "exclusive_claim_no_overwrite",
                "native_ticks_pid_reuse_rejection",
                "exact_thread_model",
            ],
            "at": time.time(),
        },
    )
    print(json.dumps({"status": "PASS", "scientific_launch": False}))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode", choices=("preflight_entry", "guardian", "source_gate", "supervise", "selfcheck")
    )
    args = parser.parse_args()
    try:
        raise SystemExit(globals()[args.mode]())
    except Exception as error:
        r.write_once(
            BASE / f"{args.mode}_failure_{time.time_ns()}.json",
            {
                "at": time.time(),
                "error": str(error),
                "traceback": traceback.format_exc(),
                "native": own(),
            },
        )
        raise

```

维护检查：Ruff/format/compile及独占claim、native ticks和实际模型配置核验PASS。首次工具输出编码/格式检查问题属于生产前维护检查，保留工具记录，不计G1失败或修复机会。
