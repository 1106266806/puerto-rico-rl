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
from experiment_ops.core import checked, publish_bytes, sha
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


if __name__ == "__main__":
    {"compute": compute, "render": render}[sys.argv[1]]()
