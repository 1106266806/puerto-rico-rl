"""Single-environment human/model games with deterministic durable recovery."""

import re
import secrets
import time
from dataclasses import asdict
from pathlib import Path
from threading import RLock
from typing import Any, cast
from uuid import uuid4

from puerto_rico.core.actions import Action, ChoosePlantation
from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.enums import DecisionKind
from puerto_rico.core.events import event_to_dict
from puerto_rico.core.replay import Replay, action_to_dict, state_hash
from puerto_rico.core.visibility import serialize_view
from puerto_rico.rl.action_codec import (
    MayorAllocationMicroState,
    SetMayorAllocation,
    SetStorageAmount,
    StorageMicroState,
)
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.server.frozen_policy import ROOT, FrozenPolicyProvider
from puerto_rico.server.session_journal import (
    SessionConflict as SessionConflict,
)
from puerto_rico.server.session_journal import (
    SessionJournal,
    canonical,
    digest,
    json_value,
    read_verified,
    write_once,
)

PROTOCOL = "human_frozen_policy_session_v1"
ROLE_NAMES = {
    "settler": "移民",
    "mayor": "市长",
    "builder": "建筑师",
    "craftsman": "工匠",
    "trader": "商人",
    "captain": "船长",
    "prospector": "淘金者",
}
GOOD_NAMES = {"corn": "玉米", "indigo": "靛蓝", "sugar": "糖", "tobacco": "烟草", "coffee": "咖啡"}
BUILDING_NAMES = {
    "small_indigo_plant": "小靛蓝工厂",
    "large_indigo_plant": "大靛蓝工厂",
    "small_sugar_mill": "小糖厂",
    "large_sugar_mill": "大糖厂",
    "tobacco_storage": "烟草加工厂",
    "coffee_roaster": "咖啡烘焙厂",
    "small_market": "小市场",
    "hacienda": "庄园",
    "construction_hut": "建筑小屋",
    "small_warehouse": "小仓库",
    "hospice": "救济院",
    "office": "办公室",
    "large_market": "大市场",
    "large_warehouse": "大仓库",
    "factory": "工厂",
    "university": "大学",
    "harbor": "港口",
    "wharf": "码头",
    "guild_hall": "行会大厅",
    "residence": "住宅",
    "fortress": "堡垒",
    "customs_house": "海关",
    "city_hall": "市政厅",
}


def action_label(env: PuertoRicoEnv, action_id: int) -> str:
    """Describe the actual masked action, including composite target and amount."""
    micro = env._micro
    if micro is not None:
        action = env.codec.decode_micro(action_id, micro)
        if isinstance(action, SetMayorAllocation):
            target = (
                micro.targets[action.target_index][0]
                if isinstance(micro, MayorAllocationMicroState)
                else ""
            )
            return f"{target_label(target, env)}：分配 {action.amount} 人"
        if isinstance(action, SetStorageAmount) and isinstance(micro, StorageMicroState):
            good = micro.goods[action.good_index].value
            return f"保留{GOOD_NAMES[good]} {action.amount} 桶"
        return "确认分配" if isinstance(micro, MayorAllocationMicroState) else "确认存储"
    semantic = action_to_dict(env.codec.decode(action_id, env.state))
    kind = semantic["action_type"]
    if kind == "choose_role":
        return f"选择{ROLE_NAMES[semantic['role']]}"
    if kind == "choose_plantation":
        if semantic["take_quarry"]:
            return "领取采石场"
        index = semantic["market_index"]
        assert env.state is not None
        return f"领取第{index + 1}块{GOOD_NAMES[env.state.face_up_plantations[index].value]}种植园"
    if kind == "build_building":
        return f"建造{BUILDING_NAMES.get(semantic['building'], semantic['building'])}"
    if kind in {"sell_good", "ship_goods", "use_wharf", "choose_craftsman_bonus_good"}:
        prefix = {
            "sell_good": "出售",
            "ship_goods": "装运",
            "use_wharf": "使用码头装运",
            "choose_craftsman_bonus_good": "额外生产",
        }[kind]
        suffix = f" → {semantic['ship_id'] + 1}号船" if "ship_id" in semantic else ""
        return prefix + GOOD_NAMES[semantic["good"]] + suffix
    return {
        "pass_optional_action": "跳过可选行动",
        "produce_goods": "生产商品",
        "use_hacienda": "使用庄园",
        "use_hospice": "使用救济院",
        "use_university": "使用大学",
    }.get(str(kind), str(kind))


