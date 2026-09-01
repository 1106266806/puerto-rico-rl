"""Paired evaluation helpers for the Stage F.7 v2/v3 ablation."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from itertools import permutations
from pathlib import Path
from typing import Any

from puerto_rico.bots.base import Policy
from puerto_rico.core.decisions import ActionMask, DecisionRequest
from puerto_rico.rl.crossplay import play_assigned_game
from puerto_rico.rl.observation_v3_candidate import encode_candidate_observation
from puerto_rico.rl.ppo import (
    PPOConfig,
    build_policy,
    configure_torch_threads,
    load_checkpoint,
    require_torch,
    select_masked_action,
)
from puerto_rico.rl.stage_f4_eval import (
    F4_MILESTONE_PROTOCOLS,
    summarize_f4_protocols,
)
from puerto_rico.rl.stage_f7 import build_v3_policy

F7_MILESTONE_PROTOCOLS: tuple[str, ...] = F4_MILESTONE_PROTOCOLS
F7_FORMAL_PROTOCOLS: tuple[str, ...] = tuple(
    name.replace("M", "H", 1) for name in F7_MILESTONE_PROTOCOLS
)


class F7ModelPolicy(Policy):
    """A deterministic checkpoint policy with an explicit representation encoder."""

    def __init__(self, model: Any, device: str, representation: str) -> None:
        self.model = model
        self.device = device
        self.representation = representation
        self.model.eval()

    def act(
        self,
        observation: dict[str, Any],
        decision: DecisionRequest,
        legal_action_mask: ActionMask,
    ) -> int:
        del decision
        t = require_torch()
        if self.representation == "v3":
            encoded = encode_candidate_observation(observation, validate=False)
        elif self.representation == "v2":
            from puerto_rico.rl.ppo import encode_policy_observation

            encoded = encode_policy_observation(observation)
        else:
            raise ValueError(f"unknown F7 representation {self.representation!r}")
        tensor = t.as_tensor(encoded, dtype=t.float32, device=self.device).unsqueeze(0)
        mask = t.as_tensor(legal_action_mask, dtype=t.bool, device=self.device).unsqueeze(0)
        with t.inference_mode():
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


def load_f7_model_policies(
    payloads: Sequence[Mapping[str, str]],
) -> dict[str, F7ModelPolicy]:
    """Strictly load v2 and v3 checkpoints for one evaluation worker."""

    t = require_torch()
    result: dict[str, F7ModelPolicy] = {}
    for raw in payloads:
        representation = str(raw.get("representation", "v2"))
        config = _load_config(raw["config"])
        configure_torch_threads(config.torch_num_threads)
        model = build_v3_policy(config) if representation == "v3" else build_policy(config)
        model = model.to(config.device)
        optimizer = t.optim.Adam(model.parameters(), lr=config.learning_rate)
        load_checkpoint(raw["checkpoint"], model, optimizer, config)
        result[str(raw["id"])] = F7ModelPolicy(model, config.device, representation)
    return result


def unique_assignments(labels: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Return all unique seat assignments in stable permutation order."""

    return tuple(dict.fromkeys(permutations(tuple(labels))))


def protocol_assignments(
    protocol: str, *, current_label: str = "E"
) -> tuple[tuple[str, ...], ...]:
    """Use the fixed F4 M1--M13 table templates for F7."""

    from puerto_rico.rl.stage_f4_eval import protocol_assignments as f4_assignments

    return f4_assignments(protocol, current_label=current_label)


def _replace_current(labels: Sequence[str], label: str) -> tuple[str, ...]:
    return tuple(label if item == "E" else item for item in labels)


def _eval_chunk(
    items: Sequence[tuple[str, int, int, tuple[str, ...]]],
    model_payloads: Sequence[Mapping[str, str]],
) -> list[dict[str, Any]]:
    models = load_f7_model_policies(model_payloads)
    rows: list[dict[str, Any]] = []
    for protocol, seed, permutation_index, labels in items:
        row = play_assigned_game(
            seed=seed,
            permutation_index=permutation_index,
            labels=labels,
            model_policies=models,  # type: ignore[arg-type]
        )
        row["_f7_protocol"] = protocol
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


def run_f7_protocols(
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
    """Run paired candidate/baseline tables with identical seeds and seats."""

    if not seeds or not protocols:
        raise ValueError("F7 evaluation requires seeds and protocols")
    assignment_map = {
        str(protocol): protocol_assignments(str(protocol)) for protocol in protocols
    }
    candidate_items = tuple(
        (protocol, int(seed), permutation_index, labels)
        for protocol, assignments in assignment_map.items()
        for seed in seeds
        for permutation_index, labels in enumerate(assignments)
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
    for protocol, assignments in assignment_map.items():
        candidate_rows = [
            {key: value for key, value in row.items() if key != "_f7_protocol"}
            for row in candidate_rows_all
            if row.get("_f7_protocol") == protocol
        ]
        baseline_rows = [
            {key: value for key, value in row.items() if key != "_f7_protocol"}
            for row in baseline_rows_all
            if row.get("_f7_protocol") == protocol
        ]
        candidate_rows.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"])))
        baseline_rows.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"])))
        if len(candidate_rows) != len(baseline_rows):
            raise RuntimeError(f"paired F7 table length mismatch for {protocol}")
        output[protocol] = {
            "assignments": [list(item) for item in assignments],
            "candidate_rows": candidate_rows,
            "baseline_rows": baseline_rows,
        }
    return output


def summarize_f7_protocols(
    raw: Mapping[str, Mapping[str, Any]],
    *,
    bootstrap_replicates: int = 100,
    bootstrap_seed: int = 227_000,
) -> dict[str, dict[str, Any]]:
    """Reuse the audited F4 paired metric definitions without changing them."""

    return summarize_f4_protocols(
        raw,
        bootstrap_replicates=bootstrap_replicates,
        bootstrap_seed=bootstrap_seed,
    )


__all__ = [
    "F7_FORMAL_PROTOCOLS",
    "F7_MILESTONE_PROTOCOLS",
    "F7ModelPolicy",
    "load_f7_model_policies",
    "protocol_assignments",
    "run_f7_protocols",
    "summarize_f7_protocols",
    "unique_assignments",
]
