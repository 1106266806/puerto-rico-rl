"""Load the verified local Python port of the community Evolver 1.52."""

from __future__ import annotations

import builtins
import hashlib
import json
import sys
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from threading import Lock
from types import ModuleType
from typing import Any

from puerto_rico.core.actions import Action, ShipGoods, UseWharf
from puerto_rico.core.enums import Good
from puerto_rico.rl.action_codec import ActionCodec

EVOLVER_WORKBOOK_SHA256 = "8cf466a3eadc6d1c211e7123ab31fc74865bb5688faa1fde75b2d19b515cf9ab"
EVOLVER_ADAPTER_COMMIT = "af3d4315250e5cf04b022437c8c2dff60c05a704"
_PORT = "scripts/evolver_port"
EVOLVER_ADAPTER_PATH = f"{_PORT}/adapter.py"
EVOLVER_ASSET_FILES = {
    EVOLVER_ADAPTER_PATH: "5a2ae595e8e989083785596919161e1d47197d1d62643a75512b6524cc0d1d88",
    f"{_PORT}/build.py": "015e1d2350eab911f00a2688f3a90daad3835ae2fb43218ed1c1ef69cae0341e",
    f"{_PORT}/compiler.py": "1ed4cb1c6e7e0bfbbfe0fa9345ab5db3451f96533a687934427da663612047a2",
    f"{_PORT}/runtime.py": "e8d9123854fba78b0187e233c2f7947065a01892c6e899f3e258f7336fe25df2",
    "model/evolver_generated.py": (
        "52573206a92f1460bbdd0cd9f585af5cdad347ebd7dae80b8ae1334a9e82d416"
    ),
    "model/manifest.json": "0c2329bfd33fd67f31065f185b6781d2aa226021c8a8f0a2e13cebcff2b8e2dc",
    "model/sheets.json": "38f5f9a38e7f3ac0668b81beaaffafbf3af1320587fb6420923737b6a111fe48",
    "model/source_map.json": "23bce5cdd7ea21e783703ad48fae46ead647bcca92c6ceb30b9d20e918bc8b62",
}
EVOLVER_ASSET_SHA256 = hashlib.sha256(
    json.dumps(EVOLVER_ASSET_FILES, sort_keys=True, separators=(",", ":")).encode("ascii")
).hexdigest()

_MODULE_PREFIX = "_puerto_rico_battle_evolver_152"
_LOAD_LOCK = Lock()


def read_verified_evolver_asset(asset_root: Path, relative_path: str) -> bytes:
    """Read a pinned file and check the bytes that the caller will actually use."""
    expected = EVOLVER_ASSET_FILES[relative_path]
    path = asset_root / relative_path
    if not path.resolve().is_relative_to(asset_root.resolve()):
        raise ValueError(f"Evolver asset is outside the local package: {relative_path}")
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError(f"Evolver 1.52 asset hash mismatch: {relative_path}")
    return content


def verify_evolver_assets(asset_root: Path) -> str:
    """Verify the local runtime subset of the original release and shared-core bridge."""
    for relative_path in EVOLVER_ASSET_FILES:
        read_verified_evolver_asset(asset_root, relative_path)
    return EVOLVER_ASSET_SHA256


def _compile_module(name: str, source: bytes, origin: Path) -> ModuleType:
    module = ModuleType(f"{_MODULE_PREFIX}.{name}")
    module.__file__ = str(origin)
    module.__package__ = _MODULE_PREFIX
    sys.modules[module.__name__] = module
    exec(compile(source, str(origin), "exec"), module.__dict__)
    return module


