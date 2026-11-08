"""Public-history lifecycle metadata; accepted native VM bytes are never cleaned."""

from __future__ import annotations

from typing import Any

TARGETS = {"settler": "choose_plantation_or_quarry", "builder": "choose_building_or_pass"}


def validate(owner: dict[str, Any] | None) -> None:
    if owner is None:
        return
    if type(owner) is not dict or set(owner) != {
        "uid",
        "target",
        "round",
        "role",
        "producer_boundary",
        "closed",
    }:
        raise ValueError("unclassified teacher intention provenance schema")
    boundary = owner["producer_boundary"]
    if (
        type(owner["uid"]) is not str
        or owner["role"] not in TARGETS
        or owner["target"] != TARGETS[owner["role"]]
        or type(owner["round"]) is not int
        or type(owner["closed"]) is not bool
        or type(boundary) is not tuple
        or len(boundary) != 3
        or any(type(n) is not int for n in boundary)
        or owner["round"] != boundary[0]
    ):
        raise ValueError("unclassified teacher intention provenance values")


def produce(uid: str, role: str, boundary: tuple[int, int, int] | None) -> dict[str, Any]:
    if role not in TARGETS or boundary is None:
        raise ValueError("unclassified E6 intent producer role/boundary")
    owner = dict(
        uid=uid,
        target=TARGETS[role],
        round=boundary[0],
        role=role,
        producer_boundary=boundary,
        closed=False,
    )
    validate(owner)
    return owner


def boundary(owner: dict[str, Any] | None, key: tuple[int, int, int]) -> dict[str, Any] | None:
    validate(owner)
    if owner is None:
        return None
    result = dict(owner)
    if key != owner["producer_boundary"]:
        result["closed"] = True
    return result


def settle(
    owner: dict[str, Any] | None,
    accepted: bool,
    kind: str,
    actual_type: str,
    empty: bool,
    island_full: bool,
) -> tuple[dict[str, Any] | None, bool]:
    if empty:
        return None, False
    validate(owner)
    if owner is None:
        raise ValueError("E6 intent has no trusted producer")
    result = dict(owner)
    if kind == owner["target"] or (
        kind == "hacienda_option"
        and actual_type == "use_hacienda"
        and owner["target"] == "choose_plantation_or_quarry"
        and island_full
    ):
        result["closed"] = True
    if not accepted and result["closed"]:
        return None, True
    return result, False
