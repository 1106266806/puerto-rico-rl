"""Fixed visible-state sampling, action recording and independent replays."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict, deque
from typing import Any

import numpy as np

from puerto_rico.bots.cross_round_planning import public_goods_supply, theoretical_production
from puerto_rico.core.actions import ChooseRole
from puerto_rico.core.enums import DecisionKind
from puerto_rico.core.events import GoodSold, GoodsProduced, GoodsShipped
from puerto_rico.core.replay import action_to_dict, state_hash
from puerto_rico.core.visibility import serialize_view
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.crossplay import (
    _competition_ranks,
    _group_for_label,
    _player_behavior_metrics,
    _policy_for_label,
)
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.observation import policy_observation
from puerto_rico.rl.ppo import encode_policy_observation
from scripts.evaluate_stage_f21 import PUBLIC_EVENTS
from scripts.stage_f21 import ProtocolViolation, check_deadline


class RoleCompleteSampler:
    """Retain every role choice and the first/final four other focal decisions."""

    def __init__(self) -> None:
        self.first: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.roles: list[dict[str, Any]] = []
        self.last: dict[str, Any] = defaultdict(lambda: deque(maxlen=4))

    def add(
        self,
        kind: str,
        index: int,
        observation: Any,
        mask: Any,
        action: int = 0,
        round_index: int = 0,
    ) -> None:
        value = {
            "step_index": int(index),
            "decision_kind": str(kind),
            "observation": observation.copy().tolist(),
            "legal_mask": [bool(v) for v in mask],
            "action_id": int(action),
            "round_index": int(round_index),
        }
        if kind == "choose_role":
            self.roles.append(value)
        if len(self.first[kind]) < 4:
            self.first[kind].append(value)
        self.last[kind].append(value)

    def finish(self) -> list[dict[str, Any]]:
        result = {v["step_index"]: v for k in self.first for v in [*self.first[k], *self.last[k]]}
        result.update({v["step_index"]: v for v in self.roles})
        return [result[k] for k in sorted(result)]


def play_recorded_game(
    *,
    seed: int,
    focal: int,
    labels: tuple[str, ...],
    policies: dict[str, Any],
    deadline_at: float,
    trace_enabled: bool = True,
    record_trace: bool = True,
) -> dict[str, Any]:
    env = PuertoRicoEnv()
    env.reset(seed=seed)
    state = env.state
    if state is None:
        raise RuntimeError("F21 evaluation reset has no game state")
    seats = {
        seat: _policy_for_label(
            label, seed=seed, permutation_index=focal, seat=seat, model_policies=policies
        )
        for seat, label in enumerate(labels)
    }
    public_counts: Counter[str] = Counter()
    role_counts: Counter[str] = Counter()
    action_ids: list[int] = []
    sampler = RoleCompleteSampler()
    semantic_log = []
    micro_log = []
    timeline = []
    while not env.done:
        check_deadline(deadline_at)
        actor = env.agent_selection
        decision = state.pending_decision
        if decision is None:
            raise ValueError("F21 evaluation has no pending decision")
        observation = env.observe(actor)
        mask = env.action_mask(actor)
        if not any(mask):
            raise ValueError("F21 evaluation has empty action mask")
        if trace_enabled and actor == focal and decision.kind is DecisionKind.CHOOSE_ROLE:
            capacity = theoretical_production(observation)
            supply = public_goods_supply(observation)
            public_counts["focal_role_opportunities"] += 1
            if any(int(value) > 0 for value in capacity.values()):
                public_counts["with_theoretical_capacity"] += 1
            if any(min(int(capacity[good]), int(supply[good])) > 0 for good in capacity):
                public_counts["with_public_token_upper_bound"] += 1
            if state.triggered_end_conditions:
                public_counts["after_end_trigger"] += 1
            zero_mask = (False,) * env.codec.action_space_size
            others_capable = any(
                any(
                    int(value) > 0
                    for value in theoretical_production(
                        policy_observation(state, other, zero_mask)
                    ).values()
                )
                for other in range(4)
                if other != focal
            )
            if any(int(value) > 0 for value in capacity.values()) and not others_capable:
                public_counts["only_focal_has_theoretical_capacity"] += 1
        action = seats[actor].act(observation, decision, mask)
        if (
            not isinstance(action, (int, np.integer))
            or not 0 <= int(action) < len(mask)
            or not mask[int(action)]
        ):
            raise ValueError("F21 evaluation illegal action")
        if trace_enabled and actor == focal and decision.kind is DecisionKind.CHOOSE_ROLE:
            semantic = ActionCodec.decode(int(action), state)
            if not isinstance(semantic, ChooseRole):
                raise ValueError("F21 role codec mismatch")
            role_counts[str(semantic.role.value)] += 1
        before_round = int(state.round_index)
        before_events = len(state.events)
        if record_trace and actor == focal:
            sampler.add(
                decision.kind.value,
                len(action_ids),
                encode_policy_observation(observation),
                mask,
                int(action),
                int(state.round_index),
            )
        action_ids.append(int(action))
        step_result = env.step(int(action))
        if record_trace:
            micro = bool(step_result[4]["micro_step"])
            micro_log.append(micro)
            timeline.append(
                {
                    "step_index": len(action_ids) - 1,
                    "actor": actor,
                    "decision_kind": decision.kind.value,
                    "round_index": before_round,
                    "action_id": int(action),
                    "micro_step": micro,
                }
            )
            if not micro:
                if env._last_action is None:
                    raise ProtocolViolation("committed semantic action missing")
                semantic_log.append(action_to_dict(env._last_action))
        if trace_enabled:
            for event in state.events[before_events:]:
                if event.event_type in PUBLIC_EVENTS:
                    public_counts[f"event_{event.event_type.value}"] += 1
                    if getattr(event, "player", None) == focal:
                        public_counts[f"focal_event_{event.event_type.value}"] += 1
                        if isinstance(event, GoodsProduced):
                            public_counts["focal_actual_goods_produced"] += sum(
                                int(quantity) for _good, quantity in event.goods
                            )
                        elif isinstance(event, GoodSold):
                            public_counts["focal_trade_income"] += int(event.doubloons)
                        elif isinstance(event, GoodsShipped):
                            public_counts["focal_shipping_vp"] += int(event.victory_points)
    if not env.final_scores or not env.ranking_groups or env.state is None:
        raise ValueError("F21 evaluation did not reach terminal ranking")
    ranks = _competition_ranks(env.ranking_groups)
    best = max(env.final_scores.values())
    players = [
        {
            "seat": seat,
            "label": labels[seat],
            "group": _group_for_label(labels[seat]),
            "score": int(env.final_scores[seat]),
            "rank": ranks[seat],
            "first_place": ranks[seat] == 1,
            "joint_first": seat in env.ranking_groups[0],
            "score_margin": int(env.final_scores[seat] - best),
            "behavior": _player_behavior_metrics(state, seat),
        }
        for seat in range(4)
    ]
    trace: dict[str, Any] | None = None
    if record_trace:
        trace = {
            "schema": 1,
            "engine_version": state.config.engine_version,
            "ruleset_version": state.config.ruleset_version,
            "action_schema_version": state.config.action_schema_version,
            "observation_schema_version": state.config.observation_schema_version,
            "initial_governor": state.initial_governor,
            "end_conditions": sorted(state.triggered_end_conditions),
            "visibility_scope": "FOCAL_RULES_VISIBLE_INTERNAL_REPLAY",
            "seed": seed,
            "focal": focal,
            "labels": list(labels),
            "action_ids": action_ids,
            "micro_steps": micro_log,
            "timeline": timeline,
            "semantic_actions": semantic_log,
            "samples": sampler.finish(),
            "public_events": serialize_view(state, focal)["events"],
            "terminal_digest": state_hash(state),
        }
    return {
        "trace": trace,
        "players": players,
        "terminal_digest": state_hash(state),
        "action_digest": hashlib.sha256(json.dumps(action_ids).encode()).hexdigest(),
        "decisions": len(action_ids),
        "semantic_actions": len(state.semantic_actions),
        "rounds": int(state.round_index),
        "public_opportunities": dict(public_counts),
        "role_counts": dict(role_counts),
        "rng_state_digest": hashlib.sha256(repr(state.rng.getstate()).encode()).hexdigest(),
    }


def verify_replay(trace: dict[str, Any], deadline: float) -> dict[str, Any]:
    env = PuertoRicoEnv()
    env.reset(seed=int(trace["seed"]))
    if env.state is None:
        raise ProtocolViolation("replay initial state missing")
    if (
        any(
            trace.get(k) != getattr(env.state.config, k)
            for k in (
                "engine_version",
                "ruleset_version",
                "action_schema_version",
                "observation_schema_version",
            )
        )
        or trace.get("initial_governor") != env.state.initial_governor
    ):
        raise ProtocolViolation("replay schema/engine identity differs")
    semantics = []
    micros = []
    timeline = []
    groups: dict[str, list[int]] = {}
    if any(type(x["step_index"]) is not int for x in trace["samples"]):
        raise ProtocolViolation("noninteger fixed sample index")
    sample_map = {x["step_index"]: x for x in trace["samples"]}
    if len(sample_map) != len(trace["samples"]):
        raise ProtocolViolation("duplicate fixed sample index")
    for step_index, action in enumerate(trace["action_ids"]):
        check_deadline(deadline)
        if env.state is None or env.state.pending_decision is None:
            raise ProtocolViolation("replay decision missing")
        actor = env.agent_selection
        kind = env.state.pending_decision.kind.value
        if actor == trace["focal"]:
            groups.setdefault(kind, []).append(step_index)
        if step_index in sample_map:
            saved = sample_map[step_index]
            encoded = encode_policy_observation(env.observe(actor))
            if (
                actor != trace["focal"]
                or saved["decision_kind"] != kind
                or saved["action_id"] != int(action)
                or saved["round_index"] != env.state.round_index
                or not np.array_equal(np.asarray(saved["observation"], dtype=np.float32), encoded)
                or tuple(saved["legal_mask"]) != env.action_mask(actor)
            ):
                raise ProtocolViolation("visible replay observation/mask differs")
        before_round = int(env.state.round_index)
        result = env.step(int(action))
        micro = bool(result[4]["micro_step"])
        micros.append(micro)
        timeline.append(
            {
                "step_index": step_index,
                "actor": actor,
                "decision_kind": kind,
                "round_index": before_round,
                "action_id": int(action),
                "micro_step": micro,
            }
        )
        if not micro:
            if env._last_action is None:
                raise ProtocolViolation("replay semantic action missing")
            semantics.append(action_to_dict(env._last_action))
    expected_steps = sorted(
        {
            i
            for kind, ids in groups.items()
            for i in (ids if kind == "choose_role" else [*ids[:4], *ids[-4:]])
        }
    )
    if list(sample_map) != expected_steps:
        raise ProtocolViolation("fixed role/first/final trace sample set differs")
    if (
        not env.done
        or env.state is None
        or state_hash(env.state) != trace["terminal_digest"]
        or semantics != trace["semantic_actions"]
        or micros != trace["micro_steps"]
        or timeline != trace["timeline"]
        or json.dumps(
            serialize_view(env.state, trace["focal"])["events"], sort_keys=True, allow_nan=False
        )
        != json.dumps(trace["public_events"], sort_keys=True, allow_nan=False)
        or sorted(env.state.triggered_end_conditions) != trace["end_conditions"]
    ):
        raise ProtocolViolation("RL/semantic replay differs")
    # Replay semantic actions directly through the engine, independent of adapter micros.
    from puerto_rico.core.engine import apply_action, new_game
    from puerto_rico.core.model import GameConfig
    from puerto_rico.core.replay import action_from_dict

    state = new_game(GameConfig(), seed=int(trace["seed"]))
    for item in semantics:
        check_deadline(deadline)
        apply_action(state, action_from_dict(item))
    if state_hash(state) != trace["terminal_digest"]:
        raise ProtocolViolation("independent semantic terminal differs")
    return {
        "status": "PASS",
        "actions": len(micros),
        "semantic_actions": len(semantics),
        "terminal_digest": trace["terminal_digest"],
    }


def shadow_samples(
    trace: dict[str, Any], policies: dict[str, Any], deadline: float
) -> list[dict[str, Any]]:
    from puerto_rico.rl.ppo import require_torch
    from scripts.f42_statistics import legal_greedy
    from scripts.stage_f30 import legal_log_probs, parent_kl_rows

    torch = require_torch()
    samples = trace["samples"]
    if not samples:
        return []
    observations = torch.tensor([s["observation"] for s in samples], dtype=torch.float32)
    masks = torch.tensor([s["legal_mask"] for s in samples], dtype=torch.bool)
    probs = {}
    logps = {}
    with torch.inference_mode():
        for name, policy in policies.items():
            check_deadline(deadline)
            logits, _ = policy.model(observations.to(policy.device))
            if not torch.isfinite(logits).all():
                raise FloatingPointError("shadow model nonfinite")
            logp = legal_log_probs(logits, masks.to(policy.device)).cpu()
            logps[name] = logp
            probs[name] = logp.exp()
    if "H" not in policies:
        raise ProtocolViolation("H shadow reference missing")
    result = []
    for name in policies:
        if name == "H":
            continue
        with torch.inference_mode():
            # Passing legal log-probabilities as logits preserves the distribution.
            rows = parent_kl_rows(logps[name], logps["H"], masks)
            if not torch.isfinite(rows).all() or (rows < -1e-5).any():
                raise FloatingPointError("invalid shadow KL")
        for i, s in enumerate(samples):
            legal = [j for j, v in enumerate(s["legal_mask"]) if v]
            result.append(
                {
                    "model_id": name,
                    "step_index": s["step_index"],
                    "decision_kind": s["decision_kind"],
                    "round_index": s["round_index"],
                    "legal_ids": legal,
                    "H_probabilities": probs["H"][i, legal].tolist(),
                    "candidate_probabilities": probs[name][i, legal].tolist(),
                    "H_to_candidate_kl": float(rows[i]),
                    "greedy_disagreement": int(legal_greedy(logps["H"][i], masks[i]))
                    != int(legal_greedy(logps[name][i], masks[i])),
                    "actual_action": s["action_id"],
                    "H_actual_probability": float(probs["H"][i, s["action_id"]]),
                    "candidate_actual_probability": float(probs[name][i, s["action_id"]]),
                }
            )
    return result
