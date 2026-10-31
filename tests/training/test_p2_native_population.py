"""Incomplete Job snapshots can be reread, never silently accepted or retried forever."""

from types import SimpleNamespace

import pytest
from experiment_ops.core import Refused
from scripts import p2_native


@pytest.mark.parametrize("condition", ("transient", "persistent", "other", "cutoff"))
def test_native_population_requires_a_complete_bounded_snapshot(monkeypatch, condition):
    monkeypatch.setattr(p2_native.time, "sleep", lambda _: None)
    calls = []
    retries = [0]

    def pids():
        calls.append(1)
        if condition == "transient" and len(calls) == 2:
            return [197, 203]
        raise Refused(
            "another identity error" if condition == "other" else "incomplete native Job population"
        )

    def check():
        if condition == "cutoff":
            raise TimeoutError("original deadline")

    job = SimpleNamespace(pids=pids)
    if condition == "transient":
        assert p2_native.complete_population(job, check, retries) == [197, 203]
        assert retries == [1] and len(calls) == 2
    else:
        with pytest.raises(TimeoutError if condition == "cutoff" else Refused):
            p2_native.complete_population(job, check, retries)
        assert len(calls) == (10 if condition == "persistent" else 1)
