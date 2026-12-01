"""Exercise explicit model identity and loading without opening trained weights."""

import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from puerto_rico.server import frozen_policy
from puerto_rico.server.app import create_app
from puerto_rico.server.frozen_policy import FrozenPolicyProvider, FrozenPolicySpec, file_hash
from puerto_rico.server.human_session import HumanSession, HumanSessionStore
from puerto_rico.server.session_journal import read_verified


def candidate_spec(tmp_path: Path) -> FrozenPolicySpec:
    weights, config = tmp_path / "weights.pt", tmp_path / "config.json"
    weights.write_bytes(b"fake model-only checkpoint")
    config.write_bytes(b'{ "device": "cpu" }')
    return FrozenPolicySpec(
        "s1M",
        weights,
        file_hash(weights).lower(),
        config,
        file_hash(config).lower(),
        checkpoint_format="expert_pool_model",
        evaluation_scope="T_S DEV",
    )


def test_default_identity_shape_stays_compatible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = candidate_spec(tmp_path)
    monkeypatch.setattr(frozen_policy, "CHECKPOINT", spec.checkpoint)
    monkeypatch.setattr(frozen_policy, "CONFIG", spec.config)
    monkeypatch.setattr(frozen_policy, "CHECKPOINT_SHA256", spec.checkpoint_sha256.upper())
    monkeypatch.setattr(frozen_policy, "CONFIG_SHA256", spec.config_sha256.upper())
    assert FrozenPolicyProvider().identity() == {
        "model_id": "F21_r0A",
        "checkpoint_sha256": spec.checkpoint_sha256.upper(),
        "config_sha256": spec.config_sha256.upper(),
        "inference_mode": "deterministic",
    }
    with pytest.raises(ValueError, match="reserved"):
        FrozenPolicyProvider(replace(spec, model_id="F21_r0A"))


def test_candidate_metadata_and_saves_bind_same_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class SeededStore(HumanSessionStore):
        def create(self, seed: int | None = None) -> HumanSession:
            return super().create(42 if seed is None else seed)

    spec = candidate_spec(tmp_path)
    candidate = FrozenPolicyProvider(spec)
    load = Mock()
    monkeypatch.setattr(candidate, "_load_policy", load)
    with pytest.raises(ValueError, match="separate save directory"):
        HumanSessionStore(provider=candidate)

    save_root = tmp_path / "candidate-games"
    store = SeededStore(save_root, candidate)
    client = TestClient(create_app(human_store=store))
    metadata = client.get("/api/human-games/model")
    assert metadata.status_code == 200
    assert metadata.headers["Cache-Control"] == "no-store"
    assert metadata.json() == candidate.identity()
    assert metadata.json()["evaluation_scope"] == "T_S DEV"
    assert metadata.json()["action_selection"] == "masked_argmax"
    assert client.get("/api/human-games/model?debug=true").status_code == 400
    load.assert_not_called()
    assert not save_root.exists()

    created = client.post("/api/human-games", json={})
    assert created.status_code == 200
    payload = created.json()
    assert payload["model"] == metadata.json()
    identifier = payload["game_id"]
    manifest_path = save_root / identifier / "manifest.json"
    raw = manifest_path.read_bytes()
    assert read_verified(manifest_path)["model_identity"] == metadata.json()
    restored = HumanSessionStore(save_root, candidate).get(identifier)
    assert restored.view()["model"] == metadata.json()
    other_model = FrozenPolicyProvider(replace(spec, model_id="s2M"))
    with pytest.raises(ValueError, match="identity differs"):
        HumanSessionStore(save_root, other_model).get(identifier)
    assert manifest_path.read_bytes() == raw
    load.assert_called_once_with(spec)
    spec.checkpoint.write_bytes(b"wrong checkpoint")
    with pytest.raises(ValueError, match="checkpoint hash mismatch"):
        candidate.get()
    load.assert_called_once_with(spec)


def test_model_only_loader_uses_strict_cpu_model_and_finite_weights(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = candidate_spec(tmp_path)
    parameter = object()
    weights = object()
    model = Mock()
    model.to.return_value = model
    model.parameters.return_value = [parameter]
    cpu_policy = Mock()
    load_model_policies = Mock(side_effect=AssertionError("wrong checkpoint format"))
    monkeypatch.setitem(
        sys.modules,
        "puerto_rico.rl.crossplay",
        SimpleNamespace(
            PPOModelPolicy=cpu_policy,
            load_model_policies=load_model_policies,
            load_ppo_config=Mock(return_value=SimpleNamespace(device="cpu")),
        ),
    )
    torch = SimpleNamespace(
        load=Mock(return_value={"model": weights}),
        isfinite=Mock(return_value=SimpleNamespace(all=lambda: True)),
    )
    thread_count = Mock()
    monkeypatch.setitem(
        sys.modules,
        "puerto_rico.rl.ppo",
        SimpleNamespace(
            build_policy=Mock(return_value=model),
            configure_torch_threads=thread_count,
            require_torch=lambda: torch,
        ),
    )
    provider = FrozenPolicyProvider(spec)
    assert provider.get() is cpu_policy.return_value
    torch.load.assert_called_once_with(spec.checkpoint, map_location="cpu", weights_only=False)
    model.to.assert_called_once_with("cpu")
    model.load_state_dict.assert_called_once_with(weights, strict=True)
    torch.isfinite.assert_called_once_with(parameter)
    model.requires_grad_.assert_called_once_with(False)
    cpu_policy.assert_called_once_with(model, "cpu")
    thread_count.assert_called_once_with(1)
    load_model_policies.assert_not_called()
    torch.isfinite.return_value.all = lambda: False
    with pytest.raises(ValueError, match="nonfinite"):
        FrozenPolicyProvider(spec).get()
