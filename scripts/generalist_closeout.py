"""Read recorded results after the factorial; never train or select a policy."""

# ruff: noqa: E402
from __future__ import annotations

import json
import math
import sys
import time
from collections import Counter
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import checked, publish_bytes, read, sha
from experiment_ops.native import controller_lock, register

from puerto_rico.core.catalog import FOUR_PLAYER_ROLES
from puerto_rico.rl import generalist_spec as spec
from scripts import generalist_ops as ops

ASSETS = ROOT / "reports/assets/generalist_factorial_01"
METRICS = (
    "loss",
    "gradient_before_clip",
    "entropy",
    "policy_loss",
    "value_loss",
    "gradient_after_clip",
    "approx_kl",
    "clip_fraction",
    "ratio_min",
    "ratio_max",
)


def reward(groups: list[list[int]], seat: int) -> float:
    """Use the terminal reward contract, including ties, without an environment."""
    if sorted(p for g in groups for p in g) != list(range(4)) or any(not g for g in groups):
        raise ValueError("invalid four-seat ranking")
    position = next(i for i, group in enumerate(groups) if seat in group)
    return (
        1.0
        if len(groups) == 1
        else float(Fraction(len(groups) - 1 - 2 * position, len(groups) - 1))
    )


def macro(tables: dict[str, Any], metric: str) -> float:
    """Preserve the preregistered three-family, within-family equal weighting."""
    return float(
        sum(sum(tables[t][metric] for t in family) / len(family) for family in spec.FAMILIES) / 3
    )


def rolling(rows: list[dict[str, Any]], width: int = 8) -> list[float | None]:
    """Pool completed-game numerators, rather than averaging update averages."""
    result = []
    for end in range(1, len(rows) + 1):
        window = rows[max(0, end - width) : end]
        n = sum(r["completed_games"] for r in window)
        result.append(sum(r["reward_sum"] for r in window) / n if n else None)
    return result


def check() -> None:
    ops.guard()
    if time.time() >= ops.cutoff("07:30"):
        raise TimeoutError("scientific descriptive-statistics cutoff")


def add_game(target: dict[str, Any], game: dict[str, Any]) -> None:
    seat = game["spec"]["seat"]
    terminal = game["trajectory"]["terminal"]
    if game["spec"]["seat"] not in range(4) or not game["replay_verified"]:
        raise ValueError("unverified recorded game")
    value = reward(game["ranking_groups"], seat)
    if abs(value - game["terminal_rank"]) > 1e-12:
        raise ValueError("terminal reward differs")
    own = game["trajectory"]["boundaries"]["terminal"]["players"][seat]["metrics"]
    if own["score"] != game["scores"][str(seat)] or terminal["state_hash"] != game["state_hash"]:
        raise ValueError("recorded economic score differs")
    target["games"] += 1
    target["reward_sum"] += value
    for key, number in own.items():
        if not isinstance(number, (int, float)) or not math.isfinite(number):
            raise ValueError("nonfinite economic metric")
        target["economy_sum"][key] += number
    roles = game.get("diagnostics", {}).get("choose_role", {})
    if roles:
        if sum(roles["actions"].values()) != roles["count"]:
            raise ValueError("role diagnostic count differs")
        for action, count in roles["actions"].items():
            target["roles"][FOUR_PLAYER_ROLES[int(action)].value] += count


