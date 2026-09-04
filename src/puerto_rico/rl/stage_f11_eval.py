"""Paired evaluation and fixed-prefix diagnostics for Stage F.11."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from puerto_rico.bots.base import Policy
from puerto_rico.core.decisions import ActionMask, DecisionRequest
from puerto_rico.rl.compact_observation_contract import (
    C9_CANDIDATE_ID,
    C11_CANDIDATE_ID,
    build_compact_policy,
    encode_compact_observation,
)
from puerto_rico.rl.crossplay import load_model_policies, play_assigned_game
from puerto_rico.rl.ppo import (
    PPOConfig,
    configure_torch_threads,
    encode_policy_observation,
    load_checkpoint,
    require_torch,
    select_masked_action,
)
from puerto_rico.rl.stage_f4_eval import (
    F4_MILESTONE_PROTOCOLS,
    protocol_assignments,
    summarize_f4_protocols,
)


class F11ModelPolicy(Policy):
    """Deterministic checkpoint policy with an explicit F11 encoder."""

    def __init__(self, model: Any, device: str, representation: str) -> None:
        self.model = model
        self.device = device
        self.representation = representation
        self.model.eval()

    def encode(self, observation: Mapping[str, Any]) -> np.ndarray[Any, Any]:
        if self.representation in {"formal-v2", "v2"}:
            return encode_policy_observation(observation)
        if self.representation in {"compact-c11", "c11"}:
            return encode_compact_observation(observation, C11_CANDIDATE_ID, validate=False)
        if self.representation in {"compact-c9", "c9"}:
            return encode_compact_observation(observation, C9_CANDIDATE_ID, validate=False)
        raise ValueError(f"unknown F11 representation {self.representation!r}")

    def outputs(
        self, observation: Mapping[str, Any], legal_action_mask: ActionMask
    ) -> tuple[np.ndarray[Any, Any], float, np.ndarray[Any, Any]]:
        torch = require_torch()
        encoded = self.encode(observation)
        tensor = torch.as_tensor(encoded, dtype=torch.float32, device=self.device).unsqueeze(0)
        mask = torch.as_tensor(legal_action_mask, dtype=torch.bool, device=self.device).unsqueeze(0)
        with torch.inference_mode():
            logits, value = self.model(tensor)
            masked = torch.where(mask, logits, torch.full_like(logits, -1.0e9))
            probabilities = torch.softmax(masked, dim=-1)[0].detach().cpu().numpy()
            raw_logits = logits[0].detach().cpu().numpy()
            scalar_value = float(value[0].detach().cpu())
        if not np.isfinite(raw_logits).all() or not math.isfinite(scalar_value):
            raise FloatingPointError("F11 evaluation produced NaN or Inf")
        return raw_logits, scalar_value, probabilities

    def act(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_action_mask: ActionMask,
    ) -> int:
        del decision
        torch = require_torch()
        encoded = self.encode(observation)
        tensor = torch.as_tensor(encoded, dtype=torch.float32, device=self.device).unsqueeze(0)
        mask = torch.as_tensor(legal_action_mask, dtype=torch.bool, device=self.device).unsqueeze(0)
        with torch.inference_mode():
            logits, _value = self.model(tensor)
            action, _log_prob, _entropy = select_masked_action(logits, mask, deterministic=True)
        return int(action[0].item())


def _load_config(path: str | Path) -> PPOConfig:
    payload: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


def load_f11_model_policies(
    payloads: Sequence[Mapping[str, str]],
) -> dict[str, Policy]:
    """Load formal V2, C11, C9, and ordinary frozen pool policies."""

    torch = require_torch()
    policies: dict[str, Policy] = {}
    standard: list[dict[str, str]] = []
    for raw in payloads:
        representation = str(raw.get("representation", "formal-v2"))
        if representation in {"compact-c11", "c11", "compact-c9", "c9"}:
            config = _load_config(raw["config"])
            configure_torch_threads(config.torch_num_threads)
            candidate_id = (
                C11_CANDIDATE_ID if representation in {"compact-c11", "c11"} else C9_CANDIDATE_ID
            )
            model = build_compact_policy(config, candidate_id).to(config.device)
            optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
            load_checkpoint(raw["checkpoint"], model, optimizer, config)
            policies[str(raw["id"])] = F11ModelPolicy(model, config.device, representation)
        else:
            standard.append(dict(raw))
    if standard:
        standard_policies = load_model_policies(standard)
        policies.update(
            {
                identifier: F11ModelPolicy(policy.model, policy.device, "formal-v2")
                for identifier, policy in standard_policies.items()
            }
        )
    return policies


def _replace_current(labels: Sequence[str], label: str) -> tuple[str, ...]:
    return tuple(label if item == "E" else item for item in labels)


def _eval_chunk(
    items: Sequence[tuple[str, int, int, tuple[str, ...]]],
    model_payloads: Sequence[Mapping[str, str]],
) -> list[dict[str, Any]]:
    models = load_f11_model_policies(model_payloads)
    rows: list[dict[str, Any]] = []
    for protocol, seed, permutation_index, labels in items:
        row = play_assigned_game(
            seed=seed,
            permutation_index=permutation_index,
            labels=labels,
            model_policies=models,  # type: ignore[arg-type]
        )
        row["_f11_protocol"] = protocol
        rows.append(row)
    return rows


def _run_items(
    items: Sequence[tuple[str, int, int, tuple[str, ...]]],
    payloads: Sequence[Mapping[str, str]],
    workers: int,
) -> list[dict[str, Any]]:
    if not items:
        return []
    worker_count = min(max(1, workers), len(items))
    if worker_count == 1:
        return _eval_chunk(items, payloads)
    chunks = tuple(tuple(items[index::worker_count]) for index in range(worker_count))
    rows: list[dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=worker_count) as executor:
        for result in executor.map(_eval_chunk, chunks, (tuple(payloads),) * worker_count):
            rows.extend(result)
    return rows


def run_f11_protocols(
    *,
    seeds: Sequence[int],
    protocols: Sequence[str],
    candidate_checkpoint: str | Path,
    candidate_representation: str,
    baseline_checkpoint: str | Path,
    baseline_representation: str,
    base_config: str | Path,
    frozen_payloads: Sequence[Mapping[str, str]],
    workers: int = 1,
) -> dict[str, dict[str, Any]]:
    """Run paired candidate/baseline tables with identical assignments."""

    if not seeds or not protocols:
        raise ValueError("F11 evaluation requires seeds and protocols")
    assignments = {str(protocol): protocol_assignments(str(protocol)) for protocol in protocols}
    candidate_items = tuple(
        (protocol, int(seed), permutation_index, labels)
        for protocol, protocol_seats in assignments.items()
        for seed in seeds
        for permutation_index, labels in enumerate(protocol_seats)
    )
    baseline_items = tuple(
        (protocol, seed, permutation_index, _replace_current(labels, "BASELINE"))
        for protocol, seed, permutation_index, labels in candidate_items
    )
    candidate_payloads = tuple(
        [
            {
                "id": "E",
                "checkpoint": str(candidate_checkpoint),
                "config": str(base_config),
                "representation": candidate_representation,
            },
            *[dict(item) for item in frozen_payloads],
        ]
    )
    baseline_payloads = tuple(
        [
            {
                "id": "BASELINE",
                "checkpoint": str(baseline_checkpoint),
                "config": str(base_config),
                "representation": baseline_representation,
            },
            *[dict(item) for item in frozen_payloads],
        ]
    )
    candidate_rows_all = _run_items(candidate_items, candidate_payloads, workers)
    baseline_rows_all = _run_items(baseline_items, baseline_payloads, workers)
    output: dict[str, dict[str, Any]] = {}
    for protocol, protocol_seats in assignments.items():
        candidate_rows = [
            {key: value for key, value in row.items() if key != "_f11_protocol"}
            for row in candidate_rows_all
            if row.get("_f11_protocol") == protocol
        ]
        baseline_rows = [
            {key: value for key, value in row.items() if key != "_f11_protocol"}
            for row in baseline_rows_all
            if row.get("_f11_protocol") == protocol
        ]
        candidate_rows.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"])))
        baseline_rows.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"])))
        if len(candidate_rows) != len(baseline_rows):
            raise RuntimeError(f"paired F11 table length mismatch for {protocol}")
        output[protocol] = {
            "assignments": [list(item) for item in protocol_seats],
            "candidate_rows": candidate_rows,
            "baseline_rows": baseline_rows,
        }
    return output


def summarize_f11_protocols(
    raw: Mapping[str, Mapping[str, Any]],
    *,
    bootstrap_replicates: int = 500,
    bootstrap_seed: int = 136_000_000,
) -> dict[str, dict[str, Any]]:
    """Use the audited F4/F7 public metric definitions unchanged."""

    return summarize_f4_protocols(
        raw,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )


def _delta(summary: Mapping[str, Any]) -> Mapping[str, Any]:
    value = summary.get("deltas", {})
    return value if isinstance(value, Mapping) else {}


def non_regressed(delta: Mapping[str, Any]) -> bool:
    """Apply the F11 practical non-regression thresholds."""

    return (
        float(delta.get("first_place_delta", -math.inf)) >= -0.03
        and float(delta.get("average_rank_improvement", -math.inf)) >= -0.10
        and float(delta.get("average_score_margin_delta", -math.inf)) >= -1.5
    )


def improved(delta: Mapping[str, Any]) -> bool:
    """Apply the F11 practical improvement rule."""

    return (
        float(delta.get("first_place_delta", 0.0)) >= 0.03
        or float(delta.get("average_rank_improvement", 0.0)) >= 0.10
        or float(delta.get("average_score_margin_delta", 0.0)) >= 1.5
    )


def representation_gate(
    summaries: Mapping[str, Mapping[str, Any]],
    *,
    health_pass: bool = True,
    sample_pass: bool = True,
    recovery_pass: bool = True,
    determinism_pass: bool = True,
) -> dict[str, Any]:
    """Classify one candidate-vs-V2 table under the F11 representation gate."""

    normalized = {
        (name.replace("H", "M", 1) if str(name).startswith("H") else str(name)): value
        for name, value in summaries.items()
    }
    mixed = (
        "M7_S_OLD_SLD_QB",
        "M8_S_NEW_SLD_QB",
        "M9_S_OLD_QB_HHE",
        "M10_S_NEW_QB_HHE",
        "M11_S_OLD_SLD_HHE",
        "M12_S_NEW_SLD_HHE",
    )
    new_mixed = ("M8_S_NEW_SLD_QB", "M10_S_NEW_QB_HHE", "M12_S_NEW_SLD_HHE")
    controls = ("M1_RRR", "M2_SSS", "M3_D0_3", "M4_ABC", "M13_EXPERT_TRIPLE")
    deltas = {name: dict(_delta(normalized.get(name, {}))) for name in (*mixed, *controls)}
    present = all(name in normalized for name in (*mixed, *controls))
    mixed_improvements = {name: improved(deltas[name]) for name in mixed}
    mixed_nonregression = {name: non_regressed(deltas[name]) for name in mixed}
    new_improvements = {name: improved(deltas[name]) for name in new_mixed}
    control_nonregression = {name: non_regressed(deltas[name]) for name in controls}
    checks = {
        "all_protocols_present": present,
        "controls_non_regressed": all(control_nonregression.values()),
        "mixed_improvement_count": sum(mixed_improvements.values()) >= 4,
        "mixed_remaining_non_regressed": all(
            mixed_improvements[name] or mixed_nonregression[name] for name in mixed
        ),
        "new_mixed_improvement_count": sum(new_improvements.values()) >= 2,
        "new_mixed_remaining_non_regressed": all(
            new_improvements[name] or non_regressed(deltas[name]) for name in new_mixed
        ),
        "health": health_pass,
        "sample_accounting": sample_pass,
        "recovery": recovery_pass,
        "determinism": determinism_pass,
    }
    evidence_pass = all(checks.values())
    nonreg_partial = (
        present
        and checks["controls_non_regressed"]
        and all(mixed_nonregression.values())
        and all(non_regressed(deltas[name]) for name in new_mixed)
    )
    status = (
        "REPRESENTATION_PASS"
        if evidence_pass
        else "REPRESENTATION_PARTIAL"
        if nonreg_partial
        else "REPRESENTATION_FAIL"
    )
    return {
        "status": status,
        "checks": checks,
        "deltas": deltas,
        "mixed_improvements": mixed_improvements,
        "mixed_non_regression": mixed_nonregression,
        "new_mixed_improvements": new_improvements,
        "control_non_regression": control_nonregression,
        "mixed_improvement_count": sum(mixed_improvements.values()),
        "new_mixed_improvement_count": sum(new_improvements.values()),
    }


def _policy_payload(
    identifier: str,
    checkpoint: str | Path,
    config: str | Path,
    representation: str,
) -> dict[str, str]:
    return {
        "id": identifier,
        "checkpoint": str(checkpoint),
        "config": str(config),
        "representation": representation,
    }


def fixed_prefix_diagnostics(
    *,
    seed: int,
    policies: Sequence[Mapping[str, str]],
    max_states: int = 50,
) -> dict[str, Any]:
    """Compare three models on the same public D0 trajectory prefix."""

    from puerto_rico.rl.env import PuertoRicoEnv

    if max_states <= 0:
        raise ValueError("max_states must be positive")
    loaded = load_f11_model_policies(policies)
    required = {"D0", "V2", "CANDIDATE"}
    if not required.issubset(loaded):
        raise ValueError("fixed-prefix diagnostics require D0, V2, and CANDIDATE policies")
    env = PuertoRicoEnv()
    env.reset(seed=int(seed))
    rows: list[dict[str, Any]] = []
    forbidden = {"secret_vp", "vp_chips", "plantation_deck", "hidden_deck", "rng", "rng_state"}
    forbidden_fields: set[str] = set()
    while not env.done and len(rows) < max_states:
        actor = env.agent_selection
        decision = env.state.pending_decision  # type: ignore[union-attr]
        if decision is None:
            raise RuntimeError("fixed-prefix state has no pending decision")
        observation = env.observe(actor)
        forbidden_fields.update(key for key in observation if key in forbidden)
        mask = env.action_mask(actor)
        row: dict[str, Any] = {
            "state_index": len(rows),
            "seed": int(seed),
            "actor": actor,
            "legal_action_ids": [index for index, allowed in enumerate(mask) if allowed],
            "models": {},
        }
        for identifier in ("D0", "V2", "CANDIDATE"):
            policy = loaded[identifier]
            if not isinstance(policy, F11ModelPolicy):
                raise TypeError(f"fixed-prefix policy {identifier} is not an F11 model")
            logits, value, probabilities = policy.outputs(observation, mask)
            legal = np.asarray(mask, dtype=bool)
            top = int(np.argmax(np.where(legal, probabilities, -1.0)))
            model_row: dict[str, Any] = {
                "representation": policy.representation,
                "top_action": top,
                "top_probability": float(probabilities[top]),
                "value": value,
                "masked_probabilities": [float(item) for item in probabilities],
            }
            encoded = policy.encode(observation)
            if encoded.shape[0] > 447:
                model_row["relational_coordinates"] = [float(item) for item in encoded[447:]]
            row["models"][identifier] = model_row
        rows.append(row)
        d0_policy = loaded["D0"]
        if not isinstance(d0_policy, F11ModelPolicy):
            raise TypeError("D0 fixed-prefix policy is not an F11 model")
        env.step(d0_policy.act(observation, decision, mask))
    if len(rows) < max_states:
        raise RuntimeError(f"D0 trajectory ended before {max_states} public states")
    return {
        "protocol": "stage_f11_fixed_prefix_public_diagnostics_v1",
        "seed": int(seed),
        "state_count": len(rows),
        "required_models": sorted(required),
        "public_observation_forbidden_fields": sorted(forbidden_fields),
        "status": "PASS" if not forbidden_fields else "FAIL",
        "states": rows,
    }


def make_model_payload(
    identifier: str,
    checkpoint: str | Path,
    config: str | Path,
    representation: str,
) -> dict[str, str]:
    """Public helper used by the F11 evaluation script."""

    return _policy_payload(identifier, checkpoint, config, representation)


__all__ = [
    "F11ModelPolicy",
    "F4_MILESTONE_PROTOCOLS",
    "fixed_prefix_diagnostics",
    "improved",
    "load_f11_model_policies",
    "make_model_payload",
    "non_regressed",
    "protocol_assignments",
    "representation_gate",
    "run_f11_protocols",
    "summarize_f11_protocols",
]
