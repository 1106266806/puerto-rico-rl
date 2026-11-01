"""Actual JSON file roundtrip, exact boolean semantics, strict numeric refusal."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from experiment_ops.core import encoded, read
from scripts import credit_analysis_export as export


def test_actual_json_roundtrip_and_original_numpy_types_retained(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setattr(
        export, "manifest", lambda: dict(primary=str(tmp_path / "a"), backup=str(tmp_path / "b"))
    )
    result = dict(
        status="COMPLETE",
        flags=[np.bool_(True), np.bool_(False)],
        nested=dict(flag=np.bool_(False)),
        ordinary=False,
        number=1,
        rank=3.25,
    )
    receipt = export.export_result(result)
    left = read(tmp_path / "a/analysis/export01/final.json")
    right = read(tmp_path / "b/analysis/export01/final.json")
    assert (
        left
        == right
        == dict(
            status="COMPLETE",
            flags=[True, False],
            nested=dict(flag=False),
            ordinary=False,
            number=1,
            rank=3.25,
        )
    )
    assert type(left["flags"][0]) is bool and type(left["number"]) is int
    assert type(result["flags"][0]) is np.bool_ and type(result["nested"]["flag"]) is np.bool_
    assert len(receipt["conversions"]) == 3
    assert json.loads(encoded(left)) == left


@pytest.mark.parametrize("value", [np.float32(1), np.int64(1), np.array([1])])
def test_nonboolean_numpy_types_are_not_silently_converted(value: Any) -> None:
    converted = export.normalize_bools(dict(value=value), [])
    assert converted["value"] is value
    with pytest.raises(TypeError):
        encoded(converted)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_values_still_refused(value: float) -> None:
    converted = export.normalize_bools(dict(value=value), [])
    with pytest.raises(ValueError):
        encoded(converted)


def test_unregistered_type_or_meaning_changes_refused() -> None:
    with pytest.raises(ValueError):
        export.assert_unchanged(np.bool_(False), True)
    with pytest.raises(ValueError):
        export.assert_unchanged(1, True)
    with pytest.raises(ValueError):
        export.assert_unchanged(dict(rank=3.25), dict(rank=3.0))


def test_container_shape_and_builtin_booleans_preserved() -> None:
    changes: list[dict[str, Any]] = []
    original = (False, True, dict(values=[np.bool_(True), 0]))
    value = export.normalize_bools(original, changes)
    export.assert_unchanged(original, value)
    assert type(value) is tuple and value[0] is False and value[1] is True
    assert len(changes) == 1
