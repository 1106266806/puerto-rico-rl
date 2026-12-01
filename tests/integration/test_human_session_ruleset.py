"""Persist actual engine identity and guard historical human saves."""

from pathlib import Path

import pytest

from puerto_rico.core.actions import (
    Action,
    BuildBuilding,
    ChoosePlantation,
    ChooseRole,
    PassOptionalAction,
    UseHacienda,
)
from puerto_rico.core.enums import BuildingKind, DecisionKind, Role
from puerto_rico.rl.action_codec import MayorAllocationMicroState
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.server.human_session import HumanSession, HumanSessionStore
from puerto_rico.server.session_journal import write_once


class OfflineProvider:
    def identity(self) -> dict[str, str]:
        return {"model_id": "journal-only-test"}

    def get(self) -> None:
        raise AssertionError("historical recovery must use saved actions")


def legacy_session(tmp_path: Path) -> HumanSession:
    identifier = "human-" + "a" * 32
    provider = OfflineProvider()
    env = PuertoRicoEnv()
    manifest = HumanSessionStore._manifest(identifier, 42, provider.identity(), env)
    manifest["ruleset_version"] = "basic-4p-v1"
    directory = tmp_path / identifier
    write_once(directory / "manifest.json", manifest)
    return HumanSession(directory, manifest, provider, env)


def saved_files(directory: Path) -> dict[Path, tuple[bytes, int]]:
    return {
        path: (path.read_bytes(), path.stat().st_mtime_ns) for path in directory.rglob("*.json")
    }


def apply(session: HumanSession, action_id: int) -> None:
    source = "HUMAN" if session.env.agent_selection == 0 else "MODEL"
    session.apply(action_id, source, f"record-{session.sequence}", session.sequence)


def test_v1_or_indistinguishable_legacy_prefix_is_preserved(tmp_path: Path) -> None:
    session = legacy_session(tmp_path)
    # The initial Builder actions were legal under both engines.
    apply(session, session.env.codec.encode(ChooseRole(Role.BUILDER)))
    action_id = session.env.codec.encode(BuildBuilding(BuildingKind.HACIENDA))
    assert session.env.agent_selection == 0
    session.journal.prepare(session.decision_record(action_id, "HUMAN", "old-tail"))
    before = saved_files(session.directory)

    with pytest.raises(ValueError, match="legacy ruleset is unproven"):
        HumanSessionStore(tmp_path, session.provider).get(session.manifest["session_id"])

    assert saved_files(session.directory) == before


def reach_quarry_after_hacienda(session: HumanSession) -> int:
    """Use the actual engine to produce the v2-only legal-action mask."""
    env = session.env
    roles = {
        1: (Role.BUILDER, Role.MAYOR, Role.PROSPECTOR, Role.CRAFTSMAN),
        2: (Role.SETTLER, Role.CAPTAIN, Role.TRADER, Role.PROSPECTOR),
    }
    for _ in range(100):
        actor = env.agent_selection
        mask = env.action_mask(actor)
        assert env.state is not None and env.state.pending_decision is not None
        decision = env.state.pending_decision
        action: Action | None = None
        action_id = next(i for i, allowed in enumerate(mask) if allowed)
        if decision.kind is DecisionKind.CHOOSE_ROLE:
            action = ChooseRole(roles[decision.round_index][actor])
        elif decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS and actor == 0:
            action = BuildBuilding(BuildingKind.HACIENDA)
        elif decision.kind is DecisionKind.HACIENDA_OPTION and actor == 0:
            action = UseHacienda()
        elif decision.kind is DecisionKind.CHOOSE_PLANTATION_OR_QUARRY and actor == 0:
            assert decision.context["hacienda_used"] is True
            quarry = env.codec.encode(ChoosePlantation(take_quarry=True))
            assert mask[quarry]
            return quarry
        elif isinstance(env._micro, MayorAllocationMicroState) and actor == 0:
            micro = env._micro
            if micro.index == len(micro.targets):
                action_id = env.codec.mayor_confirm_id
            else:
                target = micro.targets[micro.index][0]
                amount = 1 if target.startswith("building:") else 0
                preferred = env.codec.mayor_set_base + micro.index * env.codec.mayor_value_range
                if mask[preferred + amount]:
                    action_id = preferred + amount
        else:
            pass_id = env.codec.encode(PassOptionalAction())
            if mask[pass_id]:
                action_id = pass_id
        apply(session, env.codec.encode(action) if action is not None else action_id)
    raise AssertionError("v2 Hacienda choice not reached")


def test_committed_v2_witness_permits_recovery_without_relabeling(tmp_path: Path) -> None:
    session = legacy_session(tmp_path)
    quarry = reach_quarry_after_hacienda(session)
    witness = session.decision_record(quarry, "HUMAN", "quarry-after-hacienda")
    session.journal.prepare(witness)
    before = saved_files(session.directory)
    store = HumanSessionStore(tmp_path, session.provider)

    with pytest.raises(ValueError, match="legacy ruleset is unproven"):
        store.get(session.manifest["session_id"])
    assert saved_files(session.directory) == before

    result = session.execute(witness)
    session.journal.commit(witness, result)
    session.accept(witness, result)
    # A later incomplete intent can now be completed through ordinary recovery.
    actor = session.env.agent_selection
    action = next(i for i, flag in enumerate(session.env.action_mask(actor)) if flag)
    tail = session.decision_record(action, "HUMAN" if actor == 0 else "MODEL", "new-tail")
    session.journal.prepare(tail)
    before = saved_files(session.directory)

    restored = store.get(session.manifest["session_id"])
    assert restored.env.ruleset_version == "basic-4p-v2"
    assert restored.manifest["ruleset_version"] == "basic-4p-v1"
    assert restored.sequence == session.sequence + 1
    assert restored.journal.path(tail["sequence"], "commit").is_file()
    assert {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in before} == before

    reopened = HumanSessionStore(tmp_path, session.provider).get(restored.manifest["session_id"])
    assert reopened.fingerprint() == restored.fingerprint()
    assert reopened.sequence == restored.sequence