def target_label(target: str, env: PuertoRicoEnv) -> str:
    assert env.state is not None
    player = env.state.players[env.agent_selection]
    parts = target.split(":")
    if parts[0] == "building":
        kind = player.buildings[int(parts[-1])].kind.value
        return BUILDING_NAMES.get(kind, kind)
    if parts[0] == "plantation":
        index = int(parts[-1])
        return f"种植园 {index + 1}（{GOOD_NAMES[player.plantations[index].kind.value]}）"
    if parts[0] == "quarry":
        return f"采石场 {int(parts[-1]) + 1}"
    if target == "san_juan":
        return "圣胡安"
    return target


class HumanSession:
    """A single serialized action stream; rebuild after any uncommitted exception."""

    def __init__(
        self, directory: Path, manifest: dict[str, Any], provider: Any, env: PuertoRicoEnv
    ) -> None:
        self.directory = directory
        self.manifest = manifest
        self.provider = provider
        self.lock = RLock()
        self.journal = SessionJournal(directory / "journal")
        self.env = env
        self.env.reset(seed=manifest["seed"])
        self.sequence = 0
        self.chain = digest(manifest)
        self.requests: dict[str, dict[str, Any]] = {}
        self.semantic_actions: list[Action] = []
        self.recovery_required = False

    def fingerprint(self) -> str:
        assert self.env.state is not None
        return digest(
            {
                "state": state_hash(self.env.state),
                "micro": asdict(self.env._micro) if self.env._micro else None,
                "terminated": self.env.terminated,
                "truncated": self.env.truncated,
            }
        )

    def verify_head(self) -> None:
        """Refuse to append to a changed manifest or damaged committed head."""
        try:
            if canonical(read_verified(self.directory / "manifest.json")) != canonical(
                self.manifest
            ):
                raise ValueError("session manifest changed")
            if self.sequence:
                saved = read_verified(self.journal.path(self.sequence - 1, "commit"))
                if digest(saved) != self.chain:
                    raise ValueError("session committed head changed")
        except (ValueError, OSError):
            self.recovery_required = True
            raise

    def verify_complete_journal(self) -> None:
        """Audit every link before exporting training-reference records."""
        self.verify_head()
        if self.journal.sequences() != list(range(self.sequence)):
            raise ValueError("session journal cursor differs")
        chain = digest(self.manifest)
        for index in range(self.sequence):
            record = read_verified(self.journal.path(index, "intent"))
            saved = read_verified(self.journal.path(index, "commit"))
            if record["previous_commit"] != chain or saved["intent_sha256"] != digest(record):
                raise ValueError("session journal chain differs")
            chain = digest(saved)
        if chain != self.chain:
            raise ValueError("session journal final chain differs")
        if self.env.done:
            expected = {
                "chain": self.chain,
                "sequence": self.sequence,
                "final_scores": {str(k): v for k, v in self.env.final_scores.items()},
                "ranking_groups": self.env.ranking_groups,
            }
            if canonical(read_verified(self.directory / "final.json")) != canonical(expected):
                raise ValueError("session final result differs")

    def decision_record(self, action_id: int, source: str, request_id: str) -> dict[str, Any]:
        actor = self.env.agent_selection
        mask = self.env.action_mask(actor)
        if type(action_id) is not int or not 0 <= action_id < len(mask) or not mask[action_id]:
            raise ValueError("非法动作")
        if source != ("HUMAN" if actor == 0 else "MODEL"):
            raise SessionConflict("不是该座位的行动")
        return cast(
            dict[str, Any],
            json_value(
                {
                    "sequence": self.sequence,
                    "request_id": request_id,
                    "actor": actor,
                    "source": source,
                    "model_identity": self.manifest["model_identity"]
                    if source == "MODEL"
                    else None,
                    "previous_commit": self.chain,
                    "before": self.fingerprint(),
                    "observation": self.env.observe(actor),
                    "legal_action_ids": [i for i, allowed in enumerate(mask) if allowed],
                    "action_id": action_id,
                    "label": action_label(self.env, action_id),
                }
            ),
        )

    def execute(self, record: dict[str, Any]) -> dict[str, Any]:
        assert self.env.state is not None
        before_events = len(self.env.state.events)
        _, _, _, _, info = self.env.step(record["action_id"])
        semantic: dict[str, Any] | None = None
        if not info["micro_step"]:
            assert self.env._last_action is not None
            self.semantic_actions.append(self.env._last_action)
            semantic = action_to_dict(self.env._last_action)
        return {
            "after": self.fingerprint(),
            "semantic_action": semantic,
            "public_events": [
                event_to_dict(event) for event in self.env.state.events[before_events:]
            ],
            "terminal": self.env.done,
        }

    def accept(self, record: dict[str, Any], result: dict[str, Any]) -> None:
        self.chain = digest({"intent_sha256": digest(record), "result": result})
        self.requests[record["request_id"]] = record
        self.sequence += 1

    def save_final(self) -> None:
        write_once(
            self.directory / "final.json",
            {
                "chain": self.chain,
                "sequence": self.sequence,
                "final_scores": {str(k): v for k, v in self.env.final_scores.items()},
                "ranking_groups": self.env.ranking_groups,
            },
        )

    def apply(self, action_id: int, source: str, request_id: str, decision_seq: int) -> None:
        with self.lock:
            if self.recovery_required:
                raise SessionConflict("保存失败，请重新加载对局以恢复")
            self.verify_head()
            previous = self.requests.get(request_id)
            if previous is not None:
                if (
                    previous["action_id"] != action_id
                    or previous["sequence"] != decision_seq
                    or previous["source"] != source
                ):
                    raise SessionConflict("同一请求编号的内容不同")
                return
            if self.env.done or decision_seq != self.sequence:
                raise SessionConflict("局面已经变化，请刷新")
            record = self.decision_record(action_id, source, request_id)
            try:
                self.journal.prepare(record)
                result = self.execute(record)
                self.journal.commit(record, result)
                self.accept(record, result)
                if self.env.done:
                    self.save_final()
            except Exception:
                self.recovery_required = True
                raise

    def recover(self, *, legacy_ruleset_label: bool = False) -> None:
        """Replay exact saved micro-actions; never ask a policy to redo history."""
        sequences = self.journal.sequences()
        proven_v2 = False
        pending = None
        quarry = self.env.codec.encode(ChoosePlantation(take_quarry=True))
        for sequence in sequences:
            intent_path = self.journal.path(sequence, "intent")
            record = read_verified(intent_path)
            if set(record) != {
                "sequence",
                "request_id",
                "actor",
                "source",
                "model_identity",
                "previous_commit",
                "before",
                "observation",
                "legal_action_ids",
                "action_id",
                "label",
            }:
                raise ValueError("unexpected session action fields")
            expected = self.decision_record(
                record["action_id"], record["source"], record["request_id"]
            )
            if canonical(record) != canonical(expected) or record["request_id"] in self.requests:
                raise ValueError("session recovery identity differs")
            assert self.env.state is not None
            decision = self.env.state.pending_decision
            # v1 suppressed this legal choice after the extra Hacienda draw.
            v2_witness = (
                legacy_ruleset_label
                and decision is not None
                and decision.kind is DecisionKind.CHOOSE_PLANTATION_OR_QUARRY
                and decision.context.get("hacienda_used") is True
                and quarry in record["legal_action_ids"]
            )
            result = self.execute(record)
            commit_path = self.journal.path(sequence, "commit")
            if commit_path.exists():
                actual = read_verified(commit_path)
                if canonical(actual) != canonical(
                    {"intent_sha256": digest(record), "result": result}
                ):
                    raise ValueError("session committed result differs")
                proven_v2 |= v2_witness
            else:
                if sequence != sequences[-1]:
                    raise ValueError("uncommitted gap in session")
                pending = record, result
            self.accept(record, result)
        if legacy_ruleset_label and not proven_v2:
            raise ValueError("legacy ruleset is unproven")
        final_exists = (self.directory / "final.json").exists()
        if final_exists:
            if not self.env.done:
                raise ValueError("unexpected session final result")
            self.save_final()
        if pending is not None:
            self.journal.commit(*pending)
        if self.env.done and not final_exists:
            self.save_final()

    def pump(self) -> None:
        """Bound each HTTP request to 32 model decisions and two seconds of work."""
        with self.lock:
            if self.recovery_required:
                raise SessionConflict("保存失败，请重新加载对局以恢复")
            policy = None
            started = time.monotonic()
            for _ in range(32):
                if (
                    self.env.done
                    or self.env.agent_selection == 0
                    or time.monotonic() - started >= 2
                ):
                    return
                if policy is None:
                    policy = self.provider.get()
                assert self.env.state is not None
                actor = self.env.agent_selection
                decision = self.env.state.pending_decision
                assert decision is not None
                observation = self.env.observe(actor)
                mask = self.env.action_mask(actor)
                act_with_public_view = getattr(policy, "act_with_public_view", None)
                if act_with_public_view is None:
                    action = policy.act(observation, decision, mask)
                else:
                    action = act_with_public_view(
                        observation,
                        decision,
                        mask,
                        lambda actor=actor: self.env.observe_structured(actor),
                    )
                self.apply(int(action), "MODEL", f"model-{self.sequence}", self.sequence)

    def view(self) -> dict[str, Any]:
        assert self.env.state is not None
        state = self.env.state
        visible = serialize_view(state, 0)
        visible["events"] = visible["events"][-40:]
        visible["building_supply"] = [
            {
                "kind": kind.value,
                "name": BUILDING_NAMES.get(kind.value, spec.name),
                "count": state.building_supply[kind],
                "cost": spec.cost,
                "vp": spec.vp,
                "capacity": spec.colonist_slots,
            }
            for kind, spec in BUILDING_CATALOG.items()
        ]
        micro: dict[str, Any] | None = None
        actions: list[dict[str, Any]] = []
        if not self.env.done and self.env.agent_selection == 0:
            mask = self.env.action_mask(0)
            actions = [
                {"action_id": i, "label": action_label(self.env, i)}
                for i, allowed in enumerate(mask)
                if allowed
            ]
            active = self.env._micro
            if isinstance(active, MayorAllocationMicroState):
                micro = {
                    "kind": "mayor",
                    "values": active.values[:],
                    "index": active.index,
                    "targets": [
                        {"label": target_label(target, self.env), "capacity": capacity}
                        for target, capacity in active.targets
                    ],
                    "total": active.expected_total,
                    "remaining": active.expected_total - sum(active.values),
                }
            elif isinstance(active, StorageMicroState):
                micro = {
                    "kind": "storage",
                    "values": active.values[:],
                    "index": active.index,
                    "goods": [GOOD_NAMES[good.value] for good in active.goods],
                    "current": list(active.current),
                }
        return {
            "game_id": self.manifest["session_id"],
            "decision_seq": self.sequence,
            "model": self.manifest["model_identity"],
            "view": visible,
            "actions": actions,
            "micro": micro,
            "bot_pending": not self.env.done and self.env.agent_selection != 0,
            "annotations": self.annotations(),
            "human_decisions": [
                {"sequence": record["sequence"], "label": record["label"]}
                for record in self.requests.values()
                if record["source"] == "HUMAN"
            ],
        }

    def annotations(self) -> list[dict[str, Any]]:
        directory = self.directory / "annotations"
        return [read_verified(path) for path in sorted(directory.glob("*.json"))]

    def annotate(self, request_id: str, sequence: int, text: str) -> None:
        with self.lock:
            human = next(
                (
                    record
                    for record in self.requests.values()
                    if record["sequence"] == sequence and record["source"] == "HUMAN"
                ),
                None,
            )
            if human is None:
                raise ValueError("批注必须对应已保存的真人动作")
            if not text.strip() or len(text) > 4000:
                raise ValueError("批注须为1至4000个字符")
            write_once(
                self.directory / "annotations" / f"{request_id}.json",
                {
                    "request_id": request_id,
                    "sequence": sequence,
                    "text": text,
                    "source": "USER_OPINION",
                },
            )

    def replay(self) -> dict[str, Any]:
        with self.lock:
            if not self.env.done:
                raise SessionConflict("完整回放仅在终局后开放")
            assert self.env.state is not None
            self.verify_complete_journal()
            return {
                "manifest": self.manifest,
                "replay": Replay.from_state(self.env.state, self.semantic_actions).to_dict(),
                "decisions": [
                    read_verified(self.journal.path(i, "intent")) for i in range(self.sequence)
                ],
                "annotations": self.annotations(),
            }


