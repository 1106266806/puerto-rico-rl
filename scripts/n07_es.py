"""Immutable paired-generation arithmetic for the N07 policy search."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import random
import re
from collections.abc import Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, checked, copy_verified, encoded, io, publish, within

PROTOCOL = "pr-final-20261202-public-policy-search-n7"
CENTERS_PATH = "search/centers.json"
ARMS = ("parent", "p0", "m0", "p1", "m1")
TABLES = ("T_S", "T_X")
TABLE_WEIGHTS = {"T_S": Fraction(1, 4), "T_X": Fraction(3, 4)}
REPLICAS = 3
GENERATIONS = 8
DIMENSIONS = 8
SEEDS_PER_GENERATION = 3
GAMES_PER_GENERATION = len(TABLES) * SEEDS_PER_GENERATION * 4 * len(ARMS)
SIGMAS = tuple(map(Fraction, (4, 4, 3, 3, 2, 2, "3/2", "3/2")))
VP_WEIGHT = MIN_GAIN = Fraction(1, 40)
PARENT_SHARE = Fraction(7, 20)
WINNER_SHARE = Fraction(13, 20)
ZERO = (Fraction(0),) * DIMENSIONS

Roots = tuple[Path, Path]
Document = dict[str, Any]


def _coordinate(replica: int, generation: int) -> None:
    if type(replica) is not int or not 0 <= replica < REPLICAS:
        raise Refused("invalid N07 replica")
    if type(generation) is not int or not 0 <= generation < GENERATIONS:
        raise Refused("invalid N07 generation")


def generation_seeds(replica: int, generation: int) -> tuple[int, ...]:
    """Derive the three preregistered seeds for one training generation."""
    _coordinate(replica, generation)
    return tuple(
        int(
            hashlib.sha256(
                f"{PROTOCOL}/train/{replica}/{generation}/{index}".encode("ascii")
            ).hexdigest()[:15],
            16,
        )
        for index in range(SEEDS_PER_GENERATION)
    )


def _digest(value: object) -> str:
    return hashlib.sha256(encoded(value)).hexdigest()


def _literal_sha(value: object, digits: int = 64) -> bool:
    return isinstance(value, str) and re.fullmatch(rf"[0-9a-f]{{{digits}}}", value) is not None


def _direction_banks() -> tuple:
    banks = []
    for replica in range(REPLICAS):
        generator = random.Random(2026120700 + replica)
        banks.append(
            tuple(
                tuple(
                    tuple(1 if generator.getrandbits(1) else -1 for _ in range(DIMENSIONS))
                    for _ in range(2)
                )
                for _ in range(GENERATIONS)
            )
        )
    return tuple(banks)


DIRECTIONS = _direction_banks()


def _bounded(value: Fraction, limit: int) -> Fraction:
    return max(Fraction(-limit), min(Fraction(limit), value))


def _vector(values: Sequence[str | int | Fraction]) -> tuple[Fraction, ...]:
    try:
        if any(type(value) not in (str, int, Fraction) for value in values):
            raise Refused("N07 vectors require exact rational values")
        result = tuple(Fraction(value) for value in values)
    except (TypeError, ValueError, ZeroDivisionError) as exc:
        raise Refused("invalid exact N07 vector") from exc
    if len(result) != DIMENSIONS or any(abs(value) > 8 for value in result):
        raise Refused("invalid length or bounds for N07 vector")
    return result


def _stored_vector(values: Sequence[Fraction]) -> list[str]:
    return list(map(str, values))


def _generation_plan(
    replica: int,
    generation: int,
    center: Sequence[str | int | Fraction],
    seeds: Sequence[int],
    source_commit: str,
    previous_receipt_sha256: str | None,
) -> Document:
    _coordinate(replica, generation)
    if any(type(seed) is not int for seed in seeds) or tuple(seeds) != generation_seeds(
        replica, generation
    ):
        raise Refused("N07 training seeds differ from the frozen SHA15 schedule")
    if not _literal_sha(source_commit, 40):
        raise Refused("literal N07 source commit required")
    if generation and not _literal_sha(previous_receipt_sha256):
        raise Refused("previous N07 receipt SHA required")
    if not generation and previous_receipt_sha256 is not None:
        raise Refused("N07 generation zero cannot have a previous receipt")

    parent = _vector(center)
    sigma = SIGMAS[generation]
    directions = DIRECTIONS[replica][generation]
    vectors = {"parent": _stored_vector(parent)}
    for direction_index, direction in enumerate(directions):
        for prefix, polarity in (("p", 1), ("m", -1)):
            vectors[f"{prefix}{direction_index}"] = _stored_vector(
                tuple(
                    _bounded(weight + polarity * sigma * sign, 8)
                    for weight, sign in zip(parent, direction, strict=True)
                )
            )
    return {
        "schema": 1,
        "protocol": PROTOCOL,
        "kind": "generation_plan",
        "replica": replica,
        "generation": generation,
        "seeds": list(seeds),
        "source_commit": source_commit,
        "previous_receipt_sha256": previous_receipt_sha256,
        "parent_center": vectors["parent"],
        "directions": [list(direction) for direction in directions],
        "sigma": str(sigma),
        "arm_order": list(ARMS),
        "table_weights": {table: str(weight) for table, weight in TABLE_WEIGHTS.items()},
        "games_per_generation": GAMES_PER_GENERATION,
        "vectors": vectors,
    }


def plan_sha256(plan: Document) -> str:
    """Hash the exact canonical serialization stored on both roots."""
    return _digest(plan)


def vector_for(plan: Document, arm: str) -> tuple[float, ...]:
    """Convert the frozen rational parameters only at the inference boundary."""
    if arm not in ARMS:
        raise Refused(f"unknown N07 arm: {arm}")
    return tuple(map(float, _vector(plan["vectors"][arm])))


def terminal_fitness(rank: int, scores: Mapping[str, int], seat: int) -> Fraction:
    """Use official competition rank and the proposal's mean-opponent VP margin."""
    if type(rank) is not int or not 1 <= rank <= 4:
        raise Refused("invalid official N07 competition rank")
    if (
        type(seat) is not int
        or not 0 <= seat < 4
        or not isinstance(scores, Mapping)
        or set(scores) != {"0", "1", "2", "3"}
        or any(type(value) is not int or value < 0 for value in scores.values())
    ):
        raise Refused("four terminal absolute-seat integer VP totals required")
    focal = scores[str(seat)]
    margin = Fraction(4 * focal - sum(scores.values()), 3)
    return -rank + VP_WEIGHT * _bounded(margin, 12)


