"""F32 visible-state banks, strict checkpoint forks and independent sampling."""

from __future__ import annotations

import io
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from puerto_rico.rl.ppo import (
    PPOConfig,
    build_policy,
    load_checkpoint,
    require_torch,
    seed_everything,
)
from scripts.stage_f20 import file_sha256
from scripts.stage_f21 import ProtocolViolation, check_deadline, read_json
from scripts.stage_f30 import legal_log_probs, parent_policy_kl

ROOT = Path(__file__).resolve().parents[1]
F31_ROOT = ROOT / "runs/ppo_baseline/stage_f31_role_only_parent_anchor"
START_SHA = (
    "EBFF8D1973361CDF83386F936B4E1F85C0BA32588A1ADFE5790A94D43E2CDE2C",
    "B6ACD64E91031F8B57CC6C04407FA0BD08CFF0B0F396342CC149E624DFD8C9C9",
    "F0FFF755A11190D257868B0C6DC848B6FAF4D6F2CF3D161935966A6E245FB80F",
    "70FEB3C7C9CE0C3416596EBDF4BE2C210E9D7F1D1EA9DB3AC939CAB337F8E4FB",
    "B9BBC9BCB2A5E44183351D4726F5E37973257CCC1108F3C4BB4BE548141CE229",
)
BANK_COUNTS = {"FORMAL": 8, "PILOT": 2, "PROBE": 2, "INSTRUMENT": 1}


def start_checkpoint(replicate: int) -> tuple[Path, str]:
    if type(replicate) is not int or not 0 <= replicate < 5:
        raise ValueError("invalid replicate")
    item = read_json(F31_ROOT / "endpoint_models.json")[f"s{replicate}U"]
    path = Path(item["path"])
    if (
        item["sha256"].upper() != START_SHA[replicate]
        or file_sha256(path).upper() != START_SHA[replicate]
        or item["added_samples"] != 524288
        or item["updates"] != 256
    ):
        raise ProtocolViolation("F31-U endpoint identity changed")
    return path, START_SHA[replicate]


