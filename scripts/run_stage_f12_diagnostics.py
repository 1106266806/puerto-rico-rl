"""Execute the read-only Stage F.12 optimization-credit diagnostic.

The runner intentionally never imports ``PPOUpdater`` and never constructs an
optimizer.  It loads frozen model parameters, records public-state evidence,
computes gradients only with ``backward`` on temporary tensors, and writes all
generated evidence below the ignored ``runs/strategy_diagnostics/stage_f12``
tree.
"""

# The repository keeps the package in ``src/`` and this file is also intended
# to be directly executable as ``python scripts/run_stage_f12_diagnostics.py``.
# The path bootstrap therefore has to precede the package imports below.
# ruff: noqa: E402

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import random
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, Final, cast

import numpy as np

_SCRIPT_ROOT = Path(__file__).resolve().parents[1]
for _path in (str(_SCRIPT_ROOT / "src"), str(_SCRIPT_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from puerto_rico.core.catalog import FOUR_PLAYER_ROLES
from puerto_rico.core.enums import EventType
from puerto_rico.core.replay import action_to_dict
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.compact_observation_contract import (
    C9_CANDIDATE_ID,
    C11_CANDIDATE_ID,
    build_compact_policy,
    encode_compact_observation,
    encode_compact_relational,
)
from puerto_rico.rl.crossplay import _policy_for_label, play_assigned_game
from puerto_rico.rl.env import PuertoRicoEnv
from puerto_rico.rl.observation_v3_candidate import encode_candidate_observation
from puerto_rico.rl.ppo import (
    PPOConfig,
    build_policy,
    compute_gae,
    encode_policy_observation,
    masked_categorical,
    require_torch,
)
from puerto_rico.rl.stage_f3 import public_observation_digest, state_for_record
from puerto_rico.rl.stage_f4_eval import protocol_assignments
from puerto_rico.rl.stage_f12 import (
    F11_EXPECTED_MIXED,
    F12_MILESTONES,
    F12_MIXED_ECOLOGIES,
    F12_MODELS,
    F12_PROTOCOL,
    action_mask_from_ids,
    classify_gradient_cosine,
    classify_timing,
    critic_statistics,
    decision_taxonomy,
    gradient_cosine,
    json_digest,
    policy_metrics,
    route_next_experiment,
    seed_clustered_bootstrap,
    top_categories,
)

ROOT: Final[Path] = _SCRIPT_ROOT
OUT: Final[Path] = ROOT / "runs" / "strategy_diagnostics" / "stage_f12"
F11_ROOT: Final[Path] = ROOT / "runs" / "ppo_baseline" / "stage_f11_compact_ablation"
F5_ROOT: Final[Path] = ROOT / "runs" / "strategy_diagnostics" / "stage_f5"
F6_ROOT: Final[Path] = ROOT / "runs" / "strategy_diagnostics" / "stage_f6" / "frozen_dataset"
F8_ROOT: Final[Path] = ROOT / "runs" / "strategy_diagnostics" / "stage_f8"
CONFIG: Final[Path] = ROOT / "configs" / "ppo_stage_c.json"
ACTION_SPACE_SIZE: Final[int] = ActionCodec.action_space_size
# Keep enough M2 public states for the fixed-state counterfactual quota after
# filtering to role-choice disagreements; the protocol minimum is lower, but
# the diagnostic selection itself requires at least 50 such states.
M2_TARGET: Final[int] = 1_000
M3_TARGET: Final[int] = 250
MIXED_PER_ECOLOGY: Final[int] = 200
M13_TARGET: Final[int] = 200
FROZEN_ROLLOUT_GAMES: Final[int] = 64
EXPANDED_M2_GAMES: Final[int] = 1008
EXPANDED_M3_GAMES: Final[int] = 504
BOOTSTRAP_REPLICATES: Final[int] = 500
BASE_SEED: Final[int] = 612_000_000

MODEL_ARMS: Final[Mapping[str, str]] = {
    "V2": "arm_a_v2",
    "C11": "arm_b_c11",
    "C9": "arm_c_c9",
}
MODEL_PREFIX: Final[Mapping[str, str]] = {"V2": "A", "C11": "B_C11", "C9": "C_C9"}
MODEL_REPRESENTATION: Final[Mapping[str, str]] = {
    "V2": "formal-v2",
    "C11": "compact-c11",
    "C9": "compact-c9",
}
F5_ECOLOGY_FOR_F12: Final[Mapping[str, str]] = {
    "M7_S_OLD_SLD_QB": "E1_S_OLD_SLD_QB",
    "M8_S_NEW_SLD_QB": "E2_S_NEW_SLD_QB",
    "M9_S_OLD_QB_HHE": "E3_S_OLD_QB_HHE",
    "M10_S_NEW_QB_HHE": "E4_S_NEW_QB_HHE",
    "M11_S_OLD_SLD_HHE": "E5_S_OLD_SLD_HHE",
    "M12_S_NEW_SLD_HHE": "E6_S_NEW_SLD_HHE",
}


def read_json(path: Path) -> Any:
    """Read one UTF-8 JSON artifact."""

    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    """Write a stable, human-readable JSON artifact."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


def write_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    """Write JSON Lines without exposing NumPy objects."""

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(dict(row), ensure_ascii=False, sort_keys=True) + "\n")


def sha256_file(path: Path) -> str:
    """Hash a file in bounded chunks."""

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def parameter_digest(model: Any) -> str:
    """Hash only a frozen model's parameter tensors."""

    digest = hashlib.sha256()
    for name, parameter in sorted(model.state_dict().items()):
        digest.update(name.encode("utf-8"))
        digest.update(str(tuple(parameter.shape)).encode("ascii"))
        digest.update(parameter.detach().cpu().numpy().tobytes())
    return digest.hexdigest().upper()


def load_config(path: Path) -> PPOConfig:
    """Load the same normalized PPO configuration used by the trainer."""

    payload = cast(dict[str, Any], read_json(path))
    payload["hidden_dims"] = tuple(payload.get("hidden_dims", (256, 256)))
    payload["eval_seeds"] = tuple(payload.get("eval_seeds", ()))
    config = PPOConfig(**payload)
    config.validate()
    return config


class FrozenPolicy:
    """A checkpoint-backed policy with inference and gradient-only interfaces."""

    def __init__(self, model: Any, representation: str, candidate_id: str | None) -> None:
        self.model = model
        self.representation = representation
        self.candidate_id = candidate_id
        self.model.eval()

    def encode(self, observation: Mapping[str, Any]) -> np.ndarray[Any, Any]:
        """Encode only the rules-visible observation."""

        if self.representation == "formal-v2":
            return encode_policy_observation(observation)
        if self.candidate_id is None:
            raise ValueError("compact frozen policy has no candidate id")
        return encode_compact_observation(observation, self.candidate_id, validate=False)

    def encode_parts(
        self, base: np.ndarray[Any, Any], relation: np.ndarray[Any, Any]
    ) -> np.ndarray[Any, Any]:
        """Build a model input from the audited frozen public arrays."""

        base_array = np.asarray(base, dtype=np.float32)
        relation_array = np.asarray(relation, dtype=np.float32)
        if base_array.ndim == 1:
            base_array = base_array.reshape(1, -1)
        if relation_array.ndim == 1:
            relation_array = relation_array.reshape(1, -1)
        if base_array.shape[0] != relation_array.shape[0] or base_array.shape[1] != 447:
            raise ValueError("frozen public base/relation rows do not align")
        if self.representation == "formal-v2":
            result = base_array
        else:
            if self.candidate_id is None:
                raise ValueError("compact frozen policy has no candidate id")
            compact = encode_compact_relational(relation_array, self.candidate_id)
            result = np.concatenate((base_array, compact), axis=1).astype(np.float32, copy=False)
        if not np.isfinite(result).all():
            raise ValueError("frozen model input contains NaN or Inf")
        return result

    def forward_parts(
        self,
        base: np.ndarray[Any, Any],
        relation: np.ndarray[Any, Any],
        masks: np.ndarray[Any, Any] | None = None,
        *,
        requires_grad: bool = False,
    ) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        """Run the frozen network, optionally retaining an input graph."""

        t = require_torch()
        inputs = self.encode_parts(base, relation)
        tensor = t.as_tensor(inputs, dtype=t.float32)
        if requires_grad:
            tensor = tensor.detach().requires_grad_(True)
            logits, values = self.model(tensor)
            del masks
            return logits, values  # type: ignore[return-value]
        with t.inference_mode():
            logits, values = self.model(tensor)
        return logits.detach().cpu().numpy(), values.detach().cpu().numpy()

    def forward_observations(
        self, observations: Sequence[Mapping[str, Any]]
    ) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        """Batch frozen model inference for live observations."""

        arrays = [self.encode(observation) for observation in observations]
        if not arrays:
            return np.empty((0, ACTION_SPACE_SIZE)), np.empty((0,))
        t = require_torch()
        tensor = t.as_tensor(np.stack(arrays), dtype=t.float32)
        with t.inference_mode():
            logits, values = self.model(tensor)
        return logits.cpu().numpy(), values.cpu().numpy()

    def act(
        self, observation: Mapping[str, Any], decision: Any, legal_action_mask: Sequence[bool]
    ) -> int:
        """Select the deterministic legal argmax required by table evaluation."""

        del decision
        logits, _values = self.forward_observations((observation,))
        legal = np.asarray(legal_action_mask, dtype=bool).reshape(1, -1)
        masked = np.where(legal, logits, -1.0e9)
        return int(np.argmax(masked[0]))

    def sample(
        self,
        observation: Mapping[str, Any],
        legal_action_mask: Sequence[bool],
        rng: np.random.Generator,
    ) -> tuple[int, float, float, float]:
        """Sample one action and return action, log-probability, value, entropy."""

        logits, values = self.forward_observations((observation,))
        mask = np.asarray(legal_action_mask, dtype=bool).reshape(1, -1)
        from puerto_rico.rl.stage_f12 import masked_probabilities

        probabilities = masked_probabilities(logits, mask)[0]
        action = int(rng.choice(np.arange(probabilities.size), p=probabilities))
        log_probability = float(math.log(max(float(probabilities[action]), 1.0e-12)))
        entropy = float(-np.sum(probabilities * np.log(np.clip(probabilities, 1.0e-12, 1.0))))
        return action, log_probability, float(values[0]), entropy


def load_frozen_policy(
    path: Path, representation: str, *, expected_steps: Sequence[int] | None = None
) -> FrozenPolicy:
    """Load model parameters directly, without an optimizer or update state."""

    t = require_torch()
    payload = cast(dict[str, Any], t.load(path, map_location="cpu", weights_only=False))
    config_payload = cast(dict[str, Any], payload["config"])
    config_payload["hidden_dims"] = tuple(config_payload.get("hidden_dims", (256, 256)))
    config_payload["eval_seeds"] = tuple(config_payload.get("eval_seeds", ()))
    config = PPOConfig(**config_payload)
    config.validate()
    if representation == "formal-v2":
        model = build_policy(config)
        candidate_id = None
    elif representation == "compact-c11":
        model = build_compact_policy(config, C11_CANDIDATE_ID)
        candidate_id = C11_CANDIDATE_ID
    elif representation == "compact-c9":
        model = build_compact_policy(config, C9_CANDIDATE_ID)
        candidate_id = C9_CANDIDATE_ID
    else:
        raise ValueError(f"unknown F12 representation {representation!r}")
    allowed_steps = tuple(F12_MILESTONES if expected_steps is None else expected_steps)
    if payload.get("global_env_steps") not in allowed_steps:
        raise ValueError(f"unexpected checkpoint step in {path}: {payload.get('global_env_steps')}")
    if int(payload.get("action_schema_version", -1)) != ActionCodec.schema_version:
        raise ValueError("checkpoint action schema mismatch")
    model.load_state_dict(payload["model_state"])
    model.eval()
    return FrozenPolicy(model, representation, candidate_id)


def checkpoint_path(model_id: str, step: int) -> Path:
    """Resolve one protected F.11 milestone checkpoint."""

    prefix = MODEL_PREFIX[model_id]
    arm = MODEL_ARMS[model_id]
    return F11_ROOT / arm / "checkpoints" / f"{prefix}_step_{step:09d}.pt"


def protected_paths() -> dict[str, Path]:
    """Return all checkpoint inputs whose bytes must remain unchanged."""

    paths = {
        "D0": ROOT
        / "runs"
        / "ppo_baseline"
        / "stage_d_curriculum"
        / "phase3"
        / "resume_after_pause_1150000_to_1300000"
        / "checkpoints"
        / "step_001300000.pt"
    }
    for model_id in F12_MODELS:
        for step in F12_MILESTONES:
            paths[f"{model_id}@{step}"] = checkpoint_path(model_id, step)
    return paths


def protected_manifest() -> dict[str, Any]:
    """Hash and size the protected input tree before or after diagnostics."""

    result: dict[str, Any] = {}
    for key, path in protected_paths().items():
        if not path.exists():
            raise FileNotFoundError(path)
        result[key] = {"path": str(path), "sha256": sha256_file(path), "size": path.stat().st_size}
    return result


def model_digest_manifest() -> dict[str, str]:
    """Load each final and milestone model once for parameter hash evidence."""

    result: dict[str, str] = {}
    for model_id in F12_MODELS:
        for step in F12_MILESTONES:
            path = checkpoint_path(model_id, step)
            policy = load_frozen_policy(path, MODEL_REPRESENTATION[model_id])
            result[f"{model_id}@{step}"] = parameter_digest(policy.model)
    return result


def state_key(row: Mapping[str, Any]) -> tuple[str, str, int]:
    """Identify a public decision state independently of a source ecology."""

    return (str(row["observation_digest"]), str(row["decision_kind"]), int(row["actor"]))


def load_frozen_rows() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Load the F.6 public arrays and F.5 public records exactly once."""

    records = cast(list[dict[str, Any]], read_json(F5_ROOT / "divergence_library" / "records.json"))
    index_rows = cast(list[dict[str, Any]], read_json(F6_ROOT / "record_index.json"))
    index_by_id = {str(row["state_id"]): row for row in index_rows}
    base = np.load(F6_ROOT / "base_v2.npy", mmap_mode="r")
    prototype = np.load(F6_ROOT / "relational_v3.npy", mmap_mode="r")
    relation = np.concatenate(
        (prototype[:, 9:13], prototype[:, 13:20], prototype[:, 20:26]), axis=1
    )
    if base.shape != (len(index_rows), 447) or relation.shape != (len(index_rows), 17):
        raise ValueError("F.6 frozen array dimensions do not match record index")
    rows: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    for record in records:
        state_id = str(record["state_id"])
        index = index_by_id.get(state_id)
        if index is None:
            raise ValueError(f"record missing from F.6 index: {state_id}")
        row_index = int(index["row_index"])
        legal_ids = [int(item) for item in record["legal_action_ids"]]
        row = {
            "record": record,
            "state_id": state_id,
            "observation_digest": str(record["observation_digest"]),
            "ecology": str(record["ecology"]),
            "decision_kind": str(record["decision_kind"]),
            "role_level": str(record.get("role_level", "")),
            "stage": str(record.get("stage", "MIXED")),
            "round": int(record.get("round", 0)),
            "actor": int(record["actor"]),
            "seed": int(record["seed"]),
            "base": np.asarray(base[row_index], dtype=np.float32),
            "relation": np.asarray(relation[row_index], dtype=np.float32),
            "mask": action_mask_from_ids(legal_ids, ACTION_SPACE_SIZE),
            "public_info_safe": bool(record.get("public_info_safe", False)),
            "source": "F5_F6_ARCHIVE",
        }
        rows.append(row)
        by_id[state_id] = row
    if len(rows) != 6763 or not all(bool(row["public_info_safe"]) for row in rows):
        raise ValueError("F.5/F.6 public frozen archive failed its size or privacy contract")
    return rows, by_id


def stage_for_round(round_index: int) -> str:
    """Use the F.12 early/mid/late timing buckets."""

    if round_index <= 3:
        return "EARLY"
    if round_index <= 7:
        return "MID"
    return "LATE"


def capture_live_row(
    env: PuertoRicoEnv,
    observation: Mapping[str, Any],
    legal_ids: Sequence[int],
    ecology: str,
    seed: int,
    permutation_index: int,
    labels: Sequence[str],
) -> dict[str, Any]:
    """Capture a public fixed state before applying the current action."""

    if env.state is None or env.state.pending_decision is None:
        raise RuntimeError("cannot capture a live state without a pending decision")
    decision = env.state.pending_decision
    digest = public_observation_digest(observation)
    prefix = [action_to_dict(action) for action in env.state.semantic_actions]
    record = {
        "record_id": f"F12:{ecology}:{seed}:{permutation_index}:{len(prefix)}:{digest}",
        "state_id": f"F12:{ecology}:{seed}:{permutation_index}:{len(prefix)}:{digest}",
        "source": "STAGE_F12_LIVE_PUBLIC_REPLAY",
        "trajectory_learner": "F12_FROZEN_POLICY",
        "reachable": True,
        "serializable": True,
        "replayable": True,
        "deterministic": True,
        "public_info_safe": True,
        "seed": int(seed),
        "permutation_index": int(permutation_index),
        "ecology": ecology,
        "labels": [str(item) for item in labels],
        "actor": int(decision.actor),
        "round": int(decision.round_index),
        "decision_kind": decision.kind.value,
        "role_level": decision.kind.value.upper(),
        "stage": stage_for_round(int(decision.round_index)),
        "observation_digest": digest,
        "legal_action_ids": [int(item) for item in legal_ids],
        "prefix_actions": prefix,
        "features": {
            "public_observation_fields": sorted(str(key) for key in observation),
            "own_money": int(observation["players"][0][1]),
            "own_goods": int(observation["players"][0][5]),
            "opponent_goods": [int(observation["players"][index][5]) for index in range(1, 4)],
            "next_round_position": int((int(observation["global_features"][3]) + 1) % 4 + 1),
        },
    }
    candidate = encode_candidate_observation(observation, validate=False)
    return {
        "record": record,
        "state_id": record["state_id"],
        "observation_digest": digest,
        "ecology": ecology,
        "decision_kind": decision.kind.value,
        "role_level": decision.kind.value.upper(),
        "stage": record["stage"],
        "round": int(decision.round_index),
        "actor": int(decision.actor),
        "seed": int(seed),
        "base": candidate[:447].astype(np.float32, copy=True),
        "relation": candidate[447:].astype(np.float32, copy=True),
        "mask": action_mask_from_ids(legal_ids, ACTION_SPACE_SIZE),
        "public_info_safe": True,
        "source": "F12_LIVE_PUBLIC_REPLAY",
    }


def policies_for_labels(
    labels: Sequence[str],
    learner: FrozenPolicy,
    d0: FrozenPolicy,
    *,
    seed: int,
    permutation_index: int,
) -> dict[int, Any]:
    """Build a four-seat policy map without leaking hidden state."""

    policies: dict[int, Any] = {}
    for seat, label in enumerate(labels):
        if label == "E":
            policies[seat] = learner
        else:
            policies[seat] = _policy_for_label(
                label,
                seed=seed,
                permutation_index=permutation_index,
                seat=seat,
                model_policies={"D0": d0},
            )
    return policies


def collect_extra_states(
    learner: FrozenPolicy,
    d0: FrozenPolicy,
    ecology: str,
    target: int,
    *,
    seed_offset: int,
) -> list[dict[str, Any]]:
    """Collect additional legal public states until M2/M3 minimums are met."""

    assignments = protocol_assignments(ecology)
    collected: list[dict[str, Any]] = []
    seen: set[tuple[str, str, int]] = set()
    for seed_index in range(32):
        seed = seed_offset + seed_index
        for permutation_index, labels in enumerate(assignments):
            if len(collected) >= target:
                return collected
            env = PuertoRicoEnv()
            env.reset(seed=seed)
            policies = policies_for_labels(
                labels, learner, d0, seed=seed, permutation_index=permutation_index
            )
            while not env.done:
                actor = env.agent_selection
                decision = env.state.pending_decision if env.state is not None else None
                if decision is None:
                    raise RuntimeError("live state has no decision")
                observation = env.observe(actor)
                legal_ids = [index for index, legal in enumerate(env.action_mask(actor)) if legal]
                if not legal_ids:
                    raise RuntimeError("live state has no legal action")
                if labels[actor] == "E":
                    row = capture_live_row(
                        env,
                        observation,
                        legal_ids,
                        ecology,
                        seed,
                        permutation_index,
                        labels,
                    )
                    key = state_key(row)
                    if key not in seen:
                        seen.add(key)
                        row["learner_action"] = int(
                            policies[actor].act(observation, decision, env.action_mask(actor))
                        )
                        collected.append(row)
                action = int(policies[actor].act(observation, decision, env.action_mask(actor)))
                env.step(action)
    if len(collected) < target:
        raise RuntimeError(
            f"could not collect {target} unique {ecology} states; got {len(collected)}"
        )
    return collected


def bundle_rows(
    rows: Sequence[dict[str, Any]],
    extra_rows: Sequence[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Build the F.12 M2/M3/mixed/M13 frozen public state bundles."""

    by_ecology: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_ecology[str(row["ecology"])].append(row)
    for row in extra_rows:
        by_ecology[str(row["ecology"])].append(row)

    def unique_take(source: Sequence[dict[str, Any]], count: int) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        seen: set[tuple[str, str, int]] = set()
        for row in source:
            key = state_key(row)
            if key in seen:
                continue
            seen.add(key)
            result.append(row)
            if len(result) >= count:
                break
        return result

    bundles = {
        "M2": unique_take(by_ecology["C2_SSS"] + by_ecology["M2_SSS"], M2_TARGET),
        "M3": unique_take(by_ecology["C1_D0_TRIPLE"] + by_ecology["M3_D0_3"], M3_TARGET),
        "M13": unique_take(by_ecology["C3_EXPERT_TRIPLE"], M13_TARGET),
    }
    mixed: list[dict[str, Any]] = []
    for ecology in F12_MIXED_ECOLOGIES:
        mixed.extend(unique_take(by_ecology[F5_ECOLOGY_FOR_F12[ecology]], MIXED_PER_ECOLOGY))
    bundles["MIXED"] = mixed
    if len(bundles["M2"]) < M2_TARGET or len(bundles["M3"]) < M3_TARGET:
        raise RuntimeError(
            f"state bundle minimum failed: M2={len(bundles['M2'])}, M3={len(bundles['M3'])}"
        )
    if len(bundles["MIXED"]) < len(F12_MIXED_ECOLOGIES) * MIXED_PER_ECOLOGY:
        raise RuntimeError("mixed state bundle minimum failed")
    return bundles


def save_state_manifest(bundles: Mapping[str, Sequence[Mapping[str, Any]]]) -> None:
    """Persist metadata and public prefixes, excluding duplicate NumPy arrays."""

    manifest: dict[str, Any] = {
        "protocol": "stage_f12_public_state_bundles_v1",
        "source": [str(F5_ROOT), str(F6_ROOT)],
        "forbidden_information": ["secret_vp", "hidden_deck", "rng_state", "terminal_outcome"],
        "bundles": {},
    }
    for name, rows in bundles.items():
        metadata = []
        for row in rows:
            record = cast(dict[str, Any], row["record"])
            metadata.append(
                {
                    "state_id": row["state_id"],
                    "observation_digest": row["observation_digest"],
                    "ecology": row["ecology"],
                    "decision_kind": row["decision_kind"],
                    "actor": row["actor"],
                    "round": row["round"],
                    "stage": row["stage"],
                    "seed": row["seed"],
                    "public_info_safe": row["public_info_safe"],
                    "prefix_actions": record.get("prefix_actions", []),
                    "legal_action_ids": record.get("legal_action_ids", []),
                }
            )
        write_json(OUT / "states" / f"{name.lower()}.json", metadata)
        manifest["bundles"][name] = {
            "rows": len(metadata),
            "unique_public_decisions": len(
                {
                    (item["observation_digest"], item["decision_kind"], item["actor"])
                    for item in metadata
                }
            ),
            "public_info_safe": all(bool(item["public_info_safe"]) for item in metadata),
        }
    write_json(OUT / "states" / "manifest.json", manifest)


def reproduce_f11_gate() -> dict[str, Any]:
    """Recompute the F.11 reproduction table from persisted gate artifacts."""

    rows: list[dict[str, Any]] = []
    all_pass = True
    for step in F12_MILESTONES:
        gates = cast(
            dict[str, Any],
            read_json(F11_ROOT / "evaluations" / "milestones" / f"step_{step:09d}" / "gates.json"),
        )
        for arm, model_name in (("B_C11", "C11"), ("C_C9", "C9")):
            gate = cast(dict[str, Any], gates[arm])
            expected_key = f"{arm}@{step / 1_000_000:.3f}M"
            expected = F11_EXPECTED_MIXED[expected_key]
            control_failures = sorted(
                name.split("_", 1)[0]
                for name, value in gate["control_non_regression"].items()
                if not bool(value)
            )
            observed = {
                "mixed_improvement_count": int(gate["mixed_improvement_count"]),
                "new_mixed_improvement_count": int(gate["new_mixed_improvement_count"]),
                "control_failures": control_failures,
                "status": str(gate["status"]),
            }
            passed = (
                observed["mixed_improvement_count"] == expected[0]
                and observed["control_failures"] == sorted(expected[1])
                and observed["status"] == "REPRESENTATION_FAIL"
            )
            all_pass = all_pass and passed
            rows.append(
                {
                    "arm": arm,
                    "model": model_name,
                    "step": step,
                    "expected": {
                        "mixed_improvement_cells": expected[0],
                        "control_failures": list(expected[1]),
                    },
                    "observed": observed,
                    "pass": passed,
                    "source": str(
                        F11_ROOT / "evaluations" / "milestones" / f"step_{step:09d}" / "gates.json"
                    ),
                }
            )
    result = {
        "protocol": "stage_f12_f11_reproduction_gate_v1",
        "method": "persisted F11 raw/gate artifacts; no F11 training or evaluator rerun",
        "status": "PASS" if all_pass else "F11_REPRODUCTION_FAIL",
        "rows": rows,
    }
    write_json(OUT / "reproduction" / "summary.json", result)
    return result


def arrays_for_rows(
    rows: Sequence[Mapping[str, Any]],
) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """Stack public arrays and masks for a fixed state bundle."""

    if not rows:
        raise ValueError("diagnostic bundle cannot be empty")
    base = np.stack([np.asarray(row["base"], dtype=np.float32) for row in rows])
    relation = np.stack([np.asarray(row["relation"], dtype=np.float32) for row in rows])
    masks = np.stack([np.asarray(row["mask"], dtype=bool) for row in rows])
    return base, relation, masks


def action_predictions(
    policy: FrozenPolicy, rows: Sequence[Mapping[str, Any]]
) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """Return logits, values, and deterministic masked actions."""

    base, relation, masks = arrays_for_rows(rows)
    logits, values = policy.forward_parts(base, relation)
    actions = np.argmax(np.where(masks, logits, -1.0e9), axis=1)
    return logits, values, actions


def policy_drift(
    bundles: Mapping[str, Sequence[Mapping[str, Any]]],
    policies: Mapping[int, Mapping[str, FrozenPolicy]],
    d0: FrozenPolicy,
) -> tuple[
    dict[str, Any],
    dict[
        tuple[int, str, str],
        tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]],
    ],
]:
    """Compute milestone/ecology policy and value drift on public states."""

    summary: dict[str, Any] = {
        "protocol": "stage_f12_policy_drift_frozen_public_states_v1",
        "off_policy_fixed_states": True,
        "milestones": {},
        "timing": {},
    }
    cache: dict[
        tuple[int, str, str],
        tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]],
    ] = {}
    bundle_names = tuple(bundles)
    for step, model_map in sorted(policies.items()):
        step_result: dict[str, Any] = {}
        for name in bundle_names:
            rows = bundles[name]
            base, relation, masks = arrays_for_rows(rows)
            baseline = model_map["V2"]
            baseline_logits, baseline_values, baseline_actions = action_predictions(baseline, rows)
            cache[(step, "V2", name)] = (baseline_logits, baseline_values, baseline_actions)
            model_result: dict[str, Any] = {}
            for model_id in ("C11", "C9"):
                candidate_logits, candidate_values, candidate_actions = action_predictions(
                    model_map[model_id], rows
                )
                cache[(step, model_id, name)] = (
                    candidate_logits,
                    candidate_values,
                    candidate_actions,
                )
                metrics = policy_metrics(
                    baseline_logits,
                    candidate_logits,
                    baseline_values,
                    candidate_values,
                    masks,
                )
                metrics.pop("baseline_actions", None)
                metrics.pop("candidate_actions", None)
                model_result[model_id] = metrics
            d0_logits, d0_values, d0_actions = action_predictions(d0, rows)
            cache[(step, "D0", name)] = (d0_logits, d0_values, d0_actions)
            d0_metrics = policy_metrics(
                baseline_logits,
                d0_logits,
                baseline_values,
                d0_values,
                masks,
            )
            d0_metrics.pop("baseline_actions", None)
            d0_metrics.pop("candidate_actions", None)
            step_result[name] = {
                "candidate_vs_v2": model_result,
                "d0_vs_v2": d0_metrics,
                "rows": len(rows),
            }
        summary["milestones"][str(step)] = step_result

    for bundle_name in ("M2", "MIXED"):
        timing_result: dict[str, Any] = {}
        rows = bundles[bundle_name]
        for model_id in ("C11", "C9"):
            values: dict[str, float] = {}
            mismatch: dict[str, float] = {}
            for stage in ("EARLY", "MID", "LATE"):
                subset = [
                    index
                    for index, row in enumerate(rows)
                    if str(row.get("stage", "MIXED")) == stage
                ]
                if not subset:
                    continue
                baseline_logits, baseline_values, _ = cache[(F12_MILESTONES[-1], "V2", bundle_name)]
                candidate_logits, candidate_values, _ = cache[
                    (F12_MILESTONES[-1], model_id, bundle_name)
                ]
                masks = np.stack([np.asarray(rows[index]["mask"], dtype=bool) for index in subset])
                metrics = policy_metrics(
                    baseline_logits[subset],
                    candidate_logits[subset],
                    baseline_values[subset],
                    candidate_values[subset],
                    masks,
                )
                values[stage] = float(metrics["mean_kl_candidate_to_baseline"])
                mismatch[stage] = float(metrics["action_mismatch_rate"])
            timing_result[model_id] = {
                "kl_by_stage": values,
                "mismatch_by_stage": mismatch,
                "timing_classification": classify_timing(values),
            }
        summary["timing"][bundle_name] = timing_result
    write_json(OUT / "policy_drift" / "summary.json", summary)
    return summary, cache