def _pairs(roots: Roots, relative: str) -> tuple[Path, Path]:
    primary, backup = (within(Path(root), relative) for root in roots)
    if primary.resolve() == backup.resolve():
        raise Refused("N07 evidence roots alias")
    return primary, backup


def _checked_pair(roots: Roots, relative: str, fingerprint: str) -> tuple[Path, Path]:
    primary, backup = _pairs(roots, relative)
    checked(primary, fingerprint)
    checked(backup, fingerprint)
    if os.path.samestat(io(primary).stat(), io(backup).stat()):
        raise Refused(f"N07 evidence copies alias: {relative}")
    return primary, backup


def _read_pair(roots: Roots, relative: str) -> Document:
    primary, backup = _pairs(roots, relative)
    if not io(primary).is_file() or not io(backup).is_file():
        raise Refused(f"missing paired N07 artifact: {relative}")
    raw = io(backup).read_bytes()
    _checked_pair(roots, relative, hashlib.sha256(raw).hexdigest())
    try:
        value = json.loads(raw)
        if not isinstance(value, dict) or encoded(value) != raw:
            raise Refused(f"noncanonical paired N07 artifact: {relative}")
    except (UnicodeError, ValueError) as exc:
        raise Refused(f"invalid paired N07 artifact: {relative}") from exc
    return value


