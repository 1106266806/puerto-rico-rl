"""Opt-in P3-A adapters for the existing C1 PPO and deterministic game lane."""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import torch

from puerto_rico.core.events import Event
from puerto_rico.rl import expert_pool_credit_train as ppo
from puerto_rico.rl import public_history_spec as spec
from puerto_rico.rl.expert_pool_credit import INPUT_CONTRACT
from puerto_rico.rl.expert_pool_p2 import ActorCritic
from puerto_rico.rl.generalist_runtime import Lane, Neural
from puerto_rico.rl.public_history import CONTRACT, WIDTH, PublicHistory


def _logical_scene(scene: dict[str, Any]) -> dict[str, Any]:
    return {
        **scene,
        "opponents": [
            {key: value for key, value in opponent.items() if key != "path"}
            if isinstance(opponent, dict)
            else opponent
            for opponent in scene["opponents"]
        ],
    }


@dataclass(frozen=True)
class Assets:
    """Read-only, registered frozen opponents and the three original parent references."""

    experts: Path
    parents: dict[str, dict[str, Any]]

    def identity(self) -> tuple[str, ...]:
        if set(self.parents) != set(spec.PARENTS):
            raise ValueError("P3 needs exactly the three registered original parents")
        digests = tuple(self.parents[name]["sha256"] for name in spec.PARENTS)
        if len(set(digests)) != len(digests):
            raise ValueError("P3 parents must have separate weight identities")
        for name, digest in zip(spec.PARENTS, digests, strict=True):
            ref = self.parents[name]
            if (
                len(digest) != 64
                or any(char not in "0123456789abcdef" for char in digest)
                or ref.get("input_contract") != INPUT_CONTRACT
                or ref.get("kind") != "A"
            ):
                raise ValueError("P3 original parent contract mismatch")
        return digests

    def bind(self, scene: dict[str, Any]) -> dict[str, Any]:
        opponents = [self.parents.get(name, name) for name in scene["opponents"]]
        return {**scene, "opponents": opponents}

    def load_parent(self, parent: int) -> ActorCritic:
        return Neural(self.parents[spec.PARENTS[parent]], rng_seed=0, seat=0).model


class HistoryLane(Lane):
    def __init__(self, assets: Path, specification: dict[str, Any]) -> None:
        self.history = PublicHistory()
        super().__init__(assets, specification)
        self._sync_history()

    def _committed(self) -> tuple[int, list[Event]]:
        state = self.env.state
        if state is None or state.event_sequence != len(state.events):
            raise ValueError("P3 lane is missing a committed public event prefix")
        return state.round_index, state.events

    def _sync_history(self) -> None:
        round_index, events = self._committed()
        if self.history.cursor > len(events):
            raise ValueError("P3 public event log moved backwards")
        self.history.advance(round_index, events[self.history.cursor :])

    def step(self, action: int) -> None:
        super().step(action)
        self._sync_history()

    def frame(self) -> dict[str, Any]:
        frame = super().frame()
        frame["input_contract"] = CONTRACT
        frame["history"] = self.history.features(self.seat)
        return frame

    def result(self) -> dict[str, Any]:
        game = super().result()
        history = self.history.snapshot()
        PublicHistory.restore(history, *self._committed())
        game["public_history"] = history
        game["spec"] = _logical_scene(self.spec)
        return game

    def snapshot(self) -> dict[str, Any]:
        snapshot = super().snapshot()
        snapshot["spec"] = copy.deepcopy(self.spec)
        snapshot["actions"] = self.actions.copy()
        snapshot["history"] = self.history.snapshot()
        snapshot["history_identity"] = (self.spec["episode"], self.seat, self.env.ruleset_version)
        return snapshot

    @classmethod
    def restore(cls, assets: Path, value: dict[str, Any]) -> HistoryLane:
        # The inherited restore constructs cls, including when called by this adapter.
        lane = cast(HistoryLane, super().restore(assets, value))
        if value.get("history_identity") != (
            lane.spec["episode"],
            lane.seat,
            lane.env.ruleset_version,
        ):
            raise ValueError("P3 lane identity mismatch")
        lane.actions = lane.actions.copy()
        lane.history = PublicHistory.restore(value["history"], *lane._committed())
        return lane


class HistoryModel(ActorCritic):
    """Both arms share the same layout and are initially identical to the parent."""

    def __init__(self, arm: str) -> None:
        if arm not in spec.CONDITIONS:
            raise ValueError("unknown P3 model arm")
        super().__init__("A")
        self.arm = arm
        with torch.random.fork_rng(devices=[]):
            self.history_projection = torch.nn.Linear(WIDTH, 128, bias=False)
        torch.nn.init.zeros_(self.history_projection.weight)

    def load_parent(self, weights: dict[str, torch.Tensor]) -> None:
        projection = "history_projection.weight"
        if projection in weights:
            raise ValueError("P3 warm start requires original parent weights")
        self.load_state_dict(
            {**weights, projection: torch.zeros_like(self.history_projection.weight)}, strict=True
        )

    def forward(
        self, entities: torch.Tensor, padding: torch.Tensor, history: torch.Tensor | None = None
    ) -> tuple[torch.Tensor, torch.Tensor]:
        if history is None:
            raise ValueError("P3 inference requires a versioned history frame")
        masked = entities.masked_fill(padding.unsqueeze(-1), 0)
        original = self.encoder[1](self.encoder[0](masked))
        projection = self.history_projection(
            history if self.arm == "B" else torch.zeros_like(history)
        )
        hidden = self.encoder[4](self.encoder[3](self.encoder[2](original + projection)))
        return self.policy(hidden), self.value(hidden).squeeze(-1)