def compute() -> None:
    """Stream immutable receipts; no engine advancement, inference or updates."""
    register(ops.CONTROL / "delivery")
    with controller_lock(ops.CONTROL / "controller"):
        check()
        ops.freeze_check()
        state = ops.get("control/status.json")
        if state["status"] != "SCIENTIFIC_COMPLETE" or state["test_run"]:
            raise ValueError("this closeout requires the completed no-TEST factorial")
        summary = ops.get("analysis/summary.json")
        if ops.get("analysis/selection.json")["eligible"]:
            raise ValueError("unexpected admitted TEST")
        curves: dict[str, Any] = {}
        coverage: dict[str, Any] = {}
        sources = []
        verified_references: set[tuple[str, str]] = set()
        for arm in spec.ARMS:
            for seed in range(3):
                name = f"{arm}_s{seed}"
                curve = []
                episodes: dict[int, Any] = {}
                semantic = expert = 0
                previous = None
                for update in range(97):
                    check()
                    path = ops.receipt(arm, seed, update)
                    row = ops.get(path)
                    if row["update"] != update or row["previous"] != previous:
                        raise ValueError("training receipt chain differs")
                    previous = sha(ops.PRIMARY / path)
                    sources.append(dict(path=path, sha256=previous))
                    if update == 0:
                        continue
                    m = row["metrics"]
                    if m["updates"] != update or m["samples"] != update * 2048:
                        raise ValueError("committed sample arithmetic differs")
                    semantic += m["semantic_commits"]
                    expert += m["expert_actions"]
                    games = m["games"]
                    reward_sum = 0.0
                    for game in games:
                        episode = game["spec"]["episode"]
                        if episode in episodes or not game["replay_verified"]:
                            raise ValueError("duplicate/unverified completed training episode")
                        episodes[episode] = game["spec"]
                        reward_sum += reward(game["ranking_groups"], game["spec"]["seat"])
                    metric = dict(zip(METRICS, m["metrics_mean"], strict=True))
                    if any(not math.isfinite(v) for v in metric.values()):
                        raise ValueError("nonfinite optimizer metric")
                    curve.append(
                        dict(
                            update=update,
                            samples=update * 2048,
                            completed_games=len(games),
                            reward_sum=reward_sum,
                            **metric,
                        )
                    )
                curve_reward = rolling(curve)
                for row, value in zip(curve, curve_reward, strict=True):
                    row["reward_rolling8"] = value
                curves[name] = curve
                final = ops.latest(arm, seed)
                payload = ops.load(final["payload"], final["sha256"])
                completed_games = len(episodes)
                for worker in payload["workers"]:
                    for lane in worker["lanes"]:
                        episode = lane["spec"]["episode"]
                        if episode in episodes:
                            raise ValueError("in-flight episode already counted as complete")
                        episodes[episode] = lane["spec"]
                if sorted(episodes) != list(range(payload["next_episode"])):
                    raise ValueError("started episode coverage gap")
                table_counts: Counter[str] = Counter()
                versions: Counter[str] = Counter()
                opponents: Counter[str] = Counter()
                evolved = 0
                for episode, scenario in episodes.items():
                    bound = payload["generalist"]["bindings"][str(episode // 4)]
                    if any(scenario[k] != bound[k] for k in ("opponents", "table", "pool_version")):
                        raise ValueError("in-flight/completed pool binding differs")
                    table_counts[scenario["table"]] += 1
                    versions[str(scenario["pool_version"])] += 1
                    evolved += any(
                        isinstance(p, str) and p in spec.E for p in scenario["opponents"]
                    )
                    for opponent in scenario["opponents"]:
                        if isinstance(opponent, dict):
                            if (opponent["arm"], opponent["seed"], opponent["domain"]) != (
                                arm,
                                seed,
                                "train",
                            ):
                                raise ValueError("cross-run opponent reference")
                            reference = (opponent["path"], opponent["sha256"])
                            if reference not in verified_references:
                                checked(Path(reference[0]), reference[1])
                                verified_references.add(reference)
                            opponents[f"{arm}_s{seed}@{opponent['update']}"] += 1
                        else:
                            if opponent.startswith("E") and opponent not in spec.E:
                                raise ValueError("DEV/TEST expert leaked into training")
                            opponents[opponent] += 1
                cold = ops.get(f"control/final_restore/{name}.json")
                if cold["status"] != "PASS" or cold["update"] != 96 or cold["new_updates"]:
                    raise ValueError("endpoint cold restore absent")
                coverage[name] = dict(
                    started_games=len(episodes),
                    completed_games=completed_games,
                    in_flight_games=len(episodes) - completed_games,
                    semantic_commits=semantic,
                    expert_actions=expert,
                    tables=dict(table_counts),
                    pool_versions=dict(versions),
                    opponent_seats=dict(opponents),
                    evolver_games=evolved,
                    final_pool_version=payload["generalist"]["pool"]["version"],
                    final_checkpoint=final["sha256"],
                    cold_restore=cold,
                )
                del payload
        economy: dict[str, Any] = {}
        evaluation_blocks = 0
        for path in sorted((ops.PRIMARY / "evaluation").rglob("*.json")):
            check()
            name = path.relative_to(ops.PRIMARY).as_posix()
            row = ops.get(name)
            games = ops.load(row["payload"], row["sha256"])
            if len(games) != 4 or row["games"] != 4:
                raise ValueError("incomplete evaluation block")
            for seat, game in enumerate(games):
                if game["spec"] != spec.evaluation(row["table"], row["index"], seat, row["mode"]):
                    raise ValueError("evaluation pairing differs")
                if row["mode"] == "H_role":
                    key = row["condition"] + "/" + row["table"]
                    target = economy.setdefault(
                        key, dict(games=0, reward_sum=0.0, economy_sum=Counter(), roles=Counter())
                    )
                    add_game(target, game)
            evaluation_blocks += 1
            sources.append(dict(path=name, sha256=sha(path), payload_sha256=row["sha256"]))
        if evaluation_blocks != 1976:
            raise ValueError("development evaluation count differs")
        cross = []
        for seed in range(3):
            for index in range(16):
                check()
                name = f"crossplay/s{seed}/{index:03}.json"
                row = ops.get(name)
                games = ops.load(row["payload"], row["sha256"])
                if len(games) != 4 or row["games"] != 4:
                    raise ValueError("incomplete crossplay block")
                for game in games:
                    if sorted(game["arms"]) != sorted(spec.ARMS) or not game["replay_verified"]:
                        raise ValueError("crossplay identity differs")
                cross.append(
                    dict(path=name, sha256=sha(ops.PRIMARY / name), payload_sha256=row["sha256"])
                )
        for target in economy.values():
            target["reward"] = target.pop("reward_sum") / target["games"]
            target["economy"] = {
                k: v / target["games"] for k, v in target.pop("economy_sum").items()
            }
            target["roles"] = dict(target["roles"])
        result = dict(
            status="COMPLETE",
            computed_at=time.time(),
            execution_commit=ops.git("rev-parse", "HEAD"),
            scientific_freeze_sha256=ops.authority_sha("freeze"),
            summary=summary,
            curves=curves,
            coverage=coverage,
            economy=economy,
            production_updates=1152,
            new_diagnostic_updates=0,
            new_diagnostic_games=0,
            development_games=4 * evaluation_blocks + 4 * len(cross),
            sources=sources,
            crossplay_sources=cross,
            limitations=[
                "Descriptive diagnostics do not alter preregistered selection.",
                "Training rewards have changing opponents; "
                "they do not estimate fixed-opponent strength.",
                "Role counts are decision-weighted, not causal credit attribution.",
            ],
        )
        check()
        digest = ops.put("analysis/diagnostics.json", result)
        print(
            json.dumps(
                dict(
                    status="COMPLETE",
                    sha256=digest,
                    games=result["development_games"],
                    completed_training_games=sum(v["completed_games"] for v in coverage.values()),
                )
            ),
            flush=True,
        )


def render() -> None:
    """Plot already-computed values; this command runs in the plotting Python."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    register(ops.CONTROL / "delivery")
    row = ops.get("analysis/diagnostics.json")
    ASSETS.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 11,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "savefig.dpi": 160,
        }
    )
    colors = {"MF": "#3566A1", "MS": "#AA821B", "TF": "#B95777", "TS": "#66783A"}
    for metric, filename, title, ylabel in (
        (
            "reward_rolling8",
            "training_reward.png",
            "Recorded training terminal reward",
            "8-update game-weighted reward",
        ),
        (
            "entropy",
            "training_entropy.png",
            "Recorded PPO entropy",
            "Mean entropy per optimizer minibatch",
        ),
    ):
        fig, axes = plt.subplots(2, 2, figsize=(12, 7), sharex=True, sharey=True)
        for ax, arm in zip(axes.flat, spec.ARMS, strict=True):
            for seed, style in enumerate(("-", "--", ":")):
                values = row["curves"][f"{arm}_s{seed}"]
                ax.plot(
                    [r["update"] for r in values],
                    [r[metric] for r in values],
                    color=colors[arm],
                    linestyle=style,
                    label=f"seed {seed}",
                    linewidth=1.5,
                )
            ax.set_title(arm)
            ax.set_xticks([1, 16, 32, 48, 64, 80, 96])
            ax.grid(axis="y", alpha=0.2)
            ax.legend(frameon=False, ncol=3, fontsize=9)
        for ax in axes[-1]:
            ax.set_xlabel("Committed update")
        for ax in axes[:, 0]:
            ax.set_ylabel(ylabel)
        if metric == "reward_rolling8":
            axes[0, 0].set_ylim(-1.05, 1.05)
        fig.suptitle(title)
        fig.tight_layout()
        fig.savefig(ASSETS / filename)
        plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    for ax, section, title in zip(
        axes,
        ("mechanisms", "practical"),
        ("Mechanisms: 98.33% corrected intervals", "Relative to old P: 98.75% intervals"),
        strict=True,
    ):
        data = row["summary"][section]
        for i, value in enumerate(data.values()):
            mean = value["mean"]
            low, high = value["interval"]
            ax.errorbar(
                mean,
                i,
                xerr=[[mean - low], [high - mean]],
                fmt="o",
                capsize=4,
                color="#3566A1",
                linewidth=1.5,
            )
            ax.text(high + 0.018, i, f"{mean:+.3f}", va="center", fontsize=10)
        ax.set_yticks(range(len(data)), list(data))
        ax.invert_yaxis()
        ax.axvline(0, color="#444444", linewidth=1)
        ax.axvline(0.10, color="#AA821B", linestyle="--", linewidth=1)
        ax.set_xlim(-0.75, 0.7)
        ax.set_xlabel("Mean rank gain (positive = better)")
        ax.set_title(title, fontsize=11)
        ax.grid(axis="x", alpha=0.15)
    fig.tight_layout()
    fig.savefig(ASSETS / "rank_gain.png")
    plt.close(fig)
    publish_bytes(
        ASSETS / "reviewed_diagnostics.json",
        (json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n").encode("utf8"),
    )
    # The monitored GPU-environment parent publishes replicas after this renderer exits.
    # Keep its psutil-dependent disk guard out of the separate plotting environment.
    print(ASSETS, flush=True)


def report() -> None:
    """Write the scoped Chinese readout from completed, immutable diagnostics."""
    import re

    register(ops.CONTROL / "delivery")
    with controller_lock(ops.CONTROL / "controller"):
        check()
        data = ops.get("analysis/diagnostics.json")
        summary = data["summary"]
        resource = read(ops.CONTROL / "resource_outer05/monitor_result.json")
        if resource["status"] != "PASS" or resource["errors"]:
            raise ValueError("successful production resource witness missing")
        groups = {a: [f"{a}_s{s}" for s in range(3)] for a in spec.ARMS}
        groups["旧P"] = list(spec.P)
        groups["E6"] = ["E6"]
        groups["Strategic"] = ["Strategic"]

        def average(names: list[str], table: str, metric: str) -> float:
            return float(sum(summary["mean"][n][table][metric] for n in names) / len(names))

        def economic(names: list[str], table: str, key: str) -> float:
            return float(
                sum(data["economy"][n + "/" + table]["economy"][key] for n in names) / len(names)
            )

        def role_share(names: list[str], table: str, role: str) -> float:
            counters = [data["economy"][n + "/" + table]["roles"] for n in names]
            total = sum(sum(c.values()) for c in counters)
            if not total:
                raise ValueError("missing role diagnostics must not be reported as zero")
            return float(sum(c.get(role, 0) for c in counters) / total)

        lines = [
            "# 四组通用策略实验完成，但未获得比旧P更强的候选",
            "",
            "任务：EXPERT_POOL_GENERALIST_FACTORIAL_01。结果截止北京时间2026年11月6日06:33。",
            "",
            "## 主要结果",
            "",
            "- 12个模型全部完成96次更新；正式合计1152次更新、2,359,296个learner微步。"
            "8096局开发评测全部完成，12个终点均从F盘通过完整状态冷恢复。",
            "- 四组相对各自配对旧P的综合名次改善均为负，三个种子均没有综合改善；"
            "没有组别通过预先固定的开发准入标准。按协议不启动3584局保留TEST，没有自动部署。",
            "- 固定对手下，Transformer相对MLP的平均名次改善为-0.2023，"
            "98⅓%校正区间[-0.3976,-0.0273]；本轮配置与预算下表现更差。"
            "另外两项机制比较不满足完整支持条件。",
            "- DEV Evolver纯桌中，四组新策略及旧P均为0胜率。训练奖励曲线上升，"
            "不能替代固定对手实力提升，更不能视为稳定击败Evolver。",
            "",
            "## 实验定义与实际完成量",
            "",
            "MF＝MLP固定对手；MS＝MLP自身快照入池；TF＝实体Transformer固定对手；"
            "TS＝实体Transformer自身快照入池。四组均从头训练；同架构F/S同初始化，"
            "各三个种子。旧P是历史终点锚点，不是本轮从头训练模型的第0次更新。"
            "两种网络参数量不相等。没有BC、教师代打、新奖励、记忆网络或搜索。",
            "",
            "H_role＝只对选角采样，其余决策argmax；sample与argmax是另列的敏感性评测。"
            "综合名次按Evolver、旧策略、新组合三类等权，类内桌型等权；数字越小越好。"
            "下文名次改善为旧/基准名次减新名次，正数才代表改善。",
            "",
            "|评测部分|实际局数|",
            "|---|---:|",
            "|H_role主评：12新终点、3旧P、E6、Strategic|5984|",
            "|sample/argmax配对敏感性，含补齐的旧P|1920|",
            "|四组终点同桌交叉诊断|192|",
            "|开发评测合计|8096|",
            "|条件保留TEST|未准入，未运行|",
            "",
            "## 三项机制比较",
            "",
            "|比较|名次改善|98⅓%校正区间|种子0/1/2改善|正改善种子|完整支持|",
            "|---|---:|---|---|---:|---|",
        ]
        for name, row in summary["mechanisms"].items():
            per_seed = "/".join(f"{v:+.4f}" for v in row["per_seed"])
            low, high = row["interval"]
            lines.append(
                f"|{name}|{row['mean']:+.4f}|[{low:+.4f},{high:+.4f}]|"
                f"{per_seed}|{row['positive_seeds']}/3|{row['supported']}|"
            )
        lines += [
            "",
            "支持条件同时要求改善≥0.10、三个种子均正改善、校正区间下界>0。"
            "TS相对TF虽有+0.1359的点估计，但存在退化种子且区间跨零；"
            "不能据此确认自身快照入池有效。交互项仅探索性："
            f"{summary['interaction']['mean']:+.4f}，95%区间"
            f"{summary['interaction']['interval']}。",
            "",
            "![名次改善与校正区间](assets/generalist_factorial_01/rank_gain.png)",
            "",
            "图中黑线为零改善，虚线为+0.10改善门槛；门槛线不代替其他准入条件。",
            "",
            "## 相对旧P的实力与准入结果",
            "",
            "|组别|综合名次改善|98.75%校正区间|种子0/1/2改善|D2名次改善|D2胜率变化|准入|",
            "|---|---:|---|---|---:|---:|---|",
        ]
        for arm, row in summary["practical"].items():
            low, high = row["interval"]
            seeds = "/".join(f"{v:+.4f}" for v in row["per_seed"])
            lines.append(
                f"|{arm}|{row['mean']:+.4f}|[{low:+.4f},{high:+.4f}]|{seeds}|"
                f"{row['d2_rank_gain']:+.4f}|{row['d2_win_gain']:+.2%}|否|"
            )
        lines += [
            "",
            "MS的区间包含零，因此不能宣布它相对旧P存在确定退化；但其点估计、"
            "三个种子和全部准入条件均不支持晋级。MF、TF、TS的相对旧P综合改善区间均低于零。"
            "结论限于本轮输入、训练日程和每模型196,608微步预算。",
            "",
            "|组别/锚点|综合平均名次|D1|D2|D3|D4|D5|D6|D7|D8|",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for group, names in groups.items():
            overall = sum(macro(summary["mean"][n], "rank") for n in names) / len(names)
            cells = "|".join(f"{average(names, f'D{i}', 'rank'):.3f}" for i in range(1, 9))
            lines.append(f"|{group}|{overall:.4f}|{cells}|")
        lines += [
            "",
            "D1训练Evolver；D2独立DEV Evolver；D3三个旧M；D4三个Strategic；"
            "D5两M一训练E；D6一M两训练E；D7旧P/M/Strategic；D8 DEV E/P/M。"
            "新模型和旧P的组值为三个种子等权；锚点E6与Strategic各只有一个策略。",
            "",
            "|模型|综合平均名次|D2平均名次|D2胜率|D2平均分|",
            "|---|---:|---:|---:|---:|",
        ]
        for group in list(spec.ARMS) + ["旧P"]:
            for name in groups[group]:
                tables = summary["mean"][name]
                lines.append(
                    f"|{name}|{macro(tables, 'rank'):.4f}|{tables['D2']['rank']:.4f}|"
                    f"{tables['D2']['win']:.2%}|{tables['D2']['score']:.3f}|"
                )
        lines += [
            "",
            "### 能力退化与敏感性",
            "",
            "|组别|Evolver类改善|旧策略类改善|新组合类改善|sample焦点四桌改善|argmax焦点四桌改善|",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for arm in spec.ARMS:
            gains = "|".join(f"{v:+.4f}" for v in summary["practical"][arm]["family_gain"])
            sensitive = summary["sensitivity"][arm]
            lines.append(
                f"|{arm}|{gains}|{sensitive['sample']['mean_gain']:+.4f}|"
                f"{sensitive['argmax']['mean_gain']:+.4f}|"
            )
        lines += [
            "",
            "sample/argmax焦点是D1/D2/D3/D7等权，各四场景四座位，"
            "不与H_role三类等权分数混为同一指标。敏感性区间完整保存在"
            "[复核数据](assets/generalist_factorial_01/reviewed_diagnostics.json)。"
            "TF对旧策略类退化最明显（-0.5729名次）；纯DEV Evolver桌几乎始终末名，"
            "更多训练终局奖励并未转化为该桌的胜局。",
            "",
            "## 训练曲线与实际对手覆盖",
            "",
            "![训练终局奖励](assets/generalist_factorial_01/training_reward.png)",
            "",
            "每条线对应一个种子，显示最近8次更新内完成对局的终局奖励，按对局数加权。"
            "对手分布和自身快照会变化，而且只有已完成对局进入曲线；"
            "不能把这条曲线当作固定对手实力曲线。未对固定评测结果反向调参。",
            "",
            "![PPO熵](assets/generalist_factorial_01/training_entropy.png)",
            "",
            "熵是原记录中所有优化小批次的均值，包含单合法动作及微动作；"
            "它不是选角熵，也不能单凭下降断言探索不足或策略崩溃。",
            "",
            "|模型|更新|learner微步|语义提交|完成局|在途局|启动局含Evolver|最后入池版本|",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for name, row in data["coverage"].items():
            lines.append(
                f"|{name}|96|196608|{row['semantic_commits']}|{row['completed_games']}|"
                f"{row['in_flight_games']}|{row['evolver_games']}/{row['started_games']}|"
                f"{row['final_pool_version']}|"
            )
        coverage = data["coverage"]
        completed = sum(v["completed_games"] for v in coverage.values())
        semantic = sum(v["semantic_commits"] for v in coverage.values())
        lines += [
            "",
            f"合计完成训练局{completed}局、learner语义提交{semantic}次；"
            "这两个量与2,359,296个learner微步不同，不能相互替换。"
            "最终48个在途局保存在12个完整checkpoint中；没有为了凑完局额外采样。",
            "",
            "启动局由全部已完成局加最终在途局复原，episode连续性通过；"
            "逐局核对保存的四座位组绑定、对手引用和pool_version。"
            "固定组最后版本0，自身快照组最后版本80，并保留32/48/64历史引用；"
            "未将96终点追写为旧局对手。DEV/TEST专家未进入训练，"
            "自身网络引用保持同组同种子。启动局含Evolver比例可能因最后不满32局块略偏离25%；"
            "原32局日程和25%配额未改变。完整桌型、版本、各对手座位计数见复核数据coverage。",
            "",
            "## 失分诊断：DEV Evolver桌",
            "",
            "以下是D2每策略128局的描述性均值，组值为三个种子等权。"
            "E6与Strategic是同场景的独立焦点锚点；这些经济过程差异不构成单独的因果归因。",
            "",
            "|组别/锚点|终局分|VP筹码|建筑分|大建筑额外分|产货|售货收入|装船桶数|终局奖励|",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for group, names in groups.items():
            cells = "|".join(
                f"{economic(names, 'D2', key):.2f}"
                for key in (
                    "score",
                    "vp",
                    "building_points",
                    "large_bonus",
                    "produced",
                    "sale_income",
                    "shipped",
                )
            )
            terminal_reward = sum(data["economy"][n + "/D2"]["reward"] for n in names) / len(names)
            lines.append(f"|{group}|{cells}|{terminal_reward:.3f}|")
        lines += [
            "",
            "|组别|Settler|Mayor|Builder|Craftsman|Trader|Captain|Prospector|",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for group in list(spec.ARMS) + ["旧P"]:
            names = groups[group]
            cells = "|".join(
                f"{role_share(names, 'D2', role.value):.1%}" for role in FOUR_PLAYER_ROLES
            )
            lines.append(f"|{group}|{cells}|")
        lines += [
            "",
            "选角占比按记录到的焦点选角次数加权，受角色可用性和局长影响；"
            "不把所有玩家公共选角错误归给焦点策略。"
            "E6和Strategic未记录同口径神经网络决策计数，故不填零或虚构其选角占比。"
            "下一步若继续研究，应根据这些描述性差异提出单独冻结的机制检验；"
            "本轮不修改奖励、动作或训练日程，也不再启动新实验。",
            "",
            "## 工程验收、备份与边界",
            "",
            "- 原资格覆盖四组真实下一更新恢复等价、采样/优化中断、隐藏信息隔离、"
            "动态快照引用、Mayor/仓储微动作及原生故障。工程资格不计入正式样本。"
            "12个终点F盘冷恢复均PASS；它们是完整状态核验，不能冒充又执行了一次新PPO更新。",
            "- 8096局各有原语义replay和终局hash核验；正式统计包含独立计分/并列与"
            "整数配对统计复算，误差门槛1e-12。补充诊断读取这些记录，新增训练更新和对局均为0。",
            "- 历史外部内存压力、原生退出、恢复及资源等待保留在report229与"
            "control/resource_recovery04.json、resource_recovery05.json；原失败、同根因累计次数未清零。"
            "成功阶段的受监控资源链与失败阶段极值分开报告，不将失败越线洗成全程无越线。",
            f"- 成功续跑阶段记录{resource['samples']}个资源样本；整树RAM峰值"
            f"{resource['maximum_tree_rss'] / 2**30:.3f}GiB，系统可用内存最低"
            f"{resource['minimum_system_free'] / 2**30:.3f}GiB。"
            "原6GiB整树上限、6GiB系统余量与CUDA/磁盘保护线均未放宽。",
            "- 补充交付的首次格式/导入、类型检查失败均在执行前修复；"
            "首次绘图在副本发布时因独立绘图环境缺psutil失败。图已生成，"
            "随后将受保护发布移回原环境，重验入口PASS，失败记录保留。"
            "没有改动原冻结科学源码或训练环境。",
            "- 新增诊断脚本的3项定向测试、Ruff、格式、mypy通过；"
            "完整数据读取与绘图分别经原生Job及内存/磁盘监督完成。"
            "不把定向检查声称为全仓库重新验收。",
            "- 生产退出外部核验覆盖19231个登记身份，双快照无存活者。"
            "最后报告/Git/封存进程仍须在其全部结束后独立核验；本文不能自证最后writer已退出。",
            "",
            "主资产：[D盘实验目录](D:/PuertoRicoArtifacts/EXPERT_POOL_GENERALIST_FACTORIAL_01)。"
            "实际备份：[F盘实验目录](F:/PuertoRicoArtifactBackup/EXPERT_POOL_GENERALIST_FACTORIAL_01)。"
            "副本为独立文件，SHA逐文件核对；不声称F与D必定位于不同物理介质。"
            "C盘旧入口只是兼容联接。模型、Adam、RNG与在途状态不因Git而获得远程备份。",
            "",
            "主备逐文件清单见delivery/inventory.jsonl.gz与inventory_summary.json；"
            "控制证据封存见delivery/control_archive01.json。清单与归档有明确采集时点，"
            "其后生成的清单摘要、最后Git和封存收据由自身双副本SHA及最终外部退出核验补足，"
            "不伪称一个文件能包含自身最终哈希。",
            "",
            "## Git、归档与后续决策",
            "",
            "当前开发分支codex/next-generation-ai；origin为"
            "https://github.com/1106266806/puerto-rico-rl.git。"
            "科学冻结提交a04e3e9，生产运行保障提交e7dacad；"
            f"描述性诊断提交{data['execution_commit'][:7]}，"
            f"本报告生成入口提交{ops.git('rev-parse', 'HEAD')[:7]}。"
            "最终报告与图片的归档提交、正常推送状态见delivery/git_status.json及聊天最终回执。",
            "",
            "保留原33个未跟踪历史Prompt，不混入本轮提交；未合并main、未创建或移动Tag。"
            "是否Merge由用户决定。实验执行完整，不代表实力验收通过，也不自动晋级或部署。",
            "",
            "实际使用的归档：",
            "",
            "- [Prompt163](../prompts/prompt163_GENERALIST_FACTORIAL_IMPLEMENTATION.md)",
            "- [Prompt164](../prompts/prompt164_GENERALIST_PAIRED_BASELINE_CORRECTION.md)",
            "- [Prompt165](../prompts/prompt165_GENERALIST_RESOURCE_WAIT_RECOVERY.md)",
            "- [工程启动报告228](report228_GENERALIST_FACTORIAL_ENGINEERING_AND_START.md)",
            "- [资源恢复报告229](report229_GENERALIST_RESOURCE_WAIT_RECOVERY.md)",
            "- [冻结协议](../docs/generalist-factorial-protocol.md)",
            "",
            "北京时间硬边界保持：07:00停止新增修复；07:30停止科学计算；08:00报告；"
            "08:10常规写入/Git；08:20外部核验；08:30全部退出。"
            "执行已提前完成科学部分，没有缩减评测或延长截止。",
        ]
        maximum = max(
            int(m.group(1))
            for p in (ROOT / "reports").iterdir()
            if (m := re.match(r"(?:report)?(\d+)_", p.name))
        )
        path = ROOT / "reports" / f"report{maximum + 1}_GENERALIST_FACTORIAL_FINAL_DELIVERY.md"
        check()
        raw = ("\n".join(lines) + "\n").encode("utf8")
        publish_bytes(path, raw)
        ops.put("delivery/report.md", raw, True)
        ops.put(
            "delivery/report_identity.json",
            dict(
                path=str(path),
                sha256=sha(path),
                status="SCIENTIFIC_COMPLETE",
                diagnostics_sha256=sha(ops.PRIMARY / "analysis/diagnostics.json"),
            ),
        )
        print(path, flush=True)


if __name__ == "__main__":
    {"compute": compute, "render": render, "report": report}[sys.argv[1]]()
