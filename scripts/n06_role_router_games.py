"""Paired full games for N06's fixed, learned and historical role policies."""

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
from itertools import combinations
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

import n03_builder_once as n03
import n05_role_economy_games as n05
from puerto_rico.core.enums import DecisionKind

dev = n03.dev
PROTOCOL = "pr-final-20261202-role-router-n6"
ENGINEERING_PROTOCOL = f"{PROTOCOL}/engineering"
RUN_NAME = "FINAL_PROJECT_20261214_N06_ROLE_ROUTER"
PRIMARY, BACKUP = dev.PRIMARY / RUN_NAME, dev.BACKUP / RUN_NAME
ROOTS = (PRIMARY, BACKUP)
WORK_CUTOFF = n03.WORK_CUTOFF
TABLES = {**n05.TABLES, "T_1E6": ("E6", "Strategic", "Strategic")}
ARMS = ("A", "F", "L", "R")
FIXED_ARMS = ("A", "B", "C", "D")
QUALIFICATION_ORDER = ("T_X", "T_S", "T_1E6", "T_E6", "T_E")
SEEDS = tuple(
    int(hashlib.sha256(f"{PROTOCOL}/{i}".encode("ascii")).hexdigest()[:15], 16) for i in range(48)
)
FIXED_PATH = Path("evidence/fixed-selection.json")
MANIFEST_PATH = Path("evidence/execution-manifest.json")
QUALIFICATION_PATH = Path("evidence/qualification.json")
MODEL_NAME = "n06-role-router-ridge-model.json"
OOF_NAME = "n06-role-router-oof.json"
FIT_NAME = "n06-role-router-fit-receipt.json"
MODEL_SOURCE = ROOT / "scripts/n06_role_router_model.py"
ROLE_FIELDS = (
    "semantic_index",
    "prefix_sha256",
    "public_hash",
    "original_action_id",
    "actual_action_id",
    "legal_action_ids",
    "original_legal_logits",
    "captain_eligible",
    "craftsman_eligible",
    "overlap",
    "rule_applied",
)


def sources() -> dict[str, str]:
    return {
        "runner_sha256_lf": n03.lf_sha(Path(__file__)),
        "router_source_sha256_lf": n03.lf_sha(MODEL_SOURCE),
        "n05_runner_sha256_lf": n05.sources()["runner_sha256_lf"],
        "role_rule_sha256_lf": n05.sources()["role_rule_sha256_lf"],
    }


def ordered_opponents(table: str, index: int) -> tuple[str, str, str]:
    if table != "T_1E6":
        return TABLES[table]
    position = index % 3
    return tuple("E6" if offset == position else "Strategic" for offset in range(3))


def plan() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "run_name": RUN_NAME,
        "roots": [str(root) for root in ROOTS],
        "tables": {t: list(opp) for t, opp in TABLES.items()},
        "T_1E6_clockwise_relative_position": "1 + seed_index % 3",
        "seeds": list(SEEDS),
        "seats": list(range(4)),
        "arms": list(ARMS),
        "planned_blocks": len(TABLES) * len(SEEDS),
        "planned_scenes": len(TABLES) * len(SEEDS) * 4,
        "planned_games": len(TABLES) * len(SEEDS) * 4 * len(ARMS),
        "qualification_order": list(QUALIFICATION_ORDER),
        "compute_cutoff": n03.COMPUTE_CUTOFF,
        "policies": {name: n03.n02.identity(name) for name in n03.n02.POLICIES},
        "gzip_compresslevel": 2,
        "gzip_mtime": 0,
        "input_sha256": n03.input_inventory(),
        **sources(),
    }


def schedule(table: str, index: int, seat: int, *, engineering: bool = False) -> dict[str, Any]:
    if table not in TABLES or index not in range(len(SEEDS)) or seat not in range(4):
        raise ValueError("unregistered N06 table, seed index or seat")
    seed = SEEDS[index]
    if engineering:
        raw = f"{ENGINEERING_PROTOCOL}/{table}/{index}".encode("ascii")
        seed = int(hashlib.sha256(raw).hexdigest()[:15], 16)
        if seed in {*SEEDS, *n05.SEEDS, *n05.n04.SEEDS, *n03.SEEDS, *n03.n02.SEEDS, *dev.SEEDS}:
            raise ValueError("N06 engineering seed collides with registered DEV")
    return {
        "table": table,
        "index": index,
        "episode": index * 4 + seat,
        "seat": seat,
        "opponents": list(ordered_opponents(table, index)),
        "seed": seed,
        "stream": ENGINEERING_PROTOCOL if engineering else PROTOCOL,
    }


def paths(relative: Path) -> tuple[Path, Path]:
    return PRIMARY / relative, BACKUP / relative


def block_paths(table: str, index: int) -> tuple[Path, Path]:
    schedule(table, index, 0)
    return paths(Path("dev") / table / f"seed{index:02d}.json.gz")


def block_receipt_paths(table: str, index: int) -> tuple[Path, Path]:
    schedule(table, index, 0)
    return paths(Path("evidence/blocks") / table / f"seed{index:02d}.json")


def engineering_paths(table: str, index: int, seat: int) -> tuple[Path, Path]:
    schedule(table, index, seat, engineering=True)
    return paths(Path("evidence/engineering") / table / f"seed{index:02d}_seat{seat}.json.gz")


