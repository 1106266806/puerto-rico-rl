"""Exact CPU ensemble paths and unmodified cup table driver."""

from __future__ import annotations

import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from common import MODELS, ROOT, ROOTS, E, L, Row, check, cup, dual, sha


def install(meta: Row, probe: bool) -> Row:
    import actor as land
    import torch

    import full_evolver_policy as f
    import land_ops as op
    import r40_game as rg
    from puerto_rico.bots.random_bot import RandomBot
    from puerto_rico.core.actions import PassOptionalAction
    from sprint_features import augment

    land.init()
    sys.path.insert(0, str(ROOT / "research/economy"))
    import features
    import network

    spec = importlib.util.spec_from_file_location(
        "qdf_economic_actor", ROOT / "research/economy/actor.py"
    )
    if not spec or not spec.loader:
        raise ImportError
    econ: Any = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(econ)
    econ.read = lambda name: dual(E + "/" + name, ROOTS)
    cup.BOTS["Random"] = RandomBot
    modules = {}
    for mod, path in [
        (land, "land_scale/actor.py"),
        (op, "land_scale/land_ops.py"),
        (econ, "economy/actor.py"),
        (features, "economy/features.py"),
        (network, "economy/network.py"),
    ]:
        source = ROOT / "research" / path
        check(Path(mod.__file__).samefile(source), path)
        modules[path] = sha(source.read_bytes())
    check(
        torch.get_num_threads() == torch.get_num_interop_threads() == 1
        and not torch.cuda.is_initialized()
        and torch.are_deterministic_algorithms_enabled(),
        "cpu",
    )
    identities = {}
    for label in MODELS:
        arm = label[0]
        economic = label in MODELS[:3]
        group = tuple(map(tuple, meta["models"][label]))
        nets = (econ if economic else land).models(group, arm)
        check(
            len(nets) == 3
            and all(not n.training and next(n.parameters()).device.type == "cpu" for n in nets),
            "members",
        )
        if probe:
            for j, (name, digest) in enumerate(group, 1):
                raw = dual((E if economic else L) + "/" + name, ROOTS)
                c = op.unpack(raw)
                check(
                    c["arm"] == arm
                    and c["rep"] == j
                    and c["complete_games"]
                    and sha(raw) == digest,
                    "identity",
                )
                check(
                    (c["schema"] == "economic-v1" and c["land"] == "C")
                    if economic
                    else (c["schema"] == op.SCHEMA and c["cursor"] == 10240),
                    "architecture",
                )
                check(all(torch.isfinite(v).all() for v in nets[j - 1].parameters()), "finite")
        cup.MODELS[label] = nets
        identities[label] = [d for _, d in group]
    orig = cup.predict
    coverage: Counter[str] = Counter()

    def predict(env: Any, mem: Any, who: str, mask: tuple[bool, ...]) -> int:
        ids = f.legal_ids(mask)
        if probe:
            coverage[who] += 1
            coverage["seat" + str(env.agent_selection)] += 1
            if env._micro is not None:
                coverage["micro"] += 1
            elif any(isinstance(env.codec.decode(a, env.state), PassOptionalAction) for a in ids):
                coverage["skip"] += 1
        if len(ids) == 1:
            if probe:
                coverage["single"] += 1
            return int(ids[0])
        if who in ("B10", "C10") and not probe:
            return int(orig(env, mem, who, mask))
        state, m = env.state, env._micro
        data = augment(state, m, mask, ids, f.encode(state, m, mask, ids))
        if who in ("B10", "C10"):
            inputs = (*data, mem.features(who[0]))
        else:
            inputs = (*data, mem.features("C"), *features.features(state, m, ids, who[0]))
        x = [torch.from_numpy(v[None]) for v in inputs]
        probs = econ.probs(cup.MODELS[who], x, len(ids))
        a = int(ids[int(probs.argmax())])
        if probe:
            if who in ("B10", "C10"):
                check(a == orig(env, mem, who, mask), "land parity")
            else:
                expected = torch.stack(
                    [net(*x)[0][0, : len(ids)].double().softmax(0) for net in cup.MODELS[who]]
                ).mean(0)
                check(
                    torch.equal(probs, expected) and a == ids[int(expected.argmax())],
                    "economic parity",
                )
            coverage["parity"] += 1
        return a

    cup.predict = predict
    return dict(
        modules=modules,
        identities=identities,
        torch=str(torch.__version__),
        rules=op.RULES,
        evolver=rg.experts._digest,
        coverage=coverage,
    )


def validate(r: Row, p: Row) -> None:
    rows = {str(p["x"]): p["row"]} if p["row"] else {}
    seeds = {str(p["x"]): p["evo_seed"]} if p["row"] else {}
    check(
        r["spec"] == p
        and r["rows"] == rows
        and r["streams"] == seeds
        and r["governor"] == p["governor"]
        and r["verified"],
        "actual table",
    )
    keys = [(b[0], b[4]) for b in r["board"]]
    check(len(keys) == 4 and all(b[0] == sum(b[1:4]) for b in r["board"]), "score")
    check(
        [sorted(g) for g in r["groups"]]
        == [[j for j, v in enumerate(keys) if v == k] for k in sorted(set(keys), reverse=True)],
        "rank",
    )


def game(p: Row) -> Row:
    result = cup.task(p)
    result.pop("seconds")
    result = json.loads(cup.encode(result))
    validate(result, p)
    return dict(result)
