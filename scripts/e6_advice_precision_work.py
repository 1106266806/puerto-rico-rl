# mypy: disable-error-code=no-untyped-call
# Frozen shared actor/semantic adapters predate strict typing; new APIs remain annotated.
"""Eight-repeat E6 labels with immutable source references and compact outcomes.

Importing this module performs no artifact reads, policy inference or fitting.
The old full-VM continuation remains the qualification reference.  Production
outcomes retain core/RNG evidence only; they are not arbitrary-midgame resumes.
"""

from __future__ import annotations

import copy
import dataclasses
import enum
import pickle
import random
import uuid
from collections import Counter
from types import FunctionType
from typing import Any

import numpy as np
import torch

from puerto_rico.core import scoring
from puerto_rico.core.replay import state_hash
from puerto_rico.rl import generalist_runtime as runtime
from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State
from scripts import e6_advice_gate as gate_model
from scripts import e6_advice_selection_work as original
from scripts.e6_entry_g1 import equal_lanes, intervention
from scripts.e6_one_intervention_work import committed, game_state
from scripts.e6_student_data import actor_semantic
from scripts.e6_student_query_v2 import SemanticQuery
from scripts.p2_transactions import fingerprint

GATE_PATH = "learning/gate8.json"
DATASET_PATH = "learning/dataset8.json"
COMPACT_CONTRACT = "label-continuation-core-v1"
DIGEST_CONTRACT = "e6-opponent-fingerprint-capture-v1"
SOURCE_GATE_SHA = "7c7cd5855b4c98391ba53c152c42892f9b4ce5651efc0a39fe4ad08f192acbc5"
SOURCE_DATASET_SHA = "346861dd5f6baca9fb0e06d9d4f95ff093d9f590b27dde296cfbeadd5236d3cc"
CONDITIONS = ("P", "E", "G2", "G8")
COLLECTION, REPEATS = 384, 8


def _image(value: Any) -> Any:
    """Represent every saved core instance field without pickle memo identity."""
    if isinstance(value, enum.Enum):
        return ("enum", type(value).__module__, type(value).__qualname__, _image(value.value))
    if isinstance(value, random.Random):
        return ("random", value.getstate())
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return (
            "dataclass",
            type(value).__module__,
            type(value).__qualname__,
            {field.name: _image(getattr(value, field.name)) for field in dataclasses.fields(value)},
        )
    if isinstance(value, dict):
        return {_image(key): _image(item) for key, item in value.items()}
    if type(value) in (tuple, list):
        return type(value)(_image(item) for item in value)
    if type(value) in (set, frozenset):
        return (type(value).__name__, sorted((_image(x) for x in value), key=repr))
    if hasattr(value, "__dict__") and not isinstance(value, (torch.Tensor, np.ndarray)):
        return ("object", type(value).__module__, type(value).__qualname__, _image(vars(value)))
    if isinstance(value, np.generic):
        return ("numpy_scalar", value.dtype.str, value.tobytes())
    return value


def core_frame(lane: Any) -> dict[str, Any]:
    """Capture complete core environment and replay, excluding opponent VMs."""
    env = pickle.dumps(lane.env, protocol=5)
    return copy.deepcopy(
        dict(
            spec=lane.spec,
            env=env,
            actions=lane.actions,
            micro_actions=lane.micro_actions,
            expert_actions=lane.expert_actions,
            core_fingerprint=fingerprint(_image(lane.env)),
            state_hash=state_hash(game_state(lane.env)),
            engine_version=lane.env.config.engine_version,
            ruleset_version=lane.env.config.ruleset_version,
            action_schema_version=lane.env.action_schema_version,
            observation_schema_version=lane.env.observation_schema_version,
        )
    )


def opponent_evidence(lane: Any) -> dict[str, Any]:
    """Hash typed live captures, never compressed VM blobs."""
    return dict(contract=DIGEST_CONTRACT, seats=original.opponent_digest(lane))


def _verify_core(frame: dict[str, Any]) -> Any:
    env = pickle.loads(frame["env"])
    if (
        fingerprint(_image(env)) != frame["core_fingerprint"]
        or state_hash(game_state(env)) != frame["state_hash"]
        or env.config.engine_version != frame["engine_version"]
        or env.config.ruleset_version != frame["ruleset_version"]
        or env.action_schema_version != frame["action_schema_version"]
        or env.observation_schema_version != frame["observation_schema_version"]
        or env.state.seed != frame["spec"]["seed"]
    ):
        raise ValueError("Compact complete core environment or adapter identity differs")
    return env


