"""Single unbatched CPU neural worker. Simulation workers send visible tensors only."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from multiprocessing import Pipe, Process, Queue
from multiprocessing.connection import wait
from typing import Any

import members_game as mg
from members_ops import DIRS, DUO, MAIN, case, require

conn: Any = None


def serve(pipes: list, signal: Any) -> None:
    mg.init()
    import torch

    with torch.inference_mode():
        while True:
            for ready in wait([signal, *pipes]):
                c: Any = ready
                if c == signal:
                    return
                arm, ids, data = c.recv()
                tensors = [torch.from_numpy(x[None]) for x in data]
                probs = torch.stack(
                    [
                        mg.bundle.members[i].net(*tensors)[0][0, : len(ids)].double().softmax(0)
                        for i in mg.indices(arm)
                    ]
                )
                require(bool(torch.isfinite(probs).all()), "probability")
                c.send(
                    (
                        ids[int(probs.mean(0).argmax())],
                        [ids[i] for i in probs.argmax(1).tolist()],
                        mg.load_seconds,
                    )
                )


def init(q: Any) -> None:
    global conn
    conn = q.get(timeout=60)
    sys.path.insert(0, str(DIRS[1] / "cold"))
    mg.rg.experts.init()
    from puerto_rico.server import battle_evolver_assets, battle_evolver_policy

    mg.rg.ui = battle_evolver_policy
    mg.rg.loader = battle_evolver_assets


def intro(_: int) -> tuple:
    from puerto_rico.rl.env import PuertoRicoEnv

    env = PuertoRicoEnv()
    env.reset(seed=case("PROBE", 0)["seed"])
    start = time.perf_counter()
    for a in MAIN + DUO + ["N", "L3"]:
        mg.choose(env, a, True)
    return os.getpid(), mg.load_seconds, time.perf_counter() - start


@contextmanager
def workers(n: int) -> Iterator:
    q: Any = Queue()
    clients, servers = zip(*(Pipe() for _ in range(n)), strict=True)
    for client in clients:
        q.put(client)
    send, stop = Pipe()
    server = Process(target=serve, args=(servers, stop))
    server.start()
    try:
        with ProcessPoolExecutor(n, initializer=init, initargs=(q,)) as pool:
            yield pool
    finally:
        send.send(True)
        server.join(15)
        require(server.exitcode == 0, "inference exit")
        q.close()
