"""Versioned JSON boundary for frozen statistics; only NumPy booleans are adapted."""

# ruff: noqa: E402
from __future__ import annotations

import json
import os
import pickle
import subprocess
import sys
import time
import types
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
import numpy as np
from experiment_ops.core import checked, encoded, io, publish_bytes, sha

from scripts.credit_ops import CONTROL, check_freeze, manifest, put

PREFIX = "analysis/export01"


def normalize_bools(value: Any, changes: list[dict[str, Any]], path: str = "$") -> Any:
    if type(value) is np.bool_:
        changes.append(dict(path=path, source_type="numpy.bool_", value=bool(value)))
        return bool(value)
    if type(value) is dict:
        return {k: normalize_bools(v, changes, f"{path}.{k}") for k, v in value.items()}
    if type(value) is list:
        return [normalize_bools(v, changes, f"{path}[{i}]") for i, v in enumerate(value)]
    if type(value) is tuple:
        return tuple(normalize_bools(v, changes, f"{path}[{i}]") for i, v in enumerate(value))
    return value


def assert_unchanged(original: Any, converted: Any) -> None:
    if type(original) is np.bool_:
        if type(converted) is not bool or bool(original) is not converted:
            raise ValueError("boolean meaning changed")
        return
    if type(original) is not type(converted):
        raise ValueError("unregistered type conversion")
    if type(original) is dict:
        if original.keys() != converted.keys():
            raise ValueError("keys changed")
        for key in original:
            assert_unchanged(original[key], converted[key])
    elif type(original) in (tuple, list):
        if len(original) != len(converted):
            raise ValueError("length changed")
        for left, right in zip(original, converted, strict=True):
            assert_unchanged(left, right)
    elif original != converted:
        raise ValueError("nonboolean value changed")


def export_result(result: dict[str, Any]) -> dict[str, Any]:
    changes: list[dict[str, Any]] = []
    normalized = normalize_bools(result, changes)
    assert_unchanged(result, normalized)
    data = encoded(normalized)  # NaN, infinity and other unsupported types still fail.
    if json.loads(data)["status"] != "COMPLETE":
        raise ValueError("statistics not complete")
    m = manifest()
    raw = pickle.dumps(result, protocol=5)
    for key in ("primary", "backup"):
        publish_bytes(Path(m[key]) / PREFIX / "original_result.pkl", raw)
        publish_bytes(Path(m[key]) / PREFIX / "final.json", data)
    a, b = [Path(m[k]) / PREFIX / "final.json" for k in ("primary", "backup")]
    checked(b, sha(a))
    if os.path.samestat(io(a).stat(), io(b).stat()):
        raise ValueError("analysis output copies alias")
    return dict(
        status="PASS_BOOLEAN_BOUNDARY_ONLY",
        conversions=changes,
        raw_result_sha256=sha(Path(m["primary"]) / PREFIX / "original_result.pkl"),
        json_sha256=sha(a),
        no_numeric_or_statistical_change=True,
        raw_pickle_is_forensic_not_a_checkpoint=True,
    )


def execute() -> None:
    m = manifest()
    if time.time() + 720 >= m["window"]["compute_end"]:
        raise TimeoutError("analysis plus recovery cannot fit")
    execution = check_freeze()
    suites = list(
        ET.parse(CONTROL / "finalization/serialization01/contracts01.xml").iter("testsuite")
    )
    if not suites or any(
        int(s.get(k, 0)) for s in suites for k in ("failures", "errors", "skipped")
    ):
        raise ValueError("export contracts not passed")
    name = Path(__file__).relative_to(ROOT).as_posix()
    tracked = subprocess.check_output(["git", "ls-files", "--", name], cwd=ROOT, text=True).strip()
    changed = subprocess.check_output(
        ["git", "diff", "HEAD", "--", name, "tests/training/test_credit_analysis_export.py"],
        cwd=ROOT,
        text=True,
    )
    if tracked != name or changed:
        raise ValueError("export adapter must be locally committed")
    source = ROOT / "scripts/credit_analysis.py"
    checked(source, execution["files"]["scripts/credit_analysis.py"])
    from scripts import credit_analysis as original

    exports: list[dict[str, Any]] = []

    def boundary(relative: str, result: dict[str, Any]) -> str:
        if relative != "analysis/final.json" or exports:
            raise ValueError("unexpected frozen statistics output")
        evidence = export_result(result)
        exports.append(evidence)
        return str(evidence["json_sha256"])

    operation = types.FunctionType(
        original.analyze.__code__,
        {**vars(original), "put": boundary},
        "frozen_credit_statistics_with_json_boundary",
        original.analyze.__defaults__,
    )
    result = operation()
    if len(exports) != 1 or (result["games"], result["blocks"], result["training_seed_count"]) != (
        1536,
        384,
        1,
    ):
        raise ValueError("finite statistics scope differs")
    receipt = dict(
        **exports[0],
        at=time.time(),
        frozen_statistics_sha256=sha(source),
        adapter_sha256=sha(Path(__file__)),
        manifest_sha256=sha(CONTROL / "manifest.json"),
        execution_sha256=sha(CONTROL / "execution.json"),
        tests_sha256=sha(CONTROL / "finalization/serialization01/contracts01.xml"),
        implementation_commit=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        frozen_function_code_reused=True,
        scope="1536 complete semantic replays and unchanged preregistered statistics",
    )
    put(PREFIX + "/receipt.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    execute()