def engineering_receipt_paths(table: str, index: int, seat: int) -> tuple[Path, Path]:
    schedule(table, index, seat, engineering=True)
    return paths(Path("evidence/engineering_receipts") / table / f"seed{index:02d}_seat{seat}.json")


@dataclass(frozen=True)
class Context:
    model: Any
    fixed: dict[str, Any]
    fixed_selection_sha256: str
    execution_manifest_sha256: str
    model_sha256: str
    fit_receipt_sha256: str
    fit_coverage: dict[str, Any] | None = None

    def binding(self) -> dict[str, Any]:
        return {
            "protocol": PROTOCOL,
            "source_commit": self.fixed["source_commit"],
            "fixed_arm": self.fixed["fixed_arm"],
            "fixed_selection_sha256": self.fixed_selection_sha256,
            "execution_manifest_sha256": self.execution_manifest_sha256,
            "model_sha256": self.model_sha256,
            "router_model_sha256": self.model_sha256,
            "fit_receipt_sha256": self.fit_receipt_sha256,
            "s0m_checkpoint_sha256": self.fixed["s0m_checkpoint_sha256"],
            "r0a_checkpoint_sha256": self.fixed["r0a_checkpoint_sha256"],
            "n05_summary_sha256": self.fixed["n05_summary_sha256"],
            "n05_exit_sha256": self.fixed["n05_exit_sha256"],
            **sources(),
        }


def expected_fixed(summary: dict[str, Any]) -> str:
    screens = summary["screens"]
    if (
        screens["primary"]["passed"] is True
        and screens["retention"]["passed"] is True
        and summary["product_macro"]["arms"]["D"]["mean_rank"] <= 2
    ):
        return "D"
    candidates = []
    for arm in ("B", "C", "D"):
        product = [summary["by_table"][t]["contrasts"][f"{arm}_minus_A"] for t in ("T_S", "T_X")]
        if all(
            row["rank_improvement"]["point"] >= -0.1
            and row["split_first_difference"]["point"] >= -0.03
            for row in product
        ):
            candidates.append((arm, product[1]["rank_improvement"]["point"]))
    if not candidates:
        return "D"
    return max(candidates, key=lambda row: row[1])[0]


def load_context() -> Context:
    from n05_role_economy_summary import SUMMARY_PATH
    from n06_role_router_model import load_model

    manifest, manifest_sha = n05.dual_read(paths(MANIFEST_PATH))
    fixed, fixed_sha = n05.dual_read(paths(FIXED_PATH), manifest["fixed_selection_sha256"])
    if (
        manifest["protocol"] != PROTOCOL
        or fixed["protocol"] != PROTOCOL
        or fixed["source_commit"] != manifest["source_commit"]
        or fixed.get("status", "PASS") != "PASS"
        or fixed["fixed_arm"] != manifest["fixed_arm"]
        or fixed["r0a_checkpoint_sha256"] != dev.WEB_SHA
        or fixed["s0m_checkpoint_sha256"] != n03.n02.M_SHA
    ):
        raise ValueError("N06 fixed selection or execution manifest differs")
    required = {path.relative_to(ROOT).as_posix() for path in (Path(__file__), MODEL_SOURCE)}
    if not required <= set(manifest["sources"]):
        raise ValueError("N06 frozen manifest omits executable source")
    for relative, expected in manifest["sources"].items():
        source = within(ROOT, relative)
        if isinstance(expected, dict):
            expected = expected["sha256"]
        if expected not in {sha(source), n03.lf_sha(source)}:
            raise ValueError(f"N06 source differs from frozen manifest: {relative}")

    summary, _ = n05.dual_read(n05.paths(SUMMARY_PATH), fixed["n05_summary_sha256"])
    closed, _ = n05.dual_read(
        n05.paths(Path("evidence/native-exit.json")), fixed["n05_exit_sha256"]
    )
    if (
        summary["protocol"] != n05.PROTOCOL
        or summary["games"] != 3072
        or summary["paired_scenes"] != 768
        or summary["table_seed_blocks"] != 192
        or summary["selected_base"] != "s0M"
        or fixed["n05_source_commit"] != summary["source_commit"]
        or closed["status"] != "PASS"
        or closed["source_commit"] != summary["source_commit"]
        or closed["successful_production_chunks"] != 100
        or closed.get("survivors")
        or closed.get("unknown")
        or fixed["fixed_arm"] != expected_fixed(summary)
    ):
        raise ValueError("N06 fixed strategy does not reproduce the complete upstream decision")

    fit, fit_sha = n05.dual_read(paths(Path("evidence") / FIT_NAME))
    provenance = fit["provenance"]
    if (
        fit["status"] != "PASS"
        or fit["protocol"] != PROTOCOL
        or provenance["source_commit"] != fixed["source_commit"]
        or provenance["n05_summary_sha256"] != fixed["n05_summary_sha256"]
        or provenance["n05_exit_sha256"] != fixed["n05_exit_sha256"]
        or provenance["n05_source_commit"] != summary["source_commit"]
        or provenance["n05_base_selection_sha256"] != summary["base_selection_sha256"]
        or provenance["s0m_checkpoint_sha256"] != n03.n02.M_SHA
    ):
        raise ValueError("N06 frozen router fit has different N05 provenance")
    for name in (MODEL_NAME, OOF_NAME):
        dev.paired_file(*paths(Path("evidence") / name), fit["artifacts"][name])
    model_sha = fit["artifacts"][MODEL_NAME]
    model = load_model(BACKUP / "evidence" / MODEL_NAME, model_sha)
    return Context(
        model, fixed, fixed_sha, manifest_sha, model_sha, fit_sha, fit["full_fit_coverage"]
    )


