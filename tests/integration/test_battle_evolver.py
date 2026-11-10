"""End-to-end checks of the frozen Evolver option through the local table."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from shutil import copytree
from threading import Event
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_battle_session import FakeRegistry, config, cursor

from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.core.enums import DecisionKind
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.server.app import create_app
from puerto_rico.server.battle_evolver_policy import EvolverFrame, EvolverPolicyState, make_frame
from puerto_rico.server.battle_evolver_session import (
    EVOLVER_MODEL_ID,
    BattleEvolverStore,
    StateFactory,
)
from puerto_rico.server.battle_execution import execution_identity
from puerto_rico.server.battle_session import BattleSession, BattleSessionStore, OperationRejected

ASSETS = Path(__file__).resolve().parents[2] / "runs" / "battle_evolver" / "assets"
GAMES = "/api/v2/human-games"


@pytest.fixture
def assets() -> Path:
    package = os.environ.get("BATTLE_EVOLVER_LPAC_PACKAGE")
    path = Path(package) / "assets" if package else ASSETS
    if not path.is_dir():
        pytest.skip("Frozen Evolver package is not prepared locally")
    return path


@pytest.fixture
def policy_factory(tmp_path: Path):
    package = os.environ.get("BATTLE_EVOLVER_LPAC_PACKAGE")
    if not package:
        yield None
        return
    from scripts.serve_local_battle import admit_evolver

    from puerto_rico.server.battle_evolver_runtime import EvolverRuntime

    path = Path(package).absolute()
    runtime = EvolverRuntime(path, admit_evolver(path, tmp_path / "games"))
    try:
        yield runtime.new_state
    finally:
        runtime.close()


def store_at(root: Path, assets: Path, factory: StateFactory | None = None) -> BattleEvolverStore:
    return BattleEvolverStore(
        root, FakeRegistry(), assets=assets, test_mode=True, evolver_factory=factory
    )


def model_config(mode: str, seats: list[int]) -> dict[str, Any]:
    return {**config(mode, seats), "model_id": EVOLVER_MODEL_ID}


def step(game: BattleSession, bot: StrategicHeuristicBot, request_id: str) -> None:
    body = cursor(game, request_id)
    env = game.env
    actor = env.agent_selection
    if game.manifest["seat_sources"][actor] == "MODEL":
        game.advance({**body, "submitter": "SYSTEM"})
        return

    assert env.state is not None and env.state.pending_decision is not None
    decision = env.state.pending_decision
    human = {**body, "actor": actor, "submitter": "REFEREE"}
    if decision.kind is not DecisionKind.COLONIST_ALLOCATION:
        action = bot.act(env.observe(actor), decision, env.action_mask(actor))
        game.human_action({**human, "action_id": action})
        return

    form = game.view()["allocation"]
    remaining = form["total"]
    placements = []
    for target in form["targets"]:
        amount = min(remaining, target["capacity"])
        placements.append({"target_id": target["target_id"], "amount": amount})
        remaining -= amount
    game.human_allocation({**human, "placements": placements})


def test_missing_evolver_leaves_existing_f21_save_usable(tmp_path: Path) -> None:
    root = tmp_path / "games"
    identity = execution_identity()
    old_store = BattleSessionStore(
        root, FakeRegistry(), test_mode=True, execution_identity=identity
    )
    f21 = old_store.create(config(), seed=171)
    step(f21, StrategicHeuristicBot(), "before-upgrade")
    old_identity = f21.manifest["execution_identity"]

    upgraded = BattleEvolverStore(
        root,
        FakeRegistry(),
        assets=tmp_path / "missing-assets",
        test_mode=True,
        execution_identity=identity,
    )
    with TestClient(create_app(battle_store=upgraded)) as client:
        models = {m["model_id"]: m for m in client.get("/api/v2/models").json()["models"]}
        assert models["F21_r0A"]["available"] is True
        assert not models.get(EVOLVER_MODEL_ID, {}).get("available")
        response = client.post(
            GAMES,
            json={**model_config("H1_A3", [0]), "request_id": "missing-evolver"},
        )
        assert response.status_code in {400, 503}, response.text
        view = client.get(f"{GAMES}/{f21.identifier}").json()
        assert view["model"]["model_id"] == "F21_r0A"
        assert view["decision_seq"] == 1
    restored = upgraded.get(f21.identifier)
    assert restored.manifest["execution_identity"] == old_identity
    assert restored.fingerprint() == f21.fingerprint()


def test_evolver_rejects_tampered_package_on_create_and_restore(
    tmp_path: Path, assets: Path
) -> None:
    altered = tmp_path / "altered-assets"
    copytree(assets, altered)
    root = tmp_path / "games"
    request = model_config("H1_A3", [0])
    original = store_at(root, altered).create(request, seed=1107)
    (generated,) = altered.rglob("evolver_generated.py")
    generated.write_bytes(generated.read_bytes() + b"\n# modified after freezing\n")

    with TestClient(create_app(battle_store=store_at(root, altered))) as client:
        response = client.get(f"{GAMES}/{original.identifier}")
        assert response.status_code == 409, response.text
        response = client.post(GAMES, json={**request, "request_id": "after-tamper"})
        assert response.status_code in {400, 503}, response.text


def test_evolver_cannot_distinguish_hidden_plantation_orders(assets: Path) -> None:
    left = PuertoRicoEnv()
    left.reset(seed=1122)
    right = deepcopy(left)
    assert right.state is not None and left.state is not None
    right.state.seed += 1
    right.state.rng.seed(right.state.seed)
    right.state.plantation_deck.reverse()
    right.state.players[(right.agent_selection + 1) % 4].secret_vp += 5
    assert left.state.plantation_deck != right.state.plantation_deck

    ai_seats = (left.agent_selection,)
    left_frame = make_frame(left, ai_seats)
    right_frame = make_frame(right, ai_seats)
    assert left_frame == right_frame and left_frame is not None
    assert all(
        key not in json.dumps(left_frame)
        for key in ('"seed"', '"rng"', '"plantation_deck"', '"plantation_discard"')
    )
    namespace = "paired-test-public-namespace"
    left_action = EvolverPolicyState(assets, ai_seats, namespace).apply(left_frame)
    right_action = EvolverPolicyState(assets, ai_seats, namespace).apply(right_frame)
    assert left_action is not None and left_action == right_action


@pytest.mark.parametrize(
    ("mode", "seats", "seed"), [("H1_A3", [0], 1107), ("H3_A1", [1, 2, 3], 1106)]
)
def test_real_evolver_completes_both_modes_and_replays(
    tmp_path: Path,
    assets: Path,
    policy_factory: StateFactory | None,
    mode: str,
    seats: list[int],
    seed: int,
) -> None:
    root = tmp_path / "games"
    store = store_at(root, assets, policy_factory)
    request = model_config(mode, seats)
    game = store.create(request, seed=seed)
    bot = StrategicHeuristicBot()
    endpoint = f"{GAMES}/{game.identifier}"

    with TestClient(create_app(battle_store=store)) as client:
        models = {m["model_id"]: m for m in client.get("/api/v2/models").json()["models"]}
        assert models[EVOLVER_MODEL_ID]["available"] is True
        response = client.post(GAMES, json=request)
        assert response.status_code == 200, response.text
        assert response.json()["game_id"] == game.identifier
        assert response.json()["model"]["model_id"] == EVOLVER_MODEL_ID

        while game.manifest["seat_sources"][game.env.agent_selection] != "MODEL":
            step(game, bot, f"start-{game.sequence}")
        before = game.sequence
        body = cursor(game, "api-evolver")
        response = client.post(f"{endpoint}/advance", json=body)
        assert response.status_code == 200, response.text
        assert response.json()["decision_seq"] == before + 1
        assert client.post(f"{endpoint}/advance", json=body).status_code == 200
        assert game.sequence == before + 1
        response = client.post(f"{endpoint}/advance", json={**body, "request_id": "stale"})
        assert response.status_code == 409, response.text
        assert game.sequence == before + 1

        restored_midgame = False
        for index in range(2500):
            if game.env.done:
                break
            step(game, bot, f"play-{index}")
            micro = game.env._micro
            if not restored_midgame and micro is not None and micro.index > 0:
                if game.manifest["seat_sources"][game.env.agent_selection] == "MODEL":
                    cold_root = tmp_path / "cold-copy"
                    copytree(root, cold_root)
                    cold = store_at(cold_root, assets, policy_factory).get(game.identifier)
                    assert cold.fingerprint() == game.fingerprint()
                    step(game, bot, "finish-from-warm")
                    step(cold, StrategicHeuristicBot(), "finish-from-cold")
                    assert cold.fingerprint() == game.fingerprint()
                    assert cold.results[-1] == game.results[-1]
                    restored_midgame = True
        else:
            pytest.fail("the real Evolver game did not reach a terminal position")

        assert restored_midgame, "no Evolver composite action was tested across a restart"
        assert set(game.env.final_scores) == set(range(4))
        exported = client.get(f"{endpoint}/replay.jsonl")
        assert exported.status_code == 200, exported.text
        lines = [json.loads(line) for line in exported.text.splitlines()]
        assert lines[0]["manifest"]["model_identity"]["model_id"] == EVOLVER_MODEL_ID
        assert lines[0]["manifest"]["data_labels"] == ["TEST"]
        assert lines[-1]["terminal"]["final_scores"] == {
            str(seat): score for seat, score in game.env.final_scores.items()
        }
        assert '"seed"' not in exported.text and '"plantation_deck"' not in exported.text

    final = store_at(root, assets, policy_factory).get(game.identifier)
    assert final.env.final_scores == game.env.final_scores
    assert final.fingerprint() == game.fingerprint()
    assert final.receipt("api-evolver")["status"] == "COMMITTED"


def test_evolver_fork_rebuilds_policy_through_committed_ancestry(
    tmp_path: Path, assets: Path, policy_factory: StateFactory | None
) -> None:
    root = tmp_path / "games"
    store = store_at(root, assets, policy_factory)
    parent = store.create(model_config("H3_A1", [1, 2, 3]), seed=1106)
    bot = StrategicHeuristicBot()
    for index in range(250):
        step(parent, bot, f"ancestor-{index}")
        env = parent.env
        assert env.state is not None
        decision = env.state.pending_decision
        if index >= 15 and decision is not None and decision.actor == 0:
            if decision.kind is DecisionKind.CHOOSE_ROLE:
                break
    else:
        pytest.fail("no Evolver role decision available for the fork test")

    previous = parent.fingerprint()
    old_cursor = {**cursor(parent, "stale-ai"), "submitter": "SYSTEM"}
    parent.mutate("PAUSE", {**cursor(parent, "pause"), "submitter": "REFEREE"})
    with pytest.raises(OperationRejected):
        parent.advance(old_cursor)
    child_result = parent.fork(
        {
            **cursor(parent, "fork"),
            "checkpoint_seq": parent.sequence,
            "patch": {},
            "reason": "compare restored Evolver state after rewind",
            "submitter": "REFEREE",
        }
    )
    child = store_at(root, assets, policy_factory).get(child_result["child_game_id"])
    assert parent.paused and child.paused
    assert parent.fingerprint() == child.fingerprint() == previous
    for game in (parent, child):
        game.mutate("RESUME", {**cursor(game, "resume"), "submitter": "REFEREE"})
    for index in range(12):
        step(parent, bot, f"after-resume-{index}")
        step(child, bot, f"after-resume-{index}")
        assert child.fingerprint() == parent.fingerprint()
        assert child.results[-1]["semantic_action"] == parent.results[-1]["semantic_action"]
    assert child.manifest["model_identity"] == parent.manifest["model_identity"]


def test_pause_during_evolver_inference_discards_policy_candidate(
    tmp_path: Path, assets: Path
) -> None:
    should_block, entered, release = Event(), Event(), Event()

    class BlockingPolicy(EvolverPolicyState):
        def apply(self, frame: EvolverFrame | None) -> int | None:
            action = super().apply(frame)
            if should_block.is_set():
                should_block.clear()
                entered.set()
                assert release.wait(timeout=5), "pause did not interrupt in-flight inference"
            return action

        def close(self) -> None:
            pass

    root = tmp_path / "games"
    store = BattleEvolverStore(
        root,
        FakeRegistry(),
        assets=assets,
        test_mode=True,
        evolver_factory=lambda seats, namespace: BlockingPolicy(assets, seats, namespace),
    )
    game = store.create(model_config("H1_A3", [0]), seed=1107)
    bot = StrategicHeuristicBot()
    for index in range(10):
        if game.sequence > 0 and game.manifest["seat_sources"][game.env.agent_selection] == "MODEL":
            break
        step(game, bot, f"before-block-{index}")
    else:
        pytest.fail("no Evolver turn available for concurrent pause")

    reference_root = tmp_path / "baseline"
    copytree(root, reference_root)
    reference = store_at(reference_root, assets).get(game.identifier)
    before = game.fingerprint()
    should_block.set()
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(game.advance, {**cursor(game, "inflight"), "submitter": "SYSTEM"})
        try:
            assert entered.wait(timeout=5)
            game.mutate("PAUSE", {**cursor(game, "pause"), "submitter": "REFEREE"})
        finally:
            release.set()
        with pytest.raises(OperationRejected):
            future.result(timeout=5)
    assert game.paused and game.fingerprint() == before
    assert game.receipt("inflight")["status"] == "REJECTED"

    game.mutate("RESUME", {**cursor(game, "resume"), "submitter": "REFEREE"})
    step(game, bot, "retry-after-pause")
    step(reference, bot, "uninterrupted")
    assert game.fingerprint() == reference.fingerprint()
    assert game.results[-1]["semantic_action"] == reference.results[-1]["semantic_action"]