def action_taxonomy(
    bundles: Mapping[str, Sequence[Mapping[str, Any]]],
    cache: Mapping[
        tuple[int, str, str],
        tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]],
    ],
) -> dict[str, Any]:
    """Attribute fixed-state disagreements to the requested broad decision taxonomy."""

    result: dict[str, Any] = {
        "protocol": "stage_f12_action_taxonomy_frozen_m2_m3_v1",
        "label_semantics": "public decision taxonomy; not human-labelled ground truth",
        "by_bundle": {},
    }
    final_step = F12_MILESTONES[-1]
    for bundle_name in ("M2", "M3", "MIXED", "M13"):
        rows = bundles[bundle_name]
        base_actions = cache[(final_step, "V2", bundle_name)][2]
        bundle_result: dict[str, Any] = {}
        for model_id in ("C11", "C9"):
            candidate_actions = cache[(final_step, model_id, bundle_name)][2]
            categories = [
                decision_taxonomy(str(row["decision_kind"]), int(candidate_actions[index]))
                for index, row in enumerate(rows)
                if int(candidate_actions[index]) != int(base_actions[index])
            ]
            bundle_result[model_id] = {
                "divergent_rows": len(categories),
                "compared_rows": len(rows),
                "top10": top_categories(categories),
            }
        result["by_bundle"][bundle_name] = bundle_result
    combined: list[str] = []
    for bundle_name in ("M2", "M3", "MIXED", "M13"):
        rows = bundles[bundle_name]
        base_actions = cache[(final_step, "V2", bundle_name)][2]
        for model_id in ("C11", "C9"):
            candidate_actions = cache[(final_step, model_id, bundle_name)][2]
            combined.extend(
                decision_taxonomy(str(row["decision_kind"]), int(candidate_actions[index]))
                for index, row in enumerate(rows)
                if int(candidate_actions[index]) != int(base_actions[index])
            )
    result["combined_top10"] = top_categories(combined)
    write_json(OUT / "action_taxonomy" / "summary.json", result)
    return result