def _write_pair(roots: Roots, relative: str, value: Document) -> None:
    primary, backup = _pairs(roots, relative)
    fingerprint = _digest(value)
    for path in (primary, backup):
        if io(path).exists():
            checked(path, fingerprint)
    publish(backup, value)
    copy_verified(backup, primary)
    _checked_pair(roots, relative, fingerprint)


def plan_path(replica: int, generation: int) -> str:
    _coordinate(replica, generation)
    return f"search/r{replica}/g{generation}/plan.json"


def receipt_path(replica: int, generation: int) -> str:
    _coordinate(replica, generation)
    return f"search/r{replica}/g{generation}/receipt.json"


def _block_path(replica: int, generation: int, table: str, index: int) -> str:
    return f"train/r{replica}/g{generation}/{table}/seed{index:02d}.json.gz"


def _normalize_row(plan: Document, fingerprint: str, row: Mapping[str, Any]) -> Document:
    table, index, seat, arm = (row[field] for field in ("table", "seed_index", "seat", "arm"))
    if (
        table not in TABLES
        or type(index) is not int
        or not 0 <= index < SEEDS_PER_GENERATION
        or type(seat) is not int
        or not 0 <= seat < 4
        or arm not in ARMS
    ):
        raise Refused("invalid N07 training row coordinate")
    block_path = _block_path(plan["replica"], plan["generation"], table, index)
    if (
        type(row["seed"]) is not int
        or row["seed"] != plan["seeds"][index]
        or row["plan_sha256"] != fingerprint
        or row["block_path"] != block_path
        or not _literal_sha(row["block_sha256"])
        or not _literal_sha(row["block_raw_sha256"])
    ):
        raise Refused(f"invalid N07 training provenance: {block_path}")
    rank, scores = row["rank"], row["scores"]
    return {
        "table": table,
        "seed_index": index,
        "seed": row["seed"],
        "seat": seat,
        "arm": arm,
        "rank": rank,
        "scores": dict(scores),
        "fitness": str(terminal_fitness(rank, scores, seat)),
        "block_path": block_path,
        "block_sha256": row["block_sha256"],
        "block_raw_sha256": row["block_raw_sha256"],
        "plan_sha256": fingerprint,
    }


def _read_block(roots: Roots, plan: Document, row: Document) -> Document:
    block_path = row["block_path"]
    _, backup = _checked_pair(roots, block_path, row["block_sha256"])
    try:
        raw = gzip.decompress(io(backup).read_bytes())
        if hashlib.sha256(raw).hexdigest() != row["block_raw_sha256"]:
            raise Refused(f"decompressed N07 block SHA mismatch: {block_path}")
        block = json.loads(raw)
        identity = {
            "replica": plan["replica"],
            "generation": plan["generation"],
            "table": row["table"],
            "seed_index": row["seed_index"],
            "seed": row["seed"],
            "plan_sha256": row["plan_sha256"],
            "source_commit": plan["source_commit"],
        }
        if any(block[key] != value for key, value in identity.items()):
            raise Refused(f"N07 block identity mismatch: {block_path}")
        if len(block["scenes"]) != 4:
            raise Refused(f"N07 block requires four scene seats: {block_path}")
    except (KeyError, TypeError, ValueError, OSError, EOFError) as exc:
        raise Refused(f"invalid N07 training block: {block_path}") from exc
    return block


def _confirm_blocks(roots: Roots, plan: Document, rows: Sequence[Document]) -> None:
    blocks: dict[str, tuple[str, str, Document]] = {}
    for row in rows:
        path = row["block_path"]
        hashes = (row["block_sha256"], row["block_raw_sha256"])
        if path not in blocks:
            blocks[path] = (*hashes, _read_block(roots, plan, row))
        sha_compressed, sha_raw, block = blocks[path]
        if (sha_compressed, sha_raw) != hashes:
            raise Refused(f"inconsistent N07 row block hashes: {path}")
        try:
            scene = block["scenes"][row["seat"]]
            game = scene[row["arm"]]
            if (
                scene["seat"] != row["seat"]
                or game["spec"]["seed"] != row["seed"]
                or game["terminal"]["rank"] != row["rank"]
                or game["scores"] != row["scores"]
            ):
                raise Refused(f"normalized N07 row disagrees with paired raw block: {path}")
        except (KeyError, TypeError, IndexError) as exc:
            raise Refused(f"incomplete N07 raw scene: {path}") from exc


