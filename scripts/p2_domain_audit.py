"""Strict finite-manifest P2 accounting, independent of the training controller."""

from __future__ import annotations

from typing import Any

from puerto_rico.rl.expert_pool_p2 import evaluation_episode

FORMAL_RUNS = tuple(f"{arm}_formal_{repeat}" for arm in "AB" for repeat in range(3))
ANCHORS = ("s0M", "s1M", "s2M", "E6")


def evaluation_keys(run: str, split: str) -> list[tuple[str, str, int]]:
    count = 12 if split == "dev" else 24
    tables = [f"T{i}" for i in range(1, 7)] + ([] if split == "dev" else ["pressure"])
    return [
        (f"eval/{run}/{table}/{index:02}.json", table, index)
        for table in tables
        for index in range(count)
    ]


def audit_evaluation(run: str, split: str, getter: Any) -> dict[str, Any]:
    games = 0
    tables: dict[str, list[dict[str, Any]]] = {}
    for key, table, index in evaluation_keys(run, split):
        row = getter(key)
        if row is None or (row["run"], row["split"], row["table"], row["index"]) != (
            run,
            split,
            table,
            index,
        ):
            raise ValueError(f"missing/mismatched evaluation block: {key}")
        if len(row["games"]) != 4:
            raise ValueError("evaluation block does not contain four seats")
        for seat, game in enumerate(row["games"]):
            if game["spec"] != evaluation_episode(split, table, index, seat):
                raise ValueError("evaluation schedule or seed substitution")
            groups = game["ranking_groups"]
            if sorted(i for group in groups for i in group) != list(range(4)):
                raise ValueError("invalid ranking groups")
            group_index = next(i for i, group in enumerate(groups) if seat in group)
            rank = 1 + sum(len(group) for group in groups[:group_index])
            win = 1 / len(groups[0]) if group_index == 0 else 0
            if game["rank"] != rank or game["win"] != win:
                raise ValueError("rank/win accounting mismatch")
            if (
                game.get("replay_verified") is not True
                or not game["actions"]
                or len(game["state_hash"]) != 64
                or len(game["scores"]) != 4
            ):
                raise ValueError("missing complete replay/score evidence")
            tables.setdefault(table, []).append(game)
            games += 1
    return {
        "status": "PASS",
        "games": games,
        "blocks": games // 4,
        "tables": {
            table: {
                "rank": sum(g["rank"] for g in values) / len(values),
                "win": sum(g["win"] for g in values) / len(values),
                "score": sum(
                    g["scores"].get(str(g["spec"]["seat"]), g["scores"].get(g["spec"]["seat"]))
                    for g in values
                )
                / len(values),
                "micro_actions": sum(g["micro_actions"] for g in values),
            }
            for table, values in tables.items()
        },
    }


def audit_stage(stage: str, getter: Any, latest: Any) -> dict[str, Any]:
    results = {}
    if stage == "pilot":
        for arm in "AB":
            run = f"{arm}_pilot_0"
            receipt = latest(run)
            if receipt is None or receipt["updates"] != 64 or receipt["samples"] != 131072:
                raise ValueError("pilot endpoint incomplete")
            results[run] = audit_evaluation(run, "dev", getter)
        if sum(row["games"] for row in results.values()) != 576:
            raise ValueError("pilot DEV manifest incomplete")
    elif stage in ("formal", "test", "summary"):
        gate = getter("control/budget_gate.json")
        if gate is None:
            raise ValueError("missing formal budget decision")
        if not gate["enter_formal"]:
            return {"status": "FORMAL_NOT_STARTED"}
        for run in FORMAL_RUNS:
            receipt = latest(run)
            if receipt is None or receipt["updates"] != 128 or receipt["samples"] != 262144:
                raise ValueError("formal endpoint incomplete")
        if stage != "formal":
            for run in FORMAL_RUNS + ANCHORS:
                results[run] = audit_evaluation(run, "test", getter)
            if sum(row["games"] for row in results.values()) != 6720:
                raise ValueError("TEST manifest incomplete")
    else:
        raise ValueError("unsupported accounting stage")
    return {"status": "PASS", "models": results}
