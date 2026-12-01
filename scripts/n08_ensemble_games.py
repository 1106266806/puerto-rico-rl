"""Run and replay N08's matched three-checkpoint ensemble games."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import subprocess
import sys
import time
from collections import Counter
from dataclasses import dataclass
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
from puerto_rico.core.decisions import DecisionRequest
from puerto_rico.core.enums import DecisionKind
from puerto_rico.core.model import GameState
from puerto_rico.core.replay import action_to_dict
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import policy_observation

dev = n03.dev
PROTOCOL = "pr-final-20261202-policy-ensemble-n8"
ENGINEERING_PROTOCOL = f"{PROTOCOL}/engineering"
RUN_NAME = "FINAL_PROJECT_20261214_N08_POLICY_ENSEMBLE"
PRIMARY, BACKUP = dev.PRIMARY / RUN_NAME, dev.BACKUP / RUN_NAME
ROOTS = (PRIMARY, BACKUP)
WORK_CUTOFF = n03.WORK_CUTOFF
TABLES = dict(dev.ALL_TABLES)
QUALIFICATION_ORDER = ("T_X", "T_S", "T_E", "T_E6")
ARMS = ("A", "Y", "V")
ENGINEERING_ARMS = ("A", "Z", "Y", "V")
MEMBERS = ("s0M", "s1M", "s2M")
CODEC = ActionCodec()
COMPOSITES = {DecisionKind.COLONIST_ALLOCATION: "mayor", DecisionKind.STORAGE_PLAN: "storage"}
MANIFEST_PATH = Path("evidence/execution-manifest.json")
ADMISSION_PATH = Path("evidence/production-admission.json")
QUALIFICATION_PATH = Path("evidence/qualification.json")
POLICY_SOURCE = ROOT / "scripts/n08_ensemble_policy.py"
Document = dict[str, Any]
Pair = tuple[Path, Path]


def seed_for(suffix: str) -> int:
    return int(hashlib.sha256(f"{PROTOCOL}/{suffix}".encode("ascii")).hexdigest()[:15], 16)


SEEDS = tuple(seed_for(str(i)) for i in range(48))


def schedule(table: str, index: int, seat: int, *, engineering: bool = False) -> Document:
    if table not in TABLES or index not in range(len(SEEDS)) or seat not in range(4):
        raise ValueError("unregistered N08 table, seed index or seat")
    seed = seed_for(f"engineering/{table}/{index}") if engineering else SEEDS[index]
    if engineering and seed in SEEDS:
        raise ValueError("N08 engineering collides with a formal seed")
    return {
        "table": table,
        "index": index,
        "episode": index * 4 + seat,
        "seat": seat,
        "opponents": list(TABLES[table]),
        "seed": seed,
        "stream": ENGINEERING_PROTOCOL if engineering else PROTOCOL,
    }


def sources() -> dict[str, str]:
    return {
        "runner_sha256_lf": n03.lf_sha(Path(__file__)),
        "policy_sha256_lf": n03.lf_sha(POLICY_SOURCE),
    }


def checkpoint_sha256(inputs: dict[str, str]) -> dict[str, str]:
    return {member: inputs[f"{dev.EXPERT_NAME}/inputs/{member}.pt"] for member in MEMBERS}


def plan() -> Document:
    inputs = n03.input_inventory()
    return {
        "protocol": PROTOCOL,
        "run_name": RUN_NAME,
        "roots": list(map(str, ROOTS)),
        "tables": {table: list(opponents) for table, opponents in TABLES.items()},
        "seeds": list(SEEDS),
        "seats": list(range(4)),
        "arms": list(ARMS),
        "planned_blocks": 192,
        "planned_scenes": 768,
        "planned_games": 2304,
        "optional_supplement_blocks": 192,
        "optional_supplement_games": 768,
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "engineering_arms": list(ENGINEERING_ARMS),
        "engineering_tables": list(QUALIFICATION_ORDER),
        "compute_cutoff": n03.COMPUTE_CUTOFF,
        "checkpoint_sha256": checkpoint_sha256(inputs),
        "input_sha256": inputs,
        "gzip_compresslevel": 2,
        "gzip_mtime": 0,
        **sources(),
    }


def paths(relative: Path) -> Pair:
    return PRIMARY / relative, BACKUP / relative


def slot_paths(table: str, index: int, *, supplement: bool = False) -> tuple[Pair, Pair]:
    schedule(table, index, 0)
    relative = Path("supplement" if supplement else "dev") / table / f"seed{index:02d}"
    return paths(relative.with_suffix(".json.gz")), paths(
        Path("evidence/blocks") / relative.with_suffix(".json")
    )


def block_paths(table: str, index: int) -> Pair:
    return slot_paths(table, index)[0]


def block_receipt_paths(table: str, index: int) -> Pair:
    return slot_paths(table, index)[1]


def supplement_block_paths(table: str, index: int) -> Pair:
    return slot_paths(table, index, supplement=True)[0]


def supplement_block_receipt_paths(table: str, index: int) -> Pair:
    return slot_paths(table, index, supplement=True)[1]


def engineering_paths(table: str, index: int, seat: int) -> tuple[Pair, Pair]:
    schedule(table, index, seat, engineering=True)
    name = f"seed{index:02d}_seat{seat}"
    return (
        paths(Path("evidence/engineering") / table / f"{name}.json.gz"),
        paths(Path("evidence/engineering_receipts") / table / f"{name}.json"),
    )


@dataclass(frozen=True)
class Context:
    execution: Document
    execution_manifest_sha256: str
    production_admission_sha256: str | None = None
    qualification_sha256: str | None = None
    supplement_plan: Document | None = None
    supplement_plan_sha256: str | None = None
    incumbent: Any = None

    @property
    def checkpoint_sha256(self) -> dict[str, str]:
        return self.execution["checkpoint_sha256"]

    def binding(self, *, engineering: bool = False) -> Document:
        value = {
            "protocol": PROTOCOL,
            "source_commit": self.execution["source_commit"],
            "execution_manifest_sha256": self.execution_manifest_sha256,
            "checkpoint_sha256": self.checkpoint_sha256,
            **sources(),
        }
        if not engineering:
            if self.production_admission_sha256 is None or self.qualification_sha256 is None:
                raise ValueError(
                    "N08 production has no admitted complete upstream and qualification"
                )
            value.update(
                production_admission_sha256=self.production_admission_sha256,
                qualification_sha256=self.qualification_sha256,
            )
        if self.supplement_plan_sha256 is not None:
            value["supplement_plan_sha256"] = self.supplement_plan_sha256
        return value


def load_context(*, supplement: bool = False, production: bool = True) -> Context:
    execution, execution_sha = n05.dual_read(paths(MANIFEST_PATH))
    inputs = n03.input_inventory()
    config_key = f"{dev.EXPERT_NAME}/inputs/ppo_config.json"
    if (
        execution["status"] != "PASS"
        or execution["protocol"] != PROTOCOL
        or tuple(Path(path) for path in execution["roots"]) != ROOTS
        or execution["checkpoint_sha256"] != checkpoint_sha256(inputs)
        or tuple(execution["checkpoint_order"]) != MEMBERS
        or execution["config_sha256"] != inputs[config_key]
        or execution["n06_exit_required_for_production"] is not True
    ):
        raise ValueError("N08 immutable execution identity differs")
    required = {path.relative_to(ROOT).as_posix() for path in (Path(__file__), POLICY_SOURCE)}
    if not required <= set(execution["sources"]):
        raise ValueError("N08 manifest omits an executable source")
    for relative, fingerprint in execution["sources"].items():
        path = within(ROOT, relative)
        expected = fingerprint["sha256"] if isinstance(fingerprint, dict) else fingerprint
        if expected not in {sha(path), n03.lf_sha(path)}:
            raise ValueError(f"N08 frozen executable source differs: {relative}")
    audit_path = dev.paired_file(
        *paths(Path("evidence/n08-seed-audit.json")), execution["seed_audit_sha256"]
    )
    if read(audit_path)["status"] != "PASS":
        raise ValueError("N08 independent seed audit has not passed")
    context = Context(execution, execution_sha)
    if not production:
        return context
    qualification, qual_sha = n05.dual_read(paths(QUALIFICATION_PATH))
    verify_qualification(qualification, context, replay=False)
    admission, admission_sha = n05.dual_read(paths(ADMISSION_PATH))
    if (
        admission["status"] != "PASS"
        or admission["protocol"] != PROTOCOL
        or admission["source_commit"] != execution["source_commit"]
        or admission["execution_manifest_sha256"] != execution_sha
    ):
        raise ValueError("N08 production admission differs from immutable execution")
    closed, _ = n05.dual_read(
        n06.paths(Path("evidence/native-exit.json")), admission["n06_exit_sha256"]
    )
    n06_manifest, _ = n05.dual_read(
        n06.paths(n06.MANIFEST_PATH), admission["n06_execution_manifest_sha256"]
    )
    if (
        closed["status"] != "PASS"
        or closed.get("survivors")
        or closed.get("unknown")
        or n06_manifest["protocol"] != n06.PROTOCOL
        or closed["source_commit"] != admission["n06_source_commit"]
        or n06_manifest["source_commit"] != admission["n06_source_commit"]
    ):
        raise ValueError("N08 requires N06 complete native exit with no surviving children")
    if not supplement:
        return Context(execution, execution_sha, admission_sha, qual_sha)
    from n08_incumbent import load_frozen_incumbent

    incumbent, supplement_sha = load_frozen_incumbent(core_roots=ROOTS)
    if incumbent.selected not in ("A", "F", "L", "M"):
        raise ValueError("N08 comparison lacks a registered incumbent identity")
    return Context(
        execution,
        execution_sha,
        admission_sha,
        qual_sha,
        incumbent.binding(),
        supplement_sha,
        incumbent,
    )


def preflight(
    *, production: bool = True, supplement: bool = False
) -> tuple[str, dict[str, str], Context]:
    commit, inputs = n03.preflight()
    files = [file.relative_to(ROOT).as_posix() for file in (Path(__file__), POLICY_SOURCE)]
    if supplement:
        files.append("scripts/n08_incumbent.py")
    for relative in files:
        subprocess.run(
            ["git", "cat-file", "-e", f"{commit}:{relative}"], cwd=ROOT, check=True, timeout=30
        )
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--", *files], cwd=ROOT, text=True, timeout=30
    )
    context = load_context(production=production, supplement=supplement)
    if dirty.strip() or commit != context.execution["source_commit"]:
        raise ValueError("N08 worker does not match the exact locally committed source")
    return commit, inputs, context


def write_replicas(
    pair: Pair, receipts: Pair, value: Document, *, compressed: bytes | None = None
) -> Document:
    raw = encoded(value)
    if compressed is None:
        compressed = gzip.compress(raw, compresslevel=2, mtime=0)
    elif n06.unpack(compressed)[1] != raw:
        raise ValueError("N08 recovered payload differs from its verified canonical bytes")
    fingerprint = n06.data_hash(compressed)
    receipt = {
        "protocol": PROTOCOL,
        "source_commit": value["source_commit"],
        "execution_manifest_sha256": value["execution_manifest_sha256"],
        "compressed_sha256": fingerprint,
        "decompressed_sha256": n06.data_hash(raw),
        "compressed_bytes": len(compressed),
        "decompressed_bytes": len(raw),
    }
    publish_bytes(pair[1], compressed)
    if copy_verified(pair[1], pair[0]) != fingerprint:
        raise ValueError("N08 compressed data changed on mirroring")
    publish(receipts[1], receipt)
    copy_verified(receipts[1], receipts[0])
    return receipt


def read_replicas(pair: Pair, receipts: Pair) -> tuple[Document, Document]:
    receipt, _ = n05.dual_read(receipts)
    dev.paired_file(*pair, receipt["compressed_sha256"])
    file = io(pair[1])
    data = file.read_bytes()
    value, raw = n06.unpack(data)
    if (
        receipt["protocol"] != PROTOCOL
        or value["protocol"] != PROTOCOL
        or receipt["source_commit"] != value["source_commit"]
        or receipt["execution_manifest_sha256"] != value["execution_manifest_sha256"]
        or receipt["decompressed_sha256"] != n06.data_hash(raw)
        or receipt["compressed_bytes"] != len(data)
        or receipt["decompressed_bytes"] != len(raw)
    ):
        raise ValueError("N08 compressed/decompressed hash, length or source binding differs")
    return value, receipt


def decision_category(decision: DecisionRequest) -> str:
    return COMPOSITES.get(decision.kind, decision.kind.value)


def expected_vote(arm: str, decision: DecisionRequest) -> bool:
    from n08_ensemble_policy import uses_ensemble

    if arm == "H":
        return False
    return uses_ensemble("V" if arm == "Z" else arm, decision, focal_seat=decision.actor)


def choice_counts(choices: list[Document]) -> dict[str, Document]:
    counts = {}
    for event in choices:
        row = counts.setdefault(
            event["category"], dict(opportunities=0, ensemble=0, changes=0, after_public_end=0)
        )
        row["opportunities"] += 1
        row["ensemble"] += event["used_ensemble"]
        row["changes"] += event["changed"]
        row["after_public_end"] += event["public_end"]
    return counts


def mayor_proof(
    state: GameState,
    decision: DecisionRequest,
    index: int,
    ids: list[int],
    original: Document,
    actual: Document,
) -> Document:
    micro = CODEC.begin_micro(state, decision)
    return {
        "semantic_index": index,
        "category": "mayor",
        "public_hash": public_board.public_root_sha256(
            n03.observe(state, decision.actor), CODEC.micro_action_mask(micro)
        ),
        "original_micro_actions": ids,
        "original_plan": original,
        "actual_plan": actual,
        "changed": original != actual,
    }


def terminal_labels(scene: Document, arms: tuple[str, ...]) -> Document:
    seat = str(scene["seat"])
    return {
        "ranks": {arm: scene[arm]["terminal"]["rank"] for arm in arms},
        "split_wins": {arm: scene[arm]["terminal"]["win_credit"] for arm in arms},
        "vp": {arm: scene[arm]["scores"][seat] for arm in arms},
    }


def first_difference(original: Document, alternative: Document) -> Document | None:
    for index, (left, right) in enumerate(
        zip(original["actions"], alternative["actions"], strict=False)
    ):
        if left == right:
            continue
        choices = [row for row in alternative["focal_choices"] if row["semantic_index"] == index]
        if not choices:
            raise ValueError(
                "N08 first semantic divergence did not originate with the shared focal actor"
            )
        return {
            "semantic_index": index,
            "prefix_sha256": n03.digest(original["actions"][:index]),
            "original_action": left,
            "alternative_action": right,
            "category": choices[0]["category"],
        }
    if len(original["actions"]) != len(alternative["actions"]):
        raise ValueError("N08 matched natural terminal cannot be a strict semantic action prefix")
    return None


def check_choice(
    entry: Document,
    state: GameState,
    decision: DecisionRequest,
    arm: str,
    mask: tuple[bool, ...],
    semantic_index: int,
    micro_index: int,
) -> int:
    original, actual = entry["original_action_id"], entry["actual_action_id"]
    expected = {
        "category": decision_category(decision),
        "semantic_index": semantic_index,
        "micro_index": micro_index,
        "legal_count": sum(mask),
        "used_ensemble": expected_vote(arm, decision),
        "changed": original != actual,
        "public_end": bool(state.triggered_end_conditions),
    }
    if (
        any(entry[key] != value for key, value in expected.items())
        or type(original) is not int
        or type(actual) is not int
        or original not in range(len(mask))
        or not mask[original]
        or actual not in range(len(mask))
        or not mask[actual]
        or (arm != "H" and not entry["used_ensemble"] and entry["changed"])
        or (arm == "H" and decision.kind in COMPOSITES and entry["changed"])
    ):
        raise ValueError("N08 replayed focal legality, application scope or micro-step differs")
    return actual


def replay_original_plan(state: GameState, decision: DecisionRequest, ids: list[int]) -> Document:
    micro = CODEC.begin_micro(state, decision)
    for index, action in enumerate(ids):
        semantic = CODEC.apply_micro_action(micro, action)
        if semantic is not None:
            if index != len(ids) - 1:
                raise ValueError("N08 original Mayor reference included steps after confirmation")
            return action_to_dict(semantic)
    raise ValueError("N08 original Mayor reference did not submit a complete allocation")


def verify_historical_choice(
    ledger: Any,
    entry: Document,
    observed: Document,
    actions: list[Document],
    state: GameState,
    decision: DecisionRequest,
    mask: tuple[bool, ...],
) -> None:
    legal_ids = [i for i, flag in enumerate(mask) if flag]
    pairs = observed["original_legal_logits"]
    if [item[0] for item in pairs] != legal_ids:
        raise ValueError("N08 supplement replay has different legal logits")
    logits = [0.0] * len(mask)
    for action_id, score in pairs:
        logits[action_id] = score
    rebuilt = ledger.choose(
        entry["semantic_index"],
        n03.digest(actions[: entry["semantic_index"]]),
        n03.observe(state, decision.actor),
        decision,
        mask,
        logits,
        entry["original_action_id"],
    )
    if observed != rebuilt or entry["actual_action_id"] != observed["actual_action_id"]:
        raise ValueError("N08 supplemental focal move differs from the frozen incumbent")


def verify_game(row: Document, spec: Document, arm: str, context: Context, *, replay: bool) -> None:
    expected_weights = [] if arm in ("A", "H") else list(MEMBERS) if arm in ARMS else ["s0M"] * 3
    if (
        row["spec"] != spec
        or row["protocol"] != spec["stream"]
        or row["arm"] != arm
        or row["checkpoint_sha256"] != context.checkpoint_sha256
        or row["vote_members"] != expected_weights
        or row["source_commit"] != context.execution["source_commit"]
        or row["teacher"] is not False
        or row["ruleset"] != "basic-4p-v2"
        or row["engine_version"] != "0.1.0"
        or row["action_schema"] != 3
        or row["observation_schema"] != 2
        or row["expert_manifest_sha256"] != dev.EXPERT_MANIFEST
        or row["opponents_by_absolute_seat"] != n03.opponent_bindings(spec)
        or row["policy"] != n03.n02.identity("s0M")
        or row["replay_verified"] is not True
        or row["choice_counts"] != choice_counts(row["focal_choices"])
        or row["incumbent"] != (context.incumbent.selected if arm == "H" else None)
    ):
        raise ValueError("N08 terminal, policy, rules, coverage or seated RNG identity differs")
    if not replay:
        return
    from n07_policy_games import PHASES as HISTORICAL_PHASES

    state = n03.new_game(seed=spec["seed"])
    seat = spec["seat"]
    choices = iter(row["focal_choices"])
    mayor = iter(row["mayor_plans"])
    historical = iter(row["historical_adjustments"])
    ledger = context.incumbent.new_ledger() if arm == "H" else None
    for index, recorded in enumerate(row["actions"]):
        action = n03.action_from_dict(recorded)
        decision = state.pending_decision
        if decision is not None and decision.actor == seat:
            if decision.kind in COMPOSITES:
                micro = CODEC.begin_micro(state, decision)
                submitted = None
                actual_ids = []
                originals = []
                while submitted is None:
                    entry = next(choices, None)
                    if entry is None:
                        raise ValueError(
                            "N08 focal composite micro trace ended before confirmation"
                        )
                    mask = CODEC.micro_action_mask(micro)
                    actual_id = check_choice(entry, state, decision, arm, mask, index, micro.index)
                    actual_ids.append(actual_id)
                    originals.append(entry["original_action_id"])
                    submitted = CODEC.apply_micro_action(micro, actual_id)
                if action_to_dict(submitted) != recorded:
                    raise ValueError(
                        "N08 focal micro choices did not submit the recorded semantic plan"
                    )
                if decision.kind is DecisionKind.COLONIST_ALLOCATION:
                    proof = next(mayor, None)
                    if proof is None:
                        raise ValueError("N08 missing complete focal Mayor plan proof")
                    reference = replay_original_plan(
                        state, decision, proof["original_micro_actions"]
                    )
                    first = next(
                        (
                            i
                            for i, (a, b) in enumerate(zip(actual_ids, originals, strict=True))
                            if a != b
                        ),
                        None,
                    )
                    common = len(actual_ids) if first is None else first + 1
                    if (
                        proof
                        != mayor_proof(
                            state,
                            decision,
                            index,
                            proof["original_micro_actions"],
                            reference,
                            recorded,
                        )
                        or proof["original_micro_actions"][:common] != originals[:common]
                        or proof["changed"] != (first is not None)
                    ):
                        raise ValueError(
                            "N08 complete Mayor alternatives differ from the shared root or prefix"
                        )
            else:
                entry = next(choices, None)
                if entry is None:
                    raise ValueError("N08 missing direct focal action")
                mask = CODEC.legal_action_mask(state, decision)
                actual_id = check_choice(entry, state, decision, arm, mask, index, 0)
                if CODEC.encode(action) != actual_id:
                    raise ValueError("N08 direct focal action did not match its stable legal id")
                if ledger is not None and decision.kind in HISTORICAL_PHASES:
                    snapshot = next(historical, None)
                    if snapshot is None:
                        raise ValueError("N08 supplemental public action record is missing")
                    verify_historical_choice(
                        ledger, entry, snapshot, row["actions"], state, decision, mask
                    )
                elif arm == "H" and entry["changed"]:
                    raise ValueError("N08 supplemental incumbent changed an out-of-scope decision")
        n03.apply_action(state, action)
    if (
        not state.game_over
        or n03.state_hash(state) != row["state_hash"]
        or {str(k): v for k, v in state.final_scores.items()} != row["scores"]
        or state.ranking_groups != row["ranking_groups"]
        or dev.terminal_data(state, seat) != row["terminal"]
        or next(choices, None) is not None
        or next(mayor, None) is not None
        or next(historical, None) is not None
        or row["historical_routing"]
        != (None if ledger is None or ledger.historical is None else ledger.historical.routing)
    ):
        raise ValueError("N08 semantic replay, focal micro trace or terminal state differs")


def verify_scene(
    scene: Document, spec: Document, arms: tuple[str, ...], context: Context, *, replay: bool
) -> None:
    if scene["seat"] != spec["seat"] or scene["labels"] != terminal_labels(scene, arms):
        raise ValueError("N08 same-seat scenario or terminal labels differ")
    if arms == ("H",):
        expected = {}
    else:
        expected = {arm: first_difference(scene["A"], scene[arm]) for arm in arms[1:]}
    if scene["first_differences"] != expected:
        raise ValueError("N08 first semantic divergence evidence differs")
    if expected.get("Y") is not None:
        proof = expected["Y"]
        if proof["category"] != "mayor" or not any(
            plan["semantic_index"] == proof["semantic_index"]
            and plan["changed"]
            and plan["original_plan"] == proof["original_action"]
            and plan["actual_plan"] == proof["alternative_action"]
            for plan in scene["Y"]["mayor_plans"]
        ):
            raise ValueError(
                "N08 Mayor-only first divergence does not match a complete common-root allocation"
            )
    for arm in arms:
        verify_game(scene[arm], spec, arm, context, replay=replay)


class Worker:
    """Own one scalar CPU policy load and multiple independently initialized games."""

    def __init__(self, seconds: float, *, production: bool, supplement: bool = False) -> None:
        from puerto_rico.bots.expert_pool.policies import FrozenExpert

        self.core = n03.Worker(seconds)
        self.commit, self.inputs, self.context = preflight(
            production=production, supplement=supplement
        )
        if self.commit != self.core.commit or self.inputs != self.core.inputs:
            raise ValueError(
                "N08 verified ensemble source/input differs from the reference CPU worker"
            )
        if supplement and self.context.incumbent.selected == "A":
            raise ValueError(
                "N08 reuses already complete CORE A for its direct baseline comparison"
            )
        self.models = {"s0M": self.core.model}
        if not supplement:
            self.models.update(
                {name: FrozenExpert(self.core.assets, name).policy for name in MEMBERS[1:]}
            )
        self.core.guard()

    def member_scores(
        self, observation: Document, mask: tuple[bool, ...], names: tuple[str, ...]
    ) -> tuple[int, list[Any]]:
        import torch

        from puerto_rico.rl.ppo import encode_policy_observation, select_masked_action

        tensor = torch.as_tensor(
            encode_policy_observation(observation), dtype=torch.float32, device="cpu"
        ).unsqueeze(0)
        legal = torch.as_tensor(mask, dtype=torch.bool, device="cpu").unsqueeze(0)
        with torch.inference_mode():
            logits = [self.models[name].model(tensor)[0] for name in names]
            if any(
                item.device.type != "cpu"
                or item.dtype != torch.float32
                or item.shape != legal.shape
                for item in logits
            ):
                raise ValueError(
                    "N08 ensemble member did not use the frozen CPU FP32 policy output contract"
                )
            selected, _, _ = select_masked_action(logits[0], legal, deterministic=True)
        return int(selected[0].item()), [score[0].numpy() for score in logits]

    def original_mayor(
        self, state: GameState, decision: DecisionRequest
    ) -> tuple[list[int], Document]:
        micro = CODEC.begin_micro(state, decision)
        ids = []
        for _ in range(micro.max_steps):
            mask = CODEC.micro_action_mask(micro)
            action = self.core.model.act(
                policy_observation(state, decision.actor, mask), decision, mask
            )
            ids.append(action)
            candidate = CODEC.apply_micro_action(micro, action)
            if candidate is not None:
                return ids, action_to_dict(candidate)
        raise ValueError(
            "N08 original s0M did not complete a Mayor allocation within the canonical micro limit"
        )

    def play_arm(self, spec: Document, arm: str) -> Document:
        from n07_policy_games import PHASES as HISTORICAL_PHASES
        from n08_ensemble_policy import select_ensemble_action
        from puerto_rico.rl.expert_pool_storage_v2 import Lane, seed

        guard = self.core.guard

        class BoundedLane(Lane):
            def step(self, action: int) -> None:
                if self.micro_actions % 32 == 0:
                    guard()
                mask = self.env.action_mask()
                if action not in range(len(mask)) or not mask[action]:
                    raise ValueError("N08 runtime selected an illegal action")
                super().step(action)

        guard()
        seat = spec["seat"]
        opponents = n03.opponent_bindings(spec)
        for opponent in opponents:
            expected = (
                seed("opponent", spec["stream"], spec["table"], spec["episode"], opponent["seat"])
                % 2**24
            )
            if opponent["id"].startswith("E") and opponent["rng_seed"] != expected:
                raise ValueError("N08 seated Evolver audit and frozen Lane RNG differ")
        lane = BoundedLane(self.core.assets, spec)
        env, policy = lane.env, self.core.model
        vote_names = ("s0M",) * 3 if arm == "Z" else MEMBERS
        history = None
        if arm == "H":
            self.context.incumbent.check_scope(spec)
            history = self.context.incumbent.new_ledger()
        choices, mayor, historical = [], [], []
        mayor_start, reference = 0, None
        while not env.done:
            state = env.state
            assert state is not None and state.pending_decision is not None
            decision = state.pending_decision
            if decision.actor != seat:
                raise ValueError("N08 focal move belongs to a different seat")
            mask, observation = env.action_mask(seat), env.observe(seat)
            voted = expected_vote(arm, decision)
            if voted:
                original, logits = self.member_scores(observation, mask, vote_names)
                result = select_ensemble_action(
                    "V" if arm == "Z" else arm,
                    decision,
                    mask,
                    focal_seat=seat,
                    original_action_id=original,
                    member_logits=dict(zip(MEMBERS, logits, strict=True)),
                )
                actual = result.actual_action_id
            elif history is not None and decision.kind in HISTORICAL_PHASES:
                original, raw = self.member_scores(observation, mask, ("s0M",))
                event = history.choose(
                    len(lane.actions),
                    n03.digest(lane.actions),
                    env.observe_structured(seat),
                    decision,
                    mask,
                    raw[0].tolist(),
                    original,
                )
                historical.append(event)
                actual = event["actual_action_id"]
            else:
                actual = original = policy.act(observation, decision, mask)
            semantic_index = len(lane.actions)
            micro = env._micro
            micro_index = 0 if micro is None else micro.index
            event = {
                "category": decision_category(decision),
                "semantic_index": semantic_index,
                "micro_index": micro_index,
                "legal_count": sum(mask),
                "used_ensemble": voted,
                "original_action_id": original,
                "actual_action_id": actual,
                "changed": original != actual,
                "public_end": bool(state.triggered_end_conditions),
            }
            if decision.kind is DecisionKind.COLONIST_ALLOCATION and micro_index == 0:
                mayor_start, reference = len(choices), None
            choices.append(event)
            if decision.kind is DecisionKind.COLONIST_ALLOCATION:
                if reference is None and actual != original:
                    reference = self.original_mayor(state, decision)
                if actual == CODEC.mayor_confirm_id:
                    assert micro is not None
                    submission = CODEC.apply_micro_action(micro, actual)
                    assert submission is not None
                    actual_plan = action_to_dict(submission)
                    ids, original_plan = reference or (
                        [item["original_action_id"] for item in choices[mayor_start:]],
                        actual_plan,
                    )
                    mayor.append(
                        mayor_proof(
                            state, decision, semantic_index, ids, original_plan, actual_plan
                        )
                    )
            lane.transition(actual)
        assert env.state is not None
        row = lane.result()
        row["scores"] = {str(key): value for key, value in row["scores"].items()}
        row.update(
            protocol=spec["stream"],
            arm=arm,
            teacher=False,
            policy=n03.n02.identity("s0M"),
            source_commit=self.commit,
            checkpoint_sha256=self.context.checkpoint_sha256,
            vote_members=list(vote_names) if arm in ("Y", "V", "Z") else [],
            expert_manifest_sha256=dev.EXPERT_MANIFEST,
            engine_version=env.state.config.engine_version,
            ruleset=env.ruleset_version,
            action_schema=env.action_schema_version,
            observation_schema=env.observation_schema_version,
            opponents_by_absolute_seat=opponents,
            terminal=dev.terminal_data(env.state, seat),
            focal_choices=choices,
            choice_counts=choice_counts(choices),
            mayor_plans=mayor,
            historical_adjustments=historical,
            historical_routing=None
            if history is None or history.historical is None
            else history.historical.routing,
            incumbent=self.context.incumbent.selected if arm == "H" else None,
        )
        return row

    def play_scene(self, spec: Document, arms: tuple[str, ...]) -> Document:
        scene = {"seat": spec["seat"], **{arm: self.play_arm(spec, arm) for arm in arms}}
        scene["labels"] = terminal_labels(scene, arms)
        scene["first_differences"] = (
            {}
            if arms == ("H",)
            else {arm: first_difference(scene["A"], scene[arm]) for arm in arms[1:]}
        )
        self.core.guard()
        verify_scene(scene, spec, arms, self.context, replay=True)
        return scene


def engineering_evidence(
    value: Document, spec: Document, context: Context, *, replay: bool
) -> Document:
    if value["spec"] != spec or any(
        value[key] != item for key, item in context.binding(engineering=True).items()
    ):
        raise ValueError("N08 engineering row identity or model binding differs")
    scene = value["scene"]
    verify_scene(scene, spec, ENGINEERING_ARMS, context, replay=replay)
    raw, self_vote = scene["A"], scene["Z"]
    stable_keys = (
        "actions",
        "state_hash",
        "terminal",
        "scores",
        "ranking_groups",
        "opponents_by_absolute_seat",
    )

    def without_vote_flag(trace: list[Document]) -> list[Document]:
        return [{key: item for key, item in row.items() if key != "used_ensemble"} for row in trace]

    if (
        any(raw[key] != self_vote[key] for key in stable_keys)
        or scene["first_differences"]["Z"] is not None
        or without_vote_flag(raw["focal_choices"]) != without_vote_flag(self_vote["focal_choices"])
        or any(not item["used_ensemble"] for item in self_vote["focal_choices"])
    ):
        raise ValueError("N08 raw s0M and separately executed three-s0M self-ensemble differ")
    mayor = [
        {
            "semantic_index": proof["semantic_index"],
            "public_hash": proof["public_hash"],
            "original_plan": proof["original_plan"],
            "actual_plan": proof["actual_plan"],
        }
        for proof in scene["Y"]["mayor_plans"]
        if proof["changed"]
    ]
    non_mayor = [
        {
            key: item[key]
            for key in ("category", "semantic_index", "original_action_id", "actual_action_id")
        }
        for item in scene["V"]["focal_choices"]
        if item["changed"] and item["category"] not in ("mayor", "storage")
    ]
    v_first = scene["first_differences"]["V"]
    return {
        "verified_self_equal": True,
        "complete_changed_mayor_plans": mayor,
        "full_vote_non_mayor_divergences": non_mayor,
        "V_first_difference": v_first,
    }


def qualification_coverage(inventory: list[Document]) -> Document:
    mayor = {
        (row["spec"]["seed"], row["spec"]["seat"], proof["semantic_index"])
        for row in inventory
        for proof in row["complete_changed_mayor_plans"]
    }
    non_mayor = sum(len(row["full_vote_non_mayor_divergences"]) for row in inventory)
    return {
        "verified_self_equal_games": len(inventory),
        "distinct_complete_changed_mayor_plans": len(mayor),
        "full_ensemble_non_mayor_divergences": non_mayor,
    }


def has_coverage(inventory: list[Document]) -> bool:
    coverage = qualification_coverage(inventory)
    return (
        coverage["distinct_complete_changed_mayor_plans"] >= 2
        and coverage["full_ensemble_non_mayor_divergences"] >= 1
    )


def engineering_inventory(context: Context, *, replay: bool) -> list[Document]:
    inventory = []
    for index in range(len(SEEDS)):
        for seat in range(4):
            for table in QUALIFICATION_ORDER:
                pair, receipts = engineering_paths(table, index, seat)
                if not all(path.is_file() for path in (*pair, *receipts)):
                    continue
                spec = schedule(table, index, seat, engineering=True)
                value, receipt = read_replicas(pair, receipts)
                inventory.append(
                    {
                        "spec": spec,
                        **engineering_evidence(value, spec, context, replay=replay),
                        "compressed_sha256": receipt["compressed_sha256"],
                        "decompressed_sha256": receipt["decompressed_sha256"],
                    }
                )
    return inventory


def verify_qualification(receipt: Document, context: Context, *, replay: bool) -> None:
    inventory = receipt["engineering_inventory"]
    if (
        any(receipt[key] != item for key, item in context.binding(engineering=True).items())
        or receipt["status"] != "PASS"
        or receipt["engineering_protocol"] != ENGINEERING_PROTOCOL
        or receipt["production_games"] != 0
        or receipt["engineering_games"] != len(inventory) * len(ENGINEERING_ARMS)
        or any(not row["verified_self_equal"] for row in inventory)
        or receipt["coverage"] != qualification_coverage(inventory)
        or not has_coverage(inventory)
    ):
        raise ValueError(
            "N08 requires real self-ensemble equality and changed Mayor/non-Mayor choices"
        )
    if replay and inventory != engineering_inventory(context, replay=True):
        raise ValueError("N08 engineering qualification inventory differs from mirrored raw games")


def qualify(seconds: float, max_cases: int, *, first: int, seat: int) -> None:
    primary, backup = paths(QUALIFICATION_PATH)
    if primary.is_file() or backup.is_file():
        source, target = (backup, primary) if backup.is_file() else (primary, backup)
        verify_qualification(read(source), load_context(production=False), replay=True)
        print(f"resumed {backup} SHA256={copy_verified(source, target)}", flush=True)
        return
    worker = Worker(seconds, production=False)
    inventory = engineering_inventory(worker.context, replay=False)
    seen = {(row["spec"]["table"], row["spec"]["index"], row["spec"]["seat"]) for row in inventory}
    completed = 0
    order = QUALIFICATION_ORDER
    for slot in range((first * 4 + seat) * len(order), len(SEEDS) * 4 * len(order)):
        if has_coverage(inventory) or completed >= max_cases:
            break
        worker.core.guard()
        case, table_index = divmod(slot, len(order))
        index, focal = divmod(case, 4)
        table = order[table_index]
        if (table, index, focal) in seen:
            continue
        pair, receipts = engineering_paths(table, index, focal)
        spec = schedule(table, index, focal, engineering=True)
        existing = next((file for file in reversed(pair) if file.is_file()), None)
        if existing is None:
            if any(file.is_file() for file in receipts):
                raise ValueError("N08 engineering integrity receipt has no recoverable quartet")
            scene = worker.play_scene(spec, ENGINEERING_ARMS)
            value = {**worker.context.binding(engineering=True), "spec": spec, "scene": scene}
            compressed = None
        else:
            compressed = io(existing).read_bytes()
            value, _ = n06.unpack(compressed)
        facts = engineering_evidence(value, spec, worker.context, replay=existing is not None)
        worker.core.guard()
        proof = write_replicas(pair, receipts, value, compressed=compressed)
        inventory.append(
            {
                "spec": spec,
                **facts,
                "compressed_sha256": proof["compressed_sha256"],
                "decompressed_sha256": proof["decompressed_sha256"],
            }
        )
        completed += 1
        print(
            f"engineering {table}/{index}/{focal} {qualification_coverage(inventory)}", flush=True
        )
    if not has_coverage(inventory):
        raise ValueError(f"N08 bounded qualification pending: {qualification_coverage(inventory)}")
    worker.core.guard()
    inventory = engineering_inventory(worker.context, replay=True)
    receipt = {
        **worker.context.binding(engineering=True),
        "status": "PASS",
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "engineering_inventory": inventory,
        "engineering_games": len(inventory) * len(ENGINEERING_ARMS),
        "production_games": 0,
        "coverage": qualification_coverage(inventory),
        "resources": worker.core.resources.check(),
    }
    verify_qualification(receipt, worker.context, replay=False)
    worker.core.guard()
    publish(backup, receipt)
    print(f"{backup} SHA256={copy_verified(backup, primary)}", flush=True)


def verify_block(
    block: Document,
    table: str,
    index: int,
    context: Context,
    *,
    replay: bool,
    supplement: bool = False,
) -> None:
    arms = ("H",) if supplement else ARMS
    if supplement and (context.incumbent is None or context.incumbent.selected == "A"):
        raise ValueError("N08 may only read supplement games for a separate confirmed incumbent")
    first = schedule(table, index, 0)
    if (
        any(block[key] != item for key, item in context.binding().items())
        or ("supplement_plan_sha256" in block) != supplement
        or block["domain"] != ("supplement" if supplement else "dev")
        or (block["table"], block["seed_index"], block["seed"]) != (table, index, first["seed"])
        or tuple(block["arms"]) != arms
        or len(block["scenes"]) != 4
        or block["input_sha256"] != n03.input_inventory()
    ):
        raise ValueError(
            "N08 block does not cover the complete registered arm/seat set and frozen inputs"
        )
    for seat, scene in enumerate(block["scenes"]):
        spec = schedule(table, index, seat)
        if supplement:
            context.incumbent.check_scope(spec)
        verify_scene(scene, spec, arms, context, replay=replay)


def read_block(
    table: str, index: int, *, replay: bool = True, context: Context | None = None
) -> Document:
    context = context if context is not None else load_context()
    block, _ = read_replicas(*slot_paths(table, index))
    verify_block(block, table, index, context, replay=replay)
    return block


def read_supplement_block(
    table: str, index: int, *, replay: bool = True, context: Context | None = None
) -> Document:
    context = context if context is not None else load_context(supplement=True)
    block, _ = read_replicas(*slot_paths(table, index, supplement=True))
    verify_block(block, table, index, context, replay=replay, supplement=True)
    return block


def play_range(
    table: str, first: int, last: int, seconds: float, *, supplement: bool = False
) -> None:
    worker = Worker(seconds, production=True, supplement=supplement)
    arms = ("H",) if supplement else ARMS
    for index in range(first, last + 1):
        worker.core.guard()
        pair, receipts = slot_paths(table, index, supplement=supplement)
        existing = next((file for file in reversed(pair) if file.is_file()), None)
        if existing is None:
            if any(file.is_file() for file in receipts):
                raise ValueError("N08 block integrity receipt has no recoverable compressed data")
            scenes = [worker.play_scene(schedule(table, index, seat), arms) for seat in range(4)]
            value = {
                **worker.context.binding(),
                "table": table,
                "seed_index": index,
                "seed": SEEDS[index],
                "domain": "supplement" if supplement else "dev",
                "arms": list(arms),
                "scenes": scenes,
                "input_sha256": worker.inputs,
                "resources": worker.core.resources.check(),
            }
            compressed = None
        else:
            compressed = io(existing).read_bytes()
            value, _ = n06.unpack(compressed)
        verify_block(
            value, table, index, worker.context, replay=existing is not None, supplement=supplement
        )
        worker.core.guard()
        receipt = write_replicas(pair, receipts, value, compressed=compressed)
        print(
            f"{pair[0]} SHA256={receipt['compressed_sha256']} scenes=4 games={4 * len(arms)}",
            flush=True,
        )


def status() -> Document:
    output = {}
    for domain in ("dev", "supplement"):
        outcomes: Counter[str] = Counter()
        for table in TABLES:
            for index in range(len(SEEDS)):
                pair, receipts = slot_paths(table, index, supplement=(domain == "supplement"))
                present = sum(file.is_file() for file in (*pair, *receipts))
                if present == 0:
                    outcomes["missing"] += 1
                elif present < 4:
                    outcomes["one_sided"] += 1
                else:
                    try:
                        read_replicas(pair, receipts)
                    except (KeyError, OSError, RuntimeError, ValueError):
                        outcomes["invalid"] += 1
                    else:
                        outcomes["paired"] += 1
        output[domain] = {
            key: outcomes[key] for key in ("paired", "missing", "one_sided", "invalid")
        }
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("plan", "status", "preflight", "qualify", "play-block", "supplement-block"),
    )
    parser.add_argument("--table", choices=tuple(TABLES))
    parser.add_argument("--seed-index", type=int, choices=range(len(SEEDS)), default=0)
    parser.add_argument("--last-index", type=int, choices=range(len(SEEDS)))
    parser.add_argument("--seat", type=int, choices=range(4), default=0)
    parser.add_argument("--max-cases", type=int, default=8)
    parser.add_argument("--unit-seconds", type=float, default=420)
    parser.add_argument(
        "--engineering", action="store_true", help="preflight qualification before N06 closure"
    )
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps(plan(), indent=2))
    elif args.command == "status":
        print(json.dumps(status(), indent=2))
    elif args.command == "preflight":
        _, inputs, context = preflight(production=not args.engineering)
        print(
            json.dumps(
                {
                    **context.binding(engineering=args.engineering),
                    "status": "PASS",
                    "input_sha256": inputs,
                },
                indent=2,
            )
        )
    else:
        if time.time() + args.unit_seconds + 10 >= WORK_CUTOFF:
            raise TimeoutError("the next N08 unit and exit allowance exceed the compute cutoff")
        if args.command == "qualify":
            if not 1 <= args.max_cases <= 32:
                parser.error("--max-cases must be between 1 and 32")
            qualify(args.unit_seconds, args.max_cases, first=args.seed_index, seat=args.seat)
        else:
            last = args.seed_index if args.last_index is None else args.last_index
            if args.table is None or last < args.seed_index:
                parser.error(
                    "a valid --table and ordered N08 seed range are required for each block"
                )
            play_range(
                args.table,
                args.seed_index,
                last,
                args.unit_seconds,
                supplement=(args.command == "supplement-block"),
            )


if __name__ == "__main__":
    main()