def fork_f31_u(
    path: Path, expected_sha: str, config: PPOConfig, fresh_seed: int
) -> tuple[Any, Any, dict[str, Any]]:
    if file_sha256(path).upper() != expected_sha.upper():
        raise ProtocolViolation("F31 start checkpoint changed")
    torch = require_torch()
    model = build_policy(config).to(config.device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    payload = load_checkpoint(path, model, optimizer, config)
    if (
        payload["global_env_steps"] != 2_872_864
        or payload["update_count"] != 1409
        or any(group["lr"] != 7.5e-5 for group in optimizer.param_groups)
        or not optimizer.state
    ):
        raise ProtocolViolation("unexpected F31-U starting identity")
    seed_everything(fresh_seed)
    return model, optimizer, payload


def load_readonly(path: Path, expected_sha: str, config: PPOConfig) -> Any:
    if file_sha256(path).upper() != expected_sha.upper():
        raise ProtocolViolation("readonly checkpoint changed")
    torch = require_torch()
    with torch.random.fork_rng(devices=[]):
        model = build_policy(config).to(config.device)
        optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
        load_checkpoint(path, model, optimizer, config)
    model.eval().requires_grad_(False)
    return model


def auxiliary_loss(
    arm: str,
    on_logits: Any,
    on_parent_logp: Any,
    on_mask: Any,
    bank_logits: Any | None = None,
    bank_parent_logp: Any | None = None,
    bank_mask: Any | None = None,
) -> Any:
    on = parent_policy_kl(on_logits, on_parent_logp, on_mask)
    if arm == "U":
        return 0.10 * on
    if arm == "K":
        return 0.20 * on
    if arm != "T" or any(x is None for x in (bank_logits, bank_parent_logp, bank_mask)):
        raise ValueError("unknown arm or missing rehearsal batch")
    return 0.10 * on + 0.10 * parent_policy_kl(bank_logits, bank_parent_logp, bank_mask)


def rehearsal_indices(
    bank: Sequence[Sequence[np.ndarray[Any, Any]]], sampler_seed: int, update_index: int
) -> np.ndarray[Any, Any]:
    if (
        len(bank) != 22
        or type(update_index) is not int
        or update_index < 0
        or type(sampler_seed) is not int
        or sampler_seed < 0
        or any(not games or any(not len(rows) for rows in games) for games in bank)
    ):
        raise ValueError("invalid rehearsal hierarchy")
    rng = np.random.default_rng(np.random.SeedSequence([sampler_seed, update_index]))
    result = np.empty(2048, dtype=np.int64)
    for j in range(2048):
        games = bank[int(rng.integers(22))]
        rows = games[int(rng.integers(len(games)))]
        result[j] = rows[int(rng.integers(len(rows)))]
    return result


def bank_directory(root: Path, split: str, replicate: int) -> Path:
    if split not in BANK_COUNTS or type(replicate) is not int or not 0 <= replicate < 5:
        raise ValueError("invalid bank identity")
    return root / "banks" / split.lower() / f"s{replicate}"


def bank_identity(root: Path, split: str, replicate: int) -> dict[str, Any]:
    from scripts import train_stage_f32 as runner

    namespace = read_json(root / "seed_manifest.json")["namespaces"][f"BANK_{split}_s{replicate}"]
    return {
        "protocol": runner.PROTOCOL,
        "split": split,
        "replicate": replicate,
        "source_hash": runner.verify_source(root),
        "input_hash": file_sha256(root / "input_manifest.json"),
        "seed_hash": file_sha256(root / "seed_manifest.json"),
        "namespace": namespace,
        "teacher_sha256": runner.PARENT_SHA256,
        "observation_scope": "POLICY_VISIBLE_ONLY",
        "sampling": "TABLE_GAME_ROW_EQUAL",
        "usage": "READONLY_MECHANISM" if split == "PROBE" else "T_AUXILIARY_TRAINING_ONLY",
    }


def validate_arrays(arrays: Mapping[str, Any], game_count: int) -> None:
    from puerto_rico.rl.action_codec import ActionCodec
    from puerto_rico.rl.ppo import policy_input_size

    expected = {"observations", "masks", "parent_logp", "game", "kind", "actions"}
    if set(arrays) != expected:
        raise ProtocolViolation("bank array schema differs")
    obs, masks, logp = (arrays[k] for k in ("observations", "masks", "parent_logp"))
    n = len(obs)
    if (
        not n
        or obs.ndim != 2
        or obs.shape[1] != policy_input_size()
        or obs.dtype != np.float32
        or masks.shape != (n, ActionCodec.action_space_size)
        or masks.dtype != np.bool_
        or logp.shape != masks.shape
        or logp.dtype != np.float32
        or not np.isfinite(obs).all()
        or not np.isfinite(logp).all()
        or not masks.any(axis=1).all()
        or np.any(logp[~masks] != 0)
    ):
        raise ProtocolViolation("bank visible inputs invalid")
    p = np.where(masks, np.exp(logp), 0)
    if not np.allclose(p.sum(1), 1, atol=1e-5, rtol=1e-5):
        raise ProtocolViolation("bank teacher probabilities invalid")
    for name in ("game", "kind", "actions"):
        if arrays[name].shape != (n,) or not np.issubdtype(arrays[name].dtype, np.integer):
            raise ProtocolViolation("bank provenance shape differs")
    games, actions = arrays["game"], arrays["actions"]
    if set(games.tolist()) != set(range(game_count)):
        raise ProtocolViolation("bank games incomplete")
    if (
        np.any((actions < 0) | (actions >= masks.shape[1]))
        or not masks[np.arange(n), actions].all()
    ):
        raise ProtocolViolation("bank recorded illegal action")


def load_bank(root: Path, split: str, replicate: int) -> dict[str, Any]:
    directory = bank_directory(root, split, replicate)
    commit = read_json(directory / "commit.json")
    if commit.get("identity") != bank_identity(root, split, replicate):
        raise ProtocolViolation("bank identity changed")
    for name, sha in commit["files"].items():
        if name not in {"rows.npz", "games.json"} or file_sha256(directory / name) != sha:
            raise ProtocolViolation("bank committed file changed")
    if set(commit["files"]) != {"rows.npz", "games.json"}:
        raise ProtocolViolation("bank inventory differs")
    with np.load(directory / "rows.npz", allow_pickle=False) as data:
        arrays = {name: data[name].copy() for name in data.files}
    games = read_json(directory / "games.json")["games"]
    validate_arrays(arrays, 22 * BANK_COUNTS[split] * 4)
    if len(games) != 22 * BANK_COUNTS[split] * 4:
        raise ProtocolViolation("bank game inventory differs")
    from scripts.evaluate_stage_f32 import RETENTION_TABLES

    hierarchy = []
    for table in RETENTION_TABLES:
        group = [
            np.flatnonzero(arrays["game"] == i) for i, g in enumerate(games) if g["table"] == table
        ]
        if len(group) != BANK_COUNTS[split] * 4 or any(not len(row) for row in group):
            raise ProtocolViolation("bank table/game hierarchy incomplete")
        hierarchy.append(group)
    return {
        **arrays,
        "hierarchy": hierarchy,
        "sha256": file_sha256(directory / "commit.json"),
        "games": games,
    }


class RecordingPolicy:
    """Capture only the actual visible policy input; delegate exactly once."""

    def __init__(self, delegate: Any) -> None:
        self.delegate = delegate
        self.rows: list[dict[str, Any]] = []

    def act(self, observation: Any, decision: Any, legal_action_mask: Any) -> int:
        from puerto_rico.rl.ppo import encode_policy_observation

        obs = encode_policy_observation(observation).copy()
        mask = np.asarray(legal_action_mask, dtype=np.bool_).copy()
        action = int(self.delegate.act(observation, decision, legal_action_mask))
        if not 0 <= action < len(mask) or not mask[action]:
            raise ProtocolViolation("bank policy returned illegal action")
        self.rows.append(
            {"observations": obs, "masks": mask, "kind": decision.kind.value, "actions": action}
        )
        return action


def collect_bank_shard(
    root: Path,
    split: str,
    replicate: int,
    table_id: str,
    seed_index: int,
    deadline: float,
    lease: Mapping[str, Any],
) -> dict[str, Any]:
    from puerto_rico.rl.crossplay import load_model_policies
    from scripts import train_stage_f21 as f21
    from scripts import train_stage_f32 as runner
    from scripts.evaluate_stage_f21 import play_f21_game
    from scripts.evaluate_stage_f32 import RETENTION_TABLES, TABLE_TEMPLATES
    from scripts.stage_f20 import balanced_assignments
    from scripts.stage_f29 import publish_bytes
    from scripts.train_stage_f11 import _load_frozen_policies

    runner.validate_lease(root, lease)
    if table_id not in RETENTION_TABLES or not 0 <= seed_index < BANK_COUNTS[split]:
        raise ProtocolViolation("invalid bank shard")
    directory = bank_directory(root, split, replicate) / "shards" / table_id / f"{seed_index:03d}"
    identity = {
        **bank_identity(root, split, replicate),
        "table": table_id,
        "seed_index": seed_index,
    }
    if (directory / "commit.json").exists():
        return validated_bank_shard(root, split, replicate, table_id, seed_index)
    frozen, _, _, _ = _load_frozen_policies(ROOT, f21.inputs()[1])
    endpoints = read_json(f21.RUN_ROOT / "endpoint_models.json")
    models = load_model_policies(
        [
            {
                "id": "E",
                "checkpoint": str(runner.PARENT),
                "config": str(ROOT / "configs/ppo_stage_c.json"),
            },
            *[
                {
                    "id": f"P{i}",
                    "checkpoint": endpoints[f"r{i}A"]["path"],
                    "config": str(ROOT / "configs/ppo_stage_c.json"),
                }
                for i in range(3)
            ],
        ]
    )
    policies = {**frozen, **models}
    parent = load_readonly(runner.PARENT, runner.PARENT_SHA256, runner.runtime_inputs(root)[1])
    torch = require_torch()
    rows: list[dict[str, Any]] = []
    games: list[dict[str, Any]] = []
    namespace = identity["namespace"]
    for table in (table_id,):
        for index in (seed_index,):
            seed = int(namespace["base"]) + index * int(namespace["stride"])
            assignments = balanced_assignments(TABLE_TEMPLATES[table], index)
            for seat in range(4):
                check_deadline(deadline)
                recording = RecordingPolicy(policies["E"])
                result = play_f21_game(
                    seed=seed,
                    focal=seat,
                    labels=assignments[seat],
                    policies={**policies, "E": recording},
                    deadline_at=min(deadline, __import__("time").time() + 900),
                    trace_enabled=False,
                )
                if not recording.rows:
                    raise ProtocolViolation("bank has empty focal game")
                for row in recording.rows:
                    row["game"] = len(games)
                rows.extend(recording.rows)
                games.append(
                    {
                        "table": table,
                        "seed": seed,
                        "seed_index": index,
                        "seat": seat,
                        "terminal_rank": result["players"][seat]["rank"],
                    }
                )
    from puerto_rico.core.enums import DecisionKind

    kinds = {kind.value: index for index, kind in enumerate(DecisionKind)}
    arrays: dict[str, Any] = {
        "observations": np.stack([r["observations"] for r in rows]).astype(np.float32),
        "masks": np.stack([r["masks"] for r in rows]).astype(np.bool_),
        "game": np.array([r["game"] for r in rows], dtype=np.int32),
        "kind": np.array([kinds[r["kind"]] for r in rows], dtype=np.int32),
        "actions": np.array([r["actions"] for r in rows], dtype=np.int64),
    }
    logp = []
    with torch.inference_mode():
        for start in range(0, len(rows), 512):
            check_deadline(deadline)
            logits, _ = parent(torch.as_tensor(arrays["observations"][start : start + 512]))
            logp.append(
                legal_log_probs(
                    logits, torch.as_tensor(arrays["masks"][start : start + 512])
                ).numpy()
            )
    arrays["parent_logp"] = np.concatenate(logp).astype(np.float32)
    validate_arrays(arrays, len(games))
    stream = io.BytesIO()
    np.savez_compressed(stream, **arrays)
    publish_bytes(directory / "rows.npz", stream.getvalue())
    runner.write_once(directory / "games.json", {"games": games, "kinds": kinds})
    check_deadline(deadline)
    runner.write_once(
        directory / "commit.json",
        {
            "identity": identity,
            "files": {name: file_sha256(directory / name) for name in ("rows.npz", "games.json")},
            "rows": len(rows),
            "games": len(games),
            "lease": dict(lease),
            "completed_at": __import__("time").time(),
        },
    )
    return validated_bank_shard(root, split, replicate, table_id, seed_index)


def validated_bank_shard(
    root: Path, split: str, replicate: int, table: str, index: int
) -> dict[str, Any]:
    from scripts import train_stage_f32 as runner

    directory = bank_directory(root, split, replicate) / "shards" / table / f"{index:03d}"
    value = read_json(directory / "commit.json")
    if value["identity"] != {
        **bank_identity(root, split, replicate),
        "table": table,
        "seed_index": index,
    }:
        raise ProtocolViolation("bank shard identity differs")
    if set(value["files"]) != {"rows.npz", "games.json"} or any(
        file_sha256(directory / name) != sha for name, sha in value["files"].items()
    ):
        raise ProtocolViolation("bank shard bytes differ")
    runner.verify_receipt_window(root, value["lease"])
    if value["completed_at"] > value["lease"]["deadline_at"] or value["games"] != 4:
        raise ProtocolViolation("bank shard completion out of lease")
    return {
        "task_id": value["lease"]["task_id"],
        "sha256": file_sha256(directory / "commit.json"),
        "games": 4,
    }


def assemble_bank(root: Path, split: str, replicate: int, deadline: float) -> dict[str, Any]:
    from scripts import train_stage_f32 as runner
    from scripts.evaluate_stage_f32 import RETENTION_TABLES
    from scripts.stage_f29 import publish_bytes

    directory = bank_directory(root, split, replicate)
    if (directory / "commit.json").exists():
        bank = load_bank(root, split, replicate)
        return {"status": "PASS", "sha256": bank["sha256"], "games": len(bank["games"])}
    parts: dict[str, list[Any]] = {}
    games: list[dict[str, Any]] = []
    shard_hashes = {}
    for table in RETENTION_TABLES:
        for index in range(BANK_COUNTS[split]):
            check_deadline(deadline)
            receipt = validated_bank_shard(root, split, replicate, table, index)
            shard_hashes[receipt["task_id"]] = receipt["sha256"]
            shard = directory / "shards" / table / f"{index:03d}"
            with np.load(shard / "rows.npz", allow_pickle=False) as blob:
                arrays = {key: blob[key].copy() for key in blob.files}
            validate_arrays(arrays, 4)
            arrays["game"] += len(games)
            for key, array in arrays.items():
                parts.setdefault(key, []).append(array)
            record = read_json(shard / "games.json")
            games.extend(record["games"])
    result: dict[str, Any] = {key: np.concatenate(value) for key, value in parts.items()}
    validate_arrays(result, 22 * BANK_COUNTS[split] * 4)
    stream = io.BytesIO()
    np.savez_compressed(stream, **result)
    publish_bytes(directory / "rows.npz", stream.getvalue())
    runner.write_once(directory / "games.json", {"games": games, "kinds": record["kinds"]})
    check_deadline(deadline)
    runner.write_once(
        directory / "commit.json",
        {
            "identity": bank_identity(root, split, replicate),
            "files": {name: file_sha256(directory / name) for name in ("rows.npz", "games.json")},
            "shard_hashes": shard_hashes,
            "rows": len(result["game"]),
            "games": len(games),
        },
    )
    bank = load_bank(root, split, replicate)
    return {"status": "PASS", "sha256": bank["sha256"], "games": len(games)}