def preflight() -> tuple[str, dict[str, str], Context]:
    commit, inputs = n03.preflight()
    files = [path.relative_to(ROOT).as_posix() for path in (Path(__file__), MODEL_SOURCE)]
    for relative in files:
        subprocess.run(
            ["git", "cat-file", "-e", f"{commit}:{relative}"], cwd=ROOT, check=True, timeout=30
        )
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--", *files], cwd=ROOT, text=True, timeout=30
    )
    context = load_context()
    if dirty.strip() or context.fixed["source_commit"] != commit:
        raise ValueError("N06 loaded source or fitted context differs from the current commit")
    return commit, inputs, context


def pending_route() -> dict[str, Any]:
    return {
        "triggered": False,
        "locked_arm": "A",
        "semantic_index": None,
        "prefix_sha256": None,
        "public_hash": None,
        "features": None,
        "predicted_rank_gains": None,
    }


class RoleLedger:
    """Apply one fixed strategy or choose one once from the actual L role root."""

    def __init__(self, arm: str, context: Context) -> None:
        self.arm = arm
        self.active = (
            context.fixed["fixed_arm"] if arm == "F" else arm if arm in FIXED_ARMS else "A"
        )
        self.model = context.model
        self.first_root: dict[str, Any] | None = None
        self.routing = pending_route()

    def select(
        self,
        index: int,
        prefix: str,
        observation: dict[str, Any],
        decision: Any,
        mask: tuple[bool, ...],
        logits: list[float],
        original: int,
    ) -> dict[str, Any]:
        from n06_role_router_model import feature_vector, route_scores

        event = n05.role_entry(
            self.active, index, prefix, observation, decision, mask, logits, original
        )
        if self.first_root is None and (event["captain_eligible"] or event["craftsman_eligible"]):
            evidence = event["evidence"]
            features = [float(value) for value in feature_vector(observation, original, evidence)]
            root = {
                key: event[key]
                for key in (
                    "semantic_index",
                    "prefix_sha256",
                    "public_hash",
                    "original_action_id",
                    "captain_eligible",
                    "craftsman_eligible",
                    "overlap",
                )
            }
            root.update(
                features=features,
                evidence={
                    key: evidence[key]
                    for key in ("ending_events", "role_candidates", "captain", "craftsman")
                },
            )
            self.first_root = root
            if self.arm == "L":
                scores = self.model.predict(features)
                self.active = route_scores(scores)
                self.routing = {
                    "triggered": True,
                    "locked_arm": self.active,
                    "semantic_index": index,
                    "prefix_sha256": prefix,
                    "public_hash": event["public_hash"],
                    "features": features,
                    "predicted_rank_gains": scores,
                }
                if self.active != "A":
                    event = n05.role_entry(
                        self.active, index, prefix, observation, decision, mask, logits, original
                    )
        return {
            **{key: event[key] for key in ROLE_FIELDS},
            "strategy": self.active,
            "ending_events": event["evidence"]["ending_events"],
        }


def policy_identity(arm: str) -> dict[str, str]:
    return n03.n02.identity("F21_r0A" if arm == "R" else "s0M")


def verify_game(
    game: dict[str, Any], spec: dict[str, Any], arm: str, context: Context, *, replay: bool
) -> None:
    seat = spec["seat"]
    if (
        game["spec"] != spec
        or game["protocol"] != spec["stream"]
        or game["arm"] != arm
        or game["policy"] != policy_identity(arm)
        or game["source_commit"] != context.fixed["source_commit"]
        or game["fixed_selection_sha256"] != context.fixed_selection_sha256
        or game["teacher"] is not False
        or game["expert_manifest_sha256"] != dev.EXPERT_MANIFEST
        or game["ruleset"] != "basic-4p-v2"
        or game["engine_version"] != "0.1.0"
        or game["action_schema"] != 3
        or game["observation_schema"] != 2
        or game["opponents_by_absolute_seat"] != n03.opponent_bindings(spec)
        or game["replay_verified"] is not True
    ):
        raise ValueError("N06 source, policy, rules or opponent RNG differs")
    if not replay:
        return
    state = n03.new_game(seed=spec["seed"])
    codec = n03.ActionCodec()
    ledger = RoleLedger(arm, context)
    cursor = 0
    for index, serialized in enumerate(game["actions"]):
        decision = state.pending_decision
        action = n03.action_from_dict(serialized)
        if (
            decision is not None
            and decision.actor == seat
            and decision.kind is DecisionKind.CHOOSE_ROLE
        ):
            if cursor >= len(game["role_selections"]):
                raise ValueError("N06 replay found an unrecorded focal role decision")
            entry = game["role_selections"][cursor]
            mask = codec.legal_action_mask(state, decision)
            ids = [i for i, legal in enumerate(mask) if legal]
            pairs = entry["original_legal_logits"]
            if [item[0] for item in pairs] != ids or not all(math.isfinite(r[1]) for r in pairs):
                raise ValueError("N06 replayed legal role score ledger differs")
            logits = [0.0] * len(mask)
            for action_id, value in pairs:
                logits[action_id] = value
            rebuilt = ledger.select(
                index,
                n03.digest(game["actions"][:index]),
                n03.observe(state, seat),
                decision,
                mask,
                logits,
                entry["original_action_id"],
            )
            if rebuilt != entry or codec.encode(action) != entry["actual_action_id"]:
                raise ValueError("N06 focal rule, route lock or actual role differs on replay")
            cursor += 1
        n03.apply_action(state, action)
    if (
        not state.game_over
        or state.config.ruleset_version != game["ruleset"]
        or state.config.engine_version != game["engine_version"]
        or n03.state_hash(state) != game["state_hash"]
        or {str(k): v for k, v in state.final_scores.items()} != game["scores"]
        or state.ranking_groups != game["ranking_groups"]
        or dev.terminal_data(state, seat) != game["terminal"]
        or cursor != len(game["role_selections"])
        or ledger.first_root != game["first_role_root"]
        or ledger.routing != game["routing"]
    ):
        raise ValueError("N06 complete semantic replay or frozen public decision differs")


