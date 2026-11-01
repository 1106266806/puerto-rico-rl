"""Map trusted engineering checkpoints into isolated public-entry cold fixtures."""

# ruff: noqa: E402
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiment_ops.core import sha

from scripts.credit_ops import get, manifest, put


def main():
    m = manifest()
    mappings = {}
    for group in m["groups"]:
        previous = None
        for update in range(4):
            old_relative = f"runs/qualification/full03/{group}/receipts/{update:04}.json"
            old = get(old_relative)
            if old is None:
                raise ValueError("public cold qualification missing trusted source")
            relative = f"runs/qualification/entry03/{group}/receipts/{update:04}.json"
            value = dict(old, run=f"qualification/entry03/{group}", previous_sha256=previous)
            put(relative, value)
            previous = sha(Path(m["primary"]) / relative)
            mappings[relative] = dict(
                source=old_relative,
                source_sha256=sha(Path(m["primary"]) / old_relative),
                checkpoint_sha256=old["checkpoint_sha256"],
            )
    put(
        "qualification/public_entry_sources.json",
        dict(
            status="MAPPED_ENGINEERING_ONLY",
            mappings=mappings,
            scope="same checkpoints/seed/RNG/optimizer; only independent receipt namespace",
        ),
    )


if __name__ == "__main__":
    main()