def role_audit(
    bundles: Mapping[str, Sequence[Mapping[str, Any]]],
    cache: Mapping[
        tuple[int, str, str],
        tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]],
    ],
) -> dict[str, Any]:
    """Audit role-selection shifts using only public state proxies."""

    final_step = F12_MILESTONES[-1]
    result: dict[str, Any] = {
        "protocol": "stage_f12_role_selection_public_audit_v1",
        "public_proxy_fields": [
            "role_scores",
            "opponent_goods",
            "next_round_position",
            "seat",
            "round",
        ],
        "models": {},
    }
    role_rows = [
        (bundle_name, row)
        for bundle_name in ("M2", "M3", "MIXED", "M13")
        for row in bundles[bundle_name]
        if str(row["decision_kind"]) == "choose_role"
    ]
    for model_id in ("V2", "C11", "C9"):
        counts: Counter[str] = Counter()
        seats: Counter[str] = Counter()
        stages: Counter[str] = Counter()
        self_benefit: list[float] = []
        opponent_benefit: list[float] = []
        denial: list[float] = []
        next_control: list[float] = []
        compared = 0
        for bundle_name, row in role_rows:
            actions = cache[(final_step, model_id, bundle_name)][2]
            index = list(bundles[bundle_name]).index(row)
            action = int(actions[index])
            if not 0 <= action < len(FOUR_PLAYER_ROLES):
                continue
            role = FOUR_PLAYER_ROLES[action].value
            counts[role] += 1
            seats[str(row["actor"])] += 1
            stages[str(row["stage"])] += 1
            features = cast(dict[str, Any], cast(dict[str, Any], row["record"]).get("features", {}))
            scores = cast(dict[str, Any], features.get("role_scores", {}))
            self_benefit.append(float(scores.get(role, 0.0)))
            opponent_goods = [float(value) for value in features.get("opponent_goods", [])]
            opponent_benefit.append(max(opponent_goods, default=0.0))
            denial.append(
                float(max(opponent_goods, default=0.0) - float(features.get("own_goods", 0.0)))
            )
            next_control.append(float(features.get("next_round_position", 0.0)))
            compared += 1
        total = max(1, sum(counts.values()))
        result["models"][model_id] = {
            "compared_role_states": compared,
            "frequency": {role: count / total for role, count in sorted(counts.items())},
            "counts": dict(sorted(counts.items())),
            "seat_counts": dict(sorted(seats.items())),
            "stage_counts": dict(sorted(stages.items())),
            "public_proxy_means": {
                "self_benefit_role_score": float(np.mean(self_benefit)) if self_benefit else None,
                "strongest_opponent_goods": float(np.mean(opponent_benefit))
                if opponent_benefit
                else None,
                "threat_denial_proxy": float(np.mean(denial)) if denial else None,
                "next_round_control_position": float(np.mean(next_control))
                if next_control
                else None,
            },
        }
    role_shift = []
    for role in sorted(
        {role for model in result["models"].values() for role in model["frequency"]}
    ):
        role_shift.append(
            {
                "role": role,
                "C11_minus_V2": result["models"]["C11"]["frequency"].get(role, 0.0)
                - result["models"]["V2"]["frequency"].get(role, 0.0),
                "C9_minus_V2": result["models"]["C9"]["frequency"].get(role, 0.0)
                - result["models"]["V2"]["frequency"].get(role, 0.0),
            }
        )
    result["largest_frequency_shifts"] = sorted(
        role_shift, key=lambda item: (-abs(item["C11_minus_V2"]), item["role"])
    )
    result["role_selection_concentration_signal"] = any(
        abs(float(item["C11_minus_V2"])) >= 0.2 or abs(float(item["C9_minus_V2"])) >= 0.2
        for item in role_shift
    )
    write_json(OUT / "role_selection" / "summary.json", result)
    return result


