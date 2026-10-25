"""Independent, immutable H role-state bank and private replay RNG."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import numpy as np

from scripts.f55_context import RUN_ROOT, TABLES, read
from scripts.f55_protocol import sha


class RoleReplay:
    """Uniform table/game/state sampling; never touches training RNG streams."""

    def __init__(self, games: dict[str, list[dict[str, Any]]], bank_sha256: str, seed: int):
        if set(games) != set(TABLES) or any(not rows for rows in games.values()):
            raise ValueError("role bank table/game coverage differs")
        if len(bank_sha256) != 64 or type(seed) is not int or seed < 0:
            raise ValueError("invalid bank identity or replay seed")
        self.games = games
        self.bank_sha256 = bank_sha256
        self.rng = np.random.default_rng(seed)
        self.exposures = 0
        self.batches = 0
        shape = None
        for rows in games.values():
            for game in rows:
                obs, mask, logp = (game[k] for k in ("observations", "legal_mask", "teacher_logp"))
                if (
                    obs.ndim != 2
                    or not len(obs)
                    or mask.ndim != 2
                    or mask.shape != logp.shape
                    or len(mask) != len(obs)
                    or obs.dtype != np.float32
                    or mask.dtype != np.bool_
                    or logp.dtype != np.float32
                    or not np.isfinite(obs).all()
                    or not np.isfinite(logp).all()
                    or not mask.any(axis=1).all()
                    or np.any(logp[~mask] != 0)
                ):
                    raise ValueError("invalid bank tensors")
                if not np.allclose(np.where(mask, np.exp(logp), 0).sum(1), 1, rtol=1e-5, atol=1e-5):
                    raise ValueError("teacher legal probabilities are not normalized")
                current = (obs.shape[1], mask.shape[1])
                if shape is not None and current != shape:
                    raise ValueError("bank schema differs between games")
                shape = current
                for array in (obs, mask, logp):
                    array.flags.writeable = False

    @classmethod
    def load(cls, manifest: Path, seed: int) -> RoleReplay:
        value = read(manifest)
        if manifest.name == "bank_manifest.json":
            receipt = read(manifest.parent.parent / "bank_result.json")
            if receipt.get("status") != "PASS" or receipt.get("bank_sha256") != sha(manifest):
                raise ValueError("role bank receipt identity differs")
        from scripts.stage_f39_f41 import PARENT_SHA256

        source_matches = value.get("source_sha256") == sha(RUN_ROOT / "source_manifest.json")
        if not source_matches:
            from scripts.f55_migration import bank_source_allowed, enabled

            source_matches = enabled() and bank_source_allowed(value.get("source_sha256"), manifest)
        if (
            value.get("status") != "FROZEN_VERIFIED"
            or value.get("teacher_sha256") != PARENT_SHA256
            or not source_matches
            or value.get("seed_sha256") != sha(RUN_ROOT / "seed_manifest.json")
            or value.get("games") != 512
            or len(value.get("records", [])) != 512
        ):
            raise ValueError("unqualified role bank")
        games: dict[str, list[dict[str, Any]]] = {t: [] for t in TABLES}
        keys = set()
        for row in value["records"]:
            key = (row["table"], row["seed_index"], row["focal"])
            if (
                key in keys
                or row["table"] not in TABLES
                or not 0 <= row["seed_index"] < 32
                or row["focal"] not in range(4)
            ):
                raise ValueError("duplicate or foreign bank game")
            keys.add(key)
            path = manifest.parent / row["relative_path"]
            if (
                not path.resolve().is_relative_to(manifest.parent.resolve())
                or sha(path) != row["sha256"]
            ):
                raise ValueError("bank file identity differs")
            with np.load(path, allow_pickle=False) as arrays:
                if set(arrays.files) != {
                    "observations",
                    "legal_mask",
                    "teacher_logp",
                    "step_indices",
                }:
                    raise ValueError("bank tensor inventory differs")
                game = {k: arrays[k].copy() for k in arrays.files}
            indices = game["step_indices"]
            if (
                indices.dtype != np.int64
                or indices.shape != (len(game["observations"]),)
                or (indices < 0).any()
                or (np.diff(indices) <= 0).any()
            ):
                raise ValueError("bank trace indices differ")
            games[row["table"]].append(game)
        if any(len(rows) != 128 for rows in games.values()):
            raise ValueError("bank table balance differs")
        return cls(games, sha(manifest), seed)

    def sample(self, device: Any) -> dict[str, Any]:
        from puerto_rico.rl.ppo import require_torch

        torch = require_torch()
        chosen = []
        selected = []
        for table in TABLES:
            for _ in range(128):
                game_index = int(self.rng.integers(len(self.games[table])))
                game = self.games[table][game_index]
                state_index = int(self.rng.integers(len(game["observations"])))
                chosen.append((game, state_index))
                selected.append((table, game_index, state_index))
        result = {
            k: torch.as_tensor(np.stack([g[k][i] for g, i in chosen]), device=device)
            for k in ("observations", "legal_mask", "teacher_logp")
        }
        result["is_role"] = torch.ones(512, dtype=torch.bool, device=device)
        self.exposures += 512
        self.batches += 1
        self.last_selection = selected
        return result

    def snapshot(self) -> dict[str, Any]:
        return dict(
            bank_sha256=self.bank_sha256,
            rng=copy.deepcopy(self.rng.bit_generator.state),
            exposures=self.exposures,
            batches=self.batches,
        )

    def restore(self, value: dict[str, Any]) -> None:
        if (
            set(value) != {"bank_sha256", "rng", "exposures", "batches"}
            or value["bank_sha256"] != self.bank_sha256
            or type(value["exposures"]) is not int
            or type(value["batches"]) is not int
            or value["batches"] < 0
            or value["exposures"] != value["batches"] * 512
        ):
            raise ValueError("replay recovery identity/counters differ")
        self.rng.bit_generator.state = copy.deepcopy(value["rng"])
        self.exposures = value["exposures"]
        self.batches = value["batches"]


def replay_loss(base_loss: Any, learner: Any, batch: dict[str, Any] | None, arm: str) -> Any:
    from puerto_rico.rl.ppo import require_torch
    from scripts.stage_f30 import parent_policy_kl

    if arm == "U":
        if batch is not None:
            raise ValueError("control consumed replay")
        return base_loss
    if arm != "R" or batch is None:
        raise ValueError("invalid replay arm/batch")
    torch = require_torch()
    flags = batch["is_role"]
    if (
        flags.dtype != torch.bool
        or tuple(flags.shape) != (512,)
        or not bool(flags.all())
        or batch["observations"].shape[0] != 512
        or batch["legal_mask"].shape[0] != 512
    ):
        raise ValueError("role replay shape/type differs")
    logits, _ = learner(batch["observations"])
    loss = base_loss + 0.10 * parent_policy_kl(
        logits, batch["teacher_logp"].detach(), batch["legal_mask"]
    )
    if not bool(torch.isfinite(loss)):
        raise FloatingPointError("nonfinite replay loss")
    return loss
