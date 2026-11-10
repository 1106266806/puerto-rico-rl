"""Lightweight P3 fixtures. No expert assets, child workers or CUDA."""

from __future__ import annotations

import pickle
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from puerto_rico.core.enums import Good, Role
from puerto_rico.core.events import GoodSold, GoodsProduced, GoodsShipped, RoleChosen
from puerto_rico.rl import public_history_spec as spec
from puerto_rico.rl.public_history import CONTRACT, ROLES, SHAPE, PublicHistory
from puerto_rico.rl.public_history_score import score

TEST_ROSTER = ("E1401", "E1402")
POLICY_SHA = {(arm, i): f"{arm}{i}" for arm in spec.CONDITIONS for i in range(3)}


def test_golden_history_excludes_current_round_and_rotates() -> None:
    events = [
        RoleChosen(1, 1, 3, Role.CRAFTSMAN, 0),
        RoleChosen(2, 1, 0, Role.CAPTAIN, 1),
        GoodsProduced(3, 1, 3, 3, ((Good.CORN, 4),)),
        GoodsProduced(4, 1, 3, 3, ((Good.CORN, 1),)),
        GoodsProduced(5, 1, 2, 2, ((Good.SUGAR, 2),)),
        GoodSold(6, 1, 0, 0, Good.COFFEE, 6),
        GoodsShipped(7, 1, 2, 2, Good.SUGAR, 2, 1, 9),
        GoodsShipped(8, 1, 0, 0, Good.CORN, 4, 2, 9),
        RoleChosen(9, 2, 0, Role.TRADER, 0),
    ]
    history = PublicHistory()
    history.advance(1, events[:8])
    assert not history.features(0).any()
    history.advance(2, events[8:])
    frame = history.features(3).reshape(SHAPE)
    assert frame[0, 0, ROLES.index(Role.CRAFTSMAN)] == 1
    assert frame[0, 0, 7] == 1 / 4
    assert frame[0, 1, 7] == 2 / 4
    assert frame[0, 0, 8] == 1 / 4
    assert frame[0, 3, 8] == 2 / 4
    assert frame[0, 0, 11] == 5 / 16
    assert frame[0, 1, 9] == 1 / 4
    assert frame[0, 1, 12] == 6 / 16
    assert frame[0, 1, 10] == 2 / 4
    assert frame[0, 1, 13] == 4 / 16
    assert list(frame[0, :, 14]) == [1] * 4
    assert not frame[1].any()
    assert frame[0, :, ROLES.index(Role.TRADER)].sum() == 0
    original = frame.copy()
    history.advance(3, [])
    assert history.features(3).reshape(SHAPE)[0, 1, ROLES.index(Role.TRADER)] == 1
    np.testing.assert_array_equal(history.features(3).reshape(SHAPE)[1], original[0])
    history.advance(4, [])
    assert set(history.snapshot()["window"]) == {2}
    np.testing.assert_array_equal(frame, original)
    assert PublicHistory.rebuild(4, events).snapshot() == history.snapshot()
    saved = history.snapshot()
    assert PublicHistory.restore(saved, 4, events).snapshot() == saved
    with pytest.raises(ValueError, match="checkpoint"):
        PublicHistory.restore({**saved, "cursor": 7}, 4, events)
    with pytest.raises(ValueError, match="checkpoint"):
        PublicHistory.restore(saved, 4, [*events[:-1], RoleChosen(9, 2, 0, Role.MAYOR, 0)])
    with pytest.raises(ValueError, match="contiguous"):
        history.advance(4, events[-1:])
    with pytest.raises(ValueError, match="backwards"):
        history.advance(3, [])


def test_schedule_scope_and_budget() -> None:
    rows = [spec.training_scene(i, 1) for i in range(32)]
    for start in range(0, 32, 4):
        block = rows[start : start + 4]
        assert [s["seat"] for s in block] == list(range(4))
        assert all(s["opponents"] == block[0]["opponents"] for s in block)
        assert len({s["seed"] for s in block}) == 1
    assert (
        sum(any(name in ("E6", "E1973", "E1996", "E1910") for name in s["opponents"]) for s in rows)
        == 8
    )
    dev = spec.evaluation_scene("dev", "D1", 0, 0)
    q = spec.evaluation_scene("qualification", "D1", 0, 0)
    assert dev["seed"] != q["seed"]
    assert spec.training_scene(0, 1)["seed"] != spec.training_scene(0, 1, "qualification")["seed"]
    assert sum(spec.DEV.values()) * 36 == 3168
    assert sum(spec.TEST.values()) * 36 == 5184
    assert spec.UPDATES * spec.BARRIERS * 4 * 6 == 1572864
    assert set(spec.evaluation_scene("test", "T5", 0, 0, TEST_ROSTER)["opponents"]) == set(
        TEST_ROSTER
    )
    with pytest.raises(ValueError, match="held-out"):
        spec.evaluation_scene("test", "T5", 0, 0, ("E6", TEST_ROSTER[0]))


