"""Verify and run the qualified four-player game on the local loopback interface."""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
import socket
import sys
import time
import webbrowser
from pathlib import Path
from threading import Thread
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import uvicorn
    from fastapi import FastAPI

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
EXPECTED_CANDIDATE = "@QUALIFIED_CANDIDATE@"
EXPECTED_DESCRIPTOR_SHA256 = "@QUALIFIED_DESCRIPTOR_SHA256@"
FORMAT = "local-course-playable-v2-qualified-01"
DESCRIPTOR = "candidate-descriptor.json"
PORTS = {"N07_M": 8771, "N08_Y": 8772, "N08_V": 8773, "N09_P": 8774, "N10_M": 8775}
N10_PROTOCOL = "pr-final-20261202-economic-confirm-n10"


def file_sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def bundle_file(name: str) -> Path:
    relative = Path(name)
    path = ROOT / relative
    if relative.is_absolute() or not name or ":" in name or ".." in relative.parts:
        raise ValueError(f"Invalid bundle path: {name}")
    if path.absolute() != path.resolve(strict=True) or not path.is_file():
        raise ValueError(f"Linked or missing bundle file: {name}")
    return path


def n10_requirements(descriptor: dict[str, Any]) -> dict[str, str]:
    summary = json.loads(bundle_file("evidence/selection-summary.json").read_bytes())
    execution = json.loads(bundle_file("evidence/execution-manifest.json").read_bytes())
    closed = json.loads(bundle_file("evidence/native-exit.json").read_bytes())
    upstream = execution["n07"]
    selection = summary["selection"]
    totals = closed["domain_totals"]["dev"]
    if (
        summary["protocol"] != N10_PROTOCOL
        or (summary["games"], summary["paired_scenes"], summary["table_seed_blocks"])
        != (1536, 768, 192)
        or summary["source_commit"] != descriptor["source_commit"]
        or (execution["status"], execution["protocol"], execution["source_commit"])
        != ("PASS", N10_PROTOCOL, summary["source_commit"])
        or summary["arms"] != ["A", "M"]
        or descriptor["theta"] != summary["frozen_theta"]
        or execution["frozen_theta"] != summary["frozen_theta"]
        or selection["selected_candidate"] != "M"
        or selection["M_passed_all_required_gates"] is not True
        or any(selection[key]["passed"] is not True for key in ("primary", "retention", "product"))
        or execution["checkpoint_sha256"] != descriptor["weights"]["s0M"]["sha256"]
        or execution["config_sha256"] != descriptor["config"]["sha256"]
        or upstream["summary_sha256"] != summary["n07_summary_sha256"]
        or upstream["native_exit_sha256"] != summary["n07_native_exit_sha256"]
        or upstream["source_commit"] != summary["n07_source_commit"]
        or upstream["centers_sha256"] != summary["centers_sha256"]
        or (closed["status"], closed["phase"], closed["source_commit"])
        != ("PASS", "all", summary["source_commit"])
        or closed["survivors"] != []
        or closed["unknown"] != []
        or (totals["complete_double_blocks"], totals["actual_complete_games"]) != (192, 1536)
    ):
        raise ValueError("N10 package differs from the independent accepted confirmation")
    return {
        "evidence/production-admission.json": summary["production_admission_sha256"],
        "evidence/qualification.json": summary["qualification_sha256"],
        "evidence/n07-raw-summary.json": upstream["summary_sha256"],
        "evidence/n07-native-exit.json": upstream["native_exit_sha256"],
        "evidence/n07-execution-manifest.json": upstream["execution_manifest_sha256"],
        "evidence/n07-dev-plan.json": upstream["dev_plan_sha256"],
        "evidence/centers.json": upstream["centers_sha256"],
    }


