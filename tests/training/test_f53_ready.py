"""Real, deterministic READY order regressions using the original lifecycle helper."""

from __future__ import annotations

from pathlib import Path

import pytest
from scripts import train_stage_f21 as runner
from tests.training.test_stage_f21_training import _exercise_supervisor


@pytest.mark.parametrize("order", [(0, 1, 2, 3), (3, 2, 1, 0), (2, 0, 3, 1)])
@pytest.mark.parametrize("count", [1, 8])
def test_real_ready_permutations_preserve_every_dispatch_and_commit(
    tmp_path: Path, order: tuple[int, ...], count: int
) -> None:
    result, completed = _exercise_supervisor(tmp_path, count=count, ready_order=order)
    assert len(completed) == len(set(completed)) == result["completed_this_controller"] == count
    events = runner.read_json(tmp_path / "events.json")["events"]
    ready = [event["worker"] for event in events if event["kind"] == "READY"]
    assert len(ready) == len(set(ready)) == 4
    first_dispatch = next(i for i, event in enumerate(events) if event["kind"] == "DISPATCH")
    assert sum(event["kind"] == "READY" for event in events[:first_dispatch]) == 1
    assert events[first_dispatch]["worker"] == ready[0]
    spawned = [event["worker"] for event in events if event["kind"] == "SPAWN"]
    assert [spawned.index(worker) for worker in ready] == list(order)
    first_commit = next(i for i, event in enumerate(events) if event["kind"] == "COMMITTED")
    assert sum(event["kind"] == "READY" for event in events[:first_commit]) == 1
    dispatched = [event["task_id"] for event in events if event["kind"] == "DISPATCH"]
    committed = [event["task_id"] for event in events if event["kind"] == "COMMITTED"]
    assert len(dispatched) == len(set(dispatched)) == count
    assert set(dispatched) == set(committed) == set(completed)
    assert len([event for event in events if event["kind"] == "RETIRED"]) == 4


def test_unknown_ready_permutation_is_rejected() -> None:
    from tests.training.lifecycle_barriers import ReadySchedule

    with pytest.raises(ValueError, match="permutation"):
        ReadySchedule(4, (0, 0, 2, 3))