def role_counts(game: dict[str, Any]) -> dict[str, int]:
    roles = game["role_selections"]
    return {
        "choices": len(roles),
        "captain_eligible": sum(r["captain_eligible"] for r in roles),
        "craftsman_eligible": sum(r["craftsman_eligible"] for r in roles),
        "overlap": sum(r["overlap"] for r in roles),
        "captain_applied": sum(r["rule_applied"] == "captain" for r in roles),
        "craftsman_applied": sum(r["rule_applied"] == "craftsman" for r in roles),
        "replacements": sum(r["actual_action_id"] != r["original_action_id"] for r in roles),
    }


def labels(scene: dict[str, Any]) -> dict[str, Any]:
    seat = str(scene["seat"])
    return {
        "ranks": {arm: scene[arm]["terminal"]["rank"] for arm in ARMS},
        "split_wins": {arm: scene[arm]["terminal"]["win_credit"] for arm in ARMS},
        "vp": {arm: scene[arm]["scores"][seat] for arm in ARMS},
        "role_counts": {arm: role_counts(scene[arm]) for arm in ARMS},
    }


def equal_outcome_trace(left: dict[str, Any], right: dict[str, Any]) -> bool:
    fields = ("actions", "state_hash", "scores", "ranking_groups", "terminal")
    return all(left[key] == right[key] for key in fields)


def first_difference(scene: dict[str, Any], left: str, right: str) -> dict[str, Any] | None:
    a, b = scene[left], scene[right]
    common_policy = "R" not in (left, right)
    for index, (x, y) in enumerate(zip(a["actions"], b["actions"], strict=False)):
        if x == y:
            continue
        aa = next((r for r in a["role_selections"] if r["semantic_index"] == index), None)
        bb = next((r for r in b["role_selections"] if r["semantic_index"] == index), None)
        prefix = n03.digest(a["actions"][:index])
        at_role = aa is not None and bb is not None
        public_hash = None
        if at_role:
            if (
                aa["public_hash"] != bb["public_hash"]
                or aa["prefix_sha256"] != prefix
                or bb["prefix_sha256"] != prefix
            ):
                raise ValueError("N06 first focal-role divergence has different public prefixes")
            public_hash = aa["public_hash"]
        if common_policy and (
            not at_role
            or aa["original_action_id"] != bb["original_action_id"]
            or aa["original_legal_logits"] != bb["original_legal_logits"]
            or not (aa["rule_applied"] or bb["rule_applied"])
        ):
            raise ValueError("N06 same-policy divergence is not an enabled focal role rule")
        return {
            "semantic_index": index,
            "prefix_sha256": prefix,
            "public_hash": public_hash,
            "focal_role": at_role,
            "same_policy_base": common_policy,
            left: x,
            right: y,
        }
    if not equal_outcome_trace(a, b):
        raise ValueError("N06 identical semantic trajectories disagree at terminal")
    return None


def first_differences(scene: dict[str, Any]) -> dict[str, Any]:
    return {f"{a}_{b}": first_difference(scene, a, b) for a, b in combinations(ARMS, 2)}


def available_reference(route: dict[str, Any], context: Context) -> str | None:
    locked = route["locked_arm"]
    if locked == "A":
        return "A"
    if locked == context.fixed["fixed_arm"]:
        return "F"
    return None


def verify_scene(
    scene: dict[str, Any], spec: dict[str, Any], context: Context, *, replay: bool
) -> None:
    if (
        scene["seat"] != spec["seat"]
        or scene["routing"] != scene["L"]["routing"]
        or scene["labels"] != labels(scene)
        or scene["first_differences"] != first_differences(scene)
        or scene["matching_formal_reference"] != available_reference(scene["routing"], context)
        or any(scene[arm]["first_role_root"] != scene["L"]["first_role_root"] for arm in ("A", "F"))
    ):
        raise ValueError("N06 matched scenario, routing, first differences or labels differ")
    ref = scene["matching_formal_reference"]
    if ref is not None and not equal_outcome_trace(scene["L"], scene[ref]):
        raise ValueError("N06 live L trajectory differs from its available formal reference")
    for arm in ARMS:
        verify_game(scene[arm], spec, arm, context, replay=replay)


