"""Recoverable real game and query transaction, including both micro cursors."""

from __future__ import annotations

import copy
import pickle
from collections.abc import Callable
from typing import Any

import torch

from puerto_rico.core.replay import state_hash
from scripts import e6_student_rev02_ops as ops
from scripts.e6_student_data import actor_semantic, joint, labels, restore_joint, scene
from scripts.e6_student_query import seed
from scripts.e6_student_rev02_parity import Lane
from scripts.p2_transactions import fingerprint


class Game:
    """One frozen collection actor; checkpoints never pickle a live teacher/model."""

    def __init__(
        self, spec: dict[str, Any], model: Any, mode: str = "H_role", teacher_acts: bool = False
    ) -> None:
        self.validate_scene(spec)
        if mode not in {"H_role", "sample", "argmax"} or type(teacher_acts) is not bool:
            raise ValueError("game action mode/teacher ownership mismatch")
        self.lane = Lane(spec, True)
        self.model, self.mode, self.teacher_acts = model, mode, teacher_acts
        self.model_sha = fingerprint(model.state_dict()) if model is not None else "E6"
        self.rng = torch.Generator(device="cpu").manual_seed(
            seed(
                "focal",
                spec["stream"],
                spec["episode"],
                spec["seat"],
            )
        )
        self.candidates: list[dict[str, Any]] = []
        self.pending_label: dict[str, Any] | None = None
        self.need_advance = False

    @staticmethod
    def validate_scene(spec: dict[str, Any]) -> None:
        for name in ("episode", "parent", "collection_round", "seat", "seed"):
            if type(spec.get(name)) is not int:
                raise ValueError("game scene identity type mismatch")
        pieces = spec.get("stream", "").split("/")
        if len(pieces) != 4 or pieces[0] != ops.TASK or pieces[1] not in {"Q", "G", "train"}:
            raise ValueError("game scene domain mismatch")
        if spec["collection_round"] not in (range(4) if pieces[1] == "train" else (0,)):
            raise ValueError("game scene round outside registered window")
        if spec["episode"] not in range(8 if pieces[1] == "Q" else 128):
            raise ValueError("game scene episode outside registered budget")
        expected = scene(
            pieces[1], spec["parent"], spec["collection_round"], spec["episode"], spec["table"]
        )
        if spec != expected:
            raise ValueError("game scene schedule identity mismatch")

    def snapshot(self) -> dict[str, Any]:
        return dict(
            contract="e6-real-game-transaction-v2",
            joint=joint(self.lane, self.rng),
            model_sha=self.model_sha,
            mode=self.mode,
            teacher_acts=self.teacher_acts,
            candidates=copy.deepcopy(self.candidates),
            pending_label=copy.deepcopy(self.pending_label),
            need_advance=self.need_advance,
        )

    @classmethod
    def restore(cls, value: dict[str, Any], model: Any, expected_spec: dict[str, Any]) -> Game:
        expected = {
            "contract",
            "joint",
            "model_sha",
            "mode",
            "teacher_acts",
            "candidates",
            "pending_label",
            "need_advance",
        }
        if (
            type(value) is not dict
            or set(value) != expected
            or value["contract"] != "e6-real-game-transaction-v2"
        ):
            raise ValueError("game recovery schema mismatch")
        actual_sha = fingerprint(model.state_dict()) if model is not None else "E6"
        if value["model_sha"] != actual_sha or value["mode"] not in {"H_role", "sample", "argmax"}:
            raise ValueError("game recovery actor identity mismatch")
        if type(value["teacher_acts"]) is not bool or type(value["need_advance"]) is not bool:
            raise ValueError("game recovery flag type mismatch")
        if value["joint"]["lane"]["spec"] != expected_spec:
            raise ValueError("game recovery domain/parent/round/scene mismatch")
        obj = cls.__new__(cls)
        obj.lane, obj.rng = restore_joint(value["joint"])
        cls.validate_scene(obj.lane.spec)
        if obj.lane.env.state is None or obj.lane.env.state.seed != obj.lane.spec["seed"]:
            raise ValueError("game hidden RNG seed identity mismatch")
        obj.model, obj.model_sha = model, actual_sha
        for key in ("mode", "teacher_acts", "candidates", "pending_label", "need_advance"):
            setattr(obj, key, copy.deepcopy(value[key]))
        query = obj.lane.query
        if query is None:
            raise ValueError("restored game lacks its teacher observer")
        if obj.need_advance and (query.pending is not None or query.generating is not None):
            raise ValueError("advance flag conflicts with unresolved teacher")
        return obj

    def step(
        self,
        check: Callable[[], Any] = lambda: None,
        checkpoint: Callable[[str, Game], Any] | None = None,
    ) -> None:
        lane, q = self.lane, self.lane.query
        if q is None or lane.env.state is None:
            raise ValueError("game requires an initialized teacher and engine")

        def emit(site: str) -> Any:
            return checkpoint(site, self) if checkpoint is not None else False

        if self.need_advance:
            lane.advance()
            self.need_advance = False
        if lane.env.done:
            return
        check()
        # A crash after teacher settlement but before candidate publication must
        # finish publication, not open another query against the same action.
        settled = (
            self.pending_label is not None
            and q.pending is None
            and q.last is not None
            and q.last["uid"] == self.pending_label["uid"]
        )
        if not settled:
            if q.pending is None:
                if q.generating is None:
                    lane.notify()
                emit("before_query")
                suggestion = q.peek(
                    lane.env,
                    check,
                    on_micro=(lambda query: emit("teacher_micro"))
                    if checkpoint is not None
                    else None,
                )
                emit("after_query")
            else:
                suggestion = copy.deepcopy(q.pending["suggestion"])
            tx = q.pending
            if tx is None:
                raise ValueError("teacher did not publish its complete transaction")
            if self.pending_label is None:
                original = pickle.loads(tx["before_env"])
                self.pending_label = labels(original, suggestion)
                spec = lane.spec
                self.pending_label.update(
                    game=(spec["stream"], spec["episode"], spec["seat"]),
                    semantic_sequence=lane.decision_sequence,
                    round=original.state.round_index,
                )
            emit("before_action")
            if state_hash(lane.env.state) == tx["before_hash"]:
                if self.teacher_acts:
                    cursor = lane.env._micro.index if lane.env._micro is not None else 0
                    for item in suggestion["micro"][cursor:]:
                        check()
                        lane.step(item["action"])
                        if not lane.last_semantic_commit:
                            emit("student_micro")
                else:
                    actor_semantic(
                        lane,
                        self.model,
                        self.rng,
                        self.mode,
                        check,
                        on_micro=(lambda lane: emit("student_micro"))
                        if checkpoint is not None
                        else None,
                    )
            emit("after_action")
            q.resolve(lane.env, suggestion["uid"])
            emit("after_resolve")
        last = q.last
        if self.pending_label is None or last is None:
            raise ValueError("semantic settlement lacks its label/receipt")
        self.pending_label["accepted"] = last["accepted"]
        self.pending_label["actual_action"] = copy.deepcopy(last["receipt"]["action"])
        self.candidates.append(self.pending_label)
        self.pending_label = None
        self.need_advance = True
        emit("after_settlement")
        lane.advance()
        self.need_advance = False

    def run(
        self,
        check: Callable[[], Any] = lambda: None,
        checkpoint: Callable[[str, Game], Any] | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        while not self.lane.env.done or self.need_advance:
            self.step(check, checkpoint)
        result = self.lane.result()
        query = self.lane.query
        if query is None:
            raise ValueError("terminal game lost its teacher")
        result.update(
            student_rng=self.rng.get_state(),
            teacher=query.snapshot(),
            candidate_count=len(self.candidates),
            model_sha=self.model_sha,
        )
        return result, self.candidates
