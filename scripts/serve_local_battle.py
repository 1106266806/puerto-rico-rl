"""Serve the built desktop and v2 API on loopback from the isolated worktree."""

import argparse
import os
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def admit_evolver(package: Path, save_root: Path, *, portable: bool = False) -> str:
    """Require actual OS denial for a copy outside the model package and the save tree."""
    from puerto_rico.server.battle_evolver_package import verify_package
    from puerto_rico.server.windows_lpac import LpacProcess

    profile = verify_package(package)
    canaries = [package.parent / f"probe-{uuid4().hex}.txt", save_root / f"probe-{uuid4().hex}.txt"]
    probe = None
    try:
        for canary in canaries:
            canary.parent.mkdir(parents=True, exist_ok=True)
            canary.write_text("Synthetic hidden state; no real game data", encoding="utf-8")
        probe = LpacProcess(package, profile, mode="probe")
        if probe.receive() != {"ready": True, "mode": "probe"}:
            raise RuntimeError("unexpected Evolver isolation probe handshake")
        evidence = probe.request(
            {
                "forbidden_files": [
                    str(path)
                    for path in (*canaries, ROOT / ("README.md" if portable else "AGENTS.md"))
                ],
                "readonly_file": str(package / "assets/model/evolver_generated.py"),
                "scratch": str(package / "tmp" / f"probe-{uuid4().hex}.txt"),
            }
        )
        if (
            not evidence.get("package_readonly")
            or not evidence.get("scratch_writable")
            or len(evidence.get("file_checks", [])) != 3
            or len(evidence.get("network_checks", [])) != 2
            or not all(item.get("denied") is True for item in evidence["file_checks"])
            or not all(item.get("denied") is True for item in evidence["network_checks"])
        ):
            raise RuntimeError("Evolver LPAC file or network denial checks failed")
        print("Evolver isolation: 3 file and 2 network denials, read-only assets.", flush=True)
        return profile
    finally:
        if probe is not None:
            probe.close()
        for canary in canaries:
            canary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--registry", type=Path, help="Server-owned model registration JSON")
    parser.add_argument("--c10-only", action="store_true", help="Serve C10 without third-party AI")
    parser.add_argument("--with-c10", action="store_true", help="Enable portable C10")
    parser.add_argument("--evolver-only", action="store_true", help="Use the portable model pool")
    parser.add_argument(
        "--evolver-package", type=Path, default=ROOT / "runs/battle_evolver/package"
    )
    parser.add_argument(
        "--test-records",
        action="store_true",
        help="Use a separate UI-verification directory and label every game TEST",
    )
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("port must be between 1024 and 65535")
    if args.port == 8765:
        parser.error("8765 is reserved for the original table; use 8766 or a separate test port")
    if args.c10_only and (args.registry is not None or args.evolver_only or not args.with_c10):
        parser.error("--c10-only requires --with-c10 and no other model source")
    if args.evolver_only and args.registry is not None:
        parser.error("--evolver-only cannot be combined with --registry")
    dist = ROOT / "web" / "dist"
    if not (dist / "index.html").is_file():
        parser.error("Build the desktop first: cd web; npm ci; npm run build")
    for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ[key] = "1"
    if os.name == "nt":
        import ctypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        if not kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000):
            raise OSError("cannot lower local service priority")

    import uvicorn
    from fastapi import FastAPI
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    from puerto_rico.server.app import create_app
    from puerto_rico.server.battle_execution import execution_identity
    from puerto_rico.server.battle_session import BattleSessionStore
    from puerto_rico.server.model_registry import ModelRegistry

    registry: Any = (
        ModelRegistry.from_file(args.registry)
        if args.registry
        else ModelRegistry(registrations=[] if args.evolver_only or args.c10_only else None)
    )
    data_folder = "local_battle_ux_ui_validation" if args.test_records else "local_battle_ux"
    save_root = ROOT / "runs" / data_folder
    if args.with_c10:
        from puerto_rico.server.battle_c10_runtime import C10Registry

        registry = C10Registry(registry, ROOT, save_root)
    evolver = None
    if args.c10_only:
        store: BattleSessionStore = BattleSessionStore(
            root=save_root,
            registry=registry,
            test_mode=args.test_records,
            execution_identity=execution_identity(),
        )
    else:
        from puerto_rico.server.battle_evolver_runtime import EvolverRuntime
        from puerto_rico.server.battle_evolver_session import BattleEvolverStore

        package = args.evolver_package.absolute()
        try:
            from puerto_rico.server.battle_evolver_package import verify_package

            def recheck_evolver() -> None:
                verify_package(package)

            evolver = EvolverRuntime(
                package,
                admit_evolver(package, save_root, portable=args.evolver_only),
                verify=recheck_evolver,
            )
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"Evolver unavailable: {exc}", file=sys.stderr, flush=True)
        store = BattleEvolverStore(
            root=save_root,
            registry=registry,
            assets=package / "assets",
            test_mode=args.test_records,
            execution_identity=execution_identity(),
            evolver_factory=evolver.new_state if evolver is not None else None,
            allow_test_reference=False,
        )
    app: FastAPI = create_app(battle_store=store)
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    @app.get("/battle", include_in_schema=False)
    @app.get("/human-v2", include_in_schema=False)
    @app.get("/human", include_in_schema=False)
    def desktop() -> FileResponse:
        return FileResponse(dist / "index.html")

    try:
        print(f"Local desktop: http://127.0.0.1:{args.port}/battle", flush=True)
        print("One server process, CPU-only isolated policy, no training.", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=args.port, workers=1, access_log=False)
    finally:
        if evolver is not None:
            evolver.close()
        registry.close()


if __name__ == "__main__":
    main()