def verified_terminal(value: dict[str, Any], scene: dict[str, Any]) -> dict[int, int]:
    """Recompute scores/ranks from both complete natural terminal core states."""
    if value.get("contract") != COMPACT_CONTRACT:
        raise ValueError("Compact continuation contract differs")
    frame, result = value["terminal_core"], value["result"]
    env = _verify_core(frame)
    scores = scoring.final_scores(env.state.players)
    groups = scoring.ranking_groups(env.state.players, scores)
    if (
        frame["spec"] != scene
        or result["spec"] != scene
        or not env.terminated
        or env.truncated
        or not env.state.game_over
        or result["replay_verified"] is not True
        or result["state_hash"] != frame["state_hash"]
        or result["actions"] != frame["actions"]
        or result["scores"] != scores
        or env.final_scores != scores
        or result["ranking_groups"] != groups
        or env.ranking_groups != groups
        or result["micro_actions"] != frame["micro_actions"]
        or result["expert_actions"] != frame["expert_actions"]
        or value["terminal_opponents"].get("contract") != DIGEST_CONTRACT
    ):
        raise ValueError("Compact label does not bind a real complete natural terminal")
    if not isinstance(value["rng"], torch.Tensor) or value["rng"].dtype != torch.uint8:
        raise ValueError("Compact outcome lacks the complete focal RNG state")
    first = value["first"]
    if first is not None:
        _verify_core(first["core"])
        if (
            first["core"]["spec"] != scene
            or not first["micro"]
            or not first["core"]["actions"]
            or first["core"]["actions"][-1] != first["action"]
            or frame["actions"][: len(first["core"]["actions"])] != first["core"]["actions"]
            or not isinstance(first["rng"], torch.Tensor)
            or first["rng"].dtype != torch.uint8
            or first["opponents"].get("contract") != DIGEST_CONTRACT
        ):
            raise ValueError("Compact next complete focal action or RNG differs")
    return scores


def finish_compact(
    lane: Any,
    model: Any,
    rng: Any,
    check: Any,
    references: dict[str, Any],
) -> dict[str, Any]:
    """Use the frozen finish actor clock, retaining only the two core frames."""
    lane.advance()
    first = None
    if not lane.env.done:
        micro = actor_semantic(lane, model, rng, "H_role", check)
        first = copy.deepcopy(
            dict(
                micro=micro,
                action=committed(lane.env),
                core=core_frame(lane),
                rng=rng.get_state().clone(),
                opponents=opponent_evidence(lane),
            )
        )
        lane.advance()
    while not lane.env.done:
        check()
        actor_semantic(lane, model, rng, "H_role", check)
        lane.advance()
    value = copy.deepcopy(
        dict(
            contract=COMPACT_CONTRACT,
            references=references,
            first=first,
            result=lane.result(),
            terminal_core=core_frame(lane),
            rng=rng.get_state().clone(),
            terminal_opponents=opponent_evidence(lane),
            arbitrary_midgame_resume=False,
        )
    )
    verified_terminal(value, lane.spec)
    return value


def compact_continuation(
    full: dict[str, Any],
    references: dict[str, Any],
    restore: Any,
) -> dict[str, Any]:
    """Qualification-only decoding of an unchanged full-VM reference outcome."""
    terminal = restore(full["lane"])
    first = None
    if full["first"] is not None:
        row = full["first"]
        lane = restore(row["lane"])
        first = dict(
            micro=copy.deepcopy(row["micro"]),
            action=copy.deepcopy(row["action"]),
            core=core_frame(lane),
            rng=row["rng"].clone(),
            opponents=opponent_evidence(lane),
        )
    result = copy.deepcopy(
        dict(
            contract=COMPACT_CONTRACT,
            references=references,
            first=first,
            result=full["result"],
            terminal_core=core_frame(terminal),
            rng=full["rng"].clone(),
            terminal_opponents=opponent_evidence(terminal),
            arbitrary_midgame_resume=False,
        )
    )
    verified_terminal(result, terminal.spec)
    return result


