"""Paired parent-Adam forks and exactly sample-weighted, fully restorable courses."""

from __future__ import annotations

import copy
import dataclasses
import time
import uuid
from pathlib import Path
from typing import Any, cast

import torch
from experiment_ops.core import Deadline, Refused, checked, publish, read, sha
from f21_lr_retention.guard import ready
from f21_lr_retention.science import batch_hash
from ops_reliability.training import (
    collector_snapshot,
    config_from,
    decoded_state,
    equal,
    finite,
    restore_collector,
)

from f21_mixed_repair import storage
from f21_mixed_repair.protocol import SCIENCE, order, training_game_seed, training_seed
from puerto_rico.bots.strategic_heuristic_bot import StrategicHeuristicBot
from puerto_rico.rl.expert_v4 import expert_bot_for_label
from puerto_rico.rl.ppo import PPOUpdater, build_policy, configure_torch_threads, seed_everything
from puerto_rico.rl.ppo_runner import Lane, SharedPPORollout, _advance_opponents
from puerto_rico.rl.stage_f import capture_rng_state, restore_rng_state


def parent(m: dict[str, Any], name: str, root: Path) -> dict[str, Any]:
    """Verify original receipt identity, exact input, schema, Adam and configuration."""
    payload: dict[str, Any] = torch.load(
        checked(root / (name + ".pt"), m["inputs"][name + ".pt"]),
        map_location="cpu",
        weights_only=False,
    )
    original = config_from(read(checked(root / "ppo_config.json", m["inputs"]["ppo_config.json"])))
    source = m["asset_sources"][name]
    if name == "F21":
        from puerto_rico.rl.action_codec import ActionCodec
        from puerto_rico.rl.observation import OBSERVATION_SCHEMA_VERSION
        from puerto_rico.rl.ppo import PPO_SCHEMA_VERSION

        expected = {
            "ppo_schema_version": PPO_SCHEMA_VERSION,
            "action_schema_version": ActionCodec.schema_version,
            "observation_schema_version": OBSERVATION_SCHEMA_VERSION,
            "ruleset_version": "basic-4p-v1",
        }
        if (
            any(payload.get(k) != v for k, v in expected.items())
            or config_from(payload["config"]).to_dict() != original.to_dict()
        ):
            raise Refused("original model/schema/config differs")
        finite(payload["model_state"])
        finite(payload["optimizer_state"])
    else:
        receipt = read(checked(Path(source["original"]["path"]), source["original"]["sha256"]))
        rep = int(name[1])
        if (
            payload["binding"],
            payload["updates"],
            payload["samples"],
            payload["arm"],
            payload["replicate"],
        ) != (source["binding"], 512, 1048576, "A", rep):
            raise Refused("parent fixed endpoint identity differs")
        identity = receipt["identity"]
        if (
            identity["binding"] != payload["binding"]
            or identity["update"] != 512
            or identity["samples"] != 1048576
            or source["sha256"] not in receipt["files"].values()
        ):
            raise Refused("parent original receipt differs")
        a, b = config_from(payload["config"]).to_dict(), original.to_dict()
        if {k: v for k, v in a.items() if k != "seed"} != {
            k: v for k, v in b.items() if k != "seed"
        }:
            raise Refused("parent scientific configuration differs")
        finite(payload["model"])
        finite(payload["optimizer"])
        if any(g["lr"] != 0.0003 for g in payload["optimizer"]["param_groups"]):
            raise Refused("parent actual Adam LR differs")
    return payload


class SeatPolicies:
    """A fixed three-policy table; every act uses the acting player's visible observation."""

    def __init__(self, table: str, learner: int, index: int):
        self.table = table
        self.labels = order(table, index % 24)
        self.learner = learner
        self.bots = {
            (learner + k + 1) % 4: StrategicHeuristicBot()
            if label == "Strategic"
            else expert_bot_for_label(label)
            for k, label in enumerate(self.labels)
        }

    def act(self, observation: Any, decision: Any, legal_action_mask: Any) -> int:
        if decision.actor == self.learner:
            raise Refused("learner routed through opponent")
        return self.bots[decision.actor].act(observation, decision, legal_action_mask)


@dataclasses.dataclass(slots=True)
class CourseLane(Lane):
    """Explicit persistent fields extend the original slotted environment lane."""

    lane_index: int = 0
    local_episodes: int = 0
    table: str = "S"


