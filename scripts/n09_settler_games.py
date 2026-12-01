"""Execute, mirror and independently replay paired N09 Settler games."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import sys
from collections import Counter
from dataclasses import dataclass, replace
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

import n03_builder_once as n03
import n05_role_economy_games as n05
import n06_role_router_games as n06
import n08_ensemble_games as n08
from n09_settler_policy import SETTLER_DECISION, select_settler_action, settler_root_sha256
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.rl.observation import observe

dev = n03.dev
CODEC = n08.CODEC
PROTOCOL = "pr-final-20261202-settler-capacity-n9"
ENGINEERING_PROTOCOL = f"{PROTOCOL}/engineering"
RUN_NAME = "FINAL_PROJECT_20261214_N09_SETTLER_CAPACITY"
ROOTS = (dev.PRIMARY / RUN_NAME, dev.BACKUP / RUN_NAME)
TABLES = dict(dev.ALL_TABLES)
ARMS = ("A", "P")
MEMBERS = n08.MEMBERS
MANIFEST_PATH = Path("evidence/execution-manifest.json")
ADMISSION_PATH = Path("evidence/production-admission.json")
QUALIFICATION_PATH = Path("evidence/qualification.json")
SEED_AUDIT_PATH = Path("evidence/n09-seed-audit.json")
POLICY_SOURCE = Path("scripts/n09_settler_policy.py")
Document = dict[str, Any]
Pair = tuple[Path, Path]


def seed_for(label: str) -> int:
    return int(hashlib.sha256(label.encode("ascii")).hexdigest()[:15], 16)


SEEDS = tuple(seed_for(f"{PROTOCOL}/{index}") for index in range(48))


def paths(relative: Path) -> Pair:
    return ROOTS[0] / relative, ROOTS[1] / relative


def schedule(table: str, index: int, seat: int, *, engineering: bool = False) -> Document:
    if table not in TABLES or index not in range(len(SEEDS)) or seat not in range(4):
        raise ValueError("N09 scenario is outside its registered table, seed index or seat")
    seed = seed_for(f"{ENGINEERING_PROTOCOL}/{table}/{index}") if engineering else SEEDS[index]
    if engineering and seed in SEEDS:
        raise ValueError("N09 engineering overlaps the formal DEV seed domain")
    return {
        "table": table,
        "index": index,
        "episode": index * 4 + seat,
        "seat": seat,
        "seed": seed,
        "opponents": list(TABLES[table]),
        "stream": ENGINEERING_PROTOCOL if engineering else PROTOCOL,
    }


def block_paths(table: str, index: int) -> Pair:
    schedule(table, index, 0)
    return paths(Path("dev") / table / f"seed{index:02d}.json.gz")


def block_receipt_paths(table: str, index: int) -> Pair:
    schedule(table, index, 0)
    return paths(Path("evidence/blocks/dev") / table / f"seed{index:02d}.json")


def engineering_paths(table: str, index: int, seat: int) -> tuple[Pair, Pair]:
    schedule(table, index, seat, engineering=True)
    name = f"seed{index:02d}_seat{seat}"
    return (
        paths(Path("evidence/engineering") / table / f"{name}.json.gz"),
        paths(Path("evidence/engineering_receipts") / table / f"{name}.json"),
    )


def sources() -> dict[str, str]:
    return {
        "runner_sha256_lf": n03.lf_sha(Path(__file__)),
        "settler_policy_sha256_lf": n03.lf_sha(ROOT / POLICY_SOURCE),
    }


def plan() -> Document:
    return {
        "protocol": PROTOCOL,
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "run_name": RUN_NAME,
        "roots": list(map(str, ROOTS)),
        "arms": list(ARMS),
        "tables": {key: list(value) for key, value in TABLES.items()},
        "seeds": list(SEEDS),
        "focal_seats": list(range(4)),
        "planned_blocks": len(TABLES) * len(SEEDS),
        "planned_pairs": len(TABLES) * len(SEEDS) * 4,
        "planned_games": len(TABLES) * len(SEEDS) * 4 * len(ARMS),
        "compute_cutoff": n03.COMPUTE_CUTOFF,
        "gzip_compresslevel": 2,
        "gzip_mtime": 0,
        **sources(),
    }


@dataclass(frozen=True)
class Context:
    execution: Document
    execution_manifest_sha256: str
    inputs: dict[str, str]
    selected_incumbent: str = "A"
    theta: tuple[float, ...] = ()
    qualification_sha256: str | None = None
    production_admission_sha256: str | None = None
    incumbent_selection_sha256: str | None = None

    @property
    def checkpoint_sha256(self) -> dict[str, str]:
        names = MEMBERS if self.selected_incumbent in ("Y", "V") else MEMBERS[:1]
        checkpoints = n08.checkpoint_sha256(self.inputs)
        return {name: checkpoints[name] for name in names}

    def binding(self, *, engineering: bool = False) -> Document:
        binding: Document = {
            "protocol": PROTOCOL,
            "source_commit": self.execution["source_commit"],
            "execution_manifest_sha256": self.execution_manifest_sha256,
            "selected_incumbent": self.selected_incumbent,
            "checkpoint_sha256": self.checkpoint_sha256,
            **sources(),
        }
        if not engineering:
            if not all(
                (
                    self.qualification_sha256,
                    self.production_admission_sha256,
                    self.incumbent_selection_sha256,
                )
            ):
                raise ValueError("N09 production lacks complete qualification and frozen H")
            binding.update(
                qualification_sha256=self.qualification_sha256,
                production_admission_sha256=self.production_admission_sha256,
                incumbent_selection_sha256=self.incumbent_selection_sha256,
            )
        return binding


def load_context(*, production: bool = True) -> Context:
    execution, execution_sha = n05.dual_read(paths(MANIFEST_PATH))
    if (
        execution["status"] != "PASS"
        or execution["protocol"] != PROTOCOL
        or tuple(Path(path) for path in execution["roots"]) != ROOTS
    ):
        raise ValueError("N09 execution identity differs")
    required = {Path(__file__).relative_to(ROOT).as_posix(), POLICY_SOURCE.as_posix()}
    if not required <= set(execution["sources"]):
        raise ValueError("N09 execution inventory omits source dependencies")
    for relative, registered in execution["sources"].items():
        file = within(ROOT, relative)
        expected = registered["sha256"] if isinstance(registered, dict) else registered
        if expected.lower() not in {sha(file), n03.lf_sha(file)}:
            raise ValueError(f"N09 frozen source differs: {relative}")
    audit = dev.paired_file(*paths(SEED_AUDIT_PATH), execution["seed_audit_sha256"])
    if read(audit)["status"] != "PASS":
        raise ValueError("N09 seed audit has not passed")
    inputs = n03.input_inventory()
    if (
        execution["checkpoint_sha256"] != n08.checkpoint_sha256(inputs)
        or execution["config_sha256"] != inputs[f"{dev.EXPERT_NAME}/inputs/ppo_config.json"]
        or execution["teacher"] is not False
        or execution["engine"] != "basic-4p-v2"
        or execution["action_schema"] != 3
        or execution["observation_schema"] != 2
        or tuple(execution["arms"]) != ARMS
    ):
        raise ValueError("N09 manifest changed frozen checkpoints, config or inference contracts")
    context = Context(execution, execution_sha, inputs)
    if not production:
        return context
    qualification, qual_sha = n05.dual_read(paths(QUALIFICATION_PATH))
    verify_qualification(qualification, context)
    admission, admission_sha = n05.dual_read(paths(ADMISSION_PATH))
    if (
        admission["status"] != "PASS"
        or admission["protocol"] != PROTOCOL
        or admission["source_commit"] != execution["source_commit"]
        or admission["execution_manifest_sha256"] != execution_sha
        or admission["qualification_sha256"] != qual_sha
    ):
        raise ValueError("N09 production admission identity differs")
    from n09_incumbent import load_frozen_incumbent

    selection, selection_sha = load_frozen_incumbent(admission["incumbent_selection_sha256"])
    selected = selection["selected_incumbent"]
    theta = selection["theta"]
    if (
        selected not in ("A", "M", "Y", "V")
        or selected != admission["selected_incumbent"]
        or (selected == "M") != (theta is not None)
    ):
        raise ValueError("N09 incumbent policy kind or coefficients differ")
    weights = tuple(float(Fraction(value)) for value in theta) if theta is not None else ()
    if selected == "M" and (len(weights) != 8 or any(abs(value) > 8 for value in weights)):
        raise ValueError("N09 incumbent M requires eight frozen bounded coefficients")
    return replace(
        context,
        selected_incumbent=selected,
        theta=weights,
        qualification_sha256=qual_sha,
        production_admission_sha256=admission_sha,
        incumbent_selection_sha256=selection_sha,
    )


def preflight(*, production: bool = False) -> tuple[str, dict[str, str], Context]:
    commit, inputs = n03.preflight()
    context = load_context(production=production)
    if context.execution["source_commit"] != commit or context.inputs != inputs:
        raise ValueError("N09 execution manifest differs from local source or model inputs")
    return commit, inputs, context


def replicated_receipt(value: Document, raw: bytes, compressed: bytes) -> Document:
    return {
        "protocol": PROTOCOL,
        "source_commit": value["source_commit"],
        "execution_manifest_sha256": value["execution_manifest_sha256"],
        "compressed_sha256": n06.data_hash(compressed),
        "decompressed_sha256": n06.data_hash(raw),
        "compressed_bytes": len(compressed),
        "decompressed_bytes": len(raw),
    }


def read_replicas(pair: Pair, receipts: Pair) -> tuple[Document, Document]:
    witness, _ = n05.dual_read(receipts)
    dev.paired_file(*pair, witness["compressed_sha256"])
    compressed = io(pair[1]).read_bytes()
    value, raw = n06.unpack(compressed)
    if value["protocol"] != PROTOCOL or witness != replicated_receipt(value, raw, compressed):
        raise ValueError("N09 paired compressed and canonical checksums disagree with receipt")
    return value, witness


def write_replicas(
    pair: Pair, receipts: Pair, value: Document, *, compressed: bytes | None = None
) -> Document:
    raw = encoded(value)
    if compressed is None:
        compressed = gzip.compress(raw, compresslevel=2, mtime=0)
    elif n06.unpack(compressed)[1] != raw:
        raise ValueError("N09 resumed block is outside its canonical raw bytes")
    witness = replicated_receipt(value, raw, compressed)
    for file in pair:
        if file.is_file() and sha(file) != witness["compressed_sha256"]:
            raise ValueError("N09 existing compressed replica conflicts with verified bytes")
    for file in receipts:
        if file.is_file() and read(file) != witness:
            raise ValueError("N09 existing receipt conflicts with verified data")
    publish_bytes(pair[1], compressed)
    if copy_verified(pair[1], pair[0]) != witness["compressed_sha256"]:
        raise ValueError("N09 compressed bytes changed during mirroring")
    publish(receipts[1], witness)
    copy_verified(receipts[1], receipts[0])
    return witness


def existing_replica(pair: Pair, receipts: Pair) -> bytes | None:
    found = next((path for path in reversed(pair) if path.is_file()), None)
    if found is None and any(path.is_file() for path in receipts):
        raise ValueError("N09 an existing sealed receipt lacks its compressed payload")
    return io(found).read_bytes() if found is not None else None


def ordinary_settler(decision: Any) -> bool:
    return decision.kind is SETTLER_DECISION


def logit_rows(values: Any, mask: tuple[bool, ...]) -> list[list[int | float]]:
    return [[i, float(values[i])] for i, legal in enumerate(mask) if legal]


def restore_logits(raw: Any, mask: tuple[bool, ...]) -> Any:
    import numpy as np

    legal = [index for index, allowed in enumerate(mask) if allowed]
    if list(pair[0] for pair in raw) != legal or any(not math.isfinite(pair[1]) for pair in raw):
        raise ValueError(
            "N09 replay requires the exact finite original legal score set in ID order"
        )
    values = np.zeros(len(mask), dtype=np.float32)
    values[legal] = [pair[1] for pair in raw]
    if logit_rows(values, mask) != raw:
        raise ValueError("N09 replay scores are not exactly the recorded FP32 values")
    return values


def raw_argmax(logits: Any, mask: tuple[bool, ...]) -> int:
    import torch

    from puerto_rico.rl.ppo import select_masked_action

    legal = torch.as_tensor(mask, dtype=torch.bool).unsqueeze(0)
    scores = torch.as_tensor(logits, dtype=torch.float32).unsqueeze(0)
    with torch.inference_mode():
        result, _, _ = select_masked_action(scores, legal, deterministic=True)
    return int(result[0].item())


def matched_choice(
    arm: str,
    state: Any,
    decision: Any,
    mask: tuple[bool, ...],
    prefix: list[Document],
    raw: Any,
    baseline: int,
    peers: dict[str, Any] | None,
) -> Document:
    visible = observe(state, decision.actor)
    advice = select_settler_action(visible, decision, mask, raw, original_action_id=baseline)
    actual = advice.actual_action_id if arm == "P" else baseline
    return {
        "semantic_index": len(prefix),
        "prefix_sha256": n03.digest(prefix),
        "public_hash": settler_root_sha256(visible, decision, mask),
        "baseline_action_id": baseline,
        "proposed_action_id": advice.actual_action_id,
        "actual_action_id": actual,
        "eligible": advice.eligible,
        "changed": actual != baseline,
        "reason": advice.reason,
        "original_legal_logits": logit_rows(raw, mask),
        "ensemble_peer_legal_logits": (
            {key: logit_rows(values, mask) for key, values in peers.items()}
            if peers is not None
            else None
        ),
        "evidence": advice.evidence,
    }


def verify_choice(
    event: Document, arm: str, state: Any, decision: Any, prefix: list[Document], context: Context
) -> None:
    from n08_ensemble_policy import select_ensemble_action

    mask = CODEC.legal_action_mask(state, decision)
    raw = restore_logits(event["original_legal_logits"], mask)
    baseline = raw_argmax(raw, mask)
    peers = None
    if context.selected_incumbent == "V":
        peer_rows = event["ensemble_peer_legal_logits"]
        if not isinstance(peer_rows, dict) or set(peer_rows) != set(MEMBERS[1:]):
            raise ValueError("N09 Settler replay lacks the selected V member scores")
        peers = {name: restore_logits(peer_rows[name], mask) for name in MEMBERS[1:]}
        baseline = select_ensemble_action(
            "V",
            decision,
            mask,
            focal_seat=decision.actor,
            original_action_id=baseline,
            member_logits={"s0M": raw, **peers},
        ).actual_action_id
    expected = matched_choice(arm, state, decision, mask, prefix, raw, baseline, peers)
    if event != expected:
        raise ValueError("N09 ordinary Settler decision does not replay at the same public root")


def policy_identity(context: Context) -> Document:
    return {
        **n03.n02.identity(n03.POLICY),
        "selected_incumbent": context.selected_incumbent,
        "incumbent_selection_sha256": context.incumbent_selection_sha256,
        "checkpoint_sha256_by_member": context.checkpoint_sha256,
    }


def settler_counts(entries: list[Document]) -> dict[str, int]:
    return {
        "opportunities": len(entries),
        "eligible": sum(row["eligible"] for row in entries),
        "changes": sum(row["changed"] for row in entries),
    }


def labels(scene: Document) -> Document:
    seat = str(scene["seat"])
    return {
        "ranks": {arm: scene[arm]["terminal"]["rank"] for arm in ARMS},
        "split_wins": {arm: scene[arm]["terminal"]["win_credit"] for arm in ARMS},
        "vp": {arm: scene[arm]["scores"][seat] for arm in ARMS},
        "settler_counts": {arm: scene[arm]["settler_counts"] for arm in ARMS},
    }


def first_difference(scene: Document) -> Document | None:
    base, alternate = scene["A"], scene["P"]
    a, p = base["actions"], alternate["actions"]
    for index, (left, right) in enumerate(zip(a, p, strict=False)):
        if left == right:
            continue
        prefix = n03.digest(a[:index])
        old = next((v for v in base["settler_choices"] if v["semantic_index"] == index), None)
        new = next((v for v in alternate["settler_choices"] if v["semantic_index"] == index), None)
        shared = (
            "prefix_sha256",
            "public_hash",
            "baseline_action_id",
            "original_legal_logits",
            "ensemble_peer_legal_logits",
            "proposed_action_id",
            "reason",
            "evidence",
        )
        if (
            old is None
            or new is None
            or any(old[key] != new[key] for key in shared)
            or old["prefix_sha256"] != prefix
            or old["changed"] is not False
            or new["changed"] is not True
            or old["eligible"] is not True
            or new["eligible"] is not True
            or CODEC.encode(action_from_dict(left)) != old["actual_action_id"]
            or CODEC.encode(action_from_dict(right)) != new["actual_action_id"]
        ):
            raise ValueError("N09 first divergence is not the authorized matched Settler choice")
        return {
            "semantic_index": index,
            "prefix_sha256": prefix,
            "public_hash": old["public_hash"],
            "original_action": left,
            "alternative_action": right,
        }
    if len(a) != len(p) or any(
        base[key] != alternate[key]
        for key in ("state_hash", "terminal", "scores", "ranking_groups")
    ):
        raise ValueError("N09 identical trajectories have different terminal receipts")
    return None


def verify_game(
    game: Document, spec: Document, arm: str, context: Context, *, replay: bool
) -> None:
    seat = spec["seat"]
    if (
        game["spec"] != spec
        or game["protocol"] != spec["stream"]
        or game["arm"] != arm
        or game["teacher"] is not False
        or game["policy"] != policy_identity(context)
        or game["source_commit"] != context.execution["source_commit"]
        or game["ruleset"] != "basic-4p-v2"
        or game["engine_version"] != "0.1.0"
        or game["action_schema"] != 3
        or game["observation_schema"] != 2
        or game["expert_manifest_sha256"] != dev.EXPERT_MANIFEST
        or game["opponents_by_absolute_seat"] != n03.opponent_bindings(spec)
        or game["replay_verified"] is not True
        or game["settler_counts"] != settler_counts(game["settler_choices"])
    ):
        raise ValueError("N09 game changed source, seed, policy, rules or relative opponent RNG")
    if not replay:
        return
    state = new_game(seed=spec["seed"])
    choices = iter(game["settler_choices"])
    for index, serialized in enumerate(game["actions"]):
        decision = state.pending_decision
        action = action_from_dict(serialized)
        if decision is not None and decision.actor == seat and ordinary_settler(decision):
            item = next(choices, None)
            if item is None or item["semantic_index"] != index:
                raise ValueError("N09 omitted a focal ordinary Settler choice in its replay ledger")
            verify_choice(item, arm, state, decision, game["actions"][:index], context)
            if CODEC.encode(action) != item["actual_action_id"]:
                raise ValueError(
                    "N09 focal Settler action does not match the logged legal decision"
                )
        apply_action(state, action)
    if (
        not state.game_over
        or next(choices, None) is not None
        or state_hash(state) != game["state_hash"]
        or {str(key): value for key, value in state.final_scores.items()} != game["scores"]
        or state.ranking_groups != game["ranking_groups"]
        or dev.terminal_data(state, seat) != game["terminal"]
    ):
        raise ValueError("N09 replay does not reproduce the complete stored trace and terminal")


def verify_scene(scene: Document, spec: Document, context: Context, *, replay: bool) -> None:
    if (
        scene["seat"] != spec["seat"]
        or scene["labels"] != labels(scene)
        or scene["first_differences"] != {"P": first_difference(scene)}
    ):
        raise ValueError("N09 paired labels or first-divergence receipt differs")
    for arm in ARMS:
        verify_game(scene[arm], spec, arm, context, replay=replay)


class Worker:
    """The sole focal scorer uses frozen H, with P intervening at Settler only."""

    def __init__(self, seconds: float, *, production: bool) -> None:
        from puerto_rico.bots.expert_pool.policies import FrozenExpert

        self.core = n03.Worker(seconds)
        self.context = load_context(production=production)
        if (
            self.core.commit != self.context.execution["source_commit"]
            or self.core.inputs != self.context.inputs
        ):
            raise ValueError("N09 worker source or model inputs differ from the executed manifest")
        self.models = {"s0M": self.core.model}
        if self.context.selected_incumbent in ("Y", "V"):
            self.models.update(
                {name: FrozenExpert(self.core.assets, name).policy for name in MEMBERS[1:]}
            )
        self.core.guard()

    def incumbent_choice(
        self, env: Any, decision: Any, mask: tuple[bool, ...], *, settler: bool
    ) -> tuple[int, Any, dict[str, Any] | None]:
        import torch

        from n07_public_policy import INTERVENTION_DECISIONS, select_public_action
        from n08_ensemble_policy import select_ensemble_action, uses_ensemble
        from puerto_rico.rl.ppo import encode_policy_observation, select_masked_action

        chosen = self.context.selected_incumbent
        seat = decision.actor
        vote = chosen in ("Y", "V") and uses_ensemble(chosen, decision, focal_seat=seat)
        theta = chosen == "M" and decision.kind in INTERVENTION_DECISIONS
        observation = env.observe(seat)
        if not (settler or vote or theta):
            return self.core.model.act(observation, decision, mask), None, None

        names = MEMBERS if vote else MEMBERS[:1]
        tensor = torch.as_tensor(
            encode_policy_observation(observation), dtype=torch.float32, device="cpu"
        ).unsqueeze(0)
        legal = torch.as_tensor(mask, dtype=torch.bool, device="cpu").unsqueeze(0)
        with torch.inference_mode():
            logits = {name: self.models[name].model(tensor)[0] for name in names}
            if any(
                value.dtype != torch.float32
                or value.device.type != "cpu"
                or value.shape != legal.shape
                for value in logits.values()
            ):
                raise ValueError("N09 incumbent did not emit original scalar CPU FP32 logits")
            selected, _, _ = select_masked_action(logits["s0M"], legal, deterministic=True)
            raw_action = int(selected[0].item())
            scores = {name: value[0].numpy() for name, value in logits.items()}
        raw = scores["s0M"]
        if vote:
            chosen_action = select_ensemble_action(
                chosen,
                decision,
                mask,
                focal_seat=seat,
                original_action_id=raw_action,
                member_logits=scores,
            ).actual_action_id
            return chosen_action, raw, {name: scores[name] for name in MEMBERS[1:]}
        if theta:
            chosen_action = select_public_action(
                env.observe_structured(seat),
                decision,
                mask,
                raw,
                self.context.theta,
                original_action_id=raw_action,
            ).actual_action_id
            return chosen_action, raw, None
        return raw_action, raw, None

    def play_arm(self, spec: Document, arm: str) -> Document:
        from puerto_rico.rl.expert_pool_storage_v2 import Lane, seed

        guard = self.core.guard

        class BoundedLane(Lane):
            def step(self, action: int) -> None:
                if self.micro_actions % 32 == 0:
                    guard()
                mask = self.env.action_mask()
                if action not in range(len(mask)) or not mask[action]:
                    raise ValueError("N09 runtime selected an illegal action")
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
                raise ValueError("N09 frozen Evolver RNG and per-seat binding differ")
        lane = BoundedLane(self.core.assets, spec)
        env = lane.env
        choices = []
        while not env.done:
            state = env.state
            if (
                state is None
                or state.pending_decision is None
                or state.pending_decision.actor != seat
            ):
                raise ValueError("N09 focal policy reached another actor or missing decision")
            decision = state.pending_decision
            mask = env.action_mask(seat)
            settler = ordinary_settler(decision)
            action, raw, peers = self.incumbent_choice(env, decision, mask, settler=settler)
            if settler:
                entry = matched_choice(arm, state, decision, mask, lane.actions, raw, action, peers)
                choices.append(entry)
                action = entry["actual_action_id"]
            lane.transition(action)
        if env.state is None:
            raise ValueError("N09 missing naturally terminal state")
        result = lane.result()
        result["scores"] = {str(key): value for key, value in result["scores"].items()}
        result.update(
            arm=arm,
            teacher=False,
            protocol=spec["stream"],
            source_commit=self.core.commit,
            policy=policy_identity(self.context),
            ruleset=env.ruleset_version,
            engine_version=env.state.config.engine_version,
            action_schema=env.action_schema_version,
            observation_schema=env.observation_schema_version,
            opponents_by_absolute_seat=opponents,
            expert_manifest_sha256=dev.EXPERT_MANIFEST,
            terminal=dev.terminal_data(env.state, seat),
            settler_choices=choices,
            settler_counts=settler_counts(choices),
        )
        return result

    def play_scene(self, spec: Document) -> Document:
        scene = {"seat": spec["seat"], **{arm: self.play_arm(spec, arm) for arm in ARMS}}
        scene["first_differences"] = {"P": first_difference(scene)}
        scene["labels"] = labels(scene)
        verify_scene(scene, spec, self.context, replay=True)
        return scene


def verify_block(
    block: Document, table: str, index: int, context: Context, *, replay: bool
) -> None:
    spec = schedule(table, index, 0)
    if (
        any(block[key] != value for key, value in context.binding().items())
        or (block["table"], block["seed_index"], block["seed"]) != (table, index, spec["seed"])
        or tuple(block["arms"]) != ARMS
        or len(block["scenes"]) != 4
        or block["input_sha256"] != context.inputs
    ):
        raise ValueError("N09 block is outside the frozen DEV study or lacks four seats")
    for seat, scene in enumerate(block["scenes"]):
        verify_scene(scene, schedule(table, index, seat), context, replay=replay)


def read_block(
    table: str, index: int, *, replay: bool = True, context: Context | None = None
) -> Document:
    ctx = context if context is not None else load_context()
    block, _ = read_replicas(block_paths(table, index), block_receipt_paths(table, index))
    verify_block(block, table, index, ctx, replay=replay)
    return block


def verify_engineering(value: Document, spec: Document, context: Context, *, replay: bool) -> None:
    if (
        any(value[key] != item for key, item in context.binding(engineering=True).items())
        or value["spec"] != spec
        or context.selected_incumbent != "A"
        or value["input_sha256"] != context.inputs
    ):
        raise ValueError("N09 engineering pair does not use the separate raw s0M fixture")
    verify_scene(value["scene"], spec, context, replay=replay)


def verify_qualification(value: Document, context: Context, *, replay: bool = False) -> None:
    expected = context.binding(engineering=True)
    if (
        value["status"] != "PASS"
        or any(value[key] != item for key, item in expected.items())
        or value["engineering_protocol"] != ENGINEERING_PROTOCOL
        or value["real_pairs"] != len(value["cases"])
        or value["real_games"] != 2 * value["real_pairs"]
        or value["real_pairs"] < 1
        or value["seed_provenance"] != "separate table-index engineering domain"
    ):
        raise ValueError("N09 engineering receipt is outside the frozen source or seed domain")
    keys = set()
    changed = 0
    for item in value["cases"]:
        key = (item["table"], item["seed_index"], item["seat"])
        spec = schedule(*key, engineering=True)
        if key in keys or item["seed"] != spec["seed"]:
            raise ValueError("N09 engineering receipt duplicates or changes a registered case")
        keys.add(key)
        data, receipt = read_replicas(*engineering_paths(*key))
        verify_engineering(data, spec, context, replay=replay)
        divergence = data["scene"]["first_differences"]["P"]
        if (
            item["compressed_sha256"] != receipt["compressed_sha256"]
            or item["first_difference"] != divergence
        ):
            raise ValueError("N09 engineering receipt differs from its mirrored evidence")
        changed += divergence is not None
    if changed < 1 or changed != value["changed_pairs"]:
        raise ValueError("N09 needs at least one real paired first Settler divergence")


def qualify(table: str, first: int, seat: int, max_cases: int, seconds: float) -> None:
    worker = Worker(seconds, production=False)
    cases = []
    for index in range(first, first + max_cases):
        worker.core.guard()
        spec = schedule(table, index, seat, engineering=True)
        files, receipts = engineering_paths(table, index, seat)
        compressed = existing_replica(files, receipts)
        if compressed is None:
            item = {
                **worker.context.binding(engineering=True),
                "spec": spec,
                "scene": worker.play_scene(spec),
                "input_sha256": worker.core.inputs,
            }
        else:
            item, _ = n06.unpack(compressed)
        verify_engineering(item, spec, worker.context, replay=compressed is not None)
        worker.core.guard()
        receipt = write_replicas(files, receipts, item, compressed=compressed)
        divergence = item["scene"]["first_differences"]["P"]
        cases.append(
            {
                "table": table,
                "seed_index": index,
                "seat": seat,
                "seed": spec["seed"],
                "compressed_sha256": receipt["compressed_sha256"],
                "first_difference": divergence,
            }
        )
        print(
            f"N09 engineering {table}/{index}/{seat}, changed={divergence is not None}", flush=True
        )
        if divergence is not None:
            break
    result = {
        **worker.context.binding(engineering=True),
        "schema": 1,
        "status": "PASS",
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "seed_provenance": "separate table-index engineering domain",
        "real_games": len(cases) * 2,
        "real_pairs": len(cases),
        "changed_pairs": sum(row["first_difference"] is not None for row in cases),
        "cases": cases,
    }
    verify_qualification(result, worker.context, replay=True)
    worker.core.guard()
    primary, backup = paths(QUALIFICATION_PATH)
    publish(primary, result)
    fingerprint = copy_verified(primary, backup)
    print(f"{primary} SHA256={fingerprint} real_games={result['real_games']}", flush=True)


def play_range(table: str, first: int, last: int, seconds: float) -> None:
    worker = Worker(seconds, production=True)
    for index in range(first, last + 1):
        worker.core.guard()
        files, receipts = block_paths(table, index), block_receipt_paths(table, index)
        compressed = existing_replica(files, receipts)
        if compressed is None:
            block = {
                **worker.context.binding(),
                "table": table,
                "seed_index": index,
                "seed": SEEDS[index],
                "arms": list(ARMS),
                "scenes": [worker.play_scene(schedule(table, index, seat)) for seat in range(4)],
                "input_sha256": worker.core.inputs,
                "resources": worker.core.resources.check(),
            }
        else:
            block, _ = n06.unpack(compressed)
        verify_block(block, table, index, worker.context, replay=compressed is not None)
        worker.core.guard()
        receipt = write_replicas(files, receipts, block, compressed=compressed)
        print(f"{files[0]} SHA256={receipt['compressed_sha256']} pairs=4 games=8", flush=True)


def status() -> Document:
    totals: Counter[str] = Counter()
    for table in TABLES:
        for index in range(len(SEEDS)):
            pair, receipts = block_paths(table, index), block_receipt_paths(table, index)
            present = sum(file.is_file() for file in (*pair, *receipts))
            if present == 0:
                totals["missing"] += 1
            elif present < 4:
                totals["one_sided"] += 1
            else:
                try:
                    read_replicas(pair, receipts)
                except (KeyError, OSError, RuntimeError, ValueError):
                    totals["invalid"] += 1
                else:
                    totals["paired"] += 1
    return {"dev": {name: totals[name] for name in ("paired", "missing", "one_sided", "invalid")}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "preflight", "qualify", "status", "play-block"))
    parser.add_argument("--production", action="store_true")
    parser.add_argument("--table", choices=tuple(TABLES), default="T_X")
    parser.add_argument("--seed-index", "--first", type=int, default=0)
    parser.add_argument("--last-index", type=int)
    parser.add_argument("--seat", type=int, choices=range(4), default=0)
    parser.add_argument("--max-cases", type=int, default=5)
    parser.add_argument("--unit-seconds", "--seconds", type=float, default=300)
    args = parser.parse_args()
    first, last = (
        args.seed_index,
        args.last_index if args.last_index is not None else args.seed_index,
    )
    if not (0 <= first <= last < len(SEEDS) and 0 < args.unit_seconds <= 900):
        parser.error("invalid bounded N09 seed range or unit duration")
    if args.command == "plan":
        print(json.dumps(plan(), indent=2))
    elif args.command == "status":
        print(json.dumps(status(), indent=2))
    elif args.command == "preflight":
        commit, inputs, context = preflight(production=args.production)
        print(
            json.dumps(
                {
                    **context.binding(engineering=not args.production),
                    "status": "PASS",
                    "source_commit": commit,
                    "input_sha256": inputs,
                },
                indent=2,
            )
        )
    elif args.command == "qualify":
        if not 1 <= args.max_cases <= len(SEEDS) - first:
            parser.error("qualification must remain inside the registered seed matrix")
        qualify(args.table, first, args.seat, args.max_cases, args.unit_seconds)
    elif args.command == "play-block":
        play_range(args.table, first, last, args.unit_seconds)


if __name__ == "__main__":
    main()
