"""Launch the offline Windows Evolver and C10 table with the bundled Python runtime."""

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


def edition_name() -> str:
    """Select the expected payload by its bundled edition, never by a missing model."""
    edition = PORTABLE / "edition.json"
    if not edition.exists() and not (PORTABLE / "c10.f32").exists():
        return "legacy"
    choice = json.loads(edition.read_bytes())["edition"]
    if choice not in ("friends", "complete"):
        raise RuntimeError("Unsupported package edition")
    if (PORTABLE / "evolver").exists() != (choice == "complete"):
        raise RuntimeError("Incomplete or mixed model package. Use an empty folder.")
    return str(choice)


def verify_ready(base_url: str, edition: str) -> None:
    """Verify the isolated model is usable before opening the new local table."""
    opener = build_opener(ProxyHandler({}))
    with opener.open(f"{base_url}/api/v2/models", timeout=10) as response:
        models = json.load(response)["models"]
    if edition != "legacy" and not any(
        model.get("model_id") == "C10" and model.get("available") for model in models
    ):
        raise RuntimeError("C10 is unavailable. Check the portable package.")
    if edition == "friends" and [m["model_id"] for m in models] != ["C10"]:
        raise RuntimeError("Wrong model pool for the friends edition.")
    if edition != "friends" and not any(
        model.get("model_id") == "evolver-1.52" and model.get("available") for model in models
    ):
        raise RuntimeError("Evolver is unavailable. See the isolation error above.")


def run_table(port: int, edition: str, open_browser: bool) -> int:
    options = ["--with-c10"] if edition != "legacy" else []
    if edition == "friends":
        options.append("--c10-only")
    else:
        options.extend(["--evolver-only", "--evolver-package", str(prepare_evolver())])
    base_url = f"http://127.0.0.1:{port}"
    with subprocess.Popen(
        [
            str(PYTHON),
            "-I",
            "-B",
            "-X",
            "utf8",
            str(ROOT / "scripts/serve_local_battle.py"),
            *options,
            "--port",
            str(port),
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
                    verify_ready(base_url, edition)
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
    edition = edition_name()
    port = {"friends": 8780, "complete": 8781, "legacy": 8766}[edition]
    parser.add_argument("--port", type=int, default=port)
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
    return run_table(args.port, edition, not args.no_browser)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(0) from None
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"Local battle setup failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