def _blocks(split: str, strong_history: bool = True) -> Any:
    counts = spec.DEV if split == "dev" else spec.TEST
    roster = None if split == "dev" else TEST_ROSTER
    for table, n in counts.items():
        for index in range(n):
            for arm, parent in POLICY_SHA:
                winner = arm == "B" and strong_history
                games = []
                for seat in range(4):
                    scene = spec.evaluation_scene(split, table, index, seat, roster)
                    opponents = [p for p in range(4) if p != seat]
                    groups = [[seat], opponents] if winner else [opponents, [seat]]
                    values = {p: 20 for p in opponents} | {seat: 30 if winner else 10}
                    games.append(
                        dict(
                            spec=scene,
                            ranking_groups=groups,
                            scores=values,
                            rank=1 if winner else 4,
                            win=float(winner),
                            replay_verified=True,
                            public_history={"contract": CONTRACT},
                        )
                    )
                yield dict(
                    status="PASS",
                    contract=CONTRACT,
                    split=split,
                    mode="H_role",
                    table=table,
                    index=index,
                    arm=arm,
                    parent=parent,
                    model_sha256=POLICY_SHA[arm, parent],
                    games=games,
                )


@pytest.mark.parametrize(("split", "games"), [("dev", 3168), ("test", 5184)])
def test_strength_scoring_complete_blocks(split: str, games: int) -> None:
    verdict = score(split, _blocks(split), POLICY_SHA, TEST_ROSTER if split == "test" else None)
    assert verdict["eligible"]
    assert verdict["games"] == games
    assert verdict["combined"] == [[3.0, 20.0, 1.0], [3.0, 20.0, 1.0]]


def test_strength_scoring_rejects_incomplete_or_unpaired_blocks() -> None:
    row = next(_blocks("dev"))
    with pytest.raises(ValueError, match="every"):
        score("dev", [row], POLICY_SHA)
    with pytest.raises(ValueError, match="paired block"):
        score("dev", [row, row], POLICY_SHA)
    row["games"][0]["spec"]["seed"] += 1
    with pytest.raises(ValueError, match="scene or seat"):
        score("dev", [row], POLICY_SHA)
    assert not score("dev", _blocks("dev", strong_history=False), POLICY_SHA)["eligible"]


def _scene() -> dict[str, Any]:
    return dict(
        table="fixture", episode=0, seat=0, opponents=["Random"] * 3, seed=71, stream="P3/synthetic"
    )


def test_real_lane_public_prefix_and_replay_recovery(tmp_path: Path) -> None:
    pytest.importorskip("torch")
    from puerto_rico.rl.public_history_runtime import HistoryLane

    lane = HistoryLane(tmp_path, _scene())
    partial_seen = False
    for _ in range(300):
        if lane.env.state.round_index >= 3 and partial_seen:
            break
        frame = lane.frame()
        state = lane.env.state
        expected = PublicHistory.rebuild(state.round_index, state.events).features(lane.seat)
        np.testing.assert_array_equal(frame["history"], expected)
        lane.step(int(np.flatnonzero(frame["mask"])[0]))
        if not lane.last_semantic_commit and not partial_seen:
            partial_seen = True
            np.testing.assert_array_equal(lane.frame()["history"], expected)
            restored = HistoryLane.restore(tmp_path, pickle.loads(pickle.dumps(lane.snapshot())))
            np.testing.assert_array_equal(lane.frame()["mask"], restored.frame()["mask"])
            np.testing.assert_array_equal(lane.frame()["history"], restored.frame()["history"])
            lane = restored
        lane.advance()
    assert partial_seen and lane.env.state.round_index >= 3
    payload = pickle.dumps(lane.snapshot())
    twin = HistoryLane.restore(tmp_path, pickle.loads(payload))
    other = (lane.seat + 1) % 4
    twin.env.state.players[other].secret_vp += 8
    twin.env.state.plantation_deck.reverse()
    for key in ("history", "entities", "padding", "mask"):
        np.testing.assert_array_equal(lane.frame()[key], twin.frame()[key])
    control = HistoryLane.restore(tmp_path, pickle.loads(payload))
    while not lane.env.done:
        action = int(np.flatnonzero(lane.frame()["mask"])[0])
        lane.transition(action)
        control.transition(action)
    assert lane.result() == control.result()
    assert lane.result()["public_history"]["prefix_sha256"]


