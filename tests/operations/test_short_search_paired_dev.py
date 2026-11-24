"""Fixture-only checks for paired game identity and saved search replay."""

from __future__ import annotations

import time
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from experiment_ops.core import Deadline
from finite_search import public, short, short_dev

from puerto_rico.rl import env


def test_dev_universe_has_four_focal_seats_per_seed_model_table() -> None:
    cases = short_dev.CASES
    assert len({row.key for row in cases}) == 72
    assert all(
        {r.seat for r in cases if (r.seed_index, r.model, r.table) == (seed, model, table)}
        == set(range(4))
        for seed in range(len(short_dev.SEEDS))
        for model in short_dev.MODELS
        for table in short_dev.TABLE_NAMES
    )


def test_saved_search_and_terminal_state_replay(monkeypatch: pytest.MonkeyPatch) -> None:
    class OneActionEnv:
        def reset(self, seed: int) -> tuple[dict[str, Any], dict[str, Any]]:
            assert seed == short_dev.SEEDS[0]
            self.done = self.terminated = False
            self.agent_selection = 0
            self.state = SimpleNamespace(
                pending_decision=SimpleNamespace(kind=SimpleNamespace(value="choose_role"))
            )
            return {"action_mask": np.array([True, True])}, {}

        def step(self, action: int) -> tuple[dict[str, Any], ...]:
            assert action == 1
            self.done = self.terminated = True
            self.ranking_groups = [[0, 1], [2], [3]]
            self.final_scores = {0: 14, 1: 14, 2: 10, 3: 8}
            self.replay_id = str(action)
            return ({},)

        def observe_structured(self, who: int) -> dict[str, Any]:
            assert who == 0
            return {}

    @dataclass(frozen=True)
    class Context:
        kind: str

    replay_counts = []

    def fake_search(*args: Any, replay_batches: int | None, **kwargs: Any) -> short.ShortDecision:
        replay_counts.append(replay_batches)
        return short.ShortDecision(1, 0, (0, 1), (0.0, 1.0), 2, 0, False, 0, 0.1, None)

    monkeypatch.setattr(env, "PuertoRicoEnv", OneActionEnv)
    monkeypatch.setattr(public, "PublicMemory", lambda *_: SimpleNamespace(update=lambda _: None))
    monkeypatch.setattr(
        public, "SearchContext", SimpleNamespace(capture=lambda _m, _mask, kind: Context(kind))
    )
    monkeypatch.setattr(short, "choose", fake_search)
    lease = Deadline(time.time() + 30, 30)
    case = short_dev.CASES[0]
    data = short_dev._simulate(case, True, None, lease)
    assert data["rank"] == 1 and data["first"] == 1 and data["score_margin"] == 0
    short_dev._simulate(case, True, None, lease, saved=data)
    assert replay_counts == [None, 2]
    data["searches"][0]["context_sha256"] = "unexpected"
    with pytest.raises(ValueError, match="saved search action or fixed rollout replay differs"):
        short_dev._simulate(case, True, None, lease, saved=data)
