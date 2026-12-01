"""Reproduce the 24-seed s0M/r0A replication from both copies of its semantic replays."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import defaultdict
from itertools import groupby
from pathlib import Path
from statistics import fmean, quantiles
from typing import Any, NamedTuple

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash

STUDY = "FINAL_PROJECT_20261214_N02_S0M_REPLICATION"
PROTOCOL = "pr-final-20261202-s0m-replication-n2"
RUNNER_COMMIT = "1966bddf9f1b0a108d697f987ddbf5626afe0f9b"
RUNNER_SHA256_LF = "28010a957defc97dde3da058264c7469dc1feae08adc3a5edb536669156d748c"
SEEDS = tuple(
    int(hashlib.sha256(f"{PROTOCOL}/{i}".encode()).hexdigest()[:15], 16) for i in range(24)
)
PARENT = "F21_r0A"
CANDIDATE = "s0M"
WEIGHTS = {
    PARENT: "580cbf55fa05022f126656e28758b0445d2e8e1dbf94befac44f0b5ab2a6d349",
    CANDIDATE: "f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639",
}
CONFIG_SHA = "a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437"
TABLES = {
    "T_S": ("Strategic", "Strategic", "Strategic"),
    "T_X": ("E1973", "s0M", "Strategic"),
    "T_E": ("E1973", "E1996", "E1910"),
}
TARGET_TABLES = ("T_S", "T_X")


class Metrics(NamedTuple):
    mean_rank: float
    split_first: float
    vp_margin: float


def require(condition: bool, context: str) -> None:
    if not condition:
        raise ValueError(context)


def mirror_bytes(primary: Path, backup: Path) -> bytes:
    raw = primary.read_bytes()
    require(not primary.samefile(backup) and raw == backup.read_bytes(), str(primary))
    return raw


def expected_opponents(
    table: str, index: int, focal: int, protocol: str = PROTOCOL
) -> list[dict[str, Any]]:
    bindings = []
    for offset, model in enumerate(TABLES[table], 1):
        seat = (focal + offset) % 4
        fields = ["P2_01", 9200000, "opponent", protocol, table, index * 4 + focal, seat]
        encoded = json.dumps(fields, separators=(",", ":")).encode()
        rng = int.from_bytes(hashlib.sha256(encoded).digest()[1:4], "big")
        bindings.append(
            {"seat": seat, "id": model, "rng_seed": rng if model.startswith("E") else None}
        )
    return bindings


def replay(
    game: dict[str, Any],
    table: str,
    index: int,
    *,
    protocol: str = PROTOCOL,
    seeds: tuple[int, ...] = SEEDS,
) -> tuple[str, int, Metrics]:
    spec, policy = game["spec"], game["policy"]
    name, focal = policy["id"], spec["seat"]
    key = f"{name}/{table}/{index}/{focal}"
    require(name in WEIGHTS and focal in range(4), key)
    require(
        spec
        == {
            "table": table,
            "index": index,
            "episode": index * 4 + focal,
            "seat": focal,
            "opponents": list(TABLES[table]),
            "seed": seeds[index],
            "stream": protocol,
        },
        key,
    )
    require(
        policy
        == {
            "id": name,
            "selection": "cpu-fp32-deterministic-argmax",
            "checkpoint_sha256": WEIGHTS[name],
            "config_sha256": CONFIG_SHA,
        },
        key,
    )
    require(
        game["opponents_by_absolute_seat"] == expected_opponents(table, index, focal, protocol), key
    )
    require(
        (
            game["protocol"],
            game["ruleset"],
            game["teacher"],
            game["engine_version"],
            game["action_schema"],
            game["observation_schema"],
        )
        == (protocol, "basic-4p-v2", False, "0.1.0", 3, 2),
        key,
    )
    state = new_game(seed=seeds[index])
    for action in game["actions"]:
        apply_action(state, action_from_dict(action))
    require(
        state.game_over
        and state.final_scores is not None
        and state_hash(state) == game["state_hash"],
        key,
    )
    scores = state.final_scores
    assert scores is not None
    require({str(k): v for k, v in scores.items()} == game["scores"], key)
    keys = {p.seat: (scores[p.seat], p.total_goods + p.doubloons) for p in state.players}
    groups = [
        sorted(g)
        for _, g in groupby(sorted(keys, key=keys.__getitem__, reverse=True), key=keys.__getitem__)
    ]
    require(groups == [sorted(g) for g in game["ranking_groups"]], key)
    rank = 1 + sum(v > keys[focal] for v in keys.values())
    first = float(focal in groups[0]) / len(groups[0])
    require(rank == game["terminal"]["rank"] and first == game["terminal"]["win_credit"], key)
    margin = scores[focal] - fmean(scores[s] for s in keys if s != focal)
    return name, focal, Metrics(rank, first, margin)


def seed_blocks(
    primary: Path, backup: Path
) -> tuple[dict[str, dict[str, list[Metrics]]], str, dict[str, str]]:
    grouped: dict[str, dict[str, list[Metrics]]] = {t: {p: [] for p in WEIGHTS} for t in TABLES}
    identity: dict[str, str] = {}
    index_sha = hashlib.sha256()
    expected = {Path("dev") / t / f"seed{i:02d}.json" for t in TABLES for i in range(len(SEEDS))}
    for root in (primary, backup):
        found = {p.relative_to(root) for p in (root / "dev").rglob("seed*.json")}
        require(found == expected, f"{root}: expected {len(expected)} blocks, found {len(found)}")
    for table in TABLES:
        for index, seed in enumerate(SEEDS):
            rel = Path("dev") / table / f"seed{index:02d}.json"
            raw = mirror_bytes(primary / rel, backup / rel)
            index_sha.update(f"{rel.as_posix()} {hashlib.sha256(raw).hexdigest()}\n".encode())
            block = json.loads(raw)
            require(
                (block["protocol"], block["table"], block["seed_index"], block["seed"])
                == (PROTOCOL, table, index, seed),
                str(rel),
            )
            require(block["source_commit"] == RUNNER_COMMIT, str(rel))
            require(block["runner_sha256_lf"] == RUNNER_SHA256_LF, str(rel))
            identity["source_commit"] = RUNNER_COMMIT
            identity["runner_sha256_lf"] = RUNNER_SHA256_LF
            input_sha = hashlib.sha256(
                json.dumps(block["input_sha256"], sort_keys=True).encode()
            ).hexdigest()
            require(input_sha == identity.setdefault("input_map_sha256", input_sha), str(rel))
            individual: dict[str, dict[int, Metrics]] = defaultdict(dict)
            require(len(block["games"]) == 8, str(rel))
            for game in block["games"]:
                require(game["source_commit"] == identity["source_commit"], str(rel))
                name, seat, metrics = replay(game, table, index)
                require(seat not in individual[name], str(rel))
                individual[name][seat] = metrics
            for name, four_seats in individual.items():
                require(set(four_seats) == set(range(4)), str(rel))
                grouped[table][name].append(
                    Metrics(*map(fmean, zip(*four_seats.values(), strict=True)))
                )
    return grouped, index_sha.hexdigest(), identity


def comparison(arms: dict[str, list[Metrics]], draws: list[list[int]]) -> dict[str, Any]:
    reference, challenger = arms[PARENT], arms[CANDIDATE]
    result: dict[str, Any] = {
        "policies": {
            name: Metrics(*map(fmean, zip(*values, strict=True)))._asdict()
            for name, values in arms.items()
        }
    }
    for column, label in enumerate(("rank_gain", "split_first_change", "vp_margin_change")):
        sign = -1 if column == 0 else 1
        delta = [sign * (c[column] - r[column]) for c, r in zip(challenger, reference, strict=True)]
        sampled = [fmean(delta[i] for i in row) for row in draws]
        cut = quantiles(sampled, n=40, method="inclusive")
        result[label] = {"point": fmean(delta), "paired_95": [cut[0], cut[-1]]}
    return result


def audit(primary: Path, backup: Path) -> dict[str, Any]:
    blocks, digest, source = seed_blocks(primary, backup)
    rng = random.Random(2026120201)
    draws = [[rng.randrange(len(SEEDS)) for _ in SEEDS] for _ in range(10000)]
    per_table = {t: comparison(arms, draws) for t, arms in blocks.items()}
    pooled = {
        name: [
            Metrics(*map(fmean, zip(*(blocks[t][name][i] for t in TARGET_TABLES), strict=True)))
            for i in range(len(SEEDS))
        ]
        for name in WEIGHTS
    }
    primary_metrics = comparison(pooled, draws)
    gain = primary_metrics["rank_gain"]
    guards = {
        t: {
            "rank": per_table[t]["rank_gain"]["paired_95"][0] >= -0.10,
            "split_first": per_table[t]["split_first_change"]["paired_95"][0] >= -0.03,
        }
        for t in TARGET_TABLES
    }
    return {
        "games_replayed": 576,
        "paired_blocks": 72,
        "game_seeds": 24,
        "by_table": per_table,
        "ordinary_mixed_equal": primary_metrics,
        "guards": guards,
        "primary_gain_pass": gain["point"] >= 0.10 and gain["paired_95"][0] > 0,
        "target_mean_rank_pass": primary_metrics["policies"][CANDIDATE]["mean_rank"] <= 2.0,
        "all_guards_pass": all(all(v.values()) for v in guards.values()),
        "block_inventory_sha256": digest,
        "source": source,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--primary", type=Path, default=Path("D:/PuertoRicoArtifacts") / STUDY)
    parser.add_argument(
        "--backup", type=Path, default=Path("F:/puertorico/PuertoRicoArtifactBackup") / STUDY
    )
    args = parser.parse_args()
    print(json.dumps(audit(args.primary, args.backup), indent=2, allow_nan=False))
