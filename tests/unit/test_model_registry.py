"""Model identity and inference boundary regression tests, without model loading."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.server.model_registry import (
    ModelRegistry,
    inference_packet,
)


def game():
    env = PuertoRicoEnv()
    env.reset(seed=42)
    return env


def test_frozen_identity_survives_registry_default_revision(tmp_path: Path):
    original = ModelRegistry().registrations[0]
    newer = replace(original, checkpoint_sha256="A" * 64, package=tmp_path)
    registry = ModelRegistry([original, newer])
    assert registry.resolve(original.model_id).identity() == newer.identity()
    assert (
        registry.resolve(original.model_id, original.identity()).identity() == original.identity()
    )
    with pytest.raises(ValueError, match="complete frozen"):
        registry.resolve(original.model_id, {"model_id": original.model_id})
    altered = original.identity()
    altered["action_schema_version"] = 2
    with pytest.raises(ValueError, match="complete frozen"):
        registry.resolve(original.model_id, altered)


def test_unknown_model_never_falls_back():
    with pytest.raises(ValueError, match="not registered"):
        ModelRegistry().resolve("missing")


def test_identity_returns_independent_copy():
    provider = ModelRegistry().resolve()
    identity = provider.identity()
    identity["hidden_dims"].append(9)
    assert provider.identity()["hidden_dims"] == [128, 128]


@pytest.mark.parametrize("field", ["seed", "path", "state", "decision", "plantation_deck"])
def test_extra_field_cannot_cross_worker_boundary(field):
    env = game()
    observation = env.observe(env.agent_selection)
    observation[field] = "secret"
    with pytest.raises(ValueError, match="only the fixed"):
        inference_packet(observation, env.action_mask())


def test_open_vp_table_cannot_be_used_as_ai_observation():
    env = game()
    observation = env.observe(env.agent_selection)
    observation["players"][1, 2] = 12
    with pytest.raises(ValueError, match="opponent VP"):
        inference_packet(observation, env.action_mask())


def test_packet_copies_arrays_and_rejects_mask_mismatch():
    env = game()
    observation = env.observe(env.agent_selection)
    packet = inference_packet(observation, env.action_mask())
    previous = packet["observation"]["players"][0][1]
    observation["players"][0, 1] += 1
    assert packet["observation"]["players"][0][1] == previous
    wrong_mask = list(env.action_mask())
    wrong_mask[0] = not wrong_mask[0]
    with pytest.raises(ValueError, match="inconsistent"):
        inference_packet(observation, wrong_mask)


def test_mask_requires_booleans_and_fixed_shape():
    env = game()
    observation = env.observe(env.agent_selection)
    with pytest.raises(ValueError, match="boolean"):
        inference_packet(observation, [int(item) for item in env.action_mask()])
    observation["players"] = observation["players"].astype(np.float32)
    with pytest.raises(ValueError, match="dtype"):
        inference_packet(observation, env.action_mask())


def test_missing_isolation_package_cannot_run_model(tmp_path: Path):
    registration = replace(ModelRegistry().registrations[0], package=tmp_path / "missing")
    provider = ModelRegistry([registration]).resolve()
    env = game()
    with pytest.raises((OSError, RuntimeError)):
        provider.act(env.observe(env.agent_selection), env.action_mask())
    assert provider._worker is None
    assert provider.isolation_evidence is None


def test_lpac_rejection_does_not_fall_back(tmp_path: Path, monkeypatch):
    provider = ModelRegistry().resolve()
    from puerto_rico.server.windows_lpac import IsolationUnavailable

    def blocked():
        raise IsolationUnavailable("LPAC token verification failed")

    monkeypatch.setattr(provider, "_start", blocked)
    env = game()
    with pytest.raises(IsolationUnavailable, match="token verification"):
        provider.act(env.observe(env.agent_selection), env.action_mask())
    assert provider._worker is None


def test_hidden_state_changes_do_not_change_inference_packet():
    from copy import deepcopy

    env = game()
    changed = deepcopy(env)
    assert changed.state is not None
    changed.state.seed = 999_123
    changed.state.rng.seed(991)
    changed.state.plantation_deck.reverse()
    actor = env.agent_selection
    assert changed.action_mask() == env.action_mask()
    assert inference_packet(env.observe(actor), env.action_mask()) == inference_packet(
        changed.observe(actor), changed.action_mask()
    )


def test_registry_file_is_strict_and_paths_are_server_relative(tmp_path: Path):
    import json

    original = ModelRegistry().registrations[0]
    record = {
        key: original.identity()[key]
        for key in (
            "model_id",
            "checkpoint_sha256",
            "config_sha256",
            "weights_sha256",
            "hidden_dims",
        )
    }
    record["package"] = "isolated-package"
    path = tmp_path / "registry.json"
    path.write_text(json.dumps({"models": [record]}))
    registry = ModelRegistry.from_file(path)
    assert registry.registrations[0].package == tmp_path / "isolated-package"
    assert registry.resolve().identity() == original.identity()
    record["allow_network"] = True
    path.write_text(json.dumps({"models": [record]}))
    with pytest.raises(ValueError, match="entry fields"):
        ModelRegistry.from_file(path)


def test_ipc_write_timeout_terminates_dedicated_worker():
    import threading

    from puerto_rico.server.windows_lpac import IsolationUnavailable, LpacProcess

    worker = object.__new__(LpacProcess)
    worker.lock = threading.Lock()
    worker.process = True
    released = threading.Event()

    class BlockedPipe:
        def write(self, data):
            released.wait(1)

    worker.stdin = BlockedPipe()
    worker.close = released.set
    with pytest.raises(IsolationUnavailable, match="write timed out"):
        worker.request({"observation": []}, timeout=0.01)
    assert released.is_set()


def test_illegal_worker_output_is_rejected_and_worker_closed():
    from puerto_rico.server.windows_lpac import IsolationUnavailable

    provider = ModelRegistry().resolve()

    class InvalidWorker:
        closed = False

        def request(self, packet):
            return {"action_id": True}

        def close(self):
            self.closed = True

    worker = InvalidWorker()
    provider._worker = worker
    env = game()
    with pytest.raises(IsolationUnavailable, match="invalid action"):
        provider.act(env.observe(env.agent_selection), env.action_mask())
    assert worker.closed and provider._worker is None