def verify_compact(compact: dict[str, Any], full: dict[str, Any], restore: Any) -> None:
    """Compare full decoded core/RNG/digests/next action without blob equality."""
    expected = compact_continuation(full, compact["references"], restore)

    # _image decodes every env field rather than comparing pickle memo layouts.
    def logical(value: dict[str, Any]) -> Any:
        image = copy.deepcopy(value)
        for frame in [image["terminal_core"]] + (
            [image["first"]["core"]] if image["first"] is not None else []
        ):
            frame["env"] = _image(pickle.loads(frame["env"]))
        return image

    if fingerprint(logical(compact)) != fingerprint(logical(expected)):
        raise ValueError("Compact/full continuation core, RNG, digest or next action differs")


def scene_ops(scene: dict[str, Any], runner: Any) -> Any:
    """Allow only the new Q/confirm domains and explicitly bridged old Q."""
    stream = scene.get("stream", "").split("/")
    if len(stream) != 3 or stream[2] not in runner.TABLES:
        raise ValueError("Unregistered selection scene random domain")
    task, scope, table = stream
    if task == runner.TASK and scope in {"Q", "confirmation"}:
        provider = runner.ops
    elif task == runner.source.TASK and scope == "Q":
        provider = runner.source.ops
    else:
        raise ValueError("Unregistered selection scene random domain")
    seat, episode = scene["seat"], scene["episode"]
    if type(seat) is not int or seat not in range(4) or episode % 4 != seat:
        raise ValueError("Selection scene seat or episode differs")
    block = episode // 4
    expected = dict(
        seed=provider.seed("game", scope, table, block),
        focal_seed=provider.seed("focal", scope, table, block, seat),
        teacher_seed=provider.seed("teacher", scope, table, block, seat),
    )
    if any(scene.get(key) != val for key, val in expected.items()):
        raise ValueError("Selection scene uses a different task's random stream")
    return provider


class SelectionLane(runtime.Lane):
    """Explicit new namespace entry; inherited class methods are never rebound."""

    bound_runner: Any = None

    def __init__(self, scene: dict[str, Any], teacher: bool, runner: Any = None) -> None:
        self.runner = runner if runner is not None else self.bound_runner
        scene_ops(scene, self.runner)
        self.query = (
            SemanticQuery(self.runner.ops.EXPERT_BACKUP, scene["seat"], scene["teacher_seed"])
            if teacher
            else None
        )
        super().__init__(self.runner.ops.EXPERT_BACKUP, scene)

    def _make_bots(self) -> None:
        runner = getattr(self, "runner", self.bound_runner)
        provider = scene_ops(self.spec, runner)
        self.bots = {}
        for offset, policy in enumerate(self.spec["opponents"], 1):
            seat = (self.seat + offset) % 4
            seed = provider.seed(
                "opponent",
                self.spec["stream"],
                self.spec["table"],
                self.spec["episode"],
                seat,
            )
            if policy == "Strategic":
                from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot

                bot: Any = StrategicHeuristicBot()
            elif policy in {"P0", "P1", "P2"}:
                raise ValueError("Parent opponents are outside the frozen training tables")
            else:
                bot = FrozenExpert(self.assets, policy, seed=seed, seat=seat)
                State.compact(bot)
            self.bots[seat] = bot

    def notify(self) -> None:
        super().notify()
        query = getattr(self, "query", None)
        if query is not None:
            state = game_state(self.env)
            if state.round_index > 6:
                self.query = None
            else:
                query.notify(state)


