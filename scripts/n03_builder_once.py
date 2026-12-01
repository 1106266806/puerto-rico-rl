"""Paired N03 Builder single-intervention games and semantic audit."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "src")]

from experiment_ops.core import Deadline, copy_verified, encoded, publish, read, sha, within

import final_night01_dev as dev
import n02_s0m_replication as n02
from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.enums import DecisionKind
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import observe

PROTOCOL = "pr-final-20261202-build-once-n3"
ENGINEERING_PROTOCOL = f"{PROTOCOL}/engineering"
RUN_NAME = "FINAL_PROJECT_20261214_N03_BUILDER_ONCE"
PRIMARY, BACKUP = dev.PRIMARY / RUN_NAME, dev.BACKUP / RUN_NAME
ROOTS = (PRIMARY, BACKUP)
COMPUTE_CUTOFF = "2026-12-02T07:30:00+08:00"
WORK_CUTOFF = datetime.fromisoformat(COMPUTE_CUTOFF).timestamp()
TABLES = dict(dev.ALL_TABLES)
ARMS = ("A", "B")
POLICY = "s0M"
GATE_PATH = Path(__file__).with_name("n03_builder_gate.py")
E6_FAMILY = "49c1d90599afa6ae6c953d5d2f253333b66693ad12e072ba7906b68e55066e2b"
SEEDS = tuple(
    int(hashlib.sha256(f"{PROTOCOL}/{i}".encode("ascii")).hexdigest()[:15], 16) for i in range(48)
)


def digest(value: Any) -> str:
    return hashlib.sha256(encoded(value)).hexdigest()


def lf_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def sources() -> dict[str, str]:
    return {"runner_sha256_lf": lf_sha(Path(__file__)), "gate_sha256_lf": lf_sha(GATE_PATH)}


def plan() -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "run_name": RUN_NAME,
        "engineering_protocol": ENGINEERING_PROTOCOL,
        "tables": {table: list(opp) for table, opp in TABLES.items()},
        "seeds": list(SEEDS),
        "seats": [0, 1, 2, 3],
        "arms": list(ARMS),
        "policy": n02.identity(POLICY),
        "planned_blocks": len(TABLES) * len(SEEDS),
        "planned_pairs": len(TABLES) * len(SEEDS) * 4,
        "planned_games": len(TABLES) * len(SEEDS) * 8,
        "roots": [str(root) for root in ROOTS],
        "compute_cutoff": COMPUTE_CUTOFF,
        "engine_source_commit": n02.FROZEN_ENGINE_SOURCE,
        "input_sha256": input_inventory(),
        **sources(),
    }


def schedule(table: str, index: int, seat: int, *, engineering: bool = False) -> dict[str, Any]:
    if table not in TABLES or index not in range(len(SEEDS)) or seat not in range(4):
        raise ValueError("unregistered N03 table, seed index or seat")
    seed = SEEDS[index]
    if engineering:
        raw = f"{ENGINEERING_PROTOCOL}/{table}/{index}".encode("ascii")
        seed = int(hashlib.sha256(raw).hexdigest()[:15], 16)
        if seed in {*SEEDS, *n02.SEEDS, *dev.SEEDS}:
            raise ValueError("engineering seed collides with a registered DEV game")
    return {
        "table": table,
        "index": index,
        "episode": index * 4 + seat,
        "seat": seat,
        "opponents": list(TABLES[table]),
        "seed": seed,
        "stream": ENGINEERING_PROTOCOL if engineering else PROTOCOL,
    }


def opponent_bindings(spec: dict[str, Any]) -> list[dict[str, Any]]:
    # Frozen P2 vendor RNG's low 24 bits, reproduced without importing Torch for readback.
    result = []
    for offset, policy in enumerate(spec["opponents"], 1):
        seat = (spec["seat"] + offset) % 4
        parts = ["P2_01", 9200000, "opponent", spec["stream"], spec["table"], spec["episode"], seat]
        raw = json.dumps(parts, separators=(",", ":")).encode()
        rng = int.from_bytes(hashlib.sha256(raw).digest()[:4], "big") % 2**24
        result.append(
            {"seat": seat, "id": policy, "rng_seed": rng if policy.startswith("E") else None}
        )
    return result


def block_paths(table: str, index: int) -> tuple[Path, Path]:
    schedule(table, index, 0)
    relative = Path("dev") / table / f"seed{index:02d}.json"
    return PRIMARY / relative, BACKUP / relative


def qualification_paths() -> tuple[Path, Path]:
    relative = Path("evidence/qualification.json")
    return PRIMARY / relative, BACKUP / relative


def pair_labels(a: dict[str, Any], b: dict[str, Any]) -> dict[str, int | float]:
    av, bv = a["terminal"], b["terminal"]
    seat = a["spec"]["seat"]
    return {
        "rank_A": av["rank"],
        "rank_B": bv["rank"],
        "rank_improvement": av["rank"] - bv["rank"],
        "split_win_A": av["win_credit"],
        "split_win_B": bv["win_credit"],
        "split_win_change": bv["win_credit"] - av["win_credit"],
        "vp_A": a["scores"][str(seat)],
        "vp_B": b["scores"][str(seat)],
        "vp_change": b["scores"][str(seat)] - a["scores"][str(seat)],
    }


def first_difference(
    a: list[dict[str, Any]], b: list[dict[str, Any]], root: dict[str, Any] | None
) -> dict[str, Any] | None:
    for index, (left, right) in enumerate(zip(a, b, strict=False)):
        if left == right:
            continue
        prefix = digest(a[:index])
        if root is None or (root["semantic_index"], root["prefix_sha256"]) != (index, prefix):
            raise ValueError("first semantic difference is not the matched Builder intervention")
        return {
            "semantic_index": index,
            "prefix_sha256": prefix,
            "public_hash": root["public_hash"],
            "A": left,
            "B": right,
        }
    if len(a) != len(b) or root is not None:
        raise ValueError("semantic traces end unequally or qualified without a changed action")
    return None


def verify_game(
    record: dict[str, Any],
    spec: dict[str, Any],
    arm: str,
    root: dict[str, Any] | None,
    *,
    replay: bool,
) -> None:
    seat = spec["seat"]
    if (
        record["spec"] != spec
        or record["protocol"] != spec["stream"]
        or record["arm"] != arm
        or record["policy"] != n02.identity(POLICY)
        or record["teacher"] is not False
        or record["expert_manifest_sha256"] != dev.EXPERT_MANIFEST
        or record["engine_version"] != "0.1.0"
        or record["ruleset"] != "basic-4p-v2"
        or record["action_schema"] != 3
        or record["observation_schema"] != 2
        or record["opponents_by_absolute_seat"] != opponent_bindings(spec)
        or record["replay_verified"] is not True
        or record["interventions_applied"] != int(arm == "B" and root is not None)
    ):
        raise ValueError("N03 game identity, RNG, action contract or intervention count differs")
    if not replay:
        return

    from n03_builder_gate import public_root_sha256, root_features

    state = new_game(seed=spec["seed"])
    codec = ActionCodec()
    opportunities = 0
    for index, serialized in enumerate(record["actions"]):
        action = action_from_dict(serialized)
        decision = state.pending_decision
        at_root = root is not None and index == root["semantic_index"]
        if (
            decision is not None
            and decision.actor == seat
            and decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS
        ):
            opportunities += 1
        elif at_root:
            raise ValueError("N03 recorded trigger is not a focal Builder decision")
        if at_root:
            assert root is not None and decision is not None
            observation = observe(state, seat)
            mask = codec.legal_action_mask(state, decision)
            original = root["original_action_id"]
            alternative = root["alternative_action_id"]
            if (
                root["builder_opportunity"] != opportunities
                or public_root_sha256(observation, mask) != root["public_hash"]
                or root_features(observation, decision, mask, original, alternative)
                != root["features"]
                or codec.encode(action) != (original if arm == "A" else alternative)
                or original == alternative
                or original not in root["masked_action_ids"]
                or alternative in root["masked_action_ids"]
                or not all(
                    0 <= i < len(mask) and mask[i]
                    for i in (original, alternative, *root["masked_action_ids"])
                )
            ):
                raise ValueError(
                    "replayed public root, legal alternatives or chosen actions differ"
                )
        apply_action(state, action)
    if (
        not state.game_over
        or state.config.engine_version != record["engine_version"]
        or state.config.ruleset_version != record["ruleset"]
        or state_hash(state) != record["state_hash"]
        or {str(k): v for k, v in state.final_scores.items()} != record["scores"]
        or state.ranking_groups != record["ranking_groups"]
        or dev.terminal_data(state, seat) != record["terminal"]
        or opportunities != record["builder_opportunities"]
    ):
        raise ValueError("replayed N03 terminal state, scores or opportunity count differs")


def verify_pair(pair: dict[str, Any], spec: dict[str, Any], *, replay: bool) -> None:
    intervention = pair["intervention"]
    root = intervention["root"]
    a, b = pair["A"], pair["B"]
    if (
        pair["seat"] != spec["seat"]
        or intervention["triggered"] is not (root is not None)
        or a["source_commit"] != b["source_commit"]
        or pair["first_difference"] != first_difference(a["actions"], b["actions"], root)
        or pair["labels"] != pair_labels(a, b)
    ):
        raise ValueError("N03 paired prefix, source or terminal labels differ")
    if root is None and any(
        a[k] != b[k] for k in ("state_hash", "scores", "ranking_groups", "terminal")
    ):
        raise ValueError("untriggered N03 pair has different terminal states")
    for arm in ARMS:
        verify_game(pair[arm], spec, arm, root, replay=replay)


def verify_block(block: dict[str, Any], table: str, index: int, *, replay: bool) -> None:
    if (
        (block["protocol"], block["table"], block["seed_index"], block["seed"])
        != (PROTOCOL, table, index, SEEDS[index])
        or any(block[k] != value for k, value in sources().items())
        or block["input_sha256"] != input_inventory()
        or len(block["pairs"]) != 4
    ):
        raise ValueError("N03 paired block is incomplete or has a different identity")
    for seat, pair in enumerate(block["pairs"]):
        if pair["A"]["source_commit"] != block["source_commit"]:
            raise ValueError("N03 pair source differs from its block")
        verify_pair(pair, schedule(table, index, seat), replay=replay)


def read_block(table: str, index: int, *, replay: bool = True) -> dict[str, Any]:
    primary, backup = block_paths(table, index)
    block = read(dev.paired_file(primary, backup, sha(primary)))
    verify_block(block, table, index, replay=replay)
    return block


def status() -> dict[str, Any]:
    result = {}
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
                read_block(table, index, replay=False)
            except (KeyError, OSError, RuntimeError, ValueError):
                slots["invalid"].append(index)
            else:
                slots["paired"].append(index)
        result[table] = {
            "counts": {key: len(value) for key, value in slots.items()},
            "indices": slots,
        }
    return result


def input_inventory() -> dict[str, str]:
    # Reuse the exact N02 input closure, with the additional E6 identity/admission check.
    inputs = n02.input_inventory()
    relative = Path(dev.EXPERT_NAME) / "control/expert_manifest.json"
    manifest = read(dev.BACKUP / relative)
    profile = next(item for item in manifest["profiles"] if item["policy_id"] == "E6")
    admission = read(dev.BACKUP / dev.EXPERT_NAME / "control/pool_admission.json")
    if (profile["family_id"], profile["row"], profile["split"]) != (
        E6_FAMILY,
        6,
        "train",
    ) or "E6" not in admission["training_candidates"]:
        raise ValueError("N03 E6 identity or admission differs")
    return inputs


def preflight() -> tuple[str, dict[str, str]]:
    dev.verify_disk_space()
    commit = n02.committed_source()
    files = [path.relative_to(ROOT).as_posix() for path in (Path(__file__), GATE_PATH)]
    for relative in files:
        subprocess.run(
            ["git", "cat-file", "-e", f"{commit}:{relative}"], cwd=ROOT, check=True, timeout=30
        )
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--", *files], cwd=ROOT, text=True, timeout=30
    )
    if dirty.strip():
        raise ValueError("N03 runner or gate differs from the local commit")
    inputs = input_inventory()
    for relative, expected in inputs.items():
        dev.paired_file(within(dev.PRIMARY, relative), within(dev.BACKUP, relative), expected)
    return commit, inputs


class Worker:
    """One bounded, scalar CPU worker for both arms and each durable block."""

    def __init__(self, seconds: float) -> None:
        from puerto_rico.bots.expert_pool.policies import FrozenExpert
        from puerto_rico.rl.expert_pool_credit_train import Resources

        self.lease = Deadline(WORK_CUTOFF, seconds)
        self.resources = Resources("cpu")
        self.guard()
        self.commit, self.inputs = preflight()
        self.assets = dev.BACKUP / dev.EXPERT_NAME
        self.model = FrozenExpert(self.assets, POLICY).policy
        self.guard()

    def guard(self) -> None:
        self.lease.check()
        self.resources.check()
        dev.verify_disk_space()

    def play_arm(
        self, spec: dict[str, Any], arm: str
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        import torch

        from n03_builder_gate import public_root_sha256, root_features, select_builder_action
        from puerto_rico.rl.expert_pool_storage_v2 import Lane, seed
        from puerto_rico.rl.ppo import encode_policy_observation, select_masked_action

        guard = self.guard

        class BoundedLane(Lane):
            def step(self, action: int) -> None:
                if self.micro_actions % 32 == 0:
                    guard()
                mask = self.env.action_mask()
                if action not in range(len(mask)) or not mask[action]:
                    raise ValueError("illegal N03 action")
                super().step(action)

        self.guard()
        seat = spec["seat"]
        opponents = opponent_bindings(spec)
        for item in opponents:
            expected = (
                seed("opponent", spec["stream"], spec["table"], spec["episode"], item["seat"])
                % 2**24
            )
            if item["id"].startswith("E") and item["rng_seed"] != expected:
                raise ValueError("N03 auditor and frozen Lane RNG disagree")
        lane = BoundedLane(self.assets, spec)
        env = lane.env
        root: dict[str, Any] | None = None
        opportunities = 0
        while not env.done:
            assert env.state is not None and env.state.pending_decision is not None
            decision = env.state.pending_decision
            mask = env.action_mask(seat)
            observation = env.observe(seat)
            builder = decision.kind is DecisionKind.CHOOSE_BUILDING_OR_PASS
            opportunities += int(builder)
            if decision.actor != seat:
                raise ValueError("N03 focal decision belongs to a different seat")
            if not builder or root is not None:
                action = self.model.act(observation, decision, mask)
            else:
                # Use the exact scalar masked-categorical argmax for the original action.
                tensor = torch.as_tensor(
                    encode_policy_observation(observation), dtype=torch.float32
                ).unsqueeze(0)
                legal = torch.as_tensor(mask, dtype=torch.bool).unsqueeze(0)
                with torch.inference_mode():
                    logits, _ = self.model.model(tensor)
                    selected, _, _ = select_masked_action(logits, legal, deterministic=True)
                original = int(selected[0].item())
                visible = env.observe_structured(seat)
                result = select_builder_action(
                    visible,
                    decision,
                    mask,
                    logits[0].tolist(),
                    original_action_id=original,
                    intervention_applied=False,
                )
                action = original
                if result.triggered:
                    alternative = result.chosen_action_id
                    root = {
                        "semantic_index": len(lane.actions),
                        "prefix_sha256": digest(lane.actions),
                        "public_hash": public_root_sha256(visible, mask),
                        "builder_opportunity": opportunities,
                        "features": root_features(visible, decision, mask, original, alternative),
                        "original_action_id": original,
                        "alternative_action_id": alternative,
                        "masked_action_ids": list(result.masked_action_ids),
                    }
                    if arm == "B":
                        action = alternative
            lane.transition(action)
        assert env.state is not None
        record = lane.result()
        record["scores"] = {str(key): value for key, value in record["scores"].items()}
        record.update(
            protocol=spec["stream"],
            teacher=False,
            policy=n02.identity(POLICY),
            arm=arm,
            source_commit=self.commit,
            expert_manifest_sha256=dev.EXPERT_MANIFEST,
            engine_version=env.state.config.engine_version,
            ruleset=env.ruleset_version,
            action_schema=env.action_schema_version,
            observation_schema=env.observation_schema_version,
            opponents_by_absolute_seat=opponents,
            terminal=dev.terminal_data(env.state, seat),
            builder_opportunities=opportunities,
            interventions_applied=int(arm == "B" and root is not None),
        )
        return record, root

    def play_pair(self, spec: dict[str, Any]) -> dict[str, Any]:
        a, a_root = self.play_arm(spec, "A")
        b, b_root = self.play_arm(spec, "B")
        if a_root != b_root:
            raise ValueError(
                "N03 original shadow gate and intervention arm have different public roots"
            )
        pair = {
            "seat": spec["seat"],
            "A": a,
            "B": b,
            "intervention": {"triggered": b_root is not None, "root": b_root},
            "first_difference": first_difference(a["actions"], b["actions"], b_root),
            "labels": pair_labels(a, b),
        }
        self.guard()
        verify_pair(pair, spec, replay=True)
        return pair


def verify_qualification(receipt: dict[str, Any], *, replay: bool) -> None:
    if (
        (receipt["status"], receipt["protocol"], receipt["engineering_protocol"])
        != ("PASS", PROTOCOL, ENGINEERING_PROTOCOL)
        or any(receipt[key] != value for key, value in sources().items())
        or receipt["input_sha256"] != input_inventory()
    ):
        raise ValueError(
            "N03 qualification is missing or differs from the frozen source and inputs"
        )
    pair = receipt["triggering_pair"]
    spec = pair["A"]["spec"]
    if (
        receipt["source_commit"] != pair["A"]["source_commit"]
        or not pair["intervention"]["triggered"]
    ):
        raise ValueError("N03 qualification does not prove a triggered pair under its commit")
    verify_pair(
        pair, schedule(spec["table"], spec["index"], spec["seat"], engineering=True), replay=replay
    )


def read_qualification(*, replay: bool) -> dict[str, Any]:
    primary, backup = qualification_paths()
    receipt = read(dev.paired_file(primary, backup, sha(primary)))
    verify_qualification(receipt, replay=replay)
    return receipt


def qualify(table: str, first: int, seat: int, seconds: float) -> None:
    primary, backup = qualification_paths()
    if primary.is_file() or backup.is_file():
        source, target = (backup, primary) if backup.is_file() else (primary, backup)
        verify_qualification(read(source), replay=True)
        copy_verified(source, target)
        print(f"resumed {backup} SHA256={sha(backup)}", flush=True)
        return
    worker = Worker(seconds)
    checked_pairs = []
    for cursor in range(first * 4 + seat, len(SEEDS) * 4):
        worker.guard()
        index, focal = divmod(cursor, 4)
        spec = schedule(table, index, focal, engineering=True)
        pair = worker.play_pair(spec)
        triggered = pair["intervention"]["triggered"]
        checked_pairs.append(
            {"spec": spec, "triggered": triggered, "state_hash": pair["A"]["state_hash"]}
        )
        print(f"engineering {table}/{index}/{focal} triggered={triggered}", flush=True)
        if triggered:
            worker.guard()
            receipt = {
                "status": "PASS",
                "protocol": PROTOCOL,
                "engineering_protocol": ENGINEERING_PROTOCOL,
                "source_commit": worker.commit,
                "checked_pairs": checked_pairs,
                "triggering_pair": pair,
                "engineering_games": len(checked_pairs) * 2,
                "production_games": 0,
                "input_sha256": worker.inputs,
                "resources": worker.resources.check(),
                **sources(),
            }
            publish(backup, receipt)
            digest_ = copy_verified(backup, primary)
            print(f"{backup} SHA256={digest_}", flush=True)
            return
    raise ValueError("no triggered pair within the engineering seed inventory")


def play_range(table: str, first: int, last: int, seconds: float) -> None:
    worker = Worker(seconds)
    read_qualification(replay=True)
    for index in range(first, last + 1):
        worker.guard()
        primary, backup = block_paths(table, index)
        if primary.is_file() or backup.is_file():
            source, target = (backup, primary) if backup.is_file() else (primary, backup)
            verify_block(read(source), table, index, replay=True)
            print(f"resumed {primary} SHA256={copy_verified(source, target)}", flush=True)
            continue
        pairs = [worker.play_pair(schedule(table, index, seat)) for seat in range(4)]
        block = {
            "protocol": PROTOCOL,
            "table": table,
            "seed_index": index,
            "seed": SEEDS[index],
            "source_commit": worker.commit,
            "input_sha256": worker.inputs,
            "pairs": pairs,
            "resources": worker.resources.check(),
            **sources(),
        }
        verify_block(block, table, index, replay=False)
        worker.guard()
        publish(backup, block)
        digest_ = copy_verified(backup, primary)
        print(f"{primary} SHA256={digest_} pairs={len(pairs)} games={2 * len(pairs)}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "status", "preflight", "qualify", "play-block"))
    parser.add_argument("--table", choices=tuple(TABLES))
    parser.add_argument("--seed-index", type=int, choices=range(len(SEEDS)), default=0)
    parser.add_argument("--last-index", type=int, choices=range(len(SEEDS)))
    parser.add_argument("--seat", type=int, choices=range(4), default=0)
    parser.add_argument("--unit-seconds", type=float, default=240)
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps(plan(), indent=2))
    elif args.command == "status":
        print(json.dumps(status(), indent=2))
    elif args.command == "preflight":
        commit, inputs = preflight()
        print(
            json.dumps(
                {"status": "PASS", "source_commit": commit, "input_sha256": inputs, **sources()},
                indent=2,
            )
        )
    else:
        if args.table is None:
            parser.error("--table is required for qualification or a game block")
        if time.time() + args.unit_seconds + 10 >= WORK_CUTOFF:
            raise TimeoutError("the next N03 unit and exit allowance exceed the compute cutoff")
        if args.command == "qualify":
            qualify(args.table, args.seed_index, args.seat, args.unit_seconds)
        else:
            last = args.seed_index if args.last_index is None else args.last_index
            if last < args.seed_index:
                parser.error("--last-index must not precede --seed-index")
            play_range(args.table, args.seed_index, last, args.unit_seconds)


if __name__ == "__main__":
    main()
