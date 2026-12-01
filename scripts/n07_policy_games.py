"""Atomic full-game evaluation of N07's public-feature policy vectors."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import subprocess
import sys
import time
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "src")]

from experiment_ops.core import (
    copy_verified,
    encoded,
    io,
    publish,
    publish_bytes,
    read,
    sha,
    within,
)

import n03_builder_gate as public_board
import n03_builder_once as n03
import n05_role_economy_games as n05
import n06_role_router_games as n06
from puerto_rico.core.enums import DecisionKind

dev = n03.dev
PROTOCOL = "pr-final-20261202-public-policy-search-n7"
ENGINEERING_PROTOCOL = f"{PROTOCOL}/engineering"
RUN_NAME = "FINAL_PROJECT_20261214_N07_PUBLIC_POLICY_SEARCH"
PRIMARY, BACKUP = dev.PRIMARY / RUN_NAME, dev.BACKUP / RUN_NAME
ROOTS = (PRIMARY, BACKUP)
WORK_CUTOFF = n03.WORK_CUTOFF
TRAIN_TABLES = ("T_X", "T_S")
DEV_TABLES = dict(dev.ALL_TABLES)
TRAIN_ARMS = ("parent", "p0", "m0", "p1", "m1")
DEV_ARMS = ("A", "M", "E0", "E1", "E2")
PHASES = {
    DecisionKind.CHOOSE_ROLE: "role",
    DecisionKind.CHOOSE_BUILDING_OR_PASS: "builder",
    DecisionKind.CHOOSE_GOOD_OR_PASS: "trader",
}
ZERO = ("0",) * 8
MANIFEST_PATH = Path("evidence/execution-manifest.json")
DEV_PLAN_PATH = Path("evidence/dev-plan.json")
QUALIFICATION_PATH = Path("evidence/qualification.json")
POLICY_SOURCE = ROOT / "scripts/n07_public_policy.py"
ES_SOURCE = ROOT / "scripts/n07_es.py"


def derived_seed(suffix: str) -> int:
    key = f"{PROTOCOL}/{suffix}".encode("ascii")
    return int(hashlib.sha256(key).hexdigest()[:15], 16)


TRAIN_SEEDS = {
    (r, g): tuple(derived_seed(f"train/{r}/{g}/{i}") for i in range(3))
    for r in range(3)
    for g in range(8)
}
DEV_SEEDS = tuple(derived_seed(f"dev/{i}") for i in range(32))


def sources() -> dict[str, str]:
    return {
        "runner_sha256_lf": n03.lf_sha(Path(__file__)),
        "policy_sha256_lf": n03.lf_sha(POLICY_SOURCE),
        "es_sha256_lf": n03.lf_sha(ES_SOURCE),
    }


def plan() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "run_name": RUN_NAME,
        "roots": [str(root) for root in ROOTS],
        "train_tables": list(TRAIN_TABLES),
        "train_arms": list(TRAIN_ARMS),
        "train_seeds": {f"r{r}/g{g}": list(values) for (r, g), values in TRAIN_SEEDS.items()},
        "dev_tables": {table: list(opponents) for table, opponents in DEV_TABLES.items()},
        "dev_arms": list(DEV_ARMS),
        "dev_seeds": list(DEV_SEEDS),
        "seats": list(range(4)),
        "planned_train_blocks": 144,
        "planned_train_games": 2880,
        "planned_generations": 24,
        "planned_dev_blocks": 128,
        "planned_dev_games_without_H": 2560,
        "optional_dev_H_games": 512,
        "compute_cutoff": n03.COMPUTE_CUTOFF,
        "gzip_compresslevel": 2,
        "gzip_mtime": 0,
        "input_sha256": n03.input_inventory(),
        **sources(),
    }


def schedule(
    table: str,
    index: int,
    seat: int,
    *,
    domain: str = "dev",
    replica: int | None = None,
    generation: int | None = None,
) -> dict[str, Any]:
    if table not in DEV_TABLES or seat not in range(4):
        raise ValueError("unregistered N07 table or focal seat")
    if domain == "train":
        if (
            table not in TRAIN_TABLES
            or (replica, generation) not in TRAIN_SEEDS
            or index not in range(3)
        ):
            raise ValueError("unregistered N07 training slot")
        seed = TRAIN_SEEDS[replica, generation][index]
        stream = f"{PROTOCOL}/train/{replica}/{generation}"
    elif domain == "dev" and index in range(len(DEV_SEEDS)):
        seed, stream = DEV_SEEDS[index], f"{PROTOCOL}/dev"
    elif domain == "engineering" and table in TRAIN_TABLES and index in range(32):
        seed, stream = derived_seed(f"engineering/{table}/{index}"), ENGINEERING_PROTOCOL
        if seed in DEV_SEEDS or any(seed in values for values in TRAIN_SEEDS.values()):
            raise ValueError("N07 engineering seed collides with registered science")
    else:
        raise ValueError("unregistered N07 case domain or index")
    return {
        "table": table,
        "index": index,
        "episode": index * 4 + seat,
        "seat": seat,
        "opponents": list(DEV_TABLES[table]),
        "seed": seed,
        "stream": stream,
        "domain": domain,
        "replica": replica,
        "generation": generation,
    }


def paths(relative: Path) -> tuple[Path, Path]:
    return PRIMARY / relative, BACKUP / relative


def train_block_paths(replica: int, generation: int, table: str, index: int) -> tuple[Path, Path]:
    schedule(table, index, 0, domain="train", replica=replica, generation=generation)
    return paths(
        Path("train") / f"r{replica}" / f"g{generation}" / table / f"seed{index:02d}.json.gz"
    )


def train_receipt_paths(replica: int, generation: int, table: str, index: int) -> tuple[Path, Path]:
    relative = train_block_paths(replica, generation, table, index)[0].relative_to(PRIMARY)
    return paths(Path("evidence/blocks") / relative.with_suffix(""))


def block_paths(table: str, index: int) -> tuple[Path, Path]:
    schedule(table, index, 0)
    return paths(Path("dev") / table / f"seed{index:02d}.json.gz")


def block_receipt_paths(table: str, index: int) -> tuple[Path, Path]:
    relative = block_paths(table, index)[0].relative_to(PRIMARY)
    return paths(Path("evidence/blocks") / relative.with_suffix(""))


def engineering_paths(
    table: str, index: int, seat: int
) -> tuple[tuple[Path, Path], tuple[Path, Path]]:
    schedule(table, index, seat, domain="engineering")
    name = f"seed{index:02d}_seat{seat}"
    return (
        paths(Path("evidence/engineering") / table / f"{name}.json.gz"),
        paths(Path("evidence/engineering_receipts") / table / f"{name}.json"),
    )


def rational_vector(values: Any) -> tuple[str, ...]:
    fractions = tuple(Fraction(str(value)) for value in values)
    if len(fractions) != len(ZERO) or any(abs(value) > 8 for value in fractions):
        raise ValueError("N07 theta is outside the eight-component bounded policy domain")
    return tuple(str(value) for value in fractions)


@dataclass(frozen=True)
class Condition:
    kind: str
    theta: tuple[str, ...] | None
    n06_arm: str | None = None


@dataclass(frozen=True)
class Context:
    execution: dict[str, Any]
    execution_manifest_sha256: str
    dev_plan: dict[str, Any] | None = None
    dev_plan_sha256: str | None = None
    centers: dict[str, tuple[str, ...]] | None = None
    historical: n06.Context | None = None

    @property
    def dev_arms(self) -> tuple[str, ...]:
        return DEV_ARMS if self.dev_plan is None else tuple(self.dev_plan["arms"])

    @property
    def centers_sha256(self) -> str | None:
        return None if self.dev_plan is None else self.dev_plan["centers_sha256"]

    def binding(self) -> dict[str, Any]:
        return {
            "protocol": PROTOCOL,
            "source_commit": self.execution["source_commit"],
            "execution_manifest_sha256": self.execution_manifest_sha256,
            "s0m_checkpoint_sha256": n03.n02.M_SHA,
            **sources(),
        }


def load_historical(plan_value: dict[str, Any]) -> n06.Context | None:
    from n06_role_router_summary import SUMMARY_PATH

    selected = plan_value["n06_selected_candidate"]
    if selected not in (None, "F", "L") or (("H" in plan_value["arms"]) != (selected is not None)):
        raise ValueError("N07 historical comparator does not match its frozen selected candidate")
    summary, _ = n05.dual_read(n06.paths(SUMMARY_PATH), plan_value["n06_summary_sha256"])
    exit_receipt, _ = n05.dual_read(
        n06.paths(Path("evidence/native-exit.json")), plan_value["n06_exit_sha256"]
    )
    if (
        summary["protocol"] != n06.PROTOCOL
        or summary["games"] != 3840
        or summary["quartets"] != 960
        or summary["table_seed_blocks"] != 240
        or summary["selection"]["selected_candidate"] != selected
        or summary["execution_manifest_sha256"] != plan_value["n06_execution_manifest_sha256"]
        or summary["router_model_sha256"] != plan_value["n06_model_sha256"]
        or summary["fixed_selection_sha256"] != plan_value["n06_fixed_selection_sha256"]
        or exit_receipt["status"] != "PASS"
        or exit_receipt["source_commit"] != summary["source_commit"]
        or exit_receipt.get("survivors")
        or exit_receipt.get("unknown")
    ):
        raise ValueError("N07 pinned N06 completion, exit or candidate status differs")
    historical = n06.load_context()
    if (
        historical.execution_manifest_sha256 != plan_value["n06_execution_manifest_sha256"]
        or historical.model_sha256 != plan_value["n06_model_sha256"]
        or historical.fixed_selection_sha256 != plan_value["n06_fixed_selection_sha256"]
    ):
        raise ValueError("N07 historical policy artifact digest differs")
    return historical if selected is not None else None


def load_context(*, require_dev: bool = True) -> Context:
    execution, execution_sha = n05.dual_read(paths(MANIFEST_PATH))
    if (
        execution["protocol"] != PROTOCOL
        or execution["status"] != "PASS"
        or execution["s0m_checkpoint_sha256"] != n03.n02.M_SHA
        or tuple(Path(path) for path in execution["roots"]) != ROOTS
    ):
        raise ValueError("N07 execution manifest identity differs")
    required = {
        file.relative_to(ROOT).as_posix() for file in (Path(__file__), POLICY_SOURCE, ES_SOURCE)
    }
    if not required <= set(execution["sources"]):
        raise ValueError("N07 execution manifest omits an executable source")
    for relative, expected in execution["sources"].items():
        filename = within(ROOT, relative)
        if expected not in {sha(filename), n03.lf_sha(filename)}:
            raise ValueError(f"N07 source differs from the frozen manifest: {relative}")
    dev.paired_file(*paths(Path("evidence/n07-seed-audit.json")), execution["seed_audit_sha256"])
    if not require_dev:
        return Context(execution, execution_sha)

    from n07_es import read_centers

    dev_plan, dev_sha = n05.dual_read(paths(DEV_PLAN_PATH))
    if (
        (dev_plan["status"], dev_plan["protocol"], dev_plan["source_commit"])
        != ("PASS", PROTOCOL, execution["source_commit"])
        or tuple(dev_plan["arms"]) not in (DEV_ARMS, (*DEV_ARMS, "H"))
        or set(dev_plan["vectors"]) != set(DEV_ARMS)
    ):
        raise ValueError("N07 DEV plan identity or arms differ")
    dev.paired_file(*paths(Path("search/centers.json")), dev_plan["centers_sha256"])
    recorded_centers = read_centers(ROOTS)
    centers = {arm: rational_vector(raw) for arm, raw in dev_plan["vectors"].items()}
    if recorded_centers["source_commit"] != execution["source_commit"] or any(
        centers[f"E{i}"] != rational_vector(recorded_centers["centers"][f"r{i}"]) for i in range(3)
    ):
        raise ValueError(
            "N07 frozen DEV individual centers differ from their exact training lineage"
        )
    coordinate_median = tuple(
        str(sorted(Fraction(centers[f"E{i}"][j]) for i in range(3))[1]) for j in range(len(ZERO))
    )
    if (
        centers["A"] != ZERO
        or centers["M"] != coordinate_median
        or centers["M"] != rational_vector(recorded_centers["median"])
    ):
        raise ValueError("N07 frozen DEV midpoint is not the exact coordinate median")
    return Context(execution, execution_sha, dev_plan, dev_sha, centers, load_historical(dev_plan))


def preflight(*, require_dev: bool = False) -> tuple[str, dict[str, str], Context]:
    commit, inputs = n03.preflight()
    files = [
        file.relative_to(ROOT).as_posix() for file in (Path(__file__), POLICY_SOURCE, ES_SOURCE)
    ]
    for relative in files:
        subprocess.run(
            ["git", "cat-file", "-e", f"{commit}:{relative}"], cwd=ROOT, check=True, timeout=30
        )
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--", *files], cwd=ROOT, text=True, timeout=30
    )
    context = load_context(require_dev=require_dev)
    if dirty.strip() or commit != context.execution["source_commit"]:
        raise ValueError("N07 worktree source differs from its local frozen commit")
    return commit, inputs, context


def train_conditions(
    replica: int, generation: int, context: Context
) -> tuple[dict[str, Condition], str]:
    from n07_es import plan_sha256, read_plan, vector_for

    generation_plan = read_plan(ROOTS, replica, generation)
    if (
        generation_plan["source_commit"] != context.execution["source_commit"]
        or tuple(generation_plan["seeds"]) != TRAIN_SEEDS[replica, generation]
        or set(generation_plan["vectors"]) != set(TRAIN_ARMS)
    ):
        raise ValueError("N07 immutable generation plan disagrees with scoped seeds/arms")
    conditions = {}
    for arm in TRAIN_ARMS:
        theta = rational_vector(generation_plan["vectors"][arm])
        if tuple(float(Fraction(value)) for value in theta) != tuple(
            vector_for(generation_plan, arm)
        ):
            raise ValueError("N07 ES vector differs from its exact plan")
        conditions[arm] = Condition("theta", theta)
    return conditions, plan_sha256(generation_plan)


def dev_conditions(context: Context) -> dict[str, Condition]:
    assert context.dev_plan is not None and context.centers is not None
    conditions = {
        arm: Condition("raw" if arm == "A" else "theta", context.centers[arm]) for arm in DEV_ARMS
    }
    if "H" in context.dev_arms:
        conditions["H"] = Condition("N06", None, context.dev_plan["n06_selected_candidate"])
    return conditions


def zero_qualification_conditions() -> dict[str, Condition]:
    return {"A": Condition("raw", ZERO), "Z": Condition("theta", ZERO)}


class Ledger:
    """Compute compact focal choice evidence using only the current legal player view."""

    def __init__(self, condition: Condition, context: Context) -> None:
        self.theta = tuple(float(Fraction(value)) for value in condition.theta or ZERO)
        self.historical = None
        if condition.kind == "N06":
            if context.historical is None or condition.n06_arm not in ("F", "L"):
                raise ValueError("N07 historical comparator lacks frozen N06 provenance")
            self.historical = n06.RoleLedger(condition.n06_arm, context.historical)

    def choose(
        self,
        index: int,
        prefix: str,
        observation: dict[str, Any],
        decision: Any,
        mask: tuple[bool, ...],
        logits: list[float],
        original: int,
    ) -> dict[str, Any]:
        from n07_public_policy import select_public_action

        result = select_public_action(
            observation, decision, mask, logits, self.theta, original_action_id=original
        )
        phase = PHASES[decision.kind]
        applied = result.actual_action_id
        historical_role = None
        if self.historical is not None and phase == "role":
            historical_role = self.historical.select(
                index, prefix, observation, decision, mask, logits, original
            )
            applied = historical_role["actual_action_id"]
        endings = result.evidence["ending_conditions"]
        public_features = [
            [item["action_id"], item["features"]] for item in result.evidence["actions"]
        ]
        return {
            "phase": phase,
            "semantic_index": index,
            "prefix_sha256": prefix,
            "public_hash": n03.digest(
                {
                    "board": public_board.public_root_sha256(observation, mask),
                    "ending_conditions": endings,
                    "features": public_features,
                }
            ),
            "original_action_id": original,
            "actual_action_id": applied,
            "original_legal_logits": [[i, x] for i, x in enumerate(logits) if mask[i]],
            "eligible": result.eligible,
            "adjusted": result.adjusted,
            "changed": applied != original,
            "ending_conditions": endings,
            "historical_role": historical_role,
        }


def phase_counts(adjustments: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    result = {phase: dict(opportunities=0, eligible=0, changes=0) for phase in PHASES.values()}
    for item in adjustments:
        counter = result[item["phase"]]
        counter["opportunities"] += 1
        counter["eligible"] += item["eligible"]
        counter["changes"] += item["changed"]
    return result


def labels(scene: dict[str, Any], arms: tuple[str, ...]) -> dict[str, Any]:
    seat = str(scene["seat"])
    return {
        "ranks": {arm: scene[arm]["terminal"]["rank"] for arm in arms},
        "split_wins": {arm: scene[arm]["terminal"]["win_credit"] for arm in arms},
        "vp": {arm: scene[arm]["scores"][seat] for arm in arms},
        "phase_counts": {arm: scene[arm]["phase_counts"] for arm in arms},
    }


def verify_game(
    row: dict[str, Any],
    spec: dict[str, Any],
    arm: str,
    condition: Condition,
    context: Context,
    *,
    replay: bool,
) -> None:
    seat = spec["seat"]
    if (
        row["spec"] != spec
        or row["protocol"] != spec["stream"]
        or row["arm"] != arm
        or row["policy"] != n03.n02.identity(n03.POLICY)
        or row["policy_kind"] != condition.kind
        or row["theta"] != (None if condition.theta is None else list(condition.theta))
        or row["n06_arm"] != condition.n06_arm
        or row["source_commit"] != context.execution["source_commit"]
        or row["teacher"] is not False
        or row["expert_manifest_sha256"] != dev.EXPERT_MANIFEST
        or row["ruleset"] != "basic-4p-v2"
        or row["engine_version"] != "0.1.0"
        or row["action_schema"] != 3
        or row["observation_schema"] != 2
        or row["opponents_by_absolute_seat"] != n03.opponent_bindings(spec)
        or row["replay_verified"] is not True
        or row["phase_counts"] != phase_counts(row["adjustments"])
    ):
        raise ValueError("N07 game identity, phase counts, policy or opponent RNG differs")
    if not replay:
        return
    state = n03.new_game(seed=spec["seed"])
    codec, ledger = n03.ActionCodec(), Ledger(condition, context)
    cursor = 0
    for index, action_dict in enumerate(row["actions"]):
        action = n03.action_from_dict(action_dict)
        decision = state.pending_decision
        if decision is not None and decision.actor == seat and decision.kind in PHASES:
            if cursor >= len(row["adjustments"]):
                raise ValueError("N07 unrecorded focal targeted decision")
            before = row["adjustments"][cursor]
            mask = codec.legal_action_mask(state, decision)
            pairs = before["original_legal_logits"]
            if [item[0] for item in pairs] != [
                i for i, legal in enumerate(mask) if legal
            ] or not all(math.isfinite(x[1]) for x in pairs):
                raise ValueError("N07 legal original score ledger differs on replay")
            logits = [0.0] * len(mask)
            for action_id, score in pairs:
                logits[action_id] = score
            rebuilt = ledger.choose(
                index,
                n03.digest(row["actions"][:index]),
                n03.observe(state, seat),
                decision,
                mask,
                logits,
                before["original_action_id"],
            )
            if rebuilt != before or codec.encode(action) != before["actual_action_id"]:
                raise ValueError("N07 replayed public features, action or adjustment differs")
            cursor += 1
        n03.apply_action(state, action)
    if (
        not state.game_over
        or state.config.ruleset_version != row["ruleset"]
        or state.config.engine_version != row["engine_version"]
        or n03.state_hash(state) != row["state_hash"]
        or {str(k): v for k, v in state.final_scores.items()} != row["scores"]
        or state.ranking_groups != row["ranking_groups"]
        or dev.terminal_data(state, seat) != row["terminal"]
        or cursor != len(row["adjustments"])
        or row["historical_routing"]
        != (None if ledger.historical is None else ledger.historical.routing)
    ):
        raise ValueError("N07 complete replay, recorded adjustments or terminal differs")


def verify_scene(
    scene: dict[str, Any],
    spec: dict[str, Any],
    conditions: dict[str, Condition],
    context: Context,
    *,
    replay: bool,
) -> None:
    if scene["seat"] != spec["seat"] or scene["labels"] != labels(scene, tuple(conditions)):
        raise ValueError("N07 matched scene or per-arm labels differ")
    for arm, condition in conditions.items():
        verify_game(scene[arm], spec, arm, condition, context, replay=replay)


def write_replicas(
    pair: tuple[Path, Path],
    receipts: tuple[Path, Path],
    value: dict[str, Any],
    *,
    compressed: bytes | None = None,
) -> dict[str, Any]:
    raw = encoded(value)
    if compressed is None:
        compressed = gzip.compress(raw, compresslevel=2, mtime=0)
    elif n06.unpack(compressed)[1] != raw:
        raise ValueError("N07 recovered compressed data differs from its verified payload")
    digest = n06.data_hash(compressed)
    receipt = {
        "protocol": PROTOCOL,
        "source_commit": value["source_commit"],
        "execution_manifest_sha256": value["execution_manifest_sha256"],
        "compressed_sha256": digest,
        "decompressed_sha256": n06.data_hash(raw),
        "compressed_bytes": len(compressed),
        "decompressed_bytes": len(raw),
    }
    publish_bytes(pair[1], compressed)
    if copy_verified(pair[1], pair[0]) != digest:
        raise ValueError("N07 compressed bytes changed on mirroring")
    publish(receipts[1], receipt)
    copy_verified(receipts[1], receipts[0])
    return receipt


def read_replicas(
    pair: tuple[Path, Path], receipts: tuple[Path, Path]
) -> tuple[dict[str, Any], dict[str, Any]]:
    receipt, _ = n05.dual_read(receipts)
    if receipt["protocol"] != PROTOCOL:
        raise ValueError("N07 compressed receipt protocol differs")
    dev.paired_file(*pair, receipt["compressed_sha256"])
    value = None
    for file in pair:
        packed = io(file).read_bytes()
        value, raw = n06.unpack(packed)
        if (
            n06.data_hash(raw) != receipt["decompressed_sha256"]
            or len(packed) != receipt["compressed_bytes"]
            or len(raw) != receipt["decompressed_bytes"]
            or value["source_commit"] != receipt["source_commit"]
            or value["execution_manifest_sha256"] != receipt["execution_manifest_sha256"]
        ):
            raise ValueError("N07 compressed/decompressed hash, length or source binding differs")
    assert value is not None
    return value, receipt


def verify_block(
    block: dict[str, Any],
    spec0: dict[str, Any],
    conditions: dict[str, Condition],
    extra_binding: dict[str, Any],
    context: Context,
    *,
    replay: bool,
) -> None:
    if (
        any(block[key] != value for key, value in {**context.binding(), **extra_binding}.items())
        or (
            block["domain"],
            block["replica"],
            block["generation"],
            block["table"],
            block["seed_index"],
            block["seed"],
        )
        != (
            spec0["domain"],
            spec0["replica"],
            spec0["generation"],
            spec0["table"],
            spec0["index"],
            spec0["seed"],
        )
        or tuple(block["arms"]) != tuple(conditions)
        or len(block["scenes"]) != 4
        or block["input_sha256"] != n03.input_inventory()
    ):
        raise ValueError("N07 block identity, plan or complete arm/seat coverage differs")
    for seat, scene in enumerate(block["scenes"]):
        verify_scene(
            scene,
            {**spec0, "seat": seat, "episode": spec0["index"] * 4 + seat},
            conditions,
            context,
            replay=replay,
        )


def train_binding(plan_sha: str, context: Context) -> dict[str, Any]:
    return {"plan_sha256": plan_sha, "qualification_sha256": qualification_digest(context)}


def dev_binding(context: Context) -> dict[str, Any]:
    return {
        "dev_plan_sha256": context.dev_plan_sha256,
        "centers_sha256": context.centers_sha256,
        "qualification_sha256": qualification_digest(context),
    }


def read_train_block(
    replica: int,
    generation: int,
    table: str,
    index: int,
    *,
    replay: bool = True,
    context: Context | None = None,
) -> dict[str, Any]:
    context = context if context is not None else load_context(require_dev=False)
    pair, receipts = (
        train_block_paths(replica, generation, table, index),
        train_receipt_paths(replica, generation, table, index),
    )
    block, _ = read_replicas(pair, receipts)
    spec = schedule(table, index, 0, domain="train", replica=replica, generation=generation)
    conditions, plan_sha = train_conditions(replica, generation, context)
    verify_block(block, spec, conditions, train_binding(plan_sha, context), context, replay=replay)
    return block


def training_rows(
    replica: int, generation: int, *, context: Context | None = None, replay: bool = True
) -> list[dict[str, Any]]:
    context = context if context is not None else load_context(require_dev=False)
    rows = []
    for table in TRAIN_TABLES:
        for index in range(3):
            block = read_train_block(
                replica, generation, table, index, replay=replay, context=context
            )
            pair, receipts = (
                train_block_paths(replica, generation, table, index),
                train_receipt_paths(replica, generation, table, index),
            )
            receipt, _ = n05.dual_read(receipts)
            relative = pair[0].relative_to(PRIMARY).as_posix()
            for scene in block["scenes"]:
                for arm in TRAIN_ARMS:
                    game = scene[arm]
                    rows.append(
                        {
                            "table": table,
                            "seed_index": index,
                            "seed": block["seed"],
                            "seat": scene["seat"],
                            "arm": arm,
                            "rank": game["terminal"]["rank"],
                            "scores": game["scores"],
                            "block_path": relative,
                            "block_sha256": receipt["compressed_sha256"],
                            "block_raw_sha256": receipt["decompressed_sha256"],
                            "plan_sha256": block["plan_sha256"],
                        }
                    )
    return rows


def read_block(
    table: str, index: int, *, replay: bool = True, context: Context | None = None
) -> dict[str, Any]:
    context = context if context is not None else load_context()
    block, _ = read_replicas(block_paths(table, index), block_receipt_paths(table, index))
    verify_block(
        block,
        schedule(table, index, 0),
        dev_conditions(context),
        dev_binding(context),
        context,
        replay=replay,
    )
    return block


class Worker:
    def __init__(self, seconds: float, *, require_dev: bool = False) -> None:
        self.core = n03.Worker(seconds)
        self.commit, self.inputs, self.context = preflight(require_dev=require_dev)
        if self.commit != self.core.commit or self.inputs != self.core.inputs:
            raise ValueError("N07 frozen s0M reference worker differs from readiness evidence")

    def play_arm(self, spec: dict[str, Any], arm: str, condition: Condition) -> dict[str, Any]:
        import torch

        from puerto_rico.rl.expert_pool_storage_v2 import Lane, seed
        from puerto_rico.rl.ppo import encode_policy_observation, select_masked_action

        guard = self.core.guard

        class BoundedLane(Lane):
            def step(self, action: int) -> None:
                if self.micro_actions % 32 == 0:
                    guard()
                mask = self.env.action_mask()
                if action not in range(len(mask)) or not mask[action]:
                    raise ValueError("illegal N07 micro action")
                super().step(action)

        guard()
        seat = spec["seat"]
        opponents = n03.opponent_bindings(spec)
        for item in opponents:
            expected = (
                seed("opponent", spec["stream"], spec["table"], spec["episode"], item["seat"])
                % 2**24
            )
            if item["id"].startswith("E") and item["rng_seed"] != expected:
                raise ValueError("N07 auditor and frozen Lane RNG disagree")
        lane = BoundedLane(self.core.assets, spec)
        env, policy = lane.env, self.core.model
        ledger = Ledger(condition, self.context)
        adjustments = []
        while not env.done:
            assert env.state is not None and env.state.pending_decision is not None
            decision = env.state.pending_decision
            if decision.actor != seat:
                raise ValueError("N07 focal decision belongs to another actor")
            mask, observation = env.action_mask(seat), env.observe(seat)
            if decision.kind not in PHASES:
                action = policy.act(observation, decision, mask)
            else:
                tensor = torch.as_tensor(
                    encode_policy_observation(observation), dtype=torch.float32
                ).unsqueeze(0)
                legal = torch.as_tensor(mask, dtype=torch.bool).unsqueeze(0)
                with torch.inference_mode():
                    logits, _ = policy.model(tensor)
                    selected, _, _ = select_masked_action(logits, legal, deterministic=True)
                original = int(selected[0].item())
                entry = ledger.choose(
                    len(lane.actions),
                    n03.digest(lane.actions),
                    env.observe_structured(seat),
                    decision,
                    mask,
                    logits[0].tolist(),
                    original,
                )
                if condition.kind == "raw":
                    action = policy.act(observation, decision, mask)
                    if action != entry["actual_action_id"] or action != original:
                        raise ValueError("N07 raw runner and zero-vector legal kernel disagree")
                else:
                    action = entry["actual_action_id"]
                adjustments.append(entry)
            lane.transition(action)
        assert env.state is not None
        row = lane.result()
        row["scores"] = {str(key): value for key, value in row["scores"].items()}
        row.update(
            protocol=spec["stream"],
            arm=arm,
            teacher=False,
            policy=n03.n02.identity(n03.POLICY),
            source_commit=self.commit,
            expert_manifest_sha256=dev.EXPERT_MANIFEST,
            engine_version=env.state.config.engine_version,
            ruleset=env.ruleset_version,
            action_schema=env.action_schema_version,
            observation_schema=env.observation_schema_version,
            opponents_by_absolute_seat=opponents,
            terminal=dev.terminal_data(env.state, seat),
            policy_kind=condition.kind,
            theta=None if condition.theta is None else list(condition.theta),
            n06_arm=condition.n06_arm,
            adjustments=adjustments,
            phase_counts=phase_counts(adjustments),
            historical_routing=None if ledger.historical is None else ledger.historical.routing,
        )
        return row

    def play_scene(self, spec: dict[str, Any], conditions: dict[str, Condition]) -> dict[str, Any]:
        scene = {
            "seat": spec["seat"],
            **{arm: self.play_arm(spec, arm, rule) for arm, rule in conditions.items()},
        }
        scene["labels"] = labels(scene, tuple(conditions))
        self.core.guard()
        verify_scene(scene, spec, conditions, self.context, replay=True)
        return scene


def verify_engineering(
    row: dict[str, Any], spec: dict[str, Any], context: Context, *, replay: bool
) -> set[str]:
    if any(row[k] != value for k, value in context.binding().items()) or row["spec"] != spec:
        raise ValueError("N07 engineering row source or case identity differs")
    scene = row["scene"]
    verify_scene(scene, spec, zero_qualification_conditions(), context, replay=replay)
    raw, zero = scene["A"], scene["Z"]
    for key in (
        "actions",
        "state_hash",
        "terminal",
        "scores",
        "ranking_groups",
        "adjustments",
        "phase_counts",
    ):
        if raw[key] != zero[key]:
            raise ValueError("N07 real raw baseline and separate zero-theta policy differ")
    if any(item["adjusted"] or item["changed"] for item in zero["adjustments"]):
        raise ValueError("N07 zero-theta policy claimed an adjustment or change")
    return {item["phase"] for item in zero["adjustments"] if item["eligible"]}


def engineering_inventory(context: Context, *, replay: bool) -> list[dict[str, Any]]:
    result = []
    for table in TRAIN_TABLES:
        for index in range(32):
            for seat in range(4):
                pair, receipts = engineering_paths(table, index, seat)
                if not all(path.is_file() for path in (*pair, *receipts)):
                    continue
                spec = schedule(table, index, seat, domain="engineering")
                row, receipt = read_replicas(pair, receipts)
                phases = verify_engineering(row, spec, context, replay=replay)
                result.append(
                    {
                        "spec": spec,
                        "covered_phases": sorted(phases),
                        "compressed_sha256": receipt["compressed_sha256"],
                        "decompressed_sha256": receipt["decompressed_sha256"],
                    }
                )
    return result


def verify_qualification(value: dict[str, Any], context: Context, *, replay: bool) -> None:
    inventory = value["engineering_inventory"]
    covered = {phase for row in inventory for phase in row["covered_phases"]}
    if (
        any(value[key] != expected for key, expected in context.binding().items())
        or value["status"] != "PASS"
        or value["engineering_protocol"] != ENGINEERING_PROTOCOL
        or value["production_games"] != 0
        or value["engineering_games"] != len(inventory) * 2
        or set(value["covered_phases"]) != covered
        or covered != set(PHASES.values())
    ):
        raise ValueError(
            "N07 lacks real paired zero-theta equality on all three targeted decision types"
        )
    if replay and inventory != engineering_inventory(context, replay=True):
        raise ValueError("N07 qualification inventory differs from committed real games")


def qualification_digest(context: Context) -> str:
    evidence, fingerprint = n05.dual_read(paths(QUALIFICATION_PATH))
    verify_qualification(evidence, context, replay=False)
    return fingerprint


def qualify(table: str | None, first: int, seat: int, max_cases: int, seconds: float) -> None:
    primary, backup = paths(QUALIFICATION_PATH)
    if primary.is_file() or backup.is_file():
        source, target = (backup, primary) if backup.is_file() else (primary, backup)
        verify_qualification(read(source), load_context(require_dev=False), replay=True)
        print(f"resumed {backup} SHA256={copy_verified(source, target)}", flush=True)
        return
    worker = Worker(seconds)
    inventory = engineering_inventory(worker.context, replay=False)
    seen = {(row["spec"]["table"], row["spec"]["index"], row["spec"]["seat"]) for row in inventory}
    covered = {phase for row in inventory for phase in row["covered_phases"]}
    order = TRAIN_TABLES if table is None else (table,)
    cursor, completed = (first * 4 + seat) * len(order), 0
    while (
        covered != set(PHASES.values()) and cursor < 32 * 4 * len(order) and completed < max_cases
    ):
        worker.core.guard()
        slot, table_index = divmod(cursor, len(order))
        index, focal = divmod(slot, 4)
        table_id = order[table_index]
        cursor += 1
        if (table_id, index, focal) in seen:
            continue
        pair, receipts = engineering_paths(table_id, index, focal)
        spec = schedule(table_id, index, focal, domain="engineering")
        existing = next((file for file in reversed(pair) if file.is_file()), None)
        if existing is None:
            if any(file.is_file() for file in receipts):
                raise ValueError("N07 engineering integrity receipt has no recoverable game pair")
            scene = worker.play_scene(spec, zero_qualification_conditions())
            value = {**worker.context.binding(), "spec": spec, "scene": scene}
            compressed = None
        else:
            compressed = io(existing).read_bytes()
            value, _ = n06.unpack(compressed)
        stable = verify_engineering(value, spec, worker.context, replay=existing is not None)
        worker.core.guard()
        write_replicas(pair, receipts, value, compressed=compressed)
        covered.update(stable)
        completed += 1
        print(
            f"engineering {table_id}/{index}/{focal} zero_theta_equal phases={sorted(stable)}",
            flush=True,
        )
    if covered != set(PHASES.values()):
        print(json.dumps({"status": "PENDING", "covered_phases": sorted(covered)}), flush=True)
        raise ValueError(
            "N07 real zero-theta coverage still incomplete in the bounded engineering slot range"
        )
    worker.core.guard()
    inventory = engineering_inventory(worker.context, replay=True)
    worker.core.guard()
    receipt = {
        **worker.context.binding(),
        "status": "PASS",
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "engineering_inventory": inventory,
        "covered_phases": sorted(covered),
        "engineering_games": len(inventory) * 2,
        "production_games": 0,
        "resources": worker.core.resources.check(),
    }
    verify_qualification(receipt, worker.context, replay=False)
    publish(backup, receipt)
    print(f"{backup} SHA256={copy_verified(backup, primary)}", flush=True)


def play_range(
    domain: str,
    table: str,
    first: int,
    last: int,
    seconds: float,
    replica: int | None = None,
    generation: int | None = None,
) -> None:
    worker = Worker(seconds, require_dev=domain == "dev")
    if domain == "train":
        assert replica is not None and generation is not None
        conditions, plan_sha = train_conditions(replica, generation, worker.context)
        extra = train_binding(plan_sha, worker.context)
    else:
        conditions, extra = dev_conditions(worker.context), dev_binding(worker.context)
    for index in range(first, last + 1):
        worker.core.guard()
        spec = schedule(table, index, 0, domain=domain, replica=replica, generation=generation)
        if domain == "train":
            assert replica is not None and generation is not None
            pair = train_block_paths(replica, generation, table, index)
            receipts = train_receipt_paths(replica, generation, table, index)
        else:
            pair, receipts = block_paths(table, index), block_receipt_paths(table, index)
        existing = next((file for file in reversed(pair) if file.is_file()), None)
        if existing is None:
            if any(file.is_file() for file in receipts):
                raise ValueError("N07 block receipt has no recoverable compressed payload")
            scenes = [
                worker.play_scene({**spec, "seat": seat, "episode": index * 4 + seat}, conditions)
                for seat in range(4)
            ]
            value = {
                **worker.context.binding(),
                **extra,
                "domain": domain,
                "replica": replica,
                "generation": generation,
                "table": table,
                "seed_index": index,
                "seed": spec["seed"],
                "arms": list(conditions),
                "input_sha256": worker.inputs,
                "scenes": scenes,
                "resources": worker.core.resources.check(),
            }
            compressed = None
        else:
            compressed = io(existing).read_bytes()
            value, _ = n06.unpack(compressed)
        verify_block(value, spec, conditions, extra, worker.context, replay=existing is not None)
        worker.core.guard()
        receipt = write_replicas(pair, receipts, value, compressed=compressed)
        print(
            f"{pair[0]} SHA256={receipt['compressed_sha256']} scenes=4 games={4 * len(conditions)}",
            flush=True,
        )


def status() -> dict[str, Any]:
    from collections import Counter

    def count(units: Any) -> dict[str, int]:
        counts: Counter[str] = Counter()
        for pair, receipts in units:
            files = (*pair, *receipts)
            present = sum(file.is_file() for file in files)
            if not present:
                counts["missing"] += 1
            elif present != len(files):
                counts["one_sided"] += 1
            else:
                try:
                    read_replicas(pair, receipts)
                except (KeyError, OSError, RuntimeError, ValueError):
                    counts["invalid"] += 1
                else:
                    counts["paired"] += 1
        return {key: counts[key] for key in ("paired", "one_sided", "missing", "invalid")}

    return {
        "train": count(
            (train_block_paths(r, g, table, i), train_receipt_paths(r, g, table, i))
            for r, g in TRAIN_SEEDS
            for table in TRAIN_TABLES
            for i in range(3)
        ),
        "dev": count(
            (block_paths(table, i), block_receipt_paths(table, i))
            for table in DEV_TABLES
            for i in range(32)
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("plan", "status", "preflight", "qualify", "train-block", "dev-block")
    )
    parser.add_argument("--table", choices=tuple(DEV_TABLES))
    parser.add_argument("--replica", type=int, choices=range(3))
    parser.add_argument("--generation", type=int, choices=range(8))
    parser.add_argument("--seed-index", type=int, choices=range(32), default=0)
    parser.add_argument("--last-index", type=int, choices=range(32))
    parser.add_argument("--seat", type=int, choices=range(4), default=0)
    parser.add_argument("--max-cases", type=int, choices=range(1, 129), default=16)
    parser.add_argument("--unit-seconds", type=float, default=420)
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps(plan(), indent=2))
    elif args.command == "status":
        print(json.dumps(status(), indent=2))
    elif args.command == "preflight":
        _, inputs, context = preflight()
        print(json.dumps({**context.binding(), "status": "PASS", "input_sha256": inputs}, indent=2))
    else:
        if time.time() + args.unit_seconds + 10 >= WORK_CUTOFF:
            raise TimeoutError("the next N07 unit and exit allowance exceed the compute cutoff")
        if args.command == "qualify":
            if args.table is not None and args.table not in TRAIN_TABLES:
                parser.error("N07 qualification allows only T_X and T_S")
            qualify(args.table, args.seed_index, args.seat, args.max_cases, args.unit_seconds)
        else:
            if args.table is None:
                parser.error("--table is required for a game block")
            last = args.seed_index if args.last_index is None else args.last_index
            if last < args.seed_index:
                parser.error("--last-index must not precede --seed-index")
            if args.command == "train-block":
                if (
                    args.replica is None
                    or args.generation is None
                    or args.table not in TRAIN_TABLES
                    or last >= 3
                ):
                    parser.error(
                        "train-block requires replica, generation, T_X/T_S and seed indices 0..2"
                    )
                play_range(
                    "train",
                    args.table,
                    args.seed_index,
                    last,
                    args.unit_seconds,
                    args.replica,
                    args.generation,
                )
            else:
                play_range("dev", args.table, args.seed_index, last, args.unit_seconds)


if __name__ == "__main__":
    main()
