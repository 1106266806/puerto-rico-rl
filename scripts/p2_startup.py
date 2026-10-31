"""Use measured whole-Job peaks plus headroom for P2 launch eligibility."""

from __future__ import annotations

import math
from pathlib import Path

from experiment_ops.core import checked, read

GIB = 2**30
CASES = (
    "qualification/rev03_full02/A_update-stop/attempt02",
    "qualification/rev03_full02/A_update-resume/attempt01",
    "qualification/rev03_full02/B_base/attempt02",
    "qualification/rev03_full02/B_cold/attempt01",
)
DEPENDENCIES = (
    "src/puerto_rico/rl/expert_pool_p2_train.py",
    "src/puerto_rico/rl/expert_pool_p2.py",
    "src/puerto_rico/rl/expert_pool_p2_state.py",
    "src/puerto_rico/rl/expert_pool_p2_cells.py",
    "src/puerto_rico/rl/expert_pool_p2_observation.py",
    "scripts/expert_pool_p2.py",
    "scripts/p2_transactions.py",
)


def calibrated_requirement(control: Path, repository: Path) -> int:
    """Keep the 6-GiB live floor; add the largest measured tree RSS and 0.5 GiB."""
    revision = control / "revision03"
    calibration = read(revision / "startup_calibration01.json")
    if set(calibration["cases"]) != set(CASES):
        raise ValueError("startup calibration must include all four accepted paths")
    if set(calibration["dependencies"]) != set(DEPENDENCIES):
        raise ValueError("startup calibration computational dependencies mismatch")
    for name, expected in calibration["dependencies"].items():
        checked(repository / name, expected)
    peaks = []
    for case, hashes in calibration["cases"].items():
        directory = revision / case
        if set(hashes) != {"external_resources.json", "result.json", "entry_source.py"}:
            raise ValueError("startup calibration evidence bindings incomplete")
        for name, expected in hashes.items():
            checked(directory / name, expected)
        resource = read(directory / "external_resources.json")
        result = read(directory / "result.json")
        if (
            resource["status"] != "PASS"
            or resource["monitor_errors"]
            or resource["minimum_system_free"] < 6 * GIB
            or not 0 < resource["maximum_tree_rss"] <= 6 * GIB
            or result["exit_code"] != 0
        ):
            raise ValueError("startup calibration has unaccepted resource evidence")
        peaks.append(resource["maximum_tree_rss"])
    required = math.ceil((6 + max(peaks) / GIB + 0.5) * 10) / 10
    if calibration["required_startup_bytes"] != int(required * GIB):
        raise ValueError("startup calibration arithmetic mismatch")
    return int(required * GIB)
