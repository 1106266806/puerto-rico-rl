import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from report import mechanism, summary

from land_stats import check_synthetic


def test_micro_and_no_difference() -> None:
    import copy

    x = dict(
        prefix="ab",
        at=0,
        kind="storage_plan",
        legal=[1, 2],
        micro=True,
        chosen=1,
        remaining=4,
        discard=3,
        changed=1,
        tv=0.1,
        hacienda=False,
    )
    g = dict(
        spec=dict(index=0, seat=0, batch="ALL"),
        diagnosis=[x],
        actions=[1],
        state_hash="a",
        ranking_groups=[[0, 1], [2], [3]],
        rank=1,
        shuffles=1,
        scores={"0": 2, "1": 2, "2": 1, "3": 0},
    )
    group: dict = {a: copy.deepcopy(g) for a in ["B", "C", "A", "N0"]}
    group["A"].update(actions=[2], state_hash="b", ranking_groups=[[1], [0], [2], [3]])
    group["A"]["diagnosis"][0]["chosen"] = 2
    r = mechanism([group])
    assert r["A"]["classes"]["storage_micro"]["plan_changed"] == 1
    assert r["C"]["same"] == 1 and r["A"]["share_delta"] == 0.5
    assert r["same_state"]["u1-5"]["tv"] == 0.1
    assert summary([group])["B"]["overall"]["share"] == 0.5
    check_synthetic()
