"""Compare the playable simulator and a headless training source tree without importing them."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Pin the accepted simulator, even if two checkouts later drift together.
BASELINE = "cd8847e0cdf1b57295b4a7c371adc7ca8108bcbb2cdd2883cce01027e7a49af0"
RL = ("__init__", "action_codec", "env", "observation", "vector_env")


def inventory(root: Path) -> dict[str, str]:
    """Hash the imported rule and RL sources, normalizing only Windows line endings."""
    package = root / "src" / "puerto_rico"
    paths = [package / "__init__.py", *(package / "core").rglob("*.py")]
    paths.extend(package / "rl" / f"{name}.py" for name in RL)
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(
            path.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        for path in paths
    }


def verify(simulator: Path, training: Path) -> str:
    """Fail if the reference changed or the target differs from the reference."""
    expected = inventory(simulator)
    digest = hashlib.sha256(
        json.dumps(expected, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if digest != BASELINE:
        raise ValueError("simulator has drifted from the frozen basic-4p-v2 baseline")
    actual = inventory(training)
    changed = sorted(k for k in expected.keys() | actual.keys() if expected.get(k) != actual.get(k))
    if changed:
        raise ValueError("different training sources: " + ", ".join(changed))
    return digest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("training_root", type=Path, help="checkout or extracted offline package")
    args = parser.parse_args()
    try:
        digest = verify(ROOT, args.training_root.resolve(strict=True))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"rules check failed: {exc}\n")
    print(f"basic-4p-v2 action=3 observation=2 source_sha256={digest}")


if __name__ == "__main__":
    main()
