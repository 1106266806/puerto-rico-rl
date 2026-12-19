"""Versioned local-table sessions with durable cursors and replay branches."""

from __future__ import annotations

import re
import secrets
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from threading import RLock
from typing import Any, Never, cast
from uuid import NAMESPACE_URL, uuid4, uuid5

from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.enums import Role
from puerto_rico.core.events import VictoryPointsEarned, event_to_dict
from puerto_rico.core.model import GameConfig
from puerto_rico.core.replay import action_to_dict, state_hash
from puerto_rico.core.visibility import serialize_view
from puerto_rico.rl.action_codec import MayorAllocationMicroState, StorageMicroState
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.server.battle_allocation import (
    allocation_metadata,
    compile_allocation,
    play_allocation,
)
from puerto_rico.server.battle_display import trading_house_effects
from puerto_rico.server.human_session import (
    BUILDING_NAMES,
    GOOD_NAMES,
    action_label,
    target_label,
)
from puerto_rico.server.session_journal import (
    SessionConflict,
    SessionJournal,
    canonical,
    digest,
    json_value,
    read_verified,
    write_once,
)

PROTOCOL = "local_table_session_v3"
ACTION_KINDS = frozenset({"ACTION", "ALLOCATION"})
ROOT = Path(__file__).resolve().parents[3]
REQUEST_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,80}")
GAME_PATTERN = re.compile(r"battle-[0-9a-f]{32}")


class SessionRulesetMismatch(ValueError):
    """A verified save belongs to a different edition of the rules."""


class OperationRejected(SessionConflict):
    """A rejected request has a durable final rejection receipt."""

    def __init__(self, request_id: str, reason: str) -> None:
        super().__init__(reason)
        self.request_id = request_id


def environment_fingerprint(env: PuertoRicoEnv) -> str:
    """Cover adapter state and Wharf usage omitted by the legacy replay hash."""
    assert env.state is not None
    return digest(
        {
            "state": state_hash(env.state),
            "config": asdict(env.state.config),
            "used_wharf": [p.used_wharf_this_captain_phase for p in env.state.players],
            "micro": asdict(env._micro) if env._micro else None,
            "terminated": env.terminated,
            "truncated": env.truncated,
        }
    )


def _decision_kind(env: PuertoRicoEnv) -> str | None:
    assert env.state is not None
    decision = env.state.pending_decision
    return decision.kind.value if decision is not None else None


def _apply_correction(env: PuertoRicoEnv, patch: dict[str, Any]) -> PuertoRicoEnv:
    from puerto_rico.server.corrections import apply_correction

    return apply_correction(env, patch)


def _board(env: PuertoRicoEnv) -> dict[str, Any]:
    from puerto_rico.server.corrections import public_correction_board

    return public_correction_board(env)


def _diff(before: Any, after: Any, path: str = "") -> list[dict[str, Any]]:
    if canonical(before) == canonical(after):
        return []
    if isinstance(before, dict) and isinstance(after, dict) and before.keys() == after.keys():
        return [
            change for key in before for change in _diff(before[key], after[key], f"{path}/{key}")
        ]
    if isinstance(before, list) and isinstance(after, list) and len(before) == len(after):
        return [
            change
            for i, value in enumerate(before)
            for change in _diff(value, after[i], f"{path}/{i}")
        ]
    return [{"path": path or "/", "before": before, "after": after}]