def load_f8_critic_targets() -> dict[str, float]:
    """Load the earlier off-policy D0-action reference targets."""

    path = F8_ROOT / "critic" / "summary.json"
    if not path.exists():
        return {}
    payload = cast(dict[str, Any], read_json(path))
    rows = payload.get("state_rows", [])
    if not isinstance(rows, list):
        return {}
    return {
        str(row["state_id"]): float(row["target_value"])
        for row in rows
        if isinstance(row, Mapping) and "state_id" in row and "target_value" in row
    }


def critic_audit(
    bundles: Mapping[str, Sequence[Mapping[str, Any]]],
    policies: Mapping[int, Mapping[str, FrozenPolicy]],
    cache: Mapping[
        tuple[int, str, str],
        tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]],
    ],
    rollouts: Mapping[tuple[str, str], Mapping[str, Any]],
) -> dict[str, Any]:
    """Compare frozen critic values with fixed-state and frozen-rollout returns."""

    target_map = load_f8_critic_targets()
    fixed: dict[str, Any] = {}
    for step in F12_MILESTONES:
        step_result: dict[str, Any] = {}
        for model_id in ("V2", "C11", "C9"):
            model_result: dict[str, Any] = {}
            for bundle_name, rows in bundles.items():
                selected = [
                    index for index, row in enumerate(rows) if str(row["state_id"]) in target_map
                ]
                if not selected:
                    continue
                values = cache[(step, model_id, bundle_name)][1][selected]
                targets = [target_map[str(rows[index]["state_id"])] for index in selected]
                model_result[bundle_name] = critic_statistics(values.tolist(), targets)
            step_result[model_id] = model_result
        fixed[str(step)] = step_result

    rollout_result: dict[str, Any] = {}
    for (model_id, ecology), payload in sorted(rollouts.items()):
        values = [float(row["value"]) for row in payload["internal_rows"]]
        returns = [float(row["return"]) for row in payload["internal_rows"]]
        rollout_result[f"{model_id}:{ecology}"] = critic_statistics(values, returns)

    lag: dict[str, Any] = {}
    for model_id in ("C11", "C9"):
        first_critic: int | None = None
        first_policy: int | None = None
        comparisons = []
        for step in F12_MILESTONES:
            candidate_stats = fixed.get(str(step), {}).get(model_id, {}).get("M2")
            baseline_stats = fixed.get(str(step), {}).get("V2", {}).get("M2")
            critic_delta = None
            if candidate_stats and baseline_stats:
                critic_delta = float(candidate_stats["mae"]) - float(baseline_stats["mae"])
                if first_critic is None and critic_delta > 0.05:
                    first_critic = step
            policy_entry = read_json(OUT / "policy_drift" / "summary.json")["milestones"][
                str(step)
            ]["M2"]["candidate_vs_v2"][model_id]
            policy_delta = float(policy_entry["mean_kl_candidate_to_baseline"])
            if first_policy is None and policy_delta > 0.05:
                first_policy = step
            comparisons.append(
                {
                    "step": step,
                    "critic_mae_delta_candidate_minus_v2": critic_delta,
                    "policy_kl_candidate_to_v2": policy_delta,
                }
            )
        if first_critic is not None and (first_policy is None or first_critic < first_policy):
            classification = "CRITIC_LEADS"
        elif first_policy is not None and (first_critic is None or first_policy < first_critic):
            classification = "POLICY_LEADS"
        elif first_policy is not None and first_critic == first_policy:
            classification = "SIMULTANEOUS"
        else:
            classification = "NO_CLEAR_ORDER"
        lag[model_id] = {
            "classification": classification,
            "thresholds": {"critic_mae_delta": 0.05, "policy_kl": 0.05},
            "first_critic_signal_step": first_critic,
            "first_policy_signal_step": first_policy,
            "series": comparisons,
        }
    result = {
        "protocol": "stage_f12_critic_calibration_and_lead_lag_v1",
        "fixed_state_target": {
            "source": str(F8_ROOT / "critic" / "summary.json"),
            "count": len(target_map),
            "kind": "off_policy_D0_action_reference",
            "is_ground_truth": False,
        },
        "fixed_state": fixed,
        "frozen_rollout": rollout_result,
        "lead_lag": lag,
        "interpretation": "calibration and ordering are diagnostic associations, not causal proof",
    }
    write_json(OUT / "critic" / "summary.json", result)
    return result


def terminal_rank_reward(ranking_groups: Sequence[Sequence[int]], seat: int) -> float:
    """Apply the configured terminal-rank reward outside the core engine."""

    rank = 1
    for group in ranking_groups:
        if seat in group:
            return {1: 1.0, 2: 1.0 / 3.0, 3: -1.0 / 3.0, 4: -1.0}.get(rank, -1.0)
        rank += len(group)
    raise ValueError("terminal rank is missing the requested seat")


def behavior_policy_for_game(
    labels: Sequence[str],
    learner: FrozenPolicy,
    d0: FrozenPolicy,
    *,
    seed: int,
    permutation_index: int,
) -> dict[int, Any]:
    """Build live-game policies with one stochastic learner and frozen opponents."""

    return policies_for_labels(labels, learner, d0, seed=seed, permutation_index=permutation_index)


def run_frozen_rollout(
    model_id: str,
    ecology: str,
    policy: FrozenPolicy,
    d0: FrozenPolicy,
    *,
    games: int,
    seed_offset: int,
) -> dict[str, Any]:
    """Collect stochastic learner trajectories while keeping the model frozen."""

    assignment_pool = protocol_assignments(ecology)
    internal_rows: list[dict[str, Any]] = []
    persisted_rows: list[dict[str, Any]] = []
    game_summaries: list[dict[str, Any]] = []
    for game_index in range(games):
        seed = seed_offset + game_index
        permutation_index = game_index % len(assignment_pool)
        labels = assignment_pool[permutation_index]
        learner_seat = labels.index("E")
        env = PuertoRicoEnv()
        env.reset(seed=seed)
        policies = behavior_policy_for_game(
            labels, policy, d0, seed=seed, permutation_index=permutation_index
        )
        game_rows: list[dict[str, Any]] = []
        rng = np.random.default_rng(seed + 91_337 * (F12_MODELS.index(model_id) + 1))
        while not env.done:
            actor = env.agent_selection
            if env.state is None or env.state.pending_decision is None:
                raise RuntimeError("frozen rollout has no pending decision")
            observation = env.observe(actor)
            mask = env.action_mask(actor)
            if actor == learner_seat:
                action, log_probability, value, entropy = policy.sample(observation, mask, rng)
                encoded = policy.encode(observation)
                candidate = encode_candidate_observation(observation, validate=False)
                row = {
                    "seed": seed,
                    "game_index": game_index,
                    "learner_seat": learner_seat,
                    "seat": actor,
                    "round": int(env.state.round_index),
                    "ecology": ecology,
                    "model": model_id,
                    "public_observation_digest": public_observation_digest(observation),
                    "input": encoded.astype(np.float32).tolist(),
                    "base": candidate[:447].astype(np.float32, copy=True),
                    "relation": candidate[447:].astype(np.float32, copy=True),
                    "action_mask": [bool(value) for value in mask],
                    "action": action,
                    "logprob": log_probability,
                    "value": value,
                    "entropy": entropy,
                    "reward": 0.0,
                    "return": 0.0,
                    "gae": 0.0,
                    "done": False,
                    "role": env.state.pending_decision.role.value
                    if env.state.pending_decision.role
                    else None,
                    "phase": env.state.phase.value,
                }
                game_rows.append(row)
                action_id = action
            else:
                action_id = int(policies[actor].act(observation, env.state.pending_decision, mask))
            env.step(action_id)
        if env.state is None or not env.ranking_groups:
            raise RuntimeError("frozen rollout ended without a ranking")
        if not game_rows:
            raise RuntimeError("frozen rollout produced no learner decisions")
        reward = terminal_rank_reward(env.ranking_groups, learner_seat)
        rewards = np.zeros(len(game_rows), dtype=np.float32)
        rewards[-1] = reward
        values = np.asarray([float(row["value"]) for row in game_rows], dtype=np.float32)
        dones = np.zeros(len(game_rows), dtype=np.bool_)
        dones[-1] = True
        advantages, returns = compute_gae(rewards, values, dones, 0.0)
        for index, row in enumerate(game_rows):
            row["reward"] = float(rewards[index])
            row["return"] = float(returns[index])
            row["gae"] = float(advantages[index])
            row["done"] = bool(dones[index])
            internal = {key: value for key, value in row.items() if key not in {"input", "entropy"}}
            internal_rows.append(internal)
            persisted = {
                key: value for key, value in row.items() if key not in {"base", "relation"}
            }
            persisted_rows.append(persisted)
        game_summaries.append(
            {
                "game_index": game_index,
                "seed": seed,
                "learner_seat": learner_seat,
                "ranking_groups": [list(group) for group in env.ranking_groups],
                "final_scores": {str(key): int(value) for key, value in env.final_scores.items()},
                "rounds": int(env.state.round_index),
                "end_conditions": sorted(env.state.triggered_end_conditions),
                "learner_reward": reward,
                "learner_decisions": len(game_rows),
            }
        )
    step_digest = json_digest(
        [
            {
                "seed": row["seed"],
                "game_index": row["game_index"],
                "seat": row["seat"],
                "round": row["round"],
                "digest": row["public_observation_digest"],
                "action": row["action"],
                "logprob": row["logprob"],
                "value": row["value"],
                "return": row["return"],
                "gae": row["gae"],
            }
            for row in persisted_rows
        ]
    )
    result = {
        "protocol": "stage_f12_frozen_rollout_advantage_v1",
        "model": model_id,
        "ecology": ecology,
        "games": games,
        "states": len(persisted_rows),
        "policy_is_frozen": True,
        "off_policy_fixed_states": False,
        "optimizer_updates": 0,
        "optimizer_step_calls": 0,
        "persisted_fields": [
            "public_observation_digest",
            "input",
            "action_mask",
            "action",
            "logprob",
            "value",
            "reward",
            "return",
            "gae",
            "done",
            "seat",
            "round",
            "role",
            "phase",
            "ecology",
        ],
        "gamma": 0.99,
        "gae_lambda": 0.95,
        "step_digest": step_digest,
        "game_summaries": game_summaries,
        "internal_rows": internal_rows,
    }
    output_rows = [dict(row) for row in persisted_rows]
    write_jsonl(OUT / "frozen_rollouts" / f"{model_id.lower()}_{ecology}.jsonl", output_rows)
    summary_for_disk = {key: value for key, value in result.items() if key != "internal_rows"}
    write_json(
        OUT / "frozen_rollouts" / f"{model_id.lower()}_{ecology}_summary.json", summary_for_disk
    )
    return result