def data_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def unpack(data: bytes) -> tuple[dict[str, Any], bytes]:
    if len(data) < 18 or data[:3] != b"\x1f\x8b\x08" or data[4:8] != b"\x00" * 4:
        raise ValueError("N06 block does not have the deterministic gzip header")
    try:
        raw = gzip.decompress(data)
    except (OSError, EOFError) as error:
        raise ValueError("N06 gzip stream is truncated or invalid") from error
    value = json.loads(raw)
    if not isinstance(value, dict) or encoded(value) != raw:
        raise ValueError("N06 compressed payload does not decode to its canonical JSON")
    return value, raw


def write_replicas(
    pair: tuple[Path, Path],
    receipts: tuple[Path, Path],
    value: dict[str, Any],
    *,
    compressed: bytes | None = None,
) -> str:
    payload = encoded(value)
    if compressed is None:
        compressed = gzip.compress(payload, compresslevel=2, mtime=0)
    elif gzip.decompress(compressed) != payload:
        raise ValueError("N06 recovered gzip data differs from its verified payload")
    compressed_sha = data_hash(compressed)
    receipt = {
        "protocol": PROTOCOL,
        "source_commit": value["source_commit"],
        "fixed_selection_sha256": value["fixed_selection_sha256"],
        "model_sha256": value["model_sha256"],
        "compressed_sha256": compressed_sha,
        "decompressed_sha256": data_hash(payload),
        "compressed_bytes": len(compressed),
        "decompressed_bytes": len(payload),
    }
    publish_bytes(pair[1], compressed)
    if copy_verified(pair[1], pair[0]) != compressed_sha:
        raise ValueError("N06 compressed copy digest changed during publication")
    publish(receipts[1], receipt)
    copy_verified(receipts[1], receipts[0])
    return compressed_sha


def read_replicas(pair: tuple[Path, Path], receipts: tuple[Path, Path]) -> dict[str, Any]:
    receipt, _ = n05.dual_read(receipts)
    if receipt["protocol"] != PROTOCOL:
        raise ValueError("N06 integrity receipt belongs to a different protocol")
    dev.paired_file(*pair, receipt["compressed_sha256"])
    result = None
    for file in pair:
        compressed = io(file).read_bytes()
        value, payload = unpack(compressed)
        if (
            data_hash(payload) != receipt["decompressed_sha256"]
            or len(compressed) != receipt["compressed_bytes"]
            or len(payload) != receipt["decompressed_bytes"]
            or value["source_commit"] != receipt["source_commit"]
            or value["fixed_selection_sha256"] != receipt["fixed_selection_sha256"]
            or value["model_sha256"] != receipt["model_sha256"]
        ):
            raise ValueError(
                "N06 decompressed payload length, source or hash differs from its receipt"
            )
        result = value
    assert result is not None
    return result


def verify_block(
    block: dict[str, Any],
    table: str,
    index: int,
    context: Context,
    *,
    replay: bool,
    qualification_sha256: str | None = None,
) -> None:
    if qualification_sha256 is None:
        qualification_sha256 = qualification_digest(context)
    if (
        any(block[key] != value for key, value in context.binding().items())
        or (block["table"], block["seed_index"], block["seed"]) != (table, index, SEEDS[index])
        or block["qualification_sha256"] != qualification_sha256
        or block["input_sha256"] != n03.input_inventory()
        or len(block["scenes"]) != 4
    ):
        raise ValueError("N06 block differs from the frozen study or lacks all four seats")
    for seat, scene in enumerate(block["scenes"]):
        verify_scene(scene, schedule(table, index, seat), context, replay=replay)


def read_block(
    table: str, index: int, *, replay: bool = True, context: Context | None = None
) -> dict[str, Any]:
    block = read_replicas(block_paths(table, index), block_receipt_paths(table, index))
    verify_block(
        block, table, index, context if context is not None else load_context(), replay=replay
    )
    return block


def status() -> dict[str, Any]:
    result, context = {}, None
    for table in TABLES:
        slots: dict[str, list[int]] = {
            key: [] for key in ("paired", "one_sided", "missing", "invalid")
        }
        for index in range(len(SEEDS)):
            files = (*block_paths(table, index), *block_receipt_paths(table, index))
            present = sum(path.is_file() for path in files)
            if present < len(files):
                slots["missing" if present == 0 else "one_sided"].append(index)
                continue
            try:
                if context is None:
                    context = load_context()
                read_block(table, index, replay=False, context=context)
            except (KeyError, OSError, RuntimeError, ValueError):
                slots["invalid"].append(index)
            else:
                slots["paired"].append(index)
        result[table] = {
            "counts": {key: len(value) for key, value in slots.items()},
            "indices": slots,
        }
    return result


