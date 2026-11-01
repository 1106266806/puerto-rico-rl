"""Finite-count replay audit and paired mechanism analysis, never a trainer."""

# ruff: noqa: E402
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from experiment_ops.core import checked, encoded, read

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.rl.expert_pool_credit import GROUPS, TABLES, evaluation_episode, seed
from scripts.credit_ops import get, manifest, put

CONDITIONS = (
    ("init_argmax", "init_sample")
    + tuple(f"{group}_{mode}" for group in GROUPS for mode in ("argmax", "sample"))
    + ("Random", "E6")
)


def analyze():
    m = manifest()
    cubes, summary = {}, {}
    total = 0
    for condition in CONDITIONS:
        ranks = np.zeros((8, 4, 4))
        wins, scores, steps = [], [], []
        decisions, chosen_roles, available_roles = Counter(), Counter(), Counter()
        by_decision, advantage_distance = {}, {}
        production = base_production = bonus_production = shipping = builds = 0
        terminal_rewards = []
        value_targets, predicted = [], []
        semantic = nonforced = 0
        for t, table in enumerate(TABLES):
            for index in range(4):
                receipt = get(f"eval/{condition}/{table}/{index:02}.json")
                if receipt is None:
                    raise ValueError("missing preregistered evaluation block")
                for root in (m["primary"], m["backup"]):
                    checked(Path(root) / receipt["payload"], receipt["sha256"])
                payload = read(Path(m["primary"]) / receipt["payload"])
                if (payload["condition"], payload["table"], payload["index"]) != (
                    condition,
                    table,
                    index,
                ):
                    raise ValueError("evaluation receipt identity differs")
                if len(payload["games"]) != 4 or receipt["seconds_with_save"] > 300:
                    raise ValueError("block size or complete time invalid")
                for seat, game in enumerate(payload["games"]):
                    if encoded(game["spec"]) != encoded(evaluation_episode(table, index, seat)):
                        raise ValueError("evaluation schedule differs")
                    replay = new_game(seed=game["spec"]["seed"])
                    for action in game["actions"]:
                        actor = replay.pending_decision.actor
                        transition = apply_action(replay, action_from_dict(action))
                        if actor == seat:
                            builds += action["action_type"] == "build_building"
                        for event in transition.events:
                            if getattr(event, "player", None) == seat:
                                if type(event).__name__ == "GoodsProduced":
                                    count = sum(n for _, n in event.goods)
                                    production += count
                                    if action["action_type"] == "produce_goods":
                                        base_production += count
                                    elif action["action_type"] == "choose_craftsman_bonus_good":
                                        bonus_production += count
                                if type(event).__name__ == "GoodsShipped":
                                    shipping += event.victory_points
                    if state_hash(replay) != game["state_hash"]:
                        raise ValueError("independent semantic replay differs")
                    from puerto_rico.core.scoring import final_scores, ranking_groups

                    replay_scores = final_scores(replay.players)
                    if (
                        encoded(replay_scores) != encoded(game["scores"])
                        or ranking_groups(replay.players, replay_scores) != game["ranking_groups"]
                    ):
                        raise ValueError("independent scores/ranking groups differ")
                    idx = next(i for i, g in enumerate(game["ranking_groups"]) if seat in g)
                    rank = 1 + sum(len(g) for g in game["ranking_groups"][:idx])
                    if rank != game["rank"]:
                        raise ValueError("rank accounting differs")
                    expected_win = 1 / len(game["ranking_groups"][0]) if idx == 0 else 0
                    if game["win"] != expected_win:
                        raise ValueError("fractional tied win differs")
                    ranks[t, index, seat] = rank
                    wins.append(game["win"])
                    scores.append(game["scores"][str(seat)])
                    records = game["diagnostics"]["records"]
                    steps.append(len(records))
                    terminal_rewards.append(records[-1]["reward"])
                    for r in records:
                        decisions[r["decision"]] += 1
                        nonforced += len(r["legal"]) > 1
                        semantic += r["semantic_commit"]
                        if r["decision"] == "choose_role":
                            chosen_roles[str(r["action"])] += 1
                            available_roles.update(str(a) for a in r["legal"])
                        entry = by_decision.setdefault(
                            r["decision"],
                            dict(
                                count=0,
                                nonforced=0,
                                entropy_sum=0.0,
                                normalized_entropy_sum=0.0,
                                gae_abs_sum=0.0,
                                gae_count=0,
                            ),
                        )
                        entry["count"] += 1
                        entry["nonforced"] += len(r["legal"]) > 1
                        if r["entropy"] is not None and len(r["legal"]) > 1:
                            entry["entropy_sum"] += r["entropy"]
                            entry["normalized_entropy_sum"] += r["entropy"] / np.log(
                                len(r["legal"])
                            )
                        if "gae" in r:
                            entry["gae_abs_sum"] += abs(r["gae"])
                            entry["gae_count"] += 1
                            distance = r["terminal_distance"]
                            bucket = (
                                "0-9"
                                if distance < 10
                                else "10-49"
                                if distance < 50
                                else "50-199"
                                if distance < 200
                                else "200+"
                            )
                            pair = advantage_distance.setdefault(
                                bucket, dict(count=0, gae_abs_sum=0.0)
                            )
                            pair["count"] += 1
                            pair["gae_abs_sum"] += abs(r["gae"])
                        if r["value"] is not None:
                            predicted.append(r["value"])
                            value_targets.append(r["return_target"])
                    total += 1
        cubes[condition] = ranks
        values = np.asarray(predicted)
        targets = np.asarray(value_targets)
        summary[condition] = dict(
            games=len(wins),
            expert_rank=float(ranks[:6].mean()),
            table_ranks=ranks.mean(axis=(1, 2)).tolist(),
            win=float(np.mean(wins)),
            score=float(np.mean(scores)),
            transitions=sum(steps),
            semantic_commits=semantic,
            nonforced=nonforced,
            decisions=dict(decisions),
            chosen_role_ids=dict(chosen_roles),
            available_role_ids=dict(available_roles),
            by_decision=by_decision,
            advantage_by_terminal_distance=advantage_distance,
            undiscounted_terminal_reward_mean=float(np.mean(terminal_rewards)),
            goods_produced_total=production,
            base_goods_produced_total=base_production,
            bonus_goods_produced_total=bonus_production,
            shipping_vp_total=shipping,
            builds_total=builds,
            critic_rmse=float(np.sqrt(np.mean((targets - values) ** 2))) if len(values) else None,
            critic_ev=(
                float(1 - np.var(targets - values) / np.var(targets))
                if len(values) and np.var(targets)
                else None
            ),
            critic_scope="own-clock discounted return; not comparable across objectives",
        )
    if total != 1536:
        raise ValueError("finite evaluation total differs")
    rng = np.random.default_rng(seed("statistics", "paired-bootstrap"))
    bootstrap = rng.integers(0, 4, (10000, 4))
    effects = {
        "D_S": cubes["C0S_sample"][:6] - cubes["C1S_sample"][:6],
        "D_M": cubes["C0M_sample"][:6] - cubes["C1M_sample"][:6],
        "E_0": cubes["C0S_sample"][:6] - cubes["C0M_sample"][:6],
        "E_1": cubes["C1S_sample"][:6] - cubes["C1M_sample"][:6],
    }
    effects["interaction"] = effects["D_M"] - effects["D_S"]
    estimates = {}
    for name, data in effects.items():
        blocks = data.mean(axis=(0, 2))
        estimates[name] = dict(
            mean=float(data.mean()),
            seed_blocks=blocks.tolist(),
            table_effects=data.mean(axis=(1, 2)).tolist(),
            ci95=np.quantile(blocks[bootstrap].mean(axis=1), [0.025, 0.975]).tolist(),
        )
    followup = {}
    for name, first, second, pairs in (
        ("credit", "D_S", "D_M", (("C0S", "C1S"), ("C0M", "C1M"))),
        ("mixture", "E_0", "E_1", (("C0S", "C0M"), ("C1S", "C1M"))),
    ):
        blocks = (
            np.array(estimates[first]["seed_blocks"]) + np.array(estimates[second]["seed_blocks"])
        ) / 2
        argmax = np.mean(
            [float((cubes[a + "_argmax"][:6] - cubes[b + "_argmax"][:6]).mean()) for a, b in pairs]
        )
        candidates = {
            b: dict(
                over_init=float((cubes["init_sample"][:6] - cubes[b + "_sample"][:6]).mean()),
                over_random=float((cubes["Random"][:6] - cubes[b + "_sample"][:6]).mean()),
            )
            for _, b in pairs
        }
        checks = dict(
            mean_at_least_010=float(blocks.mean()) >= 0.10,
            both_nonnegative=estimates[first]["mean"] >= 0 and estimates[second]["mean"] >= 0,
            three_positive_blocks=int((blocks > 0).sum()) >= 3,
            argmax_not_degraded=argmax >= -0.10,
            candidate_beats_both=any(
                v["over_init"] >= 0.10 and v["over_random"] >= 0.10 for v in candidates.values()
            ),
        )
        followup[name] = dict(
            checks=checks,
            supported=all(checks.values()),
            candidates=candidates,
            scope="next-study recommendation only; never automatically extend",
        )
    result = dict(
        status="COMPLETE",
        games=total,
        blocks=384,
        effects=estimates,
        summaries=summary,
        followup=followup,
        training_seed_count=1,
        architecture_result="NOT_TESTED",
        statistical_scope="four paired scenario blocks, diagnostic only",
        bootstrap_repetitions=10000,
    )
    put("analysis/final.json", result)
    return result


if __name__ == "__main__":
    analyze()