class CourseRollout(SharedPPORollout):
    """Four fixed table lanes yield exact 1024/512/512 learner samples per mixed update."""

    def __init__(self, model: Any, config: Any, domain: str, rep: int, arm: str):
        self.domain, self.rep, self.arm = domain, rep, arm
        super().__init__(model, config)
        if (config.num_envs, config.rollout_steps) != (4, 512):
            raise Refused("original four-lane batch required")
        self.lanes = [
            CourseLane(
                env=item.env,
                opponent=item.opponent,
                lane_index=i,
                table=SCIENCE["lane_tables"][arm][i],
            )
            for i, item in enumerate(self.lanes)
        ]

    def _start_lane(self, lane: Any) -> None:
        episode = lane.local_episodes
        lane.local_episodes += 1
        lane.episode_id = self._next_episode_id
        self._next_episode_id += 1
        self.episodes_started += 1
        lane.ppo_seat = (episode + lane.lane_index) % 4
        lane.opponent = SeatPolicies(lane.table, lane.ppo_seat, (episode // 4) % 6)
        lane.env.reset(seed=training_game_seed(self.domain, self.rep, lane.lane_index, episode))
        _advance_opponents(lane)

    def audit(self) -> None:
        if len(self.lanes) != 4:
            raise Refused("lane count drift")
        for i, item in enumerate(self.lanes):
            lane = cast(Any, item)
            if (
                lane.lane_index != i
                or lane.table != SCIENCE["lane_tables"][self.arm][i]
                or lane.local_episodes < 0
            ):
                raise Refused("lane/table cursor differs")
            if lane.local_episodes:
                e = lane.local_episodes - 1
                if (
                    lane.ppo_seat != (e + i) % 4
                    or type(lane.opponent) is not SeatPolicies
                    or lane.opponent.table != lane.table
                    or lane.opponent.labels != order(lane.table, (e // 4) % 6)
                ):
                    raise Refused("actual course/seat/permutation drift")
                expected = SeatPolicies(lane.table, lane.ppo_seat, (e // 4) % 6)
                if {k: type(v) for k, v in lane.opponent.bots.items()} != {
                    k: type(v) for k, v in expected.bots.items()
                }:
                    raise Refused("actual opponent implementation differs")
        if self.episodes_started != sum(cast(Any, x).local_episodes for x in self.lanes):
            raise Refused("episode cursor differs")


def course_samples(arm: str, updates: int) -> dict[str, int]:
    return {
        "S": updates * (2048 if arm == "C" else 1024),
        "M2": updates * (0 if arm == "C" else 512),
        "E": updates * (0 if arm == "C" else 512),
    }


def validate_state(m: dict[str, Any], arm: str, rep: int, state: dict[str, Any]) -> None:
    if (
        state["binding"],
        state["arm"],
        state["replicate"],
        state["parent_sha256"],
        state["parent_updates"],
    ) != (m["binding"], arm, rep, m["inputs"][f"s{rep}A.pt"], 512):
        raise Refused("fork/recovery input identity differs")
    u = state["updates"]
    if (
        type(u) is not int
        or not 0 <= u <= (9 if m["domain"] == "qualification" else 64)
        or state["samples"] != u * 2048
        or state["course_samples"] != course_samples(arm, u)
    ):
        raise Refused("course/sample/update cursor differs")
    finite(state["model"])
    finite(state["optimizer"])


def runtime(
    m: dict[str, Any], arm: str, rep: int, state: dict[str, Any] | None = None
) -> tuple[Any, Any, Any, Any]:
    if arm not in ("C", "M") or rep not in range(3):
        raise Refused("unregistered fork")
    configure_torch_threads(1)
    torch.use_deterministic_algorithms(True)
    root = Path(m["primary"]) / "inputs"
    source = parent(m, f"s{rep}A", root)
    original = config_from(read(root / "ppo_config.json"))
    config = dataclasses.replace(original, seed=training_seed(m["domain"], rep))
    model = build_policy(config).to("cpu")
    model.load_state_dict(source["model"], strict=True)
    updater = PPOUpdater(model, config)
    updater.optimizer.load_state_dict(source["optimizer"])
    equal(updater.optimizer.state_dict(), source["optimizer"])
    seed_everything(config.seed)
    collector = CourseRollout(model, config, m["domain"], rep, arm)
    if state is not None:
        validate_state(m, arm, rep, state)
        if state["config"] != config.to_dict():
            raise Refused("recovery config differs")
        model.load_state_dict(state["model"], strict=True)
        updater.optimizer.load_state_dict(state["optimizer"])
        restore_collector(collector, state["collector"])
        restore_rng_state(state["rng"])
        model.train(state["training_mode"])
        equal(
            decoded_state(
                snapshot(m, arm, rep, model, updater, collector, config, state["updates"])
            ),
            decoded_state(state),
        )
    if any(g["lr"] != 0.0003 for g in updater.optimizer.param_groups):
        raise Refused("actual LR differs")
    collector.audit()
    ready()
    return model, updater, collector, config


def snapshot(
    m: dict[str, Any],
    arm: str,
    rep: int,
    model: Any,
    updater: Any,
    collector: Any,
    config: Any,
    update: int,
) -> dict[str, Any]:
    return {
        "binding": m["binding"],
        "arm": arm,
        "replicate": rep,
        "config": config.to_dict(),
        "parent_sha256": m["inputs"][f"s{rep}A.pt"],
        "parent_updates": 512,
        "updates": update,
        "samples": update * 2048,
        "course_samples": course_samples(arm, update),
        "model": copy.deepcopy(model.state_dict()),
        "optimizer": copy.deepcopy(updater.optimizer.state_dict()),
        "rng": capture_rng_state(),
        "collector": collector_snapshot(collector),
        "training_mode": model.training,
    }


def train(
    m: dict[str, Any], label: str, arm: str, rep: int, target: int, *, fail_at: str = ""
) -> dict[str, Any]:
    maximum = 9 if m["domain"] == "qualification" else 64
    completed, checkpoint = storage.progress(m, label)
    if not completed <= target <= maximum or target - completed > 9:
        raise Refused("invalid bounded target")
    if m["domain"] == "main" and label != f"s{rep}{arm}":
        raise Refused("unregistered formal path")
    lease = Deadline(m["window"]["compute_end"] - 30, 870)
    started = time.time()
    state = torch.load(checkpoint, map_location="cpu", weights_only=False) if checkpoint else None
    model, updater, collector, config = runtime(m, arm, rep, state)
    last = (
        sha(storage.case(m, label) / "updates" / f"u{completed:04}" / "receipt.json")
        if completed
        else None
    )
    for update in range(completed + 1, target + 1):
        lease.check()
        collector.audit()
        buffer, timing = collector.collect()
        collector.audit()
        finite(vars(buffer))
        metrics = updater.update(buffer)
        finite(metrics)
        value = snapshot(m, arm, rep, model, updater, collector, config, update)
        validate_state(m, arm, rep, value)
        directory = storage.case(m, label) / "updates" / f"u{update:04}"
        attempt = directory / "attempts" / uuid.uuid4().hex
        attempt.mkdir(parents=True)
        torch.save(value, attempt / "state.pt")
        equal(
            decoded_state(value),
            decoded_state(torch.load(attempt / "state.pt", map_location="cpu", weights_only=False)),
        )
        publish(
            attempt / "metrics.json",
            {
                "metrics": metrics,
                "timing": timing,
                "batch_sha256": batch_hash(vars(buffer)),
                "actual_lr": [g["lr"] for g in updater.optimizer.param_groups],
                "course_samples": value["course_samples"],
                "lane_episodes": [x.local_episodes for x in collector.lanes],
            },
        )
        files = {
            str(p.relative_to(directory)).replace("\\", "/"): p
            for p in (attempt / "state.pt", attempt / "metrics.json")
        }
        if m["domain"] == "qualification" and update == 9:
            torch.save(vars(buffer), attempt / "ninth_batch.pt")
            files[(attempt / "ninth_batch.pt").relative_to(directory).as_posix()] = (
                attempt / "ninth_batch.pt"
            )
        if fail_at == "before_commit":
            raise Refused("planned before-commit interruption")
        storage.commit(
            m,
            directory,
            files,
            {
                "case": label,
                "arm": arm,
                "replicate": rep,
                "update": update,
                "samples": update * 2048,
                "parent_updates": 512,
                "parent_sha256": value["parent_sha256"],
                "previous_receipt": last,
                "state_file": (attempt / "state.pt").relative_to(directory).as_posix(),
            },
            lease,
        )
        last = sha(directory / "receipt.json")
        if fail_at == "after_commit":
            raise Refused("planned after-commit interruption")
    return {
        "status": "PASS",
        "updates": target,
        "samples": target * 2048,
        "wall_seconds": time.time() - started,
    }


def compare(m: dict[str, Any], labels: list[str]) -> dict[str, Any]:
    states, batches = [], []
    for label in labels:
        count, checkpoint = storage.progress(m, label, full=True)
        if count != 9 or checkpoint is None:
            raise Refused("nine actual qualification updates required")
        value = torch.load(checkpoint, map_location="cpu", weights_only=False)
        validate_state(m, value["arm"], value["replicate"], value)
        states.append(decoded_state(value))
        row = storage.verify(m, checkpoint.parents[2])
        names = [n for n in row["files"] if n.endswith("ninth_batch.pt")]
        if len(names) != 1:
            raise Refused("ninth actual batch missing")
        batches.append(
            torch.load(checkpoint.parents[2] / names[0], map_location="cpu", weights_only=False)
        )
        eighth = storage.case(m, label) / "updates/u0008"
        r8 = storage.verify(m, eighth)
        state8 = torch.load(
            eighth / r8["identity"]["state_file"], map_location="cpu", weights_only=False
        )
        if label == labels[0]:
            reference8 = decoded_state(state8)
        else:
            equal(reference8, decoded_state(state8))
    for value, batch in zip(states[1:], batches[1:], strict=True):
        equal(states[0], value)
        equal(batches[0], batch)
    return {
        "status": "PASS",
        "cases": labels,
        "updates_each": 9,
        "eighth_state_exact": True,
        "decoded_full_state_exact": True,
        "next_batch_exact": True,
        "next_gradient_update_exact": True,
    }
