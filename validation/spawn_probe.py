"""Real fresh-process and process-pool import/source probes; no historical science execution."""

from __future__ import annotations

import importlib
import inspect
import json
import multiprocessing as mp
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from validation.source_provenance import current, digest_bytes, verify_loaded


def resolve_target(qualified: str) -> Any:
    module, name = qualified.rsplit(".", 1)
    return getattr(importlib.import_module(module), name)


def describe(target: Any) -> dict[str, Any]:
    module_name = target.__module__
    module = importlib.import_module(module_name)
    source = inspect.getsourcefile(target) or getattr(module, "__file__", None)
    if not isinstance(source, str):
        raise ValueError("target source filename unavailable")
    filename = Path(source)
    expected = current().modules[module_name]
    actual = digest_bytes(filename.read_bytes())
    if filename.resolve() != Path(expected["path"]).resolve() or actual != expected["sha256"]:
        raise ValueError(f"spawn target source identity differs: {module_name}")
    value = dict(
        module=module_name,
        qualname=target.__qualname__,
        source=str(filename),
        sha256=actual,
        root=str(getattr(module, "ROOT", "")),
        source_binding_sha256=current().manifest_sha256,
    )
    if module_name == "scripts.train_stage_f20":
        value["f20_raw_source_hashes"] = module.formal_source_hashes()
    return value


def process_probe(channel: Any, target: Any) -> None:
    try:
        value = describe(target)
        verify_loaded()
        channel.send(dict(status="PASS", value=value, pid=os.getpid()))
    except BaseException as error:
        channel.send(dict(status="FAIL", error=f"{type(error).__name__}: {error}"))
        raise
    finally:
        channel.close()


def pool_probe(target: Any) -> dict[str, Any]:
    value = describe(target)
    verify_loaded()
    return dict(status="PASS", value=value, pid=os.getpid())


def run_inventory(inventory: dict[str, Any], finish: float) -> dict[str, Any]:
    if inventory["status"] != "PASS" or inventory["unknown"]:
        raise ValueError("unresolved multiprocessing inventory")
    context = mp.get_context("spawn")
    results = []
    for qualified in inventory["targets"]:
        if time.time() + 10 >= finish:
            raise TimeoutError("spawn preflight admission deadline")
        target = resolve_target(qualified)
        expected = describe(target)
        receiver, sender = context.Pipe(duplex=False)
        child = context.Process(target=process_probe, args=(sender, target))
        child.start()
        sender.close()
        try:
            if not receiver.poll(min(300, max(0, finish - time.time()))):
                raise TimeoutError(f"spawn target initialization deadline: {qualified}")
            actual = receiver.recv()
            child.join(timeout=min(10, max(0, finish - time.time())))
            if (
                child.is_alive()
                or child.exitcode != 0
                or actual.get("status") != "PASS"
                or actual["value"] != expected
            ):
                raise ValueError(
                    f"spawn target parent/child identity differs: {qualified}: {actual}"
                )
        finally:
            if child.is_alive():
                child.terminate()
            child.join(timeout=5)
            receiver.close()
        modes = {"Process"}
        for row in inventory["entries"]:
            if row["target"] == qualified:
                modes.add(row["kind"])
        pool = None
        if "ProcessPoolExecutor" in modes:
            with ProcessPoolExecutor(max_workers=1, mp_context=context) as executor:
                pool = executor.submit(pool_probe, target).result(
                    timeout=min(300, max(1, finish - time.time()))
                )
                if pool["status"] != "PASS" or pool["value"] != expected:
                    raise ValueError(f"pool parent/child identity differs: {qualified}")
        results.append(
            dict(target=qualified, parent=expected, spawn=actual, pool=pool, modes=sorted(modes))
        )
        print(json.dumps(dict(target=qualified, status="PASS"), ensure_ascii=True), flush=True)
    return dict(
        status="PASS",
        targets=len(results),
        callsites=len(inventory["entries"]),
        results=results,
        scope="SOURCE_IMPORT_ONLY_NO_HISTORICAL_SCIENTIFIC_WORKLOADS",
        at=time.time(),
    )