class SourceAdapter:
    """Read original sealed roots/r0/r1/G2 through their original SHA reader."""

    def __init__(self, source_runner: Any, source_work: Any = original) -> None:
        self.runner, self.work = source_runner, source_work

    def collection(self, index: int) -> tuple[dict[str, Any], dict[str, Any]]:
        if type(index) is not int or index not in range(COLLECTION):
            raise ValueError("Source collection index is outside the fixed 384 roots")
        receipt, value = self.work.collection_value(index)
        if value["root"] is None:
            raise ValueError("All 384 frozen source roots must retain their opportunity")
        root = value["root"]
        if root["parent"] != receipt["identity"]["parent"]:
            raise ValueError("Frozen source parent identity differs")
        return receipt, value

    def binding(self, receipt: dict[str, Any], value: dict[str, Any]) -> dict[str, Any]:
        root = value["root"]
        return dict(
            source_task=self.runner.TASK,
            source_manifest=self.runner.ops.authority_sha("manifest"),
            source_root_sha=fingerprint(root),
            source_collection_sha=receipt["sha256"],
            oldparent=root["parent"],
            oldparent_model=receipt["identity"]["model"],
            x_fingerprint=fingerprint(root["x"]),
        )

    def label_ref(
        self,
        index: int,
        repeat: int,
        collection: tuple[dict[str, Any], dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if type(repeat) is not int or repeat not in (0, 1):
            raise ValueError("Only source repeats r0/r1 may be referenced")
        receipt, value = collection if collection is not None else self.collection(index)
        record = self.runner.ops.get(f"labels/{index:03}_{repeat}.json")
        # The original verifier uses the original TASK seed and physically hashed
        # source branch reads; the new seed function must never reinterpret r0/r1.
        delta = self.work.verified_label(index, repeat, receipt, value["root"], record)
        seed = self.runner.ops.seed("continuation", index, repeat)
        return self.binding(receipt, value) | dict(
            repeat=repeat,
            seed=seed,
            record=record,
            receipt_sha=fingerprint(record),
            arms=record["arms"],
            delta_thirds=delta,
            representation="source-full-vm-reference",
        )

    def gate2(self) -> tuple[dict[str, Any], dict[str, Any]]:
        receipt, value = self.work.loaded("learning/gate.json")
        if receipt["sha256"] != SOURCE_GATE_SHA or value["dataset_sha"] != SOURCE_DATASET_SHA:
            raise ValueError("Frozen failed gate2 or its original dataset SHA differs")
        return receipt, value


class Work:
    """Task-owned IO and execution, with immutable legacy source readers."""

    def __init__(self, runner: Any, source: SourceAdapter | None = None) -> None:
        self.runner, self.ops = runner, runner.ops
        self.source = source if source is not None else SourceAdapter(runner.source)
        self.lane_type: Any = type(
            "PrecisionSelectionLane", (SelectionLane,), {"bound_runner": runner}
        )
        self._run = FunctionType(
            original.run.__code__,
            {**vars(original), "SelectionLane": self.lane_type},
            original.run.__name__,
            original.run.__defaults__,
            original.run.__closure__,
        )

    def run(
        self,
        scene: dict[str, Any],
        model: Any,
        parent: int,
        mode: str,
        check: Any,
        capture_root: bool = False,
        gate: Any = None,
    ) -> dict[str, Any]:
        scene_ops(scene, self.runner)
        result: dict[str, Any] = self._run(scene, model, parent, mode, check, capture_root, gate)
        return result

    def checkpoint(self, name: str, value: Any, **fields: Any) -> dict[str, Any]:
        payload = name.removesuffix(".json") + f"_{uuid.uuid4().hex}.pkl.gz"
        row = dict(payload=payload, sha256=self.ops.save(payload, value), **fields)
        self.ops.put(name, row)
        return row

    def loaded(self, name: str) -> tuple[dict[str, Any], Any]:
        row = self.ops.get(name)
        return row, self.ops.load(row["payload"], row["sha256"])

    def parent_model(self, parent: int) -> tuple[Any, str]:
        model, digest = self.source.work.parent_model(parent)
        if digest != self.runner.evidence()["parents"][f"P{parent}"]["sha256"]:
            raise ValueError("Original parent asset identity differs")
        return model, digest

    def restore_lane(self, snapshot: dict[str, Any]) -> Any:
        lane = self.lane_type.restore(self.ops.EXPERT_BACKUP, copy.deepcopy(snapshot))
        lane.query = None
        equal_lanes(snapshot, lane.snapshot())
        return lane

    @staticmethod
    def validate_quad(base: Any, always: Any, gate2: Any, gate8: Any) -> None:
        original.validate_triple(base, always, gate2)
        original.validate_triple(base, always, gate8)
        for gated in (gate2, gate8):
            opportunity = gated["opportunity"]
            selected = always if opportunity is not None and opportunity["accepted"] else base
            if any(
                gated[key] != selected[key]
                for key in (
                    "result",
                    "probes",
                    "final_rng",
                    "final_opponents",
                )
            ):
                raise ValueError("Gate's complete trajectory differs from selected P/E")
        left, right = gate2["opportunity"], gate8["opportunity"]
        if left is not None and right is not None and left["score"] == right["score"]:
            if any(
                gate2[key] != gate8[key]
                for key in (
                    "result",
                    "probes",
                    "trigger",
                    "opportunity",
                    "queries",
                    "final_rng",
                    "final_opponents",
                    "teacher_trace",
                )
            ):
                raise ValueError("Identical G2/G8 predictions changed their complete trajectory")

    def arm(
        self,
        name: str,
        scene: dict[str, Any],
        parent: int,
        model: Any,
        digest: str,
        condition: str,
        budget: str,
        logical: Any,
        check: Any,
        capture_root: bool = False,
        gate: Any = None,
        gate_sha: str | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if condition not in (*CONDITIONS, "O"):
            raise ValueError("Unregistered precision condition")
        mode = "G" if condition in {"G2", "G8"} else condition
        if (mode == "G") != (gate is not None and gate_sha is not None):
            raise ValueError("G2/G8 require an explicit frozen gate and SHA")
        identity = dict(
            scene=scene,
            parent=parent,
            model=digest,
            mode=mode,
            condition=condition,
            capture_root=capture_root,
            gate=gate_sha,
            manifest=self.ops.authority_sha("manifest"),
        )
        if self.ops.exists(name):
            row, value = self.loaded(name)
            if row["identity"] != identity:
                raise ValueError("Existing precision arm belongs to another condition or gate")
            return row, value
        check()
        self.ops.reserve(budget, logical)
        value = self.run(scene, model, parent, mode, check, capture_root, gate)
        return self.checkpoint(name, value, identity=identity), value

    def continue_compact(
        self,
        root: dict[str, Any],
        model: Any,
        side: str,
        seed: int,
        check: Any,
        references: dict[str, Any],
    ) -> dict[str, Any]:
        if side not in {"P", "E"}:
            raise ValueError("Continuation requires a complete P/E semantic action")
        original.verify_root(root)
        # Production roots are intentionally the unchanged source full-VM roots.
        if root["lane"]["spec"]["stream"].split("/")[0] == self.runner.TASK:
            lane = self.restore_lane(root["lane"])
        else:
            lane = self.source.work.restore_lane(root["lane"])
        intervention(lane, root[side], check)
        if side == "P" and state_hash(game_state(lane.env)) != root["original_post_hash"]:
            raise ValueError("Restored original parent post-state differs")
        rng = torch.Generator(device="cpu").manual_seed(seed)
        return finish_compact(lane, model, rng, check, references)

    def _identity(self, index: int, repeat: int, binding: dict[str, Any]) -> dict[str, Any]:
        return dict(
            index=index,
            repeat=repeat,
            collection=binding["source_collection_sha"],
            **binding,
            task=self.runner.TASK,
            manifest=self.ops.authority_sha("manifest"),
        )

    def verified_label(
        self,
        index: int,
        repeat: int,
        receipt: dict[str, Any],
        value: dict[str, Any],
        record: dict[str, Any],
    ) -> int:
        if type(repeat) is not int or repeat not in range(2, REPEATS):
            raise ValueError("Only the six new continuation repeats use the new task")
        binding = self.source.binding(receipt, value)
        identity = self._identity(index, repeat, binding)
        seed = self.ops.seed("continuation", index, repeat)
        if (
            record.get("status") != "PASS"
            or record.get("seed") != seed
            or any(record.get(key) != expected for key, expected in identity.items())
        ):
            raise ValueError("New training label source identity or continuation stream differs")
        margins = {}
        scene = receipt["identity"]["scene"]
        for side in ("P", "E"):
            saved, outcome = self.loaded(f"labels/{index:03}_{repeat}_{side}.json")
            expected = identity | dict(side=side, seed=seed, model=binding["oldparent_model"])
            if (
                saved != record["arms"][side]
                or saved["identity"] != expected
                or outcome["references"] != expected
                or outcome.get("arbitrary_midgame_resume") is not False
            ):
                raise ValueError("New branch does not bind its complete source/seed identity")
            scores = verified_terminal(outcome, scene)
            margins[side] = 4 * scores[scene["seat"]] - sum(scores.values())
        delta = margins["E"] - margins["P"]
        if record["delta_thirds"] != delta:
            raise ValueError("Saved precision label differs from its terminal score contrast")
        return delta

    def labels(self, index: int, repeat: int, check: Any) -> None:
        if type(repeat) is not int or repeat not in range(REPEATS):
            raise ValueError("Precision label repeat is outside the fixed eight")
        if repeat < 2:
            self.source.label_ref(index, repeat)
            return
        source, value = self.source.collection(index)
        binding = self.source.binding(source, value)
        identity = self._identity(index, repeat, binding)
        name = f"labels/{index:03}_{repeat}.json"
        if self.ops.exists(name):
            self.verified_label(index, repeat, source, value, self.ops.get(name))
            return
        root = value["root"]
        model, digest = self.parent_model(root["parent"])
        if digest != binding["oldparent_model"]:
            raise ValueError("Continuation parent differs from its original source root")
        seed = self.ops.seed("continuation", index, repeat)
        results, receipts = {}, {}
        for side in ("P", "E"):
            branch = f"labels/{index:03}_{repeat}_{side}.json"
            branch_id = identity | dict(side=side, seed=seed, model=digest)
            if self.ops.exists(branch):
                saved, outcome = self.loaded(branch)
                if saved["identity"] != branch_id or outcome["references"] != branch_id:
                    raise ValueError("Continuation branch belongs to another source root or stream")
            else:
                check()
                self.ops.reserve("continuation", [index, repeat, side])
                outcome = self.continue_compact(root, model, side, seed, check, branch_id)
                saved = self.checkpoint(branch, outcome, identity=branch_id)
            scores = verified_terminal(outcome, source["identity"]["scene"])
            results[side], receipts[side] = scores, saved
        seat = source["identity"]["scene"]["seat"]
        margins = {side: 4 * s[seat] - sum(s.values()) for side, s in results.items()}
        record = dict(
            status="PASS",
            **identity,
            seed=seed,
            delta_thirds=margins["E"] - margins["P"],
            arms=receipts,
        )
        self.verified_label(index, repeat, source, value, record)
        self.ops.put(name, record)

    def dataset8(self, check: Any) -> dict[str, Any]:
        """384 original X rows, each with eight independently verified targets."""
        xs, ys, sources, details, refs, repeat_matrix = [], [], [], [], [], []
        parents: Counter[int] = Counter()
        for index in range(COLLECTION):
            check()
            receipt, value = self.source.collection(index)
            root = value["root"]
            original.verify_root(root)
            env = pickle.loads(root["lane"]["env"])
            observed = gate_model.feature_blocks(env, root["P"], root["E"], root["parent"])
            if any(not np.array_equal(a, b) for a, b in zip(observed, root["x"], strict=True)):
                raise ValueError(
                    "Frozen source X differs from its original public pre-action input"
                )
            records, row_refs, deltas = [], [], []
            binding = self.source.binding(receipt, value)
            for repeat in range(REPEATS):
                if repeat < 2:
                    ref = self.source.label_ref(index, repeat, (receipt, value))
                    record, delta = ref["record"], ref["delta_thirds"]
                else:
                    name = f"labels/{index:03}_{repeat}.json"
                    if not self.ops.exists(name):
                        raise ValueError(
                            "Every fixed eight-repeat label must complete before fitting"
                        )
                    record = self.ops.get(name)
                    delta = self.verified_label(index, repeat, receipt, value, record)
                    ref = binding | dict(
                        repeat=repeat,
                        seed=record["seed"],
                        record=record,
                        receipt_sha=fingerprint(record),
                        arms=record["arms"],
                        delta_thirds=delta,
                        representation=COMPACT_CONTRACT,
                        task=self.runner.TASK,
                        manifest=self.ops.authority_sha("manifest"),
                    )
                records.append(record)
                row_refs.append(ref)
                deltas.append(delta)
            if len({r["seed"] for r in row_refs}) != REPEATS:
                raise ValueError("Eight continuation repeats must have distinct registered seeds")
            xs.append(observed)
            target = sum(deltas) / (3 * REPEATS)
            ys.append(target)
            repeat_matrix.append(deltas)
            parents[root["parent"]] += 1
            details.append(
                dict(
                    index=index,
                    parent=root["parent"],
                    kind=root["opportunity"]["kind"],
                    round=root["opportunity"]["round"],
                    repeats=[d / 3 for d in deltas],
                    target=target,
                )
            )
            sources.append(
                dict(index=index, collection=receipt["sha256"], labels=fingerprint(records))
            )
            refs.append(dict(index=index, **binding, labels=row_refs))
        counts = [parents[p] for p in range(3)]
        if len(xs) != COLLECTION or counts != [128, 128, 128]:
            raise ValueError("Precision fit requires exactly 384 fixed roots and 128 per parent")
        return dict(
            contract="e6-advice-precision-dataset8-v1",
            xs=xs,
            ys=ys,
            sources=sources,
            source_refs=refs,
            training=details,
            repeat_matrix_thirds=np.asarray(repeat_matrix, dtype=np.int64),
            dataset_sha=fingerprint(sources),
            roots=COLLECTION,
            roots_by_parent=counts,
            repeats=REPEATS,
            source_gate2_sha=SOURCE_GATE_SHA,
            source_dataset_sha=SOURCE_DATASET_SHA,
            source_representation="source-full-vm-reference",
            new_representation=COMPACT_CONTRACT,
            eight_mean_is_independent_gate2_truth=False,
        )

    def fit8(self, check: Any) -> None:
        if self.ops.exists(GATE_PATH):
            receipt, saved = self.loaded(GATE_PATH)
            if (
                receipt.get("status") != "PASS"
                or receipt.get("roots") != COLLECTION
                or receipt.get("repeats") != REPEATS
                or receipt.get("manifest") != self.ops.authority_sha("manifest")
                or saved["source_gate2_sha"] != SOURCE_GATE_SHA
            ):
                raise ValueError("Existing gate8 endpoint has a different frozen identity")
            return
        self.source.gate2()  # SHA reference only, never initialization or warm start.
        dataset = self.dataset8(check)
        if self.ops.exists(DATASET_PATH):
            dataset_receipt, previous = self.loaded(DATASET_PATH)
            if fingerprint(previous) != fingerprint(dataset):
                raise ValueError("Existing dataset8 does not bind all eight current source labels")
        else:
            dataset_receipt = self.checkpoint(
                DATASET_PATH,
                dataset,
                status="PASS",
                roots=COLLECTION,
                repeats=REPEATS,
                dataset_sha=dataset["dataset_sha"],
                manifest=self.ops.authority_sha("manifest"),
            )
        check()
        self.ops.reserve("fit", ["shared-rbf-eight-repeats"])
        model = gate_model.fit(dataset["xs"], dataset["ys"])
        check()
        predictions = [gate_model.predict(model, x) for x in dataset["xs"]]
        for row, prediction in zip(dataset["training"], predictions, strict=True):
            row["prediction"] = prediction
        errors = np.asarray(predictions) - np.asarray(dataset["ys"])
        repeats = dataset["repeat_matrix_thirds"].astype(np.float64) / 3
        split_difference = repeats[:, :4].mean(axis=1) - repeats[:, 4:].mean(axis=1)
        diagnostics = dict(
            training_mse=float(np.mean(errors**2)),
            training_mae=float(np.mean(abs(errors))),
            training_rmse=float(np.sqrt(np.mean(errors**2))),
            training_accepted=sum(p >= 0.50 for p in predictions),
            split_half_difference_rmse=float(np.sqrt(np.mean(split_difference**2))),
            split_half_sign_agreement=float(
                np.mean(
                    np.sign(repeats[:, :4].mean(axis=1)) == np.sign(repeats[:, 4:].mean(axis=1)),
                )
            ),
            eight_mean_is_independent_gate2_truth=False,
        )
        qualification_predictions = []
        for index in range(len(self.ops.schedule()["qualification"])):
            check()
            root = self.loaded(f"qualification/{index}_O.json")[1]["root"]
            if root is not None:
                qualification_predictions.append(
                    dict(
                        qualification=index,
                        features=fingerprint(root["x"]),
                        prediction=gate_model.predict(model, root["x"]),
                    )
                )
        parent_sha = {key: row["sha256"] for key, row in self.runner.evidence()["parents"].items()}
        self.checkpoint(
            GATE_PATH,
            dict(
                model=model,
                dataset_sha=dataset["dataset_sha"],
                dataset8=dataset_receipt,
                roots=COLLECTION,
                repeats=REPEATS,
                training=dataset["training"],
                repeat_matrix_thirds=dataset["repeat_matrix_thirds"],
                qualification_predictions=qualification_predictions,
                parents=parent_sha,
                feature_contract=gate_model.CONTRACT,
                source_gate2_sha=SOURCE_GATE_SHA,
                source_dataset_sha=SOURCE_DATASET_SHA,
                warm_started=False,
                eight_mean_is_independent_gate2_truth=False,
            ),
            status="PASS",
            manifest=self.ops.authority_sha("manifest"),
            dataset_sha=dataset["dataset_sha"],
            dataset8=dataset_receipt,
            parents=parent_sha,
            feature_contract=gate_model.CONTRACT,
            roots=COLLECTION,
            roots_by_parent=dataset["roots_by_parent"],
            repeats=REPEATS,
            source_gate2_sha=SOURCE_GATE_SHA,
            source_dataset_sha=SOURCE_DATASET_SHA,
            label_mean=float(np.mean(dataset["ys"])),
            diagnostics=diagnostics,
        )

    def qualify_compact(self, index: int, check: Any) -> None:
        """Run fresh compact P/E continuations and compare to unchanged full cold Q."""
        receipt, game = self.loaded(f"qualification/{index}_O.json")
        root = game["root"]
        if root is None:
            self.ops.put(f"qualification/{index}_compact.json", dict(status="NO_OPPORTUNITY"))
            return
        model, digest = self.parent_model(root["parent"])
        if digest != receipt["identity"]["model"]:
            raise ValueError("Compact qualification uses a different original parent")
        proofs = []
        seed = self.ops.seed("Q-continuation", index)
        for side in ("P", "E"):
            check()
            ref, full = self.loaded(f"qualification/{index}_{side}_cold.json")
            name = f"qualification/{index}_{side}_compact.json"
            identity = dict(
                source=receipt["sha256"],
                reference=ref["sha256"],
                side=side,
                seed=seed,
                model=digest,
                contract=COMPACT_CONTRACT,
            )
            if self.ops.exists(name):
                saved, compact = self.loaded(name)
                if saved["identity"] != identity or compact["references"] != identity:
                    raise ValueError("Existing compact Q has another full-VM reference")
            else:
                self.ops.reserve("qualification", [index, side, "compact"])
                compact = self.continue_compact(root, model, side, seed, check, identity)
                verify_compact(compact, full, self.restore_lane)
                saved = self.checkpoint(name, compact, identity=identity)
            # Independently SHA-read F bytes and compare the decoded contract again.
            recovered = self.ops.load(saved["payload"], saved["sha256"])
            verify_compact(recovered, full, self.restore_lane)
            proofs.append(saved)
        self.ops.put(
            f"qualification/{index}_compact.json",
            dict(
                status="PASS",
                source=receipt["sha256"],
                paths=2,
                proofs=proofs,
                actual_continuations=True,
                full_core_rng_opponents_next_action_equal=True,
                compact_contract=COMPACT_CONTRACT,
            ),
        )

    def evaluate(self, block: int, parent: int, seat: int, check: Any) -> None:
        """Execute all four arms on one new fixed scene, never synthesize a gate arm."""
        scene = self.ops.schedule()["evaluation"][block][seat]
        name = self.runner.eval_path(block, parent, seat)
        if self.ops.exists(name):
            return
        model, digest = self.parent_model(parent)
        g2_receipt, g2 = self.source.gate2()
        g8_receipt, g8 = self.loaded(GATE_PATH)
        gate_rows = {"G2": (g2_receipt, g2), "G8": (g8_receipt, g8)}
        receipts, games = {}, {}
        for condition in CONDITIONS:
            check()
            selected = gate_rows.get(condition)
            receipts[condition], games[condition] = self.arm(
                name.removesuffix(".json") + f"_{condition}.json",
                scene,
                parent,
                model,
                digest,
                condition,
                "evaluation",
                [block, parent, seat, condition],
                check,
                gate=selected[1]["model"] if selected is not None else None,
                gate_sha=selected[0]["sha256"] if selected is not None else None,
            )
        self.validate_quad(*(games[condition] for condition in CONDITIONS))
        self.ops.put(
            name,
            dict(
                status="PASS",
                scene=scene,
                parent=parent,
                arms=receipts,
                gates={condition: row[0]["sha256"] for condition, row in gate_rows.items()},
            ),
        )