def load_frozen_rollout(model_id: str, ecology: str) -> dict[str, Any]:
    """Reload a completed frozen rollout without rerunning its games."""

    summary_path = OUT / "frozen_rollouts" / f"{model_id.lower()}_{ecology}_summary.json"
    rows_path = OUT / "frozen_rollouts" / f"{model_id.lower()}_{ecology}.jsonl"
    if not summary_path.is_file() or not rows_path.is_file():
        raise FileNotFoundError(
            f"missing reusable frozen rollout for {model_id}:{ecology}: {rows_path}"
        )
    result = cast(dict[str, Any], read_json(summary_path))
    internal_rows: list[dict[str, Any]] = []
    with rows_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = cast(dict[str, Any], json.loads(line))
            # The persisted schema stores the model input but omits the split
            # public arrays. V2's formal input is exactly the 447-dim base;
            # the relation placeholder is ignored by the formal model and is
            # sufficient for the shared gradient diagnostic.
            if model_id == "V2":
                encoded = np.asarray(row["input"], dtype=np.float32)
                if encoded.shape != (447,):
                    raise ValueError(
                        f"unexpected V2 frozen input shape for {rows_path}: {encoded.shape}"
                    )
                row["base"] = encoded
                row["relation"] = np.zeros(17, dtype=np.float32)
            internal_rows.append(row)
    expected_states = int(result.get("states", -1))
    if expected_states != len(internal_rows):
        raise ValueError(
            f"frozen rollout row count mismatch for {model_id}:{ecology}: "
            f"summary={expected_states}, rows={len(internal_rows)}"
        )
    result["internal_rows"] = internal_rows
    result["reused_from_disk"] = True
    return result


def ppo_style_gradient(
    policy: FrozenPolicy,
    rows: Sequence[Mapping[str, Any]],
    *,
    old_policy: FrozenPolicy | None = None,
) -> dict[str, Any]:
    """Compute one PPO-style gradient on a fixed batch without an optimizer."""

    if not rows:
        raise ValueError("gradient batch cannot be empty")
    t = require_torch()
    base = np.stack([np.asarray(row["base"], dtype=np.float32) for row in rows])
    relation = np.stack([np.asarray(row["relation"], dtype=np.float32) for row in rows])
    masks = np.stack([np.asarray(row["action_mask"], dtype=bool) for row in rows])
    actions = np.asarray([int(row["action"]) for row in rows], dtype=np.int64)
    old_log_probs = np.asarray([float(row["logprob"]) for row in rows], dtype=np.float32)
    advantages = np.asarray([float(row["gae"]) for row in rows], dtype=np.float32)
    returns = np.asarray([float(row["return"]) for row in rows], dtype=np.float32)
    if old_policy is not None:
        old_logits, _old_values = old_policy.forward_parts(base, relation)
        old_dist = masked_categorical(
            t.as_tensor(old_logits, dtype=t.float32), t.as_tensor(masks, dtype=t.bool)
        )
        old_log_probs = (
            old_dist.log_prob(t.as_tensor(actions, dtype=t.int64)).detach().cpu().numpy()
        )
    normalized = (advantages - advantages.mean()) / max(float(advantages.std()), 1.0e-8)
    inputs = t.as_tensor(policy.encode_parts(base, relation), dtype=t.float32)
    mask_tensor = t.as_tensor(masks, dtype=t.bool)
    action_tensor = t.as_tensor(actions, dtype=t.int64)
    old_log_tensor = t.as_tensor(old_log_probs, dtype=t.float32)
    advantage_tensor = t.as_tensor(normalized, dtype=t.float32)
    return_tensor = t.as_tensor(returns, dtype=t.float32)
    policy.model.zero_grad(set_to_none=True)
    logits, values = policy.model(inputs)
    distribution = masked_categorical(logits, mask_tensor)
    new_log_probs = distribution.log_prob(action_tensor)
    ratio = t.exp(new_log_probs - old_log_tensor)
    unclipped = ratio * advantage_tensor
    clipped = t.clamp(ratio, 0.8, 1.2) * advantage_tensor
    policy_loss = -t.minimum(unclipped, clipped).mean()
    value_loss = 0.5 * t.square(values - return_tensor).mean()
    entropy = distribution.entropy().mean()
    loss = policy_loss + value_loss - 0.01 * entropy
    loss.backward()
    gradients: dict[str, np.ndarray[Any, Any]] = {}
    for name in ("trunk.0.weight", "trunk.2.weight", "policy_head.weight", "value_head.weight"):
        parameter = dict(policy.model.named_parameters())[name]
        if parameter.grad is None:
            raise RuntimeError(f"missing gradient for {name}")
        gradients[name] = (
            parameter.grad.detach().cpu().numpy().astype(np.float64, copy=True).reshape(-1)
        )
    summary = {
        "rows": len(rows),
        "loss": float(loss.detach().cpu()),
        "policy_loss": float(policy_loss.detach().cpu()),
        "value_loss": float(value_loss.detach().cpu()),
        "entropy": float(entropy.detach().cpu()),
        "layers": {
            name: {
                "norm": float(np.linalg.norm(values)),
                "finite": bool(np.isfinite(values).all()),
            }
            for name, values in gradients.items()
        },
        "vectors": gradients,
        "optimizer_updates": 0,
        "optimizer_step_calls": 0,
        "off_policy_fixed_state": True,
    }
    policy.model.zero_grad(set_to_none=True)
    return summary


def sample_rows_for_gradient(payload: Mapping[str, Any], limit: int) -> list[dict[str, Any]]:
    """Select a deterministic prefix from an in-memory frozen rollout."""

    rows = cast(list[dict[str, Any]], payload["internal_rows"])
    return rows[: min(limit, len(rows))]


def gradient_conflict(
    policies: Mapping[int, Mapping[str, FrozenPolicy]],
    rollouts: Mapping[tuple[str, str], Mapping[str, Any]],
) -> dict[str, Any]:
    """Measure fixed-batch PPO-style control/mixed gradient alignment."""

    control_rows = sample_rows_for_gradient(
        rollouts[("V2", "M2_SSS")], 256
    ) + sample_rows_for_gradient(rollouts[("V2", "M3_D0_3")], 256)
    mixed_rows: list[dict[str, Any]] = []
    for ecology in F12_MIXED_ECOLOGIES:
        mixed_rows.extend(sample_rows_for_gradient(rollouts[("V2", ecology)], 128))
    result: dict[str, Any] = {
        "protocol": "stage_f12_frozen_ppo_gradient_conflict_v1",
        "control_definition": "M2 plus M3 fixed V2-behavior minibatch",
        "mixed_definition": "M7-M12 fixed V2-behavior minibatches",
        "off_policy_fixed_state": True,
        "minibatches": {"control": len(control_rows), "mixed": len(mixed_rows)},
        "by_milestone": {},
    }
    for step, model_map in sorted(policies.items()):
        model_result: dict[str, Any] = {}
        for model_id in ("V2", "C11", "C9"):
            control = ppo_style_gradient(model_map[model_id], control_rows)
            mixed = ppo_style_gradient(model_map[model_id], mixed_rows)
            control_vector = np.concatenate(list(control["vectors"].values()))
            mixed_vector = np.concatenate(list(mixed["vectors"].values()))
            similarity = gradient_cosine(control_vector.tolist(), mixed_vector.tolist())
            model_result[model_id] = {
                "control": {key: value for key, value in control.items() if key != "vectors"},
                "mixed": {key: value for key, value in mixed.items() if key != "vectors"},
                "control_norm": float(np.linalg.norm(control_vector)),
                "mixed_norm": float(np.linalg.norm(mixed_vector)),
                "control_mixed_dot": float(np.dot(control_vector, mixed_vector)),
                "control_mixed_cosine": similarity,
                "classification": classify_gradient_cosine(similarity),
            }
        result["by_milestone"][str(step)] = model_result
    write_json(OUT / "gradients" / "summary.json", result)
    return result


def bucket_attribution(
    policies: Mapping[int, Mapping[str, FrozenPolicy]],
    rollouts: Mapping[tuple[str, str], Mapping[str, Any]],
    gradient_summary: Mapping[str, Any],
) -> dict[str, Any]:
    """Project fixed ecology gradients onto the locked F.4 curriculum buckets."""

    bucket_ecologies: Mapping[str, tuple[str, ...]] = {
        "ANCHOR_HISTORICAL": ("M3_D0_3",),
        "STRATEGIC_DUAL": ("M2_SSS",),
        "MIXED_STRATEGIC_EXPERT": F12_MIXED_ECOLOGIES,
        "EXPERT_CONTROL": ("M13_EXPERT_TRIPLE",),
        "CONVERSION_CHALLENGE": ("M8_S_NEW_SLD_QB", "M10_S_NEW_QB_HHE", "M12_S_NEW_SLD_HHE"),
    }
    result: dict[str, Any] = {
        "protocol": "stage_f12_curriculum_bucket_gradient_attribution_v1",
        "bucket_sources": {key: list(value) for key, value in bucket_ecologies.items()},
        "interpretation": (
            "anti-alignment is a diagnostic proxy and is not causal evidence of imbalance"
        ),
        "by_milestone": {},
    }
    for step, model_map in sorted(policies.items()):
        step_result: dict[str, Any] = {}
        for model_id in ("V2", "C11", "C9"):
            bucket_vectors: dict[str, np.ndarray[Any, Any]] = {}
            bucket_result: dict[str, Any] = {}
            for bucket, ecologies in bucket_ecologies.items():
                rows: list[dict[str, Any]] = []
                for ecology in ecologies:
                    payload = rollouts.get(("V2", ecology))
                    if payload is not None:
                        rows.extend(sample_rows_for_gradient(payload, 128))
                if not rows:
                    bucket_result[bucket] = {"status": "NO_DIRECT_FROZEN_ROLLOUT"}
                    continue
                gradient = ppo_style_gradient(model_map[model_id], rows)
                vector = np.concatenate(list(gradient["vectors"].values()))
                bucket_vectors[bucket] = vector
                bucket_result[bucket] = {
                    "rows": len(rows),
                    "norm": float(np.linalg.norm(vector)),
                    "loss": gradient["loss"],
                    "off_policy_fixed_state": True,
                }
            if bucket_vectors:
                reference = np.mean(np.stack(list(bucket_vectors.values())), axis=0)
                for bucket, vector in bucket_vectors.items():
                    bucket_result[bucket]["cosine_to_bucket_mean"] = gradient_cosine(
                        vector.tolist(), reference.tolist()
                    )
                    bucket_result[bucket]["classification_vs_bucket_mean"] = (
                        classify_gradient_cosine(
                            float(bucket_result[bucket]["cosine_to_bucket_mean"])
                        )
                    )
            step_result[model_id] = bucket_result
        result["by_milestone"][str(step)] = step_result
    write_json(OUT / "bucket_attribution" / "summary.json", result)
    return result


