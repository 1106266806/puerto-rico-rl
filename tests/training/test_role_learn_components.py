"""Lossless teacher-data storage and fixed sampling/domain contracts; no training."""

import copy

import numpy as np
import pytest
from scripts import role_learn_data as data
from scripts import role_learn_ops as ops


def frame(kind="choose_role", value=1.0):
    x = np.zeros(data.SHAPE, dtype=np.float32)
    x[0, 0] = value
    x[0, 1] = -0.0
    mask = np.zeros(data.ACTIONS, dtype=bool)
    mask[[0, 1, 3392]] = True
    return dict(
        entities=x,
        padding=np.arange(192) > 20,
        mask=mask,
        decision=kind,
        decision_uid=(1, 2, 0),
        micro_index=3,
    )


def test_float32_and_signed_zero_roundtrip():
    f = frame()
    packed = data.pack(f, 3392)
    x, padding, mask, actions = data.unpack([packed])
    assert x[0].tobytes() == f["entities"].tobytes()
    assert np.array_equal(padding[0], f["padding"])
    assert np.array_equal(mask[0], f["mask"])
    assert actions.tolist() == [3392]
    assert packed["uid"] == (1, 2, 0) and packed["micro"] == 3
    assert set(packed) == {
        "indices",
        "values",
        "padding",
        "mask",
        "action",
        "kind",
        "uid",
        "micro",
        "forced",
    }


@pytest.mark.parametrize(
    "fault", ["nonfinite", "wrong_dtype", "bad_mask", "illegal_action", "bad_padding"]
)
def test_frame_contract_rejections(fault):
    f = frame()
    action = 0
    if fault == "nonfinite":
        f["entities"][0, 0] = np.nan
    elif fault == "wrong_dtype":
        f["entities"] = f["entities"].astype(np.float64)
    elif fault == "bad_mask":
        f["mask"] = np.zeros(3392, dtype=bool)
    elif fault == "bad_padding":
        f["padding"] = np.zeros(191, dtype=bool)
    else:
        action = 2
    with pytest.raises(ValueError):
        data.pack(f, action)


@pytest.mark.parametrize(
    "fault",
    ["duplicate", "out_of_bounds", "bad_values", "short_mask", "short_padding", "bad_label"],
)
def test_corrupt_sparse_rows_refused(fault):
    row = data.pack(frame(), 0)
    if fault == "duplicate":
        row["indices"] = np.array([0, 0], dtype=np.uint16)
    elif fault == "out_of_bounds":
        row["indices"] = np.array([0, 7000], dtype=np.uint16)
    elif fault == "bad_values":
        row["values"] = row["values"].astype(np.float64)
    elif fault == "short_mask":
        row["mask"] = row["mask"][:-1]
    elif fault == "short_padding":
        row["padding"] = row["padding"][:-1]
    else:
        row["action"] = 2
    with pytest.raises(ValueError):
        data.unpack([row])


def test_fixed_role_sampling_kind_balance_and_cache_independence():
    games = {
        0: dict(focal_records=[data.pack(frame(), 0), data.pack(frame("build_building", 2), 1)]),
        1: dict(
            focal_records=[data.pack(frame(value=3), 1), data.pack(frame("build_building", 4), 0)]
        ),
    }
    index = dict(kinds={"choose_role": [[0, 0], [1, 0]], "build_building": [[0, 1], [1, 1]]})
    a = data.Dataset(index, lambda i: copy.deepcopy(games[i]), cache_bytes=1)
    b = data.Dataset(index, lambda i: copy.deepcopy(games[i]), cache_bytes=10**9)
    for arm in ("R", "J"):
        x = a.sample(arm, np.random.default_rng(42), 4096)
        y = b.sample(arm, np.random.default_rng(42), 4096)
        assert all(np.array_equal(u, v) for u, v in zip(x, y, strict=True))
        values = x[0][:, 0, 0]
        if arm == "R":
            assert set(values) <= {1, 3}
        else:
            assert 0.47 < np.isin(values, [1, 3]).mean() < 0.53


def test_learner_domains_and_optimization_seeds():
    values = [ops.run_seed(i) for i in range(3)]
    assert len(set(values)) == 3
    assert ops.ID != "EXPERT_POOL_ROLE_ECONOMY_CONFIRM_01"
    assert ops.seed("bc", 0) != ops.run_seed(0)
    assert ops.seed("demo", "train") != ops.seed("demo", "validation")
    assert ops.seed("evaluation", "game", "T1", 0) != ops.seed("Q", "evaluation", "game", "T1", 0)
    for invalid in (-1, 3, True):
        with pytest.raises(ValueError):
            ops.run_seed(invalid)
