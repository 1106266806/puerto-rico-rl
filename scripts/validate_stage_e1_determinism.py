"""Compare two fresh E1 evaluation artifacts for deterministic replay."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from puerto_rico.rl.ppo import write_json


def _canonical_hash(path: Path) -> str:
    payload: Any = json.loads(path.read_text(encoding="utf-8"))
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(encoded).hexdigest().upper()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", type=Path, required=True)
    parser.add_argument("--second", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    first = args.first / "results.json" if args.first.is_dir() else args.first
    second = args.second / "results.json" if args.second.is_dir() else args.second
    first_hash = _canonical_hash(first)
    second_hash = _canonical_hash(second)
    result = {
        "protocol": "stage_e1_determinism_validation_v1",
        "first": str(first),
        "second": str(second),
        "first_sha256": first_hash,
        "second_sha256": second_hash,
        "status": "PASS" if first_hash == second_hash else "FAIL",
    }
    write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