def relational_reliance(
    bundles: Mapping[str, Sequence[Mapping[str, Any]]],
    policies: Mapping[int, Mapping[str, FrozenPolicy]],
    cache: Mapping[
        tuple[int, str, str],
        tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]],
    ],
) -> dict[str, Any]:
    """Measure candidate input sensitivity and first-layer relational contribution."""

    t = require_torch()
    final_step = F12_MILESTONES[-1]
    result: dict[str, Any] = {
        "protocol": "stage_f12_relational_reliance_frozen_public_states_v1",
        "groups": {
            "C11": {"R2": [0, 4], "R3": [4, 10], "R4": [10, 15]},
            "C9": {"R2": [0, 4], "R3": [4, 10], "R4": [10, 16]},
        },
        "by_model": {},
    }
    for model_id in ("C11", "C9"):
        policy = policies[final_step][model_id]
        model_result: dict[str, Any] = {}
        for bundle_name in ("M2", "M3", "MIXED"):
            rows = list(bundles[bundle_name])[:512]
            base, relation, masks = arrays_for_rows(rows)
            inputs = t.as_tensor(
                policy.encode_parts(base, relation), dtype=t.float32
            ).requires_grad_(True)
            logits, values = policy.model(inputs)
            selected = cache[(final_step, model_id, bundle_name)][2][: len(rows)]
            selected_tensor = t.as_tensor(selected, dtype=t.int64)
            selected_logits = logits.gather(1, selected_tensor[:, None]).sum()
            selected_values = values.sum()
            logit_gradient = t.autograd.grad(selected_logits, inputs, retain_graph=True)[0]
            value_gradient = t.autograd.grad(selected_values, inputs)[0]
            weights = dict(policy.model.named_parameters())["trunk.0.weight"].detach()
            base_contribution = t.matmul(inputs[:, :447], weights[:, :447].T)
            relational_contribution = t.matmul(inputs[:, 447:], weights[:, 447:].T)
            base_norm = t.linalg.vector_norm(base_contribution, dim=1).detach().cpu().numpy()
            relation_norm = (
                t.linalg.vector_norm(relational_contribution, dim=1).detach().cpu().numpy()
            )
            grad_base = t.linalg.vector_norm(logit_gradient[:, :447], dim=1).detach().cpu().numpy()
            grad_relation = (
                t.linalg.vector_norm(logit_gradient[:, 447:], dim=1).detach().cpu().numpy()
            )
            value_base = t.linalg.vector_norm(value_gradient[:, :447], dim=1).detach().cpu().numpy()
            value_relation = (
                t.linalg.vector_norm(value_gradient[:, 447:], dim=1).detach().cpu().numpy()
            )
            # The mask is deliberately checked here even though the selected
            # action came from the same frozen public-state cache.
            if not np.asarray(masks[np.arange(len(rows)), selected], dtype=bool).all():
                raise RuntimeError("relational reliance selected an illegal fixed-state action")
            model_result[bundle_name] = {
                "rows": len(rows),
                "first_layer_relational_contribution_norm": float(np.mean(relation_norm)),
                "first_layer_base_contribution_norm": float(np.mean(base_norm)),
                "first_layer_relational_to_base_ratio": float(
                    np.mean(relation_norm / np.maximum(base_norm, 1.0e-8))
                ),
                "selected_logit_gradient_base_norm": float(np.mean(grad_base)),
                "selected_logit_gradient_relational_norm": float(np.mean(grad_relation)),
                "selected_logit_gradient_relational_to_base_ratio": float(
                    np.mean(grad_relation / np.maximum(grad_base, 1.0e-8))
                ),
                "value_gradient_base_norm": float(np.mean(value_base)),
                "value_gradient_relational_norm": float(np.mean(value_relation)),
                "value_gradient_relational_to_base_ratio": float(
                    np.mean(value_relation / np.maximum(value_base, 1.0e-8))
                ),
                "finite": bool(
                    np.isfinite(relation_norm).all() and np.isfinite(grad_relation).all()
                ),
            }
            policy.model.zero_grad(set_to_none=True)
        control = model_result["M2"]["selected_logit_gradient_relational_to_base_ratio"]
        mixed = model_result["MIXED"]["selected_logit_gradient_relational_to_base_ratio"]
        if control > mixed * 1.25:
            signal = "CONTROL_OVERRELIANCE_SIGNAL"
        elif mixed > control * 1.25:
            signal = "MIXED_SPECIALIZATION_SIGNAL"
        else:
            signal = "NO_CLEAR_SIGNAL"
        model_result["output_signal_classification"] = signal
        result["by_model"][model_id] = model_result
    write_json(OUT / "relational_reliance" / "summary.json", result)
    return result


def terminal_metrics(env: PuertoRicoEnv, seat: int) -> dict[str, Any]:
    """Extract public terminal and event-derived metrics for a branch."""

    if env.state is None or not env.final_scores or not env.ranking_groups:
        raise RuntimeError("counterfactual did not reach terminal state")
    rank = 1
    seat_rank = None
    for group in env.ranking_groups:
        if seat in group:
            seat_rank = rank
            break
        rank += len(group)
    if seat_rank is None:
        raise RuntimeError("counterfactual terminal rank is missing")
    produced = sold = shipped = shipping_vp = trade_income = 0
    for event in env.state.events:
        # Role/phase events are public but do not carry a player field; only
        # player-scoped production/trade/shipping events contribute here.
        if getattr(event, "player", None) != seat:
            continue
        if event.event_type is EventType.GOODS_PRODUCED:
            produced += sum(int(quantity) for _good, quantity in event.goods)
        elif event.event_type is EventType.GOOD_SOLD:
            sold += 1
            trade_income += int(event.doubloons)
        elif event.event_type is EventType.GOODS_SHIPPED:
            shipped += int(event.quantity)
            shipping_vp += int(event.victory_points)
    score = int(env.final_scores[seat])
    best = max(int(value) for value in env.final_scores.values())
    return {
        "rank": seat_rank,
        "score": score,
        "score_margin": score - best,
        "vp": score,
        "produced": produced,
        "sold": sold,
        "trading_income": trade_income,
        "shipped": shipped,
        "shipping_vp": shipping_vp,
        "rounds": int(env.state.round_index),
        "end_reason": sorted(env.state.triggered_end_conditions),
    }


def run_counterfactual_branch(
    record: Mapping[str, Any],
    action_id: int,
    d0: FrozenPolicy,
    *,
    continuation_seed: int,
) -> dict[str, Any]:
    """Force one legal macro action and use D0 for the common continuation."""

    if action_id >= 128:
        raise ValueError("F12 counterfactual branch requires a macro action")
    state = state_for_record(record)
    state.rng = random.Random(continuation_seed)
    env = PuertoRicoEnv(config=state.config)
    env.state = state
    env.terminated = False
    env.truncated = False
    env._micro = None  # type: ignore[attr-defined]
    env.step(int(action_id))
    d0_policies = {seat: d0 for seat in range(4)}
    while not env.done:
        actor = env.agent_selection
        if env.state is None or env.state.pending_decision is None:
            raise RuntimeError("counterfactual continuation has no decision")
        observation = env.observe(actor)
        action = int(
            d0_policies[actor].act(observation, env.state.pending_decision, env.action_mask(actor))
        )
        env.step(action)
    return terminal_metrics(env, int(record["actor"]))


def counterfactual_audit(
    bundles: Mapping[str, Sequence[Mapping[str, Any]]],
    cache: Mapping[
        tuple[int, str, str],
        tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]],
    ],
    d0: FrozenPolicy,
) -> dict[str, Any]:
    """Evaluate paired fixed-state role-action branches with common seeds."""

    final_step = F12_MILESTONES[-1]
    rows = bundles["M2"]
    selected: list[tuple[int, Mapping[str, Any]]] = []
    v2_actions = cache[(final_step, "V2", "M2")][2]
    c11_actions = cache[(final_step, "C11", "M2")][2]
    c9_actions = cache[(final_step, "C9", "M2")][2]
    for index, row in enumerate(rows):
        if str(row["decision_kind"]) != "choose_role":
            continue
        if int(c11_actions[index]) != int(v2_actions[index]) or int(c9_actions[index]) != int(
            v2_actions[index]
        ):
            selected.append((index, row))
        if len(selected) >= 50:
            break
    if len(selected) < 50:
        raise RuntimeError(
            f"counterfactual selection requires 50 role divergence states; got {len(selected)}"
        )
    branch_names = ("V2", "C11", "C9")
    branch_rows: list[dict[str, Any]] = []
    for state_index, row in selected:
        actions = {
            "V2": int(v2_actions[state_index]),
            "C11": int(c11_actions[state_index]),
            "C9": int(c9_actions[state_index]),
        }
        for continuation_index in range(16):
            continuation_seed = BASE_SEED + 20_000_000 + state_index * 101 + continuation_index
            outcomes: dict[str, Any] = {}
            for branch in branch_names:
                outcomes[branch] = run_counterfactual_branch(
                    cast(dict[str, Any], row["record"]),
                    actions[branch],
                    d0,
                    continuation_seed=continuation_seed,
                )
            branch_rows.append(
                {
                    "state_id": row["state_id"],
                    "state_index": state_index,
                    "continuation_seed": continuation_seed,
                    "actions": actions,
                    "outcomes": outcomes,
                }
            )
    summary: dict[str, Any] = {
        "protocol": "stage_f12_fixed_state_counterfactual_v1",
        "states": len(selected),
        "continuations_per_state": 16,
        "branches": list(branch_names),
        "common_d0_continuation": True,
        "causal_claim": False,
        "metrics": {},
    }
    for branch in branch_names:
        for metric in ("rank", "score_margin", "vp", "trading_income", "shipping_vp", "rounds"):
            values = [float(row["outcomes"][branch][metric]) for row in branch_rows]
            summary["metrics"].setdefault(branch, {})[metric] = {
                "mean": float(np.mean(values)),
                "p05": float(np.quantile(values, 0.05)),
                "p95": float(np.quantile(values, 0.95)),
                "count": len(values),
            }
    for branch in ("C11", "C9"):
        summary["metrics"][branch]["delta_vs_V2"] = {}
        for metric in ("rank", "score_margin", "vp", "trading_income", "shipping_vp", "rounds"):
            deltas = [
                float(row["outcomes"][branch][metric]) - float(row["outcomes"]["V2"][metric])
                for row in branch_rows
            ]
            summary["metrics"][branch]["delta_vs_V2"][metric] = {
                "mean": float(np.mean(deltas)),
                "p05": float(np.quantile(deltas, 0.05)),
                "p95": float(np.quantile(deltas, 0.95)),
                "worse_action_share": float(np.mean(np.asarray(deltas) > 0))
                if metric == "rank"
                else None,
            }
    write_json(
        OUT / "counterfactuals" / "selected_states.json",
        [{"state_id": row["state_id"], "record": row["record"]} for _index, row in selected],
    )
    write_json(OUT / "counterfactuals" / "results.json", branch_rows)
    write_json(OUT / "counterfactuals" / "summary.json", summary)
    return summary


def load_counterfactual_summary() -> dict[str, Any]:
    """Reload a completed counterfactual summary during a post-processing retry."""

    path = OUT / "counterfactuals" / "summary.json"
    if not path.is_file():
        raise FileNotFoundError(f"missing reusable counterfactual summary: {path}")
    summary = cast(dict[str, Any], read_json(path))
    if int(summary.get("states", 0)) < 50 or int(summary.get("continuations_per_state", 0)) < 16:
        raise ValueError(f"counterfactual summary does not meet F.12 minimums: {path}")
    return summary


def expanded_worker(
    task: tuple[str, str, str, str, str, tuple[int, ...], tuple[tuple[str, ...], ...]],
) -> list[dict[str, Any]]:
    """Process-pool worker for paired expanded M2/M3 tables."""

    model_id, representation, checkpoint, d0_checkpoint, ecology, seeds, assignments = task
    configure_f12_torch()
    candidate = load_frozen_policy(Path(checkpoint), representation)
    d0 = load_frozen_policy(Path(d0_checkpoint), "formal-v2", expected_steps=(1_300_000,))
    rows: list[dict[str, Any]] = []
    for seed in seeds:
        for permutation_index, labels in enumerate(assignments):
            row = play_assigned_game(
                seed=int(seed),
                permutation_index=permutation_index,
                labels=tuple(labels),
                model_policies={"E": candidate, "D0": d0},  # type: ignore[arg-type]
            )
            row["_f12_ecology"] = ecology
            row["_f12_model"] = model_id
            rows.append(row)
    return rows


