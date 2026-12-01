"""Provenance and synthetic dispatch tests for opted-in human policy packages."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from threading import RLock
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pytest

from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import DecisionKind
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.server import qualified_policy as qualified
from puerto_rico.server.frozen_policy import file_hash
from puerto_rico.server.human_session import HumanSession, HumanSessionStore
from puerto_rico.server.session_journal import SessionConflict, digest, write_once


def _write(root: Path, relative: str, payload: str) -> dict[str, str]:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")
    return {"path": relative, "sha256": file_hash(path)}


@pytest.fixture
def descriptor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    config = _write(tmp_path, "configs/test.json", "{}")
    members = {name: _write(tmp_path, f"models/{name}.pt", name) for name in ("s0M", "s1M", "s2M")}
    monkeypatch.setattr(qualified, "CONFIG_SHA256", config["sha256"])
    monkeypatch.setattr(
        qualified, "MEMBER_SHA256", {name: asset["sha256"] for name, asset in members.items()}
    )
    sources = {
        relative: _write(tmp_path, relative, "# synthetic pinned pure source")["sha256"]
        for relative in qualified.N07_FILES
    }
    return {
        "schema": 1,
        "candidate": "N07_M",
        "weights": {"s0M": members["s0M"]},
        "config": config,
        "theta": ["0"] * 7 + ["1/2"],
        "policy_sources": sources,
        "selection_sha256": "a" * 64,
        "source_commit": "b" * 40,
        "qualification_scope": "N07 independent DEV",
    }


def test_pinned_identity_and_assets(tmp_path: Path, descriptor: dict[str, Any]) -> None:
    provider = qualified.build_qualified_provider(tmp_path, descriptor)
    identity = provider.identity()
    assert identity["model_id"] == "N07_M"
    assert identity["selection_sha256"] == "A" * 64
    assert identity["runtime_descriptor_sha256"] == digest(descriptor).upper()
    assert identity["checkpoint_sha256"] == identity["member_checkpoint_sha256"]["s0M"]
    assert identity["evaluation_scope"] == "N07 independent DEV"
    assert identity["action_selection"] == "public_theta_masked_argmax"
    identity["member_checkpoint_sha256"]["s0M"] = "changed"
    assert provider.identity()["checkpoint_sha256"] == descriptor["weights"]["s0M"]["sha256"]
    with pytest.raises(ValueError, match="canonical"):
        qualified.build_qualified_provider(tmp_path, {**descriptor, "theta": ["0/2"] * 8})
    with pytest.raises(ValueError, match="package-relative"):
        qualified.build_qualified_provider(
            tmp_path,
            {**descriptor, "config": {**descriptor["config"], "path": "../test.json"}},
        )
    with pytest.raises(ValueError, match="separate save"):
        HumanSessionStore(provider=provider)
    (tmp_path / qualified.N07_FILES[1]).write_text("# changed", encoding="utf-8")
    with pytest.raises(ValueError, match="policy source hash mismatch"):
        provider.identity()


def _candidate_module(name: str, **values: Any) -> ModuleType:
    result = ModuleType(name)
    result.__dict__.update(values)
    return result


def test_n07_routes_only_registered_current_view(monkeypatch: pytest.MonkeyPatch) -> None:
    role = DecisionKind.CHOOSE_ROLE
    trader = DecisionKind.CHOOSE_GOOD_OR_PASS
    storage = DecisionKind.STORAGE_PLAN
    base = SimpleNamespace(act=lambda *_: 2)
    mask = (False, True, True)
    public: dict[str, Any] = {"current_actor": 2, "debug": False, "ending": False}
    calls = []

    def choose(observation: Any, decision: DecisionRequest, *args: Any, **kwargs: Any) -> Any:
        assert observation is public and args == (mask, [0.0, 2.0, 4.0], (0.25,) * 8)
        assert kwargs == {"original_action_id": 2}
        calls.append(decision.kind)
        return SimpleNamespace(actual_action_id=2 if observation["ending"] else 1)

    kernel = _candidate_module(
        "n07", INTERVENTION_DECISIONS=(role, trader), select_public_action=choose
    )
    policy = qualified.QualifiedPolicy("N07_M", {"s0M": base}, kernel, (0.25,) * 8)
    monkeypatch.setattr(
        policy, "_forward", lambda *_: (2, {"s0M": np.array([0, 2, 4], np.float32)})
    )
    for kind in (role, trader, storage):
        choice = policy.act_with_public_view({}, DecisionRequest(2, kind, 1), mask, lambda: public)
        assert choice == (2 if kind is storage else 1)
    public["ending"] = True
    assert policy.act_with_public_view({}, DecisionRequest(2, role, 1), mask, lambda: public) == 2
    assert calls == [role, trader, role]


def test_ensemble_routes_raw_member_logits_and_does_not_use_end_suppression(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    role = DecisionKind.CHOOSE_ROLE
    mayor = DecisionKind.COLONIST_ALLOCATION
    mask = (False, True, True)
    logits = {
        member: np.array([0.0, i + 1, -i], dtype=np.float32)
        for i, member in enumerate(("s0M", "s1M", "s2M"))
    }
    voted = []

    def vote(arm: str, decision: DecisionRequest, mask: Any, **values: Any) -> Any:
        assert values["member_logits"] is logits
        assert values["focal_seat"] == 3 and values["original_action_id"] == 2
        assert mask == (False, True, True)
        voted.append((arm, decision.kind))
        return SimpleNamespace(actual_action_id=1)

    def unused() -> dict[str, Any]:
        raise AssertionError("N08 must not inspect a structured view or suppress after public end")

    kernel = _candidate_module(
        "n08",
        uses_ensemble=lambda arm, decision, **_: arm == "V" or decision.kind is mayor,
        select_ensemble_action=vote,
    )
    models = {name: SimpleNamespace(act=lambda *_: 2) for name in logits}
    for arm in ("Y", "V"):
        policy = qualified.QualifiedPolicy(f"N08_{arm}", models, kernel, None)
        monkeypatch.setattr(policy, "_forward", lambda *_: (2, logits))
        for kind in (role, mayor):
            actual = policy.act_with_public_view(
                {"public_end": True}, DecisionRequest(3, kind, 10), mask, unused
            )
            assert actual == (2 if arm == "Y" and kind is role else 1)
    assert voted == [("Y", mayor), ("V", role), ("V", mayor)]


def test_session_connects_the_current_actor_public_view() -> None:
    role = DecisionRequest(2, DecisionKind.CHOOSE_ROLE, 1)
    observed: list[int] = []

    def structured(actor: int) -> dict[str, int]:
        observed.append(actor)
        return {"current_actor": actor}

    def dispatch(
        observation: dict[str, int],
        decision: DecisionRequest,
        mask: tuple[bool, ...],
        public_view: Callable[[], dict[str, int]],
    ) -> int:
        assert observation == public_view() == {"current_actor": 2}
        assert decision is role and mask == (True,)
        return 0

    session = HumanSession.__new__(HumanSession)
    session.lock, session.sequence, session.recovery_required = RLock(), 0, False
    session.provider = SimpleNamespace(get=lambda: SimpleNamespace(act_with_public_view=dispatch))
    env = SimpleNamespace(
        done=False,
        agent_selection=2,
        state=SimpleNamespace(pending_decision=role),
        observe=lambda actor: {"current_actor": actor},
        observe_structured=structured,
        action_mask=lambda actor: (True,),
    )
    session.env = env

    def apply(action: int, source: str, request: str, sequence: int) -> None:
        assert (action, source, request, sequence) == (0, "MODEL", "model-0", 0)
        env.agent_selection = 0

    session.apply = apply
    session.pump()
    assert observed == [2]


def test_candidate_recovery_uses_the_session_identity_and_saved_actions(
    tmp_path: Path, descriptor: dict[str, Any]
) -> None:
    provider = qualified.build_qualified_provider(tmp_path, descriptor)
    identifier = "human-" + "b" * 32
    saves = tmp_path / "candidate-games"
    env = PuertoRicoEnv()
    manifest = HumanSessionStore._manifest(identifier, 42, provider.identity(), env)
    directory = saves / identifier
    write_once(directory / "manifest.json", manifest)
    session = HumanSession(directory, manifest, provider, env)
    actor = env.agent_selection
    first = env.action_mask(actor).index(True)
    session.apply(first, "HUMAN" if actor == 0 else "MODEL", "synthetic", 0)

    reopened = HumanSessionStore(saves, provider).get(identifier)
    assert reopened.manifest["model_identity"] == provider.identity()
    assert reopened.chain == session.chain
    reopened.verify_complete_journal()
    with pytest.raises(SessionConflict):
        reopened.replay()
    assert provider._policy is None
    changed = qualified.build_qualified_provider(
        tmp_path, {**descriptor, "selection_sha256": "c" * 64}
    )
    with pytest.raises(ValueError, match="manifest identity differs"):
        HumanSessionStore(saves, changed).get(identifier)
