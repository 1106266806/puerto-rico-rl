"""Prepare the recipient's Windows host and launch a local Evolver table."""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORTABLE = ROOT / "portable"


def host_environment() -> Path:
    """Install only the table's host dependencies into a local environment."""
    requirements = PORTABLE / "requirements.txt"
    fingerprint = hashlib.sha256(requirements.read_bytes()).hexdigest()
    environment = PORTABLE / ".venv"
    python = environment / "Scripts" / "python.exe"
    receipt = environment / f"battle-requirements-{fingerprint}.installed"
    created = not python.is_file()
    if created:
        subprocess.run([sys.executable, "-I", "-m", "venv", str(environment)], check=True)
    if created or not receipt.is_file():
        print("Installing local battle dependencies (first launch requires Internet).", flush=True)
        subprocess.run(
            [
                str(python),
                "-I",
                "-m",
                "pip",
                "--disable-pip-version-check",
                "install",
                "--no-input",
                "--only-binary=:all:",
                "--requirement",
                str(requirements),
            ],
            check=True,
        )
        subprocess.run([str(python), "-I", "-m", "pip", "check"], check=True)
        receipt.touch()
    return python


def prepare_evolver(python: Path) -> Path:
    """Build a recipient-specific AppContainer from the clean, relocatable sources."""
    package = ROOT / "runs" / "battle_evolver" / "package"
    if not package.exists():
        subprocess.run(
            [
                str(python),
                "-I",
                "-B",
                str(ROOT / "scripts/provision_battle_evolver_lpac.py"),
                "--assets",
                str(PORTABLE / "evolver"),
                "--python-package",
                str(PORTABLE / "python"),
                "--package",
                str(package),
            ],
            check=True,
        )
    return package


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    if os.name != "nt" or platform.machine().upper() not in {"AMD64", "X86_64"}:
        parser.error("This release requires x64 Windows and x64 Python 3.14.")
    if sys.version_info[:2] != (3, 14):
        parser.error("Install x64 Python 3.14 from python.org and run this launcher again.")
    if not 1024 <= args.port <= 65535 or args.port == 8765:
        parser.error("Use an available port from 1024 to 65535 other than 8765.")
    os.chdir(ROOT)
    python = host_environment()
    package = prepare_evolver(python)
    process = subprocess.run(
        [
            str(python),
            "-I",
            "-B",
            str(ROOT / "scripts/serve_local_battle.py"),
            "--evolver-only",
            "--port",
            str(args.port),
            "--evolver-package",
            str(package),
        ],
        check=False,
    )
    return process.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(0) from None
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Local battle setup failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
