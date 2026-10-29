"""Serve the built desktop and v2 API on loopback from the isolated worktree."""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--registry", type=Path, help="Server-owned model registration JSON")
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
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    from puerto_rico.server.app import create_app
    from puerto_rico.server.battle_execution import execution_identity
    from puerto_rico.server.battle_session import BattleSessionStore
    from puerto_rico.server.model_registry import ModelRegistry

    registry = ModelRegistry.from_file(args.registry) if args.registry else ModelRegistry()
    data_folder = "local_battle_ux_ui_validation" if args.test_records else "local_battle_ux"
    store = BattleSessionStore(
        root=ROOT / "runs" / data_folder,
        registry=registry,
        test_mode=args.test_records,
        execution_identity=execution_identity(),
    )
    app = create_app(battle_store=store)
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
        registry.close()


if __name__ == "__main__":
    main()
