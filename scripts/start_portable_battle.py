"""Launch the offline Windows Evolver table with the bundled Python runtime."""

from __future__ import annotations

import argparse
import json
import os
import platform
import socket
import struct
import subprocess
import sys
from contextlib import suppress
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
PORTABLE = ROOT / "portable"
PYTHON = PORTABLE / "host" / "python.exe"


def check_port(port: int) -> None:
    """Avoid provisioning or opening the browser when another listener owns the port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError as exc:
            raise RuntimeError(
                f"Cannot use port {port}. Try another port with --port 8767."
            ) from exc


def prepare_evolver() -> Path:
    """Build a recipient-specific AppContainer from the clean, relocatable sources."""
    package = ROOT / "runs" / "battle_evolver" / "package"
    if not package.exists():
        subprocess.run(
            [
                str(PYTHON),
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


def verify_ready(base_url: str) -> None:
    """Verify the isolated model is usable before opening the new local table."""
    opener = build_opener(ProxyHandler({}))
    with opener.open(f"{base_url}/api/v2/models", timeout=10) as response:
        models = json.load(response)["models"]
    if not any(
        model.get("model_id") == "evolver-1.52" and model.get("available") for model in models
    ):
        raise RuntimeError("Evolver is unavailable. See the isolation error above.")


def run_table(port: int, package: Path, open_browser: bool) -> int:
    base_url = f"http://127.0.0.1:{port}"
    with subprocess.Popen(
        [
            str(PYTHON),
            "-I",
            "-B",
            "-X",
            "utf8",
            str(ROOT / "scripts/serve_local_battle.py"),
            "--evolver-only",
            "--port",
            str(port),
            "--evolver-package",
            str(package),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
    ) as server:
        assert server.stdout is not None
        try:
            for line in server.stdout:
                print(line, end="", flush=True)
                if f"Uvicorn running on {base_url} " in line:
                    verify_ready(base_url)
                    url = f"{base_url}/battle"
                    print(f"Ready: {url} (keep this window open while playing)", flush=True)
                    if open_browser:
                        try:
                            os.startfile(url)
                        except OSError:
                            print(f"Open this address in a browser: {url}", flush=True)
            return server.wait()
        except KeyboardInterrupt:
            with suppress(subprocess.TimeoutExpired):
                server.wait(timeout=5)
            return 0
        finally:
            if server.poll() is None:
                server.terminate()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument(
        "--no-browser", action="store_true", help="Do not open the default browser."
    )
    args = parser.parse_args()
    if os.name != "nt" or platform.machine().upper() not in {"AMD64", "X86_64"}:
        parser.error("This release requires x64 Windows.")
    if (
        sys.version_info[:2] != (3, 14)
        or struct.calcsize("P") != 8
        or Path(sys.executable).resolve() != PYTHON.resolve()
    ):
        parser.error("Start this release with the bundled launch .cmd file.")
    if not 1024 <= args.port <= 65535 or args.port == 8765:
        parser.error("Use an available port from 1024 to 65535 other than 8765.")
    check_port(args.port)
    return run_table(args.port, prepare_evolver(), not args.no_browser)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(0) from None
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"Local battle setup failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