class BattleSession:
    """One branch; all commits share a stable store-owned lock."""

    def __init__(
        self,
        store: BattleSessionStore,
        directory: Path,
        manifest: dict[str, Any],
        provider: Any,
        lock: Any,
    ) -> None:
        self.store, self.directory, self.manifest = store, directory, manifest
        self.provider, self.lock = provider, lock
        self.journal = SessionJournal(directory / "journal")
        self._market_sizes: dict[int, int] = {}
        self.env = self._base_environment()
        self.sequence = 0
        self.journal_sequence = 0
        self.revision = 0
        self.paused = bool(manifest["initial_paused"])
        self.chain = digest(manifest)
        self.requests: dict[str, dict[str, Any]] = {}
        self.records: list[dict[str, Any]] = []
        self.results: list[dict[str, Any]] = []
        self.recovery_required = False
        self.inflight: str | None = None

    def _base_environment(self) -> PuertoRicoEnv:
        env = PuertoRicoEnv(GameConfig(player_names=tuple(self.manifest["seat_names"])))
        env.reset(seed=self.manifest["seed"])
        assert env.state is not None
        self.market_reveals = Counter(tile.value for tile in env.state.face_up_plantations)
        for step in self.manifest["origin_steps"]:
            assert env.state is not None
            previous_role = env.state.current_role
            if environment_fingerprint(env) != step["before"]:
                raise ValueError("branch origin before fingerprint differs")
            if step["kind"] == "ACTION":
                env.step(step["action_id"])
            elif step["kind"] == "ALLOCATION":
                play_allocation(env, step["internal_action_ids"])
            elif step["kind"] == "CORRECTION":
                assert env.state is not None
                visible_before = len(env.state.face_up_plantations)
                env = _apply_correction(env, step["patch"])
                assert env.state is not None
                visible_after = len(env.state.face_up_plantations)
                if visible_before != visible_after:
                    self._market_sizes[env.state.event_sequence] = visible_after
            else:
                raise ValueError("unsupported origin step")
            if step["kind"] == "ACTION":
                self._record_refill(env, previous_role)
            if environment_fingerprint(env) != step["after"]:
                raise ValueError("branch origin after fingerprint differs")
        if environment_fingerprint(env) != self.manifest["base_fingerprint"]:
            raise ValueError("branch base identity differs")
        if self.manifest["parent"] is not None:
            evidence = read_verified(self.directory / "parent_evidence.json")
            if digest(evidence) != self.manifest["parent"]["evidence_sha256"]:
                raise ValueError("branch ancestry evidence differs")
        return env

    @property
    def identifier(self) -> str:
        return str(self.manifest["session_id"])

    def fingerprint(self) -> str:
        return environment_fingerprint(self.env)

    def verify_head(self) -> None:
        try:
            if canonical(read_verified(self.directory / "manifest.json")) != canonical(
                self.manifest
            ):
                raise ValueError("session manifest changed")
            if self.journal_sequence:
                saved = read_verified(self.journal.path(self.journal_sequence - 1, "commit"))
                if digest(saved) != self.chain:
                    raise ValueError("session committed head changed")
        except (ValueError, OSError):
            self.recovery_required = True
            raise

    def verify_complete_journal(self) -> None:
        """Verify disk evidence before freezing it into a child branch or export."""
        self.verify_head()
        if self.journal.sequences() != list(range(self.journal_sequence)):
            raise ValueError("session journal cursor differs")
        chain = digest(self.manifest)
        for index, (record, result) in enumerate(zip(self.records, self.results, strict=True)):
            saved_record = read_verified(self.journal.path(index, "intent"))
            saved_commit = read_verified(self.journal.path(index, "commit"))
            expected_commit = {"intent_sha256": digest(record), "result": result}
            if (
                canonical(saved_record) != canonical(record)
                or canonical(saved_commit) != canonical(expected_commit)
                or record["previous_commit"] != chain
            ):
                raise ValueError("session journal evidence differs")
            chain = digest(saved_commit)
        if chain != self.chain:
            raise ValueError("session journal head differs")

    def _envelope(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        request_id = payload.get("request_id")
        if not isinstance(request_id, str) or REQUEST_PATTERN.fullmatch(request_id) is None:
            raise ValueError("invalid request identifier")
        return {"kind": kind, "payload": json_value(payload)}

    def _previous(self, envelope: dict[str, Any]) -> dict[str, Any] | None:
        request_id = envelope["payload"]["request_id"]
        previous = self.requests.get(request_id)
        if previous is not None:
            if canonical(previous["request"]) != canonical(envelope):
                raise SessionConflict("同一请求编号的内容不同")
            return cast(dict[str, Any], previous["result"])
        path = self.directory / "rejections" / f"{request_id}.json"
        if path.exists():
            rejection = read_verified(path)
            if canonical(rejection["request"]) != canonical(envelope):
                raise SessionConflict("同一请求编号的内容不同")
            raise OperationRejected(request_id, rejection["reason"])
        return None

    def _reject(self, envelope: dict[str, Any], reason: str) -> Never:
        request_id = envelope["payload"]["request_id"]
        write_once(
            self.directory / "rejections" / f"{request_id}.json",
            {"request": envelope, "reason": reason, "status": "REJECTED"},
        )
        raise OperationRejected(request_id, reason)

    def _check_cursor(self, payload: dict[str, Any]) -> None:
        if self.recovery_required:
            raise SessionConflict("保存尚未核验，请重新读取对局恢复")
        self.verify_head()
        expected = {
            "branch_id": self.manifest["branch_id"],
            "revision": self.revision,
            "decision_seq": self.sequence,
        }
        if any(payload.get(key) != value for key, value in expected.items()):
            raise SessionConflict("局面或分支已经变化，请重新读取")

    def _commit(self, envelope: dict[str, Any]) -> dict[str, Any]:
        record = {
            "sequence": self.journal_sequence,
            "request": envelope,
            "previous_commit": self.chain,
            "before": self.fingerprint(),
            "revision_before": self.revision,
            "decision_seq_before": self.sequence,
        }
        try:
            self.journal.prepare(record)
            result = self.execute(record)
            self.journal.commit(record, result)
            self.accept(record, result)

        except Exception:
            self.recovery_required = True
            raise
        return result

    def _record_refill(self, env: PuertoRicoEnv, previous_role: Role | None) -> None:
        """Count only newly displayed market tiles, including refills during recovery."""
        assert env.state is not None
        if previous_role == Role.SETTLER and env.state.current_role != Role.SETTLER:
            self.market_reveals.update(tile.value for tile in env.state.face_up_plantations)

    def execute(self, record: dict[str, Any]) -> dict[str, Any]:
        request = record["request"]
        kind, payload = request["kind"], request["payload"]
        result: dict[str, Any] = {"semantic_complete": False}
        if kind in ACTION_KINDS:
            assert self.env.state is not None
            event_start = len(self.env.state.events)
            trading_before = [good.value for good in self.env.state.trading_house]
            active = self.env._micro
            allocation_labels = (
                {target: target_label(target, self.env) for target, _ in active.targets}
                if isinstance(active, MayorAllocationMicroState)
                else {}
            )
            group_start = self.sequence - active.index if active is not None else self.sequence
            round_index = self.env.state.round_index
            phase = self.env.state.phase.value
            role = self.env.state.current_role.value if self.env.state.current_role else None
            if kind == "ALLOCATION":
                info = play_allocation(self.env, payload["internal_action_ids"])
                if environment_fingerprint(self.env) != payload["validated_after"]:
                    raise ValueError("市长整单执行结果与候选验证不同")
            else:
                previous_role = self.env.state.current_role
                _, _, _, _, info = self.env.step(payload["action_id"])
                self._record_refill(self.env, previous_role)
            self.sequence += 1
            semantic_action = None
            if not info["micro_step"]:
                assert self.env._last_action is not None
                semantic_action = action_to_dict(self.env._last_action)
            public_events = [event_to_dict(e) for e in self.env.state.events[event_start:]]
            result.update(
                {
                    "semantic_action": semantic_action,
                    "public_events": public_events,
                    "micro_step": info["micro_step"],
                    "semantic_complete": not info["micro_step"],
                    "action_group_start_seq": group_start,
                    "round": round_index,
                    "phase": phase,
                    "role": role,
                    "display_effects": trading_house_effects(
                        trading_before,
                        [good.value for good in self.env.state.trading_house],
                        public_events,
                    ),
                    "allocation_details": [
                        {"target_id": target, "label": allocation_labels[target], "amount": amount}
                        for target, amount in semantic_action["placements"]
                    ]
                    if semantic_action is not None
                    and semantic_action["action_type"] == "submit_colonist_allocation"
                    else [],
                }
            )
        elif kind in {"PAUSE", "RESUME"}:
            self.paused = kind == "PAUSE"
            self.revision += 1
            self.inflight = None
        elif kind == "FORK":
            spec = payload["child_spec"]
            child_directory = self.store.root / payload["child_game_id"]
            write_once(child_directory / "parent_evidence.json", spec["evidence"])
            write_once(child_directory / "manifest.json", spec["manifest"])
            self.revision += 1
            self.inflight = None
            result["child_game_id"] = payload["child_game_id"]
        elif kind != "ANNOTATION":
            raise ValueError("unknown journal operation")
        result.update(
            {
                "after": self.fingerprint(),
                "revision": self.revision,
                "decision_seq": self.sequence,
                "paused": self.paused,
                "terminal": self.env.done,
            }
        )
        return cast(dict[str, Any], json_value(result))

    def accept(self, record: dict[str, Any], result: dict[str, Any]) -> None:
        self.chain = digest({"intent_sha256": digest(record), "result": result})
        envelope = record["request"]
        network = envelope["payload"].get("network_request", envelope)
        self.requests[network["payload"]["request_id"]] = {"request": network, "result": result}
        self.records.append(record)
        self.results.append(result)
        self.journal_sequence += 1
        if self.env.done:
            write_once(
                self.directory / f"terminal-{self.journal_sequence:08d}.json",
                {
                    "chain": self.chain,
                    "manifest_sha256": digest(self.manifest),
                    "state_fingerprint": self.fingerprint(),
                    "final_scores": {str(k): v for k, v in self.env.final_scores.items()},
                    "ranking_groups": self.env.ranking_groups,
                },
            )

    def recover(self) -> None:
        sequences = self.journal.sequences()
        for index in sequences:
            record = read_verified(self.journal.path(index, "intent"))
            if (
                record["sequence"] != self.journal_sequence
                or record["previous_commit"] != self.chain
                or record["before"] != self.fingerprint()
                or record["revision_before"] != self.revision
                or record["decision_seq_before"] != self.sequence
            ):
                raise ValueError("session recovery cursor differs")
            request_id = record["request"]["payload"]["request_id"]
            if request_id in self.requests:
                raise ValueError("duplicate committed request identifier")
            result = self.execute(record)
            commit_path = self.journal.path(index, "commit")
            if commit_path.exists():
                actual = read_verified(commit_path)
                if canonical(actual) != canonical(
                    {"intent_sha256": digest(record), "result": result}
                ):
                    raise ValueError("session committed result differs")
            else:
                if index != sequences[-1]:
                    raise ValueError("uncommitted journal gap")
                self.journal.commit(record, result)
            self.accept(record, result)

    def mutate(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            envelope = self._envelope(kind, payload)
            previous = self._previous(envelope)
            if previous is not None:
                return previous
            try:
                self._check_cursor(payload)
                if kind == "ANNOTATION":
                    target = payload["target_seq"]
                    if not any(
                        r["decision_seq_before"] == target and r["request"]["kind"] in ACTION_KINDS
                        for r in self.records
                    ):
                        raise ValueError("批注须对应已提交动作")
                elif kind not in {"PAUSE", "RESUME"}:
                    raise ValueError("unsupported mutation")
            except (ValueError, SessionConflict) as exc:
                self._reject(envelope, str(exc))
            return self._commit(envelope)

    def _check_action(self, payload: dict[str, Any], human: bool) -> None:
        if self.paused or self.env.done:
            raise SessionConflict("对局暂停或已经终局")
        actor = self.env.agent_selection
        source = "HUMAN" if human else "MODEL"
        if payload["actor"] != actor or self.manifest["seat_sources"][actor] != source:
            raise SessionConflict("不是该座位的行动")
        action_id = payload["action_id"]
        mask = self.env.action_mask(actor)
        if type(action_id) is not int or action_id not in range(len(mask)) or not mask[action_id]:
            raise ValueError("非法动作")

    def advance(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Infer outside the lock; a durable pause invalidates the captured revision."""
        envelope = self._envelope("ADVANCE", payload)
        with self.lock:
            previous = self._previous(envelope)
            if previous is not None:
                return previous
            # A concurrent retry must remain unresolved while its first inference runs.
            # Giving it a final rejection could contradict the first call's later commit.
            if self.inflight is not None:
                raise SessionConflict("该分支已有AI推理请求，请稍后核验回执")
            try:
                self._check_cursor(payload)
                if self.paused or self.env.done:
                    raise SessionConflict("对局暂停或已经终局")
                actor = self.env.agent_selection
                if self.manifest["seat_sources"][actor] != "MODEL":
                    raise SessionConflict("当前应由真人行动")
                observation = {key: value.copy() for key, value in self.env.observe(actor).items()}
                mask = self.env.action_mask(actor)
                decision_input: dict[str, Any] = observation
                if self.manifest["model_identity"]["model_id"] == "C10":
                    from puerto_rico.server.battle_c10_frame import make_packet

                    decision_input = make_packet(self.env, mask, self._market_sizes)
                before = self.fingerprint()
                token = uuid4().hex
                self.inflight = token
            except (ValueError, SessionConflict) as exc:
                self._reject(envelope, str(exc))
        try:
            action_id = self.provider.act(decision_input, mask)
        except Exception:
            with self.lock:
                if self.inflight == token:
                    self.inflight = None
            raise
        with self.lock:
            if self.inflight == token:
                self.inflight = None
            try:
                self._check_cursor(payload)
                if self.paused or self.fingerprint() != before:
                    raise SessionConflict("推理期间局面已变化，结果已作废")
                if type(action_id) is not int:
                    raise ValueError("模型必须返回整数动作")
                action_payload = {
                    **payload,
                    "actor": actor,
                    "action_id": action_id,
                    "source": "MODEL",
                    "submitter": "SYSTEM",
                    "observation": observation,
                    "legal_action_ids": [i for i, yes in enumerate(mask) if yes],
                    "model_identity": self.manifest["model_identity"],
                    "decision_kind": _decision_kind(self.env),
                    "network_request": envelope,
                }
                self._check_action(action_payload, human=False)
                action_payload["label"] = action_label(self.env, action_id)
            except (ValueError, SessionConflict) as exc:
                self._reject(envelope, str(exc))
            return self._commit(self._envelope("ACTION", action_payload))

    def human_action(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            envelope = self._envelope("HUMAN_ACTION", payload)
            previous = self._previous(envelope)
            if previous is not None:
                return previous
            try:
                self._check_cursor(payload)
                self._check_action(payload, human=True)
                if _decision_kind(self.env) == "colonist_allocation":
                    raise SessionConflict("新版市长须编辑完整方案后一次提交")
            except (ValueError, SessionConflict) as exc:
                self._reject(envelope, str(exc))
            actor = self.env.agent_selection
            expanded = {
                **payload,
                "source": "HUMAN",
                "observation": self.env.observe(actor),
                "legal_action_ids": [i for i, yes in enumerate(self.env.action_mask(actor)) if yes],
                "model_identity": None,
                "label": action_label(self.env, payload["action_id"]),
                "decision_kind": _decision_kind(self.env),
                "network_request": envelope,
            }
            return self._commit(self._envelope("ACTION", expanded))

    def human_allocation(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Validate one complete Mayor form before creating one durable transaction."""
        with self.lock:
            envelope = self._envelope("HUMAN_ALLOCATION", payload)
            previous = self._previous(envelope)
            if previous is not None:
                return previous
            try:
                self._check_cursor(payload)
                if self.paused or self.env.done:
                    raise SessionConflict("对局暂停或已经终局")
                actor = self.env.agent_selection
                if payload["actor"] != actor or self.manifest["seat_sources"][actor] != "HUMAN":
                    raise SessionConflict("不是该真人座位的行动")
                normalized, action_ids, candidate = compile_allocation(
                    self.env, payload["placements"]
                )
            except (ValueError, SessionConflict) as exc:
                self._reject(envelope, str(exc))
            assert candidate._last_action is not None
            expanded = {
                **payload,
                "placements": normalized,
                "internal_action_ids": action_ids,
                "source": "HUMAN",
                "model_identity": None,
                "observation": self.env.observe(actor),
                "semantic_action": action_to_dict(candidate._last_action),
                "entry_mode": "ATOMIC_FORM_COMPILED_MICRO",
                "label": f"分配殖民者：共{sum(p['amount'] for p in normalized)}人",
                "decision_kind": _decision_kind(self.env),
                "network_request": envelope,
                "validated_after": environment_fingerprint(candidate),
            }
            return self._commit(self._envelope("ALLOCATION", expanded))

    def receipt(self, request_id: str) -> dict[str, Any]:
        with self.lock:
            if REQUEST_PATTERN.fullmatch(request_id) is None:
                raise ValueError("invalid request identifier")
            previous = self.requests.get(request_id)
            if previous is not None:
                result = previous["result"]
                target = (
                    self.store.get(result["child_game_id"]) if "child_game_id" in result else self
                )
                return {
                    "status": "COMMITTED",
                    "receipt": self.receipt_value(request_id),
                    "snapshot": target.view(),
                }
            path = self.directory / "rejections" / f"{request_id}.json"
            if path.exists():
                saved = read_verified(path)
                return {
                    "status": "REJECTED",
                    "request_id": request_id,
                    "reason": saved["reason"],
                    "terminal": True,
                }
            return {"status": "NOT_FOUND", "request_id": request_id}

    def receipt_value(self, request_id: str) -> dict[str, Any]:
        saved = self.requests[request_id]
        return {
            "request_id": request_id,
            "kind": saved["request"]["kind"],
            "committed": True,
            **saved["result"],
        }

    def annotations(self) -> list[dict[str, Any]]:
        return [
            r["request"]["payload"] for r in self.records if r["request"]["kind"] == "ANNOTATION"
        ]

    def view(self) -> dict[str, Any]:
        with self.lock:
            assert self.env.state is not None
            state = self.env.state
            visible = serialize_view(state, 0)
            visible["initial_governor"] = state.initial_governor
            # The tabletop derives opponents' scores from the complete public ledger,
            # not the last 80 events or the local referee's OPEN_VP fields.
            public_chips = {player.seat: 0 for player in state.players}
            for event in state.events:
                if isinstance(event, VictoryPointsEarned):
                    public_chips[event.player] += event.amount
            visible["public_chips"] = public_chips
            visible["market_reveals"] = dict(self.market_reveals)
            visible["draw_count"] = len(state.plantation_deck)
            visible["discard_count"] = len(state.plantation_discard)
            visible["information_mode"] = "OPEN_VP"
            visible["events"] = visible["events"][-80:]
            for player in visible["players"]:
                original = state.players[player["seat"]]
                player["secret_vp"] = original.secret_vp
                player["secret_vp_hidden"] = False
                player["building_vp"] = sum(BUILDING_CATALOG[b.kind].vp for b in original.buildings)
            visible["building_supply"] = [
                {
                    "kind": kind.value,
                    "name": BUILDING_NAMES.get(kind.value, spec.name),
                    "count": state.building_supply[kind],
                    "cost": spec.cost,
                    "vp": spec.vp,
                    "capacity": spec.colonist_slots,
                    "city_spaces": spec.city_spaces,
                }
                for kind, spec in BUILDING_CATALOG.items()
            ]
            actor = None if self.env.done else self.env.agent_selection
            human_turn = actor is not None and self.manifest["seat_sources"][actor] == "HUMAN"
            actions, micro, allocation = [], None, None
            if human_turn and _decision_kind(self.env) == "colonist_allocation":
                allocation = allocation_metadata(self.env)
                allocation["allocation_key"] = digest(
                    {
                        "game_id": self.identifier,
                        "branch_id": self.manifest["branch_id"],
                        "decision_seq": self.sequence,
                        "allocation": allocation,
                    }
                )
                allocation["can_submit"] = not self.paused
                allocation["decision_key"] = digest(
                    {
                        "game_id": self.identifier,
                        "branch_id": self.manifest["branch_id"],
                        "revision": self.revision,
                        "decision_seq": self.sequence,
                        "allocation": allocation,
                    }
                )
            if human_turn and not self.paused:
                if allocation is None:
                    actions = [
                        {"action_id": i, "label": action_label(self.env, i)}
                        for i, allowed in enumerate(self.env.action_mask(actor))
                        if allowed
                    ]
                active = self.env._micro
                if isinstance(active, StorageMicroState):
                    micro = {
                        "kind": "storage",
                        "values": active.values[:],
                        "index": active.index,
                        "goods": [GOOD_NAMES[g.value] for g in active.goods],
                        "current": list(active.current),
                    }
            last_actions, last_completed, last_trading = self.last_actions()
            return {
                "game_id": self.identifier,
                "protocol": PROTOCOL,
                "ruleset_version": self.env.ruleset_version,
                "branch_id": self.manifest["branch_id"],
                "revision": self.revision,
                "decision_seq": self.sequence,
                "journal_revision": self.journal_sequence,
                "mode": self.manifest["mode"],
                "seat_sources": self.manifest["seat_sources"],
                "seat_names": self.manifest["seat_names"],
                "model": self.manifest["model_identity"],
                "display_mode": "OPEN_VP",
                "paused": self.paused,
                "actor": actor,
                "actions": actions,
                "micro": micro,
                "allocation": allocation,
                "last_actions": last_actions,
                "last_completed_action": last_completed,
                "last_trading_action": last_trading,
                "display_effects": last_trading["display_effects"] if last_trading else [],
                "bot_pending": actor is not None and not human_turn and not self.paused,
                "view": visible,
                "annotations": self.annotations(),
                "human_decisions": [
                    self._history_record(r)
                    for r in self.records
                    if r["request"]["kind"] in ACTION_KINDS
                    and r["request"]["payload"]["source"] == "HUMAN"
                ],
                "parent": self.manifest["parent"],
                "training_consumed": False,
                "evaluation_eligible": False,
                "data_labels": self.manifest["data_labels"],
                "execution_identity": {
                    key: self.manifest["execution_identity"][key]
                    for key in ("contract", "source_sha256")
                    if key in self.manifest["execution_identity"]
                },
            }

    def _completed_record(
        self,
        record: dict[str, Any],
        result: dict[str, Any],
    ) -> dict[str, Any] | None:
        if record["request"]["kind"] not in ACTION_KINDS or not result.get("semantic_complete"):
            return None
        payload = record["request"]["payload"]
        label = payload["label"]
        semantic = result["semantic_action"]
        if semantic["action_type"] == "submit_colonist_allocation":
            label = f"完成殖民者分配：共{sum(p[1] for p in semantic['placements'])}人"
        elif semantic["action_type"] == "submit_storage_plan":
            label = f"完成仓储：保留{sum(p[1] for p in semantic['goods_by_type'])}桶"
        return {
            "game_id": self.identifier,
            "branch_id": self.manifest["branch_id"],
            "actor": payload["actor"],
            "source": payload["source"],
            "submitter": payload["submitter"],
            "sequence": record["decision_seq_before"],
            "group_start_seq": result["action_group_start_seq"],
            "label": label,
            "round": result["round"],
            "phase": result["phase"],
            "role": result["role"],
            "semantic_action": semantic,
            "public_events": result["public_events"],
            "display_effects": result["display_effects"],
            "allocation_details": result["allocation_details"],
        }

    def last_actions(
        self,
    ) -> tuple[list[dict[str, Any] | None], dict[str, Any] | None, dict[str, Any] | None]:
        """Recover the last completed action per seat without displaying draft micro steps."""
        per_seat: list[dict[str, Any] | None] = [None] * 4
        latest: dict[str, Any] | None = None
        last_trading: dict[str, Any] | None = None
        for step in self.manifest["origin_steps"]:
            if step.get("completed_action") is not None:
                latest = step["completed_action"]
                per_seat[latest["actor"]] = latest
                if any(effect["kind"] == "TRADING_HOUSE" for effect in latest["display_effects"]):
                    last_trading = latest
        for record, result in zip(self.records, self.results, strict=True):
            summary = self._completed_record(record, result)
            if summary is not None:
                latest = summary
                per_seat[summary["actor"]] = summary
                if any(effect["kind"] == "TRADING_HOUSE" for effect in summary["display_effects"]):
                    last_trading = summary
        return per_seat, latest, last_trading

    def _history_record(self, record: dict[str, Any]) -> dict[str, Any]:
        payload = record["request"]["payload"]
        return {
            "sequence": record["decision_seq_before"],
            "actor": payload["actor"],
            "source": payload["source"],
            "submitter": payload["submitter"],
            "label": payload["label"],
            "decision_kind": payload["decision_kind"],
            "editable": payload["decision_kind"] == "choose_role",
        }

    def history(self) -> dict[str, Any]:
        with self.lock:
            history = [
                self._history_record(r)
                for r in self.records
                if r["request"]["kind"] in ACTION_KINDS
            ]
            checkpoints = [
                {
                    "sequence": item["sequence"],
                    "decision_kind": item["decision_kind"],
                    "editable": item["editable"],
                    "label": item["label"],
                }
                for item in history
            ]
            checkpoints.append(
                {
                    "sequence": self.sequence,
                    "decision_kind": _decision_kind(self.env),
                    "editable": _decision_kind(self.env) == "choose_role",
                    "label": "当前局面",
                }
            )
            return {"history": history, "checkpoints": checkpoints}

    def checkpoint(self, requested: int) -> tuple[PuertoRicoEnv, int, list[dict[str, Any]]]:
        if type(requested) is not int or requested not in range(self.sequence + 1):
            raise ValueError("检查点超出当前分支历史")
        env = self._base_environment()
        steps: list[dict[str, Any]] = []
        action_records = [r for r in self.records if r["request"]["kind"] in ACTION_KINDS]
        for record in action_records[:requested]:
            payload = record["request"]["payload"]
            before = environment_fingerprint(env)
            kind = record["request"]["kind"]
            step: dict[str, Any] = {"kind": kind, "before": before}
            if kind == "ALLOCATION":
                play_allocation(env, payload["internal_action_ids"])
                step["internal_action_ids"] = payload["internal_action_ids"]
                step["placements"] = payload["placements"]
            else:
                env.step(payload["action_id"])
                step["action_id"] = payload["action_id"]
            step["after"] = environment_fingerprint(env)
            result = self.results[record["sequence"]]
            step["completed_action"] = self._completed_record(record, result)
            steps.append(step)
        active = env._micro
        if active is not None and active.index > 0:
            return self.checkpoint(requested - active.index)
        return env, requested, steps

    def correction_board(self, requested: int | None = None) -> dict[str, Any]:
        with self.lock:
            requested = self.sequence if requested is None else requested
            env, actual, _ = self.checkpoint(requested)
            return {
                "checkpoint_seq": actual,
                "requested_checkpoint_seq": requested,
                "rewound_micro_group": actual != requested,
                "editable": _decision_kind(env) == "choose_role",
                "board": _board(env),
            }

    def preview(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            self._check_cursor(payload)
            if self.manifest["mode"] != "H3_A1":
                raise SessionConflict("裁判修订仅支持三真人加一AI模式")
            if not self.paused:
                raise SessionConflict("请先暂停再修订或回退")
            env, actual, _ = self.checkpoint(payload["checkpoint_seq"])
            corrected = _apply_correction(env, payload["patch"])
            before, after = _board(env), _board(corrected)
            return {
                "checkpoint_seq": actual,
                "requested_checkpoint_seq": payload["checkpoint_seq"],
                "rewound_micro_group": actual != payload["checkpoint_seq"],
                "board_before": before,
                "board_after": after,
                "changes": _diff(before, after),
                "editable": _decision_kind(env) == "choose_role",
                "next_actor": None if corrected.done else corrected.agent_selection,
            }

    def fork(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            envelope = self._envelope("FORK_REQUEST", payload)
            previous = self._previous(envelope)
            if previous is not None:
                return previous
            try:
                self.verify_complete_journal()
                self.preview(payload)
                env, actual, steps = self.checkpoint(payload["checkpoint_seq"])
                before = environment_fingerprint(env)
                corrected = _apply_correction(env, payload["patch"])
            except (ValueError, SessionConflict) as exc:
                self._reject(envelope, str(exc))
            child_id = (
                f"battle-{uuid5(NAMESPACE_URL, self.identifier + ':' + payload['request_id']).hex}"
            )
            inherited_steps = self.manifest["origin_steps"] + steps
            inherited_steps.append(
                {
                    "kind": "CORRECTION",
                    "patch": payload["patch"],
                    "before": before,
                    "after": environment_fingerprint(corrected),
                }
            )
            parent_records = list(self.records)
            evidence = {
                "manifest": self.manifest,
                "records": parent_records,
                "commits": [
                    read_verified(self.journal.path(r["sequence"], "commit"))
                    for r in parent_records
                ],
                "head_at_fork": self.chain,
            }
            parent = {
                "game_id": self.identifier,
                "branch_id": self.manifest["branch_id"],
                "checkpoint_seq": actual,
                "requested_checkpoint_seq": payload["checkpoint_seq"],
                "head_at_fork": self.chain,
                "manifest_sha256": digest(self.manifest),
                "evidence_sha256": digest(evidence),
                "reason": payload["reason"],
                "submitter": payload["submitter"],
                "validator_version": "local-correction-v1",
            }
            manifest = {
                **self.manifest,
                "session_id": child_id,
                "branch_id": uuid5(NAMESPACE_URL, child_id).hex,
                "parent": parent,
                "origin_steps": inherited_steps,
                "base_fingerprint": environment_fingerprint(corrected),
                "initial_paused": True,
                "purpose": "CORRECTED_LOCAL_PLAY",
                "data_labels": list(dict.fromkeys(self.manifest["data_labels"] + ["CORRECTED"])),
            }
            expanded = {
                **payload,
                "child_game_id": child_id,
                "network_request": envelope,
                "child_spec": {"manifest": manifest, "evidence": evidence},
            }
            return self._commit(self._envelope("FORK", expanded))

    def export(self) -> dict[str, Any]:
        with self.lock:
            self.verify_complete_journal()
            verified = BattleSession(
                self.store, self.directory, self.manifest, self.provider, self.lock
            )
            verified.recover()
            if verified.chain != self.chain or verified.fingerprint() != self.fingerprint():
                raise ValueError("export replay integrity differs")
            public_manifest = {
                key: value
                for key, value in self.manifest.items()
                if key not in {"seed", "origin_steps", "base_fingerprint"}
            }
            public_manifest["execution_identity"] = {
                key: value
                for key, value in self.manifest["execution_identity"].items()
                if key in {"contract", "source_sha256"}
            }
            public_records = [
                {
                    "kind": r["request"]["kind"],
                    "sequence": r["decision_seq_before"],
                    "payload": {
                        k: v
                        for k, v in r["request"]["payload"].items()
                        if k not in {"network_request", "child_spec"}
                    },
                    "result": result,
                }
                for r, result in zip(self.records, self.results, strict=True)
            ]
            terminal = (
                {"final_scores": self.env.final_scores, "ranking_groups": self.env.ranking_groups}
                if self.env.done
                else None
            )
            return {
                "protocol": "local_table_export_v3",
                "manifest": public_manifest,
                "records": public_records,
                "annotations": self.annotations(),
                "terminal": terminal,
                "state_fingerprint": self.fingerprint(),
                "origin_steps": self.manifest["origin_steps"],
                "training_consumed": False,
                "evaluation_eligible": False,
                "reconstruction_material": "server_owned_session_directory",
            }

    def events(self, after_seq: int = -1, limit: int = 500) -> dict[str, Any]:
        with self.lock:
            assert self.env.state is not None
            remaining = [
                event_to_dict(event)
                for event in self.env.state.events
                if event.sequence > after_seq
            ]
            selected = remaining[:limit]
            return {
                "events": selected,
                "next_seq": selected[-1]["sequence"] if selected else after_seq,
                "has_more": len(remaining) > len(selected),
                "branch_id": self.manifest["branch_id"],
                "journal_revision": self.journal_sequence,
            }


class BattleSessionStore:
    """Single-process local service store isolated from training and legacy H1 data."""

    def __init__(
        self,
        root: Path | None = None,
        registry: Any = None,
        *,
        test_mode: bool = False,
        execution_identity: dict[str, Any] | None = None,
    ) -> None:
        self.root = root or ROOT / "runs/local_battle_ux"
        self.registry = registry
        self.test_mode = test_mode
        if execution_identity is None:
            if test_mode:
                execution_identity = {"kind": "TEST", "source_sha256": "TEST_ONLY"}
            else:
                from puerto_rico.server.battle_execution import (
                    execution_identity as current_identity,
                )

                execution_identity = current_identity()
        self.execution_identity = json_value(execution_identity)
        self.sessions: dict[str, BattleSession] = {}
        self.locks: dict[str, Any] = {}
        self.lock = RLock()
        self.creation_lock = RLock()

    def get_registry(self) -> Any:
        if self.registry is None:
            from puerto_rico.server.model_registry import ModelRegistry

            self.registry = ModelRegistry()
        return self.registry

    def list_models(self) -> list[dict[str, Any]]:
        return list(self.get_registry().list_models())

    def create(self, payload: dict[str, Any], seed: int | None = None) -> BattleSession:
        with self.creation_lock:
            request_id = payload["request_id"]
            if REQUEST_PATTERN.fullmatch(request_id) is None:
                raise ValueError("invalid request identifier")
            mode, seats, names = payload["mode"], payload["human_seats"], payload["seat_names"]
            if mode not in {"H1_A3", "H3_A1"} or len(seats) != (1 if mode == "H1_A3" else 3):
                raise ValueError("模式与真人座位数量不一致")
            if len(set(seats)) != len(seats) or any(
                type(s) is not int or s not in range(4) for s in seats
            ):
                raise ValueError("真人座位必须唯一且介于0至3")
            if len(names) != 4 or any(
                not isinstance(n, str) or not n.strip() or len(n) > 40 for n in names
            ):
                raise ValueError("需要四个有效座位姓名")
            path = self.root / "create_requests" / f"{request_id}.json"
            if path.exists():
                saved = read_verified(path)
                if canonical(saved["request"]) != canonical(payload):
                    raise SessionConflict("同一开局请求编号的内容不同")
                identifier, chosen_seed = saved["game_id"], saved["seed"]
            else:
                identifier = f"battle-{uuid4().hex}"
                chosen_seed = secrets.randbits(63) if seed is None else seed
                write_once(path, {"request": payload, "game_id": identifier, "seed": chosen_seed})
            directory = self.root / identifier
            if (directory / "manifest.json").exists():
                return self.get(identifier)
            provider = self.get_registry().resolve(payload["model_id"])
            identity = provider.identity()
            env = PuertoRicoEnv(GameConfig(player_names=tuple(names)))
            env.reset(seed=chosen_seed)
            # Assign automatic labels after drawing the starting governor. Never rotate seat IDs.
            assert env.state is not None
            first = env.state.initial_governor
            display_names = [
                f"玩家 {(seat - first) % 4 + 1}" if name == f"玩家{'一二三四'[seat]}" else name
                for seat, name in enumerate(names)
            ]
            if names != display_names:
                names = display_names
                env = PuertoRicoEnv(GameConfig(player_names=tuple(names)))
                env.reset(seed=chosen_seed)
            manifest = {
                "protocol": PROTOCOL,
                "session_id": identifier,
                "branch_id": uuid5(NAMESPACE_URL, identifier).hex,
                "mode": mode,
                "seat_names": names,
                "seat_sources": ["HUMAN" if i in seats else "MODEL" for i in range(4)],
                "model_identity": identity,
                "seed": chosen_seed,
                "ruleset_version": env.ruleset_version,
                "action_schema_version": 3,
                "observation_schema_version": 2,
                "engine_version": env.config.engine_version,
                "display_mode": "OPEN_VP",
                "purpose": "LOCAL_PLAY_REFERENCE",
                "data_labels": ["TEST"] if self.test_mode else ["HUMAN_PLAY"],
                "execution_identity": self.execution_identity,
                "training_consumed": False,
                "evaluation_eligible": False,
                "initial_paused": False,
                "origin_steps": [],
                "parent": None,
                "base_fingerprint": environment_fingerprint(env),
            }
            write_once(directory / "manifest.json", manifest)
            return self.get(identifier)

    def _read_manifest(self, path: Path, identifier: str) -> dict[str, Any]:
        """Reject mismatched games before loading an AI or applying any saved actions."""
        manifest = read_verified(path)
        if manifest.get("protocol") != PROTOCOL or manifest.get("session_id") != identifier:
            raise ValueError("unsupported local session manifest")
        if manifest.get("ruleset_version") != GameConfig().ruleset_version:
            raise SessionRulesetMismatch("存档规则版本不匹配，请用创建该局的原版程序继续。")
        if canonical(manifest.get("execution_identity")) != canonical(self.execution_identity):
            raise ValueError("session execution source identity differs")
        return manifest

    def get(self, identifier: str) -> BattleSession:
        if GAME_PATTERN.fullmatch(identifier) is None:
            raise KeyError("unknown local game")
        with self.lock:
            lock = self.locks.setdefault(identifier, RLock())
        with lock:
            cached = self.sessions.get(identifier)
            if cached is not None and not cached.recovery_required:
                cached.verify_head()
                return cached
            directory = self.root / identifier
            if not (directory / "manifest.json").exists():
                raise KeyError("unknown local game")
            manifest = self._read_manifest(directory / "manifest.json", identifier)
            provider = self.get_registry().resolve(
                manifest["model_identity"]["model_id"], frozen_identity=manifest["model_identity"]
            )
            if canonical(provider.identity()) != canonical(manifest["model_identity"]):
                raise ValueError("frozen model identity differs")
            session = BattleSession(self, directory, manifest, provider, lock)
            session.recover()
            self.sessions[identifier] = session
            return session