class HumanSessionStore:
    """Recover server-owned sessions lazily from an isolated local directory."""

    def __init__(self, root: Path | None = None, provider: Any = None) -> None:
        default_root = ROOT / "runs/human_play"
        if getattr(provider, "requires_separate_save_path", False):
            default_path = default_root.resolve()
            chosen_path = root.resolve() if root is not None else default_path
            if chosen_path.is_relative_to(default_path) or default_path.is_relative_to(chosen_path):
                raise ValueError("an explicit candidate requires a separate save directory")
        self.root = root if root is not None else default_root
        self.provider = provider if provider is not None else FrozenPolicyProvider()
        self.sessions: dict[str, HumanSession] = {}
        self.lock = RLock()

    @staticmethod
    def _manifest(
        identifier: str, seed: int, identity: dict[str, Any], env: PuertoRicoEnv
    ) -> dict[str, Any]:
        return {
            "protocol": PROTOCOL,
            "session_id": identifier,
            "purpose": "HUMAN_PLAY_REFERENCE",
            "training_consumed": False,
            "evaluation_holdout": False,
            "model_identity": identity,
            "seat_sources": ["HUMAN", "MODEL", "MODEL", "MODEL"],
            "seed": seed,
            "ruleset_version": env.ruleset_version,
            "action_schema_version": env.action_schema_version,
            "observation_schema_version": env.observation_schema_version,
        }

    def create(self, seed: int | None = None) -> HumanSession:
        with self.lock:
            identity = self.provider.identity()
            self.provider.get()
            identifier = f"human-{uuid4().hex}"
            chosen_seed = secrets.randbits(63) if seed is None else seed
            if type(chosen_seed) is not int or not 0 <= chosen_seed < 2**63:
                raise ValueError("invalid seed")
            env = PuertoRicoEnv()
            manifest = self._manifest(identifier, chosen_seed, identity, env)
            directory = self.root / identifier
            write_once(directory / "manifest.json", manifest)
            session = HumanSession(directory, manifest, self.provider, env)
            self.sessions[identifier] = session
            session.pump()
            return session

    def get(self, identifier: str) -> HumanSession:
        if re.fullmatch(r"human-[0-9a-f]{32}", identifier) is None:
            raise KeyError("unknown human game")
        with self.lock:
            cached = self.sessions.get(identifier)
            if cached is not None and not cached.recovery_required:
                cached.verify_head()
                return cached
            directory = self.root / identifier
            if not (directory / "manifest.json").is_file():
                raise KeyError("unknown human game")
            manifest = read_verified(directory / "manifest.json")
            if type(manifest.get("seed")) is not int or not 0 <= manifest["seed"] < 2**63:
                raise ValueError("invalid saved session seed")
            env = PuertoRicoEnv()
            expected = self._manifest(identifier, manifest["seed"], self.provider.identity(), env)
            legacy_ruleset_label = (
                manifest.get("ruleset_version") == "basic-4p-v1"
                and env.ruleset_version == "basic-4p-v2"
            )
            if legacy_ruleset_label:
                expected["ruleset_version"] = "basic-4p-v1"
            if canonical(manifest) != canonical(expected):
                raise ValueError("session manifest identity differs")
            if legacy_ruleset_label and not (directory / "journal").is_dir():
                raise ValueError("legacy ruleset is unproven")
            session = HumanSession(directory, manifest, self.provider, env)
            session.recover(legacy_ruleset_label=legacy_ruleset_label)
            self.sessions[identifier] = session
            return session