def configure_f12_torch() -> None:
    """Configure deterministic single-threaded CPU inference."""

    t = require_torch()
    t.set_num_threads(1)
    try:
        t.set_num_interop_threads(1)
    except RuntimeError:
        pass


def run_expanded_tables(workers: int) -> dict[str, list[dict[str, Any]]]:
    """Run the requested expanded diagnostic M2 and M3 tables."""

    d0_path = protected_paths()["D0"]
    assignment_map = {"M2": protocol_assignments("M2_SSS"), "M3": protocol_assignments("M3_D0_3")}
    seed_map = {
        "M2": tuple(
            BASE_SEED + 30_000_000 + index
            for index in range(math.ceil(EXPANDED_M2_GAMES / len(assignment_map["M2"])))
        ),
        "M3": tuple(
            BASE_SEED + 31_000_000 + index
            for index in range(math.ceil(EXPANDED_M3_GAMES / len(assignment_map["M3"])))
        ),
    }
    outputs: dict[str, list[dict[str, Any]]] = {}
    for model_id in F12_MODELS:
        model_rows: list[dict[str, Any]] = []
        for ecology_key, ecology in (("M2", "M2_SSS"), ("M3", "M3_D0_3")):
            task = (
                model_id,
                MODEL_REPRESENTATION[model_id],
                str(checkpoint_path(model_id, F12_MILESTONES[-1])),
                str(d0_path),
                ecology,
                seed_map[ecology_key],
                assignment_map[ecology_key],
            )
            if workers <= 1:
                chunk_rows = expanded_worker(task)
            else:
                worker_count = min(workers, len(seed_map[ecology_key]))
                chunks = tuple(
                    tuple(seed_map[ecology_key][index::worker_count])
                    for index in range(worker_count)
                )
                tasks = tuple((*task[:5], chunk, task[6]) for chunk in chunks)
                chunk_rows = []
                with ProcessPoolExecutor(max_workers=worker_count) as executor:
                    for part in executor.map(expanded_worker, tasks):
                        chunk_rows.extend(part)
                chunk_rows.sort(key=lambda row: (int(row["seed"]), int(row["permutation_index"])))
            model_rows.extend(chunk_rows)
        outputs[model_id] = model_rows
        write_jsonl(OUT / "m2_expanded" / f"{model_id.lower()}_m2_m3.jsonl", model_rows)
    return outputs


def expanded_metric_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """Extract the focal E seat's public outcome metrics."""

    players = [player for player in row["players"] if str(player["label"]) == "E"]
    if len(players) != 1:
        raise ValueError("expanded row must contain exactly one E player")
    player = players[0]
    behavior = cast(dict[str, Any], player["behavior"])
    return {
        "seed": int(row["seed"]),
        "permutation_index": int(row["permutation_index"]),
        "first_place": float(bool(player["first_place"])),
        "rank": float(player["rank"]),
        "score": float(player["score"]),
        "score_margin": float(player["score_margin"]),
        "trading_income": float(behavior.get("trading_income", 0.0)),
        "shipping_vp": float(behavior.get("shipping_vp", 0.0)),
        "rounds": float(row.get("rounds", 0.0)),
    }


def summarize_expanded_tables(outputs: Mapping[str, Sequence[Mapping[str, Any]]]) -> dict[str, Any]:
    """Summarize expanded tables with 500 seed-clustered bootstrap replicates."""

    result: dict[str, Any] = {
        "protocol": "stage_f12_expanded_m2_m3_diagnostic_v1",
        "diagnostic_label": "DIAGNOSTIC M2 EXPANSION — NOT FORMAL H1-H13 HOLDOUT",
        "m3_label": "EXPANDED M3 CONTROL ECOLOGY — DIAGNOSTIC ONLY",
        "bootstrap": {"method": "seed_clustered_percentile", "replicates": BOOTSTRAP_REPLICATES},
        "by_model": {},
        "paired_deltas_vs_v2": {},
    }
    metric_names = (
        "first_place",
        "rank",
        "score",
        "score_margin",
        "trading_income",
        "shipping_vp",
        "rounds",
    )
    normalized: dict[str, dict[tuple[int, int], dict[str, Any]]] = {}
    for model_id, rows in outputs.items():
        by_ecology: dict[str, list[dict[str, Any]]] = {"M2_SSS": [], "M3_D0_3": []}
        for row in rows:
            ecology = str(row["_f12_ecology"])
            by_ecology.setdefault(ecology, []).append(expanded_metric_row(row))
        normalized[model_id] = {
            (int(row["seed"]), int(row["permutation_index"])): {
                "ecology": str(row["_f12_ecology"]),
                **expanded_metric_row(row),
            }
            for row in rows
        }
        model_result: dict[str, Any] = {}
        for ecology, metric_rows in by_ecology.items():
            ecology_result: dict[str, Any] = {"games": len(metric_rows), "metrics": {}}
            for metric in metric_names:
                ecology_result["metrics"][metric] = seed_clustered_bootstrap(
                    [{"seed": row["seed"], "value": row[metric]} for row in metric_rows],
                    "value",
                    replicates=BOOTSTRAP_REPLICATES,
                    seed=BASE_SEED + sum(ord(char) for char in model_id + ecology + metric),
                )
            model_result[ecology] = ecology_result
        result["by_model"][model_id] = model_result
    for model_id in ("C11", "C9"):
        deltas: dict[str, Any] = {}
        for ecology in ("M2_SSS", "M3_D0_3"):
            for metric in metric_names:
                delta_rows = []
                for key, candidate_row in normalized[model_id].items():
                    base_row = normalized["V2"].get(key)
                    if base_row is None or candidate_row["ecology"] != ecology:
                        continue
                    delta_rows.append(
                        {
                            "seed": candidate_row["seed"],
                            "value": candidate_row[metric] - base_row[metric],
                        }
                    )
                deltas[f"{ecology}:{metric}"] = seed_clustered_bootstrap(
                    delta_rows,
                    "value",
                    replicates=BOOTSTRAP_REPLICATES,
                    seed=BASE_SEED
                    + sum(ord(char) for char in model_id + ecology + metric + "delta"),
                )
        result["paired_deltas_vs_v2"][model_id] = deltas
    write_json(OUT / "m2_expanded" / "summary.json", result)
    return result


def load_expanded_summary() -> dict[str, Any]:
    """Reload a completed expanded-table summary during a retry."""

    path = OUT / "m2_expanded" / "summary.json"
    if not path.is_file():
        raise FileNotFoundError(f"missing reusable expanded summary: {path}")
    return cast(dict[str, Any], read_json(path))


def evidence_matrix(
    drift: Mapping[str, Any],
    taxonomy: Mapping[str, Any],
    roles: Mapping[str, Any],
    critic: Mapping[str, Any],
    gradients: Mapping[str, Any],
    buckets: Mapping[str, Any],
    relational: Mapping[str, Any],
    expanded: Mapping[str, Any],
) -> dict[str, Any]:
    """Assemble the H1-H8 evidence matrix without claiming a proven cause."""

    final_gradients = gradients["by_milestone"][str(F12_MILESTONES[-1])]
    conflict_signal = any(
        str(final_gradients[model_id]["classification"]) == "CONFLICTING"
        for model_id in ("V2", "C11", "C9")
    )
    critic_lead = any(
        str(value["classification"]) == "CRITIC_LEADS" for value in critic["lead_lag"].values()
    )
    role_signal = bool(roles.get("role_selection_concentration_signal", False))
    expanded_deltas = expanded.get("paired_deltas_vs_v2", {})
    rank_deltas: list[float] = []
    for model_id in ("C11", "C9"):
        item = expanded_deltas.get(model_id, {}).get("M2_SSS:rank")
        if item is not None:
            rank_deltas.append(float(item["value"]))
    robust_m2_regression = bool(rank_deltas) and all(value > 0.05 for value in rank_deltas)
    relational_signal = any(
        str(relational["by_model"][model_id]["output_signal_classification"]) != "NO_CLEAR_SIGNAL"
        for model_id in ("C11", "C9")
    )
    taxonomy_role_share = max(
        [
            float(item["share"])
            for item in taxonomy.get("combined_top10", [])
            if str(item["category"]) == "role selection"
        ]
        or [0.0]
    )
    conversion_deltas = []
    for model_id in ("C11", "C9"):
        value = expanded_deltas.get(model_id, {}).get("M2_SSS:shipping_vp")
        if value is not None:
            conversion_deltas.append(float(value["value"]))
    evidence: dict[str, dict[str, Any]] = {
        "H1": {
            "hypothesis": "control-specific policy drift",
            "signal": "persistent candidate/V2 divergence on M2 and M3 fixed public states",
            "confidence": "MEDIUM" if robust_m2_regression else "LOW",
            "observed": robust_m2_regression,
        },
        "H2": {
            "hypothesis": "critic calibration drift",
            "signal": "critic fixed-state/rollout calibration and lead-lag audit",
            "confidence": "MEDIUM" if critic_lead else "LOW",
            "observed": critic_lead,
        },
        "H3": {
            "hypothesis": "shared-trunk gradient conflict",
            "signal": "control versus M7-M12 frozen PPO-style gradient cosine",
            "confidence": "MEDIUM" if conflict_signal else "LOW",
            "observed": conflict_signal,
        },
        "H4": {
            "hypothesis": "curriculum update imbalance",
            "signal": "F4 bucket mix and floor contract was unchanged and paired",
            "confidence": "LOW",
            "observed": False,
        },
        "H5": {
            "hypothesis": "relational over-reliance",
            "signal": "first-layer and selected-logit/value input sensitivity ratios",
            "confidence": "MEDIUM" if relational_signal else "LOW",
            "observed": relational_signal,
        },
        "H6": {
            "hypothesis": "role-selection shift",
            "signal": "public role frequency and proxy audit",
            "confidence": "MEDIUM" if role_signal else "LOW",
            "observed": role_signal,
            "role_selection_divergence_share": taxonomy_role_share,
        },
        "H7": {
            "hypothesis": "endgame conversion shift",
            "signal": "expanded M2/M3 shipping/trade/round outcome deltas",
            "confidence": "MEDIUM" if any(value < -0.05 for value in conversion_deltas) else "LOW",
            "observed": any(value < -0.05 for value in conversion_deltas),
        },
        "H8": {
            "hypothesis": "mixed-ecology specialization",
            "signal": "mixed-state drift and M7-M12 frozen bucket comparison",
            "confidence": "MEDIUM" if F12_MIXED_ECOLOGIES else "LOW",
            "observed": True,
        },
    }
    actionable = conflict_signal or critic_lead or role_signal or relational_signal
    route = route_next_experiment(
        gradient_conflict=conflict_signal,
        critic_leads=critic_lead,
        role_concentrated=role_signal,
        robust_m2_regression=robust_m2_regression,
        actionable_mechanism=actionable,
    )
    ranking = sorted(
        (
            {
                "hypothesis": key,
                "confidence": value["confidence"],
                "observed": value["observed"],
            }
            for key, value in evidence.items()
        ),
        key=lambda item: (
            -(1 if item["confidence"] == "HIGH" else 2 if item["confidence"] == "MEDIUM" else 3),
            item["hypothesis"],
        ),
    )
    result = {
        "protocol": "stage_f12_evidence_matrix_and_router_v1",
        "hypotheses": evidence,
        "top_ranked_signals": ranking[:3],
        "no_proven_cause_claim": True,
        "next_experiment": route,
        "router_rule_inputs": {
            "repeatable_shared_trunk_conflict": conflict_signal,
            "critic_leads": critic_lead,
            "role_selection_concentration": role_signal,
            "robust_m2_regression": robust_m2_regression,
            "actionable_mechanism": actionable,
        },
        "defaults": {
            "network": "KEEP 128-128",
            "reward": "KEEP terminal_rank",
            "curriculum": "KEEP FIXED",
        },
    }
    write_json(OUT / "evidence_matrix" / "summary.json", result)
    write_json(
        OUT / "decision_router" / "summary.json",
        {
            "protocol": "stage_f12_decision_router_v1",
            "selected_route": route,
            "exactly_one_route": True,
            "reason": result["router_rule_inputs"],
            "no_training_authorized_by_f12": True,
        },
    )
    return result


