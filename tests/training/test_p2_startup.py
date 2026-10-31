"""Launch estimates must be source-bound and preserve the live system reserve."""

import json

import pytest
from experiment_ops.core import Refused, sha
from scripts.p2_startup import CASES, DEPENDENCIES, GIB, calibrated_requirement


@pytest.mark.parametrize("defect", ("valid", "floor", "missing", "source", "arithmetic"))
def test_calibration_rejects_unaccepted_or_changed_evidence(tmp_path, defect):
    control = tmp_path / "control"
    revision = control / "revision03"
    dependencies = {}
    for name in DEPENDENCIES:
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("unchanged implementation", encoding="utf-8")
        dependencies[name] = sha(p)
    cases = {}
    for name in CASES:
        directory = revision / name
        directory.mkdir(parents=True)
        values = {
            "external_resources.json": {
                "status": "PASS",
                "monitor_errors": [],
                "minimum_system_free": (5 if defect == "floor" else 7) * GIB,
                "maximum_tree_rss": int(3.6 * GIB),
            },
            "result.json": {"exit_code": 0},
            "entry_source.py": {"loaded": "source"},
        }
        for key, value in values.items():
            (directory / key).write_text(json.dumps(value), encoding="utf-8")
        cases[name] = {key: sha(directory / key) for key in values}
    calibration = {
        "cases": cases,
        "dependencies": dependencies,
        "required_startup_bytes": int((10.2 if defect == "arithmetic" else 10.1) * GIB),
    }
    if defect == "missing":
        cases.pop(CASES[0])
    if defect == "source":
        (tmp_path / DEPENDENCIES[0]).write_text("modified implementation", encoding="utf-8")
    (revision / "startup_calibration01.json").write_text(json.dumps(calibration), encoding="utf-8")
    if defect == "valid":
        assert calibrated_requirement(control, tmp_path) == int(10.1 * GIB)
    else:
        with pytest.raises((ValueError, Refused)):
            calibrated_requirement(control, tmp_path)