class Worker:
    def __init__(self, seconds: float) -> None:
        self.core = n03.Worker(seconds)
        self.commit, self.inputs, self.context = preflight()
        self.r0a, metadata = dev.load_focal("F21_r0A")
        if (
            self.commit != self.core.commit
            or self.inputs != self.core.inputs
            or metadata != policy_identity("R")
        ):
            raise ValueError("N06 reference worker and frozen r0A evidence disagree")
        self.core.guard()

    def play_arm(self, spec: dict[str, Any], arm: str) -> dict[str, Any]:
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
                    raise ValueError("N06 illegal micro action")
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
                raise ValueError("N06 auditor and frozen Lane RNG disagree")
        lane = BoundedLane(self.core.assets, spec)
        env = lane.env
        policy = self.r0a if arm == "R" else self.core.model
        ledger = RoleLedger(arm, self.context)
        role_records = []
        while not env.done:
            assert env.state is not None and env.state.pending_decision is not None
            decision = env.state.pending_decision
            if decision.actor != seat:
                raise ValueError("N06 focal decision belongs to another actor")
            mask, observation = env.action_mask(seat), env.observe(seat)
            if decision.kind is not DecisionKind.CHOOSE_ROLE:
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
                entry = ledger.select(
                    len(lane.actions),
                    n03.digest(lane.actions),
                    env.observe_structured(seat),
                    decision,
                    mask,
                    logits[0].tolist(),
                    original,
                )
                action = entry["actual_action_id"]
                role_records.append(entry)
            lane.transition(action)
        assert env.state is not None
        record = lane.result()
        record["scores"] = {str(key): value for key, value in record["scores"].items()}
        record.update(
            protocol=spec["stream"],
            arm=arm,
            teacher=False,
            policy=policy_identity(arm),
            source_commit=self.commit,
            fixed_selection_sha256=self.context.fixed_selection_sha256,
            expert_manifest_sha256=dev.EXPERT_MANIFEST,
            engine_version=env.state.config.engine_version,
            ruleset=env.ruleset_version,
            action_schema=env.action_schema_version,
            observation_schema=env.observation_schema_version,
            opponents_by_absolute_seat=opponents,
            terminal=dev.terminal_data(env.state, seat),
            role_selections=role_records,
            first_role_root=ledger.first_root,
            routing=ledger.routing,
        )
        return record

    def play_scene(self, spec: dict[str, Any]) -> dict[str, Any]:
        # Compute L before references so its routing cannot consume their later decisions or scores.
        learned = self.play_arm(spec, "L")
        scene = {
            "seat": spec["seat"],
            "L": learned,
            **{arm: self.play_arm(spec, arm) for arm in ("A", "F", "R")},
        }
        scene.update(
            routing=learned["routing"],
            first_differences=first_differences(scene),
            labels=labels(scene),
            matching_formal_reference=available_reference(learned["routing"], self.context),
        )
        self.core.guard()
        verify_scene(scene, spec, self.context, replay=True)
        return scene

    def play_engineering(self, spec: dict[str, Any]) -> dict[str, Any]:
        learned = self.play_arm(spec, "L")
        references = {arm: self.play_arm(spec, arm) for arm in FIXED_ARMS}
        r0a = self.play_arm(spec, "R")
        value = {
            **self.context.binding(),
            "spec": spec,
            "L": learned,
            "R": r0a,
            "references": references,
        }
        self.core.guard()
        verify_engineering(value, spec, self.context, replay=True)
        return value


def verify_engineering(
    value: dict[str, Any], spec: dict[str, Any], context: Context, *, replay: bool
) -> None:
    if (
        any(value[key] != expected for key, expected in context.binding().items())
        or value["spec"] != spec
        or set(value["references"]) != set(FIXED_ARMS)
    ):
        raise ValueError("N06 qualification lacks a full independent fixed-strategy reference set")
    learned = value["L"]
    route = learned["routing"]
    if not equal_outcome_trace(learned, value["references"][route["locked_arm"]]) or any(
        game["first_role_root"] != learned["first_role_root"]
        for game in value["references"].values()
    ):
        raise ValueError(
            "N06 engineering L whole trajectory differs from its individually played reference"
        )
    verify_game(learned, spec, "L", context, replay=replay)
    verify_game(value["R"], spec, "R", context, replay=replay)
    for arm in FIXED_ARMS:
        verify_game(value["references"][arm], spec, arm, context, replay=replay)