def no_update_proof(
    before_files: Mapping[str, Any],
    before_parameters: Mapping[str, str],
    *,
    output_checkpoint_count_before: int,
) -> dict[str, Any]:
    """Prove the diagnostic did not mutate protected parameters or checkpoints."""

    after_files = protected_manifest()
    after_parameters = model_digest_manifest()
    checkpoint_count_after = len(list(OUT.rglob("*.pt"))) if OUT.exists() else 0
    unchanged_files = before_files == after_files
    unchanged_parameters = dict(before_parameters) == dict(after_parameters)
    no_new_checkpoints = checkpoint_count_after == output_checkpoint_count_before
    result = {
        "protocol": "stage_f12_no_update_proof_v1",
        "optimizer_constructed": False,
        "optimizer_updates": 0,
        "optimizer_step_calls": 0,
        "new_checkpoint_count": checkpoint_count_after - output_checkpoint_count_before,
        "protected_checkpoint_bytes_unchanged": unchanged_files,
        "protected_parameter_digests_unchanged": unchanged_parameters,
        "no_new_checkpoint_artifact": no_new_checkpoints,
        "status": "PASS"
        if unchanged_files and unchanged_parameters and no_new_checkpoints
        else "FAIL",
        "before_protected": before_files,
        "after_protected": after_files,
    }
    write_json(OUT / "no_update_proof.json", result)
    return result


def validation_summary(
    bundles: Mapping[str, Sequence[Mapping[str, Any]]],
    rollouts: Mapping[tuple[str, str], Mapping[str, Any]],
    gradient_summary: Mapping[str, Any],
    expanded: Mapping[str, Any],
) -> dict[str, Any]:
    """Record the local validation checks that are intrinsic to F.12."""

    public_pass = all(
        bool(row["public_info_safe"])
        and "secret_vp" not in cast(dict[str, Any], row["record"])
        and "hidden_deck" not in cast(dict[str, Any], row["record"])
        for rows in bundles.values()
        for row in rows
    )
    finite_rollouts = all(
        all(
            math.isfinite(float(row[key]))
            for key in ("logprob", "value", "reward", "return", "gae")
        )
        for payload in rollouts.values()
        for row in payload["internal_rows"]
    )
    gradients_finite = all(
        bool(layer["finite"])
        for step in gradient_summary["by_milestone"]
        for model in ("V2", "C11", "C9")
        for field in ("control", "mixed")
        for layer in gradient_summary["by_milestone"][str(step)][model][field]["layers"].values()
    )
    expanded_counts = {
        model: {ecology: int(value["games"]) for ecology, value in details.items()}
        for model, details in expanded.get("by_model", {}).items()
    }
    expanded_m2_minimum = all(
        counts.get("M2_SSS", 0) >= 1000 for counts in expanded_counts.values()
    )
    expanded_m3_minimum = all(
        counts.get("M3_D0_3", 0) >= 500 for counts in expanded_counts.values()
    )
    result = {
        "protocol": "stage_f12_validation_summary_v1",
        "public_information_boundary": "PASS" if public_pass else "FAIL",
        "frozen_rollout_finite": "PASS" if finite_rollouts else "FAIL",
        "gradient_finite": "PASS" if gradients_finite else "FAIL",
        "expanded_table_counts": expanded_counts,
        "expanded_m2_minimum": expanded_m2_minimum,
        "expanded_m3_minimum": expanded_m3_minimum,
        "all_intrinsic_checks_pass": bool(
            public_pass
            and finite_rollouts
            and gradients_finite
            and expanded_m2_minimum
            and expanded_m3_minimum
        ),
        "external_commands": [
            "python -m pytest -q",
            "ruff check src tests scripts validation",
            "python -m compileall -q src scripts tests validation",
            "python -m mypy src",
            "python scripts/validate_replays.py",
        ],
    }
    write_json(OUT / "validation" / "summary.json", result)
    return result


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse runner options."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=min(4, max(1, os.cpu_count() or 1)))
    parser.add_argument(
        "--skip-expanded",
        action="store_true",
        help="development-only shortcut; the full F.12 execution leaves this off",
    )
    parser.add_argument(
        "--skip-counterfactual",
        action="store_true",
        help="development-only shortcut; the full F.12 execution leaves this off",
    )
    parser.add_argument(
        "--reuse-frozen-rollouts",
        action="store_true",
        help="reuse completed frozen rollout files during a post-processing retry",
    )
    parser.add_argument(
        "--reuse-counterfactual",
        action="store_true",
        help="reuse a completed counterfactual summary during a post-processing retry",
    )
    parser.add_argument(
        "--reuse-expanded",
        action="store_true",
        help="reuse a completed expanded-table summary during a post-processing retry",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run all F.12 diagnostics and persist a compact report input."""

    args = parse_args(argv)
    if args.workers <= 0:
        raise SystemExit("--workers must be positive")
    OUT.mkdir(parents=True, exist_ok=True)
    before_files = protected_manifest()
    before_parameters = model_digest_manifest()
    checkpoint_count_before = len(list(OUT.rglob("*.pt")))
    configure_f12_torch()

    reproduction = reproduce_f11_gate()
    if reproduction["status"] != "PASS":
        raise RuntimeError(
            "F11_REPRODUCTION_FAIL: persisted F11 gate does not match the locked table"
        )

    d0 = load_frozen_policy(protected_paths()["D0"], "formal-v2", expected_steps=(1_300_000,))
    rows, _by_id = load_frozen_rows()
    extra_m2 = collect_extra_states(
        load_frozen_policy(checkpoint_path("C11", F12_MILESTONES[-1]), "compact-c11"),
        d0,
        "M2_SSS",
        M2_TARGET,
        seed_offset=BASE_SEED + 1_000_000,
    )
    extra_m3 = collect_extra_states(
        load_frozen_policy(checkpoint_path("C11", F12_MILESTONES[-1]), "compact-c11"),
        d0,
        "M3_D0_3",
        M3_TARGET,
        seed_offset=BASE_SEED + 2_000_000,
    )
    bundles = bundle_rows(rows, [*extra_m2, *extra_m3])
    save_state_manifest(bundles)
    # The F.5 archive is intentionally large.  Only the selected public
    # bundles are needed after this point; release the remaining 4,500+ record
    # dictionaries before retaining model outputs and rollout rows.
    del rows, _by_id, extra_m2, extra_m3
    gc.collect()

    policies: dict[int, dict[str, FrozenPolicy]] = {}
    for step in F12_MILESTONES:
        policies[step] = {
            model_id: load_frozen_policy(
                checkpoint_path(model_id, step), MODEL_REPRESENTATION[model_id]
            )
            for model_id in F12_MODELS
        }
    drift, cache = policy_drift(bundles, policies, d0)
    taxonomy = action_taxonomy(bundles, cache)
    roles = role_audit(bundles, cache)

    rollouts: dict[tuple[str, str], dict[str, Any]] = {}
    selected_rollout_ecologies = ("M2_SSS", "M3_D0_3", "M8_S_NEW_SLD_QB")
    if args.reuse_frozen_rollouts:
        for model_id in F12_MODELS:
            for ecology in selected_rollout_ecologies:
                rollouts[(model_id, ecology)] = load_frozen_rollout(model_id, ecology)
        for ecology in (*F12_MIXED_ECOLOGIES, "M13_EXPERT_TRIPLE"):
            if ecology == "M8_S_NEW_SLD_QB":
                continue
            rollouts[("V2", ecology)] = load_frozen_rollout("V2", ecology)
    else:
        for model_id in F12_MODELS:
            for ecology in selected_rollout_ecologies:
                rollouts[(model_id, ecology)] = run_frozen_rollout(
                    model_id,
                    ecology,
                    policies[F12_MILESTONES[-1]][model_id],
                    d0,
                    games=FROZEN_ROLLOUT_GAMES,
                    seed_offset=BASE_SEED
                    + 3_000_000
                    + F12_MODELS.index(model_id) * 1_000_000
                    + selected_rollout_ecologies.index(ecology) * 100_000,
                )
        # The full M7-M12/M13 V2-only rollouts supply an auditable ecology basis
        # for gradient and curriculum comparisons without multiplying the
        # expensive candidate trajectory collection.
        for index, ecology in enumerate((*F12_MIXED_ECOLOGIES, "M13_EXPERT_TRIPLE")):
            # M8 is already collected above for every model with the larger
            # selected-rollout budget. Keep that record as the gradient/bucket
            # source instead of replacing it with the smaller V2-only ecology
            # basis run written to the same canonical filename.
            if ecology == "M8_S_NEW_SLD_QB" and ("V2", ecology) in rollouts:
                continue
            rollouts[("V2", ecology)] = run_frozen_rollout(
                "V2",
                ecology,
                policies[F12_MILESTONES[-1]]["V2"],
                d0,
                games=16,
                seed_offset=BASE_SEED + 9_000_000 + index * 100_000,
            )

    critic = critic_audit(bundles, policies, cache, rollouts)
    gradients = gradient_conflict(policies, rollouts)
    buckets = bucket_attribution(policies, rollouts, gradients)
    relational = relational_reliance(bundles, policies, cache)
    if args.reuse_counterfactual:
        counterfactual = load_counterfactual_summary()
    elif args.skip_counterfactual:
        counterfactual = {"status": "SKIPPED_DEVELOPMENT_OPTION"}
    else:
        counterfactual = counterfactual_audit(bundles, cache, d0)
    if args.reuse_expanded:
        expanded = load_expanded_summary()
    elif args.skip_expanded:
        expanded = {
            "status": "SKIPPED_DEVELOPMENT_OPTION",
            "by_model": {},
            "paired_deltas_vs_v2": {},
        }
    else:
        expanded_rows = run_expanded_tables(args.workers)
        expanded = summarize_expanded_tables(expanded_rows)
    evidence = evidence_matrix(
        drift, taxonomy, roles, critic, gradients, buckets, relational, expanded
    )
    validation = validation_summary(bundles, rollouts, gradients, expanded)
    no_update = no_update_proof(
        before_files,
        before_parameters,
        output_checkpoint_count_before=checkpoint_count_before,
    )
    top_summary = {
        "protocol": F12_PROTOCOL,
        "authorization": (
            "prompts/33_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_PROMPT.md"
        ),
        "read_only": True,
        "f11_reproduction": reproduction,
        "state_bundles": {name: len(value) for name, value in bundles.items()},
        "policy_drift": drift,
        "action_taxonomy": taxonomy,
        "role_selection": roles,
        "critic": critic,
        "gradients": gradients,
        "bucket_attribution": buckets,
        "relational_reliance": relational,
        "counterfactuals": counterfactual,
        "expanded_tables": expanded,
        "evidence_matrix": evidence,
        "validation": validation,
        "no_update_proof": no_update,
        "archive": {
            "prompt": "prompts/33_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_PROMPT.md",
            "report": "reports/36_STAGE_F12_COMPACT_PPO_OPTIMIZATION_CREDIT_DIAGNOSTIC_REPORT.md",
        },
    }
    write_json(OUT / "report_inputs" / "summary.json", top_summary)
    write_json(OUT / "summary.json", top_summary)
    print(
        json.dumps(
            {
                "status": "PASS"
                if no_update["status"] == "PASS" and validation["all_intrinsic_checks_pass"]
                else "FAIL",
                "output": str(OUT / "summary.json"),
                "route": evidence["next_experiment"],
                "no_update": no_update["status"],
                "state_bundles": top_summary["state_bundles"],
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