def test_eval_model_initialization_and_game_smoke(tmp_path: Path) -> None:
    torch = pytest.importorskip("torch")
    from puerto_rico.rl.expert_pool_p2 import ActorCritic
    from puerto_rico.rl.public_history_eval import evaluate_block, play_game
    from puerto_rico.rl.public_history_runtime import Assets, HistoryModel

    torch.set_num_threads(1)
    parent = ActorCritic("A").eval()
    models = [HistoryModel(arm).eval() for arm in spec.ARMS]
    entities = torch.rand(2, 192, 32)
    padding = torch.zeros((2, 192), dtype=torch.bool)
    history = torch.rand(2, 120)
    for model in models:
        model.load_parent(parent.state_dict())
        with torch.inference_mode():
            for old, new in zip(
                parent(entities, padding), model(entities, padding, history), strict=True
            ):
                torch.testing.assert_close(old, new, atol=1e-5, rtol=1e-5)
    assets = Assets(tmp_path, {})
    with pytest.raises(ValueError, match="requires the verified DEV"):
        evaluate_block(
            assets,
            "test",
            "T1",
            0,
            "B",
            0,
            check=lambda: None,
            reserve=lambda _: None,
            holdout=TEST_ROSTER,
        )
    game = play_game(assets, _scene(), models[1], lambda: None)
    assert game["replay_verified"]
    assert game["public_history"]["contract"] == CONTRACT


class _InlineWorkers:
    """The real PPO consumes these fixed frames without starting simulations or subprocesses."""

    def __init__(self, saved: Any) -> None:
        self.cursor = 0 if saved is None else saved[0]["cursor"]

    def _frame(self, lane: int) -> dict[str, Any]:
        entities = np.zeros((192, 32), dtype=np.float32)
        entities[0, 0] = (lane + self.cursor) / 10
        mask = np.zeros(3393, dtype=np.bool_)
        mask[:3] = True
        return dict(
            entities=entities,
            padding=np.zeros(192, dtype=np.bool_),
            mask=mask,
            history=np.full(120, (1 + lane + self.cursor) / 10, dtype=np.float32),
            decision="fixture",
            input_contract=CONTRACT,
        )

    def exchange(self, command: str, _arguments: Any = None) -> Any:
        if command == "snapshot":
            return [{"cursor": self.cursor}] * 2
        if command == "act":
            self.cursor += 1
        frames = [[self._frame(i), self._frame(i + 1)] for i in (0, 2)]
        if command == "frame":
            return frames
        assert command == "act"
        return [
            [
                dict(
                    reward=1.0,
                    done=False,
                    semantic_commit=True,
                    expert_actions=0,
                    game=None,
                    next=frame,
                )
                for frame in pair
            ]
            for pair in frames
        ]

    def close(self) -> None:
        pass


