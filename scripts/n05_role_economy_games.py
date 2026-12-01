"""Four-arm legal-role intervention games with independent semantic replay."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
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

from experiment_ops.core import copy_verified, publish, read, sha, within

import n03_builder_gate as builder
import n03_builder_once as n03
import n04_builder_games as n04
from puerto_rico.core.enums import DecisionKind

dev = n03.dev
PROTOCOL = "pr-final-20261202-role-economy-n5"
ENGINEERING_PROTOCOL = f"{PROTOCOL}/engineering"
RUN_NAME = "FINAL_PROJECT_20261214_N05_ROLE_ECONOMY"
PRIMARY, BACKUP = dev.PRIMARY / RUN_NAME, dev.BACKUP / RUN_NAME
ROOTS = (PRIMARY, BACKUP)
WORK_CUTOFF = n03.WORK_CUTOFF
TABLES = dict(n03.TABLES)
QUALIFICATION_ORDER = ("T_X", "T_S", "T_E6", "T_E")
ARMS = ("A", "B", "C", "D")
SEEDS = tuple(
    int(hashlib.sha256(f"{PROTOCOL}/{i}".encode("ascii")).hexdigest()[:15], 16) for i in range(48)
)
BASE_PATH = Path("evidence/base-selection.json")
EXECUTION_MANIFEST_PATH = Path("evidence/execution-manifest.json")
QUALIFICATION_PATH = Path("evidence/qualification.json")
RULE_SOURCE = ROOT / "scripts/n05_role_economy_policy.py"


def sources() -> dict[str, str]:
    return {
        "runner_sha256_lf": n03.lf_sha(Path(__file__)),
        "role_rule_sha256_lf": n03.lf_sha(RULE_SOURCE),
        "n03_runner_sha256_lf": n03.sources()["runner_sha256_lf"],
        "n04_runner_sha256_lf": n04.sources()["runner_sha256_lf"],
    }


def plan() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "run_name": RUN_NAME,
        "seeds": list(SEEDS),
        "tables": {t: list(o) for t, o in TABLES.items()},
        "seats": list(range(4)),
        "arms": list(ARMS),
        "roots": [str(root) for root in ROOTS],
        "planned_blocks": len(TABLES) * len(SEEDS),
        "planned_scenes": len(TABLES) * len(SEEDS) * 4,
        "planned_games": len(TABLES) * len(SEEDS) * 4 * len(ARMS),
        "base_selection_path": BASE_PATH.as_posix(),
        "execution_manifest_path": EXECUTION_MANIFEST_PATH.as_posix(),
        "qualification_order": list(QUALIFICATION_ORDER),
        "compute_cutoff": n03.COMPUTE_CUTOFF,
        "s0m": n03.n02.identity(n03.POLICY),
        "input_sha256": n03.input_inventory(),
        **sources(),
    }


def schedule(table: str, index: int, seat: int, *, engineering: bool = False) -> dict[str, Any]:
    if table not in TABLES or index not in range(len(SEEDS)) or seat not in range(4):
        raise ValueError("unregistered N05 table, seed index or seat")
    seed = SEEDS[index]
    if engineering:
        raw = f"{ENGINEERING_PROTOCOL}/{table}/{index}".encode("ascii")
        seed = int(hashlib.sha256(raw).hexdigest()[:15], 16)
        if seed in {*SEEDS, *n04.SEEDS, *n03.SEEDS, *n03.n02.SEEDS, *dev.SEEDS}:
            raise ValueError("N05 synthetic/engineering seed collides with registered DEV")
    return {
        "table": table,
        "index": index,
        "episode": index * 4 + seat,
        "seat": seat,
        "opponents": list(TABLES[table]),
        "seed": seed,
        "stream": ENGINEERING_PROTOCOL if engineering else PROTOCOL,
    }


def paths(relative: Path) -> tuple[Path, Path]:
    return PRIMARY / relative, BACKUP / relative


def block_paths(table: str, index: int) -> tuple[Path, Path]:
    schedule(table, index, 0)
    return paths(Path("dev") / table / f"seed{index:02d}.json")


def engineering_paths(table: str, index: int, seat: int) -> tuple[Path, Path]:
    schedule(table, index, seat, engineering=True)
    return paths(Path("evidence/engineering") / table / f"seed{index:02d}_seat{seat}.json")


def dual_read(pair: tuple[Path, Path], expected: str | None = None) -> tuple[dict[str, Any], str]:
    primary, backup = pair
    fingerprint = sha(primary) if expected is None else expected
    return read(dev.paired_file(primary, backup, fingerprint)), fingerprint


@dataclass(frozen=True)
class Base:
    selection: dict[str, Any]
    base_selection_sha256: str
    execution_manifest_sha256: str
    learned: n04.ModelBundle | None

    def binding(self) -> dict[str, Any]:
        return {
            "protocol": PROTOCOL,
            "source_commit": self.selection["source_commit"],
            "selected_base": self.selection["selected_base"],
            "base_selection_sha256": self.base_selection_sha256,
            "execution_manifest_sha256": self.execution_manifest_sha256,
            "s0m_checkpoint_sha256": self.selection["s0m_checkpoint_sha256"],
            "n04_builder_model_sha256": self.selection["n04_builder_model_sha256"],
            "n04_fit_receipt_sha256": self.selection["n04_fit_receipt_sha256"],
            "n04_summary_sha256": self.selection["n04_summary_sha256"],
            "n04_exit_sha256": self.selection["n04_exit_sha256"],
            **sources(),
        }


def load_base() -> Base:
    from n04_builder_summary import SUMMARY_PATH

    manifest, manifest_sha = dual_read(paths(EXECUTION_MANIFEST_PATH))
    selection, selection_sha = dual_read(paths(BASE_PATH), manifest["base_selection_sha256"])
    if (
        manifest["protocol"] != PROTOCOL
        or (selection["status"], selection["protocol"], selection["source_commit"])
        != ("PASS", PROTOCOL, manifest["source_commit"])
        or selection["s0m_checkpoint_sha256"] != n03.n02.M_SHA
    ):
        raise ValueError("N05 base selection does not match the frozen execution manifest")
    required_sources = {path.relative_to(ROOT).as_posix() for path in (Path(__file__), RULE_SOURCE)}
    if not required_sources <= set(manifest["sources"]):
        raise ValueError("N05 execution manifest omits the live runner or role policy")
    for relative, expected in manifest["sources"].items():
        source = within(ROOT, relative)
        if isinstance(expected, dict):
            expected = expected["sha256"]
        if expected not in {sha(source), n03.lf_sha(source)}:
            raise ValueError(f"N05 manifest source differs: {relative}")

    summary, _ = dual_read(n04.paths(SUMMARY_PATH), selection["n04_summary_sha256"])
    exit_receipt, _ = dual_read(
        n04.paths(Path("evidence/native-exit.json")), selection["n04_exit_sha256"]
    )
    bundle = n04.load_bundle()
    if (
        summary["protocol"] != n04.PROTOCOL
        or summary["games"] != 1536
        or summary["triplets"] != 512
        or summary["table_seed_blocks"] != 128
        or exit_receipt["status"] != "PASS"
        or exit_receipt.get("survivors")
        or exit_receipt.get("unknown")
        or exit_receipt["source_commit"] != summary["source_commit"]
        or summary["model_sha256"] != bundle.model_sha256
        or selection["n04_builder_model_sha256"] != bundle.model_sha256
        or summary["fit_receipt_sha256"] != bundle.fit_receipt_sha256
        or selection["n04_fit_receipt_sha256"] != bundle.fit_receipt_sha256
    ):
        raise ValueError("N05 may only start after the full mirrored N04 result and native exit")
    mean_rank = summary["product_macro"]["arms"]["C"]["mean_rank"]
    expected_criteria = {
        "primary_passed": summary["screens"]["primary"]["passed"] is True,
        "retention_passed": summary["screens"]["retention"]["passed"] is True,
        "product_mean_rank": mean_rank,
        "C_target_passed": mean_rank <= 2,
    }
    use_learned = all(
        expected_criteria[key] for key in ("primary_passed", "retention_passed", "C_target_passed")
    )
    selected = "N04_C" if use_learned else "s0M"
    if selection["n04_criteria"] != expected_criteria or selection["selected_base"] != selected:
        raise ValueError("N05 base selection fails to reproduce the frozen N04 criteria")
    return Base(selection, selection_sha, manifest_sha, bundle if use_learned else None)


def preflight() -> tuple[str, dict[str, str], Base]:
    commit, inputs = n03.preflight()
    files = [path.relative_to(ROOT).as_posix() for path in (Path(__file__), RULE_SOURCE)]
    for relative in files:
        subprocess.run(
            ["git", "cat-file", "-e", f"{commit}:{relative}"], cwd=ROOT, check=True, timeout=30
        )
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--", *files], cwd=ROOT, text=True, timeout=30
    )
    base = load_base()
    if dirty.strip() or base.selection["source_commit"] != commit:
        raise ValueError("N05 source or selected base differs from the current commit")
    return commit, inputs, base


def role_entry(
    arm: str,
    semantic_index: int,
    prefix_sha256: str,
    observation: dict[str, Any],
    decision: Any,
    mask: tuple[bool, ...],
    logits: list[float],
    original: int,
) -> dict[str, Any]:
    from n05_role_economy_policy import select_role_action

    selected = select_role_action(
        observation, decision, mask, logits, original_action_id=original, arm=arm
    )
    evidence = selected.evidence
    legal_ids = [i for i, legal in enumerate(mask) if legal]
    shipping = evidence["captain"]
    production = evidence["craftsman"]
    public_role_state = {
        "visible_board": builder.public_root_sha256(observation, mask),
        "ending_events": evidence["ending_events"],
        "cargo_ships": shipping["ships"],
        "load_by_seat": shipping["load_by_seat"],
        "immediate_role_cash": [
            [r["action_id"], r["immediate_cash"]] for r in evidence["role_candidates"]
        ],
        "production_order": production["production_order"],
        "production_by_seat": production["by_seat"],
        "before_bonus_remaining_supply": production["before_bonus_remaining_supply"],
        "bonus_goods_available": production["bonus_goods_available"],
    }
    return {
        "semantic_index": semantic_index,
        "prefix_sha256": prefix_sha256,
        "public_hash": n03.digest(public_role_state),
        "original_action_id": original,
        "actual_action_id": selected.actual_action_id,
        "legal_action_ids": legal_ids,
        "original_legal_logits": [[i, logits[i]] for i in legal_ids],
        "captain_eligible": selected.captain_eligible,
        "craftsman_eligible": selected.craftsman_eligible,
        "overlap": selected.overlap,
        "rule_applied": selected.rule_applied,
        "evidence": evidence,
    }


def role_counts(game: dict[str, Any]) -> dict[str, int]:
    roles = game["role_selections"]
    return {
        "choices": len(roles),
        "captain_eligible": sum(entry["captain_eligible"] for entry in roles),
        "craftsman_eligible": sum(entry["craftsman_eligible"] for entry in roles),
        "overlap": sum(entry["overlap"] for entry in roles),
        "captain_applied": sum(entry["rule_applied"] == "captain" for entry in roles),
        "craftsman_applied": sum(entry["rule_applied"] == "craftsman" for entry in roles),
        "replacements": sum(
            entry["actual_action_id"] != entry["original_action_id"] for entry in roles
        ),
        "after_ending": sum(bool(entry["evidence"]["ending_events"]) for entry in roles),
    }


def labels(scene: dict[str, Any]) -> dict[str, Any]:
    seat = str(scene["seat"])
    return {
        "ranks": {arm: scene[arm]["terminal"]["rank"] for arm in ARMS},
        "split_wins": {arm: scene[arm]["terminal"]["win_credit"] for arm in ARMS},
        "vp": {arm: scene[arm]["scores"][seat] for arm in ARMS},
        "role_counts": {arm: role_counts(scene[arm]) for arm in ARMS},
        "zero_role_replacements": {
            arm: role_counts(scene[arm])["replacements"] == 0 for arm in ARMS
        },
    }


def first_difference(scene: dict[str, Any], left: str, right: str) -> dict[str, Any] | None:
    a, b = scene[left], scene[right]
    for index, (x, y) in enumerate(zip(a["actions"], b["actions"], strict=False)):
        if x == y:
            continue
        aa = next((role for role in a["role_selections"] if role["semantic_index"] == index), None)
        bb = next((role for role in b["role_selections"] if role["semantic_index"] == index), None)
        prefix = n03.digest(a["actions"][:index])
        same = (
            "prefix_sha256",
            "public_hash",
            "original_action_id",
            "legal_action_ids",
            "original_legal_logits",
            "captain_eligible",
            "craftsman_eligible",
            "overlap",
        )
        if (
            aa is None
            or bb is None
            or any(aa[key] != bb[key] for key in same)
            or aa["prefix_sha256"] != prefix
            or not (aa["rule_applied"] or bb["rule_applied"])
            or aa["actual_action_id"] == bb["actual_action_id"]
        ):
            raise ValueError(
                "N05 first divergence is not an enabled focal role rule at a matched root"
            )
        return {
            "semantic_index": index,
            "prefix_sha256": prefix,
            "public_hash": aa["public_hash"],
            left: x,
            right: y,
        }
    if len(a["actions"]) != len(b["actions"]) or any(
        a[field] != b[field] for field in ("state_hash", "terminal", "scores", "ranking_groups")
    ):
        raise ValueError("N05 identical semantic trajectories disagree at terminal")
    return None


def first_differences(scene: dict[str, Any]) -> dict[str, Any]:
    return {f"{a}_{b}": first_difference(scene, a, b) for a, b in combinations(ARMS, 2)}


def verify_builder_gate(
    value: dict[str, Any],
    base: Base,
    env_state: Any,
    decision: Any,
    mask: tuple[bool, ...],
    action: Any,
    ordinal: int,
    prefix: list[dict[str, Any]],
) -> None:
    assert base.learned is not None
    observation = n03.observe(env_state, decision.actor)
    original, alternative = value["original_action_id"], value["alternative_action_id"]
    features = builder.root_features(observation, decision, mask, original, alternative)
    score = float(base.learned.model.predict(features))
    switch = score > n04.THRESHOLD
    chosen = alternative if switch else original
    if (
        value["semantic_index"] != len(prefix)
        or value["prefix_sha256"] != n03.digest(prefix)
        or value["public_hash"] != builder.public_root_sha256(observation, mask)
        or value["features"] != features
        or value["builder_opportunity"] != ordinal
        or value["threshold"] != n04.THRESHOLD
        or value["predicted_gain"] != score
        or not math.isfinite(score)
        or value["decision"] != ("SWITCH" if switch else "HOLD")
        or value["selected_reference"] != ("B" if switch else "A")
        or value["opportunity_consumed"] is not True
        or value["chosen_action_id"] != chosen
        or n03.ActionCodec.encode(action) != chosen
    ):
        raise ValueError("N05 shared learned Builder root or chosen action differs on replay")


def verify_game(
    game: dict[str, Any], spec: dict[str, Any], arm: str, base: Base, *, replay: bool
) -> None:
    seat = spec["seat"]
    learned = game["builder_gate"]
    if (
        game["spec"] != spec
        or game["protocol"] != spec["stream"]
        or game["arm"] != arm
        or game["policy"] != n03.n02.identity(n03.POLICY)
        or game["source_commit"] != base.selection["source_commit"]
        or game["base_selection_sha256"] != base.base_selection_sha256
        or game["teacher"] is not False
        or game["expert_manifest_sha256"] != dev.EXPERT_MANIFEST
        or game["ruleset"] != "basic-4p-v2"
        or game["engine_version"] != "0.1.0"
        or game["action_schema"] != 3
        or game["observation_schema"] != 2
        or game["opponents_by_absolute_seat"] != n03.opponent_bindings(spec)
        or game["replay_verified"] is not True
        or (learned is not None and base.learned is None)
    ):
        raise ValueError("N05 source, policy, rules or opponent RNG differs")
    if not replay:
        return

    state = n03.new_game(seed=spec["seed"])
    codec = n03.ActionCodec()
    cursor = opportunities = 0
    found_builder = False
    for index, action_dict in enumerate(game["actions"]):
        decision = state.pending_decision
        action = n03.action_from_dict(action_dict)
        focal = decision is not None and decision.actor == seat
        if focal and decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS:
            opportunities += 1
        if learned is not None and index == learned["semantic_index"]:
            if not focal or decision.kind is not DecisionKind.CHOOSE_BUILDING_OR_PASS:
                raise ValueError("N05 shared Builder action is not a focal Builder decision")
            verify_builder_gate(
                learned,
                base,
                state,
                decision,
                codec.legal_action_mask(state, decision),
                action,
                opportunities,
                game["actions"][:index],
            )
            found_builder = True
        if focal and decision.kind is DecisionKind.CHOOSE_ROLE:
            if cursor >= len(game["role_selections"]):
                raise ValueError("N05 semantic replay encountered an unrecorded focal role choice")
            entry = game["role_selections"][cursor]
            mask = codec.legal_action_mask(state, decision)
            legal_ids = [i for i, legal in enumerate(mask) if legal]
            if [item[0] for item in entry["original_legal_logits"]] != legal_ids:
                raise ValueError("N05 original role score ledger omits or adds a legal option")
            logits = [0.0] * len(mask)
            for action_id, value in entry["original_legal_logits"]:
                if not math.isfinite(value):
                    raise ValueError("N05 recorded original role score is not finite")
                logits[action_id] = value
            rebuilt = role_entry(
                arm,
                index,
                n03.digest(game["actions"][:index]),
                n03.observe(state, seat),
                decision,
                mask,
                logits,
                entry["original_action_id"],
            )
            if rebuilt != entry or codec.encode(action) != entry["actual_action_id"]:
                raise ValueError(
                    "N05 public role predicate, score ledger or actual role differs on replay"
                )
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
        or found_builder != (learned is not None)
        or opportunities != game["builder_opportunities"]
    ):
        raise ValueError("N05 full replay, role ledger or terminal differs")


def verify_scene(scene: dict[str, Any], spec: dict[str, Any], base: Base, *, replay: bool) -> None:
    if (
        scene["seat"] != spec["seat"]
        or scene["labels"] != labels(scene)
        or scene["first_differences"] != first_differences(scene)
    ):
        raise ValueError("N05 matched seat, first-role divergence or outcomes differ")
    for arm in ARMS:
        verify_game(scene[arm], spec, arm, base, replay=replay)


def verify_block(
    block: dict[str, Any],
    table: str,
    index: int,
    base: Base,
    *,
    replay: bool,
    qualification_sha256: str | None = None,
) -> None:
    if qualification_sha256 is None:
        qualification_sha256 = qualification_digest(base)
    if (
        any(block[key] != value for key, value in base.binding().items())
        or (block["table"], block["seed_index"], block["seed"]) != (table, index, SEEDS[index])
        or block["qualification_sha256"] != qualification_sha256
        or block["input_sha256"] != n03.input_inventory()
        or len(block["scenes"]) != 4
    ):
        raise ValueError("N05 block differs from the frozen study or is missing paired seats")
    for seat, scene in enumerate(block["scenes"]):
        verify_scene(scene, schedule(table, index, seat), base, replay=replay)


def read_block(
    table: str, index: int, *, replay: bool = True, base: Base | None = None
) -> dict[str, Any]:
    block, _ = dual_read(block_paths(table, index))
    verify_block(block, table, index, base if base is not None else load_base(), replay=replay)
    return block


def status() -> dict[str, Any]:
    result, base = {}, None
    for table in TABLES:
        slots: dict[str, list[int]] = {
            key: [] for key in ("paired", "one_sided", "missing", "invalid")
        }
        for index in range(len(SEEDS)):
            copies = sum(path.is_file() for path in block_paths(table, index))
            if copies < 2:
                slots["missing" if copies == 0 else "one_sided"].append(index)
                continue
            try:
                if base is None:
                    base = load_base()
                read_block(table, index, replay=False, base=base)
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
        self.commit, self.inputs, self.base = preflight()
        if self.commit != self.core.commit or self.inputs != self.core.inputs:
            raise ValueError("N05 reference worker and readiness evidence disagree")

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
                    raise ValueError("N05 illegal micro action")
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
                raise ValueError("N05 auditor and frozen Lane RNG disagree")
        lane = BoundedLane(self.core.assets, spec)
        env = lane.env
        gate = None if self.base.learned is None else n04.LiveGate(self.base.learned.model)
        builder_record = None
        builder_opportunities = 0
        role_records = []
        while not env.done:
            assert env.state is not None and env.state.pending_decision is not None
            decision = env.state.pending_decision
            if decision.actor != seat:
                raise ValueError("N05 focal decision belongs to another actor")
            role = decision.kind is DecisionKind.CHOOSE_ROLE
            building = decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS
            builder_opportunities += int(building)
            inspect_builder = building and gate is not None and gate.choice is None
            mask, observation = env.action_mask(seat), env.observe(seat)
            if not (role or inspect_builder):
                action = self.core.model.act(observation, decision, mask)
            else:
                # The original action uses the existing scalar masked categorical policy.
                tensor = torch.as_tensor(
                    encode_policy_observation(observation), dtype=torch.float32
                ).unsqueeze(0)
                legal = torch.as_tensor(mask, dtype=torch.bool).unsqueeze(0)
                with torch.inference_mode():
                    logits, _ = self.core.model.model(tensor)
                    selected, _, _ = select_masked_action(logits, legal, deterministic=True)
                original, scores = int(selected[0].item()), logits[0].tolist()
                visible = env.observe_structured(seat)
                if role:
                    entry = role_entry(
                        arm,
                        len(lane.actions),
                        n03.digest(lane.actions),
                        visible,
                        decision,
                        mask,
                        scores,
                        original,
                    )
                    action = entry["actual_action_id"]
                    role_records.append(entry)
                else:
                    assert gate is not None
                    result = gate.select(
                        visible, decision, mask, scores, original_action_id=original
                    )
                    action = result.chosen_action_id
                    if gate.choice is not None:
                        builder_record = {
                            **gate.evidence(),
                            "semantic_index": len(lane.actions),
                            "prefix_sha256": n03.digest(lane.actions),
                        }
            lane.transition(action)
        assert env.state is not None
        record = lane.result()
        record["scores"] = {str(key): value for key, value in record["scores"].items()}
        record.update(
            protocol=spec["stream"],
            arm=arm,
            teacher=False,
            policy=n03.n02.identity(n03.POLICY),
            source_commit=self.commit,
            base_selection_sha256=self.base.base_selection_sha256,
            expert_manifest_sha256=dev.EXPERT_MANIFEST,
            engine_version=env.state.config.engine_version,
            ruleset=env.ruleset_version,
            action_schema=env.action_schema_version,
            observation_schema=env.observation_schema_version,
            opponents_by_absolute_seat=opponents,
            terminal=dev.terminal_data(env.state, seat),
            role_selections=role_records,
            builder_opportunities=builder_opportunities,
            builder_gate=builder_record,
        )
        return record

    def play_scene(self, spec: dict[str, Any]) -> dict[str, Any]:
        scene = {"seat": spec["seat"], **{arm: self.play_arm(spec, arm) for arm in ARMS}}
        scene["first_differences"] = first_differences(scene)
        scene["labels"] = labels(scene)
        self.core.guard()
        verify_scene(scene, spec, self.base, replay=True)
        return scene


def synthetic_controls() -> dict[str, Any]:
    """Check role priority and public ending suppression at a disposable role root."""
    from n05_role_economy_policy import ROLE_IDS
    from puerto_rico.core.enums import Good, PlantationType, Role
    from puerto_rico.core.events import GameEndTriggered
    from puerto_rico.core.model import IslandTile

    seat = 2
    seed = schedule("T_S", 0, seat, engineering=True)["seed"]
    state = n03.new_game(seed=seed, governor=seat)
    for player in state.players:
        player.plantations.clear()
    state.players[seat].plantations = [IslandTile(PlantationType.CORN, 1) for _ in range(3)]
    state.players[3].goods[Good.SUGAR] = 1
    state.role_bonuses.update({Role.CAPTAIN: 2, Role.TRADER: 2})
    decision = state.pending_decision
    assert (
        decision is not None
        and decision.actor == seat
        and decision.kind is DecisionKind.CHOOSE_ROLE
    )
    mask = n03.ActionCodec.legal_action_mask(state, decision)
    observation = n03.observe(state, seat)
    original, trader, craftsman = (
        ROLE_IDS[role] for role in (Role.CAPTAIN, Role.TRADER, Role.CRAFTSMAN)
    )
    logits = [-50.0] * len(mask)
    logits[original], logits[trader], logits[craftsman] = 10.0, 5.0, 4.0
    expected = {
        "A": (original, None),
        "B": (trader, "captain"),
        "C": (craftsman, "craftsman"),
        "D": (craftsman, "craftsman"),
    }
    trace = {}
    public_hashes = set()
    prefix = n03.digest([])
    for arm, wanted in expected.items():
        entry = role_entry(arm, 0, prefix, observation, decision, mask, logits, original)
        actual = (entry["actual_action_id"], entry["rule_applied"])
        if actual != wanted or entry["overlap"] is not True:
            raise ValueError("N05 synthetic overlap or compound priority differs")
        trace[arm] = {"actual_action_id": actual[0], "rule_applied": actual[1]}
        public_hashes.add(entry["public_hash"])
    if len(public_hashes) != 1:
        raise ValueError("N05 same public role root hashed differently across arms")

    ship = state.cargo_ships[0]
    previous_cargo = ship.good, ship.load
    ship.good, ship.load = Good.SUGAR, 1
    changed_ship = role_entry(
        "D", 0, prefix, n03.observe(state, seat), decision, mask, logits, original
    )
    if changed_ship["public_hash"] in public_hashes:
        raise ValueError("N05 role hash did not bind the changed public cargo")
    ship.good, ship.load = previous_cargo

    state.events.append(GameEndTriggered(901, state.round_index - 1, None, "twelfth_city_space"))
    earlier = role_entry("D", 0, prefix, n03.observe(state, seat), decision, mask, logits, original)
    if earlier["overlap"] is not True or earlier["public_hash"] not in public_hashes:
        raise ValueError("N05 prior-round ending marker incorrectly suppresses the role rule")
    state.events.append(GameEndTriggered(902, state.round_index, None, "vp_supply_exhausted"))
    ended = n03.observe(state, seat)
    for arm in ARMS:
        entry = role_entry(arm, 0, prefix, ended, decision, mask, logits, original)
        if (
            entry["actual_action_id"] != original
            or entry["rule_applied"] is not None
            or entry["captain_eligible"]
            or entry["craftsman_eligible"]
            or not entry["evidence"]["ending_events"]
            or entry["public_hash"] in public_hashes
        ):
            raise ValueError("N05 public current-round ending suppression differs")
    return {
        "status": "PASS",
        "complete_games": 0,
        "overlap_choices": trace,
        "cargo_bound": True,
        "current_round_ending_all_hold": True,
        "prior_round_ending_does_not_suppress": True,
    }


def engineering_modes(scene: dict[str, Any]) -> list[str]:
    counts = scene["labels"]["role_counts"]
    modes = []
    if counts["B"]["captain_applied"]:
        modes.append("CAPTAIN")
    if counts["C"]["craftsman_applied"]:
        modes.append("CRAFTSMAN")
    if counts["D"]["overlap"]:
        modes.append("D_CRAFTSMAN_PRIORITY")
    if not counts["D"]["replacements"]:
        modes.append("NO_D_REPLACEMENT")
    return modes


def engineering_inventory(base: Base, *, replay: bool) -> list[dict[str, Any]]:
    inventory = []
    for table in TABLES:
        for index in range(len(SEEDS)):
            for seat in range(4):
                pair = engineering_paths(table, index, seat)
                if not all(path.is_file() for path in pair):
                    continue
                row, fingerprint = dual_read(pair)
                if any(row[key] != value for key, value in base.binding().items()):
                    raise ValueError("N05 engineering block belongs to a different study")
                spec = schedule(table, index, seat, engineering=True)
                verify_scene(row["scene"], spec, base, replay=replay)
                inventory.append(
                    {"spec": spec, "sha256": fingerprint, "modes": engineering_modes(row["scene"])}
                )
    return inventory


def required_modes() -> set[str]:
    return {"CAPTAIN", "CRAFTSMAN"}


def verify_qualification(row: dict[str, Any], base: Base, *, replay: bool) -> None:
    if (
        any(row[key] != value for key, value in base.binding().items())
        or row["status"] != "PASS"
        or row["engineering_protocol"] != ENGINEERING_PROTOCOL
        or row["synthetic"]["status"] != "PASS"
        or row["production_games"] != 0
        or row["engineering_games"] != len(row["engineering_inventory"]) * len(ARMS)
        or set(row["observed_real_modes"])
        != {mode for item in row["engineering_inventory"] for mode in item["modes"]}
        or not required_modes() <= set(row["observed_real_modes"])
    ):
        raise ValueError("N05 qualification lacks verified branches for its frozen base")
    if replay and row["engineering_inventory"] != engineering_inventory(base, replay=True):
        raise ValueError("N05 qualification engineering inventory differs")


def qualification_digest(base: Base) -> str:
    row, fingerprint = dual_read(paths(QUALIFICATION_PATH))
    verify_qualification(row, base, replay=False)
    return fingerprint


def qualify(table: str | None, first: int, seat: int, max_cases: int, seconds: float) -> None:
    primary, backup = paths(QUALIFICATION_PATH)
    if primary.is_file() or backup.is_file():
        source, target = (backup, primary) if backup.is_file() else (primary, backup)
        verify_qualification(read(source), load_base(), replay=True)
        print(f"resumed {backup} SHA256={copy_verified(source, target)}", flush=True)
        return
    worker = Worker(seconds)
    controls = synthetic_controls()
    inventory = engineering_inventory(worker.base, replay=False)
    seen = {(row["spec"]["table"], row["spec"]["index"], row["spec"]["seat"]) for row in inventory}
    observed = {mode for item in inventory for mode in item["modes"]}
    order = QUALIFICATION_ORDER if table is None else (table,)
    cursor = (first * 4 + seat) * len(order)
    completed = 0
    while (
        not required_modes() <= observed
        and cursor < len(SEEDS) * 4 * len(order)
        and completed < max_cases
    ):
        worker.core.guard()
        slot, table_index = divmod(cursor, len(order))
        index, focal = divmod(slot, 4)
        table_id = order[table_index]
        cursor += 1
        if (table_id, index, focal) in seen:
            continue
        left, right = engineering_paths(table_id, index, focal)
        spec = schedule(table_id, index, focal, engineering=True)
        if left.is_file() or right.is_file():
            source, target = (right, left) if right.is_file() else (left, right)
            old = read(source)
            if any(old[key] != value for key, value in worker.base.binding().items()):
                raise ValueError("one-sided N05 engineering source differs")
            scene = old["scene"]
            verify_scene(scene, spec, worker.base, replay=True)
            copy_verified(source, target)
        else:
            scene = worker.play_scene(spec)
            worker.core.guard()
            publish(right, {**worker.base.binding(), "scene": scene})
            copy_verified(right, left)
        modes = engineering_modes(scene)
        observed.update(modes)
        completed += 1
        print(f"engineering {table_id}/{index}/{focal} modes={modes}", flush=True)
    if not required_modes() <= observed:
        print(
            json.dumps(
                {
                    "status": "PENDING",
                    "required_real_modes": sorted(required_modes()),
                    "observed_real_modes": sorted(observed),
                    "synthetic": controls,
                }
            ),
            flush=True,
        )
        raise ValueError(
            "N05 real role qualification remains incomplete in bounded engineering slots"
        )
    worker.core.guard()
    inventory = engineering_inventory(worker.base, replay=True)
    worker.core.guard()
    receipt = {
        **worker.base.binding(),
        "status": "PASS",
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "observed_real_modes": sorted(observed),
        "required_real_modes": sorted(required_modes()),
        "synthetic": controls,
        "engineering_inventory": inventory,
        "engineering_games": len(inventory) * len(ARMS),
        "production_games": 0,
        "resources": worker.core.resources.check(),
    }
    verify_qualification(receipt, worker.base, replay=False)
    publish(backup, receipt)
    print(f"{backup} SHA256={copy_verified(backup, primary)}", flush=True)


def play_range(table: str, first: int, last: int, seconds: float) -> None:
    worker = Worker(seconds)
    qualification_sha = qualification_digest(worker.base)
    for index in range(first, last + 1):
        worker.core.guard()
        primary, backup = block_paths(table, index)
        if primary.is_file() or backup.is_file():
            source, target = (backup, primary) if backup.is_file() else (primary, backup)
            verify_block(
                read(source),
                table,
                index,
                worker.base,
                replay=True,
                qualification_sha256=qualification_sha,
            )
            print(f"resumed {primary} SHA256={copy_verified(source, target)}", flush=True)
            continue
        scenes = [worker.play_scene(schedule(table, index, seat)) for seat in range(4)]
        block = {
            **worker.base.binding(),
            "table": table,
            "seed_index": index,
            "seed": SEEDS[index],
            "input_sha256": worker.inputs,
            "qualification_sha256": qualification_sha,
            "scenes": scenes,
            "resources": worker.core.resources.check(),
        }
        verify_block(
            block, table, index, worker.base, replay=False, qualification_sha256=qualification_sha
        )
        worker.core.guard()
        publish(backup, block)
        digest = copy_verified(backup, primary)
        print(
            f"{primary} SHA256={digest} scenes={len(scenes)} games={len(scenes) * len(ARMS)}",
            flush=True,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "status", "preflight", "qualify", "play-block"))
    parser.add_argument("--table", choices=tuple(TABLES))
    parser.add_argument("--seed-index", type=int, choices=range(len(SEEDS)), default=0)
    parser.add_argument("--last-index", type=int, choices=range(len(SEEDS)))
    parser.add_argument("--seat", type=int, choices=range(4), default=0)
    parser.add_argument("--max-cases", type=int, choices=range(1, len(SEEDS) * 4 + 1), default=24)
    parser.add_argument("--unit-seconds", type=float, default=420)
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps(plan(), indent=2))
    elif args.command == "status":
        print(json.dumps(status(), indent=2))
    elif args.command == "preflight":
        commit, inputs, base = preflight()
        print(
            json.dumps(
                {
                    **base.binding(),
                    "status": "PASS",
                    "source_commit": commit,
                    "input_sha256": inputs,
                },
                indent=2,
            )
        )
    else:
        if time.time() + args.unit_seconds + 10 >= WORK_CUTOFF:
            raise TimeoutError("the next N05 unit and exit allowance exceed the compute cutoff")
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
