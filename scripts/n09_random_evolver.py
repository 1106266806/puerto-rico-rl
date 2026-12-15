"""One low-priority N09_P seat against the new battle UI's random Evolver pool."""

from __future__ import annotations

import ctypes
import gzip
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import psutil


def limit_cpu() -> int:
    """Cap this process and its descendants at 1% of total CPU via Windows Job Objects."""
    psutil.Process().nice(psutil.IDLE_PRIORITY_CLASS)
    os.environ.update(
        CUDA_VISIBLE_DEVICES="",
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
    )
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(k.CreateJobObjectW(None, None))
    rate = (ctypes.c_uint32 * 2)(5, 100)
    if not (
        handle
        and k.SetInformationJobObject(handle, 15, ctypes.byref(rate), 8)
        and k.AssignProcessToJobObject(handle, ctypes.c_void_p(-1))
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    actual = (ctypes.c_uint32 * 2)()
    if not k.QueryInformationJobObject(handle, 15, ctypes.byref(actual), 8, None) or list(
        actual
    ) != [5, 100]:
        raise RuntimeError("no hard cap")
    return handle.value


ROOT = Path(__file__).resolve().parents[1]
UX = Path.home() / ".codex/worktrees/battle-readability/波多黎各"
UX_COMMIT = "0cbc8bea4fed3f3e4079b60f8176a1c1c2741886"
DOMAIN = "N09_RANDOM_EVOLVER_20261215_01"
COUNT = 64
DOC = "prompts/prompt226_N09_RANDOM_EVOLVER_PILOT.md"


def require(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def source(root: Path, files: list[str]) -> str:
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=root, text=True, timeout=45).strip()

    head = git("rev-parse", "HEAD")
    require(not git("status", "--porcelain", "--", *files), "dirty source")
    for name in files:
        git("cat-file", "-e", head + ":" + name)
    return head


def spec(i: int) -> dict:
    def digest(label: str) -> str:
        return hashlib.sha256(f"{DOMAIN}/{label}/{i}".encode()).hexdigest()

    return dict(index=i, seat=i % 4, seed=int(digest("game")[:15], 16), namespace=digest("pool"))


def receipt(roots: tuple[Path, ...], name: str, data: dict | None = None) -> dict | None:
    """Publish once. Require byte-identical independent files on both disks."""
    paths = [root / DOMAIN / (name + ".json.gz") for root in roots]
    if data is None and not any(p.exists() for p in paths):
        return None
    if data is not None:
        raw = gzip.compress(json.dumps(data, allow_nan=False, sort_keys=True).encode(), mtime=0)
        for p in paths:
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                tmp = p.with_suffix(".part")
                with tmp.open("wb") as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
                tmp.rename(p)
            require(p.read_bytes() == raw, "changed receipt")
    first, second = paths
    blob = first.read_bytes()
    require(not first.samefile(second) and second.read_bytes() == blob, "dual receipt")
    return json.loads(gzip.decompress(blob))


def play(g: Any, worker: Any, ui: Any, assets: Path, plan: dict) -> dict:
    from puerto_rico.rl.expert_pool_storage_v2 import Lane
    from puerto_rico.server import battle_evolver_assets as loader

    seat = plan["seat"]
    others = tuple(j for j in range(4) if j != seat)
    pool = ui.EvolverPolicyState(assets, others, plan["namespace"])
    runtime, _ = loader._load_modules(assets.resolve())
    rows = {}
    for j in others:
        rng = runtime.VBRng(ui._policy_seed(plan["namespace"], j))
        draws = [6 + int(runtime.binary("*", rng.random(), 2000)) for _ in range(4)]
        rows[str(j)] = draws[j]
    changes = 0

    class Table(Lane):
        def _make_bots(self) -> None:
            # The three opponents share the battle adapter's public frame protocol.
            self.pool = pool

        def advance(self) -> None:
            while not self.env.done:
                if self.micro_actions % 32 == 0:
                    worker.core.guard()
                action = self.pool.apply(ui.make_frame(self.env, others))
                if self.env.agent_selection == seat:
                    require(action is None, "unexpected AI decision")
                    return
                require(action is not None, "missing AI action")
                self.step(action)
                self.expert_actions += 1

    lane = Table(worker.core.assets, plan)
    env = lane.env
    require(
        (env.ruleset_version, env.action_schema_version, env.observation_schema_version)
        == ("basic-4p-v2", 3, 2),
        "environment identity",
    )
    while not env.done:
        dec = env.state.pending_decision
        require(dec.actor == seat, "wrong focal seat")
        mask = env.action_mask(seat)
        settler = g.ordinary_settler(dec)
        action, raw, peers = worker.incumbent_choice(env, dec, mask, settler=settler)
        if settler:
            entry = g.matched_choice("P", env.state, dec, mask, lane.actions, raw, action, peers)
            changes += int(entry["changed"])
            action = entry["actual_action_id"]
        lane.step(action)
        lane.advance()
    result = lane.result()
    result.update(rows=rows, changes=changes)
    return result


def main() -> None:
    started = time.monotonic()
    job_handle = limit_cpu()
    require(bool(job_handle), "CPU job")
    import final_noon_settler as old

    old.archive()
    from experiment_ops.native import controller_lock

    with controller_lock(ROOT / "PuertoRicoArtifactBackup" / DOMAIN):
        launch(old, started)


def launch(old: Any, started: float) -> None:
    code = source(ROOT, ["scripts/n09_random_evolver.py", "scripts/final_noon_settler.py", DOC])
    server = "src/puerto_rico/server"
    ui_files = [server + "/battle_evolver_" + x + ".py" for x in ("assets", "policy")]
    require(source(UX, ui_files) == UX_COMMIT, "UI source")
    # Use the verified archive commit mapping for N09 without resuming the old run.
    old.prepare()
    g = old.archive()
    import torch

    import puerto_rico.server as srv

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    srv.__path__.append(str(UX / server))
    from puerto_rico.server import battle_evolver_assets as loader
    from puerto_rico.server import battle_evolver_policy as ui

    require(all(Path(m.__file__).parent == UX / server for m in (loader, ui)), "wrong UI")
    assets = UX / "runs/battle_evolver/package/assets"
    digest = loader.verify_evolver_assets(assets)
    g.n03.WORK_CUTOFF = time.time() + 3600
    worker = g.Worker(900, production=True)
    require(worker.context.selected_incumbent == "Y", "incumbent")
    roots = (g.dev.PRIMARY, g.dev.BACKUP)
    schedule = [spec(i) for i in range(COUNT)]
    seeds = {x["seed"] for x in schedule}
    require(len(seeds) == COUNT and not seeds.intersection(g.SEEDS), "seed reuse")
    reference = worker.play_arm(g.schedule("T_E", 0, 0), "P")
    fixed = g.read_block("T_E", 0, context=worker.context, replay=False)
    expected = next(x["P"] for x in fixed["scenes"] if x["seat"] == 0)
    for key in ("state_hash", "actions", "scores", "rank", "policy"):
        require(json.loads(json.dumps(reference[key])) == expected[key], "fixture " + key)
    print("frozen N09_P and UI assets verified", flush=True)
    metadata = dict(
        code=code,
        ui=UX_COMMIT,
        assets=digest,
        schedule=schedule,
        fixture=reference["state_hash"],
        policy=reference["policy"],
        domain=DOMAIN,
        cpu_cap_percent=1,
        base=old.BASE,
    )
    receipt(roots, "manifest", metadata)
    for i, plan in enumerate(schedule):
        worker.core.lease = g.n03.Deadline(g.n03.WORK_CUTOFF, 240)
        worker.core.guard()
        name = f"games/{i:03d}"
        result = receipt(roots, name)
        if result is None:
            result = receipt(roots, name, play(g, worker, ui, assets, plan))
        require(result["replay_verified"] and result["spec"] == plan, "case mismatch")
        if i < 2 or (i + 1) % 8 == 0:
            print(i + 1, "/", COUNT, round(time.monotonic() - started, 1), "seconds", flush=True)
    print("complete", flush=True)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main()