def test_real_ppo_sidecar_and_interrupted_update_resume(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    torch = pytest.importorskip("torch")
    from puerto_rico.rl.expert_pool_credit import INPUT_CONTRACT
    from puerto_rico.rl.expert_pool_p2 import ActorCritic
    from puerto_rico.rl.public_history_runtime import Assets, HistoryTrainer

    torch.set_num_threads(1)
    parent = ActorCritic("A")
    with torch.no_grad():
        parent.encoder[1].bias.fill_(0.25)
    monkeypatch.setattr(Assets, "load_parent", lambda *_: parent)
    monkeypatch.setattr(
        HistoryTrainer,
        "_workers",
        lambda _self, _assets, _seed, saved, _group: _InlineWorkers(saved),
    )
    assets = Assets(
        tmp_path,
        {
            name: {"sha256": str(i) * 64, "kind": "A", "input_contract": INPUT_CONTRACT}
            for i, name in enumerate(spec.PARENTS)
        },
    )
    lease = SimpleNamespace(check=lambda: None)
    monkeypatch.setattr(spec, "BARRIERS", 2)
    attempts = []
    states = {}
    for arm in spec.ARMS:
        trainer = HistoryTrainer(assets, arm, 0, device="cpu", domain="qualification")
        try:
            outcome = trainer.training_update(lease, reserve=attempts.append)
            assert outcome["samples"] == 8 and outcome["optimizer_steps"] == 4
            states[arm] = trainer.snapshot()
        finally:
            trainer.close()
    assert len(attempts) == 2 and all(identity[-1] == 1 for identity in attempts)
    assert not states["A"]["model"]["history_projection.weight"].any()
    assert states["B"]["model"]["history_projection.weight"].any()

    def interrupt(stage: str, index: int) -> None:
        if stage == "optimization" and index == 1:
            raise TimeoutError("synthetic interrupted PPO step")

    checkpoints = {}
    interrupted = HistoryTrainer(assets, "B", 0, device="cpu", domain="qualification")
    try:
        with pytest.raises(TimeoutError, match="synthetic"):
            interrupted.training_update(
                lease,
                reserve=attempts.append,
                interrupt=interrupt,
                progress=lambda state, tag: checkpoints.update({tag: state}),
            )
    finally:
        interrupted.close()
    resumed = HistoryTrainer(
        assets, "B", 0, device="cpu", domain="qualification", saved=checkpoints["INTERRUPTED"]
    )
    try:
        resumed.training_update(lease, reserve=attempts.append)
        final = resumed.snapshot()
    finally:
        resumed.close()
    for key, value in states["B"]["model"].items():
        torch.testing.assert_close(value, final["model"][key], atol=0, rtol=0)
    torch.testing.assert_close(states["B"]["torch"], final["torch"], atol=0, rtol=0)


def test_receipt_cold_restore_and_immutable_retry(tmp_path: Path) -> None:
    from experiment_ops.core import Refused
    from scripts.p3_public_history_receipts import Receipts

    primary, backup = tmp_path / "primary", tmp_path / "backup"
    receipts = Receipts(primary, backup, "a" * 64)
    identity = {"parent": 0, "arm": "B", "update": 1}
    value = {"partial": [1, 2], "history": [0, 1]}
    record = receipts.publish("train/B/P0/u1", identity, value, lambda: None)
    assert receipts.publish("train/B/P0/u1", identity, value, lambda: None) == record
    assert receipts.load("train/B/P0/u1", identity) == value
    with pytest.raises(Refused, match="immutable"):
        receipts.publish("train/B/P0/u1", identity, {}, lambda: None)
    Path(receipts.reference("train/B/P0/u1", identity)["path"]).write_bytes(b"bad scratch copy")
    with pytest.raises(Refused, match="SHA mismatch"):
        receipts.load("train/B/P0/u1", identity)
    assert receipts.load("train/B/P0/u1", identity, cold=True) == value
    second = {**identity, "update": 2}
    second_value = {**value, "history": [0, 1, 2]}
    checks = 0

    def stop_after_backup() -> None:
        nonlocal checks
        checks += 1
        if checks == 5:
            raise TimeoutError("interrupted after backup receipt")

    with pytest.raises(TimeoutError, match="after backup"):
        receipts.publish("train/B/P0/u2", second, second_value, stop_after_backup)
    assert not (primary / "receipts/train/B/P0/u2.json").exists()
    assert receipts.recover_primary_commit("train/B/P0/u2", second, lambda: None)["sha256"]
    assert receipts.load("train/B/P0/u2", second) == second_value
    with pytest.raises(Refused, match="identity"):
        receipts.load("train/B/P0/u1", {**identity, "arm": "A"}, cold=True)


def test_evaluation_block_reserves_all_four_paired_seats(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("torch")
    from puerto_rico.rl import public_history_eval
    from puerto_rico.rl.public_history_runtime import Assets

    reserved = []
    monkeypatch.setattr(public_history_eval, "_policy", lambda *_: (None, "b" * 64))

    def game(_assets: Any, scene: dict[str, Any], _model: Any, check: Any) -> dict[str, Any]:
        check()
        assert reserved[-1][-1] == scene["seat"]
        return {"spec": scene}

    monkeypatch.setattr(public_history_eval, "play_game", game)
    receipt = public_history_eval.evaluate_block(
        Assets(tmp_path, {}),
        "qualification",
        "D1",
        0,
        "B",
        0,
        check=lambda: None,
        reserve=reserved.append,
    )
    assert reserved == [("qualification", "D1", 0, "B", 0, seat) for seat in range(4)]
    scenes = [g["spec"] for g in receipt["games"]]
    assert [s["seat"] for s in scenes] == list(range(4))
    assert len({(s["seed"], tuple(s["opponents"])) for s in scenes}) == 1