def _receipt(plan: Document, rows: Sequence[Mapping[str, Any]]) -> Document:
    fingerprint = plan_sha256(plan)
    grid = {}
    try:
        for row in rows:
            normalized = _normalize_row(plan, fingerprint, row)
            coordinate = tuple(normalized[key] for key in ("table", "seed_index", "seat", "arm"))
            if coordinate in grid:
                raise Refused(f"duplicate N07 training row: {coordinate}")
            grid[coordinate] = normalized
    except (KeyError, TypeError, ValueError) as exc:
        raise Refused("malformed N07 training row") from exc
    if len(grid) != GAMES_PER_GENERATION:
        raise Refused(f"N07 generation needs {GAMES_PER_GENERATION} training rows, got {len(grid)}")
    ordered = [
        grid[table, index, seat, arm]
        for table in TABLES
        for index in range(SEEDS_PER_GENERATION)
        for seat in range(4)
        for arm in ARMS
    ]
    table_fitness = {
        table: {
            arm: sum(
                Fraction(grid[table, index, seat, arm]["fitness"])
                for index in range(SEEDS_PER_GENERATION)
                for seat in range(4)
            )
            / (SEEDS_PER_GENERATION * 4)
            for arm in ARMS
        }
        for table in TABLES
    }
    fitness = {
        arm: sum(TABLE_WEIGHTS[table] * table_fitness[table][arm] for table in TABLES)
        for arm in ARMS
    }
    winner = max(ARMS, key=fitness.__getitem__)
    gain = fitness[winner] - fitness["parent"]
    update = gain >= MIN_GAIN
    parent = _vector(plan["parent_center"])
    center = parent
    if update:
        center = tuple(
            PARENT_SHARE * before + WINNER_SHARE * proposed
            for before, proposed in zip(parent, _vector(plan["vectors"][winner]), strict=True)
        )
    return {
        "schema": 1,
        "protocol": PROTOCOL,
        "kind": "generation_receipt",
        "replica": plan["replica"],
        "generation": plan["generation"],
        "seeds": plan["seeds"],
        "source_commit": plan["source_commit"],
        "plan_sha256": fingerprint,
        "previous_receipt_sha256": plan["previous_receipt_sha256"],
        "arm_order": list(ARMS),
        "vectors": plan["vectors"],
        "center_before": _stored_vector(parent),
        "table_fitness": {
            table: {arm: str(value) for arm, value in arms.items()}
            for table, arms in table_fitness.items()
        },
        "fitness": {arm: str(value) for arm, value in fitness.items()},
        "winner": winner,
        "gain": str(gain),
        "min_gain": str(MIN_GAIN),
        "updated": update,
        "center_after": _stored_vector(center),
        "game_count": len(ordered),
        "rows": ordered,
    }