def verified_bundle() -> tuple[dict[str, Any], dict[str, Any]]:
    """Verify the pinned descriptor and all files before loading inference or listening."""
    manifest = json.loads(bundle_file("bundle-manifest.json").read_bytes())
    descriptor_path = bundle_file(DESCRIPTOR)
    descriptor = json.loads(descriptor_path.read_bytes())
    if (
        EXPECTED_CANDIDATE not in PORTS
        or manifest["format"] != FORMAT
        or manifest["candidate"] != EXPECTED_CANDIDATE
        or descriptor["candidate"] != EXPECTED_CANDIDATE
        or manifest["descriptor_sha256"] != EXPECTED_DESCRIPTOR_SHA256
        or file_sha(descriptor_path) != EXPECTED_DESCRIPTOR_SHA256
        or manifest["selection_sha256"] != descriptor["selection_sha256"]
        or (manifest["host"], manifest["save_path"], manifest["loopback_port"])
        != (HOST, "games", PORTS[EXPECTED_CANDIDATE])
    ):
        raise ValueError("Bundle manifest and qualified candidate descriptor differ")
    requirements = {
        DESCRIPTOR: EXPECTED_DESCRIPTOR_SHA256,
        "evidence/selection-summary.json": descriptor["selection_sha256"],
        "evidence/native-exit.json": manifest["native_exit_sha256"],
        "evidence/execution-manifest.json": manifest["execution_manifest_sha256"],
        descriptor["config"]["path"]: descriptor["config"]["sha256"],
        **{row["path"]: row["sha256"] for row in descriptor["weights"].values()},
        **descriptor["policy_sources"],
    }
    scaffolding = {
        "web/index.html",
        "scripts/__init__.py",
        "src/puerto_rico/server/qualified_policy.py",
    }
    if EXPECTED_CANDIDATE == "N09_P":
        summary = json.loads(bundle_file("evidence/selection-summary.json").read_bytes())
        if (
            descriptor["base_policy"] not in ("A", "M", "Y", "V")
            or summary["selected_incumbent"] != descriptor["base_policy"]
        ):
            raise ValueError("N09 selection summary and its base policy differ")
        requirements.update(
            {
                "evidence/production-admission.json": summary["production_admission_sha256"],
                "evidence/incumbent-selection.json": summary["incumbent_selection_sha256"],
            }
        )
        scaffolding.add("experiment_ops/__init__.py")
    elif EXPECTED_CANDIDATE == "N10_M":
        requirements.update(n10_requirements(descriptor))
    verified = set()
    size = 0
    for row in manifest["files"]:
        name = row["path"]
        path = bundle_file(name)
        count = path.stat().st_size
        digest = file_sha(path)
        if name in verified or digest != row["sha256"] or count != row["bytes"]:
            raise ValueError(f"Packaged source or asset differs: {name}")
        if name in requirements and digest != requirements[name]:
            raise ValueError(f"Candidate frozen bytes differ: {name}")
        verified.add(name)
        size += count
    if (
        not {*requirements, *scaffolding} <= verified
        or manifest["file_count"] != len(verified)
        or manifest["size_bytes"] != size
    ):
        raise ValueError("Package inventory is missing a required file or has a wrong total")
    return manifest, descriptor


def build_app(descriptor: dict[str, Any]) -> FastAPI:
    """Bind the reviewed human frontend and provider to this package's own saves."""
    sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
    from fastapi.responses import FileResponse, RedirectResponse
    from fastapi.staticfiles import StaticFiles

    from puerto_rico.server.app import create_app
    from puerto_rico.server.human_session import HumanSessionStore
    from puerto_rico.server.qualified_policy import build_qualified_provider

    provider = build_qualified_provider(ROOT, descriptor)
    provider.identity()
    save_root = ROOT / "games"
    if save_root.resolve() != save_root:
        raise ValueError("Candidate saves require the package's own games directory")
    app = create_app(human_store=HumanSessionStore(root=save_root, provider=provider))
    frontend = ROOT / "web"
    app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="frontend-assets")

    @app.get("/", include_in_schema=False, response_model=None)
    def landing() -> RedirectResponse:
        return RedirectResponse("/human")

    @app.get("/human", include_in_schema=False, response_model=None)
    def human_page() -> FileResponse:
        return FileResponse(frontend / "index.html")

    return app


def loopback_socket(port: int | None) -> socket.socket:
    """Reserve the declared loopback port or another local port if it is occupied."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        if port is not None:
            listener.bind((HOST, port))
        else:
            try:
                listener.bind((HOST, PORTS[EXPECTED_CANDIDATE]))
            except OSError as error:
                if (
                    getattr(error, "winerror", None) not in {10013, 10048}
                    and error.errno != errno.EADDRINUSE
                ):
                    raise
                listener.bind((HOST, 0))
    except BaseException:
        listener.close()
        raise
    return listener


def open_after_start(server: uvicorn.Server, url: str) -> None:
    deadline = time.monotonic() + 15
    while not server.started and not server.should_exit and time.monotonic() < deadline:
        time.sleep(0.05)
    if server.started and not server.should_exit:
        webbrowser.open(url, new=1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify files without starting")
    parser.add_argument(
        "--no-browser", action="store_true", help="Print the URL without opening it"
    )
    parser.add_argument("--port", type=int, help="Choose a loopback port, or 0 for a free one")
    args = parser.parse_args()
    if args.port is not None and not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    try:
        manifest, descriptor = verified_bundle()
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Package verification failed. {error}\n")
    if args.check:
        print(
            f"Package verified: {manifest['candidate']} / {manifest['application_source_commit']}"
        )
        return 0

    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ[name] = "1"
    try:
        import uvicorn

        app = build_app(descriptor)
        listener = loopback_socket(args.port)
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"Cannot start the local game. {error}\n")
    with listener:
        host, port = listener.getsockname()
        url = f"http://{host}:{port}/human"
        print(f"Open {url}", flush=True)
        print("Press Ctrl+C to stop the local server.", flush=True)
        server = uvicorn.Server(uvicorn.Config(app, host=host, port=port))
        if not args.no_browser:
            Thread(target=open_after_start, args=(server, url), daemon=True).start()
        server.run(sockets=[listener])
    return 0 if server.started else 1


if __name__ == "__main__":
    raise SystemExit(main())
