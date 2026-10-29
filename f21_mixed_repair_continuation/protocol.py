"""Separate inherited scientific identity from this window's execution identity."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, checked, read, sha
from f21_mixed_repair.protocol import SCIENCE, binding, digest

WINDOW = {
    "network_end": 1793316600,
    "compute_end": 1793317500,
    "content_end": 1793318400,
    "writer_end": 1793319000,
    "observer_end": 1793319600,
    "hard_end": 1793320200,
}
PARENT_SHA = "04f18fa57972666981bded088cc9b7b071848bfb060e4fa4435b65699abb9c6e"


def execution_binding(m: dict[str, Any]) -> str:
    return digest(
        {
            k: m[k]
            for k in (
                "binding",
                "window_id",
                "window",
                "primary",
                "backup",
                "evidence",
                "execution_sources",
                "parent_manifest",
                "migration",
                "support_repository",
                "inherited_history",
                "inherited_cases",
                "predecessor_request",
                "authorized_at",
            )
        }
    )


def load(path: Path, fingerprint: str) -> dict[str, Any]:
    m = read(checked(path, fingerprint))
    parent = read(checked(Path(m["parent_manifest"]["path"]), PARENT_SHA))
    if m["parent_manifest"]["sha256"] != PARENT_SHA:
        raise Refused("unregistered predecessor")
    if m["window"] != WINDOW or m["window_id"] != "20261030_CONT01":
        raise Refused("new authorized window required")
    if m["domain"] not in ("qualification", "main"):
        raise Refused("unregistered domain")
    for key in ("protocol", "science", "inputs", "source_hashes", "asset_sources"):
        if m[key] != parent[key]:
            raise Refused("inherited scientific dependency differs: " + key)
    if m["science"] != SCIENCE or m["binding"] != binding(m):
        raise Refused("scientific binding differs")
    if m["execution_binding"] != execution_binding(m):
        raise Refused("new execution binding differs")
    roots = [Path(m[k]).resolve() for k in ("primary", "backup", "evidence")]
    old = [Path(parent[k]).resolve() for k in ("primary", "backup", "evidence")]
    if len(set(roots)) != 3 or any(
        not Path(m[k]).is_absolute() for k in ("primary", "backup", "evidence")
    ):
        raise Refused("distinct absolute roots required")
    if any(
        a == b or a.is_relative_to(b) or b.is_relative_to(a)
        for i, a in enumerate(roots)
        for b in roots[i + 1 :] + old
    ):
        raise Refused("new roots overlap another root or predecessor")
    for name, value in (m["source_hashes"] | m["execution_sources"]).items():
        checked(Path(m["repository"]) / name, value)
    if not m["execution_sources"]:
        raise Refused("empty continuation source inventory")
    for root in roots[:2]:
        for name, value in m["inputs"].items():
            checked(root / "inputs" / name, value)
    migration = read(checked(Path(m["migration"]["path"]), m["migration"]["sha256"]))
    if migration["status"] != "PASS" or migration["parent_sha256"] != PARENT_SHA:
        raise Refused("unverified migration")
    return m


def command(path: Path, action: str, *args: str) -> list[str]:
    return [
        sys.executable,
        "-X",
        "utf8",
        "-B",
        "-m",
        "f21_mixed_repair_continuation",
        action,
        "--manifest",
        str(path),
        "--sha256",
        sha(path),
        *args,
    ]
