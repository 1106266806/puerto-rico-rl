"""Public C10 adapter, model fingerprint and deterministic CPU behavior."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.enums import Role
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.server.battle_c10_frame import _draw, make_packet, public_land
from puerto_rico.server.battle_c10_runtime import C10Provider, identity
from puerto_rico.server.battle_c10_worker import (
    MEMBERS,
    WEIGHTS_SHA,
    distribution,
    load_models,
    shapes,
)
from puerto_rico.server.battle_session import BattleSessionStore


def start() -> PuertoRicoEnv:
    env = PuertoRicoEnv()
    env.reset(seed=937)
    return env


def test_private_fields_do_not_change_c10_input() -> None:
    env = start()
    mask = env.action_mask()
    packet = make_packet(env, mask)
    assert set(packet) == {"ids", "x", "extra", "keys", "memory"}
    assert packet["ids"] == [i for i, ok in enumerate(mask) if ok]
    assert packet["memory"][0][3] == np.float32(41 / 46)
    assert env.state is not None
    env.state.plantation_deck.reverse()
    env.state.seed += 180
    env.state.rng.random()
    for player in env.state.players:
        if player.seat != env.agent_selection:
            player.secret_vp += 7
    assert make_packet(env, mask) == packet
    with pytest.raises(ValueError, match="mask"):
        make_packet(env, tuple(False for _ in mask))


def test_all_choices_include_optional_pass_and_valid_zero() -> None:
    env = start()
    env.step(ActionCodec.encode(ChooseRole(Role.BUILDER)))
    mask = env.action_mask()
    packet = make_packet(env, mask)
    assert len(packet["ids"]) > 1
    assert set(packet["ids"]) == {i for i, ok in enumerate(mask) if ok}
    assert any(
        type(ActionCodec.decode(i, env.state)).__name__ == "PassOptionalAction"
        for i in packet["ids"]
    )
    zeros = {name: np.zeros(shape, np.float32) for name, shape in shapes().items()}
    probabilities = distribution([zeros] * 3, packet)
    assert probabilities.dtype == np.float64
    np.testing.assert_allclose(probabilities, 1 / len(packet["ids"]))
    assert int(probabilities.argmax()) == 0
    with pytest.raises(ValueError, match="contract"):
        distribution([zeros] * 3, {**packet, "seed": 11})
    with pytest.raises(ValueError, match="IDs"):
        distribution([zeros] * 3, {**packet, "ids": list(reversed(packet["ids"]))})


def test_public_deck_counts_and_event_gaps() -> None:
    assert _draw(5, 8, 5) == (0, 8)
    assert _draw(0, 8, 1) == (7, 0)
    assert _draw(2, 8, 5) == (5, 0)
    with pytest.raises(ValueError):
        _draw(1, 1, 3)
    env = start()
    env.step(ActionCodec.encode(ChooseRole(Role.SETTLER)))
    assert env.state is not None
    public_land(env.state)
    env.state.events.pop()
    with pytest.raises(ValueError, match="history"):
        public_land(env.state)


def test_referee_public_land_redistribution_preserves_deck_counts() -> None:
    from puerto_rico.server.corrections import apply_correction, public_correction_board

    env = start()
    assert env.state is not None
    board = public_correction_board(env)
    tile = board["face_up_plantations"].pop()
    board["players"][0]["plantations"].append({"kind": tile, "colonists": 0})
    updated = apply_correction(env, board)
    assert updated.state is not None
    correction = {updated.state.event_sequence: 4}
    np.testing.assert_array_equal(public_land(updated.state, correction), public_land(env.state))
    with pytest.raises(ValueError, match="market count"):
        public_land(updated.state)


def test_checkpoint_identity_and_export_guard(tmp_path: Path) -> None:
    model = identity()
    assert model["model_id"] == "C10"
    assert model["member_sha256"] == list(MEMBERS)
    assert model["checkpoint_sha256"] == hashlib.sha256("".join(MEMBERS).encode()).hexdigest()
    assert model["weights_sha256"] == WEIGHTS_SHA
    assert model["ruleset_version"] == "basic-4p-v2"
    bad = tmp_path / "wrong.f32"
    bad.write_bytes(bytes(2241816))
    with pytest.raises(ValueError, match="weights"):
        load_models(bad)


def test_forced_action_and_mismatched_mask_never_start_a_worker() -> None:
    provider = C10Provider.__new__(C10Provider)
    assert provider.act({"ids": [1]}, (False, True)) == 1
    with pytest.raises(ValueError, match="mask"):
        provider.act({"ids": [0]}, (False, True))
    with pytest.raises(ValueError, match="unexpected"):
        provider.act({"ids": [0, 1], "seed": 5}, (True, True))


class PacketRegistry:
    """Session-boundary fixture. Production always uses the real isolated C10Provider."""

    def identity(self) -> dict[str, Any]:
        return identity()

    def resolve(self, model_id: str, frozen_identity: Any = None) -> PacketRegistry:
        assert model_id == "C10"
        assert frozen_identity is None or frozen_identity == self.identity()
        return self

    def act(self, packet: dict[str, Any], mask: tuple[bool, ...]) -> int:
        assert set(packet) == {"ids", "x", "memory", "keys", "extra"}
        assert packet["ids"] == [i for i, yes in enumerate(mask) if yes]
        return int(packet["ids"][0])


@pytest.mark.parametrize("mode", ["H1_A3", "H3_A1"])
def test_session_receipt_and_cold_resume(tmp_path: Path, mode: str) -> None:
    env = start()
    actor = env.agent_selection
    assert actor is not None
    humans = [i for i in range(4) if i != actor]
    store = BattleSessionStore(tmp_path, PacketRegistry(), test_mode=True)
    game = store.create(
        {
            "request_id": "c10test",
            "mode": mode,
            "human_seats": humans[:1] if mode == "H1_A3" else humans,
            "seat_names": ["A", "B", "C", "D"],
            "model_id": "C10",
        },
        seed=937,
    )
    request = {
        "request_id": "advance",
        "branch_id": game.manifest["branch_id"],
        "revision": 0,
        "decision_seq": 0,
        "submitter": "SYSTEM",
    }
    game.advance(request)
    game.advance(request)
    assert game.sequence == 1
    resumed = BattleSessionStore(tmp_path, PacketRegistry(), test_mode=True).get(game.identifier)
    assert resumed.fingerprint() == game.fingerprint()
    assert resumed.view()["model"]["member_sha256"] == list(MEMBERS)
    assert "seed" not in resumed.export()["manifest"]
