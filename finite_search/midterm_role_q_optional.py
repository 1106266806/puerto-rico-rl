"""Preregistered optional paired games, admitted only by the sealed holdout gate."""

from __future__ import annotations

from statistics import mean
from typing import Any

from experiment_ops.core import Deadline, Refused

from finite_search.search import stream

TABLES = ("S", "E", "M1", "M2")
METRICS = ("rank_reward", "vp_margin", "tie_share")


def threshold_met(summary: dict[str, Any]) -> bool:
    return summary.get("optional_game_scientific_gate") is True


def _case(ordinal: int) -> dict[str, Any]:
    table, focus = TABLES[ordinal // 4], ordinal % 4
    return {
        "root_id": f"full-{table}-{focus}",
        "split": "optional",
        "table_id": table,
        "rotation": focus % 3 if table == "M1" else focus if table == "M2" else 0,
        "focus": focus,
        "source_seed": stream("MIDTERM_ROLE_Q_72_01", "optional-actual-source", table, focus),
    }


def run_pair(
    m: dict[str, Any], ordinal: int, model: dict[str, Any], focal: Any, lease: Deadline
) -> None:
    from finite_search.midterm_role_q import _load, _require, _save
    from finite_search.midterm_role_q_collect import play_game
    from finite_search.midterm_role_q_eval import select_model_role

    if not threshold_met(_require(m, "summary")):
        raise Refused("optional full-game dispatch requires a supported holdout")
    case = _case(ordinal)
    key = f"optional/{case['root_id']}"

    def choose(_env: Any, observation: Any, legal_actions: list[int]) -> int:
        return select_model_role(model, observation, legal_actions)

    effects = {}
    for arm, override in (("original", None), ("role_q", choose)):
        row_key = f"{key}/{arm}"
        row = _load(m, row_key)
        if row is None:
            row = play_game(case, focal, lease, role_override=override)
            _save(m, row_key, row, lease)
        effects[arm] = {name: row[name] for name in METRICS}
    _save(
        m,
        f"completed/optional/{ordinal:03d}",
        {
            "case": case,
            "arms": effects,
            "delta": {
                name: effects["role_q"][name] - effects["original"][name] for name in METRICS
            },
        },
        lease,
    )


def finish(m: dict[str, Any], lease: Deadline) -> None:
    from finite_search.midterm_role_q import _load, _require, _save

    if _load(m, "optional-summary") is not None:
        return
    rows = [_require(m, f"completed/optional/{index:03d}") for index in range(16)]
    per_table = {}
    for table in TABLES:
        per_table[table] = {
            name: mean(row["delta"][name] for row in rows if row["case"]["table_id"] == table)
            for name in METRICS
        }
    _save(
        m,
        "optional-summary",
        {
            "pairs": len(rows),
            "paired_delta": {name: mean(row["delta"][name] for row in rows) for name in METRICS},
            "by_table": per_table,
            "rows": rows,
        },
        lease,
    )