@lru_cache(maxsize=1)
def _load_modules(asset_root: Path) -> tuple[ModuleType, ModuleType]:
    assets = {
        relative_path: read_verified_evolver_asset(asset_root, relative_path)
        for relative_path in EVOLVER_ASSET_FILES
    }
    package = ModuleType(_MODULE_PREFIX)
    package.__path__ = []
    sys.modules[_MODULE_PREFIX] = package
    for name in ("runtime", "compiler", "build", "adapter"):
        relative_path = f"{_PORT}/{name}.py"
        _compile_module(name, assets[relative_path], asset_root / relative_path)
    runtime = sys.modules[f"{_MODULE_PREFIX}.runtime"]
    adapter = sys.modules[f"{_MODULE_PREFIX}.adapter"]

    def generated_import(name: str, *args: Any, **kwargs: Any) -> Any:
        # Bind the translator's absolute import to the verified runtime without
        # adding the asset directory to Python's module search path.
        if name == "scripts.evolver_port.runtime":
            return runtime
        return builtins.__import__(name, *args, **kwargs)

    generated_path = "model/evolver_generated.py"
    generated = ModuleType(f"{_MODULE_PREFIX}.generated")
    generated.__dict__["__builtins__"] = dict(vars(builtins), __import__=generated_import)
    exec(
        compile(assets[generated_path], str(asset_root / generated_path), "exec"),
        generated.__dict__,
    )
    sheets = json.loads(assets["model/sheets.json"])

    def load_verified_model(_build: Path, seed: int) -> Any:
        # Engine creates its own refs for every worksheet cell and runtime value.
        return runtime.Engine(generated, sheets, seed)

    adapter.__dict__["load"] = load_verified_model
    return runtime, adapter


def load_evolver_policy(asset_root: Path, policy_seed: int, seat: int) -> Any:
    """Create the original VBA policy for one seat, using a separate policy seed."""
    if seat not in range(4):
        raise ValueError("Evolver battle seat must be in 0..3")
    seed = policy_seed % 2**24
    with _LOAD_LOCK:
        runtime, adapter = _load_modules(asset_root.resolve())
    # Standalone play_one_game draws once per seat from P1 through P4 before play.
    # Each instance acts only for its designated seat and reads that seat's sheet.
    rng = runtime.VBRng(seed)
    rows = [6 + int(runtime.binary("*", rng.random(), 2000)) for _ in range(4)]
    policy = adapter.EvolverPolicy(asset_root / "model", seed=seed, row=rows[seat])
    for _ in rows:
        policy.engine.rnd()
    _attach_transport_compatibility(policy, adapter.GOODS)
    return policy


def _attach_transport_compatibility(policy: Any, goods: tuple[Good, ...]) -> None:
    """Bridge two-digit cargo to the original one-digit VBA decision arguments.

    With one-digit quantities both native procedures are used as-is. The
    original files, workbook rows and decision ordering are kept intact.
    """
    native_storage: Callable[[dict[str, Any]], list[int]] = policy.storage
    native_shipping: Callable[[dict[str, Any], dict[str, Any], list[Action]], Action] = (
        policy.shipping
    )

    def storage(player: dict[str, Any]) -> list[int]:
        counts = player["goods"]
        if max(counts.values()) <= 9:
            return native_storage(player)
        # Native storage compares counts, checks whether any count is exactly
        # one, and zeroes each selected type. Preserve these three operations.
        quantities = sorted({counts[good] for good in goods if counts[good] > 1})
        ranks = {count: rank for rank, count in enumerate(quantities, 2)}
        ranked = {good: ranks.get(counts[good], counts[good]) for good in goods}
        actions = native_storage({**player, "goods": ranked})
        for index, good in enumerate(goods):
            base = ActionCodec.storage_set_base + index * ActionCodec.storage_value_range
            amount = actions[index] - base
            if amount > 1:
                actions[index] = base + counts[good]
        return actions

    def shipping(view: dict[str, Any], player: dict[str, Any], legal: list[Action]) -> Action:
        counts = player["goods"]
        if max(counts.values()) <= 9:
            return native_shipping(view, player, legal)
        if any(isinstance(action, ShipGoods) for action in legal):
            # Physical ships hold at most seven. The computer's regular branch
            # ignores the raw holdings and Wharf strings; public VBA globals
            # still contain the true quantities set during synchronization.
            digits = {good: min(9, counts[good]) for good in goods}
            return native_shipping(view, {**player, "goods": digits}, legal)
        wharf = {action.good: action for action in legal if isinstance(action, UseWharf)}
        if wharf:
            # The original scans goods in ascending order and replaces only
            # when a strictly larger count appears.
            largest = max((good for good in goods if good in wharf), key=counts.__getitem__)
            return wharf[largest]
        return native_shipping(view, player, legal)

    policy.storage = storage
    policy.shipping = shipping
