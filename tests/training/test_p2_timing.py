"""A committed update alone must not authorize an incomplete timing budget."""

import json

import pytest
from experiment_ops.core import Refused, sha
from scripts.p2_timing import training_times


@pytest.mark.parametrize("defect", ("valid", "missing", "unbound", "overrun", "split"))
def test_complete_unit_timing_is_required_before_budget(tmp_path, defect):
    roots = (tmp_path / "a", tmp_path / "b")
    for root in roots:
        receipt = root / "runs/A/receipts/0001.json"
        receipt.parent.mkdir(parents=True)
        receipt.write_text(json.dumps({"updates": 1, "samples": 2048}), encoding="utf-8")
        timing = root / "runs/A/timing/0001.json"
        timing.parent.mkdir(parents=True)
        if defect != "missing":
            timing.write_text(
                json.dumps(
                    {
                        "receipt_sha256": "wrong" if defect == "unbound" else sha(receipt),
                        "seconds": 40,
                        "seconds_with_startup_amortization": 601 if defect == "overrun" else 42,
                    }
                ),
                encoding="utf-8",
            )
    if defect == "split":
        (roots[1] / "runs/A/timing/0001.json").write_text("{}", encoding="utf-8")
    if defect == "valid":
        assert training_times(roots, "A", 1)["maximum_seconds"] == 42
    else:
        with pytest.raises((ValueError, Refused, FileNotFoundError)):
            training_times(roots, "A", 1)
