"""One-time evidence initialization; no scientific dispatch."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from experiment_ops.core import publish, sha
from experiment_ops.native import register
from experiment_ops.revision import actual_context


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    evidence = root / "runs/engineering_validation/f21_finite_search01"
    register(evidence / "preparation")
    context = actual_context()
    zone = dt.timezone(dt.timedelta(hours=8))
    window = {
        name: dt.datetime(2026, 11, 2, hour, minute, tzinfo=zone).timestamp()
        for name, hour, minute in (
            ("network_end", 7, 30),
            ("compute_end", 7, 45),
            ("content_end", 8, 0),
            ("writer_end", 8, 10),
            ("observer_end", 8, 20),
            ("hard_end", 8, 30),
        )
    }
    spec = {
        "protocol": "F21_FINITE_SEARCH_01",
        "repository": str(root),
        "evidence": str(evidence),
        "window_id": "20261102_FINITE_SEARCH01",
        "primary": r"D:\PuertoRicoArtifacts\F21_FINITE_SEARCH_01",
        "backup": r"C:\Users\Lenovo\PuertoRicoArtifactBackup\F21_FINITE_SEARCH_01",
        "window": window,
        "models": ["s0M", "s1M", "s2M"],
        "training_updates": 0,
        "optimizer_steps": 0,
        "protocol_file": "docs/f21-finite-search-protocol.md",
        "protocol_sha256": sha(root / "docs/f21-finite-search-protocol.md"),
        "parent_manifest": str(
            root / "runs/engineering_validation/f21_mixed_repair_recheck01/formal_manifest.json"
        ),
        "parent_manifest_sha256": (
            "795fbadbdf7616732524cfbd968bf71bfed128798485371577e5b9860e203636"
        ),
    }
    publish(evidence / "specification.json", spec)
    publish(evidence / "initial_context.json", context)
    publish(
        evidence / "control_index.json",
        {
            "protocol": spec["protocol"],
            "status": "PREPARING",
            "window": window,
            "specification": str(evidence / "specification.json"),
            "sha256": sha(evidence / "specification.json"),
            "next_actions": (
                "Implement public projection, tests, freeze, DEV, performance gate; "
                "never launch old drivers."
            ),
        },
    )
    print(str(evidence))


if __name__ == "__main__":
    main()