def _validate_plan(
    plan: Document,
    replica: int,
    generation: int,
    center: Sequence[str | int | Fraction],
    previous: str | None,
    source: str | None,
    seen: set[int],
) -> None:
    try:
        expected = _generation_plan(
            replica, generation, center, plan["seeds"], plan["source_commit"], previous
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise Refused("malformed N07 generation plan") from exc
    if plan != expected or (source is not None and plan["source_commit"] != source):
        raise Refused(f"N07 generation plan differs from registration: r{replica}/g{generation}")
    if seen.intersection(plan["seeds"]):
        raise Refused(f"N07 training seed repeated within replica r{replica}")
    seen.update(plan["seeds"])


def _validate_receipt(roots: Roots, plan: Document) -> Document:
    relative = receipt_path(plan["replica"], plan["generation"])
    receipt = _read_pair(roots, relative)
    if receipt != _receipt(plan, receipt.get("rows", ())):
        raise Refused(f"N07 generation receipt differs from exact recomputation: {relative}")
    return receipt


def _prior(
    roots: Roots, replica: int, generation: int
) -> tuple[Sequence[str | Fraction], str | None, str | None, set[int]]:
    center: Sequence[str | Fraction] = ZERO
    previous = source = None
    seen: set[int] = set()
    for index in range(generation):
        plan = _read_pair(roots, plan_path(replica, index))
        _validate_plan(plan, replica, index, center, previous, source, seen)
        receipt = _validate_receipt(roots, plan)
        center, previous, source = (
            receipt["center_after"],
            _digest(receipt),
            plan["source_commit"],
        )
    return center, previous, source, seen


def write_plan(
    roots: Roots, replica: int, generation: int, seeds: Sequence[int], source_commit: str
) -> Document:
    """Publish a plan only after all predecessor receipts reproduce exactly."""
    _coordinate(replica, generation)
    center, previous, source, seen = _prior(roots, replica, generation)
    plan = _generation_plan(replica, generation, center, seeds, source_commit, previous)
    _validate_plan(plan, replica, generation, center, previous, source, seen)
    _write_pair(roots, plan_path(replica, generation), plan)
    return plan


def read_plan(roots: Roots, replica: int, generation: int) -> Document:
    """Read both plan copies and reproduce their complete center lineage."""
    _coordinate(replica, generation)
    center, previous, source, seen = _prior(roots, replica, generation)
    plan = _read_pair(roots, plan_path(replica, generation))
    _validate_plan(plan, replica, generation, center, previous, source, seen)
    return plan


def finish_generation(
    roots: Roots, replica: int, generation: int, rows: Sequence[Mapping[str, Any]]
) -> Document:
    """Record the selection after confirming the 120 rows against both raw copies."""
    plan = read_plan(roots, replica, generation)
    receipt = _receipt(plan, rows)
    _confirm_blocks(roots, plan, receipt["rows"])
    _write_pair(roots, receipt_path(replica, generation), receipt)
    return receipt


def read_receipt(roots: Roots, replica: int, generation: int) -> Document:
    """Reproduce the rational selection from the immutable paired receipt."""
    return _validate_receipt(roots, read_plan(roots, replica, generation))


def _centers(roots: Roots) -> Document:
    centers = {}
    final_sha = {}
    sources = set()
    for replica in range(REPLICAS):
        center, previous, source, _ = _prior(roots, replica, GENERATIONS)
        centers[f"r{replica}"] = _stored_vector(_vector(center))
        final_sha[f"r{replica}"] = previous
        sources.add(source)
    if len(sources) != 1:
        raise Refused("N07 final centers have differing execution source commits")
    median = [
        str(sorted(column)[1])
        for column in zip(*(_vector(center) for center in centers.values()), strict=True)
    ]
    return {
        "schema": 1,
        "protocol": PROTOCOL,
        "kind": "final_centers",
        "source_commit": sources.pop(),
        "generation_count": REPLICAS * GENERATIONS,
        "game_count": REPLICAS * GENERATIONS * GAMES_PER_GENERATION,
        "centers": centers,
        "median": median,
        "final_receipt_sha256": final_sha,
    }


def write_centers(roots: Roots) -> Document:
    """Freeze all three generation-eight centers and the coordinatewise median."""
    centers = _centers(roots)
    _write_pair(roots, CENTERS_PATH, centers)
    return centers


def read_centers(roots: Roots) -> Document:
    """Read the median only if every training receipt still supports it."""
    centers = _read_pair(roots, CENTERS_PATH)
    if centers != _centers(roots):
        raise Refused("N07 final centers differ from the exact training lineage")
    return centers