def synthetic_controls() -> dict[str, Any]:
    from n05_role_economy_policy import ROLE_IDS
    from n06_role_router_model import THRESHOLD, route_scores
    from puerto_rico.core.enums import Good, PlantationType, Role
    from puerto_rico.core.model import IslandTile

    just_above = math.nextafter(THRESHOLD, math.inf)
    cases = (
        ({"B": THRESHOLD, "C": 0.0, "D": 0.0}, "A"),
        ({"B": just_above, "C": just_above, "D": just_above}, "B"),
        ({"B": 0.0, "C": just_above, "D": just_above}, "C"),
        ({"B": 0.0, "C": THRESHOLD, "D": just_above}, "D"),
    )
    if any(route_scores(scores) != expected for scores, expected in cases):
        raise ValueError("N06 strict threshold or stable B/C/D ties differ")

    state = n03.new_game(seed=37, governor=2)
    for player in state.players:
        player.plantations.clear()
    state.players[2].plantations = [IslandTile(PlantationType.CORN, 1) for _ in range(3)]
    state.players[3].goods[Good.SUGAR] = 1
    state.role_bonuses.update({Role.CAPTAIN: 2, Role.TRADER: 2})
    decision = state.pending_decision
    assert decision is not None
    mask, observation = n03.ActionCodec.legal_action_mask(state, decision), n03.observe(state, 2)
    original, trader, craftsman = (
        ROLE_IDS[role] for role in (Role.CAPTAIN, Role.TRADER, Role.CRAFTSMAN)
    )
    logits = [-50.0] * len(mask)
    logits[original], logits[trader], logits[craftsman] = 10.0, 5.0, 4.0

    class FixedPredictor:
        def __init__(self, scores: dict[str, float]) -> None:
            self.scores, self.calls = scores, 0

        def predict(self, features: list[float]) -> dict[str, float]:
            if len(features) != 25:
                raise ValueError("N06 disposable root did not encode 25 features")
            self.calls += 1
            return self.scores

    actual = {"A": original, "B": trader, "C": craftsman, "D": craftsman}
    locked = {}
    for scores, expected in cases:
        predictor = FixedPredictor(scores)
        context = Context(predictor, {"fixed_arm": "B"}, "", "", "", "")
        ledger = RoleLedger("L", context)
        no_root = ledger.select(0, n03.digest([]), observation, decision, mask, logits, craftsman)
        if no_root["strategy"] != "A" or ledger.routing != pending_route() or predictor.calls:
            raise ValueError("N06 unqualified role incorrectly consumes the router")
        first = ledger.select(1, n03.digest([]), observation, decision, mask, logits, original)
        predictor.scores = {"B": 0.2, "C": 0.5, "D": 0.0} if expected != "C" else cases[0][0]
        later = ledger.select(2, n03.digest([]), observation, decision, mask, logits, original)
        if (
            first["actual_action_id"] != actual[expected]
            or later["actual_action_id"] != actual[expected]
            or first["strategy"] != expected
            or later["strategy"] != expected
            or predictor.calls != 1
            or ledger.routing["semantic_index"] != 1
            or ledger.routing["locked_arm"] != expected
        ):
            raise ValueError("N06 failed to apply/retain the first live route")
        locked[expected] = {"first_action_id": actual[expected], "predictor_calls": 1}
    return {
        "status": "PASS",
        "complete_games": 0,
        "routing_cases": list(cases),
        "lock_cases": locked,
        "upstream_role_roots": n05.synthetic_controls(),
    }


def engineering_inventory(context: Context, *, replay: bool) -> list[dict[str, Any]]:
    result = []
    for table in TABLES:
        for index in range(len(SEEDS)):
            for seat in range(4):
                pair = engineering_paths(table, index, seat)
                receipts = engineering_receipt_paths(table, index, seat)
                if not all(path.is_file() for path in (*pair, *receipts)):
                    continue
                spec = schedule(table, index, seat, engineering=True)
                value = read_replicas(pair, receipts)
                verify_engineering(value, spec, context, replay=replay)
                route = value["L"]["routing"]
                receipt, _ = n05.dual_read(receipts)
                result.append(
                    {
                        "spec": spec,
                        "triggered": route["triggered"],
                        "locked_arm": route["locked_arm"],
                        "predicted_rank_gains": route["predicted_rank_gains"],
                        "compressed_sha256": receipt["compressed_sha256"],
                        "decompressed_sha256": receipt["decompressed_sha256"],
                    }
                )
    return result


def real_modes(inventory: list[dict[str, Any]]) -> set[str]:
    return {f"LOCK_{r['locked_arm']}" if r["triggered"] else "NO_TRIGGER" for r in inventory}


def qualified_modes(observed: set[str]) -> bool:
    return "NO_TRIGGER" in observed and any(mode.startswith("LOCK_") for mode in observed)


def verify_qualification(receipt: dict[str, Any], context: Context, *, replay: bool) -> None:
    inventory = receipt["engineering_inventory"]
    if (
        any(receipt[key] != value for key, value in context.binding().items())
        or receipt["status"] != "PASS"
        or receipt["engineering_protocol"] != ENGINEERING_PROTOCOL
        or receipt["synthetic"]["status"] != "PASS"
        or receipt["production_games"] != 0
        or receipt["frozen_training_route_coverage"] != context.fit_coverage
        or receipt["engineering_games"] != len(inventory) * 6
        or set(receipt["observed_real_modes"]) != real_modes(inventory)
        or not qualified_modes(real_modes(inventory))
    ):
        raise ValueError("N06 engineering lacks matched live L route and no-trigger witnesses")
    if replay and inventory != engineering_inventory(context, replay=True):
        raise ValueError("N06 engineering compressed witnesses differ from their receipt")


def qualification_digest(context: Context) -> str:
    receipt, fingerprint = n05.dual_read(paths(QUALIFICATION_PATH))
    verify_qualification(receipt, context, replay=False)
    return fingerprint


