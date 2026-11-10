"""Exercise the independent Evolver bridge without loading workbook assets."""

import json
import random
from pathlib import Path

from puerto_rico.core.events import VictoryPointsEarned
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.server import battle_evolver_policy as evolver


def test_same_public_state_produces_same_evolver_input() -> None:
    first, second = PuertoRicoEnv(), PuertoRicoEnv()
    first.reset(seed=42)
    second.reset(seed=42)
    assert first.state is not None and second.state is not None
    assert first.state.plantation_deck != list(reversed(first.state.plantation_deck))
    second.state.seed = 123
    second.state.rng = random.Random(123)
    second.state.plantation_deck.reverse()
    second.state.players[0].secret_vp = 20
    for env in (first, second):
        assert env.state is not None
        env.state.events.append(
            VictoryPointsEarned(
                sequence=0, round_index=1, actor=0, player=0, amount=2, source="shipping"
            )
        )

    seats = (first.agent_selection,)
    frame = evolver.make_frame(first, seats)
    assert frame is not None and frame["decision"] is not None
    assert frame == evolver.make_frame(second, seats)
    assert json.loads(json.dumps(frame)) == frame
    view = frame["decision"]["observation"]
    assert view["visible_plantations"]
    assert all(player["secret_vp"] is None for player in view["players"])
    assert view["events"] == [{"event_type": "victory_points_earned", "player": 0, "amount": 2}]


def test_role_boundary_reaches_evolver_when_human_chooses(monkeypatch) -> None:
    notifications = []

    class Policy:
        def observe_role_boundary(self, observation, actor):
            notifications.append((observation["round"], actor))

    monkeypatch.setattr(evolver, "load_evolver_policy", lambda _assets, _seed, _seat: Policy())
    env = PuertoRicoEnv()
    env.reset(seed=42)
    actor = env.agent_selection
    ai_seats = ((actor + 1) % 4,)
    frame = evolver.make_frame(env, ai_seats)
    assert frame is not None and frame["decision"] is None
    policies = evolver.EvolverPolicyState(Path("."), ai_seats, "separate-policy-stream")
    assert policies.apply(frame) is None
    assert policies.apply(frame) is None
    assert notifications == [(1, actor)]
