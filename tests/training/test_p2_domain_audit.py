"""Missing seeds, seats and anchors must fail the finite P2 evaluation accounting."""

import pytest
from scripts.p2_domain_audit import audit_evaluation, audit_stage

from puerto_rico.rl.expert_pool_p2 import evaluation_episode


def fixture_getter(key):
    if key == "control/budget_gate.json":
        return {"enter_formal": True}
    _, run, table, suffix = key.split("/")
    index = int(suffix.removesuffix(".json"))
    split = "dev" if "pilot" in run else "test"
    return {
        "run": run,
        "split": split,
        "table": table,
        "index": index,
        "games": [
            {
                "spec": evaluation_episode(split, table, index, seat),
                "ranking_groups": [[0], [1], [2], [3]],
                "rank": seat + 1,
                "win": int(seat == 0),
                "actions": [{"fixture": True}],
                "replay_verified": True,
                "state_hash": "0" * 64,
                "scores": dict.fromkeys(range(4), 12),
                "micro_actions": 7,
            }
            for seat in range(4)
        ],
    }


@pytest.mark.parametrize("defect", ("missing", "seed", "seat", "rank", "replay"))
def test_incomplete_or_substituted_block_rejected(defect):
    def get(key):
        row = fixture_getter(key)
        if key == "eval/A_pilot_0/T5/00.json":
            if defect == "missing":
                return None
            if defect == "seed":
                row["games"][0]["spec"]["seed"] += 1
            elif defect == "seat":
                row["games"].pop()
            elif defect == "rank":
                row["games"][0]["rank"] = 4
            elif defect == "replay":
                row["games"][0]["replay_verified"] = False
        return row

    with pytest.raises(ValueError):
        audit_evaluation("A_pilot_0", "dev", get)


def test_all_formal_anchors_are_required():
    def latest(_):
        return {"updates": 128, "samples": 262144}
    result = audit_stage("test", fixture_getter, latest)
    assert sum(row["games"] for row in result["models"].values()) == 6720
    assert len(result["models"]) == 10

    def missing_anchor(key):
        return None if key.startswith("eval/E6/") else fixture_getter(key)

    with pytest.raises(ValueError, match="block"):
        audit_stage("test", missing_anchor, latest)