def _worker(
    connection: Any,
    assets: str,
    identities: list[int],
    run_seed: int,
    saved: Any,
    _group: str,
    registered: Assets,
    parent: int,
    domain: str,
) -> None:
    ppo.run_worker(
        connection,
        assets,
        identities,
        run_seed,
        saved,
        HistoryLane,
        lambda index: registered.bind(spec.training_scene(index, parent, domain)),
    )


class HistoryWorkers(ppo.Workers):
    worker_entry = staticmethod(_worker)

    def __init__(
        self, registered: Assets, run_seed: int, saved: Any, group: str, parent: int, domain: str
    ) -> None:
        self.worker_context = (registered, parent, domain)
        super().__init__(registered.experts, run_seed, saved, group)


def run_identity(assets: Assets, arm: str, parent: int, domain: str) -> tuple[Any, ...]:
    if arm not in spec.ARMS or parent not in range(3) or domain not in spec.TRAIN_DOMAINS:
        raise ValueError("unknown P3 training identity")
    return spec.task(domain), CONTRACT, arm, parent, domain, assets.identity()


class HistoryTrainer(ppo.Trainer):
    input_contract = CONTRACT
    extra_observation_keys = ("history",)
    semantic_gamma = 1.0

    def __init__(
        self,
        assets: Assets,
        arm: str,
        parent: int,
        *,
        domain: str = "train",
        device: str = "cuda",
        saved: dict[str, Any] | None = None,
    ) -> None:
        assets = Assets(assets.experts, copy.deepcopy(assets.parents))
        self.identity = run_identity(assets, arm, parent, domain)
        if saved is not None and saved.get("history_run") != self.identity:
            raise ValueError("P3 trainer or parent identity mismatch")
        self.registered, self.arm, self.parent, self.domain = assets, arm, parent, domain
        self.model_factory = self._model
        self.worker_factory = self._workers
        super().__init__(
            "A",
            spec.seed(domain, "run", parent),
            assets.experts,
            device=device,
            saved=saved,
            group="C1M",
            diagnostics=False,
        )

    def _model(self, _kind: str) -> HistoryModel:
        model = HistoryModel(self.arm)
        model.load_parent(self.registered.load_parent(self.parent).state_dict())
        return model

    def _workers(self, _assets: Path, run_seed: int, saved: Any, group: str) -> HistoryWorkers:
        if saved is not None:
            saved = copy.deepcopy(saved)
            for worker in saved:
                for lane in worker["lanes"]:
                    index = lane["spec"]["episode"]
                    expected = self.registered.bind(
                        spec.training_scene(index, self.parent, self.domain)
                    )

                    if _logical_scene(lane["spec"]) != _logical_scene(expected):
                        raise ValueError(
                            "P3 resumed lane differs from the registered training scene"
                        )
                    lane["spec"] = expected
        return HistoryWorkers(self.registered, run_seed, saved, group, self.parent, self.domain)

    def assign_episodes(self, following: list[dict[str, Any]]) -> list[dict[int, Any]]:
        assignments: list[dict[int, Any]] = [{}, {}]
        for environment, row in enumerate(following):
            if row["done"]:
                scene = spec.training_scene(self.next_episode, self.parent, self.domain)
                assignments[environment // 2][environment % 2] = self.registered.bind(scene)
                self.next_episode += 1
        return assignments

    def snapshot(self) -> dict[str, Any]:
        return {**super().snapshot(), "history_run": self.identity}

    def training_update(
        self,
        lease: Any,
        *,
        reserve: Callable[[tuple[Any, ...]], None],
        progress: Callable[..., Any] | None = None,
        interrupt: Callable[[str, int], None] | None = None,
    ) -> dict[str, Any]:
        limit = {
            "train": spec.UPDATES,
            "midterm_train": spec.MIDTERM_UPDATES,
            "qualification": spec.CAPS["qualification"],
            "midterm_qualification": spec.MIDTERM_CAPS["qualification"],
        }[self.domain]
        if self.updates >= limit:
            raise ValueError("P3 update limit reached")
        lease.check()
        reserve((*self.identity, self.updates + 1))
        return self.unit(lease, steps=spec.BARRIERS, progress=progress, interrupt=interrupt)

    def endpoint(self) -> dict[str, Any]:
        limit = {"train": spec.UPDATES, "midterm_train": spec.MIDTERM_UPDATES}.get(self.domain)
        if self.updates != limit or self.phase != "COMMIT_READY":
            raise ValueError("P3 endpoint requires the unique completed formal update")
        return {
            "history_run": self.identity,
            "updates": self.updates,
            "model": ppo.cpu_state(self.model.state_dict()),
        }