def qualify(table: str | None, first: int, seat: int, max_cases: int, seconds: float) -> None:
    primary, backup = paths(QUALIFICATION_PATH)
    if primary.is_file() or backup.is_file():
        source, target = (backup, primary) if backup.is_file() else (primary, backup)
        verify_qualification(read(source), load_context(), replay=True)
        print(f"resumed {backup} SHA256={copy_verified(source, target)}", flush=True)
        return
    worker = Worker(seconds)
    controls = synthetic_controls()
    inventory = engineering_inventory(worker.context, replay=False)
    seen = {(r["spec"]["table"], r["spec"]["index"], r["spec"]["seat"]) for r in inventory}
    observed = real_modes(inventory)
    order = QUALIFICATION_ORDER if table is None else (table,)
    cursor = (first * 4 + seat) * len(order)
    completed = 0
    while (
        not qualified_modes(observed)
        and cursor < len(SEEDS) * 4 * len(order)
        and completed < max_cases
    ):
        worker.core.guard()
        block, table_index = divmod(cursor, len(order))
        index, focal = divmod(block, 4)
        table_id = order[table_index]
        cursor += 1
        if (table_id, index, focal) in seen:
            continue
        pair = engineering_paths(table_id, index, focal)
        receipts = engineering_receipt_paths(table_id, index, focal)
        spec = schedule(table_id, index, focal, engineering=True)
        existing = next((file for file in reversed(pair) if file.is_file()), None)
        if existing is None:
            if any(file.is_file() for file in receipts):
                raise ValueError("N06 engineering receipt has no recoverable compressed payload")
            value = worker.play_engineering(spec)
            compressed = None
        else:
            compressed = io(existing).read_bytes()
            value, _ = unpack(compressed)
            verify_engineering(value, spec, worker.context, replay=True)
        worker.core.guard()
        write_replicas(pair, receipts, value, compressed=compressed)
        route = value["L"]["routing"]
        mode = f"LOCK_{route['locked_arm']}" if route["triggered"] else "NO_TRIGGER"
        observed.add(mode)
        completed += 1
        print(f"engineering {table_id}/{index}/{focal} mode={mode}", flush=True)
    if not qualified_modes(observed):
        print(
            json.dumps(
                {
                    "status": "PENDING",
                    "observed_real_modes": sorted(observed),
                    "synthetic": controls,
                }
            ),
            flush=True,
        )
        raise ValueError(
            "N06 live qualification remains incomplete in the bounded engineering range"
        )
    worker.core.guard()
    inventory = engineering_inventory(worker.context, replay=True)
    worker.core.guard()
    receipt = {
        **worker.context.binding(),
        "status": "PASS",
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "engineering_inventory": inventory,
        "observed_real_modes": sorted(real_modes(inventory)),
        "frozen_training_route_coverage": worker.context.fit_coverage,
        "synthetic": controls,
        "engineering_games": len(inventory) * 6,
        "production_games": 0,
        "resources": worker.core.resources.check(),
    }
    verify_qualification(receipt, worker.context, replay=False)
    publish(backup, receipt)
    print(f"{backup} SHA256={copy_verified(backup, primary)}", flush=True)


def play_range(table: str, first: int, last: int, seconds: float) -> None:
    worker = Worker(seconds)
    q = qualification_digest(worker.context)
    for index in range(first, last + 1):
        worker.core.guard()
        pair, receipts = block_paths(table, index), block_receipt_paths(table, index)
        existing = next((file for file in reversed(pair) if file.is_file()), None)
        if existing is None:
            if any(file.is_file() for file in receipts):
                raise ValueError("N06 block receipt has no recoverable compressed payload")
            scenes = [worker.play_scene(schedule(table, index, seat)) for seat in range(4)]
            value = {
                **worker.context.binding(),
                "table": table,
                "seed_index": index,
                "seed": SEEDS[index],
                "input_sha256": worker.inputs,
                "qualification_sha256": q,
                "scenes": scenes,
                "resources": worker.core.resources.check(),
            }
            compressed = None
        else:
            compressed = io(existing).read_bytes()
            value, _ = unpack(compressed)
        verify_block(
            value, table, index, worker.context, replay=existing is not None, qualification_sha256=q
        )
        worker.core.guard()
        digest = write_replicas(pair, receipts, value, compressed=compressed)
        print(f"{pair[0]} SHA256={digest} scenes=4 games=16", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "status", "preflight", "qualify", "play-block"))
    parser.add_argument("--table", choices=tuple(TABLES))
    parser.add_argument("--seed-index", type=int, choices=range(len(SEEDS)), default=0)
    parser.add_argument("--last-index", type=int, choices=range(len(SEEDS)))
    parser.add_argument("--seat", type=int, choices=range(4), default=0)
    parser.add_argument("--max-cases", type=int, choices=range(1, len(SEEDS) * 4 + 1), default=20)
    parser.add_argument("--unit-seconds", type=float, default=420)
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps(plan(), indent=2))
    elif args.command == "status":
        print(json.dumps(status(), indent=2))
    elif args.command == "preflight":
        commit, inputs, context = preflight()
        print(
            json.dumps(
                {
                    **context.binding(),
                    "status": "PASS",
                    "source_commit": commit,
                    "input_sha256": inputs,
                },
                indent=2,
            )
        )
    else:
        if time.time() + args.unit_seconds + 10 >= WORK_CUTOFF:
            raise TimeoutError("the next N06 unit and exit allowance exceed the compute cutoff")
        if args.command == "qualify":
            qualify(args.table, args.seed_index, args.seat, args.max_cases, args.unit_seconds)
        else:
            if args.table is None:
                parser.error("--table is required to play a block")
            last = args.seed_index if args.last_index is None else args.last_index
            if last < args.seed_index:
                parser.error("--last-index must not precede --seed-index")
            play_range(args.table, args.seed_index, last, args.unit_seconds)


if __name__ == "__main__":
    main()
