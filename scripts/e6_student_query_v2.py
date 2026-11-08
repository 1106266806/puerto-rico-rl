"""Versioned E6 peek/real-action/resolve transactions; no core rule changes."""

from __future__ import annotations

import copy
import hashlib
import json
import pickle

from puerto_rico.core.engine import apply_action
from puerto_rico.core.replay import action_from_dict, action_to_dict, state_hash
from puerto_rico.core.visibility import serialize_view
from puerto_rico.rl import expert_pool_p2_state as typed
from puerto_rico.rl.expert_pool_storage_v2 import FrozenExpert, State
from scripts.e6_student_digest import typed_digest
from scripts.e6_student_effects import INTENT, EffectAudit, rejected
from scripts.e6_student_query import seed as seed
from scripts.p2_transactions import fingerprint

CONTRACT = "e6-semantic-query-transaction-v2"


def semantic_start(env):
    """Env.observe eagerly initializes the next micro-plan at index zero."""
    return env._micro is None or getattr(env._micro, "index", -1) == 0


class SemanticQuery:
    """One seat owns one pending complete-semantic suggestion and its effects."""

    def __init__(self, assets, seat, initial_seed, generation=0):
        self.assets, self.seat = assets, seat
        self.generation, self.sequence = generation, 0
        self.observer = FrozenExpert(assets, "E6", initial_seed, seat)
        self.scratch = FrozenExpert(assets, "E6", initial_seed, seat)
        for bot in (self.observer, self.scratch):
            State.compact(bot)
        self.pending, self.last, self.intent_owner = None, None, None
        self.generating = None

    def notify(self, state):
        if self.pending is not None or self.generating is not None:
            raise ValueError("unresolved E6 transaction before public advance")
        self.observer.notify(state)

    def peek(self, env, check=lambda: None, on_micro=None):
        if env.agent_selection != self.seat or env.done or not semantic_start(env):
            raise ValueError("query requires focal semantic start")
        # StrEnum fields are legal JSON values but the exact typed fingerprint
        # rejects enum objects. Normalize only the public identity projection.
        public = json.loads(json.dumps(serialize_view(env.state, self.seat)))
        key = fingerprint((self.generation, self.sequence, self.seat, public))
        if self.pending is not None:
            if self.pending["key"] != key:
                raise ValueError("conflicting E6 query input")
            return copy.deepcopy(self.pending["suggestion"])
        pre = typed.capture(self.observer)
        before = typed_digest(pre)
        raw_env = pickle.dumps(env, protocol=5)
        progress = self.generating
        if progress is not None and progress["key"] != key:
            raise ValueError("conflicting partial E6 query input")
        shadow = pickle.loads(progress["shadow"] if progress else raw_env)
        typed.restore(self.scratch, progress["scratch"] if progress else pre)
        self.scratch._e6_effect_failure = None
        steps = copy.deepcopy(progress["steps"]) if progress else []
        kind = env.state.pending_decision.kind.value
        with EffectAudit(self.scratch) as audit:
            if progress is not None:
                audit.synced = progress["synced"]
                audit.journal = copy.deepcopy(progress["journal"])
            while True:
                check()
                mask = shadow.action_mask()
                decision = shadow.state.pending_decision
                # No complete env or hidden state crosses the teacher interface.
                view = serialize_view(shadow.state, self.seat)
                selected = self.scratch.act(view, decision, mask)
                if not mask[selected]:
                    raise ValueError("illegal teacher suggestion")
                steps.append(dict(action=selected, forced=sum(mask) == 1))
                _, _, _, _, info = shadow.step(selected)
                if not info["micro_step"]:
                    break
                if len(steps) > shadow._micro.max_steps:
                    raise ValueError("query micro-plan safety bound")
                if on_micro is not None:
                    self.generating = dict(
                        key=key,
                        before=before,
                        shadow=pickle.dumps(shadow, protocol=5),
                        scratch=typed.capture(self.scratch),
                        synced=audit.synced,
                        journal=copy.deepcopy(audit.journal),
                        steps=copy.deepcopy(steps),
                    )
                    if on_micro(self) is not True:
                        on_micro = None
            post = typed.capture(self.scratch)
            synced, journal = audit.synced, audit.journal
        if synced is None or post["vm"]["queue"] != ("list", []) or post["queue_decision"]:
            raise ValueError("incomplete E6 query synchronization/queue")
        if typed_digest(typed.capture(self.observer)) != before:
            raise ValueError("query changed persistent observer")
        if pickle.dumps(env, protocol=5) != raw_env:
            raise ValueError("query changed live environment")
        uid = fingerprint((CONTRACT, key, before))
        suggestion = dict(uid=uid, action=action_to_dict(shadow._last_action), micro=steps)
        self.pending = dict(
            key=key,
            uid=uid,
            pre=pre,
            synced=synced,
            post=post,
            journal=journal,
            suggestion=suggestion,
            kind=kind,
            before_hash=state_hash(env.state),
            before_events=len(env.state.events),
            owner=copy.deepcopy(self.intent_owner),
            before_state=pickle.dumps(env.state, protocol=5),
            before_env=raw_env,
        )
        self.generating = None
        return copy.deepcopy(suggestion)

    suggest = peek

    def resolve(self, env, uid):
        """Read the authoritative completed action; never accept an unexecuted label."""
        if not semantic_start(env) or env._last_action is None:
            raise ValueError("real semantic action not committed")
        actual = action_to_dict(env._last_action)
        receipt = dict(
            action=actual, state_hash=state_hash(env.state), events=len(env.state.events)
        )
        if self.last is not None and self.last["uid"] == uid:
            if self.last["receipt"] != receipt:
                raise ValueError("conflicting repeated resolve")
            return copy.deepcopy(self.last)
        tx = self.pending
        if tx is None or tx["uid"] != uid:
            raise ValueError("stale or missing E6 transaction")
        if receipt["state_hash"] == tx["before_hash"] or receipt["events"] <= tx["before_events"]:
            raise ValueError("real semantic action lacks engine commit")
        replay = pickle.loads(tx["before_state"])
        apply_action(replay, action_from_dict(actual))
        if state_hash(replay) != receipt["state_hash"]:
            raise ValueError("receipt is not this transaction's single real action")
        accepted = actual == tx["suggestion"]["action"]
        state = (
            tx["post"]
            if accepted
            else rejected(tx["pre"], tx["synced"], tx["post"], tx["journal"], tx["kind"])
        )
        intent = state["vm"]["globals"][INTENT]["data"]
        writes = [r for r in tx["journal"] if r["category"] == "intent"]
        owner = copy.deepcopy(tx["owner"])
        if intent == ("str", ""):
            owner = None
        elif accepted and writes and tx["kind"] == "choose_role":
            target = {
                "settler": "choose_plantation_or_quarry",
                "builder": "choose_building_or_pass",
            }
            role = actual["role"]
            if role not in target:
                raise ValueError("unclassified E6 intent producer role")
            owner = dict(uid=uid, target=target[role], round=env.state.round_index, role=role)
        if intent != ("str", "") and owner is None:
            raise ValueError("E6 intent has no trusted producer")
        if not accepted and owner is not None and tx["kind"] == owner["target"]:
            state = copy.deepcopy(state)
            state["vm"]["globals"][INTENT]["data"] = ("str", "")
            owner = None
        if (
            not accepted
            and owner is not None
            and tx["kind"] == "hacienda_option"
            and actual["action_type"] == "use_hacienda"
            and owner["target"] == "choose_plantation_or_quarry"
        ):
            player = serialize_view(env.state, self.seat)["players"][self.seat]
            if len(player["plantations"]) + len(player["quarries"]) == 12:
                state = copy.deepcopy(state)
                state["vm"]["globals"][INTENT]["data"] = ("str", "")
                owner = None
        # Validate on the private scratch before publishing any persistent state.
        typed.restore(self.scratch, state)
        typed.restore(self.observer, state)
        self.intent_owner = owner
        self.last = dict(
            uid=uid, receipt=receipt, accepted=accepted, teacher_sha=typed_digest(state)
        )
        self.pending = None
        self.sequence += 1
        return copy.deepcopy(self.last)

    def snapshot(self):
        return copy.deepcopy(
            dict(
                contract=CONTRACT,
                seat=self.seat,
                generation=self.generation,
                sequence=self.sequence,
                teacher=typed.capture(self.observer),
                pending=self.pending,
                generating=self.generating,
                last=self.last,
                intent_owner=self.intent_owner,
                failure=copy.deepcopy(getattr(self.scratch, "_e6_effect_failure", None)),
            )
        )

    def restore(self, value):
        expected = {
            "contract",
            "seat",
            "generation",
            "sequence",
            "teacher",
            "pending",
            "last",
            "intent_owner",
            "failure",
            "generating",
        }
        if type(value) is not dict or set(value) != expected or value["contract"] != CONTRACT:
            raise ValueError("E6 transaction schema mismatch")
        if value["seat"] != self.seat or type(value["seat"]) is not int:
            raise ValueError("E6 transaction seat mismatch")
        if value["failure"] is not None:
            raise ValueError("failed teacher transaction requires engineering review")
        for key in ("generation", "sequence"):
            if type(value[key]) is not int or value[key] < 0:
                raise ValueError("E6 transaction cursor mismatch")
        pending = value["pending"]
        if pending is not None and value["generating"] is not None:
            raise ValueError("conflicting pending and generating transaction")
        if pending is not None:
            required = {
                "key",
                "uid",
                "pre",
                "synced",
                "post",
                "journal",
                "suggestion",
                "kind",
                "before_hash",
                "before_events",
                "owner",
                "before_state",
                "before_env",
            }
            if type(pending) is not dict or set(pending) != required:
                raise ValueError("incomplete pending transaction")
            for name in ("pre", "synced", "post"):
                typed.restore(self.scratch, pending[name])
            if typed_digest(pending["pre"]) != typed_digest(value["teacher"]):
                raise ValueError("pending teacher base mismatch")
            expected_uid = fingerprint((CONTRACT, pending["key"], typed_digest(pending["pre"])))
            if pending["uid"] != expected_uid or pending["suggestion"]["uid"] != expected_uid:
                raise ValueError("pending transaction UID mismatch")
            if state_hash(pickle.loads(pending["before_state"])) != pending["before_hash"]:
                raise ValueError("pending engine base mismatch")
        progress = value["generating"]
        if progress is not None:
            if set(progress) != {
                "key",
                "before",
                "shadow",
                "scratch",
                "synced",
                "journal",
                "steps",
            }:
                raise ValueError("incomplete generating transaction")
            if progress["before"] != typed_digest(value["teacher"]):
                raise ValueError("partial query teacher base mismatch")
            for name in ("scratch", "synced"):
                typed.restore(self.scratch, progress[name])
            if semantic_start(pickle.loads(progress["shadow"])):
                raise ValueError("partial teacher plan has no nonzero cursor")
        typed.restore(self.scratch, value["teacher"])
        typed.restore(self.observer, value["teacher"])
        self.scratch._e6_effect_failure = None
        for key in ("generation", "sequence", "pending", "last", "intent_owner", "generating"):
            setattr(self, key, copy.deepcopy(value[key]))

    def reset(self, initial_seed):
        self.__init__(self.assets, self.seat, initial_seed, self.generation + 1)


def public_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
